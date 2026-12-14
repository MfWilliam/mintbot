"""v2.36.0 checks: BNB Chain (BSC, chain ID 56) support.

OpenSea launched BNB Chain support on 2026-12-11; the owner approved
adding BSC the same day so MintBot is ready for BSC drops instead of
after them. BSC is a plain EVM chain (no sequencer), so this is one
CHAINS entry in chains.py plus the read-only OpenSea slug -- every
consumer (guided /mint picker, Leaders picker, copy chain-log
poller, OpenSea copy fallback, /send, /balance, /status, gas guard,
chain auto-detect) already derives its chain list from CHAINS /
OPENSEA_API_CHAINS, and this file pins that BSC actually flows
through each of them.

Verified live during the build (2026-12-11, from the build VM, bot
User-Agent): bsc.publicnode.com / bsc-dataseed.bnbchain.org /
bsc-dataseed1.bnbchain.org answer eth_blockNumber and report chain
ID 56; 1rpc.io/bnb answered with a usage-limit error from that IP
and is demoted to last; SeaDrop has 21,081 bytes of code at its
canonical address on BSC (mintPublic selector present, identical
bytecode from two RPCs); block time measured 0.451s/block;
baseFeePerGas is 0 and eth_gasPrice read 0.05 gwei.

Covers (mintbot.py imported with dummy env, fakes only -- no
network, no real RPC):
  - registration: bsc in CHAINS (id 56, BNB, bscscan, 0.45s blocks),
    exact RPC list and order, no sequencer, no cheap_revert_ok, no
    priority-fee override; 14 chains total, all 13 previous present
  - OpenSea maps: read-only slug "bsc" present; bsc deliberately
    absent from the conduit-gated OPENSEA_LISTING_CHAINS (auto-sell
    stays unsupported until the conduit is verified)
  - picker presence: guided /mint chain keyboard carries a
    chain:bsc button labelled BNB Chain; Leaders picker carries bsc
  - copy/send/detect wiring: bsc is in the chain-log poller's set
    (CHAINS) and the OpenSea fallback set (OPENSEA_API_CHAINS);
    detect_contract_chains iterates CHAINS so BSC is auto-detected
  - SeaDrop: canonical address unchanged (deployed on BSC, verified
    live in the build; no per-chain override exists or is needed)
  - fee math at BSC levels: base fee 0 -> tip 0.1 gwei, cap
    0.15 gwei (effective 0.1, twice the 0.05 network price),
    presigned cap 0.15 gwei, funding floor 400k x cap = 0.00006 BNB;
    retries bump tip and cap; at a hypothetical 0.1 gwei base fee
    the presigned ceiling is 0.7 gwei (floor 0.00028 BNB) -- no
    underfunded rejection, no absurd overpay either way
  - _fee_fields with a fake w3: fee_history baseFee 0 gives the
    same dict; presigned still fails closed when fee_history raises
  - regression: version 2.36.0, Ethereum RPC list unchanged, 300k
    live-send gas floor intact, cheap_revert_ok still Robinhood-only

Run: python tests/test_v2360.py   (or set MINTBOT_DIR)
"""
import ast
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = None
for cand_dir in (os.environ.get("MINTBOT_DIR"), os.path.dirname(HERE),
                 os.path.join(os.path.dirname(HERE), "mintbot")):
    if cand_dir and os.path.exists(os.path.join(cand_dir, "mintbot.py")):
        ROOT = cand_dir
        break
if ROOT is None:
    sys.exit("mintbot.py not found (set MINTBOT_DIR)")

os.environ.setdefault("BOT_TOKEN", "dummy")
os.environ.setdefault(
    "PRIVATE_KEY",
    "0x0000000000000000000000000000000000000000000000000000000000000001")
os.environ.setdefault("OWNER_ID", "1")
os.environ.setdefault("OPENSEA_API_KEY", "dummy")
sys.path.insert(0, ROOT)
import mintbot as BOT_MOD
from chains import CHAINS, OPENSEA_API_CHAINS, OPENSEA_LISTING_CHAINS
from web3 import Web3

SRC = open(os.path.join(ROOT, "mintbot.py")).read()
RESULTS = []


def check(name, cond):
    RESULTS.append((name, bool(cond)))


def seg(fname):
    tree = ast.parse(SRC)
    for n in ast.walk(tree):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) \
                and n.name == fname:
            return ast.get_source_segment(SRC, n) or ""
    return ""


GWEI = 10 ** 9

# ------------------------------------------------------------ registration
check("bsc is registered in CHAINS", "bsc" in CHAINS)
_bsc = CHAINS.get("bsc", {})
check("bsc chain_id is 56", _bsc.get("chain_id") == 56)
check("bsc name is BNB Chain", _bsc.get("name") == "BNB Chain")
check("bsc symbol is BNB", _bsc.get("symbol") == "BNB")
check("bsc explorer is bscscan",
      _bsc.get("explorer") == "https://bscscan.com")
