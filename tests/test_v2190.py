"""v2.19.0 checks: the button UI. UI functions are lifted out of
mintbot.py with ast and run against fakes (no Telegram, no RPC).
Run: python tests/test_v2190.py   (or set MINTBOT_DIR)."""
import ast, asyncio, html, json, os, re, secrets, sys, time, concurrent.futures
from datetime import datetime, timezone, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
BOT = None
for cand in (os.environ.get("MINTBOT_DIR"), os.path.dirname(HERE),
             os.path.join(os.path.dirname(HERE), "mintbot")):
    if cand and os.path.exists(os.path.join(cand, "mintbot.py")):
        BOT = os.path.join(cand, "mintbot.py")
        break
if BOT is None:
    sys.exit("mintbot.py not found (set MINTBOT_DIR)")
SRC = open(BOT).read()
TREE = ast.parse(SRC)
FDEFS = {}
for n in ast.walk(TREE):
    if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
        FDEFS.setdefault(n.name, n)


def _seg_assign(name):
    for node in TREE.body:
        if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == name for t in node.targets):
            return ast.get_source_segment(SRC, node)
    return None
RESULTS = []


def check(name, cond):
    RESULTS.append((name, bool(cond)))


class Btn:
    def __init__(self, text, callback_data=None, url=None, copy_text=None):
        self.text, self.callback_data, self.url, self.copy_text = text, callback_data, url, copy_text


class Markup:
    def __init__(self, rows):
        self.inline_keyboard = rows


class CopyText:
    def __init__(self, text):
        self.text = text


class BadRequest(Exception):
    pass


class RetryAfter(Exception):
    def __init__(self, s):
        super().__init__("flood")
        self.retry_after = s


def fmt_time(dt):
    return dt.strftime("%d %b %H:%M")


W1 = "0x3cc3B44b2C09b9a1E435C2460fEEDb70c593EfAD"
W2 = "0x" + "ab" * 20
WALLETS = [{"address": W1, "source": "primary", "alias": None, "private_key": "k1"},
           {"address": W2, "source": "generated", "alias": "spare", "private_key": "SECRET2"}]
NFT = "0x" + "11" * 20
BIG = "1" * 78
now = datetime.now(timezone.utc)
JOBS = {
    3: {"id": 3, "status": "done", "chain": "robinhood", "contract": NFT, "name": "teset <b>&",
        "wallets": [W1], "start_utc": now.isoformat(), "finished_utc": "2026-11-23T06:45:00",
        "result": f"wallet 1 (0x3cc3...EfAD): MINTED #113 tx 0x{'b1' * 32} (https://x/tx/0x{'b1' * 32})"},
    7: {"id": 7, "status": "scheduled", "chain": "robinhood", "contract": NFT, "name": "N" * 60,
        "wallets": [W1], "start_utc": (now + timedelta(hours=1)).isoformat(), "qty": 1, "price_eth": 0},
    8: {"id": 8, "status": "firing", "chain": "robinhood", "contract": NFT, "name": "hot",
        "wallets": [W1], "start_utc": now.isoformat()},
    9: {"id": 9, "status": "failed", "chain": "robinhood", "contract": NFT, "name": "lost",
        "wallets": [W1], "start_utc": now.isoformat(), "finished_utc": "2026-11-22T06:45:00",
        "result": "wallet 1 (0x3cc3...EfAD): FAILED after 3 tries. Last error: sold out"},
}
marked = {}


def fake_mark_finished(job, status, result):
    job["status"], job["result"] = status, result
    marked[job["id"]] = status


ns = {"re": re, "time": time, "json": json, "secrets": secrets, "asyncio": asyncio,
      "concurrent": concurrent, "datetime": datetime, "timezone": timezone, "timedelta": timedelta,
      "html_lib": html, "H": html.escape, "InlineKeyboardButton": Btn, "InlineKeyboardMarkup": Markup,
      "CopyTextButton": CopyText, "_BadRequest": BadRequest, "_RetryAfter": RetryAfter,
      "_NO_PREVIEW": {}, "MINTBOT_USER_AGENT": "MintBot/2.19.0", "TELEGRAM_CHUNK_CHARS": 4000,
      "CHAINS": {"robinhood": {"name": "Robinhood Chain", "symbol": "ETH",
                               "explorer": "https://robinhoodchain.blockscout.com"}},
      "jobs": JOBS, "load_wallets": lambda: [dict(w) for w in WALLETS],
      "wallet_label": lambda ws, w: f'"{w["alias"]}"' if w.get("alias") else
      f"wallet {[x['address'] for x in ws].index(w['address']) + 1}",
      "fmt_time": fmt_time, "FINISHED_STATUSES": ("done", "failed", "cancelled"),
      "_job_sort_time": lambda j: j.get("finished_utc") or j.get("start_utc") or "",
      "_redact_urls_in_text": lambda t: str(t).replace("/v2/SECRETKEY", "/v2/..."),
      "_mark_finished": fake_mark_finished, "save_jobs": lambda: None,
      "MAIN_WALLET": "0x" + "cd" * 20, "BUSY_WINDOW_SECS": 120, "ENV": {},
      "os": os, "CLOCK_ALIGN_MODE": "bounded", "LOW_BALANCE_CHAINS": ["robinhood"],
      "LOW_BALANCE_HOUR": 9, "print": lambda *a, **k: None, "_BACKGROUND_TASKS": set(),
      "Web3": type("W", (), {"from_wei": staticmethod(lambda v, u: v / 1e18)})}
