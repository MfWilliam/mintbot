"""
Test suite for MintBot v2.34.2 (buttons for every command that lacks
one).

Same shape as every other test file in this project: resolve
mintbot.py's location, lift the exact functions/constants it needs
out with `ast` (no live network, no real Telegram, no web3 /
python-telegram-bot import required), and run them against small
fakes.

Covers the five commands Will's (via Malfoid) email named --
/leaders, /gas, /watchfloor, /unwatchfloor, /watchlist -- all five
confirmed by this build's own audit (not just trusted from the
email) to have had no hub button before this release. For each:
  - the new button's callback handler invokes the EXACT SAME
    underlying function its slash command calls (never a duplicate,
    never a near-copy under a different name)
  - the button respects the same owner-only gate its slash command
    has
  - the hub screen renders the button in its specified placement
Also a regression pass: every pre-existing button's callback_data,
row position, and the screens unrelated to this release are
unchanged.

Run: python tests/test_v2342.py   (or set MINTBOT_DIR)
"""
import ast
import asyncio
import html
import os
import sys
import time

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


def run(coro):
    return asyncio.new_event_loop().run_until_complete(coro)


CHAINS_SRC = open(CHAINS_PY).read()
CHAINS_NS = {}
exec(compile(CHAINS_SRC, CHAINS_PY, "exec"), CHAINS_NS)
REAL_CHAINS = CHAINS_NS["CHAINS"]
REAL_OPENSEA_LISTING_CHAINS = CHAINS_NS["OPENSEA_LISTING_CHAINS"]
REAL_OPENSEA_API_CHAINS = CHAINS_NS["OPENSEA_API_CHAINS"]


# =================================================================
# Shared fakes
# =================================================================
class Btn:
    def __init__(self, text, callback_data=None, url=None, copy_text=None):
        self.text, self.callback_data, self.url, self.copy_text = text, callback_data, url, copy_text


class Markup:
    def __init__(self, rows):
        self.inline_keyboard = rows


def all_buttons(rows):
    for row in rows or []:
        for b in row:
            yield b


def cbs_of(rows):
    return [b.callback_data for b in all_buttons(rows) if b.callback_data]


# =================================================================
# Part 0: audit confirmation -- the 5 commands the email named really
# had no button before this release is not re-provable after the
# fact (the fix is already applied to mintbot.py), but the exact
# action tokens this release wires are verified present, each tied
# to the right command below.
# =================================================================
EMAIL_COMMANDS = ("leaders", "gas", "watchfloor", "unwatchfloor", "watchlist")
check("all 5 commands the email named are real registered commands",
      all(f'CommandHandler("{n}", cmd_{n.replace("watch", "watch")})'.replace(
          f"cmd_{n.replace('watch', 'watch')}", f"cmd_{n}") in SRC
          for n in EMAIL_COMMANDS))

# =================================================================
# Part 1: static structural checks on _ui_dispatch / _awaiting_text_router
# =================================================================
ui_dispatch_src = seg("_ui_dispatch")
awaiting_src = seg("_awaiting_text_router")
ui_router_src = seg("ui_router")

check("/leaders has a button route in _ui_dispatch (action \"leaderspick\" "
      "to open the chain picker, \"leaderschain\" to run the report -- "
      "v2.34.3 split the old single \"leaders\" action into these two "
      "steps so the button could grow a chain picker; see "
      "tests/test_v2343.py for that release's own coverage)",
      '"leaderspick"' in ui_dispatch_src and '"leaderschain"' in ui_dispatch_src)
check("/gas has a button route (action \"gas\") in _ui_dispatch",
      '"gas"' in ui_dispatch_src)
check("the Floor watcher sub-menu entry (action \"fw\") is in _ui_dispatch",
      'a == "fw"' in ui_dispatch_src)
check("/watchfloor's Watch button (action \"fwwatch\") is in _ui_dispatch",
      'a == "fwwatch"' in ui_dispatch_src)
check("/unwatchfloor's Unwatch button (action \"fwunwatch\") is in _ui_dispatch",
      'a == "fwunwatch"' in ui_dispatch_src)
check("/watchlist's List button (action \"fwlist\") is in _ui_dispatch",
      'a == "fwlist"' in ui_dispatch_src)

check("the Leaders button calls _leaders_text (the same default-chain "
      "wrapper around _leaders_report_text that cmd_leaders itself calls) "
      "-- no duplicated logic",
      "_leaders_text" in ui_dispatch_src)
check("the Gas button calls _gas_guard_report_text directly -- the EXACT "
      "same function cmd_gas calls, not a duplicate",
      "_gas_guard_report_text" in ui_dispatch_src)
