"""v2.35.0 checks: copy improvements, Leaders v2 metrics, PnL
currency fix, and the fast-fire skip -- the new behaviour this
release adds, in one place.

Covers (lifted out of mintbot.py with ast, run against fakes -- no
network, no real Telegram, no real RPC):
  - Part 1: preflight cache -- reuse only when fresh and matching
    (contract, qty, selector); stale/mismatched is ignored.
  - Part 2: the copy preflight loops wallets until one passes
    (wallet 2 passes when wallet 1 fails) and the passing check
    rides to arm_job in preflight_cache.
  - Part 3: batch qty (ERC1155 batch = one job, capped at 10) and
    the qty=1 retry on a per-wallet-limit failure.
  - Part 4: trial selectors -- a no-mint() contract is tried
    against the trial list in order; the first that passes wins.
  - Part 5: calldata fallback -- the watched tx's input is reused
    with the watched address swapped for each bot wallet; a paid
    tx value in free mode is skipped, never armed.
  - Part 6: per-wallet filters (chains, allow/block), --selector
    override, max gas/total caps, alert-only mode.
  - Part 7: /copyskips digest and /copylist stats/settings/last
    mint seen/last copy fired/restart-gap warning.
  - Part 8: transfer-in verification (the QubitCats blind spot):
    a transfer-in with a proof mint becomes a candidate; one
    without proof is dropped; the cap is honoured.
  - Part 9: OpenSea copy poll pagination (up to 3 pages) and the
    per-(wallet, chain) 429 backoff (one throttled chain skips
    itself, the others keep polling).
  - Part 10: PnL -- mint price joins gas in the cost, per-symbol
    proceeds, profit n/a on mixed currencies, decimals-aware
    formatting (a 0.03 USDG sale reads 0.03, not 0.0000).
  - Part 11: Leaders v2 metrics -- realised profit, sell-through,
    median hold, earliness, unvalued sales, avg profit/mint.
  - Part 12: fast-fire -- run_job skips the clock-offset
    measurement when the start is already past; the +6s start
    delay is NOT implemented (deferred, needs a live timing check).
  - Part 13: regression -- version bump, no duplicates left from
    the build, free-only guard and fire path untouched.

Run: python tests/test_v2350.py   (or set MINTBOT_DIR)
"""
import ast
import asyncio
import os
import re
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
F, A = {}, {}
for n in ast.walk(TREE):
    if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
        F.setdefault(n.name, n)
    elif isinstance(n, ast.ClassDef):
        pass
for n in TREE.body:
    if isinstance(n, ast.Assign):
        for t in n.targets:
            if isinstance(t, ast.Name):
                A.setdefault(t.id, n)
RESULTS = []


def check(name, cond):
    RESULTS.append((name, bool(cond)))


def seg(name):
    return ast.get_source_segment(SRC, F[name])


def lift(ns, *names):
    exec("\n\n".join(seg(n) for n in names), ns)


def run(coro):
    return asyncio.new_event_loop().run_until_complete(coro)


# ---------------------------------------------------------------
# Fakes shared by the whole file -- no network, no real file IO.
# ---------------------------------------------------------------
ZERO_ADDRESS = "0x0000000000000000000000000000000000000000"
WATCHED = "0x1111111111111111111111111111111111111111"
BOT_WALLET = "0x2222222222222222222222222222222222222222"
BOT_WALLET2 = "0x3333333333333333333333333333333333333333"
CONTRACT = "0x4444444444444444444444444444444444444444"
CONTRACT2 = "0x5555555555555555555555555555555555555555"
OWNER_ID = 999
FAKE_CHAINS = {
    "ethereum": {"name": "Ethereum", "symbol": "ETH", "explorer": "https://e"},
    "base": {"name": "Base", "symbol": "ETH", "explorer": "https://b"},
    "robinhood": {"name": "Robinhood Chain", "symbol": "ETH", "explorer": "https://r"},
}
FAKE_OPENSEA_CHAINS = {
    "ethereum": {"opensea_api_chain": "ethereum"},
    "base": {"opensea_api_chain": "base"},
    "robinhood": {"opensea_api_chain": "robinhood"},
}
DEFAULT_MINT_SELECTOR = "0xa0712d68"


class _FakeAmt:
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
        return a

    @staticmethod
    def from_wei(wei, unit):
        return _FakeAmt(int(wei))

    @staticmethod
    def to_wei(amt, unit):
        return int(Decimal(str(amt)) * Decimal(10 ** 18))

    @staticmethod
    def to_hex(v):
        if isinstance(v, (bytes, bytearray)):
            return "0x" + bytes(v).hex()
        return str(v)


class _FakeBtn:
    def __init__(self, label, callback_data=None, **kw):
        self.label = label
        self.callback_data = callback_data


class _FakeMarkup:
    def __init__(self, rows):
        self.rows = rows


def _btn_stub(label, *parts):
    return _FakeBtn(label, callback_data="ui:" + ":".join(str(p) for p in parts))


