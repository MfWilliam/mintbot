"""v2.20.1 checks: --wait-open on /mintcalldata arms despite a
reverting simulation (letting the wait loop poll it open), a non-
wait-open job still refuses in that case, and --selector is no
longer a recognised /mintcalldata flag. Functions are lifted out of
mintbot.py with ast and run against fakes.
Run: python tests/test_v2201.py   (or set MINTBOT_DIR)."""
import ast
import asyncio
import os
import sys
from datetime import datetime, timezone, timedelta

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


def lift(ns, *names):
    exec("\n\n".join(seg(n) for n in names), ns)


def run(c):
    return asyncio.run(c)


class FakeWeb3:
    @staticmethod
    def to_wei(v, unit):
        return int(round(float(v) * 10 ** 18))

    @staticmethod
    def from_wei(v, unit):
        return float(v) / 10 ** 18

    @staticmethod
    def to_checksum_address(a):
        return a

    @staticmethod
    def keccak(hexstr=None, text=None):
        h = (hexstr or text or "")

        class _H:
            def hex(self):
                return "0xkeccak" + h[-8:]
        return _H()


# ---------------------------------------------------------------- Fix 2: --selector removed
ns0 = {}
for a in TREE.body:
    if isinstance(a, ast.Assign) and any(isinstance(t, ast.Name) and t.id in
                                         ("_CALLDATA_VALUE_FLAGS", "_CALLDATA_BOOL_FLAGS") for t in a.targets):
        exec(ast.get_source_segment(SRC, a), ns0)
check("--selector is no longer in the bool-flag list", "--selector" not in ns0["_CALLDATA_BOOL_FLAGS"])
check("--wait-open and --send are still recognised", ns0["_CALLDATA_BOOL_FLAGS"] == ("--wait-open", "--send"))

ns1 = {"re": __import__("re"), "Web3": FakeWeb3, **ns0}
lift(ns1, "_split_calldata_positional")
split_pos = ns1["_split_calldata_positional"]
check("--selector with a following value is NOT swallowed: both become positionals",
      split_pos(["robinhood", "0x" + "a" * 40, "0xdead", "--selector", "0xa0712d68"])
      == ["robinhood", "0x" + "a" * 40, "0xdead", "--selector", "0xa0712d68"])
check("real flags are still stripped correctly with --selector gone from the list",
      split_pos(["robinhood", "0x" + "a" * 40, "0xdead", "--wait-open", "--send"])
      == ["robinhood", "0x" + "a" * 40, "0xdead"])

cmd_src = seg("cmd_mintcalldata")
check("cmd_mintcalldata's usage text never mentions --selector", "--selector" not in cmd_src)
check("the module no longer reads --selector for /mintcalldata anywhere in that function",
      '"--selector" in args' not in cmd_src)

# ---------------------------------------------------------------- Fix 1: --wait-open arms despite a revert
NFT = "0x" + "11" * 20
W1, W2 = "0x" + "aa" * 20, "0x" + "bb" * 20
sim_results = {}


def fake_simulate(w3, wallet, to, data, value=0):
    return sim_results.get(wallet, True)


def fake_create_task(coro):
    coro.close()
    return object()


async def fake_run_job_guarded(app, jid):
    pass


class FakeEth:
    def get_code(self, addr):
        return b"\x60\x60"


class FakeW3:
    eth = FakeEth()

    def from_wei(self, v, unit):
        return float(v) / 10 ** 18


jobs_store = {}
saved_calls = []


async def _run_sync(f, *a, **k):
    return f(*a, **k)


ns2 = {"asyncio": type("A", (), {
           "to_thread": staticmethod(lambda f, *a, **k: _run_sync(f, *a, **k)),
           "create_task": staticmethod(fake_create_task)}),
       "get_w3": lambda c: FakeW3(), "Web3": FakeWeb3,
       "_redact_urls_in_text": lambda t: t,
       "collection_name": lambda w3, c: "Test Collection",
       "load_wallets": lambda: [{"address": W1, "private_key": "k1"},
                                {"address": W2, "private_key": "k2"}],
       "wallet_label": lambda ws, w: "wallet 1" if w["address"] == W1 else "wallet 2",
       "_simulate": fake_simulate, "CHAINS": {"robinhood": {"name": "Robinhood Chain",
                                                            "chain_id": 4663}},
       "fmt_time": lambda dt: dt.strftime("%H:%M"), "datetime": datetime, "timezone": timezone,
       "_fee_caps_line": lambda job: "", "_next_id": [1], "jobs": jobs_store,
       "run_job_guarded": fake_run_job_guarded,
       "save_jobs": lambda: saved_calls.append("saved")}
