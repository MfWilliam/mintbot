"""v2.18.0 checks: /newwallet n, /fund planning, low-balance tags,
/stats, per-job feed wake, warm slots, /showkey private-only.
Functions are lifted out of mintbot.py with ast and run on fakes.
Run: python tests/test_v2180.py   (or set MINTBOT_DIR)."""
import ast, asyncio, contextvars, os, re, sys, time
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
FDEFS = {}
for n in ast.walk(TREE):
    if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
        FDEFS.setdefault(n.name, n)
RESULTS = []


def check(name, cond):
    RESULTS.append((name, bool(cond)))


def lift(ns, *names):
    exec("\n\n".join(ast.get_source_segment(SRC, FDEFS[n]) for n in names), ns)


W = [{"address": f"0x{i:040x}", "source": "generated", "alias": None} for i in range(1, 7)]
ns = {"re": re, "time": time, "datetime": datetime, "timezone": timezone,
      "timedelta": timedelta, "BUSY_WINDOW_SECS": 120, "LOW_BALANCE_MINTS": 2,
      "jobs": {}, "_redact_rpc_url": lambda u: u, "_job_sort_time": lambda j: j.get("finished_utc", ""),
      "_parse_start_utc": lambda v: datetime.fromisoformat(v) if v else None,
      "_job_minted_tokens": lambda job: []}
lift(ns, "_parse_wallet_picks", "_fund_amounts", "_classify_low", "_source_busy",
     "_job_metrics", "_median", "_fmt_ms", "_stats_text")
for a in TREE.body:
    if isinstance(a, ast.Assign) and any(isinstance(t, ast.Name) and t.id in
                                         ("_RPC_ACCEPT_RE", "_STAGES_TOTAL_RE",
                                          "_RPC_ACCEPT_W_RE", "_STAGES_W_RE") for t in a.targets):
        exec(ast.get_source_segment(SRC, a), ns)

pk = ns["_parse_wallet_picks"]
check("picks: all", pk("all", W) == W)
check("picks: list and range", pk("2,4-5", W) == [W[1], W[3], W[4]])
check("picks: reversed range", pk("5-4", W) == [W[3], W[4]])
check("picks: out of range is refused", pk("7", W) is None and pk("x", W) is None)

fa = ns["_fund_amounts"]
bals = {W[1]["address"]: 100, W[2]["address"]: 300, W[3]["address"]: 0}
plan = fa(300, bals, [W[1], W[2], W[3]])
check("fund tops up only what is missing", plan == [(W[1], 200), (W[3], 300)])

cl = ns["_classify_low"]
tags = cl({"a": 50, "b": 150, "c": 400, "d": None}, 100)
check("low tags: <1 mint, 1 mint, fine, unknown",
      tags == {"a": "cannot pre-sign a mint", "b": "enough for 1 mint"})

now = datetime.now(timezone.utc)
ns["jobs"] = {1: {"chain": "robinhood", "status": "scheduled", "wallets": [W[0]["address"]],
                  "start_utc": (now + timedelta(seconds=60)).isoformat()},
              2: {"chain": "robinhood", "status": "scheduled", "wallets": [W[1]["address"]],
                  "start_utc": (now + timedelta(hours=2)).isoformat()},
              3: {"chain": "base", "status": "firing", "wallets": [W[2]["address"]]}}
sb = ns["_source_busy"]
check("fund refused when wallet 1's job fires within 2 min", sb("robinhood", W[0]["address"]) == 1)
check("a job 2h away does not block", sb("robinhood", W[1]["address"]) is None)
check("a firing job blocks on its own chain only",
      sb("base", W[2]["address"]) == 3 and sb("robinhood", W[2]["address"]) is None)

ns["jobs"] = {
    3: {"status": "done", "name": "sample", "finished_utc": "2026-12-02T06:45:00",
        "rpc_result_lines": ["[rpc-result] job #3 wallet 1 try 0 endpoint=https://sequencer.mainnet.chain.robinhood.com result=accepted latency_ms=106.8 warm=1",
                             "[rpc-result] job #3 wallet 1 try 0 endpoint=https://robinhood-mainnet.g.alchemy.com result=accepted latency_ms=181.0 warm=1"],
        "fire_stages_lines": ["[fire-stages] job #3 wallet 1 try 0 states=0.0ms total=0.9ms"],
        "block_ts_minus_start": [{"wallet": 1, "block": 121218124, "delta_seconds": 0}]},
    4: {"status": "done", "name": "next", "finished_utc": "2026-12-03T06:45:00",
        "fire_metrics": [{"wallet": 1, "open_to_send_ms": 1.2, "open_to_accept_ms": 110.0,
                          "accepted_via": "https://sequencer.mainnet.chain.robinhood.com",
                          "block": 5, "pos": 1, "minted": True}],
        "block_ts_minus_start": [{"wallet": 1, "block": 5, "delta_seconds": 1}]},
    5: {"status": "scheduled"}}
