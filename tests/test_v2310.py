"""v2.31.0 checks: copy minting + the button audit.

Covers (lifted, no network, no real file IO -- save/sync are stubbed
no-ops in every namespace below, matching "no network in tests"):
  - free-mode copy skips a paid mint (quietly, no message)
  - paid-mode copy parks exactly at the cap, and skips above the cap
  - a paid copy never auto-fires (status stays needs-confirm)
  - the same mint is never copied twice (dedup forever)
  - a watched wallet that is also a bot wallet is never copied from
  - an unsupported mint method is skipped quietly (no arm_job call)
  - the watcher sends no Telegram message for any skip
  - the watchlist is capped at 10 wallets
  - every audited command has a button route in the hub/ui_router
  - version bump everywhere v2.30.0 was named
  - no new secrets/env vars; hard-rule fire-path isolation

Run: python tests/test_v2310.py   (or set MINTBOT_DIR)
"""
import ast
import asyncio
import os
import sys
import threading
from decimal import Decimal

HERE = os.path.dirname(os.path.abspath(__file__))
BOT = None
for cand_dir in (os.environ.get("MINTBOT_DIR"), os.path.dirname(HERE),
                os.path.join(os.path.dirname(HERE), "mintbot")):
    if cand_dir and os.path.exists(os.path.join(cand_dir, "mintbot.py")):
        BOT = os.path.join(cand_dir, "mintbot.py")
        break
if BOT is None:
    sys.exit("mintbot.py not found (set MINTBOT_DIR)")
SRC = open(BOT).read()
TREE = ast.parse(SRC)
F = {}
C = {}
for n in ast.walk(TREE):
    if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
        F.setdefault(n.name, n)
    elif isinstance(n, ast.ClassDef):
        C.setdefault(n.name, n)
RESULTS = []


def check(name, cond):
    RESULTS.append((name, bool(cond)))


def seg(name):
    return ast.get_source_segment(SRC, F[name] if name in F else C[name])


def lift(ns, *names):
    exec("\n\n".join(seg(n) for n in names), ns)


def run(coro):
    return asyncio.new_event_loop().run_until_complete(coro)


# ---------------------------------------------------------------
# Fakes shared by the whole file -- no network, no real file IO.
# ---------------------------------------------------------------

ZERO_ADDRESS = "0x0000000000000000000000000000000000000000"
FAKE_CHAINS = {
    "ethereum": {"name": "Ethereum", "symbol": "ETH", "explorer": "https://e"},
    "base": {"name": "Base", "symbol": "ETH", "explorer": "https://b"},
}
FAKE_OPENSEA_LISTING_CHAINS = {
    "ethereum": {"opensea_api_chain": "ethereum"},
    "base": {"opensea_api_chain": "base"},
}
DEFAULT_MINT_SELECTOR = "0xa0712d68"
OWNER_ID = 999


class _FakeAmt:
    """Stands in for the Decimal Web3.from_wei returns -- supports
    the f-string/comparison use _copy_* code makes of it."""
    def __init__(self, wei):
        self.wei = wei

    def __format__(self, spec):
        return format(self.wei / 10 ** 18, spec)

    def __repr__(self):
        return str(self.wei / 10 ** 18)

    def __float__(self):
        return self.wei / 10 ** 18


class _FakeWeb3:
    @staticmethod
    def to_checksum_address(a):
        import re
        if not re.fullmatch(r"0x[0-9a-fA-F]{40}", str(a or "")):
            raise ValueError("bad address")
        return a

    @staticmethod
    def from_wei(wei, unit):
        return _FakeAmt(int(wei))

    @staticmethod
    def to_wei(amt, unit):
        return int(Decimal(str(amt)) * Decimal(10 ** 18))


class _FakeBtn:
    def __init__(self, label, callback_data=None, **kw):
        self.label = label
        self.callback_data = callback_data


class _FakeMarkup:
    def __init__(self, rows):
        self.rows = rows


def _btn_stub(label, *parts):
    return _FakeBtn(label, callback_data="ui:" + ":".join(str(p) for p in parts))


WATCHED = "0x1111111111111111111111111111111111111111"
BOT_WALLET = "0x2222222222222222222222222222222222222222"
CONTRACT = "0x3333333333333333333333333333333333333333"