check("the List button calls _floorwatch_list_text directly -- the EXACT "
      "same function cmd_watchlist calls, not a duplicate",
      "_floorwatch_list_text" in ui_dispatch_src)

check("_leaders_text itself delegates to _leaders_report_text (cmd_leaders' "
      "own report function), never re-implementing /leaders' logic",
      "_leaders_report_text" in seg("_leaders_text")
      and "_opensea_mint_events_for_chain" not in seg("_leaders_text"))

check("the Watch button (fwwatch) routes the next typed message into the "
      "EXACT cmd_watchfloor coroutine via _awaiting_text_router, same "
      "mechanism as the pre-existing mcd/wlc/rename/copy_add buttons",
      'kind == "watchfloor"' in awaiting_src and "cmd_watchfloor(update, context)" in awaiting_src)
check("the Unwatch button (fwunwatch) routes into the EXACT cmd_unwatchfloor "
      "coroutine via _awaiting_text_router",
      'kind == "unwatchfloor"' in awaiting_src and "cmd_unwatchfloor(update, context)" in awaiting_src)
check("fwwatch/fwunwatch set context.args from the typed text, never a "
      "separate parse of their own (same context.args-from-text pattern "
      "mcd/wlc/rename/copy_add already use)",
      awaiting_src.count("context.args = text.split()") >= 4)

check("UI_SLOW was extended with the 3 new network-bound buttons "
      "(leaders, gas, fwlist) without removing any pre-existing entry "
      "-- v2.34.3 renamed \"leaders\" to \"leaderschain\" (see "
      "tests/test_v2343.py) when it split the Leaders button into a "
      "chain-picker step plus a report step; this check follows that "
      "rename so it keeps testing the same original intent",
      {"leaderschain", "gas", "fwlist"} <= eval(seg("UI_SLOW").split("=", 1)[1])
      and {"hold", "wbal", "wbals", "status", "probe", "fee", "lowcheck",
           "replace", "wnew", "wfund"} <= eval(seg("UI_SLOW").split("=", 1)[1]))

# =================================================================
# Part 2: owner-only gate -- same gate as every pre-existing button,
# and unchanged on the 5 commands' own slash-command bodies
# =================================================================
check("ui_router checks _owner_only BEFORE dispatching to _ui_dispatch, "
      "for EVERY action -- the gate is not action-specific, so the new "
      "leaders/gas/fw/fwwatch/fwunwatch/fwlist buttons get it for free, "
      "the same way every pre-existing button already does",
      ui_router_src.index("await _owner_only(update)")
      < ui_router_src.index("_ui_dispatch(update, context, query, action, parts[1:])"))

check("_awaiting_text_router checks _owner_only BEFORE acting on any "
      "pending state, including the new watchfloor/unwatchfloor kinds "
      "-- same gate the mcd/wlc/rename/copy_add buttons already rely on",
      awaiting_src.index("await _owner_only(update)")
      < awaiting_src.index('kind == "watchfloor"'))

def _first_real_statement(fn_node):
    """The function's first statement, skipping a leading docstring."""
    body = fn_node.body
    if body and isinstance(body[0], ast.Expr) and isinstance(
            getattr(body[0], "value", None), ast.Constant):
        body = body[1:]
    return body[0] if body else None


for cmd_name in EMAIL_COMMANDS:
    first_stmt = _first_real_statement(F[f"cmd_{cmd_name}"])
    first_stmt_src = ast.get_source_segment(SRC, first_stmt) if first_stmt is not None else ""
    check(f"cmd_{cmd_name}'s own owner-only gate is unchanged (still the "
          f"very first statement in the function body, still `if not "
          f"await _owner_only(update): return`)",
          first_stmt_src.startswith("if not await _owner_only(update):"))

# =================================================================
# Part 3: hub screens render the new buttons in their specified
# placement -- dynamic, against real _btn/_nav/_grid and real CHAINS
# =================================================================
status_ns = {"html": html, "H": html.escape, "InlineKeyboardButton": Btn,
             "UI_CB_MAX": 64}
lift(status_ns, "_cb", "_btn", "_nav", "_scr_status")
status_text, status_rows = status_ns["_scr_status"]("bot status here")
status_cbs = cbs_of(status_rows)
check("Status screen: Refresh is still row 1 (regression: unchanged "
      "placement)", status_cbs[0] == "ui:status")
check("Status screen: Probe RPCs / Fee check are still row 2, in that "
      "order (regression: unchanged placement)",
      status_cbs[1:3] == ["ui:probe", "ui:fee"])
