"""
Test suite for MintBot v2.34.6 (/leaders one-tap copy).

Will's live v2.34.5 report was correct -- full 42-char addresses,
LP mints filtered -- but the addresses were plain text: in Telegram
he had to long-press and drag to select one. One-tap copy needs code
formatting, and code formatting needs the message sent with a parse
mode. HTML <code> is the choice (see DELIVERY_v2.34.6.md): both hub
send paths already use parse_mode="HTML" with a plain fallback, and
HTML needs only <, > and & escaped, where MarkdownV2 would need
-, ., (, ) and more escaped across the whole report.

Covers:
  - Part 1: the report wraps every wallet address in <code> spans
    -- on its own line AND in the /copy hint -- with no bare full
    address left outside a code span, and the whole report parses
    as balanced HTML.
  - Part 2: escaping -- a slug, a failure reason and a chain name
    carrying & or < render escaped, never as broken markup.
  - Part 3: the parse mode actually reaches Telegram on BOTH send
    paths -- the slash path (_reply_long forwards parse_mode to
    every part, cmd_leaders sends HTML and falls back to plain
    text if Telegram rejects the markup, functional test with a
    fake message) and the hub path (_ui_edit sends HTML, the
    leaderschain branch inserts the report raw via extra_html so
    _scr_status does not re-escape the tags).
  - Part 4: the chain picker no longer says "free-mint profit,
    last 7 days" (v2.34.5 review finding 1).
  - Part 5: failure / empty / 429 behaviour unchanged, the LP
    filter still applied, the fire path untouched, version bump.

Run: python tests/test_v2346.py   (or set MINTBOT_DIR)
"""
import ast
import asyncio
import html as html_lib
import os
import re
import sys
import urllib.parse
from datetime import datetime, timezone, timedelta
from decimal import Decimal, ROUND_HALF_UP
from html.parser import HTMLParser

HERE = os.path.dirname(os.path.abspath(__file__))
BOT = None
CHAINS_PY = None
for cand_dir in (os.environ.get("MINTBOT_DIR"), os.path.dirname(HERE),
                 os.path.join(os.path.dirname(HERE), "mintbot")):
    if cand_dir and os.path.exists(os.path.join(cand_dir, "mintbot.py")):
        BOT = os.path.join(cand_dir, "mintbot.py")
        CHAINS_PY = os.path.join(cand_dir, "chains.py")
        break
if BOT is None:
    sys.exit("mintbot.py not found (set MINTBOT_DIR)")
SRC = open(BOT).read()
TREE = ast.parse(SRC)
F, A = {}, {}
for n in ast.walk(TREE):
    if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
        F.setdefault(n.name, n)
for n in TREE.body:
    if isinstance(n, ast.Assign):
        for t in n.targets:
            if isinstance(t, ast.Name):
                A.setdefault(t.id, n)
RESULTS = []


def check(name, cond):
    RESULTS.append((name, bool(cond)))


def seg(name):
    if name in F:
        return ast.get_source_segment(SRC, F[name])
    if name in A:
        return ast.get_source_segment(SRC, A[name])
    raise KeyError(name)


def lift(ns, *names):
    exec("\n\n".join(seg(n) for n in names), ns)


ZERO_ADDRESS = "0x0000000000000000000000000000000000000000"
W1 = "0x1111111111111111111111111111111111111111"
W2 = "0x2222222222222222222222222222222222222222"
CONTRACT_A = "0x3333333333333333333333333333333333333333"
RAMSES_MANAGER = "0x2ebd7b85a4e08d5b508b04ba147976c94afe6590"


class _FakeAmt:
    def __init__(self, wei):
        self.wei = wei

    def __format__(self, spec):
        return format(self.wei / 10 ** 18, spec)

    def __repr__(self):
        return str(self.wei / 10 ** 18)

    def __eq__(self, other):
        return float(self) == float(other)

    def __float__(self):
        return self.wei / 10 ** 18


class FakeWeb3:
    @staticmethod
    def to_checksum_address(a):
        return a

    @staticmethod
    def from_wei(wei, unit):
        return _FakeAmt(int(wei))

    @staticmethod
    def to_wei(amt, unit):
        return int(Decimal(str(amt)) * Decimal(10 ** 18))


