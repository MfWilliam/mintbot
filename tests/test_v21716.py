"""v2.17.16 checks: nonce pinning, crash-safe state files, clock bounds.
Pure-function tests: the functions are lifted out of mintbot.py with
ast and run against small fakes, so no RPC, Telegram or web3 needed.
Run: python tests/test_v21716.py   (or set MINTBOT_DIR)."""
import ast, hashlib, json, os, shutil, sys, tempfile, threading, time
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
for cand in (os.environ.get("MINTBOT_DIR"), os.path.dirname(HERE),
             os.path.join(os.path.dirname(HERE), "mintbot")):
    if cand and os.path.exists(os.path.join(cand, "mintbot.py")):
        BOT = os.path.join(cand, "mintbot.py"); break
else:
    sys.exit("mintbot.py not found (set MINTBOT_DIR)")
SRC = open(BOT).read()
FDEFS = {n.name: n for n in ast.walk(ast.parse(SRC))
         if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}


class FakeWeb3:
    to_hex = staticmethod(lambda b: b if isinstance(b, str) else "0x" + bytes(b).hex())
    keccak = staticmethod(lambda b: hashlib.sha3_256(bytes(b)).digest())
    to_checksum_address = staticmethod(lambda a: a)


class TransactionNotFound(Exception):
    """Stand-in for web3.exceptions.TransactionNotFound (v2.21.0):
    the normal, non-error shape of "no receipt for this hash yet"."""


class FakeTime:
    # monotonic must be bound before "time" below: once this class
    # body binds its own "time" attribute, that name shadows the
    # real time module for the rest of this class body.
    monotonic = staticmethod(time.monotonic)
    sleep = staticmethod(lambda x: None)
    time = staticmethod(time.time)


ns = {"Web3": FakeWeb3, "os": os, "json": json, "time": FakeTime,
      "threading": threading, "shutil": shutil, "datetime": datetime,
      "timezone": timezone, "print": lambda *a, **k: None,
      "TransactionNotFound": TransactionNotFound,
      "REPLACEMENT_BUMP_NUM": 9, "REPLACEMENT_BUMP_DEN": 8,
      # (v2.21.0) _retry_nonce_plan's poll window, shrunk for the
      # test -- sleep is a no-op here but time.monotonic still runs
      # in real time, so the real 4s default would make this file
      # slow for no reason.
      "_RETRY_NONCE_POLL_SECS": 0.05, "_RETRY_NONCE_POLL_INTERVAL": 0.01,
      "_FEE_KEYS": ("gasPrice", "maxFeePerGas", "maxPriorityFeePerGas"),
      "CLOCK_BEHIND_MIN_SECS": 0.05, "CLOCK_AHEAD_MIN_SECS": 0.25,
      "CLOCK_MAX_TRUST_SECS": 5.0, "PRESIGN_RECEIPT_TIMEOUT_SECS": 10,
      "CHAINS": {"ethereum": {"block_time_secs": 12},
                 "base": {"block_time_secs": 2}, "robinhood": {}},
      "token_id_from_receipt": lambda r: 7,
      "token_ids_from_receipt": lambda r, c=None, a=None: [7],
      "_UNREADABLE_STATE_FILES": {}, "_STATE_WRITE_LOCK": threading.Lock()}
exec("\n\n".join(ast.get_source_segment(SRC, FDEFS[n]) for n in (
    "_replacement_fees", "_hash0x", "_record_sent", "_late_receipt_check",
    "_poll_late_receipt", "_retry_nonce_plan", "_final_pending_check",
    "_presign_receipt_timeout", "_clock_offset_from_samples", "_atomic_write_json",
    "_preserve_unreadable", "_refuse_if_unreadable", "_needs_retry",
    # (v2.30.0, disclosed fixture update -- assertions unchanged)
    # _late_receipt_check now also calls this to capture the mint's
    # gas cost for /pnl; lifted for real, not stubbed.
    "_receipt_gas_cost_wei")), ns)

RESULTS = []
def check(name, cond): RESULTS.append((name, bool(cond)))


class Eth:
    def __init__(s, receipts, latest): s.receipts, s.latest = receipts, latest
    def get_transaction_receipt(s, h):
        if h in s.receipts: return s.receipts[h]
        raise TransactionNotFound("not found")
    def get_transaction_count(s, a, blk): return s.latest
class W3:
    def __init__(s, receipts, latest): s.eth = Eth(receipts, latest)
class BadEth:
    def get_transaction_count(s, a, b): raise Exception("rpc down")
class BadW3: eth = BadEth()

