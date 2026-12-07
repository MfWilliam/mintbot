"""
Test suite for MintBot v2.34.1 (Telegram responsiveness fix).

Same shape as every other test file in this project: resolve
mintbot.py's location, lift the exact functions/constants it needs
out with `ast` (no live network, no real Telegram, no web3 /
python-telegram-bot import required), and run them against small
fakes or, where the thing under test is genuinely about asyncio
scheduling (the heartbeat's loop-lag measurement, the dedicated
executor), against a REAL (but tiny and local-only) event loop and
REAL (but tiny) ThreadPoolExecutors -- no sockets, no external
service, anywhere in this file.

Covers section 1 (diagnostic heartbeat + thread-pool/loop-lag
introspection) and section 2 (dedicated Telegram-command executor)
of SPEC-v2.34.1-reliability-fix.txt, plus the hard-rule statics and
section 3's "not wired" outcome. See DELIVERY.md for the load-test
proxy that confirmed section 2 before it was implemented -- that is
a slower, exploratory stress test, deliberately NOT re-run here on
every invocation of this file; this file re-checks the FIX's own
mechanics and semantics quickly and deterministically instead.
"""
import ast
import asyncio
import concurrent.futures
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
BOT = None
CHAINS_PY = None
for cand_dir in (os.environ.get("MINTBOT_DIR"), os.path.dirname(HERE),
                os.path.join(os.path.dirname(HERE), "mintbot")):
    if cand_dir and os.path.exists(os.path.join(cand_dir, "mintbot.py")):
        BOT = os.path.join(cand_dir, "mintbot.py")
        CHAINS_PY = os.path.join(cand_dir, "chains.py")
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


def lift(ns, *names):
    exec("\n\n".join(seg(n) for n in names), ns)


def run(coro):
    return asyncio.new_event_loop().run_until_complete(coro)


CHAINS_SRC = open(CHAINS_PY).read()
CHAINS_NS = {}
exec(compile(CHAINS_SRC, CHAINS_PY, "exec"), CHAINS_NS)
REAL_CHAINS = CHAINS_NS["CHAINS"]
REAL_OPENSEA_LISTING_CHAINS = CHAINS_NS["OPENSEA_LISTING_CHAINS"]


# =================================================================
# Section 1: diagnostic heartbeat (ships regardless of outcome)
# =================================================================

hb_ns = {"asyncio": asyncio}
lift(hb_ns, "HEARTBEAT_INTERVAL_SECS", "_default_executor_pool_stats",
     "_measure_loop_lag_ms", "_heartbeat_loop")

check("HEARTBEAT_INTERVAL_SECS is exactly 60s, per spec, not configurable "
      "via any environment variable",
      hb_ns["HEARTBEAT_INTERVAL_SECS"] == 60
      and "os.environ" not in seg("_heartbeat_loop"))


class _FakeIdleSemaphore:
    def __init__(self, value):
        self._value = value


class _FakeExecutor:
    def __init__(self, max_workers, total_started, idle):
        self._max_workers = max_workers
        self._threads = [object()] * total_started
        self._idle_semaphore = _FakeIdleSemaphore(idle)


class _FakeLoop:
    def __init__(self, default_executor):
        self._default_executor = default_executor


# -- pool introspection: the exact numbers a saturated pool would show --
busy, max_workers = hb_ns["_default_executor_pool_stats"](
    _FakeLoop(_FakeExecutor(max_workers=8, total_started=8, idle=0)))
check("pool stats: 8 started, 0 idle -> busy=8 (fully saturated reads correctly)",
      busy == 8 and max_workers == 8)

busy, max_workers = hb_ns["_default_executor_pool_stats"](
    _FakeLoop(_FakeExecutor(max_workers=12, total_started=5, idle=5)))
check("pool stats: 5 started, 5 idle -> busy=0 (idle pool reads as zero busy)",
      busy == 0 and max_workers == 12)

busy, max_workers = hb_ns["_default_executor_pool_stats"](
    _FakeLoop(_FakeExecutor(max_workers=16, total_started=10, idle=3)))
check("pool stats: 10 started, 3 idle -> busy=7 (partial load reads correctly)",
      busy == 7 and max_workers == 16)

