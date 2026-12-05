"""v2.21.5 Stage 3-4 checks (from Malfoid's original review):
- Stage 3: no print(flush=True) before the actual network send in
  _send_one_rpc_observed / _send_raw_presigned (stamp, send, then
  log); slower fan-out endpoints' [rpc-result] lines are no longer
  silently dropped (_finalize_rpc_lines catches up on them later).
- Stage 4: _send_raw_presigned no longer blocks the send round
  waiting for a receipt inline, and now recognises "already known"
  as a live tx with a locally-known hash instead of a flat
  rejection; a re-sign that reached its own broadcast and was
  rejected there no longer triggers a pointless resend of the
  original (already-fee-rejected) raw tx.
Run: python tests/test_v2215.py   (or set MINTBOT_DIR)."""
import ast
import os
import sys
import threading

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


import time
from datetime import datetime, timezone


class FakeWeb3:
    @staticmethod
    def to_hex(b):
        return "0x" + (b.hex() if isinstance(b, bytes) else str(b))

    @staticmethod
    def keccak(b=None, hexstr=None, text=None):
        data = b if b is not None else (hexstr or text or "").encode()
        return bytes(data)[:8].ljust(8, b"\x00")


# ---------------------------------------------------------------- Stage 3: stamp/send/log ordering
CALL_ORDER = []


def fake_send_one_rpc(url, raw, conn):
    CALL_ORDER.append("send")
    return True, ""


ns = {"Web3": FakeWeb3, "time": time, "datetime": datetime, "timezone": timezone,
      "_redact_rpc_url": lambda u: u.split("//")[-1].split("/")[0],
      "_redact_urls_in_text": lambda t: t, "_ts_ms": lambda dt: dt.isoformat(),
      "_fire_stages_text": lambda *a, **k: "", "_broadcast_log_lock": threading.Lock(),
      "_send_one_rpc": fake_send_one_rpc,
      "_record_send_outcome": lambda *a, **k: None}


class _RecordingPrint:
    def __call__(self, *a, **k):
        CALL_ORDER.append("print:" + (a[0] if a else ""))


ns["print"] = _RecordingPrint()
lift(ns, "_send_one_rpc_observed")

CALL_ORDER.clear()
ns["_send_one_rpc_observed"]("robinhood", "https://a.example", b"raw", None, {})
printed_before_send = any(c.startswith("print") and c.find("[rpc-send]") >= 0
                          for c in CALL_ORDER[:CALL_ORDER.index("send")]) if "send" in CALL_ORDER else True
check("the [rpc-send] print never happens before the network send call",
      "send" in CALL_ORDER and not printed_before_send
      and CALL_ORDER.index("send") < next(
          i for i, c in enumerate(CALL_ORDER) if c.startswith("print") and "[rpc-send]" in c))

# ---------------------------------------------------------------- Stage 3: slow endpoints' lines are kept, not dropped
ns2 = {"datetime": datetime, "timezone": timezone}
lift(ns2, "_send_wallet_attempt", "_finalize_rpc_lines")


def fake_impl_fast_accept(w3, job, st, attempt):
    """Simulates the FIRST endpoint accepting immediately, while a
    SLOWER endpoint's worker (modelled as appending to the context
    dict after this function returns, just like a real background
    fan-out worker would) has not written its line yet."""
    ctx = ns2["_broadcast_log_context"].value
    ctx.setdefault("rpc_result_lines", []).append("[rpc-result] fast endpoint accepted")


class _LogCtxHolder:
    value = None


ns2["_broadcast_log_context"] = _LogCtxHolder()
ns2["_send_wallet_attempt_impl"] = fake_impl_fast_accept
st = {"wi": 1}
job = {"id": 1}
ns2["_send_wallet_attempt"](None, job, st, 0)
check("the eagerly-copied line (from the fast, accepting endpoint) is captured right away",
      st.get("rpc_result_lines") == ["[rpc-result] fast endpoint accepted"])

# Simulate the slow endpoint's worker finishing LATER, appending to
# the SAME context object this attempt retained the mark for.
retained_context = st["_rpc_line_marks"][0][0]
retained_context.setdefault("rpc_result_lines", []).append("[rpc-result] slow endpoint accepted (late)")
ns2["_finalize_rpc_lines"](st)
check("the slow endpoint's line, which arrived after the early snapshot, is NOT lost -- "
      "_finalize_rpc_lines catches it",
      st["rpc_result_lines"] == ["[rpc-result] fast endpoint accepted",
                                 "[rpc-result] slow endpoint accepted (late)"])

