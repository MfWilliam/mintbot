"""v2.24.0 checks: per-job --tip (custom priority fee), available on
/mintcalldata, both one-line /mint forms, and the guided flow.

Covers:
1. _fees_from_history: tip_override_wei replaces the chain default,
   still gets the per-attempt bump, None is the unchanged old path.
2. _parse_tip_flag: parses --tip <gwei>, same error discipline as
   _parse_fee_cap_flags (a bad value is an error, not a silent
   default).
3. _tip_exceeds_fee_cap: the arm-time refusal check.
4. _fee_caps_line: shows the custom tip alongside fee caps.
5. _mint_tx_dict: tip_override_wei only applies when fee_fields is
   None (a pre-fetched dict already has its tip baked in) -- never
   double-applies or silently overrides a pre-computed fee dict.

Run: python tests/test_v2240.py   (or set MINTBOT_DIR)
"""
import ast
import os
import sys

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


class FakeWeb3Static:
    @staticmethod
    def to_wei(value, unit):
        assert unit == "gwei"
        return int(round(float(value) * 1_000_000_000))

    @staticmethod
    def from_wei(value, unit):
        assert unit in ("gwei", "ether")
        divisor = 1_000_000_000 if unit == "gwei" else 1_000_000_000_000_000_000
        return float(value) / divisor

    @staticmethod
    def to_checksum_address(addr):
        return addr


# ---------------------------------------------------------------
# Part 1: _fees_from_history with a custom tip
# ---------------------------------------------------------------
ns1 = {"CHAINS": {"base": {"priority_fee_gwei": 0.1},
                  "ethereum": {"priority_fee_gwei": 1.0}},
       "Web3": FakeWeb3Static}
lift(ns1, "_fees_from_history")
fees_from_history = ns1["_fees_from_history"]

base_fee = 1_000_000_000  # 1 gwei
no_override = fees_from_history(base_fee, "base", attempt=0)
check("no override -> uses the chain's own default tip (Base: 0.1 gwei)",
      no_override["maxPriorityFeePerGas"] == 100_000_000)

custom = fees_from_history(base_fee, "base", attempt=0, tip_override_wei=2_000_000_000)
check("custom tip overrides the chain default entirely (2 gwei, not 0.1)",
      custom["maxPriorityFeePerGas"] == 2_000_000_000)

custom_retry = fees_from_history(base_fee, "base", attempt=2, tip_override_wei=2_000_000_000)
check("a custom tip still gets the same +0.1 gwei/attempt bump the chain "
      "default always got, so a retry still outbids its own earlier attempt",
      custom_retry["maxPriorityFeePerGas"] == 2_000_000_000 + 200_000_000)

check("a custom tip still respects the maxFeePerGas floor (tip + 0.05 gwei) "
      "when the base fee is low enough that the cap would otherwise sit below it",
      fees_from_history(1, "base", attempt=0, tip_override_wei=2_000_000_000)
      ["maxFeePerGas"] == 2_000_000_000 + 50_000_000)

eth_default = fees_from_history(base_fee, "ethereum", attempt=0)
check("a DIFFERENT chain's own default (Ethereum: 1.0 gwei) is untouched by "
      "the Base examples above -- no cross-chain bleed introduced",
      eth_default["maxPriorityFeePerGas"] == 1_000_000_000)

# ---------------------------------------------------------------
# Part 2: _parse_tip_flag
# ---------------------------------------------------------------
ns2 = {"Web3": FakeWeb3Static}
lift(ns2, "_parse_tip_flag")
parse_tip = ns2["_parse_tip_flag"]

check("no --tip in args -> (None, None), the chain default silently applies",
      parse_tip(["robinhood", "0xabc"]) == (None, None))
check("--tip with a valid gwei value parses to wei",
      parse_tip(["--tip", "2"]) == (2_000_000_000, None))
check("--tip with a fractional gwei value parses correctly",
      parse_tip(["--tip", "1.5"]) == (1_500_000_000, None))
tv, terr = parse_tip(["--tip"])
check("--tip with no following value is an error, not a silent None",
      tv is None and terr is not None)
tv2, terr2 = parse_tip(["--tip", "notanumber"])
check("--tip with a non-numeric value is an error, not a silent default",
      tv2 is None and terr2 is not None)
tv3, terr3 = parse_tip(["--tip", "-1"])
check("--tip with a negative value is an error, not silently accepted",
      tv3 is None and terr3 is not None)

