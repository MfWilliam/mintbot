"""v2.25.0 checks: auto-sell ("auto-jeet"), the optional OpenSea
Seaport listing the bot creates right after a successful free mint.

Covers:
1. _parse_sell_target_flag: valid price, missing value, non-numeric,
   negative, zero (= off), absent (= off) -- same discipline as
   _parse_tip_flag/_parse_fee_cap_flags.
2. _sell_target_chain_ok: true for every chain chains.py's
   OPENSEA_LISTING_CHAINS actually lists, false for an unsupported one.
3. _sell_target_key_ok: true/false off a fake OPENSEA_API_KEY.
4. _opensea_build_listing_order: offer/consideration shape, creator
   fee carved OUT of the seller's proceeds (never added on top of
   what the buyer pays), a zero-fee list leaving the seller the full
   price, and a contrived fee table that would exceed the price
   flooring at 0 -- with the buyer-pays-exactly-sell_target
   invariant checked explicitly, including against a deliberately
   reproduced pre-fix version of the function that broke it.
5. _opensea_is_approved_for_all: true/false/None (RPC no-answer).
6. Regression-proofs the researched finding that Robinhood and
   HyperEVM's conduit address in OPENSEA_LISTING_CHAINS actually
   differs (not just looks different in a comment) from Base/
   Arbitrum/Ethereum/Ink's.
7. _fire_autolist: only lists a MINTED wallet, skips a non-minted
   one, skips entirely when job["sell_target_wei"] is unset, and a
   failure on one wallet never blocks another's listing -- same
   concurrent/independent shape as _fire_autosend.
8. _listings_text: empty-state message, and a formatted listing.

Functions are lifted out of mintbot.py with ast and run against
hand-rolled fakes -- no real network/web3/telegram.
Run: python tests/test_v2250.py   (or set MINTBOT_DIR)
"""
import ast
import asyncio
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


def run(c):
    return asyncio.run(c)


# chains.py is pure data (no imports of its own that would fail in a
# sandbox), so it is exec'd for real rather than hand-copied -- the
# chain-ok and conduit-address checks below are then checking the
# ACTUAL shipped chains.py, not a transcription of it that could
# silently drift from the real file.
CHAINS_SRC = open(CHAINS_PY).read()
CNS = {}
exec(CHAINS_SRC, CNS)
REAL_CHAINS = CNS["CHAINS"]
REAL_OPENSEA_LISTING_CHAINS = CNS["OPENSEA_LISTING_CHAINS"]
REAL_OPENSEA_SIGNED_ZONE_V2 = CNS["OPENSEA_SIGNED_ZONE_V2"]
REAL_SEAPORT_1_6_ADDRESS = CNS["SEAPORT_1_6_ADDRESS"]


# ---------------------------------------------------------------
# Part 0 (added during v2.25.0 QA, unrelated to auto-sell itself):
# a whole-file regression guard for the exact startup-crash bug
# class Malfoid reported for v2.23.0 (URGENT v2.23.1 post) and that
# QA for THIS release independently re-found still present, unfixed
# in the actual shipped source, inherited all the way from the
# v2.24.1 baseline into this release's starting point: a function's
# default-argument expression referencing a module-level constant
# that is not assigned until FURTHER DOWN the file. Python evaluates
# a default argument when the `def` statement itself executes, at
# module load, sequentially top-to-bottom -- so this is not a lint
# nit, it is an unconditional NameError on import, on every fresh
# install, regardless of auto-sell. Fixed in this release (the
# constant moved next to _fast_wait_receipt, see the diff); this
# check makes sure it -- or anything like it anywhere else in the
# file -- can never ship again unnoticed.
def _default_arg_forward_refs(src):
    t = ast.parse(src)
    module_assign_line = {}
    for node in t.body:
        targets = []
        if isinstance(node, ast.Assign):
            for tgt in node.targets:
                for n in ast.walk(tgt):
                    if isinstance(n, ast.Name):
                        targets.append(n.id)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            targets.append(node.target.id)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                targets.append(alias.asname or alias.name.split(".")[0])
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            targets.append(node.name)
        elif isinstance(node, (ast.If, ast.Try)):
            for n in ast.walk(node):
                if isinstance(n, ast.Assign):
                    for tgt in n.targets:
                        for nn in ast.walk(tgt):
                            if isinstance(nn, ast.Name):
                                targets.append(nn.id)
                elif isinstance(n, (ast.Import, ast.ImportFrom)):
                    for alias in n.names:
                        targets.append(alias.asname or alias.name.split(".")[0])
                elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    targets.append(n.name)
        for name in targets:
            module_assign_line.setdefault(name, node.lineno)
    problems = []
    for node in ast.walk(t):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            a = node.args
            defaults = list(a.defaults) + [d for d in a.kw_defaults if d is not None]
            for d in defaults:
                for n in ast.walk(d):
                    if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load):
                        name = n.id
                        if name in module_assign_line and module_assign_line[name] > node.lineno:
                            problems.append((node.name, node.lineno, name,
                                             module_assign_line[name]))
    return problems


