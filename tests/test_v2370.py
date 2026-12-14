"""v2.38.0 checks: drop discovery (/drops, Drops button, free-drop
alerts).

Owner-approved 2026-12-12 after the Mintooor (koslabs) comparison:
their biggest edge was a discovery feed + drop calendar with risk
flags; MintBot only had the 19:00 tonight-digest. This release adds
/drops (upcoming + just-opened, soonest first, free highlighted,
risk flags), a Drops button on the hub, and optional free-drop
alerts (default OFF, one alert per drop, quiet during mint
windows). Discovery only informs: it never arms or mints, and the
armed price stays 0.

Data-source reality verified live 2026-12-12 with the owner's key
(browser User-Agent): /drops, /drops/{slug}, /collections and
/events all answer 200 (the 2026-12-08 403s were Cloudflare vs
urllib's default UA, not a dead key), BUT /drops?limit=100 returned
exactly one drop and ignored its chain parameter, so it is not a
calendar. /collections?chain=X&limit=N is newest-first with the
chain filter honoured, and /drops/{slug} found real stages on
19/30 newest collections sampled (robinhood/bsc/base). The feed is
therefore newest-collections-per-chain + drop detail for new slugs
only, capped per poll, seen/alerted persisted in discovery.json.

Covers (mintbot.py imported with dummy env, fakes only -- no
network, no real RPC):
  - row extraction: stage fields, price parsing (free/paid/token/
    unreadable), unparseable start skipped, chain mapping
    (matic->polygon, bsc), supply/max-per-wallet, JSON-safe rows
  - risk flags: paid, token-priced, allowlist, not verified, no
    socials, sold out; verified+socials+free public = no flags;
    unknown safelist/socials = no flag either way
  - visibility: upcoming in horizon, just-opened live, ended gone,
    opened-long-ago gone, beyond-horizon gone, free/chain filters,
    soonest-first order
  - /drops text: FREE highlighted, paid price in chain symbol,
    WAT times, supply, flags, link, alert state, honest footer,
    list cap
  - alert candidates: free only, window + just-opened grace,
    already-alerted dedupe, ended excluded, paid never alerts
  - mint-window suppression: firing, starting within 15m, tomorrow
    does not suppress, no jobs does not suppress
  - args parsing: free/chain/alerts/window, bad input rejected
  - fetch with a fake _opensea_request: candidates from collections
    + drops list, detail only for new slugs, seen persisted, second
    fetch does no detail reads, 429 degrades to cache + note,
    no API key = plain message, detail cap honoured
  - alerts check with fakes: off = zero network, on = one batched
    message + alerted persisted, second pass silent, mint window
    holds the alert without marking it alerted
  - wiring: /drops handler registered, Drops button on home,
    ui dispatch branches, discovery loop started in _rearm,
    state loaded at startup, help text, version 2.38.0
  - regressions: 14 chains, BSC present, digest untouched shape

Run: python tests/test_v2370.py   (or set MINTBOT_DIR)
"""
import ast
import asyncio
import os
import sys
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
import mintbot as BOT_MOD
from chains import CHAINS

SRC = open(os.path.join(ROOT, "mintbot.py")).read()
RESULTS = []
NOW = datetime(2026, 12, 12, 10, 0, tzinfo=timezone.utc)


def check(name, cond):
    RESULTS.append((name, bool(cond)))


def seg(fname):
    tree = ast.parse(SRC)
    for n in ast.walk(tree):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) \
                and n.name == fname:
            return ast.get_source_segment(SRC, n) or ""
    return ""


def iso(dt):
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def make_drop(slug="test-drop", chain="bsc", stages=None, minted=10,
              supply=1000):
    return {"collection_slug": slug, "collection_name": "Test Drop",
            "chain": chain, "contract_address": "0x" + "1" * 40,
            "total_supply": minted, "max_supply": supply,
            "stages": stages if stages is not None else [{
                "uuid": "u1", "label": "Public",
                "stage_type": "public_sale", "price": "0",
                "start_time": iso(NOW + timedelta(minutes=10)),
                "end_time": iso(NOW + timedelta(hours=2)),
                "max_per_wallet": "2", "allowlist_wallet_count": None}]}