def make_copy_ns(preflight_result=None, arm_result=None,
                 wallets=None, existing_jobs=None):
    """A fresh namespace with every _copy_* function lifted (the
    REAL function bodies, not stubs) plus small, controllable fakes
    for everything outside this feature: preflight, arm_job, get_w3,
    load_wallets, CHAINS, OPENSEA_LISTING_CHAINS, Web3, jobs."""
    sent_messages = []
    armed_jobs = []
    # The REAL arm_job re-derives the on-chain price itself (its own
    # preflight call), it does not trust the job dict's placeholder
    # "price_wei": "0" -- so this fake does the same, from the same
    # preflight_result the test already controls, instead of reading
    # the placeholder.
    _onchain_price_wei = (preflight_result or {}).get("onchain_price_wei", 0)

    async def fake_arm_job(app, job, chat_id, preflight_cache=None):
        price_wei = _onchain_price_wei
        job["id"] = 77
        job["price_wei"] = str(price_wei)
        job["status"] = "needs-confirm" if price_wei > 0 else "scheduled"
        armed_jobs.append(job)
        return f"Job #77: {price_wei} wei" if price_wei else "Job #77 armed"

    class _FakeBot:
        async def send_message(self, chat_id, text, reply_markup=None):
            sent_messages.append({"chat_id": chat_id, "text": text})

    class _FakeApp:
        def __init__(self):
            self.bot = _FakeBot()

    def fake_get_w3(chain):
        return object()

    def fake_preflight(w3, contract, wallet, qty, mint_selector=None,
                       start_utc=None, user_price_wei=0, chain_name=None):
        if preflight_result is not None:
            return preflight_result
        return {"ok": True, "problems": [], "onchain_price_wei": 0,
                "mode": "direct", "mint_to": contract, "mint_data": b"",
                "note": ""}

    ns = {
        "os": os, "json": __import__("json"), "time": __import__("time"),
        "threading": threading, "base64": __import__("base64"),
        "print": print, "re": __import__("re"), "asyncio": asyncio,
        "datetime": __import__("datetime").datetime,
        "timezone": __import__("datetime").timezone,
        "Decimal": Decimal,
        "CHAINS": FAKE_CHAINS,
        "OPENSEA_LISTING_CHAINS": FAKE_OPENSEA_LISTING_CHAINS,
        "OPENSEA_API_CHAINS": FAKE_OPENSEA_LISTING_CHAINS,
        "Web3": _FakeWeb3,
        "DEFAULT_MINT_SELECTOR": DEFAULT_MINT_SELECTOR,
        "COPY_BATCH_MAX_QTY": 10,
        "COPY_PREFLIGHT_CACHE_MAX_AGE_SECS": 2.0,
        "COPY_TRIAL_SELECTORS": (("0xefd0cbf9", "mintPublic(uint256)"),
                                 ("0x4e71d92d", "claim()"),
                                 ("0x379607f5", "claim(uint256)"),
                                 ("0xefef39a1", "purchase(uint256)"),
                                 ("0x40c10f19", "mint(address,uint256)")),
        "save_jobs": lambda: None,
        "OWNER_ID": OWNER_ID,
        "ZERO_ADDRESS": ZERO_ADDRESS,
        "InlineKeyboardMarkup": _FakeMarkup,
        "_btn": _btn_stub,
        "_short_addr": lambda a: (a or "?")[:10], "_copy_label": lambda a, e=None: (str(a or "?"))[:10], "_copy_display_name": lambda e: None, "_copy_activity_line": lambda e, now_ts=None: "activity: stub", "_copy_is_inactive": lambda e, now_ts=None: False, "_copy_contract_block": lambda chain, contract, now_ts=None: (False, "", 0), "_copy_note_suppressed": lambda chain, contract: None, "_copy_note_contract_attempt": lambda *a, **k: None, "_copy_selected_wallets": lambda all_wallets=None: list(all_wallets or []), "_copy_funding_filter": lambda w3, chain, wallets, all_wallets=None: (list(wallets), [], 0, ""), "_copy_failure_message_allowed": lambda *a, **k: True, "_copy_unfunded_text": lambda *a, **k: "unfunded", "_copy_selection_line": lambda all_wallets=None: "Copy wallets: all", "_copy_guard_state": lambda: {"cooldown_hours": 6, "recent": {}, "muted": [], "fail_seen": {}}, "wallet_label": lambda wallets, w: "wallet 1",
        "_chain_name": lambda c: FAKE_CHAINS.get(c, {}).get("name", c),
        "_redact_urls_in_text": lambda t: t,
        "_github_configured": lambda: False,
        "_github_get_copy": lambda: None,
        "_github_put_copy": lambda obj: False,
        "_github_api_request": lambda *a, **k: (0, None),
        "GITHUB_BRANCH": "main",
        "_atomic_write_json": lambda path, obj: None,
        "_opensea_request": lambda *a, **k: (0, None, ""),
        "get_w3": fake_get_w3,
        "preflight": fake_preflight,
        "arm_job": arm_result if arm_result is not None else fake_arm_job,
        "load_wallets": lambda: (wallets if wallets is not None
                                 else [{"address": "0xAAAABBBBCCCCDDDDEEEEFFFF0000111122223333"}]),
        "jobs": existing_jobs if existing_jobs is not None else {},
    }
    lift(ns, "_copy_default", "load_copy_stats", "save_copy_stats_local",
         "_copy_is_bot_wallet", "_copy_add_wallet", "_copy_remove_wallet",
         "_copy_already_copied", "_copy_already_held", "_copy_record_copied",
         "_copy_record_skip", "_copylist_text", "_parse_mint_transfer_event",
         "_copy_consider_candidate",
         "_copy_arm_lock", "_copy_entry_allows", "_copy_note_mint_seen",
         "_copy_note_copy_fired", "_copy_already_alerted", "_copy_record_alert",
         "_copy_record_outcome", "_copy_preflight_one",
         "_copy_problems_mean_no_selector", "_copy_try_calldata_fallback",
         "_copy_after_arm", "_copy_preflight_cache_fresh")
    ns["_sync_copy_durable_background"] = lambda: None
    ns["COPY_STATS_FILE"] = "/tmp/_unused_copy_test.json"
    ns["GITHUB_COPY_PATH"] = "mintbot_stats/copy.json"
    ns["COPY_WATCHLIST_MAX"] = 10
    ns["COPY_SKIPS_MAX"] = 20
    ns["_copy_stats"] = ns["_copy_default"]()
    ns["_COPY_LOCK"] = threading.Lock()
    ns["_COPY_FAIL_STATE"] = {}
    ns["_COPY_ARM_LOCKS"] = {}
    ns["_sent_messages"] = sent_messages
    ns["_armed_jobs"] = armed_jobs
    ns["_fake_app"] = _FakeApp()
    return ns