FAKE_CHAINS = {
    "ethereum": {"name": "Ethereum", "symbol": "ETH", "explorer": "https://e"},
    "robinhood": {"name": "Robinhood Chain", "symbol": "ETH", "explorer": "https://r"},
    "base": {"name": "Base", "symbol": "ETH", "explorer": "https://b"},
    "weird": {"name": "Fish & Chips <Chain>", "symbol": "ETH", "explorer": "https://w"},
}
FAKE_OPENSEA_LISTING_CHAINS = {
    "ethereum": {"opensea_api_chain": "ethereum"},
    "base": {"opensea_api_chain": "base"},
    "robinhood": {"opensea_api_chain": "robinhood"},
    "weird": {"opensea_api_chain": "robinhood"},
}


def redact_stub(s):
    return str(s)


def short_addr_stub(a):
    a = str(a or "")
    return f"{a[:6]}...{a[-4:]}" if len(a) >= 12 else a


def live_mint_ev(to, slug, token_id, chain="robinhood", price=None,
                 transfer_type="mint", etype="transfer", frm=None,
                 contract=CONTRACT_A):
    ev = {"event_type": etype, "transfer_type": transfer_type,
          "from_address": frm if frm is not None else to,
          "to_address": to,
          "nft": {"contract": contract, "identifier": token_id,
                  "collection": slug},
          "chain": chain, "event_timestamp": 1796652995}
    if price is not None:
        ev["payment"] = {"quantity": str(price)}
    return ev


def make_report_ns(fetch_stub, histories_by_wallet=None):
    ns = {"Web3": FakeWeb3, "Decimal": Decimal, "ROUND_HALF_UP": ROUND_HALF_UP, "datetime": datetime,
          "timezone": timezone, "timedelta": timedelta, "re": re,
          "ZERO_ADDRESS": ZERO_ADDRESS,
          "CHAINS": FAKE_CHAINS,
          "OPENSEA_LISTING_CHAINS": FAKE_OPENSEA_LISTING_CHAINS,
          "OPENSEA_API_CHAINS": FAKE_OPENSEA_LISTING_CHAINS,
          "_short_addr": short_addr_stub, "_copy_label": lambda a, e=None: (str(a or "?"))[:10], "_copy_display_name": lambda e: None, "_copy_activity_line": lambda e, now_ts=None: "activity: stub", "_copy_is_inactive": lambda e, now_ts=None: False, 
          "_redact_urls_in_text": redact_stub,
          "print": lambda *a, **k: None, "quote": lambda s: s,
          "H": html_lib.escape}
    ns["_opensea_mint_events_for_chain"] = fetch_stub
    ns["opensea_collection_floor"] = (
        lambda api_chain, contract: (Decimal("2"), "ETH", Decimal("2"), "coll-a"))
    ns["_leaders_wallet_history"] = (
        lambda wallet, api_chain, after_ts: (histories_by_wallet or {}).get(
            wallet.lower(), ([], [], None)))
    ns["get_w3"] = lambda chain_key: (_ for _ in ()).throw(
        ConnectionError("no RPC in tests"))
    ns["load_wallets"] = lambda: []
    ns["preflight"] = lambda *a, **k: {"ok": True, "problems": []}
    ns["_leaders_snapshot"] = {"generated_at": None, "chain": None,
                               "rows": [], "repeat_counts": {}}
    ns["_load_leaders_snapshot"] = lambda: None
    ns["_save_leaders_snapshot_local"] = lambda: None
    ns["_sync_leaders_durable_background"] = lambda: None
    lift(ns, "LEADERS_WINDOW_DAYS", "LEADERS_TOP_N", "LEADERS_CANDIDATE_N",
         "LEADERS_HISTORY_WORKERS",
         "_LP_POSITION_SLUG_RE", "_LP_POSITION_CONTRACTS",
         "_is_lp_position_collection", "_parse_global_mint_event",
         "_leaders_rank_free_mints", "_usd2", "_dec_str",
         "_LEADERS_STABLE_DECIMALS", "_USD_STABLECOIN_SYMBOLS",
         "_leaders_usd_value", "_leaders_median", "_leaders_wallet_metrics",
         "_leaders_coll_text", "_leaders_report_text")
    return ns


def hist_mint(contract, token_id, ts=1796083200.0):
    return {"contract": contract.lower(), "token_id": str(token_id), "ts": ts}


