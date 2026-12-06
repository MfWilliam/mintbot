"""v2.21.3 Stage 2b checks: the two safe, bounded _wait_for_open
fixes from Malfoid's review -- the pre-open liveness read's own
duration no longer goes unaccounted for in how long the loop then
sleeps (recomputed `remaining` after the read, and the read is
skipped entirely in the very last seconds, when its own 0.4-0.9s
cost is the thing that most needs avoiding), and a feed-less chain
polls every 250ms instead of 1s in the final seconds before/after
the open. A chain WITH a sequencer feed is deliberately unaffected,
since it already wakes on a real block, not a timer.

Uses a fake, controllable clock (a datetime subclass whose now()
returns a value this file advances explicitly) instead of real
wall-clock sleeps, so the whole file runs in well under a second
regardless of how many seconds of simulated waiting a scenario
covers.
Run: python tests/test_v2213.py   (or set MINTBOT_DIR)."""
import ast
import asyncio
import os
import sys
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
BOT = None
for cand in (os.environ.get("MINTBOT_DIR"), os.path.dirname(HERE),
             os.path.join(os.path.dirname(HERE), "mintbot")):
    if cand and os.path.exists(os.path.join(cand, "mintbot.py")):
        BOT = os.path.join(cand, "mintbot.py")
        break
if BOT is None:
    sys.exit("mintbot.py not found (set MINTBOT_DIR)")
SRC = open(BOT).read()
TREE = ast.parse(SRC)
F = {}
for n in ast.walk(TREE):
    if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
        F.setdefault(n.name, n)
RESULTS = []


def check(name, cond):
    RESULTS.append((name, bool(cond)))


def seg(name):
    return ast.get_source_segment(SRC, F[name])


def seg_assign(name):
    for node in TREE.body:
        if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == name for t in node.targets):
            return ast.get_source_segment(SRC, node)
    return None


def lift(ns, *names):
    exec("\n\n".join(seg(n) for n in names), ns)


def run(c):
    return asyncio.run(c)


# ---------------------------------------------------------------- _poll_interval_secs (no clock needed)
ns0 = {}
for name in ("WAIT_OPEN_POLL_SECS", "NEAR_OPEN_WINDOW_SECS", "NEAR_OPEN_POLL_SECS",
             "VERY_NEAR_OPEN_WINDOW_SECS", "VERY_NEAR_OPEN_POLL_SECS"):
    exec(seg_assign(name), ns0)
lift(ns0, "_poll_interval_secs")
pis = ns0["_poll_interval_secs"]

check("far from the open: the normal 2s interval, feed or not",
      pis(600) == ns0["WAIT_OPEN_POLL_SECS"] and pis(600, True) == ns0["WAIT_OPEN_POLL_SECS"])
check("within 60s, outside 5s, no feed: the existing 1s interval",
      pis(30, False) == ns0["NEAR_OPEN_POLL_SECS"])
check("within 60s, outside 5s, WITH a feed: still the existing 1s interval (unaffected)",
      pis(30, True) == ns0["NEAR_OPEN_POLL_SECS"])
check("within 5s of the open, no feed: the new 250ms interval",
      pis(3, False) == ns0["VERY_NEAR_OPEN_POLL_SECS"] and pis(-3, False) == ns0["VERY_NEAR_OPEN_POLL_SECS"])
check("within 5s of the open, WITH a feed: stays at the old 1s interval, "
      "the 250ms window is feed-less chains only",
      pis(3, True) == ns0["NEAR_OPEN_POLL_SECS"])
check("has_feed defaults to False when the caller doesn't pass it "
      "(_opensea_wait_for_stage's call site, unaware of chains/feeds at all)",
      pis(3) == ns0["VERY_NEAR_OPEN_POLL_SECS"])

# ---------------------------------------------------------------- _wait_for_open: fake clock + fakes
START_AT = datetime(2026, 1, 1, tzinfo=timezone.utc)


class FakeDT(datetime):
    """A datetime subclass whose now() returns a clock this file
    controls directly (CURRENT[0]), advanced explicitly by the fake
    sleep/read below -- never by letting real wall-clock time pass.
    fromtimestamp/other classmethods are inherited unchanged."""
    @classmethod
    def now(cls, tz=None):
        return CURRENT[0]


CURRENT = [START_AT]
SLEEPS = []


async def fake_sleep_or_wake(secs):
    SLEEPS.append(secs)
    CURRENT[0] = CURRENT[0] + timedelta(seconds=max(0.0, secs))


class FakeEth:
    def __init__(self):
        self.block_number_calls = 0
        self.block_read_delay = 0.0

    @property
    def block_number(self):
        self.block_number_calls += 1
        # Simulate the read's own cost by advancing the fake clock
        # directly (never a real time.sleep -- this file must stay
        # fast regardless of how many simulated seconds a scenario
        # covers).
        CURRENT[0] = CURRENT[0] + timedelta(seconds=self.block_read_delay)
        return 100


class FakeW3:
    def __init__(self):
        self.eth = FakeEth()


SIM_RESULTS = [True]


def fake_mint_sim_ok(w3, wallet, pw, job):
    return SIM_RESULTS.pop(0) if SIM_RESULTS else True


def fake_realign(*a, **k):
    return None