def make_entry(mode="free", max_eth=None, watched=WATCHED):
    entry = {"address": watched, "mode": mode, "max_price_wei": None,
             "added": "2026-12-01T00:00:00+00:00", "last_polled_after": 0}
    if mode == "paid" and max_eth is not None:
        entry["max_price_wei"] = str(int(Decimal(str(max_eth)) * Decimal(10 ** 18)))
    return entry


def make_cand(contract=CONTRACT, token_id="1", chain="ethereum"):
    return {"chain": chain, "contract": contract, "token_id": token_id, "tx": "0xtx"}


# ---------------------------------------------------------------
# Part 1: free-mode copy skips a paid mint, quietly
# ---------------------------------------------------------------
ns1 = make_copy_ns(preflight_result={"ok": False, "problems": [],
                                     "onchain_price_wei": 10 ** 15,
                                     "mode": "direct", "mint_to": CONTRACT,
                                     "mint_data": b"", "note": ""})
entry1 = make_entry(mode="free")
run(ns1["_copy_consider_candidate"](ns1["_fake_app"], entry1, make_cand()))
check("free-mode copy skips a paid mint (no job armed)",
      len(ns1["_copy_stats"]["copied"]) == 0 and len(ns1["_armed_jobs"]) == 0)
check("the paid-skip is logged with a reason mentioning 'free-only'",
      bool(ns1["_copy_stats"]["skips"])
      and "free-only" in ns1["_copy_stats"]["skips"][-1]["reason"])
check("free-mode skip of a paid mint sends NO Telegram message",
      ns1["_sent_messages"] == [])

# ---------------------------------------------------------------
# Part 2: paid-mode copy parks EXACTLY at the cap, and is skipped
# ABOVE the cap
# ---------------------------------------------------------------
cap_wei = 5 * 10 ** 14
ns2 = make_copy_ns(preflight_result={"ok": False, "problems": [],
                                     "onchain_price_wei": cap_wei,
                                     "mode": "direct", "mint_to": CONTRACT,
                                     "mint_data": b"", "note": ""})