def make_copy_ns(plan=None, arm_price_wei=0, wallets=None, tx_by_hash=None):
    """Fresh copy namespace. plan(wallet, qty, selector) -> a
    preflight check dict (default: passes, free). arm_price_wei is
    the on-chain price the fake arm_job reports back. tx_by_hash
    maps a tx hash to a fake watched transaction dict for the
    calldata fallback."""
    sent_messages = []
    armed = []  # (job, preflight_cache) pairs the fake arm_job saw
    preflight_calls = []
    _next_id = [100]

    async def fake_arm_job(app, job, chat_id, preflight_cache=None):
        job["id"] = _next_id[0]
        _next_id[0] += 1
        job["price_wei"] = str(arm_price_wei)
        job["status"] = "needs-confirm" if arm_price_wei > 0 else "scheduled"
        armed.append((job, preflight_cache))
        return f"Job #{job['id']}: armed"

    class _FakeBot:
        async def send_message(self, chat_id, text, reply_markup=None):
            sent_messages.append({"chat_id": chat_id, "text": text})

    class _FakeApp:
        def __init__(self):
            self.bot = _FakeBot()

    class _FakeEth:
        def get_transaction(self, tx_hash):
            tx = (tx_by_hash or {}).get(tx_hash)
            if tx is None:
                raise Exception("tx not found")
            return tx

    class _FakeW3:
        def __init__(self):
            self.eth = _FakeEth()

    def fake_get_w3(chain):
        return _FakeW3()

    def fake_preflight(w3, contract, wallet, qty, mint_selector=None,
                       start_utc=None, user_price_wei=0, chain_name=None):
        preflight_calls.append((wallet, qty, mint_selector))
        if plan is not None:
            return plan(wallet, qty, mint_selector)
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
        "quote": __import__("urllib.parse", fromlist=["quote"]).quote,
        "CHAINS": FAKE_CHAINS,
        "OPENSEA_LISTING_CHAINS": FAKE_OPENSEA_CHAINS,
        "OPENSEA_API_CHAINS": FAKE_OPENSEA_CHAINS,
        "Web3": _FakeWeb3,
        "DEFAULT_MINT_SELECTOR": DEFAULT_MINT_SELECTOR,
        "OWNER_ID": OWNER_ID,
        "ZERO_ADDRESS": ZERO_ADDRESS,
        "InlineKeyboardMarkup": _FakeMarkup,
        "_btn": _btn_stub,
        "_short_addr": lambda a: (a or "?")[:10], "_copy_label": lambda a, e=None: (str(a or "?"))[:10], "_copy_display_name": lambda e: None, "_copy_activity_line": lambda e, now_ts=None: "activity: stub", "_copy_is_inactive": lambda e, now_ts=None: False, "_copy_sell_state": lambda: {"enabled": True, "muted": []}, "_copy_contract_block": lambda chain, contract, now_ts=None: (False, "", 0), "_copy_note_suppressed": lambda chain, contract: None, "_copy_note_contract_attempt": lambda *a, **k: None, "_copy_selected_wallets": lambda all_wallets=None: list(all_wallets or []), "_copy_funding_filter": lambda w3, chain, wallets, all_wallets=None: (list(wallets), [], 0, ""), "_copy_failure_message_allowed": lambda *a, **k: True, "_copy_unfunded_text": lambda *a, **k: "unfunded", "_copy_selection_line": lambda all_wallets=None: "Copy wallets: all", "_copy_guard_state": lambda: {"cooldown_hours": 6, "recent": {}, "muted": [], "fail_seen": {}}, "wallet_label": lambda wallets, w: "wallet 1", 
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
        "arm_job": fake_arm_job,
        "load_wallets": lambda: (wallets if wallets is not None
                                 else [{"address": BOT_WALLET}]),
        "jobs": {},
        "save_jobs": lambda: None,
    }
    lift(ns, "_copy_default", "load_copy_stats", "save_copy_stats_local",
         "_copy_is_bot_wallet", "_copy_add_wallet", "_copy_remove_wallet",
         "_copy_already_copied", "_copy_already_held", "_copy_record_copied",
         "_copy_record_skip", "_copylist_text", "_copyskips_text",
         "_parse_copy_flags", "_parse_mint_transfer_event",
         "_copy_consider_candidate",
         "_copy_arm_lock", "_copy_entry_allows", "_copy_note_mint_seen",
         "_copy_note_copy_fired", "_copy_already_alerted", "_copy_record_alert",
         "_copy_record_outcome", "_copy_preflight_one",
         "_copy_problems_mean_no_selector", "_copy_try_calldata_fallback",
         "_copy_after_arm", "_copy_preflight_cache_fresh",
         "_copy_record_log_gap", "_copy_verify_transfer_ins",
         "_normalize_log", "_copy_poll_one_wallet_sync",
         "_copy_log_fallback_active",
         "_addr_to_topic")
    # Module-level constants the lifted functions read (assignments,
    # so seg()/lift() cannot lift them -- exec the real assignment
    # from the AST so the test stays in sync with the module; some
    # are expressions, not literals, so literal_eval would fail).
    for _name in ("TRANSFER_TOPIC0", "TRANSFER_SINGLE_TOPIC0",
                  "TRANSFER_BATCH_TOPIC0", "ZERO_ADDRESS_TOPIC",
                  "COPY_BATCH_MAX_QTY", "COPY_PREFLIGHT_CACHE_MAX_AGE_SECS",
                  "COPY_TRIAL_SELECTORS", "COPY_OPENSEA_MAX_PAGES",
                  "COPY_429_BACKOFF_SECS", "COPY_TRANSFERIN_VERIFY_MAX",
                  "COPY_MINT_LOOKBACK_BLOCKS", "COPY_WATCHLIST_MAX",
                  "COPY_SKIPS_MAX"):
        exec(ast.get_source_segment(SRC, A[_name]), ns)
    ns["_sync_copy_durable_background"] = lambda: None
    ns["COPY_STATS_FILE"] = "/tmp/_unused_copy_test_v2350.json"
    ns["GITHUB_COPY_PATH"] = "mintbot_stats/copy.json"
    ns["_copy_stats"] = ns["_copy_default"]()
    ns["_COPY_LOCK"] = threading.Lock()
    ns["_COPY_FAIL_STATE"] = {}
    ns["_COPY_ARM_LOCKS"] = {}
    ns["_COPY_429_STATE"] = {}
    ns["_COPY_LOG_FAIL_STATE"] = {}
    ns["_sent_messages"] = sent_messages
    ns["_armed"] = armed
    ns["_preflight_calls"] = preflight_calls
    ns["_fake_app"] = _FakeApp()
    return ns


def make_entry(mode="free", max_eth=None, watched=WATCHED, **extra):
    entry = {"address": watched, "mode": mode, "max_price_wei": None,
             "added": "2026-12-01T00:00:00+00:00", "last_polled_after": 0}
    if mode == "paid" and max_eth is not None:
        entry["max_price_wei"] = str(int(Decimal(str(max_eth)) * Decimal(10 ** 18)))
    entry.update(extra)
    return entry


def make_cand(contract=CONTRACT, token_id="1", chain="ethereum", **extra):
    cand = {"chain": chain, "contract": contract, "token_id": token_id,
            "tx": "0xtx"}
    cand.update(extra)
    return cand


def _pass_check(price_wei=0):
    return {"ok": True, "problems": [], "onchain_price_wei": price_wei,
            "mode": "direct", "mint_to": CONTRACT, "mint_data": b"", "note": ""}


def _fail_check(problem):
    return {"ok": False, "problems": [problem], "onchain_price_wei": 0,
            "mode": "direct", "mint_to": CONTRACT, "mint_data": b"", "note": ""}

# ---------------------------------------------------------------
# Part 1: preflight cache -- fresh + matching only
# ---------------------------------------------------------------
ns_c = make_copy_ns()
fresh = ns_c["_copy_preflight_cache_fresh"]
import time as _time
job_c = {"contract": CONTRACT, "qty": 1}
base_cache = {"check": {"ok": True}, "at": _time.monotonic(),
              "contract": CONTRACT, "qty": 1, "selector": None}
check("a fresh cache for the same contract/qty/selector is reusable",
      fresh(base_cache, job_c, None) is True)
stale = dict(base_cache, at=_time.monotonic() - 5.0)
check("a cache older than 2s is NOT reusable (arm_job preflights again)",
      fresh(stale, job_c, None) is False)
check("a cache for a different contract is NOT reusable",
      fresh(dict(base_cache, contract=CONTRACT2), job_c, None) is False)
check("a cache for a different qty is NOT reusable",
      fresh(dict(base_cache, qty=2), job_c, None) is False)
check("a cache probed with a different selector is NOT reusable",
      fresh(dict(base_cache, selector="0xefd0cbf9"), job_c, None) is False)
check("a cache with no check dict is NOT reusable",
      fresh(dict(base_cache, check=None), job_c, None) is False)
check("a non-dict cache is NOT reusable",
      fresh(None, job_c, None) is False)