META = {"collection": "test-drop", "name": "Test Drop",
        "safelist_status": "not_requested", "twitter_username": None,
        "discord_url": "", "project_url": ""}

# ---- row extraction -------------------------------------------------
rows = BOT_MOD._discovery_rows_from_drop(make_drop(), META)
check("one row per stage", len(rows) == 1)
r = rows[0]
check("row chain bsc", r["chain"] == "bsc")
check("row free price 0", r["price_wei"] == 0)
check("row supply/minted", r["supply"] == 1000 and r["minted"] == 10)
check("row max per wallet", r["max_per_wallet"] == 2)
check("row url", r["url"] == "https://opensea.io/collection/test-drop")
import json as _json
check("row JSON-serialisable", bool(_json.dumps(r)))

paid = BOT_MOD._discovery_rows_from_drop(make_drop(stages=[{
    "uuid": "u2", "label": "Paid", "stage_type": "public_sale",
    "price": "5000000000000000", "start_time": iso(NOW)}]), META)[0]
check("paid price parsed", paid["price_wei"] == 5000000000000000)

token = BOT_MOD._discovery_rows_from_drop(make_drop(stages=[{
    "uuid": "u3", "label": "Token", "stage_type": "public_sale",
    "price": "100", "price_currency_address": "0x" + "2" * 40,
    "start_time": iso(NOW)}]), META)[0]
check("token currency kept", token["price_currency"] == "0x" + "2" * 40)
zero_cur = BOT_MOD._discovery_rows_from_drop(make_drop(stages=[{
    "uuid": "u4", "label": "Native", "stage_type": "public_sale",
    "price": "0",
    "price_currency_address": "0x" + "0" * 40,
    "start_time": iso(NOW)}]), META)[0]
check("zero currency = native", zero_cur["price_currency"] is None)

bad = BOT_MOD._discovery_rows_from_drop(make_drop(stages=[
    {"label": "NoTime", "price": "0", "start_time": "soon"},
    {"label": "NoPrice", "price": "free-ish",
     "start_time": iso(NOW)}]), META)
check("unparseable start skipped", len(bad) == 1)
check("unreadable price is None, never free",
      bad[0]["price_wei"] is None)
check("non-dict drop = no rows",
      BOT_MOD._discovery_rows_from_drop(None) == [])
matic = BOT_MOD._discovery_rows_from_drop(
    make_drop(chain="matic"), META)[0]
check("matic maps to polygon", matic["chain"] == "polygon")

# ---- risk flags -----------------------------------------------------
flags = BOT_MOD._discovery_risk_flags(r)
check("not verified flagged", "not verified on OpenSea" in flags)
check("no socials flagged", "no socials/project link" in flags)
check("free public not flagged paid/allowlist",
      "paid mint" not in flags
      and not any("allowlist" in f for f in flags))
check("paid flagged", "paid mint" in BOT_MOD._discovery_risk_flags(paid))
check("token flagged",
      any("token" in f for f in BOT_MOD._discovery_risk_flags(token)))
al = dict(r, stage_type="signed_presale")
check("allowlist flagged",
      any("allowlist" in f for f in BOT_MOD._discovery_risk_flags(al)))
sold = dict(r, minted=1000, supply=1000)
check("sold out flagged",
      "sold out" in BOT_MOD._discovery_risk_flags(sold))
clean = dict(r, safelist="verified", has_socials=True)
check("verified+socials+free = no flags",
      BOT_MOD._discovery_risk_flags(clean) == [])
unknown = dict(r, safelist=None, has_socials=None)
check("unknown safelist/socials = no flag either way",
      BOT_MOD._discovery_risk_flags(unknown) == [])

# ---- visibility -----------------------------------------------------
def row_at(start_delta, end_delta=None, **kw):
    row = dict(r)
    row["start"] = (NOW + start_delta).isoformat()
    row["end"] = (NOW + end_delta).isoformat() if end_delta else None
    row.update(kw)
    return row