NAMES = ["_grid", "_norm_label", "_short_addr", "_shorten_addrs", "_ui_clean", "_html_to_plain",
         "_version", "_ui_handle", "_ui_payload", "_cb", "_btn", "_nav", "_chain_name", "_job_when",
         "_job_title", "_scr_home", "_scr_jobs", "_scr_job", "_scr_cancel", "_do_cancel",
         "_scr_confirm", "_job_minted_tokens", "_job_tx_hashes", "_scr_hist", "_scr_hist_job",
         "_wallet_parts", "_wallet_from", "_scr_wallets", "_scr_wallet", "_scr_wkey",
         "_parse_blockscout_nfts", "_owner_of", "_holdings", "_tid_short", "_scr_hold", "_scr_hsend",
         "_hold_send", "_scr_status", "_env_set", "_scr_settings", "_ui_edit", "_is_private",
         "ui_router", "_ui_dispatch", "_fire_result_html", "_job_metrics", "_median"]
# (v2.21.2) _fire_result_html now calls _short_failure_reason for a
# failed wallet's compact line.
NAMES.append("_short_failure_reason")
ns["_SHORT_REASON_PATTERNS"] = eval(_seg_assign("_SHORT_REASON_PATTERNS").split("=", 1)[1])
exec("\n\n".join(ast.get_source_segment(SRC, FDEFS[n]) for n in NAMES), ns)
WANT = {"MENU_MINT", "MENU_JOBS", "MENU_WALLETS", "MENU_STATUS", "MENU_SETTINGS", "MENU_LABELS",
        "_MENU_NORM", "UI_CB_MAX", "UI_HANDLE_TTL_SECS", "UI_HANDLE_MAX", "UI_HOLDINGS_SHOWN",
        "UI_LIST_SHOWN", "UI_SLOW", "_UI_HANDLES", "_ADDR_RE", "WAITING_STATUSES", "_MINTED_RE",
        "HOLDINGS_EXPLORER_API", "HOLDINGS_MAX_CHECK", "HOLDINGS_HTTP_TIMEOUT",
        "_RPC_ACCEPT_RE", "_STAGES_TOTAL_RE", "_RPC_ACCEPT_W_RE", "_STAGES_W_RE"}
for a in TREE.body:
    if isinstance(a, ast.Assign) and any(isinstance(t, ast.Name) and t.id in WANT for t in a.targets):
        exec(ast.get_source_segment(SRC, a), ns)
ns["_redact_rpc_url"] = lambda u: u


def all_buttons(rows):
    for row in rows or []:
        for b in row:
            yield b


# ---- callback data never over 64 bytes, on every screen
screens = [ns["_scr_home"](), ns["_scr_jobs"](), ns["_scr_job"](7), ns["_scr_job"](8),
           ns["_scr_cancel"](7), ns["_scr_hist"](), ns["_scr_hist_job"](3), ns["_scr_hist_job"](9),
           ns["_scr_wallets"](), ns["_scr_wallet"](1, WALLETS[0]), ns["_scr_wallet"](2, WALLETS[1]),
           ns["_scr_wkey"](2, WALLETS[1]), ns["_scr_status"]("ok"), ns["_scr_settings"]()]
items = [{"chain": "robinhood", "contract": NFT, "token_id": BIG, "addr": W1, "wallet_no": 1,
          "name": "x" * 80, "source": "explorer", "jid": None}] * 30
screens.append(ns["_scr_hold"](items, ["a note"], ("all",), "all wallets"))
cbs = [b.callback_data for _, rows in screens for b in all_buttons(rows) if b.callback_data]
check("every callback_data fits 64 bytes", cbs and all(len(c.encode()) <= 64 for c in cbs))
check("no token id or contract in callback data", not any(BIG in c or NFT in c for c in cbs))
try:
    ns["_cb"]("x" * 80)
    check("oversized callback data is refused", False)