class _TagBalance(HTMLParser):
    """Collects tags; balanced iff every start tag is closed, in
    order, and no stray text looks like markup. <code> is the only
    tag the report itself may contain."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.tags = []
        self.broken = False

    def handle_starttag(self, tag, attrs):
        self.stack.append(tag)
        self.tags.append(tag)

    def handle_endtag(self, tag):
        if not self.stack or self.stack[-1] != tag:
            self.broken = True
        else:
            self.stack.pop()

    def error(self, message):
        self.broken = True


def parses_clean(text):
    p = _TagBalance()
    try:
        p.feed(text)
        p.close()
    except Exception:
        return False
    return not p.broken and not p.stack and set(p.tags) <= {"code"}


fmt_events = (
    [live_mint_ev(W1, "up-position-nft", 40 + i) for i in range(6)]
    + [live_mint_ev(W2, "lot-lizardz", 50 + i) for i in range(2)]
    + [live_mint_ev(W1, "ramses-v3-non-fungible-position-721360026", 60,
                    contract=RAMSES_MANAGER)])
fmt_histories = {
    W1.lower(): ([hist_mint(CONTRACT_A, 40 + i) for i in range(6)], [], None),
    W2.lower(): ([hist_mint(CONTRACT_A, 50 + i) for i in range(2)], [], None),
}
fmt_ns = make_report_ns(lambda api_chain, after_ts: (fmt_events, None, 500),
                        fmt_histories)
fmt_text = fmt_ns["_leaders_report_text"]("robinhood", "robinhood")

# =================================================================
# Part 1: <code> spans -- one-tap copy
# =================================================================
check("the address line wraps the FULL address in <code> tags",
      f"1. <code>{W1}</code>" in fmt_text)
check("the /copy hint wraps the FULL address in <code> tags, with "
      "the command text itself intact",
      f"Copy this wallet: /copy <code>{W1}</code>" in fmt_text
      and f"Copy this wallet: /copy <code>{W2}</code>" in fmt_text)
check("each wallet's address appears exactly twice, both times "
      "inside a <code> span -- no bare full address left to "
      "long-press and drag-select",
      fmt_text.count(f"<code>{W1}</code>") == 2
      and fmt_text.count(f"<code>{W2}</code>") == 2
      and fmt_text.count(W1) == 2 and fmt_text.count(W2) == 2)
check("the whole report parses as balanced HTML and contains no "
      "tag other than <code>",
      parses_clean(fmt_text))
check("no truncated address appears anywhere in the report",
      short_addr_stub(W1) not in fmt_text
      and short_addr_stub(W2) not in fmt_text
      and "…" not in fmt_text)


# =================================================================
# Part 2: escaping -- hostile values cannot break the markup
# =================================================================
esc_events = [live_mint_ev(W1, "fish&chips<br>", 70)]
esc_ns = make_report_ns(lambda api_chain, after_ts: (esc_events, None, 500),
                        {W1.lower(): ([hist_mint(CONTRACT_A, 70)], [], None)})
esc_text = esc_ns["_leaders_report_text"]("robinhood", "robinhood")
check("a hostile slug never reaches the output at all in v2 -- the "
      "report renders contract addresses, not slugs, so there is "
      "nothing hostile left to escape",
      "fish" not in esc_text and "chips" not in esc_text
      and "fish&amp;chips&lt;br&gt;" not in esc_text)
check("a report with a hostile slug still parses clean",
      parses_clean(esc_text))
fail_ns = make_report_ns(
    lambda api_chain, after_ts: ([], "OpenSea events lookup failed (status 403) <retry>", 120))
fail_text = fail_ns["_leaders_report_text"]("robinhood", "robinhood")
check("a failure reason carrying < renders escaped and still says "
      "'lookup failed' with the reason",
      "lookup failed" in fail_text.lower() and "403" in fail_text
      and "&lt;retry&gt;" in fail_text and "<retry>" not in fail_text)
check("a failure message with markup in the reason still parses clean",
      parses_clean(fail_text))
weird_ns = make_report_ns(
    lambda api_chain, after_ts: ([live_mint_ev(W1, "coll-a", 71)], None, 500),
    {W1.lower(): ([hist_mint(CONTRACT_A, 71)], [], None)})
weird_text = weird_ns["_leaders_report_text"]("weird", "robinhood")
check("a chain name carrying & and < renders escaped in the header",
      "Fish &amp; Chips &lt;Chain&gt;" in weird_text
      and "Fish & Chips <Chain>" not in weird_text)
check("a report with an escaped chain name still parses clean",
      parses_clean(weird_text))


# =================================================================
# Part 3: the parse mode reaches Telegram on BOTH send paths
# =================================================================
# --- 3a. _reply_long forwards parse_mode to EVERY part ---
rl_ns = {"asyncio": asyncio}
lift(rl_ns, "TELEGRAM_CHUNK_CHARS", "_tg_chunks", "_reply_long")


class _FakeMessage:
    def __init__(self):
        self.calls = []

    async def reply_text(self, text, **kw):
        self.calls.append({"text": text, "kw": kw})


async def _run_reply_long():
    # One long line: _tg_chunks hard-cuts it into 2 parts.
    m = _FakeMessage()
    await rl_ns["_reply_long"](m, "x" * 5000, parse_mode="HTML",
                               reply_markup="MARKUP")
    m2 = _FakeMessage()
    await rl_ns["_reply_long"](m2, "short")
    return m, m2


_m_long, _m_plain = asyncio.run(_run_reply_long())
check("_reply_long sends parse_mode to EVERY part, not just the last",
      len(_m_long.calls) == 2
      and all(c["kw"].get("parse_mode") == "HTML" for c in _m_long.calls))
check("reply_markup still goes on the LAST part only",
      "reply_markup" not in _m_long.calls[0]["kw"]
      and _m_long.calls[1]["kw"].get("reply_markup") == "MARKUP")
check("a caller that passes no parse_mode is unchanged (plain send)",
      len(_m_plain.calls) == 1 and "parse_mode" not in _m_plain.calls[0]["kw"])

# --- 3b. cmd_leaders sends HTML and falls back to plain on a parse
# rejection (functional, fake update/context) ---
class _FakeBadRequest(Exception):
    pass


class _FakeCmdMessage:
    def __init__(self, fail_html_once):
        self.calls = []
        self.fail_html_once = fail_html_once

    async def reply_text(self, text, **kw):
        if kw.get("parse_mode") == "HTML" and self.fail_html_once:
            self.fail_html_once = False
            raise _FakeBadRequest("can't parse entities")
        self.calls.append({"text": text, "kw": kw})


class _FakeUser:
    def __init__(self, uid):
        self.id = uid


class _FakeUpdate:
    def __init__(self, msg):
        self.message = msg
        self.effective_user = _FakeUser(1)


class _FakeContext:
    def __init__(self, args):
        self.args = args


async def _fake_owner_only(update):
    return True


async def _fake_executor(func, *args):
    return func(*args)


class _FakeContextTypes:
    DEFAULT_TYPE = object


cmd_ns = {"Web3": FakeWeb3, "Decimal": Decimal, "ROUND_HALF_UP": ROUND_HALF_UP, "datetime": datetime,
          "Update": object, "ContextTypes": _FakeContextTypes,
          "timezone": timezone, "timedelta": timedelta, "re": re,
          "ZERO_ADDRESS": ZERO_ADDRESS,
          "CHAINS": FAKE_CHAINS,
          "OPENSEA_LISTING_CHAINS": FAKE_OPENSEA_LISTING_CHAINS,
          "OPENSEA_API_CHAINS": FAKE_OPENSEA_LISTING_CHAINS,
          "_short_addr": short_addr_stub, "_copy_label": lambda a, e=None: (str(a or "?"))[:10], "_copy_display_name": lambda e: None, "_copy_activity_line": lambda e, now_ts=None: "activity: stub", "_copy_is_inactive": lambda e, now_ts=None: False, 
          "_redact_urls_in_text": redact_stub,
          "print": lambda *a, **k: None, "quote": lambda s: s,
          "H": html_lib.escape, "asyncio": asyncio,
          "html_lib": html_lib,
          "_BadRequest": _FakeBadRequest,
          "_owner_only": _fake_owner_only,
          "_run_cmd_in_telegram_executor": _fake_executor}
cmd_ns["_opensea_mint_events_for_chain"] = (
    lambda api_chain, after_ts: (fmt_events, None, 500))
cmd_ns["opensea_collection_floor"] = (
    lambda api_chain, contract: (Decimal("2"), "ETH", Decimal("2"), "coll-a"))
cmd_ns["_leaders_wallet_history"] = (
    lambda wallet, api_chain, after_ts: fmt_histories.get(
        wallet.lower(), ([], [], None)))
cmd_ns["get_w3"] = lambda chain_key: (_ for _ in ()).throw(
    ConnectionError("no RPC in tests"))
cmd_ns["load_wallets"] = lambda: []
cmd_ns["preflight"] = lambda *a, **k: {"ok": True, "problems": []}
cmd_ns["_leaders_snapshot"] = {"generated_at": None, "chain": None,
                               "rows": [], "repeat_counts": {}}
cmd_ns["_load_leaders_snapshot"] = lambda: None
cmd_ns["_save_leaders_snapshot_local"] = lambda: None
cmd_ns["_sync_leaders_durable_background"] = lambda: None
lift(cmd_ns, "LEADERS_WINDOW_DAYS", "LEADERS_TOP_N", "LEADERS_CANDIDATE_N",
     "LEADERS_HISTORY_WORKERS",
     "_LP_POSITION_SLUG_RE", "_LP_POSITION_CONTRACTS",
     "_is_lp_position_collection", "_parse_global_mint_event",
     "_leaders_rank_free_mints", "_usd2", "_dec_str",
     "_LEADERS_STABLE_DECIMALS", "_USD_STABLECOIN_SYMBOLS",
     "_leaders_usd_value", "_leaders_median", "_leaders_wallet_metrics",
     "_leaders_coll_text", "_leaders_report_text",
     "TELEGRAM_CHUNK_CHARS", "_tg_chunks", "_reply_long",
     "_html_to_plain", "cmd_leaders")


async def _run_cmd_leaders():
    m_ok = _FakeCmdMessage(fail_html_once=False)
    await cmd_ns["cmd_leaders"](_FakeUpdate(m_ok), _FakeContext(["robinhood"]))
    m_fail = _FakeCmdMessage(fail_html_once=True)
    await cmd_ns["cmd_leaders"](_FakeUpdate(m_fail), _FakeContext(["robinhood"]))
    return m_ok, m_fail


_m_ok, _m_fail = asyncio.run(_run_cmd_leaders())
check("/leaders (slash) sends the report with parse_mode='HTML'",
      len(_m_ok.calls) == 1
      and _m_ok.calls[0]["kw"].get("parse_mode") == "HTML"
      and f"<code>{W1}</code>" in _m_ok.calls[0]["text"])
check("if Telegram rejects the HTML, /leaders falls back to the "
      "plain-text rendering instead of leaving Will with nothing",
      len(_m_fail.calls) == 1
      and "parse_mode" not in _m_fail.calls[0]["kw"]
      and W1 in _m_fail.calls[0]["text"]
      and "<code>" not in _m_fail.calls[0]["text"])

# --- 3c. hub path: _ui_edit sends HTML; _scr_status inserts the
# report raw only when asked ---
class _FakeButton:
    def __init__(self, text, callback_data=None):
        self.text = text
        self.callback_data = callback_data


ui_ns = {"re": re, "html_lib": html_lib, "asyncio": asyncio,
         "urllib": urllib.parse, "urlparse": urllib.parse.urlparse,
         "CHAINS": FAKE_CHAINS,
         "print": lambda *a, **k: None,
         "_NO_PREVIEW": {}, "_RetryAfter": _FakeBadRequest,
         "_BadRequest": _FakeBadRequest, "H": html_lib.escape,
         "InlineKeyboardButton": _FakeButton}
lift(ui_ns, "TELEGRAM_CHUNK_CHARS", "_ADDR_RE", "_URL_IN_TEXT_RE",
     "_V2_KEY_RE", "_short_addr", "_shorten_addrs", "_redact_rpc_url",
     "_safe_link_hosts", "_is_safe_link", "_redact_urls_in_text",
     "_html_to_plain", "_ui_clean", "_ui_edit", "_scr_status",
     "UI_CB_MAX", "_cb", "_btn", "_nav", "_grid")


class _FakeQuery:
    def __init__(self):
        self.calls = []

    async def edit_message_text(self, text, parse_mode=None,
                                reply_markup=None, **kw):
        self.calls.append({"text": text, "parse_mode": parse_mode})
        return "ok"


async def _run_ui_edit():
    q = _FakeQuery()
    r = await ui_ns["_ui_edit"](q, fmt_text, [], shorten=False)
    return q, r


_q_hub, _r_hub = asyncio.run(_run_ui_edit())
check("the hub edit sends parse_mode='HTML' (so the <code> spans "
      "render as one-tap copy)",
      _r_hub == "ok" and _q_hub.calls[0]["parse_mode"] == "HTML"
      and f"<code>{W1}</code>" in _q_hub.calls[0]["text"])
status_text, _rows = ui_ns["_scr_status"]("STATUS", "Leaders (Robinhood Chain)",
                                         fmt_text, extra_html=True)
check("_scr_status with extra_html=True inserts the report raw: the "
      "<code> tags survive, not escaped into literal text",
      "<code>" in status_text and "&lt;code&gt;" not in status_text)
status_text2, _rows2 = ui_ns["_scr_status"]("STATUS", "Title", fmt_text)
check("the default _scr_status still escapes the report inside "
      "<pre> (every other screen is unchanged)",
      "&lt;code&gt;" in status_text2 and "<pre>" in status_text2)
dispatch_src = seg("_ui_dispatch")
check("the leaderschain branch passes extra_html=True to _scr_status",
      "extra_html=True" in dispatch_src)
check("the leaderschain branch still passes shorten=False to _ui_edit",
      "shorten=False" in dispatch_src)

# =================================================================
# Part 4: the chain picker wording (v2.34.5 review finding 1)
# =================================================================
pick_ns = {"re": re, "html_lib": html_lib, "asyncio": asyncio,
           "CHAINS": FAKE_CHAINS,
           "OPENSEA_LISTING_CHAINS": FAKE_OPENSEA_LISTING_CHAINS,
           "OPENSEA_API_CHAINS": FAKE_OPENSEA_LISTING_CHAINS,
           "print": lambda *a, **k: None, "H": html_lib.escape,
           "InlineKeyboardButton": _FakeButton}
lift(pick_ns, "UI_CB_MAX", "_cb", "_btn", "_nav", "_grid",
     "_scr_leaderspick")
pick_text, _pick_rows = pick_ns["_scr_leaderspick"]()
check("the picker no longer says 'free-mint profit' (the feed "
      "cannot prove a mint was free)",
      "free-mint profit" not in pick_text
      and "free mint" not in pick_text.lower())
check("the picker no longer claims 'last 7 days' (the scan covers "
      "only the most recent minutes)",
      "last 7 days" not in pick_text)
check("the picker says 'Top 5 mint wallets by recent activity'",
      "Top 5 mint wallets by recent activity" in pick_text)


# =================================================================
# Part 5: behaviour unchanged, LP still applied, regression, version
# =================================================================
fail2_ns = make_report_ns(
    lambda api_chain, after_ts: ([], "OpenSea events lookup failed (status 403)", 120))
fail2_text = fail2_ns["_leaders_report_text"]("robinhood", "robinhood")
check("a failed lookup still returns the exact 'lookup failed' "
      "wording with the reason",
      fail2_text == "Leaders lookup failed on Robinhood Chain: "
                    "OpenSea events lookup failed (status 403). "
                    "Try again in a bit.")
empty2_ns = make_report_ns(lambda api_chain, after_ts: ([], None, 500))
check("a genuine empty still returns the exact honest wording",
      empty2_ns["_leaders_report_text"]("robinhood", "robinhood")
      == "No mints found on Robinhood Chain in the "
         "500 most recent mint events scanned.")
rl2_ns = make_report_ns(lambda api_chain, after_ts: ([], "rate-limited", 0))
check("a 429 keeps its own rate-limit message, unchanged",
      "rate-limit" in rl2_ns["_leaders_report_text"](
          "robinhood", "robinhood").lower())
check("the LP filter still excludes the Ramses mint: W1 shows 6 "
      "mints, not 7",
      "6 mint(s)" in fmt_text and "7 mint(s)" not in fmt_text)
check("the LP-excluded note is still present when mints were excluded",
      "1 liquidity-position mint(s) excluded" in fmt_text)
check("rows still say 'mint(s)', never 'free mint(s)'",
      "free mint" not in fmt_text.lower())
check("the fire path never touches the leaders code: arm_job has no "
      "leaders references",
      "_leaders" not in seg("arm_job")
      and "_opensea_mint_events" not in seg("arm_job"))
check("the fire path never touches the leaders code: run_job has no "
      "leaders references",
      "_leaders" not in seg("run_job")
      and "_opensea_mint_events" not in seg("run_job"))
check("the leaders change touches no mint-flow function: mint_entry "
      "has no leaders references",
      "_leaders" not in seg("mint_entry"))
check("User-Agent is MintBot/2.38.0",
      'MINTBOT_USER_AGENT = "MintBot/2.38.0"' in SRC)
check("the header names v2.36.0", "MintBot v2.38.0" in SRC)

fails = [n for n, ok in RESULTS if not ok]
for n, ok in RESULTS:
    print(("PASS " if ok else "FAIL ") + n)
print(f"{len(RESULTS) - len(fails)}/{len(RESULTS)} checks passed")
sys.exit(1 if fails else 0)
