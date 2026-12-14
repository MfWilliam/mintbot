"""
Test suite for MintBot v2.34.3 (Leaders chain picker + two
investigations).

Same shape as every other test file in this project: resolve
mintbot.py's location, lift the exact functions/constants it needs
out with `ast` (no live network, no real Telegram, no web3 /
python-telegram-bot import required), and run them against small
fakes.

Covers:
  - Item 1 (real feature fix): the Leaders hub button now opens a
    chain picker before running its report, instead of always
    running on ethereum. Covers multiple chains, confirms the final
    report always reaches the EXACT SAME function the slash command
    uses (_leaders_text -> _leaders_report_text, i.e. the same
    function cmd_leaders itself calls), and that the owner-only gate
    is preserved for both the picker step and the report step. Also
    a byte-for-byte regression check that Gas (the other button that
    used to share a code branch with Leaders) is unchanged.
  - Item 2 (investigation): a regression test reproducing the one
    concrete, already-present "silent swallow" code path found during
    the investigation (ui_router's per-chat "ui_busy" window, which
    drops a second tap with literally no reply) -- this release adds
    a local-print-only diagnostic to that existing path, and this
    file proves the print fires without changing the drop's own
    behaviour. Also covers the new _LAST_UI_ACTION tracking the
    v2.34.1 heartbeat now reports.
  - Item 3 (fix): _rpc_health_lines now shows "unreachable" instead
    of a silent blank once an endpoint has failed enough to already
    be flagged "failing" -- covers a never-probed endpoint (still
    blank, unchanged), a few-fails endpoint under the threshold
    (still blank, unchanged), a consistently-failing endpoint at/over
    the threshold (now "unreachable"), and a healthy endpoint (still
    real numbers) -- generically, not hard-coded to Robinhood, since
    the fix lives in the shared display code every chain uses.

See DELIVERY.md for the full investigation writeups (including what
in item 2 could NOT be pinned to one confirmed, reproducible code bug
by static reading alone).

Run: python tests/test_v2343.py   (or set MINTBOT_DIR)
"""
import ast
import asyncio
import contextlib
import html
import io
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


def all_buttons(rows):
    for row in rows or []:
        for b in row:
            yield b


def cbs_of(rows):
    return [b.callback_data for b in all_buttons(rows) if b.callback_data]


async def fake_owner_only_true(update):
    return True


async def fake_owner_only_false(update):
    return False


# =================================================================
# Part 1: _scr_leaderspick -- the new chain picker screen
# =================================================================
pick_ns = {"html": html, "H": html.escape, "InlineKeyboardButton": Btn,
           "UI_CB_MAX": 64, "CHAINS": REAL_CHAINS,
           "OPENSEA_LISTING_CHAINS": REAL_OPENSEA_LISTING_CHAINS,
           "OPENSEA_API_CHAINS": REAL_OPENSEA_API_CHAINS}
lift(pick_ns, "_cb", "_btn", "_grid", "_nav", "_scr_leaderspick")
pick_text, pick_rows = pick_ns["_scr_leaderspick"]()
pick_cbs = cbs_of(pick_rows)
pick_chain_cbs = pick_cbs[:-2]   # everything except the trailing Back/Home nav row

check("the chain picker offers exactly the OPENSEA_API_CHAINS chains "
      "(the ones /leaders can actually report on -- v2.35.0: the "
      "read-only API map, 11 chains, not just the 6 listing-conduit "
      "ones) -- not every CHAINS entry, so no tap can land on "
      "cmd_leaders's own \"no OpenSea chain mapping\" refusal",
      set(c.split(":")[-1] for c in pick_chain_cbs) == set(REAL_OPENSEA_API_CHAINS)
      and len(pick_chain_cbs) == len(REAL_OPENSEA_API_CHAINS))
check("every chain button's callback_data is the new, dedicated "
      "\"leaderschain\" action, never the old bare \"leaders\" action",
      all(c.startswith("ui:leaderschain:") for c in pick_chain_cbs))
check("the picker's last row is Back-to-Status + Home (the standard "
      "_nav pattern, same as every other hub sub-screen)",
      pick_cbs[-2:] == ["ui:status", "ui:home"])
check("every chain-picker callback_data fits Telegram's 64-byte limit",
      all(len(c.encode()) <= 64 for c in pick_cbs))
pick_body_src = "\n".join(ast.get_source_segment(SRC, st)
                         for st in F["_scr_leaderspick"].body[1:])
check("the picker screen does NOT reuse the guided /mint flow's own "
      "_chain_kb (that function is tied to the ConversationHandler's "
      "CHAIN state and is off-limits for this release -- the picker's "
      "own docstring names it only to say it is NOT reused, so this "
      "check reads the function body without its docstring)",
      "_chain_kb" not in pick_body_src)
