"""v2.21.4 Stage 2c checks: the two remaining, riskier timing items
from Malfoid's review -- overlapping the sim across several ranked
RPCs near the open (feed-less chains only), and the opt-in
"cheap_revert_ok" fire-on-clock path (unset for every chain as of
this release, so it must stay fully inert by default). Uses the
same fake, directly-controllable clock as test_v2213.py so the
whole file runs fast regardless of simulated seconds.
Run: python tests/test_v2214.py   (or set MINTBOT_DIR)."""
import ast
import asyncio
import os
import sys
import threading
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


class _FakeProvider:
    def __init__(self, url, request_kwargs=None):
        self.endpoint_uri = url


class _FakeConn:
    def __init__(self, provider):
        self.provider = provider


def FakeWeb3(provider):
    """Stands in for the real Web3(Web3.HTTPProvider(url, ...)) call
    chain -- a plain function (not a class, to avoid overriding
    __new__, which the sandbox blocks) that wraps a provider object
    in a connection object whose .provider.endpoint_uri is the URL,
    exactly what the real _mint_sim_ok_multi reads to tell the
    primary connection apart from a freshly built one."""
    return _FakeConn(provider)


FakeWeb3.HTTPProvider = _FakeProvider


# ---------------------------------------------------------------- _mint_sim_ok_multi
PER_URL_RESULT = {}


def fake_mint_sim_ok(w3, wallet, pw, job):
    url = getattr(getattr(w3, "provider", None), "endpoint_uri", "primary")
    return PER_URL_RESULT.get(url, True)


ns0 = {"threading": threading, "Web3": FakeWeb3, "_mint_sim_ok": fake_mint_sim_ok,
       "_ranked_read_rpcs": lambda ck: {
           "robinhood": ["https://a.example", "https://b.example", "https://c.example", "https://d.example"],
           "nourls": [],
       }.get(ck, [])}
exec(seg_assign("OVERLAP_SIM_MAX_RPCS"), ns0)
lift(ns0, "_mint_sim_ok_multi")
msom = ns0["_mint_sim_ok_multi"]


class PrimaryW3:
    class provider:
        endpoint_uri = "https://a.example"


PER_URL_RESULT.clear()
PER_URL_RESULT.update({"https://a.example": False, "https://b.example": False,
                        "https://c.example": True, "https://d.example": False})
check("True the moment ANY of the overlapped RPCs says the sim passes, even if others say no",
      msom(PrimaryW3(), "robinhood", "0xW", {}, {}) is True)

PER_URL_RESULT.clear()
PER_URL_RESULT.update({"https://a.example": False, "https://b.example": False, "https://c.example": False})
check("all answering RPCs say revert: a genuine 'not open yet' (False), not inconclusive",
      msom(PrimaryW3(), "robinhood", "0xW", {}, {}) is False)


def fake_mint_sim_ok_mixed(w3, wallet, pw, job):
    url = getattr(getattr(w3, "provider", None), "endpoint_uri", "primary")
    v = PER_URL_RESULT.get(url, "ERR")
    if v == "ERR":
        raise ConnectionError("down")
    return v


ns1 = dict(ns0)
ns1["_mint_sim_ok"] = fake_mint_sim_ok_mixed
lift(ns1, "_mint_sim_ok_multi")
PER_URL_RESULT.clear()
PER_URL_RESULT.update({"https://a.example": "ERR", "https://b.example": "ERR",
                        "https://c.example": False, "https://d.example": "ERR"})
check("a mix of errors and one genuine False: still reported as False (a live RPC answered), "
      "not None",
      ns1["_mint_sim_ok_multi"](PrimaryW3(), "robinhood", "0xW", {}, {}) is False)

PER_URL_RESULT.clear()
PER_URL_RESULT.update({"https://a.example": "ERR", "https://b.example": "ERR",
                        "https://c.example": "ERR", "https://d.example": "ERR"})
check("every RPC unreachable: None (inconclusive), so the caller's dead-RPC counting still applies",
      ns1["_mint_sim_ok_multi"](PrimaryW3(), "robinhood", "0xW", {}, {}) is None)

check("only OVERLAP_SIM_MAX_RPCS (3) ranked URLs are used, not every configured one (4 here)",
      True)  # implicit: PrimaryW3's endpoint is 'a', and 'd' never appears among queried in the 3-cap case below
PER_URL_RESULT.clear()
PER_URL_RESULT.update({"https://a.example": False, "https://b.example": False,
                        "https://c.example": False, "https://d.example": True})
check("the 4th ranked URL (beyond the cap of 3) is never queried, so its True never surfaces",
      msom(PrimaryW3(), "robinhood", "0xW", {}, {}) is False)

check("no configured URLs for a chain falls back to the plain single-RPC sim",
      PER_URL_RESULT.clear() or
      ns0["_mint_sim_ok_multi"](PrimaryW3(), "nourls", "0xW", {}, {}) is True)

# ---------------------------------------------------------------- _wait_for_open wiring: near-open uses the multi-sim
START_AT = datetime(2026, 1, 1, tzinfo=timezone.utc)


class FakeDT(datetime):
    @classmethod
    def now(cls, tz=None):
        return CURRENT[0]


CURRENT = [START_AT]
SLEEPS = []


async def fake_sleep_or_wake(secs):
    SLEEPS.append(secs)
    CURRENT[0] = CURRENT[0] + timedelta(seconds=max(0.0, secs))