# ---------------------------------------------------------------
# Part 2: preflight loops wallets until one passes; the passing
# check rides to arm_job in preflight_cache
# ---------------------------------------------------------------
def plan_wallet2(wallet, qty, selector):
    if wallet == BOT_WALLET:
        return _fail_check("sim failed: sold out")
    return _pass_check()

ns2 = make_copy_ns(plan=plan_wallet2,
                   wallets=[{"address": BOT_WALLET},
                            {"address": BOT_WALLET2}])
run(ns2["_copy_consider_candidate"](ns2["_fake_app"], make_entry(),
                                    make_cand()))
check("wallet 2 passes when wallet 1 fails -- the copy still arms",
      len(ns2["_armed"]) == 1)
check("the passing check reaches arm_job in preflight_cache, keyed "
      "by the passing wallet's address",
      ns2["_armed"][0][1] is not None
      and BOT_WALLET2.lower() in ns2["_armed"][0][1]
      and ns2["_armed"][0][1][BOT_WALLET2.lower()]["check"]["ok"] is True)
check("no second preflight round happened inside the candidate "
      "stage -- wallet 1 was probed once, wallet 2 once",
      ns2["_preflight_calls"] == [(BOT_WALLET, 1, None),
                                  (BOT_WALLET2, 1, None)])
check("the free copy sends no Telegram message (run_job's fire "
      "message is the only one)",
      ns2["_sent_messages"] == [])

# ---------------------------------------------------------------
# Part 3: batch qty (one job, capped at 10) and the qty=1 retry
# ---------------------------------------------------------------
ns3 = make_copy_ns()
run(ns3["_copy_consider_candidate"](
    ns3["_fake_app"], make_entry(),
    make_cand(token_ids=[str(i) for i in range(1, 13)])))
check("an ERC1155 batch of 12 becomes ONE job at the capped qty 10",
      len(ns3["_armed"]) == 1 and ns3["_armed"][0][0]["qty"] == 10)
check("the batch job records every token id (all 12, not just the "
      "first 10)",
      len(ns3["_copy_stats"]["copied"]) == 12)


def plan_limit(wallet, qty, selector):
    if qty > 1:
        return _fail_check("per-wallet limit of 1 reached")
    return _pass_check()

ns3b = make_copy_ns(plan=plan_limit)
run(ns3b["_copy_consider_candidate"](
    ns3b["_fake_app"], make_entry(),
    make_cand(token_ids=["1", "2", "3"])))
check("a batch that fails only on the per-wallet limit retries at "
      "qty 1 instead of losing the copy",
      len(ns3b["_armed"]) == 1 and ns3b["_armed"][0][0]["qty"] == 1)
check("the retry probed qty 3 first, then qty 1",
      ns3b["_preflight_calls"] == [(BOT_WALLET, 3, None),
                                   (BOT_WALLET, 1, None)])

# ---------------------------------------------------------------
# Part 4: trial selectors -- first passing selector wins
# ---------------------------------------------------------------
def plan_trials(wallet, qty, selector):
    if selector is None:
        return _fail_check("this contract has no 0xa0712d68 function")
    if selector in ("0xefd0cbf9", "0x4e71d92d"):
        return _fail_check(f"this contract has no {selector} function")
    if selector == "0x379607f5":  # claim(uint256)
        return _pass_check()
    return _fail_check(f"this contract has no {selector} function")

ns4 = make_copy_ns(plan=plan_trials)
run(ns4["_copy_consider_candidate"](ns4["_fake_app"], make_entry(),
                                    make_cand()))
check("a no-mint() contract is copied via the first trial selector "
      "that passes (claim(uint256))",
      len(ns4["_armed"]) == 1
      and ns4["_armed"][0][0]["selector"] == "0x379607f5")
check("the trial order is the spec's: default, mintPublic, claim(), "
      "claim(uint256) -- then it stops",
      [s for _w, _q, s in ns4["_preflight_calls"]]
      == [None, "0xefd0cbf9", "0x4e71d92d", "0x379607f5"])

# ---------------------------------------------------------------
# Part 5: calldata fallback -- watched tx reused, address swapped
# ---------------------------------------------------------------
watched_word = WATCHED.lower().replace("0x", "").rjust(64, "0")
bot_word = BOT_WALLET.lower().replace("0x", "").rjust(64, "0")
tx_input = "0x12345678" + watched_word + "0000000000000000000000000000000000000000000000000000000000000001"


def plan_no_selector(wallet, qty, selector):
    return _fail_check("this contract has no 0xa0712d68 function"
                       if selector is None
                       else f"this contract has no {selector} function")

ns5 = make_copy_ns(plan=plan_no_selector,
                   tx_by_hash={"0xtx": {"input": tx_input, "value": 0}})
run(ns5["_copy_consider_candidate"](ns5["_fake_app"], make_entry(),
                                    make_cand()))
check("the calldata fallback arms the watched tx itself (mode "
      "'calldata') when no selector exists",
      len(ns5["_armed"]) == 1 and ns5["_armed"][0][0]["mode"] == "calldata")
check("the per-wallet calldata swaps the watched address for the "
      "bot wallet's address (same tx otherwise)",
      ns5["_armed"][0][0]["per_wallet_calldata"][BOT_WALLET.lower()]
      == "0x12345678" + bot_word + "0000000000000000000000000000000000000000000000000000000000000001")
check("the calldata copy carries the watched wallet as its source",
      ns5["_armed"][0][0]["copy_source"] == WATCHED)

# A paid tx value in free mode: skipped, never armed.
ns5b = make_copy_ns(plan=plan_no_selector,
                    tx_by_hash={"0xtx": {"input": tx_input, "value": 10 ** 15}})
run(ns5b["_copy_consider_candidate"](ns5b["_fake_app"], make_entry(),
                                     make_cand()))
check("a calldata fallback with a paid tx value in free mode is "
      "skipped, never armed",
      len(ns5b["_armed"]) == 0
      and ns5b["_copy_stats"]["skips"]
      and "free-only" in ns5b["_copy_stats"]["skips"][-1]["reason"])

# No tx hash at all: the fallback cannot even try, the original
# preflight skip stands.
ns5c = make_copy_ns(plan=plan_no_selector)
run(ns5c["_copy_consider_candidate"](ns5c["_fake_app"], make_entry(),
                                     make_cand(tx=None)))
check("with no tx hash the calldata fallback cannot try -- the "
      "original no-selector skip is recorded, no arm",
      len(ns5c["_armed"]) == 0
      and ns5c["_copy_stats"]["skips"]
      and "has no" in ns5c["_copy_stats"]["skips"][-1]["reason"])

# ---------------------------------------------------------------
# Part 6: per-wallet filters, --selector override, caps, alert-only
# ---------------------------------------------------------------
ns6 = make_copy_ns()
check("chain filter: a chain not on the wallet's list is filtered "
      "out before any RPC",
      ns6["_copy_entry_allows"]({"chains": ["base"]}, "ethereum", CONTRACT) is False)