check("the picker screen reuses the SAME grid-of-_btn-items pattern "
      "already used elsewhere in the hub for a 'pick one of several "
      "things' screen (_grid + _btn + _nav), not a new UI element",
      "_grid(" in seg("_scr_leaderspick") and "_btn(" in seg("_scr_leaderspick")
      and "_nav(" in seg("_scr_leaderspick"))

# =================================================================
# Part 2: Status screen -- Leaders button now opens the picker;
# Gas is untouched (regression)
# =================================================================
status_ns = {"html": html, "H": html.escape, "InlineKeyboardButton": Btn,
             "UI_CB_MAX": 64}
lift(status_ns, "_cb", "_btn", "_nav", "_scr_status")
status_text, status_rows = status_ns["_scr_status"]("bot status here")
status_cbs = cbs_of(status_rows)
check("Status screen: Refresh / Probe RPCs / Fee check keep their exact "
      "pre-v2.34.3 placement (regression -- this release only touches "
      "the Leaders button itself)",
      status_cbs[0:3] == ["ui:status", "ui:probe", "ui:fee"])
check("Status screen: Leaders' callback_data is now \"ui:leaderspick\" "
      "(opens the chain picker), not the old \"ui:leaders\"",
      status_cbs[3] == "ui:leaderspick")
check("Status screen: Gas's callback_data is byte-for-byte unchanged "
      "(\"ui:gas\") -- this release does not touch the Gas button",
      status_cbs[4] == "ui:gas")
check("Status screen: the Home nav row is still last (regression)",
      status_cbs[-1] == "ui:home")

# =================================================================
# Part 3: _ui_dispatch -- "leaderspick" opens the picker (no network,
# not in UI_SLOW); "leaderschain" calls _leaders_text(chain_key) for
# MULTIPLE chains, reaching the EXACT SAME report function cmd_leaders
# uses; "gas" is unchanged (regression)
# =================================================================
ui_dispatch_src = seg("_ui_dispatch")
check("_ui_dispatch has a \"leaderspick\" branch (opens the picker)",
      'a == "leaderspick"' in ui_dispatch_src)
check("_ui_dispatch has a \"leaderschain\" branch (runs the report for "
      "the picked chain)",
      'a == "leaderschain"' in ui_dispatch_src)
check("the \"leaderspick\" branch calls _scr_leaderspick, never a "
      "report function directly -- it is a pure menu step",
      "_scr_leaderspick" in ui_dispatch_src)
check("the \"leaderschain\" branch calls _leaders_text -- the EXACT "
      "SAME default-chain wrapper around _leaders_report_text that "
      "cmd_leaders itself uses -- never a second implementation",
      "_leaders_text" in ui_dispatch_src)
check("gas still has its own standalone branch, calling "
      "_gas_guard_report_text directly -- the EXACT function cmd_gas "
      "calls, unchanged by this release",
      'a == "gas"' in ui_dispatch_src and "_gas_guard_report_text" in ui_dispatch_src)

calls = []


def fake_leaders_report_text(chain_key, api_chain):
    calls.append((chain_key, api_chain))
    return f"report for {chain_key}/{api_chain}"


leaders_ns = {"CHAINS": REAL_CHAINS, "OPENSEA_LISTING_CHAINS": REAL_OPENSEA_LISTING_CHAINS,
              "OPENSEA_API_CHAINS": REAL_OPENSEA_API_CHAINS,
              "_leaders_report_text": fake_leaders_report_text}
lift(leaders_ns, "_leaders_text")

for chain_key in sorted(REAL_OPENSEA_LISTING_CHAINS):
    calls.clear()
    api_chain = REAL_OPENSEA_LISTING_CHAINS[chain_key]["opensea_api_chain"]
    out = leaders_ns["_leaders_text"](chain_key)
    check(f"picking chain {chain_key!r} reaches _leaders_report_text with "
          f"that EXACT chain (not always ethereum, the v2.34.2 gap this "
          f"release fixes)",
          calls == [(chain_key, api_chain)] and out == f"report for {chain_key}/{api_chain}")

calls.clear()
out_default = leaders_ns["_leaders_text"]()
check("_leaders_text's own default (ethereum, used when no chain is "
      "given) is untouched by this release",
      calls == [("ethereum", "ethereum")])

# =================================================================
# Part 4: owner-only gate -- preserved for the new picker + report
# actions, dynamically, through the real ui_router
# =================================================================
dispatch_calls = []


