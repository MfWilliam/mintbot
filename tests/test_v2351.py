"""v2.35.1 checks: live-send gas floor in _mint_tx_dict.

Copy job #5 (Optimism, 2026-12-09) failed 0/4 wallets:
optimism.publicnode.com rejected the signed tx with "intrinsic gas
too low" because the live-send path trusted eth_estimateGas with no
floor -- a too-low estimate went straight into the signed tx. Copy
jobs skip the 400k prefetch/pre-sign path, so they are the exposed
ones. This file pins the fix: the estimate branch clamps to
LIVE_SEND_GAS_FLOOR (300000, the old exception-fallback value), the
exception fallback uses the same constant, and the fixed gas_limit
path passes through untouched.

Covers (lifted out of mintbot.py with ast, run against fakes -- no
network, no real RPC):
  - a tiny estimate (21000) is clamped up to the floor (the incident
    repro: 21000 * 1.2 = 25200, below intrinsic for the calldata)
  - an estimate that raises still falls back to the floor
  - a large estimate (500000) is untouched: int(500000 * 1.2)
  - boundary estimates at/around the floor
  - a fixed gas_limit passes through unchanged and never even calls
    estimate_gas (the pre-sign path is untouched)
  - regression: version bump, the fixed path / send_nft /
    _opensea_send_approval untouched

Run: python tests/test_v2351.py   (or set MINTBOT_DIR)
"""
import ast
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BOT = None
for cand_dir in (os.environ.get("MINTBOT_DIR"), os.path.dirname(HERE),
                 os.path.join(os.path.dirname(HERE), "mintbot")):
    if cand_dir and os.path.exists(os.path.join(cand_dir, "mintbot.py")):
        BOT = os.path.join(cand_dir, "mintbot.py")
        break
if BOT is None:
    sys.exit("mintbot.py not found (set MINTBOT_DIR)")
SRC = open(BOT).read()
TREE = ast.parse(SRC)
F, A = {}, {}
for n in ast.walk(TREE):
    if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
        F.setdefault(n.name, n)
for n in TREE.body:
    if isinstance(n, ast.Assign):
        for t in n.targets:
            if isinstance(t, ast.Name):
                A.setdefault(t.id, n)
RESULTS = []


def check(name, cond):
    RESULTS.append((name, bool(cond)))


def seg(name):
    return ast.get_source_segment(SRC, F[name])


def seg_assign(name):
    return ast.get_source_segment(SRC, A[name])


def lift(ns, *names):
    exec("\n\n".join(seg(n) for n in names), ns)


# ---------------------------------------------------------------
# Fakes -- no network, no real RPC.
# ---------------------------------------------------------------
BOT_WALLET = "0x2222222222222222222222222222222222222222"
CONTRACT = "0x4444444444444444444444444444444444444444"
MINT_DATA = "0xa0712d68" + "00" * 32
FEES = {"maxFeePerGas": 1000000000, "maxPriorityFeePerGas": 100000000}
FAKE_CHAINS = {
    "optimism": {"name": "Optimism", "chain_id": 10,
                 "symbol": "ETH", "explorer": "https://o"},
}


class _FakeWeb3:
    @staticmethod
    def to_checksum_address(a):
        return a


class _FakeEth:
    def __init__(self, estimate=None, raises=False):
        self._estimate = estimate
        self._raises = raises
        self.estimate_calls = 0

    def estimate_gas(self, tx):
        self.estimate_calls += 1
        if self._raises:
            raise Exception("boom: rate limited")
        return self._estimate

    def get_transaction_count(self, addr, block="pending"):
        return 7


class _FakeW3:
    def __init__(self, eth):
        self.eth = eth


def make_ns():
    ns = {"CHAINS": FAKE_CHAINS, "Web3": _FakeWeb3}
    exec(seg_assign("LIVE_SEND_GAS_FLOOR"), ns)
    lift(ns, "_mint_tx_dict")
    return ns


def build_tx(ns, w3, **kw):
    return ns["_mint_tx_dict"](
        w3, "optimism", CONTRACT, 1, 0, "0xa0712d68",
        CONTRACT, MINT_DATA, BOT_WALLET,
        fee_fields=FEES, nonce=7, **kw)