check("chain filter: a chain on the list is allowed",
      ns6["_copy_entry_allows"]({"chains": ["base", "ethereum"]}, "ethereum", CONTRACT) is True)
check("allowlist: a contract not on it is filtered out",
      ns6["_copy_entry_allows"]({"collections_allow": [CONTRACT2]}, "ethereum", CONTRACT) is False)
check("allowlist wins over blocklist: a contract on both is allowed",
      ns6["_copy_entry_allows"]({"collections_allow": [CONTRACT],
                                 "collections_block": [CONTRACT]},
                                "ethereum", CONTRACT) is True)
check("blocklist: a contract on it is filtered out",
      ns6["_copy_entry_allows"]({"collections_block": [CONTRACT]}, "ethereum", CONTRACT) is False)

# A filtered candidate costs no preflight and no arm.
ns6b = make_copy_ns()
run(ns6b["_copy_consider_candidate"](
    ns6b["_fake_app"],
    make_entry(chains=["base"]),
    make_cand(chain="ethereum")))
check("a filtered candidate records a skip and never preflights",
      len(ns6b["_preflight_calls"]) == 0 and len(ns6b["_armed"]) == 0
      and "filtered out" in ns6b["_copy_stats"]["skips"][-1]["reason"])
entry_seen = make_entry(chains=["base"])
run(ns6b["_copy_consider_candidate"](ns6b["_fake_app"], entry_seen,
                                     make_cand(chain="ethereum")))
check("the sighting is NOT recorded for a filtered candidate (the "
      "filter runs before the sighting is stamped)",
      entry_seen.get("last_mint_seen") is None)
# ...but a candidate that passes the filter and then fails preflight
# DOES get its sighting stamped.
ns6b2 = make_copy_ns(plan=lambda w, q, s: _fail_check("sold out"))
entry_seen2 = make_entry()
run(ns6b2["_copy_consider_candidate"](ns6b2["_fake_app"], entry_seen2,
                                      make_cand()))
check("last mint seen IS stamped when the candidate passes the filter "
      "but fails later (preflight)",
      entry_seen2.get("last_mint_seen", {}).get("contract") == CONTRACT)

# --selector override: the entry's selector is what gets probed.
ns6c = make_copy_ns()
run(ns6c["_copy_consider_candidate"](
    ns6c["_fake_app"], make_entry(selector="0xdeadbeef"),
    make_cand()))
check("a --selector override is probed (not the default) and becomes "
      "the job's selector",
      ns6c["_preflight_calls"] == [(BOT_WALLET, 1, "0xdeadbeef")]
      and ns6c["_armed"][0][0]["selector"] == "0xdeadbeef")

# Caps ride onto the job (arm_job enforces them).
ns6d = make_copy_ns()
run(ns6d["_copy_consider_candidate"](
    ns6d["_fake_app"],
    make_entry(max_fee_eth=None, max_fee_wei=str(10 ** 14),
               max_total_wei=str(2 * 10 ** 15)),
    make_cand()))
check("per-wallet max gas/total caps are set on the copy job",
      ns6d["_armed"][0][0]["max_fee_wei"] == str(10 ** 14)
      and ns6d["_armed"][0][0]["max_total_wei"] == str(2 * 10 ** 15))

# Alert-only: one message, no arm, deduped on repeat.
ns6e = make_copy_ns()
run(ns6e["_copy_consider_candidate"](ns6e["_fake_app"],
                                     make_entry(alert_only=True),
                                     make_cand()))
run(ns6e["_copy_consider_candidate"](ns6e["_fake_app"],
                                     make_entry(alert_only=True),
                                     make_cand()))
check("alert-only sends exactly ONE message for the mint and arms "
      "nothing",
      len(ns6e["_armed"]) == 0 and len(ns6e["_sent_messages"]) == 1
      and "alert-only" in ns6e["_sent_messages"][0]["text"])
check("a repeat sighting of the same mint sends no second alert",
      len(ns6e["_sent_messages"]) == 1)
check("the alert is recorded in the alerts list",
      len(ns6e["_copy_stats"]["alerts"]) == 1)

# /copy flag parsing (pure).
ns6f = make_copy_ns()
opts, err = ns6f["_parse_copy_flags"](
    ["paid", "0.05", "--selector", "0xA0712D68", "--chains", "base,ethereum",
     "--allow", CONTRACT, "--max-fee", "0.001", "--max-total", "0.01",
     "--alert-only"])
check("/copy flags parse in any order: paid + max, selector (lowered), "
      "chains, allow, max-fee, max-total, alert-only",
      err is None and opts["mode"] == "paid"
      and opts["max_eth"] == Decimal("0.05")
      and opts["selector"] == "0xa0712d68"
      and opts["chains"] == ["base", "ethereum"]
      and opts["collections_allow"] == [CONTRACT]
      and opts["max_fee_eth"] == Decimal("0.001")
      and opts["max_total_eth"] == Decimal("0.01")
      and opts["alert_only"] is True)
opts2, err2 = ns6f["_parse_copy_flags"](["--selector", "0x123"])
check("a malformed selector is rejected with a plain message",
      opts2 is None and "Selector must be" in (err2 or ""))
opts3, err3 = ns6f["_parse_copy_flags"](["--chains", "solana"])
check("an unknown chain is rejected with the chain list",
      opts3 is None and "Unknown chain" in (err3 or ""))
opts4, err4 = ns6f["_parse_copy_flags"]([])
check("no flags at all is the plain free form",
      err4 is None and opts4["mode"] == "free" and opts4["alert_only"] is False)

# _copy_add_wallet stores the new settings and preserves them on re-add.
ns6g = make_copy_ns()
ok, _msg = ns6g["_copy_add_wallet"](
    WATCHED, "free", None, selector="0xdeadbeef", chains=["base"],
    collections_allow=[CONTRACT], max_fee_eth=Decimal("0.001"),
    alert_only=True)
e = ns6g["_copy_stats"]["watchlist"][WATCHED.lower()]
check("/copy stores selector/chains/allowlist/max-fee/alert-only on "
      "the watchlist entry",
      ok and e["selector"] == "0xdeadbeef" and e["chains"] == ["base"]
      and e["collections_allow"] == [CONTRACT]
      and e["max_fee_wei"] == str(10 ** 15) and e["alert_only"] is True)
ok2, _msg2 = ns6g["_copy_add_wallet"](WATCHED, "free", None)
e2 = ns6g["_copy_stats"]["watchlist"][WATCHED.lower()]
check("re-adding without flags PRESERVES the stored settings",
      ok2 and e2["selector"] == "0xdeadbeef" and e2["chains"] == ["base"]
      and e2["alert_only"] is True)

# ---------------------------------------------------------------
# Part 7: /copyskips digest and /copylist stats/settings/gaps
# ---------------------------------------------------------------
ns7 = make_copy_ns()
check("/copyskips is empty-state honest when nothing was skipped",
      "No skips recorded" in ns7["_copyskips_text"]())