g = 10 ** 9
f = ns["_replacement_fees"]({"maxFeePerGas": int(0.11 * g), "maxPriorityFeePerGas": int(0.2 * g)},
                            {"maxFeePerGas": int(0.22 * g), "maxPriorityFeePerGas": int(0.1 * g)})
check("replacement cap >= 1.125x previous", f["maxFeePerGas"] >= int(0.22 * g * 1.125))
check("replacement keeps higher new tip", f["maxPriorityFeePerGas"] == int(0.2 * g))
check("cap >= tip", f["maxFeePerGas"] >= f["maxPriorityFeePerGas"])
check("legacy stays legacy, bumped", ns["_replacement_fees"]({"gasPrice": 100}, {"gasPrice": 100}) == {"gasPrice": 113})
st = {"addr": "0xA", "wi": 1, "receipt": None, "minted": False}
ns["_record_sent"](st, "ab", 5, {"maxFeePerGas": 10, "maxPriorityFeePerGas": 2})
ns["_record_sent"](st, "0xcd", 5, {"maxFeePerGas": 8, "maxPriorityFeePerGas": 3})
check("hashes 0x-normalised and kept", st["sent_hashes"] == ["0xab", "0xcd"])
check("pinned fees = per-field max", st["pin_fees"] == {"maxFeePerGas": 10, "maxPriorityFeePerGas": 3})
check("pending first tx -> retry replaces same nonce", ns["_retry_nonce_plan"](W3({}, 5), st)[0] == 5)
st2 = dict(st, sent_hashes=["0xab"])
check("late landing = MINTED, no retry",
      ns["_late_receipt_check"](W3({"0xab": {"status": 1}}, 6), st2) and not ns["_needs_retry"](st2))
st3 = {"addr": "0xA", "wi": 1, "receipt": None, "minted": False, "sent_hashes": ["0xab"], "pin_nonce": 5}
check("foreign tx used the nonce -> fresh nonce", ns["_retry_nonce_plan"](W3({}, 7), st3) == (None, None))
check("RPC down -> keep pin", ns["_retry_nonce_plan"](BadW3(), {"addr": "0xA", "pin_nonce": 3, "pin_fees": None})[0] == 3)
st5 = {"addr": "0xA", "wi": 1, "receipt": None, "minted": False, "sent_hashes": ["0xab"], "pin_nonce": 5, "last_error": ""}
ns["_late_receipt_check"](W3({"0xab": {"status": 0}}, 6), st5)
check("late revert -> retry, pin cleared", ns["_needs_retry"](st5) and st5["pin_nonce"] is None)
st6 = {"addr": "0xA", "wi": 1, "receipt": None, "minted": False, "sent_hashes": ["0xab"], "pin_nonce": 5}
ns["_final_pending_check"](W3({}, 5), st6)
check("still pending -> reported", "may still be pending" in st6.get("pending_note", ""))
check("ethereum receipt wait 36s", ns["_presign_receipt_timeout"]("ethereum") == 36)
check("robinhood receipt wait 10s", ns["_presign_receipt_timeout"]("robinhood") == 10)
co = ns["_clock_offset_from_samples"]
check("synced host -> 0 offset", co([(1000.0, 1000.4, 999)], 1.0)[0] == 0.0)
check("host behind -> negative, bounded", -2.0 <= co([(1000.0, 1000.4, 1002)], 1.0)[0] < 0)
a, u, l, w = co([(1003.6, 1004.0, 1000)], 0.25)
check("host provably ahead -> upper (never early)", a == u and a > 0)
d = tempfile.mkdtemp(); p = os.path.join(d, "wallets.json")
ns["_atomic_write_json"](p, [1], keep_backup=True, private=True)
ns["_atomic_write_json"](p, [2], keep_backup=True, private=True)
check("atomic write + .bak", json.load(open(p)) == [2] and json.load(open(p + ".bak")) == [1])
check("wallets file is 0600", (os.stat(p).st_mode & 0o777) == 0o600 or os.name == "nt")
open(p, "w").write("[{")
try:
    json.load(open(p))
except Exception as e:
    ns["_preserve_unreadable"](p, e)
try:
    ns["_refuse_if_unreadable"](p); check("torn file never overwritten", False)
except RuntimeError:
    check("torn file never overwritten", True)
shutil.rmtree(d, ignore_errors=True)

fails = [n for n, ok in RESULTS if not ok]
for n, ok in RESULTS:
    print(("PASS " if ok else "FAIL ") + n)
print(f"{len(RESULTS) - len(fails)}/{len(RESULTS)} checks passed")
sys.exit(1 if fails else 0)
