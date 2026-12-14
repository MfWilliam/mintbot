"""v2.35.4 checks: the copy path skips liquidity-position mints.

Copy job #30 (HyperEVM, 2026-12-10) fired on an Algebra Positions
NFT-V2 mint from watched wallet 0x74Ab...B86f, contract 0x9ea4...a3E2.
The tx broadcast cleanly but reverted on-chain: that contract is a
NonfungiblePositionManager (a DEX liquidity-position receipt, not a
collectible mint) -- mint() only succeeds when the caller deposits
pool tokens, which a copy wallet never supplies. These position NFTs
mint every few seconds on HyperEVM (token #660701+) with a ~$0.06
floor, so copying them is pure waste. Leaders already excluded them
(v2.34.5, _is_lp_position_collection); the copy detector did not.

This file pins the fix: the copy decision tree
(_copy_consider_candidate, the single funnel both the chain-log
detector and the OpenSea poll use) skips a liquidity-position mint
BEFORE the alert branch, the preflight, and any signing, and records
the skip with the collection name and full contract address so
/copyskips shows it was deliberate.

Covers (mintbot.py imported with dummy env, fakes only -- no
network, no real RPC):
  - the positions(uint256) selector is keccak256("positions(uint256)")[:4]
  - tier 1 reuses Leaders' test: a position slug, and a known
    position-manager contract, skip with NO rpc call at all; the
    "up-position-nft" narrowness guard still holds (slug alone is
    not enough). The Algebra slug does NOT match the Leaders
    pattern -- documented here as the reason tier 2 exists.
  - tier 2 (on-chain probe): an Algebra-style contract (name has
    "Position" + positions() answers 384 bytes) is skipped; a plain
    ERC721 / SeaDrop mint is not; a "Position" name WITHOUT the
    interface is not; a positions() answer shorter than 384 bytes
    is not; a bad token id never calls the chain
  - the probe result is cached per (chain, contract): a second
    check for the same contract makes no further eth call
  - an unreachable chain fails OPEN: (False, None), never an
    exception, never a blocked legit copy
  - the OpenSea event parser carries the collection slug through
    to the candidate (tier 1's fuel on the poll path)
  - decision tree, live: an Algebra-style mint is skipped (no
    preflight, no arm, skip recorded with name + full contract,
    visible in _copyskips_text) while a normal SeaDrop mint still
    fires (preflight runs, arm_job called)
  - wiring (AST): _copy_consider_candidate calls the LP check
    before its first _copy_preflight_one call
  - regression: version 2.35.4, the v2.35.1 gas floor (300k)
    intact, the v2.35.2 copy-job name/contract feature present,
    the v2.35.3 Ethereum RPC list unchanged

Run: python tests/test_v2354.py   (or set MINTBOT_DIR)
"""
import asyncio
import ast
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

os.environ.setdefault("BOT_TOKEN", "dummy")
os.environ.setdefault(
    "PRIVATE_KEY",
    "0x0000000000000000000000000000000000000000000000000000000000000001")
os.environ.setdefault("OWNER_ID", "1")
os.environ.setdefault("OPENSEA_API_KEY", "dummy")
sys.path.insert(0, ROOT)
import mintbot as BOT_MOD
from web3 import Web3

SRC = open(os.path.join(ROOT, "mintbot.py")).read()
TREE = ast.parse(SRC)
FDEFS = {}
for n in ast.walk(TREE):
    if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
        FDEFS.setdefault(n.name, n)

RESULTS = []


def check(name, cond):
    RESULTS.append((name, bool(cond)))


# ---------------------------------------------------------------- fakes
NAME_SELECTOR = "0x06fdde03"
POSITIONS_SELECTOR = "0x99fbab88"


def _abi_encode_str(s):
    b = s.encode("utf-8")
    pad = (32 - len(b) % 32) % 32
    return (32).to_bytes(32, "big") + len(b).to_bytes(32, "big") \
        + b + b"\x00" * pad


