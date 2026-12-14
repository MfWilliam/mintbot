"""v2.40.0 checks: copy-sell alerts.

Owner request 2026-12-14: alert when a copied wallet lists or sells
something he also holds, with a List mine button. Buttons first;
commands only as fallback.

Covers (fakes only, no network):
  - sell event parse: listing/sale detected, buyer-side sale and
    other-seller events rejected, price variants, junk ignored
  - holdings proxy from done jobs, listed tokens flagged
  - poll: holdings match alerts, no-match silent, muted silent,
    dedupe (same listing never re-alerts, re-list at new price
    does), cursor advance, 429 stops pass without losing events,
    toggle off = no network
  - alert text/rows: name, price, chain, link, held count; List
    mine only where listing is wired (not BSC), mute/dismiss always
  - Copy screen toggle button + status line, dispatch wiring,
    typed price parks on a confirm screen (never auto-lists),
    list-mine guards (unsupported chain, no token, ownerOf mismatch)
  - version 2.40.0, handler registered, help line, loop started

Run: python tests/test_v2390.py
"""
import ast
import os
import sys
import time
from datetime import datetime, timedelta, timezone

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
    return [b.callback_data for row in rows for b in row]


W1 = "0x" + "a" * 40          # watched wallet
BOTW = "0x" + "1" * 40        # bot mint wallet holding tokens
HELD = "0x" + "c" * 40        # held collection (base)
OTHER = "0x" + "d" * 40       # not held
NOW = int(time.time())
OLD = (datetime.now(timezone.utc) - timedelta(days=40)).isoformat()

# isolate state; no disk/GitHub writes
B.save_copy_stats_local = lambda: None
B._sync_copy_durable_background = lambda: None
B._copy_stats = B._copy_default()
B._copy_stats["watchlist"] = {
    W1: {"address": "0x" + "A" * 40, "mode": "free", "added": OLD,
         "alias": "Mello Boss"},
}
B.jobs = {7: {"id": 7, "status": "done", "chain": "base",
              "contract": HELD, "name": "Held Drop",
              "minted_tokens": [{"addr": BOTW, "token_ids": ["11", "12"]}]}}
B.listings = [{"chain": "base", "contract": HELD, "token_id": "12",
               "status": "active"}]


def ev(kind, contract, tid, price, ts, **kw):
    e = {"event_type": kind,
         "nft": {"contract": contract, "identifier": tid,
                 "collection": "held-drop"},
         "payment": {"quantity": str(price), "symbol": "ETH"},
         "event_timestamp": ts}
    e.update(kw)
    return e


# ---- parse ----------------------------------------------------------
p = B._parse_sell_event(ev("listing", HELD, "5", 10**16, NOW, maker=W1), W1)
check("listing detected", p and p["kind"] == "listing"
      and p["price_wei"] == 10**16 and p["contract"] == HELD)
p = B._parse_sell_event(ev("sale", HELD, "5", 2 * 10**16, NOW,
                           seller=W1, buyer=OTHER, transaction="0xabc"), W1)
check("sale detected", p and p["kind"] == "sale" and p["tx"] == "0xabc")
check("buyer-side sale rejected (they bought, not exited)",
      B._parse_sell_event(ev("sale", HELD, "5", 1, NOW,
                             seller=OTHER, buyer=W1), W1) is None)
check("other seller rejected",
      B._parse_sell_event(ev("listing", HELD, "5", 1, NOW, maker=OTHER),
                          W1) is None)
check("mint/transfer ignored",
      B._parse_sell_event(ev("mint", HELD, "5", 1, NOW), W1) is None
      and B._parse_sell_event(ev("transfer", HELD, "5", 1, NOW), W1) is None)
check("junk ignored", B._parse_sell_event(None, W1) is None
      and B._parse_sell_event({"event_type": "sale"}, W1) is None)
alt = {"event_type": "listing", "maker": W1,
       "nft": {"contract": HELD, "identifier": "9"},
       "start_price": {"value": "5000000000000000", "currency": "ETH"},
       "event_timestamp": NOW}
p = B._parse_sell_event(alt, W1)
check("listing price variant parsed", p and p["price_wei"] == 5 * 10**15)

# ---- holdings proxy ---------------------------------------------------
holdings = B._copy_sell_holdings()
slot = holdings.get(("base", HELD))
check("holdings from done jobs", slot and len(slot["tokens"]) == 2
      and slot["name"] == "Held Drop")