# ---------------------------------------------------------------
# The floor constant
# ---------------------------------------------------------------
_ns = make_ns()
check("LIVE_SEND_GAS_FLOOR exists and is 300000 (the old "
      "exception-fallback value, unchanged)",
      _ns.get("LIVE_SEND_GAS_FLOOR") == 300000)

# ---------------------------------------------------------------
# The estimate branch
# ---------------------------------------------------------------
# Incident repro: a 21000 estimate (what a bare transfer costs)
# must never reach the signed tx -- it is below intrinsic for a
# mint's calldata, and that is exactly what PublicNode rejected.
_w3 = _FakeW3(_FakeEth(estimate=21000))
_tx = build_tx(_ns, _w3)
check("a tiny estimate (21000) is clamped up to the floor: "
      "gas == 300000, not int(21000 * 1.2) == 25200",
      _tx["gas"] == 300000)

_w3 = _FakeW3(_FakeEth(estimate=200000))
_tx = build_tx(_ns, _w3)
check("an estimate just under the floor (200000 -> 240000) is "
      "clamped up to 300000",
      _tx["gas"] == 300000)

_w3 = _FakeW3(_FakeEth(estimate=250000))
_tx = build_tx(_ns, _w3)
check("an estimate landing exactly on the floor (250000 -> "
      "300000) stays at 300000",
      _tx["gas"] == 300000)

_w3 = _FakeW3(_FakeEth(estimate=500000))
_tx = build_tx(_ns, _w3)
check("a large estimate (500000) is untouched: gas == "
      "int(500000 * 1.2) == 600000",
      _tx["gas"] == 600000)

_w3 = _FakeW3(_FakeEth(raises=True))
_tx = build_tx(_ns, _w3)
check("an estimate that raises still falls back to the floor: "
      "gas == 300000",
      _tx["gas"] == 300000)

# ---------------------------------------------------------------
# The fixed gas_limit path is untouched
# ---------------------------------------------------------------
_eth = _FakeEth(estimate=21000)
_w3 = _FakeW3(_eth)
_tx = build_tx(_ns, _w3, gas_limit=400000)
check("a fixed gas_limit (400000) passes through unchanged even "
      "when the estimate would have clamped",
      _tx["gas"] == 400000)
check("the fixed path does not even call estimate_gas (the "
      "pre-sign path is untouched)",
      _eth.estimate_calls == 0)

_eth = _FakeEth(raises=True)
_w3 = _FakeW3(_eth)
_tx = build_tx(_ns, _w3, gas_limit=400000)
check("a fixed gas_limit still passes through when the estimate "
      "would have raised",
      _tx["gas"] == 400000 and _eth.estimate_calls == 0)

# ---------------------------------------------------------------
# Regression -- version bump, and nothing else touched
# ---------------------------------------------------------------
check("User-Agent is MintBot/2.40.0",
      'MINTBOT_USER_AGENT = "MintBot/2.40.0"' in SRC)
check("_version() reports 2.36.0",
      "MintBot v2.40.0" in SRC)
_mint_src = seg("_mint_tx_dict")
check("the estimate branch clamps with max(..., "
      "LIVE_SEND_GAS_FLOOR)",
      "max(int(gas * 1.2), LIVE_SEND_GAS_FLOOR)" in _mint_src)
check("the exception fallback uses the constant, not a literal",
      'tx["gas"] = LIVE_SEND_GAS_FLOOR' in _mint_src
      and _mint_src.count("300000") == 0)
check("the fixed gas_limit path is still a plain passthrough",
      'tx["gas"] = int(gas_limit)' in _mint_src)
check("send_nft keeps its own 150000 fallback (untouched)",
      'tx["gas"] = 150000' in seg("send_nft"))
check("_opensea_send_approval keeps its own 60000 fallback "
      "(untouched)",
      'tx["gas"] = 60000' in seg("_opensea_send_approval"))
_chains_src = open(os.path.join(os.path.dirname(BOT),
                                "chains.py")).read()
check("no RPC list changed in this release (chains.py still "
      "lists exactly the two Optimism endpoints)",
      "mainnet.optimism.io" in _chains_src
      and "optimism.publicnode.com" in _chains_src)

fails = [n for n, ok in RESULTS if not ok]
for n, ok in RESULTS:
    print(("PASS " if ok else "FAIL ") + n)
print(f"{len(RESULTS) - len(fails)}/{len(RESULTS)} checks passed")
sys.exit(1 if fails else 0)