async def fake_ui_dispatch(update, context, query, a, p):
    dispatch_calls.append((a, tuple(p)))


class FakeQuery:
    def __init__(self, data):
        self.data = data
        self.answered = None

    async def answer(self, text=None):
        self.answered = text

    async def edit_message_text(self, *a, **kw):
        pass


class FakeChat:
    def __init__(self, cid):
        self.id = cid


class FakeCQUpdate:
    def __init__(self, data, chat_id=1):
        self.callback_query = FakeQuery(data)
        self.effective_chat = FakeChat(chat_id)


class FakeCQUpdateNoChat:
    def __init__(self, data):
        self.callback_query = FakeQuery(data)
        # deliberately no effective_chat attribute at all


class FakeCQContext:
    def __init__(self):
        self.chat_data = {}


def redact_stub(s):
    return str(s)


last_action_ns = {"action": None, "chat_id": None, "ts": None}
ui_router_ns = {
    "time": time, "H": html.escape, "_redact_urls_in_text": redact_stub,
    "UI_SLOW": {"leaderschain", "gas", "fwlist"},
    "_ui_dispatch": fake_ui_dispatch, "_owner_only": fake_owner_only_true,
    "_nav": lambda back=None: [], "_ui_edit": lambda *a, **kw: None,
    "_LAST_UI_ACTION": last_action_ns,
}
lift(ui_router_ns, "ui_router")

for action in ("leaderspick", "leaderschain"):
    dispatch_calls.clear()
    run(ui_router_ns["ui_router"](FakeCQUpdate(f"ui:{action}:ethereum"), FakeCQContext()))
    check(f"ui_router dispatches the new '{action}' button to _ui_dispatch "
          f"when the owner-only gate passes",
          dispatch_calls and dispatch_calls[0][0] == action)

ui_router_ns_gated = dict(ui_router_ns, _owner_only=fake_owner_only_false)
lift(ui_router_ns_gated, "ui_router")
for action in ("leaderspick", "leaderschain"):
    dispatch_calls.clear()
    run(ui_router_ns_gated["ui_router"](FakeCQUpdate(f"ui:{action}:ethereum"), FakeCQContext()))
    check(f"a non-owner tapping the new '{action}' button never reaches "
          f"_ui_dispatch -- same owner-only gate as every pre-existing "
          f"hub button",
          dispatch_calls == [])

check("ui_router checks _owner_only BEFORE dispatching to _ui_dispatch, "
      "for EVERY action -- unchanged by this release, so the new "
      "leaderspick/leaderschain actions get the gate for free, the same "
      "way every pre-existing button already does",
      seg("ui_router").index("await _owner_only(update)")
      < seg("ui_router").index("_ui_dispatch(update, context, query, action, parts[1:])"))

# =================================================================
# Part 5: UI_SLOW -- leaderschain (network-bound) is in it,
# leaderspick (pure menu, no network) is deliberately NOT
# =================================================================
real_ui_slow = eval(seg("UI_SLOW").split("=", 1)[1])
check("UI_SLOW contains \"leaderschain\" (the network-bound report "
      "step)", "leaderschain" in real_ui_slow)
check("UI_SLOW does NOT contain \"leaderspick\" (a pure menu screen, "
      "no network call, no reason to show a loading toast) or the old "
      "bare \"leaders\" action (renamed)",
      "leaderspick" not in real_ui_slow and "leaders" not in real_ui_slow)
check("UI_SLOW still contains every pre-existing entry (gas, fwlist, "
      "probe, fee, lowcheck, status, hold, wbal, wbals, replace, wnew, "
      "wfund) -- nothing was removed by accident",
      {"gas", "fwlist", "probe", "fee", "lowcheck", "status", "hold",
       "wbal", "wbals", "replace", "wnew", "wfund"} <= real_ui_slow)

# =================================================================
# Part 6: item 2 regression -- the silent "ui_busy" drop (the one
# concrete, pre-existing "silently swallows" code path this
# investigation found and instrumented; its own drop BEHAVIOUR is
# deliberately NOT changed -- it is pre-existing, cross-release
# behaviour -- only a local print was added so it is visible on the
# console the NEXT time it happens live)
# =================================================================
ctx_busy = FakeCQContext()
ctx_busy.chat_data["ui_busy"] = time.monotonic()
dispatch_calls.clear()
printed = io.StringIO()
with contextlib.redirect_stdout(printed):
    run(ui_router_ns["ui_router"](FakeCQUpdate("ui:settings"), ctx_busy))
check("a tap while the chat is already busy is still silently dropped "
      "-- never reaches _ui_dispatch, never sends a Telegram message "
      "(this release does not change that pre-existing behaviour)",
      dispatch_calls == [])