except ValueError:
    check("oversized callback data is refused", True)
check("holdings list capped, extra noted",
      sum(1 for b in all_buttons(screens[-1][1]) if (b.callback_data or "").startswith("ui:hsend")) == 24
      and "6 more" in screens[-1][0])

# ---- handles expire
tok = ns["_ui_handle"]({"a": 1})
check("handle resolves", ns["_ui_payload"](tok) == {"a": 1})
ns["_UI_HANDLES"][tok] = ({"a": 1}, time.monotonic() - 10_000)
check("expired handle returns None", ns["_ui_payload"](tok) is None)
check("stale hsend shows 'list is old'", "old" in ns["_scr_hsend"]("deadbeef")[0])

# ---- no full addresses, escaping
home_html = ns["_ui_clean"](ns["_scr_hist"]()[0])
check("HTML-escapes collection names", "teset &lt;b&gt;&amp;" in home_html and "<b>&" not in home_html)
check("wallet screens never show a full address",
      W1 not in ns["_ui_clean"](ns["_scr_wallet"](1, WALLETS[0])[0])
      and "0x3cc3…EfAD" in ns["_scr_wallets"]()[0])
check("copy address uses Telegram's copy button, address not in text",
      any(b.copy_text and b.copy_text.text == W1 for b in all_buttons(ns["_scr_wallet"](1, WALLETS[0])[1])))
check("show key only offered for generated wallets",
      not any("wkey" in (b.callback_data or "") for b in all_buttons(ns["_scr_wallet"](1, WALLETS[0])[1]))
      and any("wkey" in (b.callback_data or "") for b in all_buttons(ns["_scr_wallet"](2, WALLETS[1])[1])))
tx = "0x" + "b1" * 32
check("shortening keeps tx hashes whole",
      tx in ns["_shorten_addrs"](f"tx {tx}") and W1 not in ns["_shorten_addrs"](f"w {W1}"))
check("stale wallet suffix is refused", ns["_wallet_from"](["1", "zzzz"]) is None
      and ns["_wallet_from"](["1", W1[-4:].lower()])[1]["address"] == W1)
check("menu label without the emoji variation selector still matches",
      ns["_MENU_NORM"].get(ns["_norm_label"]("⚙ Settings")) == ns["MENU_SETTINGS"])

# ---- job actions
check("cancel refuses a firing job", "firing" in ns["_do_cancel"](8) and JOBS[8]["status"] == "firing")
check("cancel works on a scheduled job", ns["_do_cancel"](7).endswith("cancelled.") and marked.get(7) == "cancelled")
check("failed job details offer re-arm",
      any(b.callback_data == "rearm:9" for b in all_buttons(ns["_scr_hist_job"](9)[1])))
check("finished job details offer the explorer link",
      any((b.url or "").endswith("/tx/" + tx) for b in all_buttons(ns["_scr_hist_job"](3)[1])))

# ---- minted tokens + holdings
mt = ns["_job_minted_tokens"](JOBS[3])
check("old job's minted tokens parsed from its result", mt and mt[0]["addr"] == W1
      and mt[0]["token_ids"] == ["113"] and mt[0]["tx"] == tx)
bs = ns["_parse_blockscout_nfts"]({"items": [
    {"id": "5", "token": {"address_hash": NFT, "name": "A", "type": "ERC-721"}},
    {"id": "6", "token": {"address": {"hash": "0x" + "22" * 20}, "name": "B", "type": "ERC-721"}},
    {"id": "7", "token": {"address_hash": NFT, "type": "ERC-1155"}},
    {"token": {"address_hash": NFT}}]})
check("blockscout parse: both field shapes, 1155 and broken items skipped",
      [(x["token_id"], x["name"]) for x in bs] == [("5", "A"), ("6", "B")])
owners = {("113",): W1}
ns["get_w3"] = lambda c: object()
ns["eth_call"] = lambda w3, to, data: bytes(12) + bytes.fromhex(W1[2:])
ns["selector"] = lambda sig: "0x6352211e"
ns["enc_uint"] = lambda v: format(int(v), "064x")


def boom(chain, addr):
    raise OSError("HTTP 403")
ns["_blockscout_nfts"] = boom
hold_items, notes = ns["_holdings"]()
check("holdings: bot's mint still in the wallet is listed",
      [(x["token_id"], x["wallet_no"], x["source"]) for x in hold_items] == [("113", 1, "mint")])
