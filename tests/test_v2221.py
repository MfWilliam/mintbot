"""v2.22.1 check: the real end-to-end fix for the dead resign-skip
check Malfoid caught in the v2.22.0 review. v2.21.5 added a check
that was meant to skip resending the original (already fee-
rejected) raw transaction after a re-sign attempt reached its own
broadcast and was rejected there too -- but the check read
st["_resign_info"] AFTER _record_presigned_send had already popped
it, so the skip's condition could never be true no matter what
happened, and the original (previously-rejected) raw was always
resent anyway. This is a BEHAVIOURAL test driving
_send_wallet_attempt_impl itself end-to-end (not a source-order
check like the one that shipped with v2.21.5 and missed this bug),
with every call it makes faked out, to prove the resend is actually
skipped now.
Run: python tests/test_v2221.py   (or set MINTBOT_DIR)."""
import ast
import os
import sys
import time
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


class FakeWeb3:
    @staticmethod
    def to_hex(b):
        return "0x" + (b.hex() if isinstance(b, bytes) else str(b))

    @staticmethod
    def keccak(b=None, hexstr=None, text=None):
        data = b if b is not None else (hexstr or text or "").encode()
        return bytes(data)[:8].ljust(8, b"\x00")


CALLS = []  # records which fake functions were invoked, in order


def fake_broadcast_raw_tx(chain_key, raw, slot=0):
    CALLS.append(("broadcast", raw))
    # The FIRST broadcast (the original raw) is always the one
    # rejected for a low fee in this scenario.
    return None, "max fee per gas less than block base fee: baseFee: 20230000"


def fake_resign_presigned_fee_rejection(w3, job, st, errors):
    CALLS.append(("resign_attempt",))
    # The re-sign REACHES its own broadcast (sets _resign_info, per
    # the real function's documented behaviour) but that broadcast
    # is ALSO rejected -- the exact scenario the v2.21.5 fix exists
    # for.
    st["_resign_info"] = {"hash": "0xresigned", "nonce": 7, "fees": {}}
    return None, None


def fake_record_presigned_send(st, raw):
    CALLS.append(("record_presigned_send",))
    # Matches the REAL function's behaviour exactly: pops the
    # marker. This is the step that broke the original fix.
    st.pop("_resign_info", None)


def fake_send_raw_presigned(w3, raw):
    CALLS.append(("send_raw_presigned_FALLBACK", raw))
    return None, None


def fake_presign_receipt_timeout(chain_key):
    return 30


ns = {"time": time, "datetime": datetime, "timezone": timezone,
      "Web3": FakeWeb3,
      "_broadcast_raw_tx": fake_broadcast_raw_tx,
      "_resign_presigned_fee_rejection": fake_resign_presigned_fee_rejection,
      "_record_presigned_send": fake_record_presigned_send,
      "_send_raw_presigned": fake_send_raw_presigned,
      "_presign_receipt_timeout": fake_presign_receipt_timeout,
      "_broadcast_log_context": type("Ctx", (), {"value": None})(),
      "_ts_ms": lambda dt: dt.isoformat(),
      "_redact_rpc_url": lambda u: u,
      # Not exercised by this path (attempt==0, raw is not None,
      # broadcast fails, resign fails) but required for the
      # function to be lift-able as a whole.
      "_node_base_fee_from_state": lambda st, attempt: None,
      "_retry_nonce_plan": lambda w3, st, ck: (None, None),
      "_needs_retry": lambda st: True,
      "_usable_prefetch": lambda job, st, attempt: None,
      "FeeCapExceeded": type("FeeCapExceeded", (ValueError,), {}),
      "build_and_send": lambda *a, **k: (None, None),
      "_hash0x": lambda h: ("0x" + h.hex() if isinstance(h, bytes) else h) if h else None,
      "_redact_urls_in_text": lambda t: t,
      "_parse_base_fee_from_error": lambda t: None,
      "_FEE_KEYS": ("maxFeePerGas", "maxPriorityFeePerGas", "gasPrice")}
lift(ns, "_send_wallet_attempt_impl")

st = {"wi": 1, "raw": b"originalraw", "key": "0xkey", "pw": {}, "price_wei": 0,
      "skip_reason": None, "minted": False, "stopped": False,
      "fire_stages": None}
job = {"id": 1, "chain": "robinhood", "contract": "0xNFT", "qty": 1,
      "selector": "0xa0712d68"}

ns["_send_wallet_attempt_impl"](None, job, st, 0)

check("the broadcast of the original raw was attempted once",
      CALLS.count(("broadcast", b"originalraw")) == 1)
check("a re-sign was attempted after the original broadcast was rejected",
      any(c[0] == "resign_attempt" for c in CALLS))
check("_record_presigned_send ran (and, matching the real function, popped _resign_info)",
      any(c[0] == "record_presigned_send" for c in CALLS))
check("THE ACTUAL BUG FIX: after a re-sign that itself reached broadcast and was "
      "rejected, the ORIGINAL raw is NEVER resent via the primary-connection fallback "
      "-- this is the end-to-end behaviour the v2.21.5 fix was supposed to produce "
      "but, due to the dead check, never did until this release",
      not any(c[0] == "send_raw_presigned_FALLBACK" for c in CALLS))
check("the wallet's last_error correctly explains a fee re-sign was tried and still failed",
      "re-sign" in (st.get("last_error") or ""))
check("raw is cleared so this wallet is never retried with the same (already-rejected) bytes",
      st.get("raw") is None)

# ---------------------------------------------------------------- contrast: no re-sign attempted at all
CALLS.clear()
st2 = {"wi": 2, "raw": b"originalraw2", "key": "0xkey", "pw": {}, "price_wei": 0,
      "skip_reason": None, "minted": False, "stopped": False, "fire_stages": None}


def fake_resign_no_attempt(w3, job, st, errors):
    CALLS.append(("resign_attempt",))
    # No parseable baseFee / undecodable tx / etc: never reaches its
    # own broadcast, so _resign_info is never set at all. This is
    # the "no re-sign was ever attempted" branch the same skip check
    # must NOT trigger on.
    return None, None


ns2 = dict(ns)
ns2["_resign_presigned_fee_rejection"] = fake_resign_no_attempt
lift(ns2, "_send_wallet_attempt_impl")
ns2["_send_wallet_attempt_impl"](None, job, st2, 0)
check("when the re-sign never even reaches its own broadcast (no marker ever set), "
      "the original fallback send (_send_raw_presigned) still runs as before -- "
      "the fix narrows the skip to exactly the 'resign attempted and failed' case",
      any(c[0] == "send_raw_presigned_FALLBACK" for c in CALLS))

fails = [n for n, ok in RESULTS if not ok]
for n, ok in RESULTS:
    print(("PASS " if ok else "FAIL ") + n)
print(f"{len(RESULTS) - len(fails)}/{len(RESULTS)} checks passed")
sys.exit(1 if fails else 0)