check("already-listed token flagged",
      slot and [t["listed"] for t in slot["tokens"]] == [False, True])

# ---- poll: match / no-match / dedupe ---------------------------------
CALLS = []


def fake_os(events, status=200):
    def _req(method, path, body=None, timeout=30):
        CALLS.append(path)
        return status, {"asset_events": events}, ""
    return _req


events = [
    ev("listing", HELD, "5", 10**16, NOW - 60, maker=W1),
    ev("sale", OTHER, "1", 10**16, NOW - 50, seller=W1, buyer=BOTW),
    ev("sale", HELD, "6", 3 * 10**16, NOW - 40, seller=W1, buyer=OTHER,
       transaction="0xdef"),
]
B._opensea_request = fake_os(events)
alerts, rl = B._copy_sell_poll_sync(now_ts=NOW)
check("poll alerts holdings-matched only", len(alerts) == 2 and not rl)
check("alert carries name/held/link",
      alerts[0]["name"] == "Held Drop" and alerts[0]["held"] == 2
      and alerts[0]["link"].endswith(f"/{HELD}/5"))
check("poll only held chains (base), sale+listing asked",
      CALLS and all("chain=base" in c for c in CALLS)
      and "event_type=sale" in CALLS[0] and "event_type=listing" in CALLS[0])
check("cursor advanced", B._copy_stats["sell_alerts"]["after"][W1] == NOW - 40)

alerts2, _ = B._copy_sell_poll_sync(now_ts=NOW + 300)
check("dedupe: same events never re-alert", alerts2 == [])

B._opensea_request = fake_os(
    [ev("listing", HELD, "5", 8 * 10**15, NOW + 200, maker=W1)])
alerts3, _ = B._copy_sell_poll_sync(now_ts=NOW + 300)
check("re-list at new price re-alerts", len(alerts3) == 1)

# muted collection stays silent
B._copy_sell_mute("base", HELD, "Held Drop")
B._opensea_request = fake_os(
    [ev("listing", HELD, "7", 10**16, NOW + 400, maker=W1)])
alerts4, _ = B._copy_sell_poll_sync(now_ts=NOW + 600)
check("muted collection silent", alerts4 == [])
B._copy_stats["sell_alerts"]["muted"] = []

# 429 stops the pass, cursor does not advance (nothing lost)
before = B._copy_stats["sell_alerts"]["after"][W1]
B._opensea_request = fake_os([], status=429)
alerts5, rl5 = B._copy_sell_poll_sync(now_ts=NOW + 900)
check("429 stops pass, cursor held",
      rl5 and alerts5 == []
      and B._copy_stats["sell_alerts"]["after"][W1] == before)

# toggle off = no network at all
B._copy_sell_set_enabled(False)
CALLS.clear()
B._opensea_request = fake_os(events)
alerts6, _ = B._copy_sell_poll_sync(now_ts=NOW + 1200)
check("toggle off: no alerts, no network", alerts6 == [] and CALLS == [])
check("toggle state reads back", not B._copy_sell_alerts_enabled())
B._copy_sell_set_enabled(True)
check("toggle on again", B._copy_sell_alerts_enabled())

# ---- alert text / rows ------------------------------------------------
alert = {"kind": "listing", "wallet": W1,
         "entry": B._copy_stats["watchlist"][W1], "chain": "base",
         "contract": HELD, "token_id": "5", "price_wei": 10**16,
         "symbol": "ETH", "name": "Held Drop", "held": 2,
         "link": f"https://opensea.io/assets/base/{HELD}/5"}
txt = B._copy_sell_alert_text(alert)
check("alert text: name/verb/price/chain/held/link",
      "Mello Boss" in txt and "listed Held Drop #5 at 0.01 ETH" in txt
      and "You hold 2" in txt and "opensea.io/assets/base" in txt)
data = btn_data(B._copy_sell_alert_rows(alert))
check("alert buttons: list mine/mute/dismiss",
      any(d.startswith("ui:cselllist:") for d in data)
      and any(d.startswith("ui:csellmute:") for d in data)
      and "ui:cselldismiss" in data)
bsc_alert = dict(alert, chain="bsc")
data = btn_data(B._copy_sell_alert_rows(bsc_alert))
check("BSC alert: no List mine (listing not wired), mute/dismiss stay",
      not any(d.startswith("ui:cselllist:") for d in data)
      and any(d.startswith("ui:csellmute:") for d in data))