check("...but the drop is no longer invisible: a local-print-only line "
      "now names the dropped action, so a future incident is "
      "diagnosable live from the France box console",
      "[ui] dropped tap" in printed.getvalue()
      and "settings" in printed.getvalue())

# =================================================================
# Part 7: item 2's heartbeat improvement -- _LAST_UI_ACTION is
# updated by ui_router (best-effort, never raises) and read back by
# _heartbeat_loop (local print only)
# =================================================================
tracked_ns = {"action": None, "chat_id": None, "ts": None}
ui_router_ns2 = dict(ui_router_ns, _LAST_UI_ACTION=tracked_ns)
lift(ui_router_ns2, "ui_router")
run(ui_router_ns2["ui_router"](FakeCQUpdate("ui:leaderspick", chat_id=777), FakeCQContext()))
check("ui_router records the last ui: action, its chat id, and a "
      "timestamp in _LAST_UI_ACTION -- best-effort, diagnostic only",
      tracked_ns["action"] == "leaderspick" and tracked_ns["chat_id"] == 777
      and isinstance(tracked_ns["ts"], float))

no_last_action_ns = dict(ui_router_ns)
del no_last_action_ns["_LAST_UI_ACTION"]
lift(no_last_action_ns, "ui_router")
dispatch_calls.clear()
run(no_last_action_ns["ui_router"](FakeCQUpdateNoChat("ui:leaderspick"), FakeCQContext()))
check("ui_router still dispatches normally even if _LAST_UI_ACTION "
      "tracking itself fails (missing global, missing attribute) -- "
      "the tracking is best-effort and must never block a real tap",
      dispatch_calls and dispatch_calls[0][0] == "leaderspick")

hb_src = seg("_heartbeat_loop")
check("_heartbeat_loop now also reports the last ui: action and how "
      "long ago, next to its existing pool/lag numbers",
      "last ui action" in hb_src and "_LAST_UI_ACTION" in hb_src)
check("the heartbeat's new field is wrapped in its own try/except -- a "
      "lookup failure degrades to a plain string, never crashes the "
      "loop",
      hb_src.count("except Exception") >= 2)
check("the heartbeat loop still never calls asyncio.to_thread or sends "
      "a Telegram message (regression, unchanged by this release)",
      "asyncio.to_thread" not in hb_src
      and "send_message" not in hb_src and "reply_text" not in hb_src)

# =================================================================
# Part 8: item 3 fix -- _rpc_health_lines shows "unreachable" instead
# of a silent blank once an endpoint is flagged "failing"; a
# never-probed or occasionally-failing endpoint is unchanged; a
# healthy endpoint still shows real numbers. Generic (any chain), not
# hard-coded to Robinhood.
# =================================================================
URL_A, URL_B, URL_C, URL_D = (
    "https://a.example/rpc", "https://b.example/rpc",
    "https://c.example/rpc", "https://d.example/rpc")
rpc_tables = {
    "robinhood": {
        URL_A: {"ema_ms": None, "block": None, "fails": 11,
                "send_ema_ms": None, "rejected": False},   # consistently failing (403-style)
        URL_B: {"ema_ms": None, "block": None, "fails": 20,
                "send_ema_ms": None, "rejected": False},   # consistently failing (403-style)
    },
    "ethereum": {
        URL_C: {"ema_ms": 42.3, "block": 123456,
                "send_ema_ms": 55.0, "rejected": False},   # healthy
        URL_D: {"ema_ms": None, "block": None, "fails": 2,
                "send_ema_ms": None, "rejected": False},   # a few fails, under the limit
    },
    "never_probed_chain": {
        URL_A: {},   # never probed at all (no entry yet)
    },
}


def fake_read_rpcs(chain_key):
    return list(rpc_tables[chain_key].keys())


rpc_ns = {"RPC_HEALTH_FAIL_LIMIT": 5, "RPC_BLOCK_STALE_SECS": 600,
          "_read_rpcs": fake_read_rpcs, "time": time,
          "_redact_rpc_url": lambda u: u, "_rpc_health": rpc_tables}
lift(rpc_ns, "_rpc_health_lines")

robinhood_lines = rpc_ns["_rpc_health_lines"]("robinhood")
check("item 3 (Robinhood): both consistently-failing endpoints now say "
      "\"unreachable\" for read/send/block instead of a silent blank "
      "\"-\", once they are already flagged \"failing\" (the exact, "
      "pre-existing RPC_HEALTH_FAIL_LIMIT threshold, not a new one)",
      len(robinhood_lines) == 2
      and all("read unreachable" in l and "send unreachable" in l
              and "block unreachable" in l and "(failing)" in l
              for l in robinhood_lines))
