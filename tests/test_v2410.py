"""v2.41.0 checks: standalone Sell flow.

Live pain 2026-12-14: copy-minted Reind33r X (floor 2.05 USDG) could
not be listed in the OpenSea app/web, and the bot had no standalone
sell (only List mine on copy-sell alerts + auto-sell at arm time).

Covers (fakes only, no network):
  - holdings merge/dedupe (local mints + OpenSea account NFTs),
    already-listed flag, 429 stops OpenSea reads with a note
  - wallet picker / holdings / item / confirm screens (buttons)
  - currency safety: USDG resolves as ERC20 with address+decimals,
    native only when the collection lists native, unknown currency
    blocks listing; price parsing per decimals
  - list success (approval sent, ERC20 consideration, /listings
    entry) and failure paths (BSC refusal, ownerOf mismatch,
    approval failure reason, post failure)
  - typed price parks on confirm; dispatch/help/handler wiring

Run: python tests/test_v2410.py
"""
import ast
import asyncio
import os
import sys
from decimal import Decimal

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
import mintbot as B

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


def btn_data(rows):
    return [b.callback_data or "" for row in rows for b in row]


WALLETS = [{"address": "0x" + str(i) * 40, "private_key": "0x" + "f" * 64,
            "source": "generated", "alias": None} for i in (1, 2, 3, 4)]
W1 = WALLETS[0]["address"]
REIND = "0x" + "c" * 40
OTHER = "0x" + "d" * 40
USDG = "0x" + "e" * 40
B.load_wallets = lambda: [dict(w) for w in WALLETS]
B.listings = [{"chain": "robinhood", "contract": OTHER, "token_id": "9",
               "status": "active", "price_wei": "1000000",
               "currency_symbol": "USDG", "currency_decimals": 6,
               "name": "Other Drop", "wallet": W1,
               "listing_url": "https://opensea.io/x"}]

# ---- parse + merge ------------------------------------------------------
data = {"nfts": [
    {"identifier": "259", "contract": REIND, "collection": "reind33r-x",
     "token_standard": "erc721"},
    {"identifier": "5", "contract": OTHER, "collection": "other",
     "token_standard": "erc1155"},
    {"identifier": None, "contract": OTHER},
    "junk",
]}
parsed = B._parse_opensea_account_nfts(data, "robinhood", W1, 1)
check("account NFT parse: erc721 only, junk skipped",
      len(parsed) == 1 and parsed[0]["token_id"] == "259")
check("parse junk body", B._parse_opensea_account_nfts(None, "base", W1, 1) == [])

local = [{"chain": "robinhood", "contract": REIND, "token_id": "259",
          "addr": W1, "wallet_no": 1, "name": "Reind33r X",
          "source": "mint", "jid": 130},
         {"chain": "robinhood", "contract": OTHER, "token_id": "9",
          "addr": W1, "wallet_no": 1, "name": "Other Drop",
          "source": "mint", "jid": 131}]
merged = B._sell_merge_holdings(local, parsed)
check("merge dedupes same token, local name wins",
      len(merged) == 2
      and [m for m in merged if m["token_id"] == "259"][0]["name"]
      == "Reind33r X")
check("already-listed flagged from listings.json",
      [m for m in merged if m["token_id"] == "9"][0]["listed"]
      and not [m for m in merged if m["token_id"] == "259"][0]["listed"])

# ---- holdings fetch: 429 stops, note shown ------------------------------
B._holdings = lambda addr=None: ([dict(x) for x in local], [])
CALLS = []


def fake_os_429(method, path, body=None, timeout=30):
    CALLS.append(path)
    return 429, None, ""


B._opensea_request = fake_os_429
items, notes = B._sell_holdings_for_wallet(W1, 1)
check("429: local holdings still shown, one OpenSea call, note",
      len(items) == 2 and len(CALLS) == 1
      and any("rate-limited" in n for n in notes))


def fake_os_ok(method, path, body=None, timeout=30):
    CALLS.append(path)
    if "robinhood" in path:
        return 200, data, ""
    return 200, {"nfts": []}, ""


CALLS.clear()
B._opensea_request = fake_os_ok
items, notes = B._sell_holdings_for_wallet(W1, 1)
check("holdings fetch merges OpenSea, deduped",
      len(items) == 2 and notes == []
      and any("/account/" in c and "/nfts" in c for c in CALLS))

