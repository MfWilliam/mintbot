"""v2.38.0 checks: copy wallet names, on-demand activity check,
button uncopy/replace, and Mint more after a successful copy.

Owner request 2026-12-14: copied wallets need names (alias or their
OpenSea name) so he knows who he copied, a way to check a wallet is
still active so he can uncopy/replace it, a Mint more button after a
successful copy -- and it should be BUTTONS ("Cramming command is
impossible"). Commands exist only as fallbacks.

Covers (fakes only, no network):
  - alias set/clear/resolve by index, suffix, address; persistence
    fields preserved on re-add; old entries without alias load
  - display name precedence alias > OpenSea/ENS > short address
  - names surface in copylist, copyskips, Copy screen, wallet screen
  - activity summarize/inactive threshold/line; refresh with a fake
    OpenSea (counts, last chain, username cached, 429 stops pass)
  - button wiring: copyw/copyname/copyact/copywact/copyunask/copyun,
    awaiting copy_name, activity screen uncopy buttons
  - Mint more: button only on successful copy, job build (price 0,
    autosend off, calldata qty pinned), qty/wallet screens, dispatch
    arms via arm_job and paid parks with Confirm button (source)
  - version 2.38.0, handlers registered, help lines

Run: python tests/test_v2380.py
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


W1 = "0x" + "a" * 40
W2 = "0x" + "b" * 40
NOW = int(time.time())
OLD = (datetime.now(timezone.utc) - timedelta(days=40)).isoformat()

# isolate state; no disk/GitHub writes
B.save_copy_stats_local = lambda: None
B._sync_copy_durable_background = lambda: None
B._copy_stats = B._copy_default()
B._copy_stats["watchlist"] = {
    W1: {"address": "0x" + "A" * 40, "mode": "free", "added": OLD},
    W2: {"address": "0x" + "B" * 40, "mode": "free", "added": OLD,
         "os_name": "osname.eth"},
}

# ---- names ----------------------------------------------------------
check("no name -> short address only",
      B._copy_label(W1) == B._short_addr(W1))
check("os_name fallback shows",
      B._copy_label(W2).startswith("osname.eth ("))
ok, msg = B._copy_set_alias("1", "  Mello   Boss ")
check("set alias by index", ok and B._copy_stats["watchlist"][W1]["alias"] == "Mello Boss")
check("alias beats os_name / shows in label",
      B._copy_label(W1).startswith("Mello Boss ("))
ok, _ = B._copy_set_alias(W2[-6:], "Second")
check("set alias by suffix", ok and B._copy_display_name(W2) == "Second")
ok, _ = B._copy_set_alias(W2, "clear")
check("clear alias falls back to os_name",
      ok and B._copy_display_name(W2) == "osname.eth")
check("unknown ref refused", not B._copy_set_alias("9", "x")[0])
check("alias capped", len(B._copy_set_alias("1", "x" * 80)[1]) > 0
      and len(B._copy_stats["watchlist"][W1]["alias"]) == B.COPY_NAME_MAX)
B._copy_set_alias("1", "Mello Boss")

# re-add preserves name/activity fields (source-level: entry build)
check("re-add preserves alias/os_name/activity",
      '"alias": old.get("alias")' in seg("_copy_add_wallet")
      and '"activity": old.get("activity")' in seg("_copy_add_wallet"))

# names on surfaces
B._copy_stats["skips"] = [{"chain": "base", "contract": "0x" + "c" * 40,
                           "wallet": W1, "reason": "test skip"}]
B._copy_stats["copied"] = [{"job_id": 7, "chain": "base",
                            "contract": "0x" + "c" * 40, "token_id": "1",
                            "watched_wallet": W1}]
txt = B._copylist_text()
check("copylist numbered + named + activity line",
      "1. Mello Boss" in txt and "activity:" in txt)
check("copylist recent copy named", "(from Mello Boss" in txt)
check("copyskips named", "Mello Boss" in B._copyskips_text())
check("leaders shows watched name (source)",
      "_copy_display_name(r['addr'])" in seg("_leaders_report_text"))
check("alert/parked/fire use label (source)",
      "_copy_label(watched)" in SRC and "_copy_label(job['copy_source'])" in SRC)

# ---- activity -------------------------------------------------------
summ = B._copy_activity_summarize([NOW - 86400, NOW - 8 * 86400, NOW - 40 * 86400], NOW)
check("summarize counts", summ["mints_7d"] == 1 and summ["mints_30d"] == 2
      and summ["last_mint_ts"] == NOW - 86400)
check("inactive: no mint ever, watched 40d", B._copy_is_inactive(
    {"added": OLD}, NOW))
check("not inactive: fresh add",
      not B._copy_is_inactive({"added": datetime.now(timezone.utc).isoformat()}, NOW))
check("inactive: last mint 20d ago", B._copy_is_inactive(
    {"added": OLD, "activity": {"last_mint_ts": NOW - 20 * 86400}}, NOW))
check("active: last mint 2d ago", not B._copy_is_inactive(
    {"added": OLD, "activity": {"last_mint_ts": NOW - 2 * 86400}}, NOW))

# refresh with fake OpenSea: W1 minted recently on base, username found
calls = []


def fake_req(method, path, body=None, timeout=30):
    calls.append(path)
    if path.startswith("/accounts/"):
        return 200, {"username": "fetchedname"}, ""
    if "chain=base" in path and W1 in path.lower():
        return 200, {"asset_events": [{
            "event_type": "mint", "from_address": B.ZERO_ADDRESS,
            "to_address": W1, "event_timestamp": NOW - 3600,
            "nft": {"contract": "0x" + "c" * 40, "identifier": "5"}}]}, ""
    return 200, {"asset_events": []}, ""


B._opensea_request = fake_req
report = B._copy_refresh_activity_sync(only_low=W1)
act = B._copy_stats["watchlist"][W1]["activity"]
check("refresh counts mint", act["mints_7d"] == 1 and act["last_chain"] == "base")
check("refresh caches username",
      B._copy_stats["watchlist"][W1]["os_name"] == "fetchedname")
check("refresh report named + active",
      "Mello Boss" in report and "INACTIVE" not in report)
check("refresh is on-demand only (no loop)",
      "_copy_refresh_activity_sync" not in seg("_copy_poll_loop"))

B._opensea_request = lambda *a, **k: (429, None, "")
report = B._copy_refresh_activity_sync(only_low=W2)
check("429 stops pass with note", "rate-limited" in report)

# ---- button screens -------------------------------------------------
html, rows = B._scr_copy()
data = btn_data(rows)
check("copy screen wallet buttons", any(d.startswith("ui:copyw:") for d in data))
check("copy screen activity button", "ui:copyact" in data)
check("copy screen add button", "ui:copyadd" in data)
check("copy screen shows name", "Mello Boss" in html)

html, rows = B._scr_copy_wallet(W1[-6:])
data = btn_data(rows)
check("wallet screen set-name button", any(d.startswith("ui:copyname:") for d in data))
check("wallet screen activity button", any(d.startswith("ui:copywact:") for d in data))
check("wallet screen uncopy asks first",
      any(d.startswith("ui:copyunask:") for d in data))
html, rows = B._scr_copy_unask(W1[-6:])
check("unask confirm + keep",
      any(d.startswith("ui:copyun:") for d in btn_data(rows))
      and any(d.startswith("ui:copyw:") for d in btn_data(rows)))

B._copy_stats["watchlist"][W2]["activity"] = {
    "last_mint_ts": NOW - 30 * 86400, "mints_7d": 0, "mints_30d": 0,
    "checked_at": datetime.now(timezone.utc).isoformat()}
html, rows = B._scr_copy_activity("report body")
check("activity screen flags inactive + uncopy button",
      "inactive" in html
      and any(d.startswith("ui:copyunask:") for d in btn_data(rows)))
check("activity screen add replacement", "ui:copyadd" in btn_data(rows))

disp = seg("_ui_dispatch")
for action in ("copyw", "copyname", "copyact", "copywact", "copyunask",
               "copyun", "mmqty", "mmw", "mmall", "mmgo"):
    check(f"dispatch handles {action}", f'"{action}"' in disp)
check("awaiting copy_name routed", '"copy_name"' in seg("_awaiting_text_router"))
check("activity refresh in thread",
      "asyncio.to_thread(_copy_refresh_activity_sync" in disp)

# ---- mint more ------------------------------------------------------
orig = {"id": 39, "chain": "base", "contract": "0x" + "c" * 40, "qty": 1,
        "selector": "0x161ac21f", "mode": "seadrop", "copy_source": W1,
        "copy_collection_name": "Test Drop", "autosend": True,
        "sell_target_wei": "5"}
job = B._mintmore_job(orig, 3, [W1, W2])
check("mintmore job qty/wallets", job["qty"] == 3 and job["wallets"] == [W1, W2])
check("mintmore price starts 0 (arm re-reads)", job["price_eth"] == 0.0)
check("mintmore autosend/autosell off",
      job["autosend"] is False and job["sell_target_wei"] is None)
check("mintmore keeps selector/source",
      job["selector"] == "0x161ac21f" and job["copy_source"] == W1)
cd = B._mintmore_job({**orig, "mode": "calldata", "mint_data": "0x1234",
                      "price_eth": 0.01, "price_wei": "10"}, 5, [W1])
check("calldata mintmore qty pinned to 1", cd["qty"] == 1 and cd["mode"] == "calldata")

states = [{"wi": 1, "label": "wallet 1", "minted": True,
           "token_ids": ["7"], "tx_hash": "0x" + "d" * 64}]
html, rows = B._fire_result_html(orig, 39, states, {"name": "Base"}, True, [])
check("success copy has Mint more button",
      "mintmore:39" in btn_data(rows) and "Mello Boss" in html)
html2, rows2 = B._fire_result_html(orig, 39, states, {"name": "Base"}, False, [])
check("failed copy has no Mint more", "mintmore:39" not in btn_data(rows2))
plain = {**orig, "copy_source": None}
_html3, rows3 = B._fire_result_html(plain, 40, states, {"name": "Base"}, True, [])
check("non-copy success has no Mint more", "mintmore:40" not in btn_data(rows3))

B.jobs[39] = orig
html, rows = B._scr_mintmore_qty(39)
check("qty screen buttons", any(d.startswith("ui:mmqty:39:") for d in btn_data(rows)))
payload = {"jid": 39, "qty": 2, "wallets": []}
tok = B._ui_handle(payload)
html, rows = B._scr_mintmore_wallets(tok, payload)
data = btn_data(rows)
check("wallet screen toggle/all/go buttons",
      any(d.startswith("ui:mmw:") for d in data)
      and any(d.startswith("ui:mmall:") for d in data)
      and any(d.startswith("ui:mmgo:") for d in data))
check("mmgo arms via arm_job, paid parks with Confirm (source)",
      "arm_job(context.application, job" in disp
      and "needs-confirm" in disp and '"confirm", job["id"]' in disp)
check("mintmore handler registered", 'pattern="^mintmore:"' in SRC)

# ---- wiring / version ----------------------------------------------
check("version 2.38.0", B.MINTBOT_USER_AGENT == "MintBot/2.41.0"
      and "MintBot v2.41.0" in SRC)
check("fallback commands registered",
      'CommandHandler("copyname", cmd_copyname)' in SRC
      and 'CommandHandler("copyactivity", cmd_copyactivity)' in SRC)
check("help lists copyname/copyactivity",
      "/copyname <n> <name>" in SRC and "/copyactivity" in SRC)
check("14 chains intact", len(B.CHAINS) == 14)

failed = [n for n, ok in RESULTS if not ok]
for n, ok in RESULTS:
    print(("PASS " if ok else "FAIL ") + n)
print(f"{len(RESULTS) - len(failed)}/{len(RESULTS)} checks passed")
sys.exit(1 if failed else 0)