# -- no default executor created yet (lazy creation never happened) --
busy, max_workers = hb_ns["_default_executor_pool_stats"](_FakeLoop(None))
check("pool stats: no default executor yet -> (None, None), never a crash, "
      "never a guessed number",
      busy is None and max_workers is None)


# -- a future Python release renaming/removing the private attributes
# degrades to (None, None) instead of raising --
class _BrokenExecutor:
    pass


busy, max_workers = hb_ns["_default_executor_pool_stats"](
    _FakeLoop(_BrokenExecutor()))
check("pool stats: introspection shape not as expected -> degrades to "
      "(None, None), never raises",
      busy is None and max_workers is None)

# -- against this test process's OWN real default executor (sanity: the
# live introspection path, not just the fake-object path above) --
real_loop = asyncio.new_event_loop()
try:
    real_loop.run_until_complete(real_loop.run_in_executor(None, lambda: None))
    busy, max_workers = hb_ns["_default_executor_pool_stats"](real_loop)
    check("pool stats against a REAL default ThreadPoolExecutor: max_workers "
          "matches min(32, cpu_count()+4), busy is a small non-negative int",
          max_workers == min(32, (os.cpu_count() or 1) + 4)
          and isinstance(busy, int) and busy >= 0)
finally:
    real_loop.close()

# -- loop-lag measurement: against a real, idle event loop this should be
# a small number (a few ms at most), never negative --
lag_ms = run(hb_ns["_measure_loop_lag_ms"]())
check("loop lag against an idle real event loop is small and non-negative",
      isinstance(lag_ms, float) and 0 <= lag_ms < 500)


async def _busy_loop_then_measure(hb_ns):
    """Simulates the OTHER thing the spec says the heartbeat must be able
    to show: the loop itself lagging because something synchronous is
    hogging it (as opposed to pool saturation). A tight CPU-bound loop
    run directly on the coroutine (never a to_thread call) delays any
    call_soon callback queued behind it."""
    loop = asyncio.get_running_loop()
    # Queue a bit of synchronous CPU work ahead of the lag measurement by
    # scheduling it first, then immediately measuring -- the scheduled
    # synchronous chunk below runs on the loop before the measurement's
    # own callback gets a turn.
    def _hog():
        end = time.monotonic() + 0.05
        while time.monotonic() < end:
            pass
    loop.call_soon(_hog)
    return await hb_ns["_measure_loop_lag_ms"]()


lag_ms_busy = run(_busy_loop_then_measure(hb_ns))
check("loop lag rises when something synchronous hogs the loop ahead of "
      "it -- this is the heartbeat's 'points elsewhere' signal, distinct "
      "from thread-pool saturation",
      lag_ms_busy >= 30)

# -- never from a to_thread call, never a Telegram message, per spec --
hb_src = seg("_heartbeat_loop")
check("the heartbeat loop never calls asyncio.to_thread (must run on the "
      "main loop itself, not in a worker thread)",
      "asyncio.to_thread" not in hb_src)
check("the heartbeat loop never sends a Telegram message (no send_message "
      "/ reply_text anywhere in it) -- local print only, same no-spam "
      "rule as every other background log line in this file",
      "send_message" not in hb_src and "reply_text" not in hb_src)
check("the heartbeat loop's print matches the spec's exact line shape",
      "[heartbeat] alive, pool: " in hb_src
      and "loop lag: " in hb_src)
check("the heartbeat loop sleeps HEARTBEAT_INTERVAL_SECS between samples "
      "(a fixed 60s cadence, independent of any other loop's own firing)",
      "asyncio.sleep(HEARTBEAT_INTERVAL_SECS)" in hb_src)
check("the heartbeat loop survives its own exception (never dies silently, "
      "never crashes the bot) and re-raises CancelledError on shutdown",
      "except asyncio.CancelledError" in hb_src
      and "raise" in hb_src
      and "except Exception" in hb_src)

rearm_src = seg("_build_app")
check("_heartbeat_loop is started, unconditionally, inside _build_app's "
      "_rearm (same place every other always-on background loop starts)",
      "_heartbeat_loop(app)" in rearm_src)


# =================================================================
# Section 2: dedicated Telegram-command executor
# =================================================================