class FakeEth:
    """eth.call dispatcher: name() and positions(uint256) only.
    name=None -> the contract has no name(); positions=None -> the
    contract has no positions() (both raise, like a real call to a
    missing selector). Every call is recorded."""

    def __init__(self, name="Algebra Positions NFT-V2",
                 positions=b"\x00" * 384):
        self.name = name
        self.positions = positions
        self.calls = []

    def call(self, tx, block="latest"):
        data = str(tx.get("data") or "")
        self.calls.append(data)
        if data.startswith(NAME_SELECTOR):
            if self.name is None:
                raise Exception("execution reverted: no name()")
            return _abi_encode_str(self.name)
        if data.startswith(POSITIONS_SELECTOR):
            if self.positions is None:
                raise Exception("execution reverted: no positions()")
            return self.positions
        raise Exception("execution reverted: unknown selector")


class FakeW3:
    def __init__(self, **kw):
        self.eth = FakeEth(**kw)


ALGEBRA_ADDR = "0x9ea400000000000000000000000000000000a3e2"
SEADROP_ADDR = "0x00005EA00Ac477B1030CE78506496e8C2dE24bf5"
UNISWAP_V3_MANAGER = "0xc36442b4a4522e871399cd717abdd847ab11fe88"
WATCHED = "0x74ab0000000000000000000000000000000000b86f"
BOT_WALLET = "0x1111111111111111111111111111111111111111"


def _clear_cache():
    BOT_MOD._LP_POSITION_CHECK_CACHE.clear()


def _check_with_fake(fake_w3, chain, contract, token_id, slug=None):
    _clear_cache()
    old = BOT_MOD.get_w3
    BOT_MOD.get_w3 = lambda c: fake_w3
    try:
        return BOT_MOD._copy_lp_position_check_sync(
            chain, contract, token_id, slug)
    finally:
        BOT_MOD.get_w3 = old


# ---------------------------------------------------------------- selector
check("positions selector is keccak256('positions(uint256)')[:4]",
      BOT_MOD._POSITIONS_FN_SELECTOR
      == "0x" + Web3.keccak(text="positions(uint256)")[:4].hex()
      == POSITIONS_SELECTOR)

# ---------------------------------------------------------------- tier 1
_no_rpc = FakeW3(name=None, positions=None)
old_get_w3 = BOT_MOD.get_w3
BOT_MOD.get_w3 = lambda c: (_ for _ in ()).throw(
    AssertionError("get_w3 must not be called for a tier-1 hit"))
try:
    _clear_cache()
    res = BOT_MOD._copy_lp_position_check_sync(
        "robinhood", "0x2ebd7b85a4e08d5b508b04ba147976c94afe6590",
        "721360026",
        slug="ramses-v3-non-fungible-position-721360026")
    check("tier 1: position slug skips, no RPC at all",
          res == (True, "ramses-v3-non-fungible-position-721360026")
          and len(_no_rpc.eth.calls) == 0)
    _clear_cache()
    res = BOT_MOD._copy_lp_position_check_sync(
        "ethereum", UNISWAP_V3_MANAGER, "12345", slug=None)
    check("tier 1: known position-manager contract skips, no RPC",
          res == (True, None))
finally:
    BOT_MOD.get_w3 = old_get_w3

# The Algebra slug is the reason tier 2 exists: the Leaders
# pattern does not match "algebra-positions-nft-v2" (no v3/v4
# marker, no trailing digits), so tier 1 alone would have missed
# copy job #30's contract even on the OpenSea path.
check("tier 1 gap (why tier 2 exists): the Algebra slug does NOT "
      "match the Leaders pattern",
      BOT_MOD._is_lp_position_collection(
          "algebra-positions-nft-v2", ALGEBRA_ADDR) is False)

# The Leaders narrowness guard still holds: "position" on its own
# is not enough -- here the slug does not match AND the name alone
# must not carry it (positions() missing).
res = _check_with_fake(FakeW3(name="Up Position NFT", positions=None),
                       "robinhood", SEADROP_ADDR, "7",
                       slug="up-position-nft")
check("narrowness: 'up-position-nft' slug + Position name, no "
      "interface -> NOT skipped",
      res == (False, "Up Position NFT"))
