"""v2.44.0: search + pagination for PnL, Sell, holdings, listings.

Button-first search (name substring, contract, pasted OpenSea
collection/item/assets link), pagination over all items, unknown
link/contract resolution, floorwatch accepting links.
"""
import asyncio
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
os.environ.setdefault("BOT_TOKEN", "dummy")
os.environ.setdefault("PRIVATE_KEY", "0x" + "0" * 63 + "1")
os.environ.setdefault("OWNER_ID", "1")
os.environ.setdefault("OPENSEA_API_KEY", "dummy")
sys.path.insert(0, ROOT)
import mintbot as B

fails = []


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)


check("version is 2.44.0", B._version() == "2.44.0")
src = open(os.path.join(ROOT, "mintbot.py")).read()

# --- _parse_nft_ref ---
C1 = "0x" + "ab" * 20
C2 = "0x" + "cd" * 20
r = B._parse_nft_ref("https://opensea.io/collection/half-face-")
check("collection link -> slug", r["kind"] == "slug"
      and r["slug"] == "half-face-")
r = B._parse_nft_ref(f"https://opensea.io/item/robinhood/{C1}/378")
check("item link -> contract/chain/token",
      r["kind"] == "item" and r["contract"] == C1
      and r["chain"] == "robinhood" and r["token_id"] == "378")
r = B._parse_nft_ref(f"opensea.io/assets/matic/{C2}/7")
check("assets link maps matic->polygon",
      r["contract"] == C2 and r["chain"] == "polygon"
      and r["token_id"] == "7")
r = B._parse_nft_ref(C2.upper().replace("0X", "0x"))
check("raw contract", r["kind"] == "contract" and r["contract"] == C2)
r = B._parse_nft_ref("some junk !!!")
check("junk -> text", r["kind"] == "text" and r["query"] == "some junk !!!")
r = B._parse_nft_ref("")
check("empty -> text, no crash", r["kind"] == "text")

# --- search matching ---
items = [{"name": f"Reind33r {i}", "contract": C1, "token_id": str(i),
          "chain": "robinhood", "wallet_no": 1, "source": "mint"}
         for i in range(15)]
items.append({"name": "Half Face", "contract": C2, "token_id": "9",
              "chain": "ethereum", "wallet_no": 1, "source": "mint",
              "slug": "half-face-"})
m, ref, total = B._search_items(items, "REIND")
check("name substring case-insensitive", total == 15)
m, ref, total = B._search_items(items, "half face")
check("name with space", total == 1 and m[0]["name"] == "Half Face")
m, ref, total = B._search_items(items, "https://opensea.io/collection/half-face-")
check("slug link matches slug field", total == 1)
m, ref, total = B._search_items(
    items, f"https://opensea.io/item/robinhood/{C1}/3")
check("item link matches exact token", total == 1
      and m[0]["token_id"] == "3")
m, ref, total = B._search_items(items, C2)
check("raw contract matches", total == 1)
m, ref, total = B._search_items(items, "zzzznope")
check("no match", total == 0 and m == [])
m, ref, total = B._search_items(items, "reind", cap=10)
check("many matches capped, total kept", len(m) == 10 and total == 15)

colls = [(f"robinhood|{C1}", {"name": "Reind33r", "chain": "robinhood",
                               "contract": C1, "tokens": {"1": {}}}),
         (f"ethereum|{C2}", {"name": "Half Face", "chain": "ethereum",
                              "contract": C2, "slug": "half-face-",
                              "tokens": {"9": {}}})]
m, ref, total = B._search_pnl_collections(colls, "half-face")
check("pnl slugified name search", total == 1)
m, ref, total = B._search_pnl_collections(colls, C1[:12])
check("pnl contract prefix search", total == 1)

# --- pagination ---
shown, page, pages = B._page_slice(list(range(25)), 0, 10)
check("page 0 slice", shown == list(range(10)) and pages == 3)
shown, page, pages = B._page_slice(list(range(25)), 2, 10)
check("last page slice", shown == list(range(20, 25)))
shown, page, pages = B._page_slice(list(range(25)), 99, 10)
check("page clamps high", page == 2)
shown, page, pages = B._page_slice([], 5, 10)
check("empty list one page", shown == [] and pages == 1 and page == 0)
row = B._page_row("pnlpage", "tok123", 1, 3)
cbs = [b.callback_data for b in row]
check("page row callbacks short + correct",
      cbs == ["ui:pnlpage:tok123:0", "ui:pnlpage:tok123:1",
              "ui:pnlpage:tok123:2"]
      and all(len(c.encode()) < 64 for c in cbs))
check("single page -> no page row", B._page_row("x", "t", 0, 1) is None)

# --- screens render + wiring ---
def all_cbs(rows):
    return [b.callback_data for r in rows for b in r if b.callback_data]


B._pnl_stats["collections"] = {
    f"robinhood|0x{i:040x}": {"name": f"Coll {i}", "chain": "robinhood",
                              "contract": f"0x{i:040x}",
                              "tokens": {str(j): {} for j in range(i + 1)}}
    for i in range(15)}
