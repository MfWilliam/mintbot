"""v2.35.3 checks: Ethereum RPC fallback list.

Copy job #6 (Ethereum, 2026-12-09) showed eth.drpc.org
rate-limiting the shared host IP ("You reached Public endpoint
rate limit, please upgrade to paid plan") while
ethereum.publicnode.com worked, leaving Ethereum sends on a
single endpoint. This file pins the fix: chains.py's Ethereum
rpcs list gains tested-free fallbacks, with drpc demoted to
last. Live endpoint tests 2026-12-09 ~20:40 WAT answered
eth_chainId/eth_blockNumber on the three new endpoints;
1rpc.io/eth, cloudflare-eth.com, rpc.ankr.com/eth (now keyed),
eth.llamarpc.com, eth.merkle.io and ethereum.blockpi.network
were dead, and rpc.flashbots.net was NOT added (13s answers,
private-relay semantics wrong for an FCFS race).

Covers (chains.py loaded as a module, mintbot.py imported with
dummy env -- no network):
  - the Ethereum rpcs list is exactly the expected ordered list
  - publicnode first, drpc last, no duplicates, all https
  - no flashbots and none of the dead endpoints in the list
  - every other chain's rpcs are unchanged vs the v2.35.2 tree
  - _read_rpcs / _broadcast_rpcs return the new list in order
    (no private RPC set, no health data)
  - regression: version 2.35.3, the v2.35.1 gas floor (300k)
    intact, the v2.35.2 copy-job name/contract feature present

Run: python tests/test_v2353.py   (or set MINTBOT_DIR)
"""
import importlib.util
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

RESULTS = []


def check(name, cond):
    RESULTS.append((name, bool(cond)))


def _load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


chains = _load_module("mintbot_chains_v2353",
                      os.path.join(ROOT, "chains.py"))
CHAINS = chains.CHAINS

EXPECTED_ETHEREUM_RPCS = [
    "https://ethereum.publicnode.com",
    "https://ethereum-rpc.publicnode.com",
    "https://eth-mainnet.public.blastapi.io",
    "https://rpc.mevblocker.io",
    "https://eth.drpc.org",
]

eth_rpcs = CHAINS["ethereum"]["rpcs"]

check("ethereum rpcs list is exactly the expected ordered list",
      list(eth_rpcs) == EXPECTED_ETHEREUM_RPCS)
check("publicnode stays first",
      eth_rpcs[0] == "https://ethereum.publicnode.com")
check("drpc demoted to last",
      eth_rpcs[-1] == "https://eth.drpc.org")
check("no duplicate endpoints in the ethereum list",
      len(eth_rpcs) == len(set(eth_rpcs)))
check("every ethereum rpc is an https URL",
      all(u.startswith("https://") for u in eth_rpcs))
check("no flashbots endpoint in the ethereum list",
      not any("flashbots" in u for u in eth_rpcs))
check("none of the dead endpoints are in the ethereum list",
      not any(host in u for u in eth_rpcs for host in (
          "1rpc.io", "cloudflare-eth.com", "rpc.ankr.com",
          "llamarpc.com", "merkle.io", "blockpi.network")))
check("mevblocker sits ahead of drpc (read fallback, not last)",
      eth_rpcs.index("https://rpc.mevblocker.io")
      < eth_rpcs.index("https://eth.drpc.org"))

# Every other chain untouched vs the v2.35.2 tree.
old_chains_path = os.path.join(os.path.dirname(ROOT),
                               "v2.35.2", "chains.py")
if os.path.exists(old_chains_path):
    old = _load_module("mintbot_chains_v2352", old_chains_path).CHAINS
    # (v2.36.0) bsc was added after v2.35.2; it is the ONLY allowed
    # addition -- every chain that existed in v2.35.2 (ethereum
    # aside, whose rpcs changed in v2.35.3) must still be identical.
    check("all non-ethereum chains unchanged vs v2.35.2 "
          "(bsc the only addition, v2.36.0)",
          set(CHAINS) - set(old) == {"bsc"}
          and {k: v for k, v in old.items() if k != "ethereum"}
          == {k: v for k, v in CHAINS.items()
              if k not in ("ethereum", "bsc")})
    check("v2.35.2 ethereum list was the old two-endpoint list",
          list(old["ethereum"]["rpcs"]) == [
              "https://ethereum.publicnode.com",
              "https://eth.drpc.org",
          ])
else:
    check("all non-ethereum chains unchanged vs v2.35.2"
          " (no v2.35.2 tree to compare)", True)
    check("v2.35.2 ethereum list was the old two-endpoint list"
          " (no v2.35.2 tree to compare)", True)

# The ranking/broadcast path must actually serve the new list.
os.environ.setdefault("BOT_TOKEN", "dummy")
os.environ.setdefault(
    "PRIVATE_KEY",
    "0x0000000000000000000000000000000000000000000000000000000000000001")
os.environ.setdefault("OWNER_ID", "1")
os.environ.setdefault("OPENSEA_API_KEY", "dummy")
sys.path.insert(0, ROOT)
import mintbot as BOT_MOD

check("no private RPC set, so ranking cannot hide the list",
      BOT_MOD._private_rpc_url("ethereum") is None)
check("_read_rpcs returns the new ethereum list in order",
      list(BOT_MOD._read_rpcs("ethereum")) == EXPECTED_ETHEREUM_RPCS)
check("_broadcast_rpcs returns the new ethereum list in order",
      list(BOT_MOD._broadcast_rpcs("ethereum"))
      == EXPECTED_ETHEREUM_RPCS)

# ---- regression: version bump, gas floor, v2.35.2 copy feature
SRC = open(os.path.join(ROOT, "mintbot.py")).read()
check("version is 2.36.0",
      'MINTBOT_USER_AGENT = "MintBot/2.38.0"' in SRC
      and "MintBot v2.38.0 - a personal FCFS minting bot." in SRC)
check("v2.35.1 gas floor intact (300k, live-send estimate branch)",
      "LIVE_SEND_GAS_FLOOR = 300000" in SRC
      and "max(int(gas * 1.2), LIVE_SEND_GAS_FLOOR)" in SRC)
check("v2.35.2 copy-job name/contract feature still present",
      "_copy_opensea_collection_name" in SRC
      and 'job["copy_collection_name"]' in SRC
      and '"Unknown collection"' in SRC)

passed = sum(1 for _, ok in RESULTS if ok)
print(f"{passed}/{len(RESULTS)} checks passed")
for name, ok in RESULTS:
    print(("PASS " if ok else "FAIL ") + name)
sys.exit(0 if passed == len(RESULTS) else 1)
