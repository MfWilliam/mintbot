"""v2.17.17 checks: restart-safe firing, crash guard, Telegram split,
/cancel while firing, ordered jobs.json saves, one call per poll,
pre-sign window re-read. Functions are lifted out of mintbot.py with
ast and run against fakes: no RPC, Telegram or web3 needed.
Run: python tests/test_v21717.py   (or set MINTBOT_DIR)."""
import ast, asyncio, hashlib, json, os, sys, threading, time
from datetime import datetime, timezone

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


class FakeWeb3:
    to_hex = staticmethod(lambda b: b if isinstance(b, str) else "0x" + bytes(b).hex())
    keccak = staticmethod(lambda b: hashlib.sha3_256(bytes(b)).digest())
    to_checksum_address = staticmethod(lambda a: a)


class Eth:
    def __init__(self, receipts, latest):
        self.receipts, self.latest = receipts, latest

    def get_transaction_receipt(self, h):
        if h in self.receipts:
            return self.receipts[h]
        raise TransactionNotFound("not found")

    def get_transaction_count(self, a, blk):
        return self.latest


class W3:
    def __init__(self, receipts, latest):
        self.eth = Eth(receipts, latest)


def _noop(*a, **k):
    return None


_real_time, _real_mono = time.time, time.monotonic


class FastTime:
    sleep = staticmethod(_noop)
    time = staticmethod(_real_time)
    monotonic = staticmethod(_real_mono)


async def _fast_sleep(x):
    return None


class FastAsyncio:
    gather = staticmethod(asyncio.gather)
    to_thread = staticmethod(asyncio.to_thread)
    sleep = staticmethod(_fast_sleep)
    CancelledError = asyncio.CancelledError


sent = []


async def fake_send_owner_text(app, chat_id, text, markup=None):
    sent.append((chat_id, text, markup))


finished = {}


def fake_mark_finished(job, status, result):
    job["status"] = status
    job["result"] = result
    finished[job.get("id")] = (status, result)


class TransactionNotFound(Exception):
    """Stand-in for web3.exceptions.TransactionNotFound (v2.21.0):
    the normal, non-error shape of "no receipt for this hash yet",
    which _late_receipt_check now tells apart from a real RPC error."""


ns = {"Web3": FakeWeb3, "json": json, "time": FastTime, "asyncio": FastAsyncio,
      "threading": threading, "datetime": datetime, "timezone": timezone,
      "TransactionNotFound": TransactionNotFound,
      "print": _noop, "_FEE_KEYS": ("gasPrice", "maxFeePerGas", "maxPriorityFeePerGas"),
      "PRESIGN_RECEIPT_TIMEOUT_SECS": 10, "TELEGRAM_CHUNK_CHARS": 4000,
      "CHAINS": {"robinhood": {"name": "Robinhood Chain", "explorer": "https://x"}},
      "token_id_from_receipt": lambda r: 42,
      "token_ids_from_receipt": lambda r, c=None, a=None: [42], "OWNER_ID": 1,
      "FINISHED_STATUSES": ("done", "failed", "cancelled"),
      "_redact_urls_in_text": lambda t: t, "_mark_finished": fake_mark_finished,
      "_send_owner_text": fake_send_owner_text, "_rearm_markup": lambda jid: "KB",
      "_decode_signed_tx": lambda raw: {"nonce": 7, "maxFeePerGas": 200,
                                        "maxPriorityFeePerGas": 100},
      "traceback": type("TB", (), {"format_exc": staticmethod(lambda: "tb")})}
lift(ns, "_tg_chunks", "_hash0x", "_record_sent", "_late_receipt_check",
     "_final_pending_check", "_presign_receipt_timeout", "_record_presigned_on_job",
     "_sync_fire_record", "_seed_states_from_record", "_recover_firing_job",
     "run_job_guarded",
     # (v2.30.0, disclosed fixture update -- assertions unchanged)
     # _late_receipt_check now also calls this to capture the mint's
     # gas cost for /pnl; lifted for real, not stubbed.
     "_receipt_gas_cost_wei")

# ---- Telegram split
ch = ns["_tg_chunks"]
check("short text is one part", ch("hello") == ["hello"])
long_text = "\n".join(f"line {i} " + "x" * 90 for i in range(200))
parts = ch(long_text)
check("long text split under the limit", len(parts) > 1 and all(len(p) <= 4000 for p in parts))
check("split loses nothing", "\n".join(parts) == long_text)
check("one huge line is cut hard", all(len(p) <= 4000 for p in ch("y" * 9000)))

# ---- fire record
job = {"id": 1}
ns["_record_presigned_on_job"](job, {"0xA": b"raw-a"})
rec = job["fire_record"]["0xA"]
check("pre-signed record has hash, nonce, fees",
      rec["hashes"][0].startswith("0x") and rec["nonce"] == 7 and rec["fees"]["maxFeePerGas"] == 200)
st = {"addr": "0xA", "sent_hashes": rec["hashes"] + ["0xbeef"], "pin_nonce": 7,
      "pin_fees": {"maxFeePerGas": 225, "maxPriorityFeePerGas": 113}}
ns["_sync_fire_record"](job, [st])
check("sync merges retry hashes", job["fire_record"]["0xA"]["hashes"][-1] == "0xbeef")
check("record is JSON-safe", json.loads(json.dumps(job["fire_record"])) == job["fire_record"])
fresh = {"addr": "0xA", "sent_hashes": [], "pin_nonce": None, "pin_fees": None}
ns["_seed_states_from_record"]([fresh], job["fire_record"])
check("restart seeds the saved nonce", fresh["pin_nonce"] == 7 and fresh["recovered"])
check("restart seeds the saved hashes", "0xbeef" in fresh["sent_hashes"])