ns = {"asyncio": asyncio, "datetime": FakeDT, "timedelta": timedelta,
      "timezone": timezone, "_sleep_or_wake": fake_sleep_or_wake,
      "_mint_sim_ok": fake_mint_sim_ok,
      # (v2.21.4 added a CHAINS.get(...) read for cheap_revert_ok;
      # harmless here since no entry sets it True.)
      "_mint_sim_ok_multi": lambda w3, ck, wallet, pw, job: fake_mint_sim_ok(w3, wallet, pw, job),
      "CHAINS": {"robinhood": {}, "base": {}},
      # (test fix) a healthy refresh, not None -- None would make the
      # function return False after 5 dead sims, which is the correct
      # behaviour for a genuinely dead RPC but not what the "still
      # returns True eventually" scenario below is testing. It needs
      # a refreshed connection to keep going, same as production code
      # getting a working fallback RPC.
      "_refresh_rpc": lambda ck: FakeW3(),
      "_realign_seadrop_wait": fake_realign,
      "FEED_URLS": {"base": "wss://feed.example"},
      # (v2.29.0) _wait_for_open now checks other wallets via the
      # concurrent _other_wallets_any_open helper: lift the real
      # one so this file tests the real call path. Single-wallet
      # scenarios below hit its empty-list fast path (no sims).
      "EARLY_FIRE_OTHER_TIMEOUT_SECS": 0.4}
for name in ("WAIT_OPEN_POLL_SECS", "NEAR_OPEN_WINDOW_SECS", "NEAR_OPEN_POLL_SECS",
             "VERY_NEAR_OPEN_WINDOW_SECS", "VERY_NEAR_OPEN_POLL_SECS"):
    exec(seg_assign(name), ns)
lift(ns, "_poll_interval_secs", "_other_wallets_any_open", "_wait_for_open")


def reset_clock():
    CURRENT[0] = START_AT
    SLEEPS.clear()


# ---------------------------------------------------------------- the liveness read is skipped close to the open
reset_clock()
w3 = FakeW3()
w3.eth.block_read_delay = 0.6  # a slow read, to make the staleness obvious if it ran
job = {"drop_start": int((START_AT + timedelta(seconds=3)).timestamp()), "mode": "direct"}
deadline = START_AT + timedelta(seconds=10)
SIM_RESULTS[:] = [False, False, False, True]
run(ns["_wait_for_open"](w3, job, [("0xW", {})], deadline, chain_key="robinhood", clock_offset=0.0))
check("within VERY_NEAR_OPEN_WINDOW_SECS of the start, the block_number liveness read never runs "
      "(its own 0.4-0.9s cost would eat the very window it's trying to protect)",
      w3.eth.block_number_calls == 0)

# ---------------------------------------------------------------- remaining is recomputed after a (farther-out) read
reset_clock()
w3b = FakeW3()
w3b.eth.block_read_delay = 0.5
job2 = {"drop_start": int((START_AT + timedelta(seconds=20)).timestamp()), "mode": "direct"}
deadline2 = START_AT + timedelta(seconds=30)
SIM_RESULTS[:] = [True]
run(ns["_wait_for_open"](w3b, job2, [("0xW", {})], deadline2, chain_key="robinhood", clock_offset=0.0))
check("farther from the open, the liveness read still runs",
      w3b.eth.block_number_calls >= 1)
check("the sleep after that read is noticeably shorter than the pre-read `remaining` "
      "(it accounts for the read's own 0.5s, not stale by that much)",
      SLEEPS and SLEEPS[0] < 19.6)

# ---------------------------------------------------------------- 250ms polling near the open on a feed-less chain
reset_clock()
w3c = FakeW3()
job3 = {"drop_start": int((START_AT + timedelta(seconds=2)).timestamp()), "mode": "direct"}
deadline3 = START_AT + timedelta(seconds=10)
SIM_RESULTS[:] = [False, False, True]
run(ns["_wait_for_open"](w3c, job3, [("0xW", {})], deadline3, chain_key="robinhood", clock_offset=0.0))
check("a feed-less chain (robinhood, not in FEED_URLS) polls at 250ms once inside the near-open window",
      any(sv is not None and abs(sv - ns["VERY_NEAR_OPEN_POLL_SECS"]) < 0.05 for sv in SLEEPS))

# ---------------------------------------------------------------- a feed chain is unaffected (still 1s-class polling)
reset_clock()
w3d = FakeW3()
job4 = {"drop_start": int((START_AT + timedelta(seconds=2)).timestamp()), "mode": "direct"}
deadline4 = START_AT + timedelta(seconds=10)
SIM_RESULTS[:] = [False, False, True]
run(ns["_wait_for_open"](w3d, job4, [("0xW", {})], deadline4, chain_key="base", clock_offset=0.0))
check("a chain WITH a feed (base, in FEED_URLS) is never given the 250ms interval",
      not any(sv is not None and abs(sv - ns["VERY_NEAR_OPEN_POLL_SECS"]) < 0.05 for sv in SLEEPS))

# ---------------------------------------------------------------- behaviour otherwise unchanged
reset_clock()
w3e = FakeW3()
job5 = {"mode": "direct"}  # no drop_start: pure polling path, unaffected by this release
deadline5 = START_AT + timedelta(seconds=30)
SIM_RESULTS[:] = [None, None, None, None, None, False, True]
result = run(ns["_wait_for_open"](w3e, job5, [("0xW", {})], deadline5, chain_key="robinhood", clock_offset=0.0))
check("still returns True the moment the sim succeeds, five RPC-down sims and all",
      result is True)

fails = [n for n, ok in RESULTS if not ok]
for n, ok in RESULTS:
    print(("PASS " if ok else "FAIL ") + n)
print(f"{len(RESULTS) - len(fails)}/{len(RESULTS)} checks passed")
sys.exit(1 if fails else 0)