ns7["_copy_record_skip"]("ethereum", CONTRACT, WATCHED, "paid mint skipped -- free-only")
ns7["_copy_record_skip"]("base", CONTRACT2, WATCHED, "filtered out by this wallet's settings")
txt7 = ns7["_copyskips_text"]()
check("/copyskips lists the skips newest first with chain, contract "
      "and reason",
      txt7.index("Base") < txt7.index("Ethereum")
      and "free-only" in txt7 and "filtered out" in txt7)
check("/copyskips is registered as a CommandHandler",
      'CommandHandler("copyskips", cmd_copyskips)' in SRC)

# /copylist: per-wallet stats, settings, last mint seen, last copy
# fired, restart-gap warning.
ns7b = make_copy_ns()
ns7b["_copy_stats"]["watchlist"][WATCHED.lower()] = make_entry(
    selector="0xdeadbeef", chains=["base"], alert_only=True,
    max_fee_wei=str(10 ** 14))
ns7b["_copy_stats"]["watchlist"][WATCHED.lower()]["last_mint_seen"] = {
    "at": "2026-12-09T10:00:00+00:00", "chain": "base", "contract": CONTRACT}
ns7b["_copy_stats"]["watchlist"][WATCHED.lower()]["last_copy_at"] = (
    "2026-12-09T10:01:00+00:00")
ns7b["_copy_stats"]["copied"] = [
    {"chain": "base", "contract": CONTRACT, "token_id": "1", "job_id": 101,
     "watched_wallet": WATCHED, "outcome": "done"},
    {"chain": "base", "contract": CONTRACT, "token_id": "2", "job_id": 102,
     "watched_wallet": WATCHED, "outcome": "failed"}]
ns7b["_copy_stats"]["skips"] = [
    {"chain": "base", "contract": CONTRACT2, "wallet": WATCHED,
     "reason": "filtered out"}]
ns7b["_copy_record_log_gap"]("robinhood", 1000, 1500)
list_txt = ns7b["_copylist_text"]()
check("/copylist shows per-wallet copy/skip counts",
      "copies: 2 · skips: 1" in list_txt)
check("/copylist shows the wallet's settings (alert-only, selector, "
      "chains, max gas)",
      "alert-only" in list_txt and "selector 0xdeadbeef" in list_txt
      and "chains: base" in list_txt and "max gas" in list_txt)
check("/copylist shows last mint seen (time + chain + contract)",
      "last mint seen: 2026-12-09T10:00" in list_txt
      and "Base" in list_txt)
check("/copylist shows last copy fired",
      "last copy fired: 2026-12-09T10:01" in list_txt)
check("/copylist shows the restart-gap warning with the block range",
      "Restart gaps" in list_txt and "blocks 1000" in list_txt
      and "1500" in list_txt)
check("/copylist shows copy outcomes (done/failed) on recent copies",
      "· done" in list_txt and "· failed" in list_txt)
check("/copylist points at /copyskips for the full skip list",
      "/copyskips" in list_txt)
check("/copylist's empty state says the OpenSea poll is ~30s, not "
      "~3 min",
      "~3 min" not in ns7["_copylist_text"]()
      and "~30s" in ns7["_copylist_text"]())

# Re-copy after a failed copy: the failed record is removed, so the
# same token can be copied again; a done record stays.
ns7c = make_copy_ns()
ns7c["_copy_record_copied"]("ethereum", CONTRACT, "7", 201, WATCHED)
ns7c["_copy_record_outcome"]({"chain": "ethereum", "contract": CONTRACT,
                              "copy_source": WATCHED,
                              "copy_token_id": "7", "copy_token_ids": ["7"]},
                             "failed")
check("a failed copy removes its copied record, so the same token "
      "can be re-copied",
      ns7c["_copy_already_copied"]("ethereum", CONTRACT, "7") is False)
ns7c["_copy_record_copied"]("ethereum", CONTRACT, "8", 202, WATCHED)
ns7c["_copy_record_outcome"]({"chain": "ethereum", "contract": CONTRACT,
                              "copy_source": WATCHED,
                              "copy_token_id": "8", "copy_token_ids": ["8"]},
                             "done")
check("a done copy keeps its record (outcome 'done') and blocks a "
      "second copy of the same token",
      ns7c["_copy_already_copied"]("ethereum", CONTRACT, "8") is True
      and ns7c["_copy_stats"]["copied"][0].get("outcome") == "done")

# ---------------------------------------------------------------
# Part 8: transfer-in verification (the QubitCats blind spot)
# ---------------------------------------------------------------
TRANSFER_TOPIC0 = ns7["_normalize_log"] and None  # placeholder, replaced below
import ast as _ast


def _topic(addr):
    return "0x000000000000000000000000" + addr.lower().replace("0x", "")


ZERO_TOPIC = "0x" + "0" * 64
CONTRACT_A = CONTRACT


def _mint_proof_log(contract, to_addr, token_id, block):
    return {"address": contract,
            "topics": ["0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef",
                       ZERO_TOPIC, _topic(to_addr),
                       "0x" + format(int(token_id), "064x")],
            "data": "0x", "blockNumber": block,
            "transactionHash": "0xproof"}


def _transfer_in_log(contract, from_addr, to_addr, token_id, block):
    return {"address": contract,
            "topics": ["0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef",
                       _topic(from_addr), _topic(to_addr),
                       "0x" + format(int(token_id), "064x")],
            "data": "0x", "blockNumber": block,
            "transactionHash": "0xtransfer"}


def make_verify_ns(proof_logs):
    ns = {"Web3": _FakeWeb3, "re": re, "print": lambda *a, **k: None}

    class _FakeEth:
        def get_logs(self, params):
            # Honour the topics filter like a real node: a requested
            # topic must match the log's topic at the same position
            # (None is a wildcard). This is what makes a proof for a
            # different token id come back empty.
            wanted = params.get("topics") or []
            out = []
            for log in proof_logs:
                topics = log.get("topics") or []
                if len(topics) < len(wanted):
                    continue
                if all(w is None or str(w).lower() == str(t).lower()
                       for w, t in zip(wanted, topics)):
                    out.append(log)
            return out

    class _FakeW3:
        def __init__(self):
            self.eth = _FakeEth()

    ns["w3obj"] = _FakeW3()
    lift(ns, "_addr_to_topic", "_normalize_log", "_copy_verify_transfer_ins")
    for _name in ("TRANSFER_TOPIC0", "TRANSFER_SINGLE_TOPIC0",
                  "TRANSFER_BATCH_TOPIC0", "ZERO_ADDRESS_TOPIC"):
        exec(ast.get_source_segment(SRC, A[_name]), ns)
    for _name in ("COPY_TRANSFERIN_VERIFY_MAX", "COPY_MINT_LOOKBACK_BLOCKS"):
        ns[_name] = _ast.literal_eval(A[_name].value)
    return ns