check("BSC alert says list manually",
      "list manually" in B._copy_sell_alert_text(bsc_alert))

# ---- Copy screen toggle ------------------------------------------------
html, rows = B._scr_copy()
check("copy screen sell-alert status + toggle button",
      "Sell alerts: ON" in html
      and "ui:cselltoggle" in btn_data(rows))
B._copy_sell_set_enabled(False)
html, rows = B._scr_copy()
check("copy screen reflects OFF", "Sell alerts: OFF" in html)
B._copy_sell_set_enabled(True)
check("copylist shows sell alerts line",
      "Copy-sell alerts: ON" in B._copylist_text())

# ---- list-mine flow ------------------------------------------------------
payload = {"chain": "base", "contract": HELD, "name": "Held Drop",
           "price_wei": str(10**16), "symbol": "ETH"}
tok = B._ui_handle(dict(payload))
html, rows = B._scr_csell_list(tok, payload)
data = btn_data(rows)
check("list screen shows price, confirm/custom/cancel buttons",
      "0.01 ETH" in html
      and any(d.startswith("ui:csellgo:") for d in data)
      and any(d.startswith("ui:csellcustom:") for d in data))
html, rows = B._scr_csell_list(tok, payload, price_wei=5 * 10**16)
check("typed price parks on confirm screen",
      "0.05 ETH" in html
      and B._ui_payload(tok)["price_wei"] == str(5 * 10**16))

ok, msg = B._copy_list_mine_sync("bsc", HELD, 10**16, "Held Drop")
check("list mine refused on unwired chain", not ok and "not wired" in msg)
ok, msg = B._copy_list_mine_sync("base", HELD, 0, "Held Drop")
check("list mine refused at price 0", not ok)
B._owner_of = lambda w3, c, t: OTHER
B.get_w3 = lambda chain: object()
B.wallet_key_for = lambda addr: "0x" + "2" * 64
ok, msg = B._copy_list_mine_sync("base", HELD, 10**16, "Held Drop")
check("ownerOf mismatch refuses (token already left)",
      not ok and "no longer in" in msg)
B.listings = [{"chain": "base", "contract": HELD, "token_id": "11",
               "status": "active"},
              {"chain": "base", "contract": HELD, "token_id": "12",
               "status": "active"}]
ok, msg = B._copy_list_mine_sync("base", HELD, 10**16, "Held Drop")
check("all tokens listed refuses", not ok and "No unlisted token" in msg)

# ---- wiring ---------------------------------------------------------------
disp = seg("_ui_dispatch")
check("dispatch: toggle/mute/list/custom/go/dismiss",
      all(f'a == "{a}"' in disp for a in
          ("cselltoggle", "csellmute", "cselllist", "csellcustom",
           "csellgo", "cselldismiss")))
check("csellgo lists in a thread, never inline",
      "asyncio.to_thread(\n            _copy_list_mine_sync" in disp)
router = seg("_awaiting_text_router")
check("typed price -> confirm screen, not auto-list",
      "copy_sell_price" in router and "_scr_csell_list" in router
      and "_copy_list_mine_sync" not in router)
check("check-once quiet during mint windows + capped",
      "_mint_window_active()" in seg("_copy_sell_check_once")
      and "COPY_SELL_MAX_PER_PASS" in seg("_copy_sell_check_once"))
check("loop started at startup", "_copy_sell_loop(app)" in SRC)
check("fallback command registered",
      'CommandHandler("copysell", cmd_copysell)' in SRC)
check("help lists copysell", "/copysell [on|off|unmute]" in SRC)
check("old copy.json gains sell_alerts default (source)",
      '"sell_alerts"' in seg("_copy_default")
      and '"sell_alerts")' in SRC)
check("version 2.40.0", B.MINTBOT_USER_AGENT == "MintBot/2.40.0"
      and "MintBot v2.40.0" in SRC)
check("14 chains intact", len(B.CHAINS) == 14)

failed = [n for n, ok in RESULTS if not ok]
for n, ok in RESULTS:
    print(("PASS " if ok else "FAIL ") + n)
print(f"{len(RESULTS) - len(failed)}/{len(RESULTS)} checks passed")
sys.exit(1 if failed else 0)
