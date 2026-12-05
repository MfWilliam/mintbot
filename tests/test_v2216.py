"""v2.21.6 checks: a batch of smaller confirmed bugs from Malfoid's
original review.
- chains.py: Base's duplicate PublicNode hostname removed; the four
  chains missing block_time_secs now have one (flagged as estimates
  where not independently verified).
- build_and_send raises a dedicated FeeCapExceeded instead of a
  plain ValueError, so a retryable on-chain rejection whose text
  happens to contain "fee cap" can never be mistaken for the job's
  own deliberate cap refusal.
- the send-attempt except block redacts BEFORE truncating (closing
  a keyed-URL leak) and preserves the node's reported baseFee from
  the FULL message before it is cut to 200 chars.
- _node_base_fee_from_state no longer bleeds a baseFee from an
  older attempt into a newer one's retry-fee calculation.
- the warm connection send path now sets the same User-Agent header
  the cold/fresh path always has, and a warm-send failure is logged
  with its reason instead of silently falling through.
Run: python tests/test_v2216.py   (or set MINTBOT_DIR)."""
import ast
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BOT = None
CHAINS_PY = None
for cand in (os.environ.get("MINTBOT_DIR"), os.path.dirname(HERE),
             os.path.join(os.path.dirname(HERE), "mintbot")):
    if cand and os.path.exists(os.path.join(cand, "mintbot.py")):
        BOT = os.path.join(cand, "mintbot.py")
        CHAINS_PY = os.path.join(cand, "chains.py")
        break
if BOT is None:
    sys.exit("mintbot.py not found (set MINTBOT_DIR)")
SRC = open(BOT).read()
CHAINS_SRC = open(CHAINS_PY).read() if CHAINS_PY and os.path.exists(CHAINS_PY) else ""
TREE = ast.parse(SRC)
F = {}
for n in ast.walk(TREE):
    if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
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


# ---------------------------------------------------------------- chains.py data fixes
chains_ns = {}
exec(CHAINS_SRC, chains_ns)
CHAINS = chains_ns["CHAINS"]
check("Base's duplicate PublicNode hostname is gone (base-rpc.publicnode.com removed, "
      "base.publicnode.com kept as the one PublicNode entry)",
      "https://base-rpc.publicnode.com" not in CHAINS["base"]["rpcs"]
      and "https://base.publicnode.com" in CHAINS["base"]["rpcs"])
for ck in ("arbitrum", "hyperevm", "robinhood", "ink"):
    check(f"{ck} now has a block_time_secs entry (was missing, fell back to the 1.0s default)",
          CHAINS[ck].get("block_time_secs") is not None)

# ---------------------------------------------------------------- FeeCapExceeded dedicated exception
class _FakeWeb3:
    from_wei = staticmethod(lambda w, u: w / 10 ** 18)
    to_checksum_address = staticmethod(lambda a: a)
    keccak = staticmethod(lambda b: b[:8])
    to_hex = staticmethod(lambda b: "0x" + bytes(b).hex())


ns = {"Web3": _FakeWeb3}
lift(ns, "FeeCapExceeded")
exc = ns["FeeCapExceeded"]("fee cap exceeded: over max_fee_wei")
check("FeeCapExceeded is a ValueError subclass (so old `except ValueError` callers still catch it)",
      isinstance(exc, ValueError))
impl_src = seg("_send_wallet_attempt_impl")
check("the except block checks isinstance(e, FeeCapExceeded), not a 'fee cap' substring match",
      "isinstance(e, FeeCapExceeded)" in impl_src and '"fee cap" in msg.lower()' not in impl_src)
bas_src = seg("build_and_send")
check("build_and_send raises FeeCapExceeded, not a plain ValueError, for its own cap refusal",
      "raise FeeCapExceeded(" in bas_src and "raise ValueError(f\"fee cap exceeded" not in bas_src)

# ---------------------------------------------------------------- redact-before-truncate + base fee preserved
check("the except block redacts the FULL message before truncating it to 200 chars "
      "(both steps present, redact first)",
      "_redact_urls_in_text(str(e))" in impl_src
      and impl_src.index("_redact_urls_in_text(str(e))") < impl_src.index("full_msg[:200]"))