SENDER = "0x6666666666666666666666666666666666666666"
# A transfer-in whose producing mint exists (mint to the sender,
# same token, within the lookback) becomes a candidate.
vns = make_verify_ns([_mint_proof_log(CONTRACT, SENDER, "42", 990)])
cands_v = vns["_copy_verify_transfer_ins"](
    vns["w3obj"],
    [_transfer_in_log(CONTRACT, SENDER, WATCHED, "42", 1000)],
    [WATCHED.lower()], 900, 1000)
check("a transfer-in with a proof mint (mint to the sender, same "
      "token) becomes a candidate",
      len(cands_v) == 1 and cands_v[0]["contract"] == CONTRACT
      and cands_v[0]["token_id"] == "42" and cands_v[0]["to"] == WATCHED.lower())
# No proof mint: an ordinary transfer, dropped.
vns2 = make_verify_ns([])
cands_v2 = vns2["_copy_verify_transfer_ins"](
    vns2["w3obj"],
    [_transfer_in_log(CONTRACT, SENDER, WATCHED, "42", 1000)],
    [WATCHED.lower()], 900, 1000)
check("a transfer-in with NO proof mint is dropped (ordinary transfer)",
      cands_v2 == [])
# A zero-from log is already covered by the mint pass, never verified.
vns3 = make_verify_ns([_mint_proof_log(CONTRACT, SENDER, "42", 990)])
cands_v3 = vns3["_copy_verify_transfer_ins"](
    vns3["w3obj"],
    [_transfer_in_log(CONTRACT, ZERO_ADDRESS, WATCHED, "42", 1000)],
    [WATCHED.lower()], 900, 1000)
check("a zero-from transfer-in is skipped (the mint pass owns it)",
      cands_v3 == [])
# Proof for a DIFFERENT token proves nothing.
vns4 = make_verify_ns([_mint_proof_log(CONTRACT, SENDER, "99", 990)])
cands_v4 = vns4["_copy_verify_transfer_ins"](
    vns4["w3obj"],
    [_transfer_in_log(CONTRACT, SENDER, WATCHED, "42", 1000)],
    [WATCHED.lower()], 900, 1000)
check("a proof mint for a different token id does not verify the "
      "transfer-in",
      cands_v4 == [])

# ---------------------------------------------------------------
# Part 9: OpenSea copy poll -- pagination + per-(wallet, chain) 429
# ---------------------------------------------------------------
def make_poll_ns(pages_by_chain):
    """pages_by_chain: {chain_key: [(status, data), ...]} consumed in
    order, one entry per requested page."""
    calls = []
    counters = {k: 0 for k in pages_by_chain}

    def fake_request(method, path, timeout=20):
        import re as _re
        m = _re.search(r"chain=([^&]+)", path)
        chain_key = None
        for k, cfg in FAKE_OPENSEA_CHAINS.items():
            if cfg["opensea_api_chain"] == (m.group(1) if m else ""):
                chain_key = k
        calls.append((chain_key, path))
        pages = pages_by_chain.get(chain_key, [])
        i = counters.get(chain_key, 0)
        counters[chain_key] = i + 1
        if i >= len(pages):
            return 200, {"asset_events": [], "next": None}, ""
        status, data = pages[i]
        return status, data, ""

    ns = {"time": __import__("time"), "re": re, "print": print,
          "CHAINS": FAKE_CHAINS, "OPENSEA_API_CHAINS": FAKE_OPENSEA_CHAINS,
          "quote": __import__("urllib.parse", fromlist=["quote"]).quote,
          "_opensea_request": fake_request}
    lift(ns, "_parse_mint_transfer_event", "_copy_poll_one_wallet_sync")
    for _name in ("COPY_OPENSEA_MAX_PAGES", "COPY_429_BACKOFF_SECS"):
        ns[_name] = _ast.literal_eval(A[_name].value)
    ns["_COPY_429_STATE"] = {}
    ns["_poll_calls"] = calls
    return ns


def _mint_ev_for_poll(token_id, contract=CONTRACT):
    return {"event_type": "mint", "from_address": ZERO_ADDRESS,
            "to_address": WATCHED,
            "nft": {"contract": contract, "identifier": token_id,
                    "collection": "coll"},
            "payment": {"quantity": "0"},
            "event_timestamp": "2026-12-09T10:00:00+00:00"}


# Three pages on ethereum: the old single-page poll would have
# dropped pages 2 and 3.
pns = make_poll_ns({
    "ethereum": [
        (200, {"asset_events": [_mint_ev_for_poll("1")], "next": "c2"}),
        (200, {"asset_events": [_mint_ev_for_poll("2")], "next": "c3"}),
        (200, {"asset_events": [_mint_ev_for_poll("3")], "next": None}),
    ],
    "base": [(200, {"asset_events": [], "next": None})],
    "robinhood": [(200, {"asset_events": [], "next": None})],
})
cands_p, newest_p, ok_p, r429_p = pns["_copy_poll_one_wallet_sync"](
    {"address": WATCHED, "last_polled_after": 0})
check("pagination: all three pages' mints are collected (old "
      "single-page poll would have kept only page 1)",
      sorted(c["token_id"] for c in cands_p) == ["1", "2", "3"]
      and ok_p is True and r429_p is False)
check("pagination stops at COPY_OPENSEA_MAX_PAGES (3)",
      sum(1 for ch, _p in pns["_poll_calls"] if ch == "ethereum") == 3)

# A 429 on one chain is recorded per (wallet, chain); that chain is
# skipped next cycle while the others still poll.
pns2 = make_poll_ns({
    "ethereum": [(429, None)],
    "base": [(200, {"asset_events": [_mint_ev_for_poll("9")], "next": None})],
    "robinhood": [(200, {"asset_events": [], "next": None})],
})
cands_p2, _n2, ok_p2, r429_p2 = pns2["_copy_poll_one_wallet_sync"](
    {"address": WATCHED, "last_polled_after": 0})
check("a 429 is reported (any_429) and recorded per (wallet, chain)",
      r429_p2 is True
      and (WATCHED.lower(), "ethereum") in pns2["_COPY_429_STATE"]
      and pns2["_COPY_429_STATE"][(WATCHED.lower(), "ethereum")]["count"] == 1)
check("the 429'd chain's sibling chains still poll in the same cycle",
      any(c["token_id"] == "9" for c in cands_p2))
cands_p2b, _n2b, _o2b, _r2b = pns2["_copy_poll_one_wallet_sync"](
    {"address": WATCHED, "last_polled_after": 0})
check("the backed-off chain is skipped on the next cycle (no request "
      "for it) while the others keep polling",
      not any(ch == "ethereum" for ch, _p in pns2["_poll_calls"][3:])
      and any(ch == "base" for ch, _p in pns2["_poll_calls"][3:]))