check("holdings: explorer failure is a note, not an error", any("explorer list unavailable" in n for n in notes))
ns["_blockscout_nfts"] = lambda chain, addr: ([{"contract": NFT, "token_id": "113", "name": "dup"},
                                               {"contract": "0x" + "33" * 20, "token_id": "9", "name": "gift"}]
                                              if addr == W1 else [])
hold_items, notes = ns["_holdings"]()
check("holdings: explorer adds NFTs from elsewhere, no duplicates",
      sorted(x["token_id"] for x in hold_items) == ["113", "9"] and not notes)
ns["eth_call"] = lambda w3, to, data: bytes(12) + bytes.fromhex("cd" * 20)
ns["_blockscout_nfts"] = lambda chain, addr: []
check("holdings: an NFT sent away is not listed", ns["_holdings"]()[0] == [])
ns["_source_busy"] = lambda chain, addr: 7
ok, text, url = ns["_hold_send"]({"chain": "robinhood", "contract": NFT, "token_id": "113",
                                  "addr": W1, "wallet_no": 1, "name": "teset"})
check("NFT send refused while that wallet's job fires soon", not ok and "job #7" in text)

# ---- fire result
states = [{"wi": 1, "label": "wallet 1", "minted": True, "token_ids": [113], "tx_hash": tx,
           "autosend_note": "", "skip_reason": None},
          {"wi": 2, "label": '"spare"', "minted": False,
           # (v2.21.2) an error with no known short-reason keyword, so
           # _fire_result_html's new default (a short reason, not the
           # raw text) falls back to its own truncate-and-escape path
           # instead of silently matching a pattern like "revert" --
           # this is still the right text to prove HTML-escaping with.
           "last_error": "weird failure <oops>",
           "pending_note": "", "skip_reason": None}]
job = dict(JOBS[3], fire_metrics=[{"wallet": 1, "open_to_send_ms": 0.9, "open_to_accept_ms": 106.8,
                                   "accepted_via": "https://sequencer.mainnet.chain.robinhood.com",
                                   "pos": 1, "minted": True}],
           block_ts_minus_start=[{"wallet": 1, "delta_seconds": 0}])
# (v2.21.2) show_details=True: the facts line and the debug
# blockquote are now opt-in (the Show details button), not always
# appended, so these checks ask for them explicitly.
fh, frows = ns["_fire_result_html"](job, 3, states, ns["CHAINS"]["robinhood"], True,
                                    ["[fire-stages] total=0.9ms", "[rpc-result] <x>"],
                                    show_details=True)
check("fire result: bold headline with escaped name", fh.startswith("✅ <b>Job #3 · teset &lt;b&gt;&amp; · MINTED</b>"))
check("fire result: facts line", "send +0.9ms · accepted 107ms (sequencer) · landed +0s · pos 1" in fh)
check("fire result: debug lines in a collapsed quote, escaped",
      "<blockquote expandable>[fire-stages] total=0.9ms\n[rpc-result] &lt;x&gt;</blockquote>" in fh)
check("fire result: error text escaped (now via the short-reason fallback, same escaping)",
      "weird failure &lt;oops&gt;" in fh)
check("fire result: explorer button, no re-arm when minted",
      any((b.url or "").endswith(tx) for b in all_buttons(frows))
      and not any((b.callback_data or "").startswith("rearm") for b in all_buttons(frows)))
fh2, frows2 = ns["_fire_result_html"](JOBS[9], 9, [dict(states[1])], ns["CHAINS"]["robinhood"], False, [])
check("failed fire result offers re-arm", fh2.startswith("❌") and
      any(b.callback_data == "rearm:9" for b in all_buttons(frows2)))


# ---- edit in place
class Q:
    def __init__(self, errors):
        self.errors, self.calls = list(errors), []

    async def edit_message_text(self, text, **kw):
        self.calls.append((text, kw))
        if self.errors:
            raise self.errors.pop(0)


def run(c):
    return asyncio.run(c)


q = Q([BadRequest("Message is not modified")])
check("edit: 'not modified' is fine", run(ns["_ui_edit"](q, "<b>x</b>", [])) == "same")
q = Q([RetryAfter(1)])
check("edit: rate limit drops the edit", run(ns["_ui_edit"](q, "x", [])) == "ratelimited" and len(q.calls) == 1)
ns["asyncio"] = type("A", (), {"sleep": staticmethod(lambda s: asyncio.sleep(0)),
                               "to_thread": staticmethod(asyncio.to_thread),
                               "create_task": staticmethod(asyncio.create_task)})