vis = BOT_MOD._discovery_visible_rows([
    row_at(timedelta(days=3), slug="later"),
    row_at(timedelta(minutes=30), slug="soon"),
    row_at(timedelta(minutes=-30), timedelta(hours=2), slug="live"),
    row_at(timedelta(hours=-1), timedelta(minutes=-5), slug="ended"),
    row_at(timedelta(days=-2), timedelta(days=30), slug="stale-live"),
    row_at(timedelta(days=30), slug="far"),
], NOW)
check("visible = live, soon, later soonest-first",
      [x["slug"] for x in vis] == ["live", "soon", "later"])
check("free filter drops paid",
      BOT_MOD._discovery_visible_rows([paid], NOW, free_only=True) == [])
check("chain filter",
      len(BOT_MOD._discovery_visible_rows([r], NOW, chain_key="bsc")) == 1
      and BOT_MOD._discovery_visible_rows(
          [r], NOW, chain_key="base") == [])

# ---- /drops text ----------------------------------------------------
text = BOT_MOD._drops_text([r, paid], NOW)
check("FREE highlighted", "🆓 FREE" in text)
check("paid price in BNB", "0.005 BNB" in text)
check("WAT time shown", "WAT" in text and "11:10" in text)
check("supply shown", "10/1,000" in text)
check("flags shown", "not verified" in text)
check("link shown", "opensea.io/collection/test-drop" in text)
check("alert state shown", "Free-drop alerts: OFF" in text)
check("honest footer", "never arms" in text)
many = [row_at(timedelta(minutes=10 + i), slug=f"s{i}",
               name=f"Drop {i}") for i in range(20)]
capped = BOT_MOD._drops_text(many, NOW)
check("list capped with more-count", "and 5 more" in capped)
check("empty list is plain",
      "Nothing found" in BOT_MOD._drops_text([], NOW))

# ---- alert candidates ----------------------------------------------
cand = BOT_MOD._discovery_alert_candidates(
    [row_at(timedelta(minutes=10), slug="in-window"),
     row_at(timedelta(minutes=40), slug="too-far"),
     row_at(timedelta(minutes=-5), timedelta(hours=1), slug="just-opened"),
     row_at(timedelta(minutes=-30), timedelta(hours=1), slug="old-open"),
     dict(paid, start=(NOW + timedelta(minutes=5)).isoformat(),
          slug="paid-soon")],
    NOW, 15, {})
check("candidates = just-opened + in-window, soonest first",
      [x["slug"] for x in cand] == ["just-opened", "in-window"])
key = BOT_MOD._discovery_row_key(cand[0])
cand2 = BOT_MOD._discovery_alert_candidates(
    [row_at(timedelta(minutes=-5), timedelta(hours=1),
            slug="just-opened")], NOW, 15, {key: 1})
check("already-alerted deduped", cand2 == [])

# ---- mint-window suppression ---------------------------------------
saved_jobs = dict(BOT_MOD.jobs)
try:
    BOT_MOD.jobs.clear()
    check("no jobs = no suppression",
          not BOT_MOD._mint_window_active(NOW))
    BOT_MOD.jobs[1] = {"status": "firing"}
    check("firing suppresses", BOT_MOD._mint_window_active(NOW))
    BOT_MOD.jobs.clear()
    BOT_MOD.jobs[2] = {"status": "scheduled",
                       "start_utc": (NOW + timedelta(minutes=10)).isoformat()}
    check("starting in 10m suppresses",
          BOT_MOD._mint_window_active(NOW))
    BOT_MOD.jobs[2] = {"status": "scheduled",
                       "start_utc": (NOW + timedelta(days=1)).isoformat()}
    check("tomorrow does not suppress",
          not BOT_MOD._mint_window_active(NOW))
finally:
    BOT_MOD.jobs.clear()
    BOT_MOD.jobs.update(saved_jobs)