check("Leaders guard itself still excludes nothing on that slug",
      BOT_MOD._is_lp_position_collection("up-position-nft",
                                         SEADROP_ADDR) is False)

# ---------------------------------------------------------------- tier 2
fake = FakeW3(name="Algebra Positions NFT-V2",
              positions=b"\x00" * 384)
res = _check_with_fake(fake, "hyperevm", ALGEBRA_ADDR, "660701")
check("tier 2: Algebra-style (Position name + 384-byte "
      "positions()) is skipped",
      res == (True, "Algebra Positions NFT-V2"))
check("tier 2 probe calls positions() with the minted token id",
      any(c.startswith(POSITIONS_SELECTOR)
          and int(c[len(POSITIONS_SELECTOR):], 16) == 660701
          for c in fake.eth.calls))

fake = FakeW3(name="Cool Cats", positions=None)
res = _check_with_fake(fake, "ethereum", SEADROP_ADDR, "42")
check("tier 2: plain ERC721 (no Position name, no positions()) "
      "is NOT skipped",
      res == (False, "Cool Cats"))

fake = FakeW3(name="My Position NFT", positions=None)
res = _check_with_fake(fake, "ethereum", SEADROP_ADDR, "42")
check("tier 2: 'Position' in the name WITHOUT the interface is "
      "NOT skipped",
      res == (False, "My Position NFT"))

fake = FakeW3(name="Algebra Positions NFT-V2",
              positions=b"\x00" * 32)
res = _check_with_fake(fake, "hyperevm", ALGEBRA_ADDR, "660701")
check("tier 2: positions() answering shorter than 384 bytes is "
      "NOT a position manager",
      res == (False, "Algebra Positions NFT-V2"))

fake = FakeW3(name="Test Collection", positions=None)
res = _check_with_fake(fake, "ethereum", SEADROP_ADDR, "1")
check("tier 2: SeaDrop-style mint is NOT skipped",
      res == (False, "Test Collection"))

check("probe with a bad token id never calls the chain",
      BOT_MOD._probe_position_manager(
          FakeW3(name="Algebra Positions NFT-V2"), ALGEBRA_ADDR,
          "not-a-number") is False)

# ---------------------------------------------------------------- cache
fake = FakeW3(name="Algebra Positions NFT-V2",
              positions=b"\x00" * 384)
_clear_cache()
old = BOT_MOD.get_w3
BOT_MOD.get_w3 = lambda c: fake
try:
    r1 = BOT_MOD._copy_lp_position_check_sync(
        "hyperevm", ALGEBRA_ADDR, "660701")
    n_calls_after_first = len(fake.eth.calls)
    r2 = BOT_MOD._copy_lp_position_check_sync(
        "hyperevm", ALGEBRA_ADDR, "660702")
    check("cache: second check for the same contract makes no "
          "further eth call",
          r1 == r2 == (True, "Algebra Positions NFT-V2")
          and len(fake.eth.calls) == n_calls_after_first
          and n_calls_after_first > 0)
finally:
    BOT_MOD.get_w3 = old

# ---------------------------------------------------------------- fail open
_clear_cache()
old = BOT_MOD.get_w3


def _dead_chain(c):
    raise ConnectionError("Cannot reach HyperEVM RPC")


BOT_MOD.get_w3 = _dead_chain
try:
    res = BOT_MOD._copy_lp_position_check_sync(
        "hyperevm", SEADROP_ADDR, "1")
    check("fail open: unreachable chain -> (False, None), no raise",
          res == (False, None))
finally:
    BOT_MOD.get_w3 = old

# ---------------------------------------------------------------- slug passthrough
ev = {"event_type": "mint", "from_address": "0x" + "0" * 40,
      "to_address": WATCHED,
      "nft": {"contract": ALGEBRA_ADDR, "identifier": "660701",
              "collection": "algebra-positions-nft-v2"},
      "transaction": "0x" + "ab" * 32,
      "event_timestamp": 1796000000}
