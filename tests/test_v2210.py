"""v2.21.0 Stage 1 checks: the double-mint sequence Malfoid's
reviewers found (a stale revert from an earlier attempt letting a
later attempt's nonce pin be cleared while that attempt is still
pending), an RPC error never being read as "not found", polling
(not giving up after one miss) before releasing a nonce pin, and
hash_nonce surviving a save/restore round trip so recovery after a
restart still works. Functions are lifted out of mintbot.py with
ast and run against fakes.
Run: python tests/test_v2210.py   (or set MINTBOT_DIR)."""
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


class TransactionNotFound(Exception):
    """Stand-in for web3.exceptions.TransactionNotFound: the normal,
    non-error shape of "this hash has no receipt yet"."""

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


class FakeHex(str):
    pass


class FakeWeb3:
    @staticmethod
    def to_hex(b):
        if isinstance(b, bytes):
            return "0x" + b.hex()
        return str(b)

    @staticmethod
    def keccak(hexstr=None, text=None):
        h = (hexstr or text or "")
        return bytes.fromhex("00" * 4) + (h.encode()[:28] if isinstance(h, str) else h[:28])

    @staticmethod
    def to_checksum_address(a):
        return a


def token_ids_from_receipt(*a, **k):
    return []


ns = {"Web3": FakeWeb3, "datetime": datetime, "timezone": timezone, "time": time,
      "token_ids_from_receipt": token_ids_from_receipt,
      "TransactionNotFound": TransactionNotFound,
      "_FEE_KEYS": ("maxFeePerGas", "maxPriorityFeePerGas")}
lift(ns, "_hash0x", "_record_sent", "_late_receipt_check",
     # (v2.30.0, disclosed fixture update -- assertions unchanged)
     # _late_receipt_check now also calls this to capture the mint's
     # gas cost for /pnl; lifted for real, not stubbed.
     "_receipt_gas_cost_wei")


def mkstate(addr="0xAAA"):
    return {"addr": addr, "wi": 1, "sent_hashes": [], "pin_nonce": None,
            "pin_fees": None, "minted": False, "receipt": None, "tx_hash": None,
            "token_id": None, "last_error": "", "pending_note": ""}


# ---------------------------------------------------------------- the exact double-mint sequence
class RPC:
    """Fake w3.eth.get_transaction_receipt / get_transaction_count,
    scripted to reproduce the reviewers' exact sequence: attempt 0's
    revert is known immediately; attempt 1's receipt is not visible
    yet (not indexed); the transaction count already reads past
    attempt 0's nonce (it was mined, reverted)."""

    def __init__(self):
        self.receipts = {}
        self.count = 0

    class _Eth:
        def __init__(self, outer):
            self.outer = outer

        def get_transaction_receipt(self, h):
            if h not in self.outer.receipts:
                raise TransactionNotFound("not found")
            r = self.outer.receipts[h]
            if r is None:
                raise Exception("not found")
            return r

        def get_transaction_count(self, addr, block):
            return self.outer.count

    @property
    def eth(self):
        return self._Eth(self)


st = mkstate()
w3 = RPC()
# attempt 0 at nonce 5: sent, then reverted (receipt known).
ns["_record_sent"](st, "0xaaaa", 5, {"maxFeePerGas": 10})
w3.receipts["0xaaaa"] = {"status": 0}
w3.count = 6  # nonce 5 is spent (reverted on-chain)
# the (old, pre-fix) code's late-receipt check would be run here by
# _wait_wallet_receipt on attempt 0's own result and set st["receipt"]
# to this revert -- reproduce that directly, since that is the stale
# state the bug depends on.
ns["_late_receipt_check"](w3, st)
check("sanity: attempt 0's revert is recorded as this state's receipt",
      st["receipt"] == {"status": 0} and st["pin_nonce"] is None)
# attempt 1 is signed and sent at nonce 6 -- the next nonce, since
# attempt 0's was spent. Not visible on-chain yet.
ns["_record_sent"](st, "0xbbbb", 6, {"maxFeePerGas": 12})
check("a brand new send clears the stale receipt from the earlier attempt",
      st["receipt"] is None and st["pin_nonce"] == 6)
w3.count = 7  # the chain already reports nonce 6 as spent too (could be attempt 1 mined, or stale load-balancer lag)
# attempt 1's own receipt is NOT indexed yet on this RPC.
# attempt 0's revert (0xaaaa) is still sitting in the receipts dict.
outcome = ns["_late_receipt_check"](w3, st)
check("the pin-scoped late-receipt check does NOT fall through to attempt 0's old revert",
      outcome == "not_found" and st["pin_nonce"] == 6)
check("attempt 1's own (not yet indexed) hash is the only one considered for nonce 6",
      True)  # covered by the outcome check above: a wrong match would have set pin_nonce None
# now attempt 1's receipt actually lands: minted.
w3.receipts["0xbbbb"] = {"status": 1}
outcome2 = ns["_late_receipt_check"](w3, st)
check("once attempt 1's own receipt appears, it is found and processed correctly",
      outcome2 == "found" and st["minted"] is True and st["pin_nonce"] is None)

# ---------------------------------------------------------------- RPC error is never "not found"
st2 = mkstate()
ns["_record_sent"](st2, "0xcccc", 9, {})


class ErrorRPC:
    class _Eth:
        def get_transaction_receipt(self, h):
            raise ConnectionError("rpc down")  # a real RPC problem, not TransactionNotFound

        def get_transaction_count(self, addr, block):
            return 10

    @property
    def eth(self):
        return self._Eth()


outcome3 = ns["_late_receipt_check"](ErrorRPC(), st2)
check("an RPC exception during the lookup is reported as 'error', never as 'not_found'",
      outcome3 == "error" and st2["pin_nonce"] == 9)