check("Status screen: Leaders / Gas are the NEW row 3, right after "
      "Probe RPCs / Fee check, per the email's placement instruction "
      "-- Leaders' own callback_data is \"ui:leaderspick\" as of "
      "v2.34.3 (it now opens a chain picker instead of running the "
      "report directly; see tests/test_v2343.py), Gas is unchanged",
      status_cbs[3:5] == ["ui:leaderspick", "ui:gas"])
check("Status screen: the Home nav row is still last (regression: "
      "unchanged placement)", status_cbs[-1] == "ui:home")
check("every Status screen callback_data still fits Telegram's 64-byte "
      "limit", all(len(c.encode()) <= 64 for c in status_cbs))

settings_ns = {"html": html, "H": html.escape, "InlineKeyboardButton": Btn,
               "UI_CB_MAX": 64, "CHAINS": REAL_CHAINS, "ENV": {}, "os": os,
               "load_wallets": lambda: [], "CLOCK_ALIGN_MODE": "bounded",
               "LOW_BALANCE_CHAINS": [], "LOW_BALANCE_HOUR": 9,
               "MAIN_WALLET": "", "MINTBOT_USER_AGENT": "MintBot/2.37.0"}
lift(settings_ns, "_cb", "_btn", "_nav", "_env_set", "_version", "_scr_settings")
settings_text, settings_rows = settings_ns["_scr_settings"]()
settings_cbs = cbs_of(settings_rows)
check("Settings screen: Stats / Balance check still row 1 (regression: "
      "unchanged placement)", settings_cbs[0:2] == ["ui:stats", "ui:lowcheck"])
check("Settings screen: Winrate / PnL still row 2 (regression: unchanged "
      "placement)", settings_cbs[2:4] == ["ui:winrate", "ui:pnl"])
check("Settings screen: Listings still row 3 (regression: unchanged "
      "placement)", settings_cbs[4] == "ui:listings")
check("Settings screen: Raw calldata mint / WL check still row 4 "
      "(regression: unchanged placement)",
      settings_cbs[5:7] == ["ui:mcd", "ui:wlc"])
check("Settings screen: Floor watcher is the NEW row 5, placed after "
      "every pre-existing tool row and before Home nav",
      settings_cbs[7] == "ui:fw")
check("Settings screen: the Home nav row is still last (regression: "
      "unchanged placement)", settings_cbs[-1] == "ui:home")
check("every Settings screen callback_data still fits Telegram's "
      "64-byte limit", all(len(c.encode()) <= 64 for c in settings_cbs))

fw_ns = {"html": html, "H": html.escape, "InlineKeyboardButton": Btn,
         "UI_CB_MAX": 64}
lift(fw_ns, "_cb", "_btn", "_nav", "_scr_floorwatch")
fw_text, fw_rows = fw_ns["_scr_floorwatch"]()
fw_cbs = cbs_of(fw_rows)
check("Floor watcher screen offers Watch and Unwatch in row 1",
      fw_cbs[0:2] == ["ui:fwwatch", "ui:fwunwatch"])
check("Floor watcher screen offers List watches in row 2",
      fw_cbs[2] == "ui:fwlist")
check("Floor watcher screen's Back goes to Settings (where its entry "
      "button lives) and Home is still offered",
      fw_cbs[3:5] == ["ui:settings", "ui:home"])
check("the Floor watcher screen with a report attached (List watches' "
      "result) still carries the same 3 action buttons -- the report "
      "is additive text, not a different screen",
      cbs_of(fw_ns["_scr_floorwatch"]("Watchlist", "some report text")[1])
      == fw_cbs)
check("every Floor watcher screen callback_data fits Telegram's 64-byte "
      "limit", all(len(c.encode()) <= 64 for c in fw_cbs))

# =================================================================
# Part 4: _leaders_text -- the Leaders button's thin default-chain
# wrapper, same house style as the pre-existing _probe_text/_fee_text
# =================================================================
calls = []


def fake_leaders_report_text(chain_key, api_chain):
    calls.append((chain_key, api_chain))
    return f"report for {chain_key}/{api_chain}"


leaders_ns = {"CHAINS": REAL_CHAINS, "OPENSEA_LISTING_CHAINS": REAL_OPENSEA_LISTING_CHAINS,
              "OPENSEA_API_CHAINS": REAL_OPENSEA_API_CHAINS,
              "_leaders_report_text": fake_leaders_report_text}
lift(leaders_ns, "_leaders_text")

out = leaders_ns["_leaders_text"]()
check("_leaders_text defaults to chain ethereum when called with no "
      "argument -- EXACTLY the same default cmd_leaders itself uses "
      "when /leaders is sent with no args",
      calls and calls[-1] == ("ethereum", "ethereum") and out == "report for ethereum/ethereum")

