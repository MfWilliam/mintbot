"""v2.43.0: PnL share card image.

OG Moves / Rickbot-style per-collection card: Share card buttons on
the PnL screen, /pnlcard typed fallback, Pillow render with the
bundled Cook Note background, profit/loss/neutral variants, USDG
handled in its own currency, missing Pillow = text fallback.
"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
os.environ.setdefault("BOT_TOKEN", "dummy")
os.environ.setdefault("PRIVATE_KEY", "0x" + "0" * 63 + "1")
os.environ.setdefault("OWNER_ID", "1")
os.environ.setdefault("OPENSEA_API_KEY", "dummy")
sys.path.insert(0, ROOT)
import mintbot as B
fails = []
def check(n, c):
    print(("PASS " if c else "FAIL ") + n)
    if not c: fails.append(n)

check("version is 2.43.0", B._version() == "2.43.0")
check("Pillow in requirements",
      "Pillow" in open(os.path.join(ROOT, "requirements.txt")).read())
check("bundled pnl_bg.jpg present",
      os.path.isfile(os.path.join(ROOT, "pnl_bg.jpg")))

ETH = 10 ** 18
def coll(name, chain, n, gas=10 ** 14):
    return {"name": name, "chain": chain,
            "contract": "0x" + "ab" * 20,
            "tokens": {str(i): {"gas_known": True, "gas_cost_wei": gas,
                                "mint_price_wei": 0}
                       for i in range(1, n + 1)}}

# Profit (Sprout-like): 12 minted, 11 sold.
c = coll("Sprout", "robinhood", 12)
sales = {str(i): {"price_wei": 58 * 10 ** 15 // 11 + 10 ** 14,
                  "symbol": "ETH", "date": "2026-12-16"}
         for i in range(1, 12)}
data = B._pnl_card_data(c, sales, date_str="16 Dec 2026")
check("profit variant", data["variant"] == "profit")
check("profit counts", (data["minted"], data["holding"], data["sold"]) == (12, 1, 11))
check("profit big signed ETH", data["big"].startswith("+0.0") and data["symbol"] == "ETH")
check("no USD guess for ETH", data["usd"] is None)
png, cap = B._pnl_card_build(c, sales, date_str="16 Dec 2026")
check("profit card is PNG", bool(png) and png[:8] == b"\x89PNG\r\n\x1a\n")
check("caption names collection", "Sprout" in cap and "sold 11" in cap)

# Loss: sold below cost.
c2 = coll("Rekt", "ethereum", 2, gas=10 ** 16)
sales2 = {"1": {"price_wei": 10 ** 15, "symbol": "ETH"}}
d2 = B._pnl_card_data(c2, sales2)
check("loss variant", d2["variant"] == "loss" and d2["raw"] < 0)
png2, _ = B._pnl_card_build(c2, sales2)
check("loss card is PNG", bool(png2) and png2[:4] == b"\x89PNG")

# Neutral: still holding, no sales, zero cost.
c3 = coll("Holding", "base", 3, gas=0)
d3 = B._pnl_card_data(c3, {})
check("neutral holding variant", d3["variant"] == "neutral")
check("variant fn zero/None neutral",
      B._pnl_card_variant(0) == "neutral"
      and B._pnl_card_variant(None) == "neutral"
      and B._pnl_card_variant(5) == "profit"
      and B._pnl_card_variant(-5) == "loss")

# USDG proceeds on Robinhood: own currency, 6 decimals, USD approx,
# never minus ETH gas.
c4 = coll("USDGDrop", "robinhood", 2)
sales4 = {"1": {"price_wei": 2_160_000, "symbol": "USDG"}}
d4 = B._pnl_card_data(c4, sales4)
check("USDG proceeds label/symbol",
      d4["label"] == "PROCEEDS" and d4["symbol"] == "USDG")
check("USDG amount 6-decimal", d4["big"] == "+2.1600")
check("USDG usd approx", d4["usd"] is not None and abs(d4["usd"] - 2.16) < 1e-9)
png4, _ = B._pnl_card_build(c4, sales4)
check("USDG card is PNG", bool(png4) and png4[:4] == b"\x89PNG")

# Background selection: variant file beats default, default fallback.
import tempfile
with tempfile.TemporaryDirectory() as td:
    open(os.path.join(td, "pnl_bg.jpg"), "wb").write(b"x")
    check("bg default fallback",
          B._pnl_card_bg_path("loss", [td]).endswith("pnl_bg.jpg"))
    open(os.path.join(td, "pnl_bg_loss.jpg"), "wb").write(b"x")
    check("bg variant wins",
          B._pnl_card_bg_path("loss", [td]).endswith("pnl_bg_loss.jpg"))
    check("bg profit still default",
          B._pnl_card_bg_path("profit", [td]).endswith("pnl_bg.jpg"))
check("bundled bg resolves", bool(B._pnl_card_bg_path("profit")))

# Missing Pillow -> text fallback, no crash.
orig = B._pnl_card_pillow
def boom():
    raise ImportError("No module named PIL")
B._pnl_card_pillow = boom
try:
    png5, txt5 = B._pnl_card_build(c, sales)
finally:
    B._pnl_card_pillow = orig
check("missing Pillow fallback", png5 is None and "Pillow" in txt5)

# Wiring: screen buttons, callback, command, slow set.
src = open(os.path.join(ROOT, "mintbot.py")).read()
check("pnl screen share buttons", '"pnlcard", _ui_handle(key)' in src)
check("pnl callback uses _scr_pnl", "_scr_pnl(text)" in src)
check("pnlcard callback sends photo", "context.bot.send_photo" in src)
check("pnlcard command registered",
      'CommandHandler("pnlcard", cmd_pnlcard)' in src)
check("pnlcard in UI_SLOW", '"pnl", "pnlcard"' in src)
check("card built in thread", "asyncio.to_thread(_pnl_card_for_key" in src)

# _scr_pnl renders buttons from live stats shape.
saved = B._pnl_stats
B._pnl_stats = {"collections": {
    "robinhood|0x" + "ab" * 20: c}, "counted_jobs": []}
try:
    text, rows = B._scr_pnl("report body")
finally:
    B._pnl_stats = saved
labels = [b.text for row in rows for b in row]
check("scr_pnl share button label",
      any("Share card" in l and "Sprout" in l for l in labels))


# Collection icon: paste, failure fallback, cache hit skips download.
import io as _io
from PIL import Image as _Image
_buf = _io.BytesIO()
_Image.new("RGBA", (200, 100), (255, 0, 0, 128)).save(_buf, format="PNG")
_icon = _buf.getvalue()
png_icon, _ = B._pnl_card_build(c, sales, date_str="16 Dec 2026",
                                icon_bytes=_icon)
check("card with icon is PNG", bool(png_icon) and png_icon[:4] == b"\x89PNG")
check("icon changes render", png_icon != png)
_ic = B._pnl_card_icon_image(_icon, 120)
check("icon rounded square RGBA",
      _ic is not None and _ic.size == (120, 120) and _ic.mode == "RGBA"
      and _ic.getpixel((0, 0))[3] == 0 and _ic.getpixel((60, 60))[3] == 255)
png_bad, _ = B._pnl_card_build(c, sales, date_str="16 Dec 2026",
                               icon_bytes=b"not an image")
check("bad icon falls back to plain card", png_bad == png)

with tempfile.TemporaryDirectory() as td:
    calls = {"info": 0, "dl": 0}
    _orig_info, _orig_dl = B._opensea_collection_info, B._pnl_card_download
    def fake_info(chain, contract):
        calls["info"] += 1
        return "Sprout", "sprout", "https://example.invalid/icon.png"
    def fake_dl(url, **kw):
        calls["dl"] += 1
        return _icon
    B._opensea_collection_info, B._pnl_card_download = fake_info, fake_dl
    try:
        got1 = B._pnl_card_fetch_icon(c, cache_dir=td)
        got2 = B._pnl_card_fetch_icon(c, cache_dir=td)
    finally:
        B._opensea_collection_info, B._pnl_card_download = _orig_info, _orig_dl
    check("icon fetch returns bytes", got1 == _icon and got2 == _icon)
    check("icon cache hit skips download",
          calls["dl"] == 1 and calls["info"] == 1)
    # Failure: no image_url -> None, no crash.
    B._opensea_collection_info = lambda chain, contract: (None, None, None)
    try:
        check("icon no-image fallback None",
              B._pnl_card_fetch_icon(
                  {"chain": "base", "contract": "0x" + "cd" * 20},
                  cache_dir=td) is None)
    finally:
        B._opensea_collection_info = _orig_info
    # Failure: download returns junk -> None, nothing cached.
    B._opensea_collection_info = fake_info
    B._pnl_card_download = lambda url, **kw: b"junk"
    try:
        check("icon junk download fallback None",
              B._pnl_card_fetch_icon(
                  {"chain": "base", "contract": "0x" + "ef" * 20},
                  cache_dir=td) is None)
    finally:
        B._opensea_collection_info, B._pnl_card_download = _orig_info, _orig_dl

# Bundled loss background wins for loss variant.
check("bundled pnl_bg_loss.jpg present",
      os.path.isfile(os.path.join(ROOT, "pnl_bg_loss.jpg")))
check("loss bg selection picks bundled loss image",
      (B._pnl_card_bg_path("loss") or "").endswith("pnl_bg_loss.jpg"))
check("profit bg selection still default",
      (B._pnl_card_bg_path("profit") or "").endswith("pnl_bg.jpg"))

print()
if fails:
    print(f"{len(fails)} FAILURES: {fails}")
    sys.exit(1)
print("ALL PASS")
