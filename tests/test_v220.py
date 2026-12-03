"""v2.20.0 checks: calldata mint (hex/value validation, flag
splitting, per-wallet simulate-before-arm, free-only guard), /wlcheck
(formatting, never the mint-build endpoint, public-sale and non-
OpenSea handling), and the guided-flow spinner (starts, stops before
the result, never touches the fire path). Functions are lifted out
of mintbot.py with ast and run against fakes.
Run: python tests/test_v220.py   (or set MINTBOT_DIR)."""
import ast
import asyncio
import os
import re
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


# ---------------------------------------------------------------- pure helpers
ns1 = {"re": re, "Web3": FakeWeb3}
lift(ns1, "_split_calldata_positional", "_validate_calldata_hex", "_validate_calldata_value")
for a in TREE.body:
    if isinstance(a, ast.Assign) and any(isinstance(t, ast.Name) and t.id in
                                         ("_CALLDATA_VALUE_FLAGS", "_CALLDATA_BOOL_FLAGS") for t in a.targets):
        exec(ast.get_source_segment(SRC, a), ns1)

split_pos = ns1["_split_calldata_positional"]
check("split: flags interspersed are removed, positionals kept in order",
      split_pos(["robinhood", "--wallets", "1,2", "0x" + "a" * 40, "0xdead",
                 "0.01", "in5m", "--wait-open"])
      == ["robinhood", "0x" + "a" * 40, "0xdead", "0.01", "in5m"])
check("split: --max-fee and its value removed together",
      split_pos(["robinhood", "0x" + "a" * 40, "0xdead", "--max-fee", "0.001"])
      == ["robinhood", "0x" + "a" * 40, "0xdead"])
check("split: no flags, nothing removed",
      split_pos(["robinhood", "0x" + "a" * 40, "0xdead"]) == ["robinhood", "0x" + "a" * 40, "0xdead"])

val_hex = ns1["_validate_calldata_hex"]
check("hex: valid selector-only calldata accepted", val_hex("0xa0712d68") == ("0xa0712d68", None))
check("hex: mixed-case normalised to lowercase", val_hex("0xA0712D68")[0] == "0xa0712d68")
check("hex: missing 0x refused", val_hex("a0712d68")[1] is not None and val_hex("a0712d68")[0] is None)
check("hex: odd number of hex chars refused", val_hex("0xa0712d6")[1] is not None)
check("hex: non-hex characters refused", val_hex("0xzzzzzzzz")[1] is not None)
check("hex: fewer than 4 bytes refused", val_hex("0xabcd")[1] is not None)
check("hex: empty calldata refused", val_hex("0x")[1] is not None)

val_val = ns1["_validate_calldata_value"]
check("value: missing defaults to 0", val_val(None) == (0, None))
check("value: empty string defaults to 0", val_val("") == (0, None))
check("value: a positive ETH string parses to wei", val_val("0.01") == (10 ** 16, None))
check("value: negative refused", val_val("-0.01")[1] is not None)
check("value: garbage refused", val_val("not-a-number")[1] is not None)

# ---------------------------------------------------------------- _arm_calldata_job
NFT = "0x" + "11" * 20
W1, W2 = "0x" + "aa" * 20, "0x" + "bb" * 20
sim_results = {}


def fake_simulate(w3, wallet, to, data, value=0):
    return sim_results.get(wallet, True)


created_tasks = []


def fake_create_task(coro):
    coro.close()
    created_tasks.append("task")
    return object()


async def fake_run_job_guarded(app, jid):
    pass


class FakeEth:
    def get_code(self, addr):
        return b"\\x60\\x60"


class FakeW3:
    eth = FakeEth()

    def from_wei(self, v, unit):
        return float(v) / 10 ** 18


jobs_store = {}
saved_calls = []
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


async def _run_sync(f, *a, **k):
    return f(*a, **k)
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


sim_results.clear()
text = run(arm_calldata(None, mk_job(0), 1))
jid1 = next(iter(jobs_store))
check("free job: armed on the first try with both wallets",
      f"Job #{jid1} armed" in text and "free calldata mint" in text
      and jobs_store[jid1]["status"] == "scheduled")
check("armed message shows target, chain, value and a calldata hash",
      "Target:" in text and "Chain:" in text and "Value:" in text and "keccak" in text)