q = Q([RetryAfter(1)])
check("edit: must=True waits and retries once", run(ns["_ui_edit"](q, "x", [], must=True)) == "ok" and len(q.calls) == 2)
q = Q([BadRequest("Can't parse entities: unsupported start tag")])
r = run(ns["_ui_edit"](q, "<b>a &amp; b</b>", []))
check("edit: bad HTML falls back to plain text",
      r == "plain" and q.calls[1][0] == "a & b" and "parse_mode" not in q.calls[1][1])
q = Q([])
run(ns["_ui_edit"](q, f"wallet {W1} key /v2/SECRETKEY", []))
check("edit: full addresses shortened and keyed URLs redacted",
      W1 not in q.calls[0][0] and "SECRETKEY" not in q.calls[0][0])


# ---- router: answered first, owner-gated, one tap at a time
class CQ(Q):
    def __init__(self, data):
        super().__init__([])
        self.data, self.answered = data, []

    async def answer(self, text=None):
        self.answered.append(text)


class Upd:
    def __init__(self, data, uid):
        self.callback_query = CQ(data)
        self.effective_user = type("U", (), {"id": uid})()
        self.effective_chat = type("C", (), {"id": 1, "type": "private"})()


class Ctx:
    def __init__(self):
        self.chat_data, self.user_data, self.application, self.bot = {}, {}, None, None


async def _owner(u):
    return u.effective_user.id == 42
ns["_owner_only"] = _owner
u = Upd("ui:home", 99)
run(ns["ui_router"](u, Ctx()))
check("router: stranger's tap answered but ignored", u.callback_query.answered and not u.callback_query.calls)
u = Upd("ui:home", 42)
run(ns["ui_router"](u, Ctx()))
check("router: owner's tap edits the hub", u.callback_query.calls and "MintBot v2.19.0" in u.callback_query.calls[0][0])
ctx = Ctx()
ctx.chat_data["ui_busy"] = time.monotonic()
u = Upd("ui:jobs", 42)
run(ns["ui_router"](u, ctx))
check("router: a double tap while busy is dropped", u.callback_query.answered and not u.callback_query.calls)
u = Upd("ui:nonsense", 42)
run(ns["ui_router"](u, Ctx()))
check("router: unknown button lands on Home", "older version" in u.callback_query.calls[0][0])
u = Upd("ui:hold:all", 42)
ns["_holdings"] = lambda addr=None: ([], [])
run(ns["ui_router"](u, Ctx()))
check("router: slow screens answer with a loading toast", u.callback_query.answered[0] == "Loading…")

# ---- wiring (source level)
ba = ast.get_source_segment(SRC, FDEFS["_build_app"])
# (v2.24.0) TIP_CUSTOM is a sixth text-input state (the optional
# custom-tip entry), on top of the five that existed when this
# check was first written -- same pattern, one more state.
# (v2.25.0) SELL_CUSTOM is a seventh: the optional custom auto-sell
# price entry, same pattern again, one more state on top of TIP_CUSTOM.
# (v2.32.0) PROOF is an eighth: the guided flow's new Merkle-proof
# entry (ABI auto-detect), same pattern again, one more state on
# top of SELL_CUSTOM -- disclosed in DELIVERY_v2.32.0.md as a
# deliberate, mechanical update to this exact running tally, the
# same way v2.24.0 and v2.25.0's own additions already updated it
# before this release touched anything.
check("flow text inputs ignore menu labels",
      ba.count("filters.TEXT & ~filters.COMMAND & ~MENU_FILTER") == 8)
check("menu tap mid-flow ends the flow", "MessageHandler(MENU_FILTER, menu_text)" in ba
      and "MessageHandler(MINT_FILTER, mint_menu_entry)" in ba)
check("router and /menu registered", 'CallbackQueryHandler(ui_router, pattern="^ui:")' in ba
      and 'CommandHandler("menu", cmd_menu)' in ba)
rj = ast.get_source_segment(SRC, FDEFS["run_job"])
check("fire result: HTML first, plain message as the fallback",
      "_fire_result_html(" in rj and "if not _sent_html:" in rj)
check("fire result: minted tokens saved", 'job["minted_tokens"] = _minted_tokens' in rj)
check("fund lock wait above the worst-case hold", "FUND_LOCK_WAIT_SECS = 600" in SRC)

fails = [n for n, ok in RESULTS if not ok]
for n, ok in RESULTS:
    print(("PASS " if ok else "FAIL ") + n)
print(f"{len(RESULTS) - len(fails)}/{len(RESULTS)} checks passed")
sys.exit(1 if fails else 0)