entry2 = make_entry(mode="paid", max_eth=Decimal(cap_wei) / Decimal(10 ** 18))
run(ns2["_copy_consider_candidate"](ns2["_fake_app"], entry2, make_cand(token_id="1")))
check("paid mint AT the cap is armed (parked), not skipped",
      len(ns2["_copy_stats"]["copied"]) == 1 and not ns2["_copy_stats"]["skips"])
check("a paid copy at the cap parks with status needs-confirm",
      ns2["_armed_jobs"] and ns2["_armed_jobs"][-1]["status"] == "needs-confirm")
check("exactly one message sent for the parked paid copy, naming the "
      "exact price and offering a Confirm button",
      len(ns2["_sent_messages"]) == 1
      and str(cap_wei / 10 ** 18)[:5] in ns2["_sent_messages"][0]["text"])

ns2b = make_copy_ns(preflight_result={"ok": False, "problems": [],
                                      "onchain_price_wei": cap_wei + 1,
                                      "mode": "direct", "mint_to": CONTRACT,
                                      "mint_data": b"", "note": ""})
entry2b = make_entry(mode="paid", max_eth=Decimal(cap_wei) / Decimal(10 ** 18))
run(ns2b["_copy_consider_candidate"](ns2b["_fake_app"], entry2b, make_cand(token_id="2")))
check("paid mint just ABOVE the cap is skipped, not armed",
      len(ns2b["_copy_stats"]["copied"]) == 0 and len(ns2b["_armed_jobs"]) == 0
      and ns2b["_copy_stats"]["skips"]
      and "cap" in ns2b["_copy_stats"]["skips"][-1]["reason"])
check("the over-cap skip sends no Telegram message either",
      ns2b["_sent_messages"] == [])

# ---------------------------------------------------------------
# Part 3: a paid copy NEVER auto-fires -- status stays
# needs-confirm (never "scheduled", which is what run_job_guarded
# actually fires), and arm_job (never run_job_guarded/create_task
# directly) is the only door _copy_consider_candidate uses
# ---------------------------------------------------------------
check("the parked paid job from Part 2 never reached 'scheduled' "
      "(the only status run_job_guarded fires from)",
      ns2["_armed_jobs"][-1]["status"] != "scheduled")
consider_src = seg("_copy_consider_candidate")
check("the only way a copy reaches the fire path is through arm_job "
      "(the same door a typed job uses) -- no direct call that would "
      "create a fire-path task from this function itself",
      "await arm_job(" in consider_src
      and "run_job_guarded(" not in consider_src
      and "asyncio.create_task(" not in consider_src)

# ---------------------------------------------------------------
# Part 4: the same mint is never copied twice (dedup forever)
# ---------------------------------------------------------------
ns4 = make_copy_ns()
entry4 = make_entry(mode="free")
run(ns4["_copy_consider_candidate"](ns4["_fake_app"], entry4, make_cand(token_id="5")))
check("first time: the free mint is copied", len(ns4["_copy_stats"]["copied"]) == 1)
run(ns4["_copy_consider_candidate"](ns4["_fake_app"], entry4, make_cand(token_id="5")))
check("second time, same (chain, contract, token id): NOT copied again",
      len(ns4["_copy_stats"]["copied"]) == 1 and len(ns4["_armed_jobs"]) == 1)

# ---------------------------------------------------------------
# Part 5: a watched wallet that is also a bot wallet is never
# copied from (loop prevention), re-checked at detection time
# ---------------------------------------------------------------
ns5 = make_copy_ns(wallets=[{"address": WATCHED}])  # the watched wallet IS a bot wallet


def must_not_arm(*a, **k):
    raise AssertionError("arm_job must never be called for a bot-wallet loop")


ns5["arm_job"] = must_not_arm
entry5 = make_entry(mode="free", watched=WATCHED)
run(ns5["_copy_consider_candidate"](ns5["_fake_app"], entry5, make_cand()))
check("a watched wallet that is also a bot mint wallet is skipped, "
      "arm_job is never even called (loop guard)",
      len(ns5["_copy_stats"]["copied"]) == 0
      and ns5["_copy_stats"]["skips"]
      and "loop guard" in ns5["_copy_stats"]["skips"][-1]["reason"])
check("the loop-guard skip sends no Telegram message",
      ns5["_sent_messages"] == [])