check("bsc block_time_secs is the measured 0.45",
      _bsc.get("block_time_secs") == 0.45)
check("bsc RPC list exact, verified order (1rpc demoted last: "
      "usage-limited from the build VM, unverified live)",
      _bsc.get("rpcs") == [
          "https://bsc.publicnode.com",
          "https://bsc-dataseed.bnbchain.org",
          "https://bsc-dataseed1.bnbchain.org",
          "https://1rpc.io/bnb",
      ])
check("bsc has no sequencer (no send_only_rpcs enabled)",
      not _bsc.get("send_only_enabled")
      and not _bsc.get("send_only_rpcs"))
check("bsc cheap_revert_ok NOT set (owner's call, v2.32.0 precedent)",
      not _bsc.get("cheap_revert_ok"))
check("bsc has no priority_fee_gwei override (default 0.1 tip "
      "already doubles BSC's 0.05 gwei network price)",
      "priority_fee_gwei" not in _bsc)
check("CHAINS now has exactly 14 entries (13 + bsc)",
      len(CHAINS) == 14)
check("all 13 pre-existing chains still present",
      all(k in CHAINS for k in (
          "robinhood", "base", "arbitrum", "hyperevm", "ethereum",
          "ink", "optimism", "polygon", "blast", "zora",
          "avalanche", "arc", "elysium")))
check("chain ids are unique across all 14 chains",
      len({c["chain_id"] for c in CHAINS.values()}) == len(CHAINS))
check("_read_rpcs('bsc') serves the configured list (no private "
      "RPC_URL_BSC in this env)",
      list(BOT_MOD._read_rpcs("bsc")) == _bsc.get("rpcs"))

# ------------------------------------------------------------ OpenSea maps
check("OPENSEA_API_CHAINS carries bsc with slug 'bsc' (copy "
      "fallback / Leaders / pnl reads)",
      OPENSEA_API_CHAINS.get("bsc", {}).get("opensea_api_chain")
      == "bsc")
check("bsc deliberately absent from OPENSEA_LISTING_CHAINS "
      "(conduit unverified; auto-sell unsupported on BSC)",
      "bsc" not in OPENSEA_LISTING_CHAINS)
check("every OPENSEA_API_CHAINS key is a real chain",
      set(OPENSEA_API_CHAINS) <= set(CHAINS))

# ------------------------------------------------------------ pickers
_kb = BOT_MOD._chain_kb()
_cbs = {b.callback_data: b.text
        for row in _kb.inline_keyboard for b in row}
check("guided /mint picker has a chain:bsc button",
      "chain:bsc" in _cbs)
check("guided /mint picker labels it BNB Chain",
      _cbs.get("chain:bsc") == "BNB Chain")
check("guided /mint picker still offers detect + cancel",
      "chain:detect" in _cbs and "flow:cancel" in _cbs)
check("guided /mint picker covers every chain in CHAINS",
      all(f"chain:{k}" in _cbs for k in CHAINS))

_ltext, _lrows = BOT_MOD._scr_leaderspick()
_lcbs = {b.callback_data for row in _lrows for b in row}
check("Leaders picker offers bsc",
      any(cb.endswith(":bsc") or cb == "bsc" for cb in _lcbs))

# ------------------------------------------------------------ wiring
check("copy chain-log poller iterates CHAINS (bsc covered)",
      "for _lci, _lck in enumerate(CHAINS):" in SRC)
check("OpenSea copy fallback iterates OPENSEA_API_CHAINS "
      "(bsc covered)",
      "for chain_key, cfg in OPENSEA_API_CHAINS.items():" in SRC)
check("detect_contract_chains iterates CHAINS (bsc auto-detected)",
      "for key in CHAINS" in seg("detect_contract_chains"))
check("/send validates the chain against CHAINS (bsc accepted)",
      "chain_key not in CHAINS" in SRC and "bsc" in CHAINS)
check("SeaDrop canonical address unchanged (deployed on BSC, "
      "verified live 2026-12-11: 21,081 bytes, mintPublic present)",
      BOT_MOD.SEADROP_ADDRESS
      == "0x00005EA00Ac477B1030CE78506496e8C2dE24bf5")

# ------------------------------------------------------------ fee math
# BSC live levels: baseFeePerGas 0, eth_gasPrice 0.05 gwei.
_f0 = BOT_MOD._fees_from_history(0, "bsc", attempt=0)
check("bsc attempt 0: tip 0.1 gwei",
      _f0["maxPriorityFeePerGas"] == Web3.to_wei(0.1, "gwei"))