# Calling finalize again (idempotent): no duplicate re-append.
ns2["_finalize_rpc_lines"](st)
check("calling _finalize_rpc_lines again does not duplicate already-caught-up lines",
      st["rpc_result_lines"] == ["[rpc-result] fast endpoint accepted",
                                 "[rpc-result] slow endpoint accepted (late)"])

# ---------------------------------------------------------------- Stage 4: _send_raw_presigned no inline receipt wait
RECEIPT_WAIT_CALLED = []


class FakeEth:
    def __init__(self, hash_, raises=None):
        self.hash_ = hash_
        self.raises = raises

    def send_raw_transaction(self, raw):
        if self.raises:
            raise self.raises
        return self.hash_

    def wait_for_transaction_receipt(self, *a, **k):
        RECEIPT_WAIT_CALLED.append(1)
        return {"status": 1}


class FakeW3:
    def __init__(self, eth):
        self.eth = eth


ns3 = {"Web3": FakeWeb3, "time": time, "datetime": datetime, "timezone": timezone,
       "print": lambda *a, **k: None, "_redact_urls_in_text": lambda t: t,
       "_ts_ms": lambda dt: dt.isoformat()}
exec(seg_assign("_ALREADY_KNOWN_PHRASES"), ns3)


class _CtxHolder:
    value = {}


ns3["_broadcast_log_context"] = _CtxHolder()
lift(ns3, "_send_raw_presigned")

RECEIPT_WAIT_CALLED.clear()
w3ok = FakeW3(FakeEth(b"\x11" * 32))
tx_hash, receipt = ns3["_send_raw_presigned"](w3ok, b"rawbytes")
check("a successful send never waits for a receipt inline (the caller's wait round does that)",
      tx_hash is not None and receipt is None and not RECEIPT_WAIT_CALLED)

# ---------------------------------------------------------------- Stage 4: "already known" recovers the known hash
RECEIPT_WAIT_CALLED.clear()
w3known = FakeW3(FakeEth(None, raises=Exception("already known")))
tx_hash2, receipt2 = ns3["_send_raw_presigned"](w3known, b"rawbytes")
check("an 'already known' rejection still returns the locally-known tx hash, not None",
      tx_hash2 is not None and receipt2 is None)

RECEIPT_WAIT_CALLED.clear()
w3rej = FakeW3(FakeEth(None, raises=Exception("intrinsic gas too low")))
tx_hash3, receipt3 = ns3["_send_raw_presigned"](w3rej, b"rawbytes")
check("a genuine rejection (not 'already known') still returns tx_hash=None as before",
      tx_hash3 is None and receipt3 is None)

# ---------------------------------------------------------------- Stage 4: skip resending original raw after a failed re-sign
# (v2.22.1) This check originally matched a specific line of source
# text ('if st.get("_resign_info") and tx_hash is None:'), which is
# exactly the dead check Malfoid caught in the v2.22.0 review: it
# read the marker AFTER _record_presigned_send had already popped
# it, so the skip could never fire no matter what happened. v2.22.1
# fixed this by capturing the marker into a local (_resign_failed)
# BEFORE the pop runs; the real end-to-end behavioural proof now
# lives in tests/test_v2221.py, which exercises the whole function
# with fakes rather than matching source text. This check is kept,
# updated to the new variable name, as a cheap source-level sanity
# check that the capture-before-pop ordering is still present.
impl_src = seg("_send_wallet_attempt_impl")
check("the resign-failed marker is captured before _record_presigned_send can pop it, "
      "and used (not re-read from the popped state) to skip the pointless resend "
      "-- see test_v2221.py for the full behavioural proof this actually works",
      "_resign_failed = st.get(\"_resign_info\")" in impl_src
      and impl_src.index("_resign_failed = st.get(\"_resign_info\")")
      < impl_src.index("_record_presigned_send(st, raw)")
      and "if _resign_failed:" in impl_src
      and impl_src.index("if _resign_failed:") < impl_src.index("_send_raw_presigned(w3, raw)"))

fails = [n for n, ok in RESULTS if not ok]
for n, ok in RESULTS:
    print(("PASS " if ok else "FAIL ") + n)
print(f"{len(RESULTS) - len(fails)}/{len(RESULTS)} checks passed")
sys.exit(1 if fails else 0)