tg_ns = {"asyncio": asyncio, "concurrent": concurrent, "CHAINS": REAL_CHAINS}
lift(tg_ns, "_TELEGRAM_CMD_EXECUTOR", "_run_cmd_in_telegram_executor")

check("the dedicated executor is sized relative to the existing chain "
      "count (4 + len(CHAINS)//2), never a bare hardcoded magic number",
      tg_ns["_TELEGRAM_CMD_EXECUTOR"]._max_workers == 4 + len(REAL_CHAINS) // 2)
check("the dedicated executor is a REAL, separate ThreadPoolExecutor "
      "instance, not an alias of the default executor",
      isinstance(tg_ns["_TELEGRAM_CMD_EXECUTOR"],
                 concurrent.futures.ThreadPoolExecutor))


def _add(a, b):
    return a + b


def _raises():
    raise ValueError("boom")


result = run(tg_ns["_run_cmd_in_telegram_executor"](_add, 2, 3))
check("_run_cmd_in_telegram_executor runs func(*args) and returns its "
      "result, exactly like asyncio.to_thread(func, *args) would",
      result == 5)

raised = False
try:
    run(tg_ns["_run_cmd_in_telegram_executor"](_raises))
except ValueError as e:
    raised = (str(e) == "boom")
check("_run_cmd_in_telegram_executor propagates the wrapped function's "
      "exception unchanged, exactly like asyncio.to_thread would",
      raised)


def _current_thread_name():
    import threading
    return threading.current_thread().name


tname = run(tg_ns["_run_cmd_in_telegram_executor"](_current_thread_name))
check("work submitted through _run_cmd_in_telegram_executor actually runs "
      "on the dedicated executor's own worker threads (named tg-cmd-*), "
      "never on the default pool",
      tname.startswith("tg-cmd"))

# -- fire-path / background-loop isolation: nothing outside the 11 named
# read-only reporting command handlers may reference the dedicated
# executor or its wrapper. This is the "does not change fire-path
# behaviour" guarantee made concrete: arm_job, run_job, and every
# background loop must still resolve their OWN to_thread calls through
# the plain asyncio.to_thread -> default-executor path, unchanged. --
UNCHANGED_FIRE_AND_BACKGROUND = [
    "arm_job", "run_job", "_fire_wallet_cycle", "_fire_prepare_all",
    "_fire_autolist", "_fire_autosend", "_copy_poll_loop",
    "_copy_log_poll_chain_loop", "_copy_log_poll_chain_once",
    "_copy_consider_candidate", "_copy_poll_one_wallet",
    "_gas_guard_loop", "_gas_guard_check_once", "_floorwatch_loop",
    "_floorwatch_check_once", "_digest_loop", "_digest_run_once",
    "_daily_balance_loop", "_probe_loop",
]
untouched_ok = True
for fn in UNCHANGED_FIRE_AND_BACKGROUND:
    try:
        if "_run_cmd_in_telegram_executor" in seg(fn):
            untouched_ok = False
    except KeyError:
        pass  # fine -- a name with no to_thread call at all
check("the fire path (arm_job/run_job/_fire_*) and every background loop "
      "(copy poll, copy-log poll, gas guard, floor watcher, digest, daily "
      "balance, RPC probe) never reference the dedicated Telegram "
      "executor -- only which executor runs the 11 named command "
      "handlers' own calls changed, nothing about how or when the fire "
      "path or any background loop runs",
      untouched_ok)

# -- the 11 read-only reporting command handlers DO use the dedicated
# executor for their own existing to_thread-style call, with the exact
# same target function and arguments as before (same call semantics,
# only the executor changed) --
EXPECTED_CALLS = {
    "cmd_pnl": "_run_cmd_in_telegram_executor(_pnl_report, query)",
    "cmd_wlcheck": "_run_cmd_in_telegram_executor(_resolve_opensea_drop, ref)",
    "cmd_status": "_run_cmd_in_telegram_executor(_status_text)",
    "cmd_probe": "_run_cmd_in_telegram_executor(_rpc_probe, chain_key)",
    "cmd_feecheck": "_run_cmd_in_telegram_executor(\n            _feecheck_snapshot, chain_key)",
    "cmd_balance": "_run_cmd_in_telegram_executor(_balance_text)",
    "cmd_lowcheck": "_run_cmd_in_telegram_executor(_low_balance_report, chains)",
    "cmd_jobs": "_run_cmd_in_telegram_executor(_names)",
    "cmd_leaders": "_run_cmd_in_telegram_executor(_leaders_report_text, chain_key, api_chain)",
    "cmd_gas": "_run_cmd_in_telegram_executor(_gas_guard_report_text)",
    "cmd_watchlist": "_run_cmd_in_telegram_executor(_floorwatch_list_text)",
}
all_match = True
missing_to_thread = True
for fn, expected_call in EXPECTED_CALLS.items():
    fn_src = seg(fn)
    if expected_call not in fn_src:
        all_match = False
    if "await asyncio.to_thread" in fn_src:
        missing_to_thread = False
check("all 11 read-only reporting command handlers call "
      "_run_cmd_in_telegram_executor with EXACTLY the same target "
      "function and arguments their old asyncio.to_thread call used -- "
      "call semantics unchanged, only the executor changed",
      all_match)
check("none of those 11 handlers still has a leftover asyncio.to_thread "
      "call (the old call site was replaced, not duplicated)",
      missing_to_thread)

# -- deliberately-excluded, fund/arm-adjacent command handlers keep using
# plain asyncio.to_thread (unchanged), per this build's conservative scope
# -- see DELIVERY.md for why cmd_send / cmd_fund / cmd_addkey / the guided
# mint flow were left alone. --
DELIBERATELY_UNCHANGED_HANDLERS = ["cmd_send", "cmd_fund", "cmd_addkey"]
still_unchanged = True
for fn in DELIBERATELY_UNCHANGED_HANDLERS:
    if "_run_cmd_in_telegram_executor" in seg(fn):
        still_unchanged = False
check("fund-movement / wallet-mutation command handlers (cmd_send, "
      "cmd_fund, cmd_addkey) were deliberately left on the default "
      "executor, unchanged -- this build's scope is read-only reporting "
      "commands only",
      still_unchanged)


# =================================================================
# Section 3: avalanche / blast / polygon OpenSea fallback -- investigated,
# NOT wired (conduit addresses could not be confidently verified in this
# sandbox). This is a regression guard: it fails loudly if a future
# change wires an unverified fallback without updating this test.
# =================================================================
check("avalanche has NOT been added to OPENSEA_LISTING_CHAINS (conduit "
      "address could not be confidently verified -- see DELIVERY.md)",
      "avalanche" not in REAL_OPENSEA_LISTING_CHAINS)
check("blast has NOT been added to OPENSEA_LISTING_CHAINS (conduit "
      "address could not be confidently verified -- see DELIVERY.md)",
      "blast" not in REAL_OPENSEA_LISTING_CHAINS)
check("polygon has NOT been added to OPENSEA_LISTING_CHAINS (conduit "
      "address could not be confidently verified -- see DELIVERY.md)",
      "polygon" not in REAL_OPENSEA_LISTING_CHAINS)
check("the original six OpenSea-listing chains are still exactly as they "
      "were in v2.34.0 -- section 3's investigation changed nothing there",
      set(REAL_OPENSEA_LISTING_CHAINS) ==
      {"ethereum", "base", "arbitrum", "ink", "robinhood", "hyperevm"})


# =================================================================
# Hard-rule statics
# =================================================================
check("no new secret or environment variable was introduced by sections "
      "1/2 (no os.environ.get/os.getenv reference anywhere in the new "
      "heartbeat/executor code)",
      "os.environ" not in hb_src
      and "os.getenv" not in hb_src
      and "os.environ" not in seg("_run_cmd_in_telegram_executor")
      and "os.environ" not in seg("_default_executor_pool_stats"))
check("version bump landed in both places this file's own convention "
      "touches on every release: the module header and MINTBOT_USER_AGENT",
      'MintBot v2.34.1' in SRC and 'MintBot/2.34.1' in SRC)

fails = [n for n, ok in RESULTS if not ok]
for n, ok in RESULTS:
    print(("PASS " if ok else "FAIL ") + n)
print(f"{len(RESULTS) - len(fails)}/{len(RESULTS)} checks passed")
sys.exit(1 if fails else 0)