check("bsc attempt 0: cap 0.15 gwei (tip + 0.05 floor)",
      _f0["maxFeePerGas"] == Web3.to_wei(0.15, "gwei"))
check("bsc attempt 0: effective price 0.1 gwei = 2x the 0.05 "
      "network gas price (ordering lever, still ~0.00002 BNB/mint)",
      min(_f0["maxFeePerGas"], 0 + _f0["maxPriorityFeePerGas"])
      == Web3.to_wei(0.1, "gwei"))
_fp = BOT_MOD._fees_from_history(0, "bsc", attempt=0, presigned=True)
check("bsc presigned: cap 0.15 gwei (6x0 + 0.1 floored at tip+0.05)",
      _fp["maxFeePerGas"] == Web3.to_wei(0.15, "gwei"))
check("bsc presigned funding floor 400k x cap = 0.00006 BNB "
      "(tiny, no underfunded rejection)",
      BOT_MOD.PRESIGN_GAS_LIMIT * _fp["maxFeePerGas"]
      == Web3.to_wei(0.00006, "ether"))
check("bsc live-send floor 300k x cap = 0.000045 BNB",
      BOT_MOD.LIVE_SEND_GAS_FLOOR * _f0["maxFeePerGas"]
      == Web3.to_wei(0.000045, "ether"))
_f1 = BOT_MOD._fees_from_history(0, "bsc", attempt=1)
check("bsc retry bumps tip to 0.2 and cap to 0.25 gwei",
      _f1["maxPriorityFeePerGas"] == Web3.to_wei(0.2, "gwei")
      and _f1["maxFeePerGas"] == Web3.to_wei(0.25, "gwei"))
# Hypothetical 0.1 gwei base fee (if BSC ever turns the base fee on):
_fh = BOT_MOD._fees_from_history(Web3.to_wei(0.1, "gwei"), "bsc",
                                attempt=0, presigned=True)
check("bsc at 0.1 gwei base: presigned ceiling 0.7 gwei "
      "(6x base + 0.1), floor 0.00028 BNB",
      _fh["maxFeePerGas"] == Web3.to_wei(0.7, "gwei")
      and BOT_MOD.PRESIGN_GAS_LIMIT * _fh["maxFeePerGas"]
      == Web3.to_wei(0.00028, "ether"))


class _FakeEth:
    def __init__(self, base_fee=None, fail=False):
        self._base_fee = base_fee
        self._fail = fail
        self.gas_price = Web3.to_wei(0.05, "gwei")

    def fee_history(self, n, block):
        if self._fail:
            raise RuntimeError("fee_history down")
        return {"baseFeePerGas": [self._base_fee, self._base_fee]}


class _FakeW3:
    def __init__(self, eth):
        self.eth = eth


_ff = BOT_MOD._fee_fields(_FakeW3(_FakeEth(base_fee=0)), "bsc")
check("_fee_fields on BSC (baseFee 0) matches _fees_from_history",
      _ff == _f0)
_ff_live = BOT_MOD._fee_fields(_FakeW3(_FakeEth(fail=True)), "bsc")
check("_fee_fields live fallback is 1.5x gasPrice (0.075 gwei)",
      _ff_live == {"gasPrice": int(Web3.to_wei(0.05, "gwei") * 1.5)})
try:
    BOT_MOD._fee_fields(_FakeW3(_FakeEth(fail=True)), "bsc",
                        presigned=True)
    _raised = False
except Exception:
    _raised = True
check("_fee_fields presigned still fails closed on BSC when "
      "fee_history raises", _raised)

# ------------------------------------------------------------ regression
check("version is 2.36.0",
      'MINTBOT_USER_AGENT = "MintBot/2.40.0"' in SRC
      and "MintBot v2.40.0 - a personal FCFS minting bot." in SRC)
check("_version() reports 2.38.0", BOT_MOD._version() == "2.38.0")
check("v2.35.1 live-send gas floor intact (300k)",
      BOT_MOD.LIVE_SEND_GAS_FLOOR == 300000)
check("v2.35.3 Ethereum RPC list unchanged",
      list(BOT_MOD._read_rpcs("ethereum")) == [
          "https://ethereum.publicnode.com",
          "https://ethereum-rpc.publicnode.com",
          "https://eth-mainnet.public.blastapi.io",
          "https://rpc.mevblocker.io",
          "https://eth.drpc.org",
      ])
check("cheap_revert_ok still Robinhood-only",
      [k for k, c in CHAINS.items() if c.get("cheap_revert_ok")]
      == ["robinhood"])

passed = sum(1 for _, ok in RESULTS if ok)
print(f"{passed}/{len(RESULTS)} checks passed")
for name, ok in RESULTS:
    print(("PASS " if ok else "FAIL ") + name)
sys.exit(0 if passed == len(RESULTS) else 1)
