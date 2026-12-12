"""
Test suite for MintBot v2.35.3 -- faster copy poll.

The OpenSea fallback poll for watched wallets ran once every 180
seconds, so the bot could be 3+ minutes behind a mint that sold out
in seconds (plus OpenSea's own indexing lag on top). It now polls
every 30 seconds, and the per-wallet stagger drops from 15s to 5s
so the wallets still spread out inside the shorter cycle. The 429
backoff (120s) is unchanged in length, but (v2.35.0) it no longer
sleeps the loop: it lives per (wallet, chain) inside the sync
poller, so one rate-limited chain skips itself while the loop keeps
its normal cadence for every other wallet and chain. The chain-log
detector (5s per chain, primary since v2.33.0) and everything the
copy loop feeds into (preflight, the free-only guard, the auto-fire
path) are untouched.

Covers:
  - Part 1: the interval constant is 30 (old 180 gone), the stagger
    is 5 and fits inside the 30s cycle, the loop's remainder
    arithmetic still guards against a negative sleep.
  - Part 2: the 429 backoff still engages at the unchanged 120s,
    but per (wallet, chain) inside the sync poller -- the loop
    itself keeps its normal cadence and no longer sleeps 120s.
  - Part 3: functional loop timing with a stubbed poller -- empty
    watchlist sleeps the full interval; one healthy wallet sleeps
    stagger then remainder; a 429 sleeps stagger then remainder
    too (the throttled chain backs itself off inside the poller).
  - Part 4: regression -- version bump, chain-log poll still 5s,
    the fire path and the copy decision tree untouched, no
    websocket.

Run: python tests/test_v2348.py   (or set MINTBOT_DIR)
"""
import asyncio
import ast
import os
import sys
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
BOT = None
for cand_dir in (os.environ.get("MINTBOT_DIR"), os.path.dirname(HERE),
                 os.path.join(os.path.dirname(HERE), "mintbot")):
    if cand_dir and os.path.exists(os.path.join(cand_dir, "mintbot.py")):
        BOT = os.path.join(cand_dir, "mintbot.py")
        break
if BOT is None:
    sys.exit("mintbot.py not found (set MINTBOT_DIR)")
SRC = open(BOT).read()
TREE = ast.parse(SRC)
F, A = {}, {}
for n in ast.walk(TREE):
    if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
        F.setdefault(n.name, n)
for n in TREE.body:
    if isinstance(n, ast.Assign):
        for t in n.targets:
            if isinstance(t, ast.Name):
                A.setdefault(t.id, n)
RESULTS = []


def check(name, cond):
    RESULTS.append((name, bool(cond)))


def seg(name):
    if name in F:
        return ast.get_source_segment(SRC, F[name])
    if name in A:
        return ast.get_source_segment(SRC, A[name])
    raise KeyError(name)


def const(name):
    node = A[name]
    return ast.literal_eval(node.value)


INTERVAL = const("COPY_POLL_INTERVAL_SECS")
STAGGER = const("COPY_POLL_STAGGER_SECS")
BACKOFF = const("COPY_429_BACKOFF_SECS")
LOG_POLL = const("COPY_LOG_POLL_SECS")

# --- Part 1: the interval change ---
check("COPY_POLL_INTERVAL_SECS is 30", INTERVAL == 30)
check("the old 180s interval is gone",
      "COPY_POLL_INTERVAL_SECS = 180" not in SRC)
check("COPY_POLL_STAGGER_SECS is 5", STAGGER == 5)
check("the old 15s stagger is gone",
      "COPY_POLL_STAGGER_SECS = 15" not in SRC)
check("the stagger is smaller than the interval", STAGGER < INTERVAL)
check("up to 5 watched wallets still fit inside one cycle "
      "(5s stagger x 5 < 30s interval)",
      STAGGER * 5 < INTERVAL)
check("the loop still computes the remainder from interval minus "
      "stagger times wallet count",
      "COPY_POLL_INTERVAL_SECS - COPY_POLL_STAGGER_SECS * len(wallets)"
      in seg("_copy_poll_loop"))
check("a too-large stagger can never produce a negative sleep: the "
      "remainder is guarded",
      "if remaining > 0:" in seg("_copy_poll_loop"))