# ---- screens -------------------------------------------------------------
html, rows = B._scr_home()
check("home has Sell + Listings buttons",
      "ui:sell" in btn_data(rows) and "ui:listings" in btn_data(rows))
html, rows = B._scr_sell_wallets()
check("wallet picker: 4 wallets + listings",
      sum(d.startswith("ui:sellw:") for d in btn_data(rows)) == 4
      and "ui:listings" in btn_data(rows))
html, rows = B._scr_sell_holdings(merged, ["a note"], 1)
check("holdings screen: names, listed mark, tap targets",
      "Reind33r X" in html and "already listed" in html
      and sum(d.startswith("ui:sellitem:") for d in btn_data(rows)) == 2)
html, rows = B._scr_sell_holdings([], [], 2)
check("empty holdings screen plain", "Nothing found" in html)

# ---- item info: currency safety -----------------------------------------
ITEM = {"chain": "robinhood", "contract": REIND, "token_id": "259",
        "addr": W1, "wallet_no": 1, "name": "Reind33r X",
        "source": "mint", "listed": False}
class _OkEth:
    @staticmethod
    def call(tx):
        return b""


B.get_w3 = lambda chain: type("W", (), {"eth": _OkEth()})()
B.opensea_collection_floor = lambda api, c: (
    Decimal("2.05"), "USDG", Decimal("2.05"), "reind33r-x")
B._opensea_listing_currency = lambda api, c: {
    "symbol": "USDG", "address": USDG, "decimals": 6}
B._opensea_collection_fees = lambda api, c: [("0x" + "a" * 40, 1000)]
info = B._sell_item_info(dict(ITEM))
check("USDG resolves ERC20 with address+decimals, floor+fees read",
      info["wired"] and info["currency"] == {
          "symbol": "USDG", "address": USDG, "decimals": 6,
          "native": False}
      and info["floor"] == "2.05" and info["fees_bps"] == 1000)
html, rows = B._scr_sell_item("tok", info)
check("item screen: floor button in USDG + set price",
      "2.05" in html and "USDG" in html
      and "ui:sellfloor:tok" in btn_data(rows)
      and "ui:sellcustom:tok" in btn_data(rows))

B.opensea_collection_floor = lambda api, c: (
    Decimal("0.05"), "ETH", Decimal("75"), "x")
B._opensea_listing_currency = lambda api, c: {"symbol": "ETH",
                                              "address": None,
                                              "decimals": 18}
info_eth = B._sell_item_info(dict(ITEM, chain="base"))
check("native only when collection lists native",
      info_eth["currency"]["native"]
      and info_eth["currency"]["decimals"] == 18)

B.opensea_collection_floor = lambda api, c: (None, None, None, None)
B._opensea_listing_currency = lambda api, c: {}
info_bad = B._sell_item_info(dict(ITEM))
check("unknown currency blocks (never guessed)",
      info_bad["currency"] is None and "will not guess" in
      info_bad["currency_error"])
html, rows = B._scr_sell_item("tok", info_bad)
check("unknown-currency screen offers retry, no price buttons",
      "ui:sellitem:tok" in btn_data(rows)
      and not any("sellfloor" in d or "sellcustom" in d
                  for d in btn_data(rows)))

info_bsc = B._sell_item_info(dict(ITEM, chain="bsc"))
html, rows = B._scr_sell_item("tok", info_bsc)
check("BSC plain refusal at item screen",
      not info_bsc["wired"] and "not wired" in html
      and not any("sellgo" in d for d in btn_data(rows)))

# ---- price parsing --------------------------------------------------------
check("price units per decimals",
      B._sell_price_units("2.05", 6) == 2050000
      and B._sell_price_units("0.05", 18) == 5 * 10 ** 16)
check("price rejects junk/zero/too-precise",
      B._sell_price_units("abc", 6) is None
      and B._sell_price_units("0", 6) is None
      and B._sell_price_units("-1", 6) is None
      and B._sell_price_units("0.0000001", 6) is None)

# ---- confirm screen -------------------------------------------------------
payload = dict(info, price="2.05", price_units="2050000")
html, rows = B._scr_sell_confirm("tok", payload)
check("confirm: exact price, fee estimate, list tap required",
      "2.05 USDG" in html and "Creator fees 10%" in html
      and "0.205" in html and "Nothing has listed yet" in html
      and "ui:sellgo:tok" in btn_data(rows))