lift(ns2, "_arm_calldata_job")
arm_calldata = ns2["_arm_calldata_job"]


def mk_job(value_wei=0, wallets=None, wait_open=False):
    jobs_store.clear()
    return {"chain": "robinhood", "contract": NFT, "mint_data": "0xa0712d68",
            "price_wei": str(value_wei), "price_eth": value_wei / 10 ** 18,
            "qty": 1, "selector": "0xa0712d68", "start_utc":
            (datetime.now(timezone.utc) + timedelta(seconds=30)).isoformat(),
            "wait_open": wait_open, "wallets": wallets, "status": "scheduled",
            "autosend": False, "result": "", "max_fee_wei": None,
            "max_total_wei": None, "mode": "calldata"}


# every wallet reverts right now, no --wait-open: still refused
sim_results.clear()
sim_results[W1] = False
sim_results[W2] = False
text = run(arm_calldata(None, mk_job(0, wait_open=False), 1))
check("no --wait-open, everything reverts: still refused, nothing armed",
      "NOT armed" in text and not jobs_store)

# every wallet reverts right now, WITH --wait-open: now arms
sim_results.clear()
sim_results[W1] = False
sim_results[W2] = False
text2 = run(arm_calldata(None, mk_job(0, wait_open=True), 1))
jid = next(iter(jobs_store), None)
check("--wait-open, everything reverts: arms anyway, both wallets picked",
      jid is not None and jobs_store[jid]["status"] == "scheduled"
      and set(jobs_store[jid]["wallets"]) == {W1, W2})
check("the armed message still says it is watching, not failed",
      "armed" in text2.lower() and "Watching from" in text2)

# --wait-open, one wallet reverts, one doesn't: both still armed (no skip note)
sim_results.clear()
sim_results[W1] = False
text3 = run(arm_calldata(None, mk_job(0, wait_open=True), 1))
jid3 = next(iter(jobs_store), None)
check("--wait-open with a mixed sim result: every wallet is still armed, none skipped",
      jid3 is not None and set(jobs_store[jid3]["wallets"]) == {W1, W2}
      and "Skipped" not in text3)

# no --wait-open, one wallet reverts: that one is skipped, the other still arms (unchanged)
sim_results.clear()
sim_results[W1] = False
text4 = run(arm_calldata(None, mk_job(0, wait_open=False), 1))
jid4 = next(iter(jobs_store), None)
check("no --wait-open, one wallet reverts: that one skipped, the healthy one still armed",
      jid4 is not None and jobs_store[jid4]["wallets"] == [W2] and "Skipped" in text4)

# a nonzero value still parks as needs-confirm regardless of wait_open (free-only guard unchanged)
sim_results.clear()
text5 = run(arm_calldata(None, mk_job(10 ** 16, wait_open=True), 1))
jid5 = next(iter(jobs_store), None)
check("free-only guard unchanged: a paid --wait-open job still parks as needs-confirm",
      jid5 is not None and jobs_store[jid5]["status"] == "needs-confirm" and "PAID" in text5)

arm_src = seg("_arm_calldata_job")
check("the fix is scoped to the sim-refusal branch only, nothing else keys off wait_open there",
      arm_src.count('job.get("wait_open")') >= 1 and 'sim is False and not wait_open' in arm_src)

fails = [n for n, ok in RESULTS if not ok]
for n, ok in RESULTS:
    print(("PASS " if ok else "FAIL ") + n)
print(f"{len(RESULTS) - len(fails)}/{len(RESULTS)} checks passed")
sys.exit(1 if fails else 0)