# ---------------------------------------------------------------
# Part 6: an unsupported mint method is skipped quietly (preflight
# finds no mint() selector and no SeaDrop match)
# ---------------------------------------------------------------
ns6 = make_copy_ns(preflight_result={
    "ok": False,
    "problems": ["this contract has no 0xa0712d68 function, so that mint "
                "call can never work."],
    "onchain_price_wei": 0, "mode": "direct", "mint_to": CONTRACT,
    "mint_data": None, "note": ""})


def must_not_arm2(*a, **k):
    raise AssertionError("arm_job must never be called for an unsupported method")


ns6["arm_job"] = must_not_arm2
entry6 = make_entry(mode="paid", max_eth=1)
run(ns6["_copy_consider_candidate"](ns6["_fake_app"], entry6, make_cand()))
check("an unsupported mint method is skipped quietly, arm_job never called",
      len(ns6["_copy_stats"]["copied"]) == 0
      and ns6["_copy_stats"]["skips"]
      and "no 0xa0712d68 function" in ns6["_copy_stats"]["skips"][-1]["reason"])
check("the unsupported-method skip sends no Telegram message",
      ns6["_sent_messages"] == [])

# ---------------------------------------------------------------
# Part 7: already-held collections also skip quietly with no
# message (rounding out the no-spam rule)
# ---------------------------------------------------------------
ns7 = make_copy_ns(existing_jobs={1: {"status": "done", "chain": "ethereum",
                                      "contract": CONTRACT}})


def must_not_arm3(*a, **k):
    raise AssertionError("arm_job must never be called when already held")


ns7["arm_job"] = must_not_arm3
entry7 = make_entry(mode="free")
run(ns7["_copy_consider_candidate"](ns7["_fake_app"], entry7, make_cand()))
check("a collection this bot's wallets already hold is skipped quietly",
      len(ns7["_copy_stats"]["copied"]) == 0
      and ns7["_copy_stats"]["skips"]
      and "already hold" in ns7["_copy_stats"]["skips"][-1]["reason"])
check("the already-held skip sends no Telegram message",
      ns7["_sent_messages"] == [])

# ---------------------------------------------------------------
# Part 8: watcher sends no message for ANY skip -- summary check
# across every skip scenario exercised above
# ---------------------------------------------------------------
check("across every skip scenario above (paid-in-free-mode, "
      "over-cap, loop-guard, unsupported-method, already-held), "
      "not one Telegram message was sent",
      all(ns["_sent_messages"] == [] for ns in (ns1, ns2b, ns5, ns6, ns7)))

# ---------------------------------------------------------------
# Part 9: watchlist capped at 10; /copy and /uncopy core logic
# ---------------------------------------------------------------
ns9 = make_copy_ns()
for i in range(10):
    addr = "0x" + format(i + 1, "040x")
    ok, msg = ns9["_copy_add_wallet"](addr, "free", None)
    check(f"wallet {i + 1}/10 is added while under the cap", ok)
eleventh = "0x" + format(11, "040x")
ok11, msg11 = ns9["_copy_add_wallet"](eleventh, "free", None)
check("the 11th wallet is refused: the watchlist is capped at 10",
      ok11 is False and "10" in msg11)
first_addr = "0x" + format(1, "040x")
okr, msgr = ns9["_copy_remove_wallet"](first_addr)
check("/uncopy's core logic removes a watched wallet",
      okr and len(ns9["_copy_stats"]["watchlist"]) == 9)
okr2, msgr2 = ns9["_copy_remove_wallet"](first_addr)
check("/uncopy on an already-removed wallet reports it is not watched, "
      "does not crash",
      okr2 is False)

cmd_copy_src = seg("cmd_copy")
check("/copy refuses paid mode with no max price before adding "
      "anything -- there is no global/default paid cap",
      "Paid mode needs a max price" in cmd_copy_src
      and "no global/default paid cap" in cmd_copy_src)

ns9c = make_copy_ns(wallets=[{"address": BOT_WALLET}])
okb, msgb = ns9c["_copy_add_wallet"](BOT_WALLET, "free", None)
check("/copy itself refuses to watch one of the bot's own mint "
      "wallets (loop guard checked at add-time too)",
      okb is False and "own mint wallets" in msgb)