check("REGRESSION GUARD: no function anywhere in mintbot.py has a default "
      "argument referencing a module-level constant that is only assigned "
      "FURTHER DOWN the file (the exact v2.23.0/RECEIPT_POLL_INTERVAL_SECS "
      "crash class -- an unconditional NameError on import, found still "
      "present in this release's v2.24.1 starting point and fixed here)",
      _default_arg_forward_refs(SRC) == [])

# Self-verify: the checker above must actually flag the real historical
# bug when it is present, not just pass on clean code by construction.
_REPRO_SRC = (
    "def _fast_wait_receipt_REPRO(w3, tx_hash, timeout=45,\n"
    "                        poll_interval=RECEIPT_POLL_INTERVAL_SECS_REPRO):\n"
    "    pass\n"
    "\n"
    "RECEIPT_POLL_INTERVAL_SECS_REPRO = 0.1\n"
)
check("SELF-VERIFY: the regression guard above actually catches the bug "
      "class it targets (reproduced on a minimal snippet shaped exactly "
      "like the real historical bug), not just vacuously passing",
      len(_default_arg_forward_refs(_REPRO_SRC)) == 1)



class FakeWeb3:
    @staticmethod
    def to_wei(value, unit):
        assert unit == "ether"
        return int(round(float(value) * 1_000_000_000_000_000_000))

    @staticmethod
    def from_wei(value, unit):
        assert unit == "ether"
        return float(value) / 1_000_000_000_000_000_000

    @staticmethod
    def to_checksum_address(addr):
        return addr

    @staticmethod
    def to_hex(b):
        return b if isinstance(b, str) else "0x" + bytes(b).hex()


# ---------------------------------------------------------------
# Part 1: _parse_sell_target_flag
# ---------------------------------------------------------------
ns1 = {"Web3": FakeWeb3}
lift(ns1, "_parse_sell_target_flag")
parse_sell = ns1["_parse_sell_target_flag"]

check("--sell with a valid price parses to wei",
      parse_sell(["--sell", "0.05"]) == (50_000_000_000_000_000, None))
check("no --sell in args -> (None, None), auto-sell stays off, silently",
      parse_sell(["robinhood", "0xabc"]) == (None, None))
sv, serr = parse_sell(["--sell"])
check("--sell with no following value is an error, not a silent off",
      sv is None and serr is not None)
sv2, serr2 = parse_sell(["--sell", "notanumber"])
check("--sell with a non-numeric value is an error, not a silent off",
      sv2 is None and serr2 is not None)
sv3, serr3 = parse_sell(["--sell", "-0.01"])
check("--sell with a negative value is an error, not silently accepted",
      sv3 is None and serr3 is not None)
check("--sell 0 is treated as off (explicit opt-out), not an error",
      parse_sell(["--sell", "0"]) == (None, None))

# ---------------------------------------------------------------
# Part 2 & 3: _sell_target_chain_ok / _sell_target_key_ok
# ---------------------------------------------------------------
ns2 = {"OPENSEA_LISTING_CHAINS": REAL_OPENSEA_LISTING_CHAINS}
lift(ns2, "_sell_target_chain_ok")
chain_ok = ns2["_sell_target_chain_ok"]

check("every one of chains.py's 6 real OPENSEA_LISTING_CHAINS entries reads as OK",
      len(REAL_OPENSEA_LISTING_CHAINS) == 6
      and all(chain_ok(k) for k in REAL_OPENSEA_LISTING_CHAINS))
check("a chain NOT in OPENSEA_LISTING_CHAINS is refused",
      chain_ok("solana") is False and chain_ok("not-a-real-chain") is False)

ns3a = {"OPENSEA_API_KEY": "sk_live_fake_key_for_tests"}
lift(ns3a, "_sell_target_key_ok")
check("a set OPENSEA_API_KEY -> key check passes",
      ns3a["_sell_target_key_ok"]() is True)