jm = ns["_job_metrics"](ns["jobs"][3])
check("old job read from saved lines",
      jm[0]["open_to_accept_ms"] == 106.8 and "sequencer" in jm[0]["accepted_via"]
      and jm[0]["open_to_send_ms"] == 0.9 and jm[0]["delta_s"] == 0)
st = ns["_stats_text"](10)
check("stats lists newest first", st.index("#4") < st.index("#3"))
check("stats medians and same-second share",
      "Minted: 2/2" in st and "Landed in the open second: 1/2" in st
      and "Median position in block: 1" in st and "sequencer.mainnet.chain.robinhood.com x2" in st)
ns["jobs"] = {}
check("stats with no data says so", "No fired mints" in ns["_stats_text"](10))

# ---- per-job wake event (ContextVar)
ns2 = {"asyncio": asyncio, "_WAKE_EVENT_CV": contextvars.ContextVar("t", default=None)}
lift(ns2, "_sleep_or_wake")


async def _wake_test():
    cv = ns2["_WAKE_EVENT_CV"]
    a_ev, b_ev = asyncio.Event(), asyncio.Event()
    woke = {}

    async def job(name, ev):
        cv.set(ev)
        t0 = time.monotonic()
        await ns2["_sleep_or_wake"](2.0)
        woke[name] = time.monotonic() - t0

    ta = asyncio.create_task(job("a", a_ev))
    tb = asyncio.create_task(job("b", b_ev))
    await asyncio.sleep(0.05)
    a_ev.set()
    await asyncio.sleep(0.05)
    b_ev.set()
    await asyncio.gather(ta, tb)
    return woke, a_ev.is_set(), b_ev.is_set()

woke, a_set, b_set = asyncio.run(_wake_test())
check("each job wakes on its own event", woke["a"] < 0.5 and woke["b"] < 0.5)
check("a wake clears only that job's event", not a_set and not b_set)

# ---- /showkey private only
replies = []


class Msg:
    async def reply_text(self, t, **k):
        replies.append(t)


class Chat:
    def __init__(self, kind):
        self.type = kind


class Upd:
    def __init__(self, kind):
        self.message = Msg()
        self.effective_chat = Chat(kind)


class Ctx:
    args = ["2"]


async def _owner_ok(u):
    return True
ns3 = {"_owner_only": _owner_ok, "load_wallets": lambda: [
    {"address": "0x1", "source": "primary", "private_key": "k1"},
    {"address": "0x2", "source": "generated", "private_key": "SECRETKEY"}]}
ns3["Update"] = ns3["ContextTypes"] = type("X", (), {"DEFAULT_TYPE": None})
lift(ns3, "cmd_showkey")
asyncio.run(ns3["cmd_showkey"](Upd("group"), Ctx()))
check("/showkey refuses in a group", "private chat" in replies[-1] and "SECRETKEY" not in replies[-1])
asyncio.run(ns3["cmd_showkey"](Upd("private"), Ctx()))
check("/showkey still works in a DM", "SECRETKEY" in replies[-1])

# ---- source-level checks
check("warm cap raised to 10", "WARM_SLOTS_MAX = 10" in SRC
      and "min(int(slots), 4)" not in SRC)
check("no job uses the old global wake event",
      "global _wait_wake_event" not in SRC and "ev = _wait_wake_event" not in SRC)
app_src = ast.get_source_segment(SRC, FDEFS["_build_app"])
check("new commands registered", all(f'CommandHandler("{c}"' in app_src
                                     for c in ("fund", "lowcheck", "stats")))
check("daily balance loop started", "_daily_balance_loop(app)" in app_src)
check("fire metrics saved for /stats", 'job["fire_metrics"] = _metrics' in SRC)
gj = ast.get_source_segment(SRC, FDEFS["run_job_guarded"])
check("post-job balance check runs after a fire", "_post_job_balance_check" in gj)

fails = [n for n, ok in RESULTS if not ok]
for n, ok in RESULTS:
    print(("PASS " if ok else "FAIL ") + n)
print(f"{len(RESULTS) - len(fails)}/{len(RESULTS)} checks passed")
sys.exit(1 if fails else 0)