check("the except block parses and stores the node's baseFee from the FULL message "
      "before any truncation happens",
      "_parse_base_fee_from_error(full_msg)" in impl_src
      and impl_src.index("_parse_base_fee_from_error(full_msg)") < impl_src.index('st["last_error"] = full_msg[:200]'))

# A message long enough that a blind [:200] would cut the baseFee digits.
long_msg = ("no RPC accepted the mint tx: " + "endpoint-a.example: some other rejection text padded out; " * 3
           + "max fee per gas less than block base fee: address 0x1234, maxFeePerGas: 20110000 baseFee: 20230000")
check("sanity: the crafted long message really would have its baseFee cut by a blind [:200] "
      "(proving the fix matters, not just that code exists)",
      len(long_msg) > 200 and "baseFee: 20230000" not in long_msg[:200])


def redact_stub(t):
    return t  # no URLs in this synthetic message


ns2 = {"_redact_urls_in_text": redact_stub, "re": __import__("re")}
exec(seg("_parse_base_fee_from_error"), ns2)
parsed_from_full = ns2["_parse_base_fee_from_error"](long_msg)
check("parsing the baseFee from the FULL (untruncated) message succeeds",
      parsed_from_full == 20230000)
parsed_from_truncated = ns2["_parse_base_fee_from_error"](long_msg[:200])
check("parsing the same baseFee from a BLINDLY truncated message fails (demonstrating the bug "
      "this release fixes by parsing before truncating, not after)",
      parsed_from_truncated != 20230000)

# ---------------------------------------------------------------- _node_base_fee_from_state: no cross-attempt bleed
ns3 = {}
exec(seg_assign("_FEE_KEYS") or "_FEE_KEYS = ()", ns3)
ns3["_redact_urls_in_text"] = lambda t: t
ns3["re"] = __import__("re")
exec(seg("_parse_base_fee_from_error"), ns3)
lift(ns3, "_node_base_fee_from_state")

st_old_bleed = {"rpc_result_lines": [
    "[rpc-result] job #1 wallet 1 try 0 endpoint=a result=rejected baseFee: 100",
    "[rpc-result] job #1 wallet 1 try 1 endpoint=a result=rejected baseFee: 200",
]}
check("asking for attempt 2's retry fee picks up try-1's baseFee (the immediately preceding "
      "attempt), not try-0's older one",
      ns3["_node_base_fee_from_state"](st_old_bleed, attempt=2) == 200)
check("asking for attempt 1's retry fee picks up try-0's baseFee, not try-1's (which hasn't "
      "happened yet from attempt 1's own perspective)",
      ns3["_node_base_fee_from_state"](st_old_bleed, attempt=1) == 100)

st_override = {"rpc_result_lines": [],
              "_node_base_fee_override": {"attempt": 1, "base": 555}}
check("the override from EXACTLY the immediately-preceding attempt is trusted",
      ns3["_node_base_fee_from_state"](st_override, attempt=2) == 555)
st_stale_override = {"rpc_result_lines": [
    "[rpc-result] job #1 wallet 1 try 2 endpoint=a result=rejected baseFee: 777"],
    "_node_base_fee_override": {"attempt": 0, "base": 111}}
check("a STALE override from an older, non-adjacent attempt is never used -- falls through "
      "to the tagged lines instead",
      ns3["_node_base_fee_from_state"](st_stale_override, attempt=3) == 777)

check("_node_base_fee_from_state's call site passes the current attempt number",
      "_node_base_fee_from_state(st, attempt)" in SRC)

# ---------------------------------------------------------------- warm path User-Agent + failure logging
send_src = seg("_send_one_rpc")
check("the warmed-connection send now sets the same User-Agent header the cold path always had",
      send_src.count("MINTBOT_USER_AGENT") >= 2)
check("a warm-send failure is logged with a reason before falling back to a fresh connection",
      "[warm-send]" in send_src and "falling back" in send_src)

fails = [n for n, ok in RESULTS if not ok]
for n, ok in RESULTS:
    print(("PASS " if ok else "FAIL ") + n)
print(f"{len(RESULTS) - len(fails)}/{len(RESULTS)} checks passed")
sys.exit(1 if fails else 0)