calls.clear()
out2 = leaders_ns["_leaders_text"]("base")
check("_leaders_text passes a different chain through to "
      "_leaders_report_text unchanged",
      calls and calls[-1] == ("base", "base") and out2 == "report for base/base")

calls.clear()
out3 = leaders_ns["_leaders_text"]("not-a-real-chain")
check("_leaders_text rejects an unknown chain with a plain message, "
      "never calling _leaders_report_text on bad input",
      not calls and "Unknown chain" in out3)

calls.clear()
no_osea_ns = {"CHAINS": dict(REAL_CHAINS, nochainmap={"name": "No OpenSea Chain"}),
              "OPENSEA_LISTING_CHAINS": REAL_OPENSEA_LISTING_CHAINS,
              "OPENSEA_API_CHAINS": REAL_OPENSEA_API_CHAINS,
              "_leaders_report_text": fake_leaders_report_text}
lift(no_osea_ns, "_leaders_text")
out4 = no_osea_ns["_leaders_text"]("nochainmap")
check("_leaders_text refuses a chain with no OpenSea mapping (same "
      "refusal cmd_leaders itself does) without calling the report "
      "function on an unmapped chain",
      not calls and "No OpenSea chain mapping" in out4)

# =================================================================
# Part 5: _awaiting_text_router -- Watch/Unwatch delegate to the exact
# cmd_watchfloor/cmd_unwatchfloor coroutines, respecting the same
# owner-only gate, never a duplicate parse
# =================================================================
wf_calls, uwf_calls = [], []


async def fake_owner_only_true(update):
    return True


async def fake_owner_only_false(update):
    return False


async def fake_cmd_watchfloor(update, context):
    wf_calls.append(list(context.args))


async def fake_cmd_unwatchfloor(update, context):
    uwf_calls.append(list(context.args))


async def fake_cmd_mintcalldata(update, context):
    pass


async def fake_cmd_wlcheck(update, context):
    pass


async def fake_cmd_copy(update, context):
    pass


async def fake_cmd_rename(update, context):
    pass


class FakeMessage:
    def __init__(self, text):
        self.text = text
        self.replies = []

    async def reply_text(self, text, **kw):
        self.replies.append(text)


class FakeUpdate:
    def __init__(self, text):
        self.message = FakeMessage(text)


class FakeContext:
    def __init__(self, awaiting):
        self.user_data = {"awaiting": awaiting}
        self.args = None


router_ns = {
    "cmd_copy": fake_cmd_copy, "cmd_mintcalldata": fake_cmd_mintcalldata,
    "cmd_wlcheck": fake_cmd_wlcheck, "cmd_watchfloor": fake_cmd_watchfloor,
    "cmd_unwatchfloor": fake_cmd_unwatchfloor, "cmd_rename": fake_cmd_rename,
    "_owner_only": fake_owner_only_true,
}
lift(router_ns, "_awaiting_text_router")

upd = FakeUpdate("0xCONTRACT0000000000000000000000000000001 0.5 ethereum")
ctx = FakeContext(("watchfloor", None))
run(router_ns["_awaiting_text_router"](upd, ctx))
check("the Watch button's typed reply reaches cmd_watchfloor EXACTLY "
      "once, with context.args built from the typed text -- never a "
      "second implementation of /watchfloor's own parsing",
      len(wf_calls) == 1
      and wf_calls[0] == ["0xCONTRACT0000000000000000000000000000001", "0.5", "ethereum"]
      and not uwf_calls)

wf_calls.clear()
upd2 = FakeUpdate("0xCONTRACT0000000000000000000000000000001 base")
ctx2 = FakeContext(("unwatchfloor", None))
run(router_ns["_awaiting_text_router"](upd2, ctx2))
check("the Unwatch button's typed reply reaches cmd_unwatchfloor "
      "EXACTLY once, with context.args built from the typed text, and "
      "never touches cmd_watchfloor",
      len(uwf_calls) == 1
      and uwf_calls[0] == ["0xCONTRACT0000000000000000000000000000001", "base"]
      and not wf_calls)

# -- owner-only gate, dynamically: a non-owner's typed reply never
# reaches cmd_watchfloor/cmd_unwatchfloor, even with "awaiting" set --
uwf_calls.clear()
router_ns_gated = dict(router_ns, _owner_only=fake_owner_only_false)
lift(router_ns_gated, "_awaiting_text_router")
upd3 = FakeUpdate("0xCONTRACT0000000000000000000000000000001 0.5")
ctx3 = FakeContext(("watchfloor", None))
run(router_ns_gated["_awaiting_text_router"](upd3, ctx3))
check("a non-owner's reply to the Watch button's prompt is silently "
      "dropped -- never reaches cmd_watchfloor, same owner-only gate "
      "every other awaiting-text button already has",
      not wf_calls and not uwf_calls)