# ---- listing: success + failures -----------------------------------------
POSTED = []
APPROVALS = []


class FakeAcct:
    address = W1


class FakeEth:
    account = type("A", (), {"from_key": staticmethod(
        lambda k: FakeAcct())})()

    @staticmethod
    def call(tx):
        return b""


class FakeW3:
    eth = FakeEth()


B.get_w3 = lambda chain: FakeW3()
B.wallet_key_for = lambda addr: "0x" + "f" * 64
B._owner_of = lambda w3, c, t: W1
B._opensea_is_approved_for_all = lambda w3, o, op, c: False
B._opensea_send_approval = lambda w3, ch, c, conduit, k: (
    APPROVALS.append((ch, c, conduit)) or ("0xappr", {"status": 1}))
B._opensea_collection_fees = lambda api, c: [("0x" + "a" * 40, 1000)]
B.eth_call = lambda w3, to, data: (7).to_bytes(32, "big")
B._sign_seaport_order = lambda acct, cid, order: "0xsig"


def fake_post(api_chain, order, signature):
    POSTED.append((api_chain, order))
    return "0xhash", "https://opensea.io/assets/robinhood/x/259", None


B._opensea_post_listing = fake_post
B.save_listings = lambda: None
ok, msg = B._sell_list_sync(dict(payload))
order = POSTED[0][1] if POSTED else {}
cons = order.get("consideration") or []
check("list success: approval sent, listed message",
      ok and "Listed Reind33r X #259 at 2.05 USDG" in msg
      and len(APPROVALS) == 1)
check("ERC20 consideration: itemType 1, USDG token, total = price",
      cons and all(c["itemType"] == 1 for c in cons)
      and all(c["token"].lower() == USDG for c in cons)
      and sum(int(c["startAmount"]) for c in cons) == 2050000)
check("listings entry via sell with currency recorded",
      B.listings[-1]["via"] == "sell"
      and B.listings[-1]["currency_symbol"] == "USDG"
      and B.listings[-1]["currency_decimals"] == 6)
check("/listings displays USDG price, not wei-as-ETH",
      "2.05 USDG" in B._listings_text())

ok, msg = B._sell_list_sync(dict(payload, chain="bsc"))
check("BSC list refusal plain", not ok and "not wired" in msg)
ok, msg = B._sell_list_sync(dict(payload, currency=None))
check("unknown currency list refusal", not ok and "currency" in msg)

B._owner_of = lambda w3, c, t: OTHER
ok, msg = B._sell_list_sync(dict(payload))
check("ownerOf mismatch refuses", not ok and "no longer in" in msg)
B._owner_of = lambda w3, c, t: W1


def boom_approval(w3, ch, c, conduit, k):
    raise RuntimeError("insufficient funds for gas")


B._opensea_send_approval = boom_approval
ok, msg = B._sell_list_sync(dict(payload))
check("approval failure reason shown (the OpenSea-UI step)",
      not ok and "Approval tx failed" in msg
      and "insufficient funds" in msg and "gas" in msg)
B._opensea_send_approval = lambda w3, ch, c, conduit, k: (
    "0xappr", {"status": 1})
B._opensea_is_approved_for_all = lambda w3, o, op, c: True
B._opensea_post_listing = lambda api, o, s: (None, None, "HTTP 400: bad")
ok, msg = B._sell_list_sync(dict(payload))
check("post failure reported, nothing listed",
      not ok and "Listing failed" in msg)
B._opensea_is_approved_for_all = lambda w3, o, op, c: None
ok, msg = B._sell_list_sync(dict(payload))
check("approval read failure refuses", not ok and "approval" in msg)

# ---- soulbound / locked pre-simulation ----------------------------------
# Reind33r X verified live 2026-12-14: approve/setApprovalForAll/
# transferFrom revert Soulbound() 0xa4420a95. Sell must warn plainly
# and spend no gas, not fail cryptically at approval.


class SoulboundEth(FakeEth):
    @staticmethod
    def call(tx):
        raise RuntimeError(
            "execution reverted: 0xa4420a95 Soulbound()")


class SoulboundW3:
    eth = SoulboundEth()


locked, detail = B._sell_transfer_lock_check(
    SoulboundW3(), REIND, "259", W1, OTHER)
check("soulbound revert detected by selector",
      locked and "Soulbound" in detail)