# ---------------------------------------------------------------
# Part 3: _tip_exceeds_fee_cap
# ---------------------------------------------------------------
ns3 = {"Web3": FakeWeb3Static}
lift(ns3, "_tip_exceeds_fee_cap")
exceeds = ns3["_tip_exceeds_fee_cap"]

check("no max_fee_wei set -> never exceeds (nothing to compare against)",
      exceeds(5_000_000_000, None) is False)
check("no tip set -> never exceeds (nothing to check)",
      exceeds(None, 1_000_000_000) is False)
check("a tip + its 0.05 gwei floor safely under the cap -> does not exceed",
      exceeds(1_000_000_000, 2_000_000_000) is False)
check("a tip whose floor would already sit above the cap -> exceeds, "
      "refuse to arm rather than silently clamp",
      exceeds(2_000_000_000, 1_000_000_000) is True)

# ---------------------------------------------------------------
# Part 4: _fee_caps_line shows the tip
# ---------------------------------------------------------------
ns4 = {"Web3": FakeWeb3Static}
lift(ns4, "_fee_caps_line")
fee_caps_line = ns4["_fee_caps_line"]

check("a job with no caps and no tip shows nothing",
      fee_caps_line({}) == "")
check("a job with only a custom tip shows the tip line, no 'Fee caps:' line",
      "Custom tip" in fee_caps_line({"tip_wei": 2_000_000_000})
      and "Fee caps:" not in fee_caps_line({"tip_wei": 2_000_000_000}))
both = fee_caps_line({"max_fee_wei": 1_000_000_000_000_000, "tip_wei": 2_000_000_000})
check("a job with both a fee cap and a custom tip shows both lines",
      "Fee caps:" in both and "Custom tip" in both)

# ---------------------------------------------------------------
# Part 5: _mint_tx_dict only applies tip_override_wei when it builds
# its own fee_fields (i.e. fee_fields=None) -- never double-applies
# on top of an already-built dict.
# ---------------------------------------------------------------
CALLS = []


def make_mint_tx_dict_ns():
    # (v2.35.1) _mint_tx_dict's estimate branch now reads the
    # module-level LIVE_SEND_GAS_FLOOR, so the lifted namespace
    # must provide it -- same value as the module constant.
    ns = {"Web3": FakeWeb3Static, "CHAINS": {"base": {"chain_id": 8453}},
          "LIVE_SEND_GAS_FLOOR": 300000}

    def fake_wallet_snapshot_batch(w3, chain_key, addrs, attempt=0,
                                   tip_override_wei=None):
        CALLS.append(("snapshot", tip_override_wei))
        return None  # force the sequential fallback below

    def fake_fee_fields(w3, chain_key, attempt=0, tip_override_wei=None):
        CALLS.append(("fee_fields", tip_override_wei))
        return {"maxFeePerGas": 1, "maxPriorityFeePerGas": 1}

    class FakeEth:
        @staticmethod
        def get_transaction_count(addr, block):
            return 7

        @staticmethod
        def estimate_gas(tx):
            return 100000

    class FakeW3:
        eth = FakeEth()

    ns["_wallet_snapshot_batch"] = fake_wallet_snapshot_batch
    ns["_fee_fields"] = fake_fee_fields
    ns["enc_uint"] = lambda q: b""
    ns["FakeW3"] = FakeW3
    return ns


ns5 = make_mint_tx_dict_ns()
lift(ns5, "_mint_tx_dict")
mint_tx_dict = ns5["_mint_tx_dict"]
w3 = ns5["FakeW3"]()

CALLS.clear()
mint_tx_dict(w3, "base", "0xcontract", 1, 0, b"\x00\x00\x00\x00",
            None, None, "0xacct", attempt=0, tip_override_wei=5_000_000_000)
check("fee_fields=None: tip_override_wei is passed through to the "
      "functions that actually build the fee dict",
      any(c == ("fee_fields", 5_000_000_000) for c in CALLS))

CALLS.clear()
mint_tx_dict(w3, "base", "0xcontract", 1, 0, b"\x00\x00\x00\x00",
            None, None, "0xacct", attempt=0, nonce=9,
            fee_fields={"maxFeePerGas": 999, "maxPriorityFeePerGas": 999},
            tip_override_wei=5_000_000_000)
check("a pre-fetched fee_fields dict is used as-is -- tip_override_wei is "
      "never applied a second time on top of it",
      not CALLS)

fails = [n for n, ok in RESULTS if not ok]
for n, ok in RESULTS:
    print(("PASS " if ok else "FAIL ") + n)
print(f"{len(RESULTS) - len(fails)}/{len(RESULTS)} checks passed")
sys.exit(1 if fails else 0)