# ---- recovery of a job that was firing
class App:
    pass


def run(coro):
    return asyncio.run(coro)


ns["jobs"] = {}
ns["get_w3"] = lambda c: W3({"0xok": {"status": 1}}, 9)
ns["jobs"][5] = {"id": 5, "chain": "robinhood", "status": "firing", "chat_id": 1,
                 "fire_record": {"0xA": {"hashes": ["0xok"], "nonce": 3, "fees": {}}}}
sent.clear()
run(ns["_recover_firing_job"](App(), 5))
check("firing job: landed tx reported as MINTED, not re-fired",
      finished[5][0] == "done" and "MINTED #42" in sent[-1][1] and "NOT fired again" in sent[-1][1])
ns["get_w3"] = lambda c: W3({}, 3)
ns["jobs"][6] = {"id": 6, "chain": "robinhood", "status": "firing", "chat_id": 1,
                 "fire_record": {"0xB": {"hashes": ["0xpend"], "nonce": 3, "fees": {}}}}
run(ns["_recover_firing_job"](App(), 6))
check("firing job: pending tx reported as may still land",
      finished[6][0] == "failed" and "may still" in sent[-1][1])
ns["jobs"][7] = {"id": 7, "chain": "robinhood", "status": "firing", "chat_id": 1}
run(ns["_recover_firing_job"](App(), 7))
check("firing job with no saved hash: failed, told to check explorer",
      finished[7][0] == "failed" and "explorer" in sent[-1][1])

# ---- crash guard
async def boom(app, jid):
    raise ValueError("kaboom")
ns["run_job"] = boom
ns["jobs"][8] = {"id": 8, "status": "scheduled", "chat_id": 1}
run(ns["run_job_guarded"](App(), 8))
check("crash before firing: failed + re-arm button",
      finished[8][0] == "failed" and "Nothing was sent" in sent[-1][1] and sent[-1][2] == "KB")
ns["jobs"][9] = {"id": 9, "status": "firing", "chat_id": 1,
                 "fire_record": {"0xA": {"hashes": ["0xabc"]}}}
run(ns["run_job_guarded"](App(), 9))
check("crash while firing: no re-arm button, hashes listed",
      finished[9][0] == "failed" and "0xabc" in sent[-1][1] and sent[-1][2] is None)


async def cancelled(app, jid):
    raise asyncio.CancelledError()
ns["run_job"] = cancelled
try:
    run(ns["run_job_guarded"](App(), 8))
    check("cancel still propagates", False)
except asyncio.CancelledError:
    check("cancel still propagates", True)

# ---- /cancel while firing
replies = []


class Msg:
    async def reply_text(self, t, **k):
        replies.append(t)


class Upd:
    message = Msg()


class Ctx:
    args = ["5"]


ns2 = {"jobs": {5: {"status": "firing", "task": None}}, "print": _noop,
       "_mark_finished": fake_mark_finished}


async def _owner_ok(u):
    return True
ns2["_owner_only"] = _owner_ok
ns2["Update"] = ns2["ContextTypes"] = type("X", (), {"DEFAULT_TYPE": None})
lift(ns2, "cmd_cancel")
run(ns2["cmd_cancel"](Upd(), Ctx()))
check("/cancel on a firing job does not claim cancelled",
      "firing right now" in replies[-1] and ns2["jobs"][5]["status"] == "firing")

# ---- ordered jobs.json saves
writes = []
ns3 = {"threading": threading, "_JOBS_WRITE_LOCK": threading.Lock(),
       "_JOBS_SAVE_SEQ": [0, 0], "JOBS_FILE": "jobs.json",
       "_atomic_write_json": lambda path, obj, text=None: writes.append(text)}
lift(ns3, "_write_jobs_snapshot")
ns3["_write_jobs_snapshot"](2, "newer")
ns3["_write_jobs_snapshot"](1, "older")
check("a stale async save never overwrites a newer one", writes == ["newer"])

# ---- source-level checks
wf = ast.get_source_segment(SRC, FDEFS["_wait_for_open"])
check("wait-for-open poll: no block_number read before the sim",
      "w3.eth.block_number" not in wf[wf.index("(v2.17.17) No block_number"):wf.index("The one sim call")]
      and wf.count("w3.eth.block_number") == 1)
rj = ast.get_source_segment(SRC, FDEFS["run_job"])
check("run_job re-reads the clock between staged steps", rj.count("remaining = _secs_to_open()") >= 4)
check("run_job saves the fire record", "_sync_fire_record(job, states)" in rj and "_record_presigned_on_job" in rj)
check("pre-sign runs off the event loop", "asyncio.to_thread(\n                    _presign_public_wallets" in rj)
check("every job task is guarded", "asyncio.create_task(run_job(" not in SRC)
rearm = ast.get_source_segment(SRC, FDEFS["_rearm"])
check("restart recovers firing jobs instead of re-firing", "_recover_firing_job" in rearm)
for name in ("cmd_balance", "cmd_status"):
    # (v2.34.1) cmd_balance/cmd_status now run their reads through the
    # dedicated Telegram-command executor instead of the shared default
    # pool (section 2 of SPEC-v2.34.1-reliability-fix.txt) -- still off
    # the event loop, just a different thread pool.
    fn_src = ast.get_source_segment(SRC, FDEFS[name])
    check(f"{name} runs its reads in a thread",
          "asyncio.to_thread" in fn_src
          or "_run_cmd_in_telegram_executor" in fn_src)

fails = [n for n, ok in RESULTS if not ok]
for n, ok in RESULTS:
    print(("PASS " if ok else "FAIL ") + n)
print(f"{len(RESULTS) - len(fails)}/{len(RESULTS)} checks passed")
sys.exit(1 if fails else 0)