parsed = BOT_MOD._parse_mint_transfer_event(ev, WATCHED)
check("OpenSea parser carries the collection slug to the candidate",
      parsed is not None
      and parsed.get("slug") == "algebra-positions-nft-v2"
      and parsed.get("contract") == ALGEBRA_ADDR)
ev2 = dict(ev)
ev2["nft"] = {"contract": SEADROP_ADDR, "identifier": "42"}
parsed2 = BOT_MOD._parse_mint_transfer_event(ev2, WATCHED)
check("OpenSea parser: no collection key -> slug None, still parses",
      parsed2 is not None and parsed2.get("slug") is None)

# ---------------------------------------------------------------- decision tree
_fresh_stats = {"watchlist": {}, "copied": [], "skips": [],
                "log_chains": {}, "log_range_blocks": {},
                "alerts": [], "log_gaps": {}}


def _fresh_state():
    # Fully fresh containers every time: a shallow copy would
    # share the skips/copied lists between cases.
    BOT_MOD._copy_stats = {"watchlist": {}, "copied": [], "skips": [],
                           "log_chains": {}, "log_range_blocks": {},
                           "alerts": [], "log_gaps": {}}
    BOT_MOD._copy_stats["watchlist"] = {
        WATCHED.lower(): {"address": WATCHED, "mode": "free"}}
    BOT_MOD.jobs = {}
    _clear_cache()


class _App:
    pass


async def _run_case(fake_w3, contract, token_id, slug=None):
    """Drive the real _copy_consider_candidate with stubbed
    surroundings; returns (arm_calls, preflight_calls,
    after_arm_calls, skips)."""
    _fresh_state()
    arm_calls = []
    preflight_calls = []
    after_arm_calls = []
    old_get_w3 = BOT_MOD.get_w3
    old_load = BOT_MOD.load_wallets
    old_preflight = BOT_MOD._copy_preflight_one
    old_arm = BOT_MOD.arm_job
    old_after = BOT_MOD._copy_after_arm
    old_opensea_name = BOT_MOD._copy_opensea_collection_name
    old_save = BOT_MOD.save_copy_stats_local
    old_sync = BOT_MOD._sync_copy_durable_background
    BOT_MOD.get_w3 = lambda c: fake_w3
    BOT_MOD.load_wallets = lambda: [{"address": BOT_WALLET}]
    BOT_MOD.save_copy_stats_local = lambda: None
    BOT_MOD._sync_copy_durable_background = lambda: None
    BOT_MOD._copy_opensea_collection_name = lambda c, k: None

    async def _fake_preflight(w3, addr, chain, contract_, qty, sel):
        preflight_calls.append((addr, contract_))
        return {"problems": [], "onchain_price_wei": 0}

    async def _fake_arm(app, job, owner, preflight_cache=None):
        arm_calls.append(job)
        job["id"] = 99
        return "armed"

    async def _fake_after(app, entry, job, text, chain, contract_,
                          token_ids, watched):
        after_arm_calls.append(job)
        return True

    BOT_MOD._copy_preflight_one = _fake_preflight
    BOT_MOD.arm_job = _fake_arm
    BOT_MOD._copy_after_arm = _fake_after
    try:
        entry = BOT_MOD._copy_stats["watchlist"][WATCHED.lower()]
        cand = {"chain": "hyperevm", "contract": contract,
                "token_id": str(token_id), "token_ids": None,
                "tx": "0x" + "cd" * 32, "to": WATCHED,
                "slug": slug}
        await BOT_MOD._copy_consider_candidate(_App(), entry, cand)
        return (arm_calls, preflight_calls, after_arm_calls,
                list(BOT_MOD._copy_stats.get("skips") or []))
    finally:
        BOT_MOD.get_w3 = old_get_w3
        BOT_MOD.load_wallets = old_load
        BOT_MOD._copy_preflight_one = old_preflight
        BOT_MOD.arm_job = old_arm
        BOT_MOD._copy_after_arm = old_after
        BOT_MOD._copy_opensea_collection_name = old_opensea_name
        BOT_MOD.save_copy_stats_local = old_save
        BOT_MOD._sync_copy_durable_background = old_sync