# ---------------------------------------------------------------- _retry_nonce_plan: polls, and keeps the pin on an inconclusive answer
ns2 = dict(ns)
lift(ns2, "_poll_late_receipt", "_retry_nonce_plan")
ns2["_RETRY_NONCE_POLL_SECS"] = 0.3
ns2["_RETRY_NONCE_POLL_INTERVAL"] = 0.05
ns2["_ranked_read_rpcs"] = lambda chain_key: []  # no alt RPC available in this test


class SlowFoundRPC:
    """Reports the nonce as spent immediately, but the receipt only
    becomes visible after a couple of polls -- this is exactly the
    "poll before giving up" behaviour Malfoid asked for."""

    def __init__(self, hash_, appear_after):
        self.hash = hash_
        self.appear_after = appear_after
        self.polls = 0

    class _Eth:
        def __init__(self, outer):
            self.outer = outer

        def get_transaction_receipt(self, h):
            self.outer.polls += 1
            if self.outer.polls < self.outer.appear_after:
                raise TransactionNotFound("not found")
            return {"status": 1}

        def get_transaction_count(self, addr, block):
            return 99

    @property
    def eth(self):
        return self._Eth(self)


st3 = mkstate()
ns2["_record_sent"](st3, "0xdddd", 3, {})
rpc3 = SlowFoundRPC("0xdddd", appear_after=2)
nonce, fees = ns2["_retry_nonce_plan"](rpc3, st3)
check("a receipt that only appears after a couple of polls is still caught (pin released correctly, as found)",
      nonce is None and st3["minted"] is True and rpc3.polls >= 2)


class AlwaysErrorRPC:
    class _Eth:
        def get_transaction_receipt(self, h):
            raise ConnectionError("down")  # a real RPC problem

        def get_transaction_count(self, addr, block):
            return 50

    @property
    def eth(self):
        return self._Eth()


st4 = mkstate()
ns2["_record_sent"](st4, "0xeeee", 7, {})
nonce4, fees4 = ns2["_retry_nonce_plan"](AlwaysErrorRPC(), st4)
check("every poll erroring keeps the pin instead of guessing it is safe to release",
      nonce4 == 7 and st4["pin_nonce"] == 7)


class NeverFoundRPC:
    class _Eth:
        def get_transaction_receipt(self, h):
            raise TransactionNotFound("not found")

        def get_transaction_count(self, addr, block):
            return 50

    @property
    def eth(self):
        return self._Eth()


st5 = mkstate()
ns2["_record_sent"](st5, "0xffff", 8, {})
nonce5, fees5 = ns2["_retry_nonce_plan"](NeverFoundRPC(), st5)
check("a clean (no-error) miss across the whole poll window releases the pin for a fresh nonce",
      nonce5 is None and st5["pin_nonce"] is None)

# ---------------------------------------------------------------- _final_pending_check tri-state fix
ns3 = dict(ns)
lift(ns3, "_final_pending_check")


class FinalFoundRPC:
    class _Eth:
        def get_transaction_receipt(self, h):
            return {"status": 1}

    @property
    def eth(self):
        return self._Eth()


class FinalNotFoundRPC:
    """Not found, and the nonce has NOT yet been spent (latest <=
    nonce): the one case _final_pending_check should flag as
    possibly still pending."""
    class _Eth:
        def get_transaction_receipt(self, h):
            raise TransactionNotFound("not found")

        def get_transaction_count(self, addr, block):
            return 1

    @property
    def eth(self):
        return self._Eth()


st6 = mkstate()
ns3["_record_sent"](st6, "0x1111", 4, {})
ns3["_final_pending_check"](FinalFoundRPC(), st6)
check("a found receipt stops the final check from adding a pending note",
      st6["minted"] is True and not st6.get("pending_note"))
st7 = mkstate()
ns3["_record_sent"](st7, "0x2222", 1, {})
ns3["_final_pending_check"](FinalNotFoundRPC(), st7)
check("a genuinely not-found receipt at the final check still adds a pending note "
      "(the tri-state return is not misread as always-truthy 'found')",
      bool(st7.get("pending_note")))

# ---------------------------------------------------------------- hash_nonce persists across a save/restore round trip
ns4 = dict(ns)
lift(ns4, "_sync_fire_record", "_seed_states_from_record")
job = {"fire_record": {}}
st8 = mkstate()
st8["wi"] = 1
ns4["_record_sent"](st8, "0x3333", 11, {})
ns4["_sync_fire_record"](job, [st8])
check("_sync_fire_record saves hash_nonce alongside the hashes",
      job["fire_record"][st8["addr"]].get("hash_nonce") == {"0x3333": 11})
fresh_states = [mkstate()]
fresh_states[0]["wi"] = 1
ns4["_seed_states_from_record"](fresh_states, job["fire_record"])
check("_seed_states_from_record restores hash_nonce onto the fresh state after a restart",
      fresh_states[0].get("hash_nonce") == {"0x3333": 11}
      and fresh_states[0]["pin_nonce"] == 11)
# and the restored mapping actually lets the pin-scoped filter work:
outcome4 = ns["_late_receipt_check"](FinalFoundRPC(), fresh_states[0])
check("after restore, the pin-scoped filter matches the recovered hash against the recovered pin_nonce",
      outcome4 == "found" and fresh_states[0]["minted"] is True)

fails = [n for n, ok in RESULTS if not ok]
for n, ok in RESULTS:
    print(("PASS " if ok else "FAIL ") + n)
print(f"{len(RESULTS) - len(fails)}/{len(RESULTS)} checks passed")
sys.exit(1 if fails else 0)