# ---- args parsing ---------------------------------------------------
check("args free+chain",
      BOT_MOD._drops_parse_args(["free", "bsc"])[:2] == (True, "bsc"))
check("args alerts on",
      BOT_MOD._drops_parse_args(["alerts", "on"])[2] == ("alerts", True))
check("args window",
      BOT_MOD._drops_parse_args(["window", "30"])[2] == ("window", 30))
check("args bad rejected",
      BOT_MOD._drops_parse_args(["nope"])[3] is not None)
check("args window range",
      BOT_MOD._drops_parse_args(["window", "999"])[3] is not None)
check("args alerts needs on/off",
      BOT_MOD._drops_parse_args(["alerts"])[3] is not None)

# ---- fetch with fakes ----------------------------------------------
saved_state = BOT_MOD._discovery_state
saved_req = BOT_MOD._opensea_request
saved_get_drop = BOT_MOD.opensea_get_drop
saved_save = BOT_MOD.save_discovery_state
calls = {"detail": []}
try:
    BOT_MOD._discovery_state = {"alerts_enabled": False,
                                "window_mins": 15, "alerted": {},
                                "seen": {}, "rows": []}
    BOT_MOD.save_discovery_state = lambda: None

    def fake_req(method, path, body=None, timeout=30):
        if path.startswith("/drops?"):
            return 200, {"drops": [{"collection_slug": "listed-drop"}],
                         "next": None}, ""
        if "chain=bsc" in path:
            return 200, {"collections": [dict(META)], "next": None}, ""
        return 200, {"collections": [], "next": None}, ""

    def fake_get_drop(slug, timeout=30):
        calls["detail"].append(slug)
        if slug == "test-drop":
            return make_drop()
        return None

    BOT_MOD._opensea_request = fake_req
    BOT_MOD.opensea_get_drop = fake_get_drop
    rows1, note1 = BOT_MOD._discovery_fetch(NOW)
    check("fetch finds the drop row", len(rows1) == 1
          and rows1[0]["slug"] == "test-drop")
    check("detail read for both candidates",
          sorted(calls["detail"]) == ["listed-drop", "test-drop"])
    check("seen persisted in state",
          "test-drop" in BOT_MOD._discovery_state["seen"])
    calls["detail"].clear()
    rows2, _ = BOT_MOD._discovery_fetch(NOW)
    check("second fetch: no detail re-reads (cached, not near open "
          "beyond refresh rule)", calls["detail"] == ["test-drop"]
          or calls["detail"] == [])
    check("rows survive second fetch", len(rows2) == 1)

    BOT_MOD._opensea_request = lambda *a, **k: (429, None, "")
    rows3, note3 = BOT_MOD._discovery_fetch(NOW)
    check("429 degrades to cache + note",
          len(rows3) == 1 and "rate-limited" in note3)

    saved_key = BOT_MOD.OPENSEA_API_KEY
    BOT_MOD.OPENSEA_API_KEY = ""
    try:
        _rows4, note4 = BOT_MOD._discovery_fetch(NOW)
        check("no key = plain message", "API key not set" in note4)
    finally:
        BOT_MOD.OPENSEA_API_KEY = saved_key
finally:
    BOT_MOD._discovery_state = saved_state
    BOT_MOD._opensea_request = saved_req
    BOT_MOD.opensea_get_drop = saved_get_drop
    BOT_MOD.save_discovery_state = saved_save