async def _decision_cases():
    out = {}
    fake_lp = FakeW3(name="Algebra Positions NFT-V2",
                     positions=b"\x00" * 384)
    out["lp"] = await _run_case(fake_lp, ALGEBRA_ADDR, "660701",
                                slug="algebra-positions-nft-v2")
    fake_ok = FakeW3(name="Cool Cats", positions=None)
    out["normal"] = await _run_case(fake_ok, SEADROP_ADDR, "42")
    return out


cases = asyncio.run(_decision_cases())
arm_lp, pre_lp, _, skips_lp = cases["lp"]
arm_ok, pre_ok, _, skips_ok = cases["normal"]

check("decision: Algebra-style mint is skipped -- no preflight, "
      "no arm",
      len(arm_lp) == 0 and len(pre_lp) == 0)
check("decision: LP skip recorded with name + full contract + "
      "reason 'liquidity position mint'",
      len(skips_lp) == 1
      and "liquidity position mint" in skips_lp[0]["reason"]
      and "Algebra Positions NFT-V2" in skips_lp[0]["reason"]
      and ALGEBRA_ADDR.lower() in skips_lp[0]["reason"].lower()
      and skips_lp[0]["contract"] == ALGEBRA_ADDR)
check("decision: normal SeaDrop mint still fires (preflight runs,"
      " arm_job called)",
      len(pre_ok) == 1 and len(arm_ok) == 1)
check("decision: normal mint records no liquidity-position skip",
      not any("liquidity position mint" in (s.get("reason") or "")
              for s in skips_ok))

# /copyskips visibility, checked properly: restore the LP skip
# record into the module stats and read the real text.
BOT_MOD._copy_stats = dict(_fresh_stats)
BOT_MOD._copy_stats["skips"] = list(skips_lp)
_text = BOT_MOD._copyskips_text()
check("decision: _copyskips_text shows the LP skip (chain, "
      "contract, reason)",
      "liquidity position mint" in _text
      and "Algebra Positions NFT-V2" in _text
      and "0x9ea4" in _text.lower())

# ---------------------------------------------------------------- wiring (AST)
seg = ast.get_source_segment(
    SRC, FDEFS["_copy_consider_candidate"])
check("wiring: decision tree calls the LP check",
      "_copy_lp_position_check_sync" in seg)
check("wiring: LP check runs before the first preflight",
      seg.index("_copy_lp_position_check_sync")
      < seg.index("_copy_preflight_one"))
check("wiring: LP skip returns before arm_job can run",
      seg.index("_copy_lp_position_check_sync")
      < seg.index("arm_job(app, job"))

# ---------------------------------------------------------------- regression
check("version is 2.36.0",
      'MINTBOT_USER_AGENT = "MintBot/2.40.0"' in SRC
      and "MintBot v2.40.0 - a personal FCFS minting bot." in SRC)
check("v2.35.1 gas floor intact (300k, live-send estimate branch)",
      "LIVE_SEND_GAS_FLOOR = 300000" in SRC
      and "max(int(gas * 1.2), LIVE_SEND_GAS_FLOOR)" in SRC)
check("v2.35.2 copy-job name/contract feature still present",
      "_copy_opensea_collection_name" in SRC
      and 'job["copy_collection_name"]' in SRC
      and '"Unknown collection"' in SRC)
check("v2.35.3 Ethereum RPC list unchanged",
      list(BOT_MOD._read_rpcs("ethereum")) == [
          "https://ethereum.publicnode.com",
          "https://ethereum-rpc.publicnode.com",
          "https://eth-mainnet.public.blastapi.io",
          "https://rpc.mevblocker.io",
          "https://eth.drpc.org",
      ])

passed = sum(1 for _, ok in RESULTS if ok)
print(f"{passed}/{len(RESULTS)} checks passed")
for name, ok in RESULTS:
    print(("PASS " if ok else "FAIL ") + name)
sys.exit(0 if passed == len(RESULTS) else 1)