check("free job's task is created (fires through the normal run_job path)",
      jobs_store[jid1].get("task") is not None or created_tasks)

sim_results.clear()
sim_results[W1] = False
text2 = run(arm_calldata(None, mk_job(0), 1))
jid2 = next(iter(jobs_store))
check("one wallet's simulation reverts: armed with only the other wallet",
      jobs_store[jid2]["wallets"] == [W2] and "Skipped" in text2
      and "reverts on-chain right now" in text2)

sim_results.clear()
sim_results[W1] = False
sim_results[W2] = False
before_ids = set()
text3 = run(arm_calldata(None, mk_job(0), 1))
check("every wallet reverts: refused, job never created",
      "NOT armed" in text3 and not jobs_store)

sim_results.clear()
text4 = run(arm_calldata(None, mk_job(10 ** 16), 1))
jid4 = next(iter(jobs_store))
check("a nonzero value parks the job as needs-confirm, never auto-armed",
      jobs_store[jid4]["status"] == "needs-confirm" and "PAID" in text4
      and f"/confirm {jid4}" in text4)

# ---------------------------------------------------------------- arm_job dispatch
arm_src = seg("arm_job")
check("arm_job dispatches mode 'calldata' to _arm_calldata_job",
      'if job.get("mode") == "calldata":' in arm_src
      and "_arm_calldata_job(app, job, chat_id)" in arm_src)
check("the calldata dispatch runs after the hard double-arm block",
      arm_src.index("find_duplicate_jobs") < arm_src.index('"calldata"'))

rearm_src = seg("rearm_entry")
check("rearm_entry explains instead of silently mis-arming a calldata job",
      'job.get("mode") == "calldata"' in rearm_src and "doesn't go through the" in rearm_src
      and "guided flow" in rearm_src and "/mintcalldata" in rearm_src)

cmd_src = seg("cmd_mintcalldata")
check("cmd_mintcalldata is owner-gated", "_owner_only" in cmd_src)
check("cmd_mintcalldata reuses the hard double-arm block with a Replace button",
      "find_duplicate_jobs" in cmd_src and "_dup_ui_markup" in cmd_src)

# ---------------------------------------------------------------- /wlcheck
ns3 = {"wallet_label": lambda ws, w: "wallet 1" if w["address"] == W1 else "wallet 2"}
lift(ns3, "_wlcheck_format")
for a in TREE.body:
    if isinstance(a, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "WLCHECK_ICONS" for t in a.targets):
        exec(ast.get_source_segment(SRC, a), ns3)
drop = {"collection_name": "Frost Hood", "collection_slug": "frosthood"}
stage = {"label": "GTD", "stage_type": "allow_list", "uuid": "u1"}
wallets = [{"address": W1}, {"address": W2}]
result = {W1: ["eligible", ""], W2: ["ineligible", "not on the allowlist for this stage"]}
text = ns3["_wlcheck_format"](drop, stage, wallets, result)
check("wlcheck format: eligible wallet shown with a checkmark", "\u2705" in text and "wallet 1: eligible" in text)
check("wlcheck format: ineligible wallet shown with its reason",
      "\u274c" in text and "ineligible (not on the allowlist for this stage)" in text)
check("wlcheck format: a wallet missing from the result reads as unknown",
      "unknown" in ns3["_wlcheck_format"](drop, stage, [{"address": "0x" + "cc" * 20}], {}))

wl_src = seg("cmd_wlcheck")
check("cmd_wlcheck never calls the mint-build endpoint",
      "opensea_build_mint" not in wl_src and "opensea_check_eligibility" not in wl_src)
check("cmd_wlcheck uses the internal eligibility query, not a build",
      "_internal_eligibility_for_job" in wl_src)
check("cmd_wlcheck reports a public-sale stage as having no allowlist",
      '"public_sale"' in wl_src and "no " in wl_src and "allowlist" in wl_src)
check("cmd_wlcheck reports non-OpenSea drops plainly",
      "_resolve_opensea_drop" in wl_src and "only works for OpenSea-hosted" in wl_src)
check("cmd_wlcheck is owner-gated and read-only (no save_jobs, no arm_job)",
      "_owner_only" in wl_src and "arm_job" not in wl_src and "save_jobs" not in wl_src)