text, rows = B._scr_pnl("report body")
cbs = all_cbs(rows)
check("pnl screen: search + page buttons",
      "ui:pnlsearch" in cbs and any(c.startswith("ui:pnlpage:")
                                    for c in cbs))
check("pnl screen: 10 share buttons page 1",
      sum(c.startswith("ui:pnlcard:") for c in cbs) == 10)
tok = [c.split(":")[2] for c in cbs if c.startswith("ui:pnlpage:")][0]
text2, rows2 = B._scr_pnl("report body", page=1, snap_tok=tok)
check("pnl page 2: remaining 5 share buttons",
      sum(c.startswith("ui:pnlcard:") for c in all_cbs(rows2)) == 5)

text, rows = B._scr_sell_holdings(items, [], 1)
cbs = all_cbs(rows)
check("sell holdings: search button",
      any(c.startswith("ui:sellsearch:") for c in cbs))
big = items * 3
text, rows = B._scr_sell_holdings(big, [], 1, page=1)
check("sell holdings page 2 renders + numbering continues",
      "25." in text and any(c.startswith("ui:sellpage:")
                            for c in all_cbs(rows)))
text, rows = B._scr_sell_holdings(items[:2], [], 1, query="reind")
check("sell search results: show-all button",
      any(c.startswith("ui:sellpage:") for c in all_cbs(rows)))

text, rows = B._scr_hold(big, [], ("all",), "all wallets", page=1)
check("hold screen: search + pagination",
      any(c.startswith("ui:holdsearch:") for c in all_cbs(rows))
      and any(c.startswith("ui:holdpage:") for c in all_cbs(rows)))

B.listings[:] = [{"status": "active", "name": f"L{i}", "contract": C1,
                  "token_id": str(i), "chain": "robinhood",
                  "wallet": C2, "price_wei": 10 ** 15,
                  "listing_url": "https://example.invalid"}
                 for i in range(15)]
text, rows = B._scr_listings()
check("listings screen: search + pagination",
      "ui:listsearch" in all_cbs(rows)
      and any(c.startswith("ui:listpage:") for c in all_cbs(rows)))
text, rows = B._scr_listings(query="l3")
check("listings search filters", "L3" in text and "L4" not in text)
B.listings[:] = []

# unknown ref screen
text, rows = B._scr_unknown_ref(
    {"name": "Half Face", "slug": "half-face-", "contract": C2,
     "chain": "ethereum"}, "PnL")
cbs = all_cbs(rows)
check("unknown screen: watch + search again",
      any(c.startswith("ui:watchref:") for c in cbs)
      and "ui:pnlsearch" in cbs and "Not in your PnL" in text)

# unknown resolution with mocked OpenSea
orig_drop, orig_info = B.opensea_get_drop, B._opensea_collection_info
B.opensea_get_drop = lambda slug, timeout=30: {
    "contract_address": C2, "chain": "ethereum"}
B._opensea_collection_info = lambda ch, ct: ("Half Face", "half-face-", None)
info = B._resolve_unknown_ref(B._parse_nft_ref(
    "https://opensea.io/collection/half-face-"))
check("slug resolves to contract/name",
      info["contract"] == C2 and info["name"] == "Half Face"
      and info["chain"] == "ethereum")
info = B._resolve_unknown_ref(B._parse_nft_ref(C1))
check("raw contract resolves via chain probe",
      info["contract"] == C1 and info["slug"] == "half-face-")
B.opensea_get_drop, B._opensea_collection_info = orig_drop, orig_info

# --- floorwatch link parsing ---
c, ck, tw, err = B._floorwatch_parse_watch_args(
    [f"https://opensea.io/item/robinhood/{C1}/5", "0.05"])
check("watchfloor item link", c == C1 and ck == "robinhood"
      and err is None)
c, ck, tw, err = B._floorwatch_parse_watch_args([C1, "0.05"])
check("watchfloor raw contract still works",
      c == C1 and ck == "ethereum" and err is None)
c, ck, tw, err = B._floorwatch_parse_watch_args(["junk", "0.05"])
check("watchfloor junk rejected", err is not None)

# --- search prompt state: command escape + expiry wiring ---
check("command escape handler registered",
      "_search_command_escape" in src and "group=-1" in src)
check("search kinds routed", "_search_text_reply" in src
      and "SEARCH_KINDS" in src)


class FakeCtx:
    def __init__(self):
        self.user_data = {"awaiting": ("pnl_search", {"ts": 0})}


ctx = FakeCtx()
asyncio.run(B._search_command_escape(None, ctx))
check("command escape cancels search", "awaiting" not in ctx.user_data)
ctx.user_data = {"awaiting": ("sell_price", "tok")}
asyncio.run(B._search_command_escape(None, ctx))
check("command escape leaves other prompts",
      ctx.user_data.get("awaiting") == ("sell_price", "tok"))

print()
if fails:
    print(f"{len(fails)} FAILURES: {fails}")
    sys.exit(1)
print("ALL PASS")