# =================================================================
# Part 6: ui_router -- the owner-only gate dynamically, for the new
# leaders/gas/fw actions specifically (not just by source inspection)
# =================================================================
dispatch_calls = []


async def fake_ui_dispatch(update, context, query, a, p):
    dispatch_calls.append(a)


class FakeQuery:
    def __init__(self, data):
        self.data = data
        self.edits = []

    async def answer(self, text=None):
        pass

    async def edit_message_text(self, *a, **kw):
        self.edits.append((a, kw))


class FakeCQUpdate:
    def __init__(self, data):
        self.callback_query = FakeQuery(data)


class FakeCQContext:
    def __init__(self):
        self.chat_data = {}


def redact_stub(s):
    return str(s)


ui_router_ns = {
    "time": time, "H": html.escape, "_redact_urls_in_text": redact_stub,
    "UI_SLOW": {"leaders", "gas", "fwlist"},
    "_ui_dispatch": fake_ui_dispatch, "_owner_only": fake_owner_only_true,
    "_nav": lambda back=None: [], "_ui_edit": lambda *a, **kw: None,
}
lift(ui_router_ns, "ui_router")
for action in ("leaders", "gas", "fw", "fwwatch", "fwunwatch", "fwlist"):
    dispatch_calls.clear()
    run(ui_router_ns["ui_router"](FakeCQUpdate(f"ui:{action}"), FakeCQContext()))
    check(f"ui_router dispatches the new '{action}' button to _ui_dispatch "
          f"when the owner-only gate passes",
          dispatch_calls == [action])

ui_router_ns_gated = dict(ui_router_ns, _owner_only=fake_owner_only_false)
lift(ui_router_ns_gated, "ui_router")
for action in ("leaders", "gas", "fw", "fwwatch", "fwunwatch", "fwlist"):
    dispatch_calls.clear()
    run(ui_router_ns_gated["ui_router"](FakeCQUpdate(f"ui:{action}"), FakeCQContext()))
    check(f"a non-owner tapping the new '{action}' button never reaches "
          f"_ui_dispatch -- same owner-only gate as every pre-existing "
          f"hub button",
          dispatch_calls == [])

# =================================================================
# Part 7: regression -- no existing button's behaviour/placement
# changed; the fire path / guided mint flow is untouched
# =================================================================
check("the Home screen's own 7 buttons (New mint, Jobs, History, "
      "Wallets, Status, Settings, Copy mint) are unchanged -- this "
      "release never touches _scr_home",
      '_btn("\U0001f4cb Jobs", "jobs")' in seg("_scr_home")
      and '_btn("\U0001f465\u200d\U0001f4c3 Copy mint", "copy")' not in seg("_scr_home")  # sanity: wrong label never crept in
      and '_btn("\U0001F46F Copy mint", "copy")' in seg("_scr_home"))
check("the guided /mint flow's entry point is untouched by this release",
      "leaders" not in seg("mint_entry") and "fwwatch" not in seg("mint_entry"))
check("no fire-path function references any of this release's new "
      "names -- _fire_* functions never call _leaders_text, "
      "_gas_guard_report_text, _floorwatch_list_text, cmd_watchfloor "
      "or cmd_unwatchfloor",
      all(("_leaders_text" not in seg(n) and "fwwatch" not in seg(n)
           and "fwunwatch" not in seg(n) and "fwlist" not in seg(n))
          for n in F if n.startswith("_fire_")))
check("arm_job and run_job never reference any of this release's new "
      "button plumbing either",
      all(("_leaders_text" not in seg(n) and "cmd_watchfloor" not in seg(n)
           and "cmd_unwatchfloor" not in seg(n))
          for n in ("arm_job", "run_job")))

# =================================================================
# Part 8: version bump everywhere this file's own convention touches
# =================================================================
check("User-Agent is MintBot/2.37.0",
      'MINTBOT_USER_AGENT = "MintBot/2.37.0"' in SRC)
check("the header names v2.36.0", "MintBot v2.37.0" in SRC)

fails = [n for n, ok in RESULTS if not ok]
for n, ok in RESULTS:
    print(("PASS " if ok else "FAIL ") + n)
print(f"{len(RESULTS) - len(fails)}/{len(RESULTS)} checks passed")
sys.exit(1 if fails else 0)