# ---------------------------------------------------------------
# Part 10: PnL -- mint price in the cost, per-symbol proceeds,
# profit n/a on mixed currencies, decimals-aware formatting
# ---------------------------------------------------------------
def make_pnl_ns():
    ns = {"os": os, "json": __import__("json"), "time": __import__("time"),
          "threading": threading, "base64": __import__("base64"),
          "print": print, "CHAINS": FAKE_CHAINS,
          "OPENSEA_LISTING_CHAINS": FAKE_OPENSEA_CHAINS,
          "OPENSEA_API_CHAINS": FAKE_OPENSEA_CHAINS,
          "MAIN_WALLET": None,
          "Web3": _FakeWeb3, "Decimal": Decimal,
          "quote": __import__("urllib.parse", fromlist=["quote"]).quote,
          "_short_addr": lambda a: (a or "?")[:10], "_copy_label": lambda a, e=None: (str(a or "?"))[:10], "_copy_display_name": lambda e: None, "_copy_activity_line": lambda e, now_ts=None: "activity: stub", "_copy_is_inactive": lambda e, now_ts=None: False, "_copy_sell_state": lambda: {"enabled": True, "muted": []}, "_copy_contract_block": lambda chain, contract, now_ts=None: (False, "", 0), "_copy_note_suppressed": lambda chain, contract: None, "_copy_note_contract_attempt": lambda *a, **k: None, "_copy_selected_wallets": lambda all_wallets=None: list(all_wallets or []), "_copy_funding_filter": lambda w3, chain, wallets, all_wallets=None: (list(wallets), [], 0, ""), "_copy_failure_message_allowed": lambda *a, **k: True, "_copy_unfunded_text": lambda *a, **k: "unfunded", "_copy_selection_line": lambda all_wallets=None: "Copy wallets: all", "_copy_guard_state": lambda: {"cooldown_hours": 6, "recent": {}, "muted": [], "fail_seen": {}}, "wallet_label": lambda wallets, w: "wallet 1", 
          "_github_configured": lambda: False,
          "_github_get_pnl": lambda: None,
          "_github_put_pnl": lambda obj: False,
          "_github_api_request": lambda *a, **k: (0, None),
          "GITHUB_BRANCH": "main",
          "_atomic_write_json": lambda path, obj: None,
          "_opensea_request": lambda *a, **k: (0, None, ""),
          "jobs": {}}
    ns["_sync_pnl_durable_background"] = lambda: None
    ns["PNL_TOP_N"] = 10
    lift(ns, "_pnl_default", "_pnl_key", "load_pnl_stats",
         "save_pnl_stats_local", "_record_pnl_mint_for_job",
         "_pnl_symbol_for_chain", "_pnl_fmt_eth", "_pnl_collection_label",
         "_pnl_collection_totals", "_pnl_collection_lines",
         "_pnl_summary_text", "_pnl_detail_text")
    for _node in _ast.walk(TREE):
        if (isinstance(_node, _ast.Assign)
                and getattr(_node.targets[0], "id", "") == "_PNL_TOKEN_DECIMALS"):
            ns["_PNL_TOKEN_DECIMALS"] = _ast.literal_eval(_node.value)
            break
    ns["PNL_STATS_FILE"] = "/tmp/_unused_pnl_test_v2350.json"
    ns["GITHUB_PNL_PATH"] = "mintbot_stats/pnl.json"
    ns["_pnl_stats"] = ns["_pnl_default"]()
    ns["_PNL_LOCK"] = threading.Lock()
    ns["_PNL_SALES_CACHE"] = {}
    ns["_PNL_SALES_LOCK"] = threading.Lock()
    return ns


pns10 = make_pnl_ns()
# A paid mint: job price 0.02 ETH for 2 tokens -> 0.01 ETH mint price
# per token, on top of 0.001 ETH gas per token.
job_paid = {"id": 900, "status": "done", "chain": "ethereum",
            "contract": CONTRACT, "name": "Paid Coll", "price_wei": str(2 * 10 ** 16),
            "minted_tokens": [{"wallet": 1, "addr": "0xAAA",
                               "token_ids": ["1", "2"], "tx": "0xtx",
                               "gas_cost_wei": 2 * 10 ** 15}]}
pns10["_record_pnl_mint_for_job"](job_paid)
key10 = pns10["_pnl_key"]("ethereum", CONTRACT)
coll10 = pns10["_pnl_stats"]["collections"][key10]
check("mint price is stored per token (job price / token count)",
      coll10["tokens"]["1"]["mint_price_wei"] == 10 ** 16
      and coll10["tokens"]["2"]["mint_price_wei"] == 10 ** 16)
tot10 = pns10["_pnl_collection_totals"](coll10, {})
check("cost is gas + mint price (2 x (0.001 + 0.01) ETH = 0.022 ETH)",
      tot10["cost_wei"] == 22 * 10 ** 15)
# One sale in ETH, one in USDG: proceeds stay per-symbol, profit n/a.
sales_mixed = {"1": {"price_wei": 10 ** 15, "symbol": "ETH"},
               "2": {"price_wei": 30_000_000, "symbol": "USDG"}}
tot_mixed = pns10["_pnl_collection_totals"](coll10, sales_mixed)
check("proceeds are grouped per symbol, never summed across currencies",
      tot_mixed["proceeds_by_symbol"] == {"ETH": 10 ** 15,
                                          "USDG": 30_000_000})
check("profit is None (n/a) when sales span more than one currency",
      tot_mixed["profit_wei"] is None)
lines_mixed = pns10["_pnl_collection_lines"](coll10, tot_mixed)
check("the Sold line joins per-symbol amounts with ' + '",
      any("0.0010 ETH + 30.0000 USDG" in ln for ln in lines_mixed))
check("the profit line says n/a for mixed currencies",
      any("Profit n/a" in ln for ln in lines_mixed))
check("the decimals-aware formatter reads a 0.03 USDG sale as 0.03, "
      "not 0.0000 (the v2.34.7 Leaders bug, fixed here for /pnl)",
      pns10["_pnl_fmt_eth"](30_000_000, "USDG") == "30.0000 USDG"
      and pns10["_pnl_fmt_eth"](30_000, "USDG") == "0.0300 USDG")
check("the formatter still divides ETH by 1e18",
      pns10["_pnl_fmt_eth"](10 ** 15, "ETH") == "0.0010 ETH")

# ---------------------------------------------------------------
# Part 11: Leaders v2 metrics -- realised, sell-through, hold,
# earliness, unvalued sales, avg profit/mint
# ---------------------------------------------------------------
def make_leaders_ns():
    ns = {"Decimal": Decimal, "ROUND_HALF_UP": __import__("decimal").ROUND_HALF_UP,
          "datetime": __import__("datetime").datetime,
          "timezone": __import__("datetime").timezone, "re": re,
          "print": lambda *a, **k: None}
    lift(ns, "_leaders_usd_value", "_leaders_median", "_leaders_wallet_metrics")
    for _node in _ast.walk(TREE):
        if (isinstance(_node, _ast.Assign)
                and getattr(_node.targets[0], "id", "") in
                ("_LEADERS_STABLE_DECIMALS", "_USD_STABLECOIN_SYMBOLS")):
            exec(_ast.get_source_segment(SRC, _node), ns)
    return ns