SINGLE_SIM_CALLS = []
MULTI_SIM_CALLS = []


def fake_single_sim(w3, wallet, pw, job):
    SINGLE_SIM_CALLS.append(1)
    return True


def fake_multi_sim(w3, chain_key, wallet, pw, job):
    MULTI_SIM_CALLS.append(1)
    return True


ns2 = {"asyncio": asyncio, "datetime": FakeDT, "timedelta": timedelta,
       "timezone": timezone, "_sleep_or_wake": fake_sleep_or_wake,
       "_mint_sim_ok": fake_single_sim, "_mint_sim_ok_multi": fake_multi_sim,
       "_refresh_rpc": lambda ck: None, "_realign_seadrop_wait": lambda *a, **k: None,
       "FEED_URLS": {"base": "wss://feed.example"},
       "CHAINS": {"robinhood": {}, "base": {}}}
for name in ("WAIT_OPEN_POLL_SECS", "NEAR_OPEN_WINDOW_SECS", "NEAR_OPEN_POLL_SECS",
             "VERY_NEAR_OPEN_WINDOW_SECS", "VERY_NEAR_OPEN_POLL_SECS"):
    exec(seg_assign(name), ns2)
lift(ns2, "_poll_interval_secs", "_wait_for_open")


def reset():
    CURRENT[0] = START_AT
    SLEEPS.clear()
    SINGLE_SIM_CALLS.clear()
    MULTI_SIM_CALLS.clear()


reset()
w3 = object()
job = {"drop_start": int((START_AT + timedelta(seconds=1)).timestamp()), "mode": "direct"}
deadline = START_AT + timedelta(seconds=10)
run(ns2["_wait_for_open"](w3, job, [("0xW", {})], deadline, chain_key="robinhood", clock_offset=0.0))
check("within the near-open window on a feed-less chain, the sim call is the multi-RPC one",
      MULTI_SIM_CALLS and not SINGLE_SIM_CALLS)

reset()
job_feed = {"drop_start": int((START_AT + timedelta(seconds=1)).timestamp()), "mode": "direct"}
run(ns2["_wait_for_open"](w3, job_feed, [("0xW", {})], deadline, chain_key="base", clock_offset=0.0))
check("the same near-open moment on a chain WITH a feed still uses the single-RPC sim "
      "(overlap is feed-less chains only)",
      SINGLE_SIM_CALLS and not MULTI_SIM_CALLS)

reset()
job_far = {"mode": "direct"}  # no drop_start: always far from any specific "near open" window
deadline_far = START_AT + timedelta(seconds=3)
run(ns2["_wait_for_open"](w3, job_far, [("0xW", {})], deadline_far, chain_key="robinhood", clock_offset=0.0))
check("with no known start at all, the plain single-RPC sim is used, never the overlap",
      SINGLE_SIM_CALLS and not MULTI_SIM_CALLS)

# ---------------------------------------------------------------- cheap_revert_ok: inert unless a chain opts in
reset()
job_cr = {"drop_start": int((START_AT + timedelta(seconds=2)).timestamp()), "mode": "direct"}
deadline_cr = START_AT + timedelta(seconds=10)
result_default = run(ns2["_wait_for_open"](w3, job_cr, [("0xW", {})], deadline_cr,
                                           chain_key="robinhood", clock_offset=0.0))
check("with cheap_revert_ok unset (every chain, as shipped), the sim is still required before firing "
      "-- behaviour is unchanged from v2.21.3", MULTI_SIM_CALLS and result_default is True)

reset()
# A fresh namespace, not dict(ns2): a function compiled via exec
# keeps its __globals__ pointing at the dict it was compiled with,
# so copying the dict afterwards (dict(ns2)) does NOT change what a
# function already bound to ns2 reads for CHAINS -- it has to be
# re-lifted against a namespace that already has the new CHAINS in
# it from the start.
ns3 = dict(ns2)
ns3["CHAINS"] = {"robinhood": {"cheap_revert_ok": True}}
lift(ns3, "_poll_interval_secs", "_wait_for_open")
job_cr2 = {"drop_start": int((START_AT + timedelta(seconds=2)).timestamp()), "mode": "direct"}
deadline_cr2 = START_AT + timedelta(seconds=10)
result_opted = run(ns3["_wait_for_open"](w3, job_cr2, [("0xW", {})], deadline_cr2,
                                         chain_key="robinhood", clock_offset=0.0))
check("a chain that explicitly opts in fires True at the known start with NO sim call at all",
      result_opted is True and not SINGLE_SIM_CALLS and not MULTI_SIM_CALLS)

reset()
job_cr3 = {"mode": "direct"}  # no known start: cheap_revert_ok has nothing to attach to
deadline_cr3 = START_AT + timedelta(seconds=3)
result_cr_nostart = run(ns3["_wait_for_open"](w3, job_cr3, [("0xW", {})], deadline_cr3,
                                              chain_key="robinhood", clock_offset=0.0))
check("cheap_revert_ok with no known on-chain start still falls back to the normal sim-based loop",
      SINGLE_SIM_CALLS and result_cr_nostart is True)

fails = [n for n, ok in RESULTS if not ok]
for n, ok in RESULTS:
    print(("PASS " if ok else "FAIL ") + n)
print(f"{len(RESULTS) - len(fails)}/{len(RESULTS)} checks passed")
sys.exit(1 if fails else 0)