ns3b = {"OPENSEA_API_KEY": ""}
lift(ns3b, "_sell_target_key_ok")
check("an empty OPENSEA_API_KEY -> key check fails",
      ns3b["_sell_target_key_ok"]() is False)

# ---------------------------------------------------------------
# Part 4: _opensea_build_listing_order
# ---------------------------------------------------------------
import secrets as real_secrets
import time as real_time

ns4 = {"Web3": FakeWeb3, "secrets": real_secrets, "time": real_time,
       "OPENSEA_SIGNED_ZONE_V2": REAL_OPENSEA_SIGNED_ZONE_V2,
       "OPENSEA_LISTING_CHAINS": REAL_OPENSEA_LISTING_CHAINS}
lift(ns4, "_opensea_build_listing_order")
build_order = ns4["_opensea_build_listing_order"]

PRICE = 100_000_000_000_000_000  # 0.1 ETH
OWNER = "0xOWNER0000000000000000000000000000000001"
CONTRACT = "0xCONTRACT000000000000000000000000000001"
RECIP = "0xCREATOR00000000000000000000000000000001"


def consideration_total(order):
    return sum(int(c["startAmount"]) for c in order["consideration"])


order_nofee = build_order("base", CONTRACT, 42, OWNER, PRICE, [], 7)
check("offer is exactly the one ERC-721 token being listed",
      order_nofee["offer"] == [{"itemType": 2, "token": CONTRACT,
                                "identifierOrCriteria": "42",
                                "startAmount": "1", "endAmount": "1"}])
check("no creator fees -> one consideration item, the full price to the owner",
      len(order_nofee["consideration"]) == 1
      and order_nofee["consideration"][0]["recipient"] == OWNER
      and order_nofee["consideration"][0]["startAmount"] == str(PRICE))
check("conduitKey comes from the chain's own OPENSEA_LISTING_CHAINS entry",
      order_nofee["conduitKey"] == REAL_OPENSEA_LISTING_CHAINS["base"]["conduit_key"])
check("buyer total (sum of consideration) equals sell_target exactly, no fees",
      consideration_total(order_nofee) == PRICE)