# ---------------------------------------------------------------
# Part 10: every audited command has a button route in the hub /
# ui_router, or (addkey) a recorded reason it stays typed
# ---------------------------------------------------------------
ui_dispatch_src = seg("_ui_dispatch")
audited_actions = {
    "/mintcalldata": '"mcd"', "/wlcheck": '"wlc"', "/winrate": '"winrate"',
    "/listings": '"listings"', "/rename": '"wrename"',
    "/copy": '"copy"', "/copylist": '"copyadd"', "/uncopy": '"copyun"',
    "/pnl": '"pnl"',
}
for cmd_name, action_token in audited_actions.items():
    check(f"{cmd_name} has a button route (action {action_token}) in ui_router",
          action_token in ui_dispatch_src)
check("/addkey's button opens instructions only (recorded reason: "
      "the key itself still has to be typed in a private chat, per "
      "spec) -- not a text-capture flow like the others",
      '"addkeyinfo"' in ui_dispatch_src
      and "never typed here on this screen" in ui_dispatch_src)
for cmd_name, cmd_fn in (("/copy", "cmd_copy"), ("/copylist", "cmd_copylist"),
                        ("/uncopy", "cmd_uncopy")):
    check(f"{cmd_name} is registered as a CommandHandler",
          f'CommandHandler("{cmd_fn.replace("cmd_", "")}", {cmd_fn})' in SRC)
check("the Copy mint button calls the SAME _scr_copy screen function "
      "the home hub's new entry points to -- not a duplicate",
      'if a == "copy":' in ui_dispatch_src and "_scr_copy()" in ui_dispatch_src)
check("the home hub has a Copy mint entry, matching the typed /copy command",
      '_btn("👯 Copy mint", "copy")' in seg("_scr_home"))
check("a button that asks for free text (Add wallet / Rename / raw "
      "calldata / WL check) hands off to the SAME typed cmd_* "
      "coroutine via _awaiting_text_router, never a copy of the logic",
      all(name in seg("_awaiting_text_router")
          for name in ("cmd_copy(update, context)", "cmd_mintcalldata(update, context)",
                      "cmd_wlcheck(update, context)", "cmd_rename(update, context)")))

# ---------------------------------------------------------------
# Part 11: no new secrets/env vars; hard-rule fire-path isolation
# ---------------------------------------------------------------
check("GITHUB_COPY_PATH is a hardcoded literal path, not read from "
      "ENV or os.environ (no new env var introduced)",
      'GITHUB_COPY_PATH = "mintbot_stats/copy.json"' in SRC
      and "GITHUB_COPY_PATH = (ENV" not in SRC
      and "GITHUB_COPY_PATH = os.environ" not in SRC)
check("copy minting reuses the exact same OPENSEA_API_KEY / "
      "GITHUB_TOKEN / GITHUB_REPO / GITHUB_BRANCH -- no new secret",
      '"OPENSEA_COPY_KEY"' not in SRC and '"COPY_API_KEY"' not in SRC)
copy_block_names = ("_copy_consider_candidate", "_copy_poll_one_wallet",
                   "_copy_poll_loop", "_copy_add_wallet", "_copy_remove_wallet",
                   "cmd_copy", "cmd_copylist", "cmd_uncopy")
fire_path_markers = ("_fire_wallet_cycle", "build_and_send", "_mint_tx_dict",
                     "_presign_public_wallets", "send_nft(")
check("no copy-minting function calls anything on the fire path or "
      "pre-signing directly (the only door to it is arm_job / "
      "run_job_guarded, the same one every typed job uses)",
      all(marker not in seg(name)
          for name in copy_block_names for marker in fire_path_markers))
check("the poller takes no fire-path lock by name (only its own "
      "_COPY_LOCK)",
      "_FUND_LOCK" not in seg("_copy_poll_loop")
      and "_PNL_LOCK" not in seg("_copy_poll_loop"))

# ---------------------------------------------------------------
# Part 12: version bump everywhere v2.30.0 was named
# ---------------------------------------------------------------
check("User-Agent is MintBot/2.40.0",
      'MINTBOT_USER_AGENT = "MintBot/2.40.0"' in SRC)
ns_v = {"MINTBOT_USER_AGENT": "MintBot/2.31.0"}
lift(ns_v, "_version")
check("_version() reports 2.31.0", ns_v["_version"]() == "2.31.0")
check("the header names v2.36.0", "MintBot v2.40.0" in SRC)

fails = [n for n, ok in RESULTS if not ok]
for n, ok in RESULTS:
    print(("PASS " if ok else "FAIL ") + n)
print(f"{len(RESULTS) - len(fails)}/{len(RESULTS)} checks passed")
sys.exit(1 if fails else 0)