# ---------------------------------------------------------------- button feel
ns4 = {"asyncio": asyncio}


class SetBag(set):
    pass
ns4["_BACKGROUND_TASKS"] = SetBag()
lift(ns4, "_draft", "_flow_show", "_setup_status", "_setup_status_done")
for a in TREE.body:
    if isinstance(a, ast.Assign) and any(isinstance(t, ast.Name) and t.id in
                                         ("_SPINNER_FRAMES", "SETUP_SPIN_FRAMES", "SETUP_SPIN_DELAY_SECS")
                                         for t in a.targets):
        exec(ast.get_source_segment(SRC, a), ns4)
ns4["SETUP_SPIN_DELAY_SECS"] = 0.01  # keep the test fast


# (v2.20.2) _setup_status now edits the flow's one message via
# _flow_show instead of sending its own, so the fake here is a
# callback-query update whose query.message is the thing animated,
# matching how the real guided-flow handlers call it.
class FakeMsg:
    def __init__(self, chat_id=1, message_id=1):
        self.texts = []
        self.chat_id = chat_id
        self.message_id = message_id

    async def reply_text(self, text, reply_markup=None):
        self.texts.append(text)
        return self

    async def edit_text(self, text, reply_markup=None):
        self.texts.append(text)
        return self


class FakeQuery:
    def __init__(self, msg):
        self.message = msg

    async def edit_message_text(self, text, reply_markup=None):
        self.message.texts.append(text)
        return self.message


class FakeUpdate:
    def __init__(self, msg):
        self.callback_query = FakeQuery(msg)


class FakeCtx:
    def __init__(self):
        self.user_data = {}


async def spin_scenario():
    msg = FakeMsg()
    upd = FakeUpdate(msg)
    ctx = FakeCtx()
    status = await ns4["_setup_status"](upd, ctx, "Checking the contract before I arm this...")
    await asyncio.sleep(0.03)
    frames_mid = len(msg.texts)
    await ns4["_setup_status_done"](status)
    await asyncio.sleep(0.05)
    frames_after = len(msg.texts)
    return frames_mid, frames_after


mid, after = run(spin_scenario())
check("the status message is sent, then animated with at least one more frame",
      mid >= 2)
check("the animation stops once _setup_status_done is awaited (no frames added after)",
      after == mid)


class DyingQuery:
    def __init__(self):
        self.message = self

    async def edit_message_text(self, *a, **k):
        raise RuntimeError("telegram down")

    async def reply_text(self, *a, **k):
        raise RuntimeError("telegram down")


class DyingUpdate:
    def __init__(self):
        self.callback_query = DyingQuery()


check("a failed send is handled, not raised",
      run(ns4["_setup_status"](DyingUpdate(), FakeCtx(), "x")) is None)
check("_setup_status_done on None is a no-op", run(ns4["_setup_status_done"](None)) is None)

# (v2.23.0) _fire_send_round/_fire_wait_round were superseded by
# _fire_wallet_cycle -- same check, updated name, assertion itself
# unchanged.
for fname in ("run_job", "run_job_guarded", "_fire_wallet_cycle",
              "_send_wallet_attempt_impl", "build_and_send", "_presign_public_wallets"):
    fsrc = seg(fname)
    check(f"{fname} never calls the setup-flow spinner",
          "_setup_status(" not in fsrc and "_setup_status_done(" not in fsrc)

for fname in ("confirm_picked", "elig_picked", "dup_picked"):
    fsrc = seg(fname)
    # "First" means before any owner check or slow work, not a fixed
    # character offset (docstrings vary in length): right after the
    # def line and the query = update.callback_query line.
    body_start = fsrc.index(":", fsrc.index("async def")) + 1
    rest = fsrc[body_start:]
    check(f"{fname} still answers the callback query before the owner check",
          "await query.answer()" in fsrc
          and rest.index("await query.answer()") < rest.index("_owner_only"))

fails = [n for n, ok in RESULTS if not ok]
for n, ok in RESULTS:
    print(("PASS " if ok else "FAIL ") + n)
print(f"{len(RESULTS) - len(fails)}/{len(RESULTS)} checks passed")
sys.exit(1 if fails else 0)