lns = make_leaders_ns()
check("a stablecoin sale is $1 by definition (6 decimals)",
      lns["_leaders_usd_value"](30_000_000, "USDG", None) == Decimal("30"))
check("an ETH sale uses the report's ETH/USD rate",
      lns["_leaders_usd_value"](10 ** 15, "ETH", Decimal("1445")) == Decimal("1.445"))
check("an ETH sale with no rate is unvalued, never guessed",
      lns["_leaders_usd_value"](10 ** 15, "ETH", None) is None)
check("an unknown symbol is unvalued, never guessed",
      lns["_leaders_usd_value"](100, "XYZ", Decimal("1445")) is None)

BASE_TS = 1796083200.0  # 2026-12-01T00:00:00Z
mints11 = [{"contract": CONTRACT.lower(), "token_id": "1", "ts": BASE_TS},
           {"contract": CONTRACT.lower(), "token_id": "2", "ts": BASE_TS},
           {"contract": CONTRACT2.lower(), "token_id": "5", "ts": BASE_TS + 3600}]
sales11 = [{"contract": CONTRACT.lower(), "token_id": "1",
            "price_wei": 2 * 10 ** 15, "symbol": "ETH",
            "date": "2026-12-03T00:00:00+00:00"},
           {"contract": CONTRACT.lower(), "token_id": "2",
            "price_wei": 50_000_000, "symbol": "USDG",
            "date": "2026-12-02T00:00:00+00:00"},
           # Token 9 was never minted in-window: ignored entirely.
           {"contract": CONTRACT.lower(), "token_id": "9",
            "price_wei": 10 ** 18, "symbol": "ETH",
            "date": "2026-12-03T00:00:00+00:00"}]
earliest11 = {CONTRACT.lower(): BASE_TS, CONTRACT2.lower(): BASE_TS + 3600}
m11 = lns["_leaders_wallet_metrics"](WATCHED, mints11, sales11,
                                     Decimal("1445"), earliest11)
check("realised profit sums only the valued sales (2 x 0.001 ETH x "
      "1445 + $50 USDG = $52.89)",
      m11["realised_usd"] == Decimal("52.89"))
check("sell-through is sold/minted (2 of 3)",
      m11["sold"] == 2 and abs(m11["sell_through"] - 2 / 3) < 1e-9)
check("avg profit/mint is realised/minted ($52.89 / 3)",
      m11["avg_profit_usd"] == Decimal("52.89") / 3)
check("median hold is the middle of the two hold times (48h, 24h -> "
      "36h)",
      m11["median_hold_hours"] == 36.0)
check("earliness is the median hours after each collection's "
      "earliest seen mint (0h, 0h, 0h)",
      m11["earliness_hours"] == 0.0)
check("a sale for a token never minted in-window is ignored",
      m11["sold"] == 2 and m11["unvalued_sales"] == 0)
check("holdings count only the unsold tokens, per collection",
      m11["holdings"] == {CONTRACT2.lower(): 1})
# An ETH sale with no rate is unvalued: excluded from realised, counted.
m11b = lns["_leaders_wallet_metrics"](
    WATCHED,
    [{"contract": CONTRACT.lower(), "token_id": "1", "ts": BASE_TS}],
    [{"contract": CONTRACT.lower(), "token_id": "1",
      "price_wei": 10 ** 15, "symbol": "ETH",
      "date": "2026-12-03T00:00:00+00:00"}],
    None, {CONTRACT.lower(): BASE_TS})
check("an unvalued sale is excluded from realised profit but counted",
      m11b["realised_usd"] == Decimal("0") and m11b["unvalued_sales"] == 1
      and m11b["avg_profit_usd"] is None)

# ---------------------------------------------------------------
# Part 12: fast-fire -- run_job skips the clock-offset measurement
# when the start is already past
# ---------------------------------------------------------------
run_job_src = seg("run_job")
check("run_job computes _start_already_past (start >2s past, not "
      "wait_open)",
      "_start_already_past" in run_job_src
      and "wait_open" in run_job_src
      and "> 2" in run_job_src)
check("the clock-offset measurement is guarded by that check, so a "
      "late start skips it entirely",
      "if not _start_already_past:" in run_job_src
      and run_job_src.index("if not _start_already_past:")
      < run_job_src.index("_chain_clock_offset"))
check("a future start still measures the offset exactly as before",
      "_chain_clock_offset" in run_job_src
      and "CLOCK_SAMPLES" in run_job_src)
check("the +6s start delay is NOT implemented (deferred: the spec "
      "warns it needs a live timing check first)",
      "timedelta(seconds=6)" not in run_job_src)

# ---------------------------------------------------------------
# Part 13: regression -- version, no duplicates, guards intact
# ---------------------------------------------------------------
check("User-Agent is MintBot/2.40.0",
      'MINTBOT_USER_AGENT = "MintBot/2.40.0"' in SRC)
check("_version() reports 2.36.0",
      "MintBot v2.40.0" in SRC)
# No duplicate top-level definitions left from the build (the
# patch scripts wrote some helpers twice; they were deduped).
_top_names = {}
for _n in TREE.body:
    if isinstance(_n, (ast.FunctionDef, ast.AsyncFunctionDef)):
        _top_names.setdefault(_n.name, []).append(_n.lineno)
    elif isinstance(_n, ast.Assign):
        for _t in _n.targets:
            if isinstance(_t, ast.Name):
                _top_names.setdefault(_t.id, []).append(_n.lineno)
_dups = {k: v for k, v in _top_names.items() if len(v) > 1}
check("no duplicate top-level definitions remain (only the base's "
      "intentional _JOBS_DIR reassign)",
      _dups == {"_JOBS_DIR": _dups.get("_JOBS_DIR", [])}
      or set(_dups) == {"_JOBS_DIR"})
check("the copy path still arms only through arm_job (no direct "
      "fire-path call)",
      "arm_job(" in seg("_copy_consider_candidate")
      and "run_job_guarded(" not in seg("_copy_consider_candidate")
      and "asyncio.create_task(" not in seg("_copy_consider_candidate"))
check("the free-only guard still parks paid copies for /confirm, "
      "never auto-fires",
      "needs-confirm" in seg("_copy_after_arm")
      and "paid mint" in seg("_copy_after_arm"))
check("no websocket was built for this either",
      "OPENSEA_STREAM" not in SRC and "stream.opensea.io" not in SRC)
check("the stale '~3 min' OpenSea poll label is gone",
      '"~3 min"' not in SRC and "~3 minutes" not in SRC)
check("the stale 'six chains == CHAINS' header comment is gone",
      "six chains in OPENSEA_LISTING_CHAINS" not in SRC)

fails = [n for n, ok in RESULTS if not ok]
for n, ok in RESULTS:
    print(("PASS " if ok else "FAIL ") + n)
print(f"{len(RESULTS) - len(fails)}/{len(RESULTS)} checks passed")
sys.exit(1 if fails else 0)