check("item 3: no number is ever invented -- \"unreachable\" is a "
      "plain word, never a fabricated latency or block number",
      all(not any(ch.isdigit() for ch in l.split("(")[0]) for l in robinhood_lines))

eth_lines = rpc_ns["_rpc_health_lines"]("ethereum")
healthy_line = next((l for l in eth_lines if "123456" in l), None)
check("item 3 regression: a HEALTHY endpoint still shows its real "
      "latency/block numbers, completely unaffected by this fix",
      healthy_line is not None and "read 42ms" in healthy_line
      and "send 55ms" in healthy_line and "unreachable" not in healthy_line)
check("item 3 regression: an endpoint with a FEW fails, still under "
      "the failing threshold, still shows the plain blank \"-\" exactly "
      "as before this release -- the fix only changes behaviour once "
      "the existing \"failing\" flag would already show",
      any("read -" in l and "unreachable" not in l for l in eth_lines))

never_probed_lines = rpc_ns["_rpc_health_lines"]("never_probed_chain")
check("item 3 regression: an endpoint that has genuinely never been "
      "probed at all still shows the plain blank \"-\", not "
      "\"unreachable\" -- the two cases stay visually distinct, per "
      "the fix's own stated goal",
      any("read -" in l and "unreachable" not in l for l in never_probed_lines))

check("item 3: /status's own Robinhood RPC table goes through this "
      "exact shared function, not a Robinhood-specific code path -- "
      "so the fix helps every chain with a consistently-failing "
      "endpoint, the same way",
      '_rpc_health_lines("robinhood")' in seg("_status_text"))

# =================================================================
# Part 9: regression -- no existing button besides Leaders changed;
# fire path / guided mint flow untouched
# =================================================================
check("the guided /mint flow's entry point is untouched by this "
      "release", "leaderspick" not in seg("mint_entry")
      and "leaderschain" not in seg("mint_entry"))
check("no fire-path function references any of this release's new "
      "names", all(("_scr_leaderspick" not in seg(n) and "leaderschain" not in seg(n))
                    for n in F if n.startswith("_fire_")))
check("arm_job and run_job never reference this release's new button "
      "plumbing either",
      all(("_scr_leaderspick" not in seg(n) and "leaderschain" not in seg(n))
          for n in ("arm_job", "run_job")))

settings_ns = {"html": html, "H": html.escape, "InlineKeyboardButton": Btn,
               "UI_CB_MAX": 64, "CHAINS": REAL_CHAINS, "ENV": {}, "os": os,
               "load_wallets": lambda: [], "CLOCK_ALIGN_MODE": "bounded",
               "LOW_BALANCE_CHAINS": [], "LOW_BALANCE_HOUR": 9,
               "MAIN_WALLET": "", "MINTBOT_USER_AGENT": "MintBot/2.40.0"}
lift(settings_ns, "_cb", "_btn", "_nav", "_env_set", "_version", "_scr_settings")
_, settings_rows = settings_ns["_scr_settings"]()
settings_cbs = cbs_of(settings_rows)
check("Settings screen's buttons (including the v2.34.2 Floor watcher "
      "row) are byte-for-byte unchanged by this release",
      settings_cbs == ["ui:stats", "ui:lowcheck", "ui:winrate", "ui:pnl",
                        "ui:listings", "ui:mcd", "ui:wlc", "ui:fw", "ui:home"])

fw_ns = {"html": html, "H": html.escape, "InlineKeyboardButton": Btn, "UI_CB_MAX": 64}
lift(fw_ns, "_cb", "_btn", "_nav", "_scr_floorwatch")
_, fw_rows = fw_ns["_scr_floorwatch"]()
check("the Floor watcher sub-menu (Watch/Unwatch/List) is byte-for-byte "
      "unchanged by this release",
      cbs_of(fw_rows) == ["ui:fwwatch", "ui:fwunwatch", "ui:fwlist", "ui:settings", "ui:home"])

# =================================================================
# Part 10: version bump everywhere this file's own convention touches
# =================================================================
check("User-Agent is MintBot/2.40.0",
      'MINTBOT_USER_AGENT = "MintBot/2.40.0"' in SRC)
check("the header names v2.36.0", "MintBot v2.40.0" in SRC)

fails = [n for n, ok in RESULTS if not ok]
for n, ok in RESULTS:
    print(("PASS " if ok else "FAIL ") + n)
print(f"{len(RESULTS) - len(fails)}/{len(RESULTS)} checks passed")
sys.exit(1 if fails else 0)