order_fee = build_order("base", CONTRACT, 42, OWNER, PRICE, [(RECIP, 500)], 7)  # 5%
fee_item = [c for c in order_fee["consideration"] if c["recipient"] == RECIP][0]
seller_item = [c for c in order_fee["consideration"] if c["recipient"] == OWNER][0]
check("a 5% creator fee is its own consideration item at the right amount",
      int(fee_item["startAmount"]) == PRICE * 500 // 10000)
check("the creator fee is SUBTRACTED from the seller's proceeds, not added on "
      "top of the price (seller gets price - fee, not price)",
      int(seller_item["startAmount"]) == PRICE - int(fee_item["startAmount"])
      and int(seller_item["startAmount"]) < PRICE)
check("the buyer still pays exactly sell_target in total, fee included -- "
      "a fee must come OUT of the price, never ride on top of it",
      consideration_total(order_fee) == PRICE)

# Contrived: fees that would sum past the entire price. The fix under
# test clamps EACH fee as it is applied, not just the leftover at the
# very end, so this must still hold the buyer-pays-exactly invariant.
order_over = build_order("base", CONTRACT, 42, OWNER, PRICE,
                         [(RECIP, 8000), ("0xB" + "0" * 39, 8000)], 7)  # 80% + 80%
seller_over = [c for c in order_over["consideration"] if c["recipient"] == OWNER][0]
check("a contrived fee table that would exceed the price floors the seller's "
      "own proceeds at 0, never negative",
      int(seller_over["startAmount"]) == 0)
check("THE FIX: even when contrived fees would exceed the price, the buyer's "
      "total consideration still equals sell_target EXACTLY -- the buyer is "
      "never charged more than the price just because the fee table is bad",
      consideration_total(order_over) == PRICE)

# Self-verification: reproduce the pre-fix function (each fee computed
# independently off the full price, only the seller's leftover floored
# at the end) and confirm THIS SAME check correctly catches it as broken.
_BROKEN_BUILD_ORDER_SRC = '\ndef _opensea_build_listing_order_BROKEN(chain_key, contract, token_id, owner_addr,\n                                 price_wei, creator_fees, counter,\n                                 duration_secs=7 * 24 * 3600):\n    cfg = OPENSEA_LISTING_CHAINS[chain_key]\n    now = int(time.time())\n    consideration = [{\n        "itemType": 0, "token": "0x0000000000000000000000000000000000000000",\n        "identifierOrCriteria": "0", "startAmount": str(price_wei),\n        "endAmount": str(price_wei), "recipient": Web3.to_checksum_address(owner_addr),\n    }]\n    remaining = price_wei\n    for recipient, bps in creator_fees:\n        fee_wei = (price_wei * bps) // 10000\n        if fee_wei <= 0:\n            continue\n        remaining -= fee_wei\n        consideration.append({\n            "itemType": 0, "token": "0x0000000000000000000000000000000000000000",\n            "identifierOrCriteria": "0", "startAmount": str(fee_wei),\n            "endAmount": str(fee_wei), "recipient": Web3.to_checksum_address(recipient),\n        })\n    consideration[0]["startAmount"] = str(max(remaining, 0))\n    consideration[0]["endAmount"] = str(max(remaining, 0))\n    return {\n        "offerer": Web3.to_checksum_address(owner_addr), "zone": OPENSEA_SIGNED_ZONE_V2,\n        "offer": [{"itemType": 2, "token": Web3.to_checksum_address(contract),\n                   "identifierOrCriteria": str(token_id), "startAmount": "1", "endAmount": "1"}],\n        "consideration": consideration, "orderType": 2, "startTime": str(now),\n        "endTime": str(now + duration_secs), "zoneHash": "0x" + "00" * 32,\n        "salt": str(secrets.randbits(256)), "conduitKey": cfg["conduit_key"],\n        "counter": str(counter),\n    }\n'

ns4b = dict(ns4)
exec(_BROKEN_BUILD_ORDER_SRC, ns4b)
broken_order = ns4b["_opensea_build_listing_order_BROKEN"](
    "base", CONTRACT, 42, OWNER, PRICE, [(RECIP, 8000), ("0xB" + "0" * 39, 8000)], 7)
check("SELF-VERIFY: the pre-fix logic really did overcharge the buyer in this "
      "scenario (consideration total > price) -- proving this test actually "
      "detects the bug it was written to catch, not just rubber-stamping",
      consideration_total(broken_order) > PRICE)

# ---------------------------------------------------------------
# Part 5: _opensea_is_approved_for_all
# ---------------------------------------------------------------
ECALL = {"next": None}


def fake_eth_call(w3, contract, data):
    return ECALL["next"]


def fake_selector(sig):
    return b"SEL "


def fake_enc_addr(addr):
    return b"A" * 32


ns5 = {"eth_call": fake_eth_call, "selector": fake_selector, "enc_addr": fake_enc_addr}
lift(ns5, "_opensea_is_approved_for_all")
is_approved = ns5["_opensea_is_approved_for_all"]

ECALL["next"] = (b"\x00" * 31) + b"\x01"
check("a non-zero return word -> approved True",
      is_approved(None, "0xowner", "0xop", "0xc") is True)
ECALL["next"] = b"\x00" * 32
check("an all-zero return word -> approved False",
      is_approved(None, "0xowner", "0xop", "0xc") is False)
ECALL["next"] = None
check("the RPC not answering (None) -> None, never guessed as True or False",
      is_approved(None, "0xowner", "0xop", "0xc") is None)
ECALL["next"] = b"\x01\x02"  # too short to be a real word
check("a too-short/garbled return -> also None, not guessed",
      is_approved(None, "0xowner", "0xop", "0xc") is None)

# ---------------------------------------------------------------
# Part 6: Robinhood/HyperEVM really do use a different conduit
# address than Base/Arbitrum/Ethereum/Ink (the verified-research
# finding) -- a real inequality check, not an eyeball of the file.
# ---------------------------------------------------------------
same_group = {"base", "arbitrum", "ethereum", "ink"}
diff_group = {"robinhood", "hyperevm"}
check("chains.py actually lists exactly these 6 chains for auto-sell",
      set(REAL_OPENSEA_LISTING_CHAINS.keys()) == same_group | diff_group)
same_addrs = {REAL_OPENSEA_LISTING_CHAINS[c]["conduit_address"] for c in same_group}
diff_addrs = {REAL_OPENSEA_LISTING_CHAINS[c]["conduit_address"] for c in diff_group}
check("Base/Arbitrum/Ethereum/Ink all share ONE conduit address",
      len(same_addrs) == 1)
check("Robinhood and HyperEVM share a DIFFERENT, SECOND conduit address",
      len(diff_addrs) == 1)
check("REGRESSION-PROOF: the two groups' conduit addresses are genuinely "
      "different values, not the same address re-typed -- this is the "
      "exact near-miss the research caught: treating these as "
      "interchangeable would approve the wrong spender on 2 of 6 chains",
      same_addrs != diff_addrs and not (same_addrs & diff_addrs))
check("the conduit KEY differs between the two groups too (not just the "
      "address), consistent with them being OpenSea's two separate conduits",
      REAL_OPENSEA_LISTING_CHAINS["base"]["conduit_key"]
      != REAL_OPENSEA_LISTING_CHAINS["robinhood"]["conduit_key"])
check("Seaport's own contract address IS uniform across chains (only the "
      "conduit differs, per the research finding) -- same constant reused "
      "for every chain, not a per-chain dict",
      isinstance(REAL_SEAPORT_1_6_ADDRESS, str) and REAL_SEAPORT_1_6_ADDRESS.startswith("0x"))

# ---------------------------------------------------------------
# Part 7: _fire_autolist
# ---------------------------------------------------------------


async def to_thread(fn, *a, **k):
    return fn(*a, **k)


class AIO:
    gather = staticmethod(asyncio.gather)
    to_thread = staticmethod(to_thread)


class FakeAcct:
    def __init__(self, address):
        self.address = address


class FakeAccountNS:
    @staticmethod
    def from_key(key):
        return FakeAcct("0xACC_" + key)


class FakeEth:
    account = FakeAccountNS()


class FakeW3:
    eth = FakeEth()


POST_FAIL_TOKENS = set()
POSTED = []
LISTINGS_SAVES = []


def fake_is_approved(w3, owner, operator, contract):
    return True  # already approved, per the task's required fixture


def fake_send_approval(*a, **k):
    raise AssertionError("approval should never be sent when already approved")


def fake_collection_fees(opensea_api_chain, contract):
    return []


def fake_build_order(chain_key, contract, token_id, owner_addr, price_wei,
                     creator_fees, counter):
    return {"offer": [{"token": contract, "identifierOrCriteria": str(token_id)}],
            "consideration": []}


def fake_sign_order(acct, chain_id, order):
    return "0xSIGNATURE"


def fake_post_listing(opensea_api_chain, order, signature):
    tid = order["offer"][0]["identifierOrCriteria"]
    POSTED.append(tid)
    if tid in POST_FAIL_TOKENS:
        return None, None, "HTTP 400: simulated listing failure"
    return "0xorderhash" + tid, f"https://opensea.io/assets/{opensea_api_chain}/x/{tid}", None


def fake_save_listings():
    LISTINGS_SAVES.append(True)


def fake_eth_call7(w3, contract, data):
    return b"\x00" * 32  # counter 0


ns7_listings = []
ns7 = {
    "asyncio": AIO, "Web3": FakeWeb3,
    "CHAINS": {"base": {"chain_id": 8453, "symbol": "ETH"},
               "robinhood": {"chain_id": 4663, "symbol": "ETH"}},
    "OPENSEA_LISTING_CHAINS": {"base": {"opensea_api_chain": "base",
                                        "conduit_address": "0xCONDUIT"}},
    "SEAPORT_1_6_ADDRESS": REAL_SEAPORT_1_6_ADDRESS,
    "eth_call": fake_eth_call7, "selector": fake_selector, "enc_addr": fake_enc_addr,
    "_redact_urls_in_text": lambda t: t,
    "_opensea_is_approved_for_all": fake_is_approved,
    "_opensea_send_approval": fake_send_approval,
    "_opensea_collection_fees": fake_collection_fees,
    "_opensea_build_listing_order": fake_build_order,
    "_sign_seaport_order": fake_sign_order,
    "_opensea_post_listing": fake_post_listing,
    "save_listings": fake_save_listings,
    "listings": ns7_listings,
}
lift(ns7, "_fire_autolist")
fire_autolist = ns7["_fire_autolist"]

states = [
    {"wi": 1, "addr": "0xWalletA", "key": "keyA", "minted": True,
     "token_ids": [10], "token_id": 10, "autolist_note": ""},
    {"wi": 2, "addr": "0xWalletB", "key": "keyB", "minted": True,
     "token_ids": [20], "token_id": 20, "autolist_note": ""},
    {"wi": 3, "addr": "0xWalletC", "key": "keyC", "minted": False,
     "token_ids": [], "token_id": None, "autolist_note": ""},
]
POST_FAIL_TOKENS.clear()
POST_FAIL_TOKENS.add("20")  # wallet B's listing fails; wallet A's must not be affected
POSTED.clear()
LISTINGS_SAVES.clear()
ns7_listings.clear()

job = {"chain": "base", "contract": CONTRACT, "sell_target_wei": PRICE}
run(fire_autolist(FakeW3(), job, states))

check("a MINTED wallet whose listing succeeds gets a note saying it was listed",
      "listed at" in states[0]["autolist_note"] and "opensea.io" in states[0]["autolist_note"])
check("a MINTED wallet whose listing fails gets a note saying it failed, and "
      "nothing was appended to the listings store for it",
      "listing failed" in states[1]["autolist_note"]
      and not any(l["token_id"] == 20 for l in ns7_listings))
check("the successful listing WAS appended to the listings store and saved",
      any(l["token_id"] == 10 for l in ns7_listings) and LISTINGS_SAVES)
check("a NON-MINTED wallet is skipped entirely -- its note is left untouched",
      states[2]["autolist_note"] == "")
check("CONCURRENT/INDEPENDENT (same shape as _fire_autosend): wallet B's "
      "listing failure did not block wallet A's own successful listing",
      "listed at" in states[0]["autolist_note"] and "20" in POSTED and "10" in POSTED)

# job with no sell_target_wei at all: entirely a no-op, not even for a
# minted wallet.
states_off = [{"wi": 1, "addr": "0xWalletA", "key": "keyA", "minted": True,
              "token_ids": [99], "token_id": 99, "autolist_note": ""}]
POSTED.clear()
run(fire_autolist(FakeW3(), {"chain": "base", "contract": CONTRACT,
                             "sell_target_wei": None}, states_off))
check("job with sell_target_wei unset -> entirely a no-op, even for a minted wallet",
      states_off[0]["autolist_note"] == "" and not POSTED)

states_off2 = [{"wi": 1, "addr": "0xWalletA", "key": "keyA", "minted": True,
               "token_ids": [99], "token_id": 99, "autolist_note": ""}]
run(fire_autolist(FakeW3(), {"chain": "base", "contract": CONTRACT},
                  states_off2))
check("job with no sell_target_wei KEY at all (job.get default) -> also a no-op",
      states_off2[0]["autolist_note"] == "" and not POSTED)

states_unsupported = [{"wi": 1, "addr": "0xWalletA", "key": "keyA", "minted": True,
                      "token_ids": [55], "token_id": 55, "autolist_note": ""}]
run(fire_autolist(FakeW3(), {"chain": "robinhood", "contract": CONTRACT,
                             "sell_target_wei": PRICE}, states_unsupported))
check("a chain not in this fire path's OPENSEA_LISTING_CHAINS is also a no-op "
      "(arm-time already refuses this; this is the fire-time backstop)",
      states_unsupported[0]["autolist_note"] == "" and "55" not in POSTED)

# ---------------------------------------------------------------
# Part 8: _listings_text
# ---------------------------------------------------------------
ns8 = {"Web3": FakeWeb3,
       "CHAINS": {"base": {"name": "Base", "symbol": "ETH"}},
       "listings": []}
lift(ns8, "_listings_text")
listings_text = ns8["_listings_text"]

check("empty listings -> the no-active-listings message",
      listings_text() == "No active auto-sell listings.")
check("empty listings, active_only=False -> the no-listings-at-all message",
      listings_text(active_only=False) == "No listings recorded yet.")

ns8["listings"].append({
    "token_id": 7, "chain": "base", "wallet": "0x1234567890abcdef1234",
    "price_wei": str(PRICE), "listing_url": "https://opensea.io/assets/base/x/7",
    "name": "Cool Collection", "status": "active",
})
txt = listings_text()
check("a formatted active listing shows the collection name, token id, chain, "
      "price and URL",
      "Cool Collection #7" in txt and "Base" in txt and "0.1 ETH" in txt
      and "https://opensea.io/assets/base/x/7" in txt)
check("the wallet address is shown shortened (first 6 + last 4 chars)",
      "0x1234...1234" in txt)

ns8["listings"][0]["status"] = "filled"
check("a non-active listing is excluded when active_only=True (the default)",
      listings_text() == "No active auto-sell listings.")
check("...but still shown when active_only=False",
      "Cool Collection #7" in listings_text(active_only=False))

fails = [n for n, ok in RESULTS if not ok]
for n, ok in RESULTS:
    print(("PASS " if ok else "FAIL ") + n)
print(f"{len(RESULTS) - len(fails)}/{len(RESULTS)} checks passed")
sys.exit(1 if fails else 0)