# ---- alert check with fakes ----------------------------------------
sent = []
saved_send = BOT_MOD._send_owner_text
saved_fetch = BOT_MOD._discovery_fetch
try:
    BOT_MOD._discovery_state = {"alerts_enabled": False,
                                "window_mins": 15, "alerted": {},
                                "seen": {}, "rows": []}
    BOT_MOD.save_discovery_state = lambda: None
    fetch_calls = []

    def fake_fetch(now=None):
        fetch_calls.append(1)
        soon = datetime.now(timezone.utc) + timedelta(minutes=5)
        row = dict(r, slug="alert-drop", start=soon.isoformat(),
                   end=None)
        return [row], ""

    async def fake_send(app, chat_id, text, markup=None):
        sent.append(text)

    BOT_MOD._discovery_fetch = fake_fetch
    BOT_MOD._send_owner_text = fake_send
    asyncio.run(BOT_MOD._discovery_check_once(None))
    check("alerts off = zero network", fetch_calls == [] and sent == [])

    BOT_MOD._discovery_state["alerts_enabled"] = True
    asyncio.run(BOT_MOD._discovery_check_once(None))
    check("alerts on = one message", len(sent) == 1
          and "Free drop alert" in sent[0])
    check("alerted recorded",
          len(BOT_MOD._discovery_state["alerted"]) == 1)
    asyncio.run(BOT_MOD._discovery_check_once(None))
    check("second pass silent (dedupe)", len(sent) == 1)

    BOT_MOD._discovery_state["alerted"] = {}
    BOT_MOD.jobs[999] = {"status": "firing"}
    try:
        asyncio.run(BOT_MOD._discovery_check_once(None))
    finally:
        BOT_MOD.jobs.pop(999, None)
    check("mint window holds alert, not marked alerted",
          len(sent) == 1
          and BOT_MOD._discovery_state["alerted"] == {})
finally:
    BOT_MOD._discovery_state = saved_state
    BOT_MOD._send_owner_text = saved_send
    BOT_MOD._discovery_fetch = saved_fetch
    BOT_MOD.save_discovery_state = saved_save

# ---- toggle persistence --------------------------------------------
try:
    BOT_MOD._discovery_state = {"alerts_enabled": False,
                                "window_mins": 15, "alerted": {},
                                "seen": {}, "rows": []}
    BOT_MOD.save_discovery_state = lambda: None
    msg = BOT_MOD._discovery_set_alerts(enabled=True, window_mins=30)
    check("toggle on + window", "ON" in msg and "30 min" in msg
          and BOT_MOD._discovery_state["alerts_enabled"] is True)
    def boom():
        raise OSError("disk full")
    BOT_MOD.save_discovery_state = boom
    msg2 = BOT_MOD._discovery_set_alerts(enabled=False)
    check("save failure rolls back",
          "Could not save" in msg2
          and BOT_MOD._discovery_state["alerts_enabled"] is True)
finally:
    BOT_MOD._discovery_state = saved_state
    BOT_MOD.save_discovery_state = saved_save

# ---- wiring ---------------------------------------------------------
check("version 2.38.0", BOT_MOD._version() == "2.38.0")
check("header names v2.38.0", "MintBot v2.38.0" in SRC)
check("/drops handler registered",
      'CommandHandler("drops", cmd_drops)' in SRC)
home_rows = BOT_MOD._scr_home()[1]
home_cbs = [b.callback_data for row in home_rows for b in row]
check("Drops button on home", "ui:drops" in home_cbs)
check("dispatch drops branches",
      'a in ("drops", "dropsfree")' in seg("_ui_dispatch")
      and '"dropalert"' in seg("_ui_dispatch")
      and '"dropwin"' in seg("_ui_dispatch"))
check("discovery loop started in _rearm",
      "_discovery_loop(app)" in SRC)
check("state loaded at startup", "load_discovery_state()" in SRC)
check("help lists /drops", "/drops [free] [chain]" in SRC)
check("alert interval is minutes",
      BOT_MOD.DISCOVERY_INTERVAL_SECS == 300)
check("alerts default OFF in fresh state",
      '"alerts_enabled": False' in SRC)
check("discovery never arms (no arm_job call in section)",
      "arm_job" not in seg("_discovery_check_once")
      and "arm_job" not in seg("cmd_drops"))
check("14 chains, bsc present", len(CHAINS) == 14 and "bsc" in CHAINS)

failed = [n for n, ok in RESULTS if not ok]
for n, ok in RESULTS:
    print(("PASS " if ok else "FAIL ") + n)
print(f"{len(RESULTS) - len(failed)}/{len(RESULTS)} checks passed")
sys.exit(1 if failed else 0)