check("the interval is 6x faster than the old 180s", 180 // INTERVAL == 6)
check("the loop references the interval in exactly the three places "
      "it always did (empty watchlist, remainder, error recovery)",
      seg("_copy_poll_loop").count("COPY_POLL_INTERVAL_SECS") == 3)

# --- Part 2: the 429 backoff moved, it did not vanish (v2.35.0) ---
# The loop-level 120s sleep is GONE: a 429 used to stall the whole
# loop for two minutes, so one throttled chain froze every other
# wallet and chain too. The backoff now lives per (wallet, chain)
# inside _copy_poll_one_wallet_sync, and the loop keeps its normal
# cadence for everything else.
check("COPY_429_BACKOFF_SECS is still 120", BACKOFF == 120)
check("the loop no longer sleeps the backoff constant on a 429",
      "await asyncio.sleep(COPY_429_BACKOFF_SECS)"
      not in seg("_copy_poll_loop"))
check("the loop no longer has a backed_off flag or a remainder skip",
      "backed_off" not in seg("_copy_poll_loop"))
check("the per-(wallet, chain) 429 backoff lives in the sync poller now",
      "COPY_429_BACKOFF_SECS" in seg("_copy_poll_one_wallet_sync")
      and "_COPY_429_STATE" in seg("_copy_poll_one_wallet_sync"))
check("the loop still sleeps the interval after an unexpected error",
      seg("_copy_poll_loop").count("COPY_POLL_INTERVAL_SECS") == 3
      and "poll loop error" in seg("_copy_poll_loop"))

# --- Part 3: functional loop timing with a stubbed poller ---
class _AwaitNone:
    def __await__(self):
        yield from ()
        return None


class _FakeAsyncio:
    """Stand-in for the asyncio module inside the lifted loop: sleep
    records its durations and raises CancelledError on the Nth call
    so the infinite loop stops where the test wants it to."""
    CancelledError = asyncio.CancelledError

    def __init__(self, recorded, raise_after):
        self.recorded = recorded
        self.raise_after = raise_after

    def sleep(self, secs):
        self.recorded.append(secs)
        if len(self.recorded) >= self.raise_after:
            raise asyncio.CancelledError()
        return _AwaitNone()


def _run_loop(watchlist, got_429, raise_after):
    recorded = []
    fake_asyncio = _FakeAsyncio(recorded, raise_after)

    async def fake_poll(app, low, entry):
        return got_429

    ns = {
        "asyncio": fake_asyncio,
        "_COPY_LOCK": threading.Lock(),
        "_copy_stats": {"watchlist": dict(watchlist)},
        "COPY_POLL_INTERVAL_SECS": INTERVAL,
        "COPY_POLL_STAGGER_SECS": STAGGER,
        "COPY_429_BACKOFF_SECS": BACKOFF,
        "_short_addr": lambda a: (a or "")[:6],
        "_redact_urls_in_text": lambda s: s,
        "_copy_poll_one_wallet": fake_poll,
    }
    exec(seg("_copy_poll_loop"), ns)
    try:
        asyncio.new_event_loop().run_until_complete(
            ns["_copy_poll_loop"](None))
    except asyncio.CancelledError:
        pass
    return recorded


check("empty watchlist: the loop sleeps the full 30s interval",
      _run_loop({}, False, 1) == [30])
check("one healthy wallet: stagger (5s) then remainder (25s)",
      _run_loop({"a": {"address": "0xabc"}}, False, 2) == [5, 25])
check("three healthy wallets: 5s stagger each, then 15s remainder",
      _run_loop({"a": {"address": "0xabc"}, "b": {"address": "0xdef"},
                 "c": {"address": "0x123"}}, False, 4) == [5, 5, 5, 15])
check("a 429: the loop keeps its normal cadence (stagger then "
      "remainder) -- the throttled chain backs itself off inside "
      "the sync poller instead of stalling the loop",
      _run_loop({"a": {"address": "0xabc"}}, True, 2) == [5, 25])

# --- Part 4: regression ---
check("User-Agent is MintBot/2.37.0",
      'MINTBOT_USER_AGENT = "MintBot/2.37.0"' in SRC)
check("the header names v2.36.0", "MintBot v2.37.0" in SRC)
check("the chain-log detector is untouched: still 5s per chain",
      LOG_POLL == 5)
check("the copy decision tree is untouched: _copy_consider_candidate "
      "still arms through arm_job",
      "arm_job" in seg("_copy_consider_candidate"))
check("the poll loop itself never arms or fires: no arm_job(/run_job( "
      "calls inside _copy_poll_loop (the docstring may name them)",
      "arm_job(" not in seg("_copy_poll_loop")
      and "run_job(" not in seg("_copy_poll_loop"))
check("the fire path is untouched: _copy_poll_loop has no fire "
      "references",
      "_fire_" not in seg("_copy_poll_loop")
      and "preflight" not in seg("_copy_poll_loop"))
check("no websocket was built for this either",
      "OPENSEA_STREAM" not in SRC and "stream.opensea.io" not in SRC)

fails = [n for n, ok in RESULTS if not ok]
for n, ok in RESULTS:
    print(("PASS " if ok else "FAIL ") + n)
print(f"{len(RESULTS) - len(fails)}/{len(RESULTS)} checks passed")
sys.exit(1 if fails else 0)