locked, _d = B._sell_transfer_lock_check(FakeW3(), REIND, "259", W1, OTHER)
check("transferable token passes simulation", locked is False)


class RpcDownEth(FakeEth):
    @staticmethod
    def call(tx):
        raise RuntimeError("connection refused")


locked, _d = B._sell_transfer_lock_check(
    type("W", (), {"eth": RpcDownEth()})(), REIND, "259", W1, OTHER)
check("RPC trouble is unknown, not locked", locked is None)

B.get_w3 = lambda chain: SoulboundW3()
B._opensea_is_approved_for_all = lambda w3, o, op, c: False
approvals_before = len(APPROVALS)
ok, msg = B._sell_list_sync(dict(payload))
check("soulbound list attempt: clear warning, no approval tx/gas",
      not ok and "soulbound/locked" in msg
      and "cannot be listed or transferred" in msg
      and "no gas" in msg and len(APPROVALS) == approvals_before)
info_locked = B._sell_item_info(dict(ITEM))
html, rows = B._scr_sell_item("tok", info_locked)
check("item screen warns soulbound, no price buttons",
      info_locked.get("locked") and "soulbound/locked" in html
      and not any("sellfloor" in d or "sellcustom" in d
                  for d in btn_data(rows)))
B.get_w3 = lambda chain: FakeW3()

# native order shape unchanged for existing callers
native_order = B._opensea_build_listing_order(
    "base", REIND, "1", W1, 10 ** 16, [], 0)
check("native consideration default unchanged",
      native_order["consideration"][0]["itemType"] == 0
      and int(native_order["consideration"][0]["startAmount"]) == 10 ** 16)

# ---- typed price parks on confirm -----------------------------------------
SENT = []


class FakeBot:
    async def send_message(self, chat_id=None, text=None, **kw):
        SENT.append(text or "")
        return type("M", (), {"message_id": 1})()


class FakeMsg:
    def __init__(self, text):
        self.text = text
        self.chat_id = 1

    async def reply_text(self, text, **kw):
        SENT.append(text)


class FakeUpdate:
    def __init__(self, text):
        self.message = FakeMsg(text)
        self.effective_chat = type("C", (), {"id": 1,
                                             "type": "private"})()
        self.effective_user = type("U", (), {"id": 1})()


class FakeCtx:
    def __init__(self):
        self.user_data = {}
        self.chat_data = {}
        self.bot = FakeBot()
        self.args = []


async def fake_owner(update):
    return True


B._owner_only = fake_owner
tok = B._ui_handle(dict(info))
ctx = FakeCtx()
ctx.user_data["awaiting"] = ("sell_price", tok)
asyncio.run(B._awaiting_text_router(FakeUpdate("1.90"), ctx))
saved = B._ui_payload(tok)
check("typed price parks on confirm (no listing yet)",
      saved and saved["price"] == "1.90"
      and saved["price_units"] == "1900000"
      and any("List Reind33r X" in t for t in SENT))
ctx.user_data["awaiting"] = ("sell_price", tok)
asyncio.run(B._awaiting_text_router(FakeUpdate("banana"), ctx))
check("junk typed price rejected plainly",
      any("did not parse" in t for t in SENT))

# ---- wiring ----------------------------------------------------------------
disp = seg("_ui_dispatch")
check("dispatch: sell actions wired",
      all(f'a == "{a}"' in disp for a in
          ("sell", "sellw", "sellitem", "sellfloor", "sellcustom",
           "sellgo")))
check("slow set covers network sell steps",
      {"sellw", "sellitem", "sellgo"} <= B.UI_SLOW)
check("handler + help registered",
      'CommandHandler("sell", cmd_sell)' in SRC
      and "/sell  list an NFT you hold" in SRC)
check("awaiting router handles sell_price",
      'kind == "sell_price"' in seg("_awaiting_text_router"))
check("version 2.41.0", B.MINTBOT_USER_AGENT == "MintBot/2.41.0"
      and "MintBot v2.41.0" in SRC)
check("14 chains intact, BSC still not listing-wired",
      len(B.CHAINS) == 14 and "bsc" not in B.OPENSEA_LISTING_CHAINS)

failed = [n for n, ok in RESULTS if not ok]
for n, ok in RESULTS:
    print(("PASS " if ok else "FAIL ") + n)
print(f"{len(RESULTS) - len(failed)}/{len(RESULTS)} checks passed")
sys.exit(1 if failed else 0)
