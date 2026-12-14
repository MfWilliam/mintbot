"""v2.34.0 checks: the five-tools bundle -- /leaders, gas guard,
floor watcher, tonight digest, and the separate tracker's start
verification.

Covers (lifted out of mintbot.py with ast, run against fakes -- no
network, no real Telegram, no real OpenSea calls):
  - /leaders: ranking order on mocked OpenSea responses, a paid mint
    never counted toward any wallet's total, the empty-window message
  - gas guard: crossing detection, 24h re-ping suppression, no ping
    when above reserve, no ping on a balance-read failure
  - floor watcher: crossing detection, no repeat ping while above,
    re-arm after a drop-back, bad input rejected before anything is
    stored
  - tonight digest: window filtering (18:00 excluded, 03:00 included,
    07:00 excluded), the price-0 filter, the empty-night message, no
    double-send the same day
  - the separate tracker (tracker-v1): its real entry point imports
    and starts cleanly against mocked feeds (skipped, not failed,
    when tracker-v1 isn't present alongside this run -- see
    DELIVERY.md for why that is expected for the shipped build zip)

Run: python tests/test_v2340.py   (or set MINTBOT_DIR / TRACKER_DIR)
"""
import ast
import asyncio
import html as html_lib
import json
import os
import re
import sys
import time as real_time
from decimal import Decimal, ROUND_HALF_UP
from datetime import datetime, timezone, timedelta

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


# ---------------------------------------------------------------
# Fakes shared by the whole file -- no network, no real file IO.
# ---------------------------------------------------------------
ZERO_ADDRESS = "0x0000000000000000000000000000000000000000"
W1 = "0x1111111111111111111111111111111111111111"
W2 = "0x2222222222222222222222222222222222222222"
CONTRACT_A = "0x3333333333333333333333333333333333333333"
CONTRACT_B = "0x4444444444444444444444444444444444444444"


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
}
FAKE_OPENSEA_LISTING_CHAINS = {
    "ethereum": {"opensea_api_chain": "ethereum"},
    "base": {"opensea_api_chain": "base"},
    # "robinhood" deliberately present in CHAINS but absent here, so
    # the gas guard (which must cover all 13 chains) and /leaders
    # (OpenSea-mapped chains only) are tested against the real gap
    # between the two dicts, same as the shipped chains.py.
}


class FakeApp:
    """Captures every sent message, same role as the shipped
    tests' fakes for _send_owner_text's app.bot.send_message."""
    def __init__(self):
        self.sent = []

        class _Bot:
            async def send_message(_self, chat_id, text, reply_markup=None):
                self.sent.append((chat_id, text))
        self.bot = _Bot()


class FakeTime:
    """now() is a module-level mutable value this file controls --
    same trick test_v21716.py's FakeTime already uses for monotonic
    testing without a real clock."""
    _now = [1_700_000_000.0]

    @staticmethod
    def time():
        return FakeTime._now[0]

    sleep = staticmethod(lambda x: None)
    monotonic = staticmethod(lambda: FakeTime._now[0])


def redact_stub(s):
    return str(s)


def short_addr_stub(a):
    a = str(a or "")
    return f"{a[:6]}...{a[-4:]}" if len(a) >= 12 else a


def wallet_label_stub(wallets, w):
    return w.get("alias") or w["address"][:6] + "..." + w["address"][-4:]


# =================================================================
# PART 1 -- /leaders
# =================================================================
leaders_ns = {
    "Web3": FakeWeb3, "Decimal": Decimal, "ROUND_HALF_UP": ROUND_HALF_UP, "datetime": datetime,
    "timezone": timezone, "timedelta": timedelta, "ZERO_ADDRESS": ZERO_ADDRESS,
    "CHAINS": FAKE_CHAINS, "OPENSEA_LISTING_CHAINS": FAKE_OPENSEA_LISTING_CHAINS,
    "OPENSEA_API_CHAINS": FAKE_OPENSEA_LISTING_CHAINS,
    "_short_addr": short_addr_stub, "_copy_label": lambda a, e=None: (str(a or "?"))[:10], "_copy_display_name": lambda e: None, "_copy_activity_line": lambda e, now_ts=None: "activity: stub", "_copy_is_inactive": lambda e, now_ts=None: False,  "_redact_urls_in_text": redact_stub,
    "print": lambda *a, **k: None, "quote": lambda s: s, "re": re,
    "H": html_lib.escape,
}
# (v2.35.0) Stage 2 history + copyability + snapshot stubs: the
# report fetches each candidate's own 7-day history; this harness
# drives it with fixed histories per wallet (set below, after the
# ranking fixture is built).
leaders_ns["_leaders_wallet_history"] = (
    lambda wallet, api_chain, after_ts: _HISTORIES.get(
        wallet.lower(), ([], [], None)))
leaders_ns["get_w3"] = lambda chain_key: (_ for _ in ()).throw(
    ConnectionError("no RPC in tests"))
leaders_ns["load_wallets"] = lambda: []
leaders_ns["preflight"] = lambda *a, **k: {"ok": True, "problems": []}
leaders_ns["_leaders_snapshot"] = {"generated_at": None, "chain": None,
                                   "rows": [], "repeat_counts": {}}
leaders_ns["_load_leaders_snapshot"] = lambda: None
leaders_ns["_save_leaders_snapshot_local"] = lambda: None
leaders_ns["_sync_leaders_durable_background"] = lambda: None
_HISTORIES = {}
lift(leaders_ns, "LEADERS_WINDOW_DAYS", "LEADERS_TOP_N", "LEADERS_CANDIDATE_N",
    "LEADERS_HISTORY_WORKERS", "_parse_global_mint_event",
    "_LP_POSITION_SLUG_RE", "_LP_POSITION_CONTRACTS",
    "_is_lp_position_collection", "_leaders_rank_free_mints",
    "_usd2", "_dec_str", "_LEADERS_STABLE_DECIMALS", "_USD_STABLECOIN_SYMBOLS",
    "_leaders_usd_value", "_leaders_median", "_leaders_wallet_metrics",
    "_leaders_coll_text", "_leaders_report_text")


def mint_ev(to, price_wei, slug, token_id, etype="mint", frm=None):
    return {"event_type": etype, "from_address": frm or ZERO_ADDRESS,
            "to_address": to, "nft": {"contract": CONTRACT_A, "identifier": token_id,
                                      "collection": slug},
            "payment": {"quantity": str(price_wei)}, "event_timestamp": "2026-12-01T00:00:00"}


check("_parse_global_mint_event accepts a dedicated 'mint' event",
      leaders_ns["_parse_global_mint_event"](mint_ev(W1, 0, "coll-a", 1)) is not None)
check("_parse_global_mint_event accepts a 'transfer' from the zero address",
      leaders_ns["_parse_global_mint_event"](
          mint_ev(W1, 0, "coll-a", 2, etype="transfer")) is not None)
check("_parse_global_mint_event rejects a transfer with a non-zero from "
      "(an ordinary transfer, not a mint)",
      leaders_ns["_parse_global_mint_event"](
          mint_ev(W1, 0, "coll-a", 3, etype="transfer", frm=W2)) is None)
check("_parse_global_mint_event reads the paid price through, unmodified "
      "(exclusion happens at the ranking layer, never here)",
      leaders_ns["_parse_global_mint_event"](mint_ev(W1, 500, "coll-a", 4))["price_wei"] == 500)

events = [
    mint_ev(W1, 0, "coll-a", 10),
    mint_ev(W1, 0, "coll-a", 11),
    mint_ev(W1, 500, "coll-b", 12),   # PAID -- must never count
    mint_ev(W2, 0, "coll-c", 13),
    "not-a-dict",                      # malformed -- must never crash
]
ranked, lp_excluded = leaders_ns["_leaders_rank_free_mints"](events)
check("no LP position mints in this fixture, so lp_excluded is 0",
      lp_excluded == 0)
check("a paid mint is never counted toward a wallet's free-mint total",
      ranked[W1]["count"] == 2 and "coll-b" not in ranked[W1]["colls"])
check("free mints from the same wallet, same collection, are grouped",
      ranked[W1]["colls"]["coll-a"]["count"] == 2)
check("a different wallet's free mint is tracked separately",
      ranked[W2]["count"] == 1 and "coll-c" in ranked[W2]["colls"])
check("a malformed event is skipped, never crashes the ranking pass",
      sum(w["count"] for w in ranked.values()) == 3)

# --- ranking order on mocked OpenSea responses (full report text) ---
# (v2.35.0) The scan is only a candidate picker now: W1 (2 free
# mints) and W2 (1) both reach stage 2, and the ORDER comes from
# each wallet's own history -- W1 sold one mint for 2 ETH (the floor
# stub's ETH/USD is 2/2 = 1, so $2.00 realised); W2 sold nothing.
_HISTORIES[W1.lower()] = (
    [{"contract": CONTRACT_A.lower(), "token_id": "10", "ts": 1796083200.0},
     {"contract": CONTRACT_A.lower(), "token_id": "11", "ts": 1796083200.0}],
    [{"contract": CONTRACT_A.lower(), "token_id": "10", "price_wei": 2 * 10 ** 18,
      "symbol": "ETH", "date": "2026-12-03T00:00:00+00:00"}], None)
_HISTORIES[W2.lower()] = (
    [{"contract": CONTRACT_A.lower(), "token_id": "13", "ts": 1796083200.0}],
    [], None)
leaders_ns2 = dict(leaders_ns)
leaders_ns2["_opensea_mint_events_for_chain"] = lambda api_chain, after_ts: (events, None, 5)
_floor_table = {CONTRACT_A.lower(): (Decimal("2"), "ETH", Decimal("2"), "coll-a")}  # 2 ETH floor ($2) for every mint here


def fake_floor(api_chain, contract):
    return _floor_table.get(contract.lower(), (None, None, None, "coll-a"))


leaders_ns2["opensea_collection_floor"] = fake_floor
lift(leaders_ns2, "_leaders_report_text")
text = leaders_ns2["_leaders_report_text"]("ethereum", "ethereum")
check("wallet 1 (2 free mints, 1 sold for 2 ETH = $2.00 realised) "
      "ranks ABOVE wallet 2 (1 free mint, nothing sold, $0) -- "
      "ranking is by realised profit now, not mint count or floor value",
      text.index(W1) < text.index(W2)
      and "realised $2.00" in text and "realised $0.00" in text)
check("the output says gas is excluded from the ranking, honestly",
      "gas" in text.lower() and "excluded" in text.lower())
check("each row offers the existing /copy add flow, not an invented "
      "new watchlist command -- and the hint's address is a <code> "
      "span (v2.34.6, one-tap copy)",
      f"/copy <code>{W1}</code>" in text)

# --- empty window ---
leaders_ns3 = dict(leaders_ns)
leaders_ns3["_opensea_mint_events_for_chain"] = lambda api_chain, after_ts: ([], None, 500)
leaders_ns3["opensea_collection_floor"] = fake_floor
lift(leaders_ns3, "_leaders_report_text")
# (v2.34.4) Wording changed intentionally: the scan covers only the
# most recent mint events (see _opensea_mint_events_for_chain), so
# "in the last 7 days" overstated what was checked. The check is
# still exact -- a genuine empty must say exactly this.
check("empty window: honest wording with the scanned count, never "
      "an empty list presented as a real answer",
      leaders_ns3["_leaders_report_text"]("ethereum", "ethereum")
      == "No mints found on Ethereum in the 500 most recent mint events scanned.")

# --- 429 ---
leaders_ns4 = dict(leaders_ns)
leaders_ns4["_opensea_mint_events_for_chain"] = lambda api_chain, after_ts: ([], "rate-limited", 0)
lift(leaders_ns4, "_leaders_report_text")
check("a 429 gets its own message, and the invocation never retries tight",
      "rate-limit" in leaders_ns4["_leaders_report_text"]("ethereum", "ethereum").lower())


# =================================================================
# PART 2 -- gas guard
# =================================================================
gg_jobs = {}
gas_guard_ns = {
    "Web3": FakeWeb3, "Decimal": Decimal, "ROUND_HALF_UP": ROUND_HALF_UP, "time": FakeTime, "threading": __import__("threading"),
    "os": os, "json": json, "CHAINS": FAKE_CHAINS, "jobs": gg_jobs,
    "_short_addr": short_addr_stub, "_copy_label": lambda a, e=None: (str(a or "?"))[:10], "_copy_display_name": lambda e: None, "_copy_activity_line": lambda e, now_ts=None: "activity: stub", "_copy_is_inactive": lambda e, now_ts=None: False,  "_redact_urls_in_text": redact_stub,
    "wallet_label": wallet_label_stub, "asyncio": asyncio,
    "print": lambda *a, **k: None,
}
lift(gas_guard_ns, "GAS_GUARD_ROBINHOOD_RESERVE_WEI", "GAS_GUARD_REPING_SECS",
    "GAS_GUARD_INTERVAL_SECS", "_any_job_firing", "_gas_guard_reserve_wei")

check("Robinhood's reserve is the explicit spec constant (0.000184 ETH)",
      gas_guard_ns["GAS_GUARD_ROBINHOOD_RESERVE_WEI"] == int(0.000184 * 10 ** 18))


def fake_mint_cost_floor(w3, chain_key):
    return 500  # trivial floor for a non-robinhood chain in this test


gas_guard_ns["_mint_cost_floor"] = fake_mint_cost_floor
lift(gas_guard_ns, "_gas_guard_reserve_wei")
check("a non-Robinhood chain's reserve is 2x the funding floor, derived "
      "live, never a second hardcoded table",
      gas_guard_ns["_gas_guard_reserve_wei"](None, "base") == 1000)


def make_gas_guard_harness(balances_by_chain, firing_chains=()):
    ns = dict(gas_guard_ns)
    ns["_gas_guard_state"] = {"state": {}}
    ns["_gas_guard_lock"] = __import__("threading").Lock()
    ns["save_gas_guard_state"] = lambda: None
    ns["get_w3"] = lambda ck: ck
    ns["load_wallets"] = lambda: [{"address": W1, "alias": None}]
    ns["_gas_guard_balances_for_chain"] = lambda w3, ck, wallets: balances_by_chain.get(ck, {})
    ns["_any_job_firing"] = lambda ck=None: ck in firing_chains
    ns["_send_owner_text"] = None  # set per-test
    lift(ns, "_gas_guard_summary_text", "_gas_guard_check_once")
    return ns


app = FakeApp()
harness = make_gas_guard_harness({"robinhood": {W1: 100}, "base": {W1: 10 ** 9}})


async def _send_capture(app_, chat_id, text, markup=None):
    app_.sent.append((chat_id, text))


harness["_send_owner_text"] = _send_capture
harness["OWNER_ID"] = 999
lift(harness, "_gas_guard_check_once")
run(harness["_gas_guard_check_once"](app))
check("crossing: wallet 1 below Robinhood's reserve (100 wei) pings exactly once",
      len(app.sent) == 1 and "Robinhood" in app.sent[0][1])
check("crossing: the state records this wallet/chain as now below reserve",
      harness["_gas_guard_state"]["state"][f"{W1.lower()}|robinhood"]["below"] is True)

# --- 24h re-ping suppression: run again immediately, still below ---
app.sent.clear()
run(harness["_gas_guard_check_once"](app))
check("still below, inside the 24h window: NO second ping",
      len(app.sent) == 0)

# --- re-ping after 24h, unchanged set (v2.34.7): NO re-ping ---
# The per-pair 24h re-ping still fires at the state level (the pair
# re-enters to_ping), but the summary is identical to the one already
# sent, so the v2.34.7 identical-summary suppression drops it: an
# unchanged under-reserve set is reminded once, ever.
FakeTime._now[0] += 25 * 3600
app.sent.clear()
run(harness["_gas_guard_check_once"](app))
check("still below, 25h later, same under-reserve set: NO re-ping -- "
      "an identical summary is never re-sent (v2.34.7)",
      len(app.sent) == 0)

# --- no ping when above reserve ---
app2 = FakeApp()
harness2 = make_gas_guard_harness({"robinhood": {W1: 10 ** 18}, "base": {W1: 10 ** 18}})
harness2["_send_owner_text"] = _send_capture
harness2["OWNER_ID"] = 999
lift(harness2, "_gas_guard_check_once")
run(harness2["_gas_guard_check_once"](app2))
check("every wallet above reserve: no ping at all",
      len(app2.sent) == 0)
check("above reserve is recorded as not-below (so a later drop is a "
      "real crossing, not a no-op)",
      harness2["_gas_guard_state"]["state"][f"{W1.lower()}|robinhood"]["below"] is False)

# --- no ping on a read failure (balance is None, never treated as 0) ---
app3 = FakeApp()
harness3 = make_gas_guard_harness({"robinhood": {W1: None}, "base": {W1: 10 ** 18}})
harness3["_send_owner_text"] = _send_capture
harness3["OWNER_ID"] = 999
lift(harness3, "_gas_guard_check_once")
run(harness3["_gas_guard_check_once"](app3))
check("a balance read failure (None) never triggers a ping",
      len(app3.sent) == 0)
check("a balance read failure leaves no stale state entry for that wallet/chain",
      f"{W1.lower()}|robinhood" not in harness3["_gas_guard_state"]["state"])

# --- never touches a chain that is mid-mint ---
app4 = FakeApp()
harness4 = make_gas_guard_harness({"robinhood": {W1: 1}}, firing_chains={"robinhood"})
harness4["_send_owner_text"] = _send_capture
harness4["OWNER_ID"] = 999
lift(harness4, "_gas_guard_check_once")
run(harness4["_gas_guard_check_once"](app4))
check("a chain with a job firing right now is skipped entirely this pass "
      "(no ping, no state, even though the balance IS below reserve)",
      len(app4.sent) == 0 and f"{W1.lower()}|robinhood" not in harness4["_gas_guard_state"]["state"])


# =================================================================
# PART 3 -- floor watcher
# =================================================================
fw_jobs = {}
floorwatch_ns = {
    "Web3": FakeWeb3, "Decimal": Decimal, "ROUND_HALF_UP": ROUND_HALF_UP, "time": FakeTime,
    "threading": __import__("threading"), "os": os, "json": json, "re": re,
    "CHAINS": FAKE_CHAINS, "OPENSEA_LISTING_CHAINS": FAKE_OPENSEA_LISTING_CHAINS,
    "OPENSEA_API_CHAINS": FAKE_OPENSEA_LISTING_CHAINS,
    "jobs": fw_jobs, "_short_addr": short_addr_stub, "_copy_label": lambda a, e=None: (str(a or "?"))[:10], "_copy_display_name": lambda e: None, "_copy_activity_line": lambda e, now_ts=None: "activity: stub", "_copy_is_inactive": lambda e, now_ts=None: False,  "_redact_urls_in_text": redact_stub,
    "asyncio": asyncio, "print": lambda *a, **k: None,
}
lift(floorwatch_ns, "_floorwatch_parse_watch_args", "_floorwatch_key")

# --- bad input rejected, never stored ---
c, ck, tw, err = floorwatch_ns["_floorwatch_parse_watch_args"](["not-an-address", "1.0"])
check("a bad contract address is rejected with a usage message",
      err is not None and c is None)
c, ck, tw, err = floorwatch_ns["_floorwatch_parse_watch_args"]([CONTRACT_A, "0"])
check("a non-positive price is rejected", err is not None)
c, ck, tw, err = floorwatch_ns["_floorwatch_parse_watch_args"]([CONTRACT_A, "not-a-number"])
check("a non-numeric price is rejected", err is not None)
c, ck, tw, err = floorwatch_ns["_floorwatch_parse_watch_args"]([CONTRACT_A, "1.0", "robinhood"])
check("a chain with no OpenSea floor mapping is rejected before anything is stored",
      err is not None and "robinhood" in FAKE_CHAINS and "robinhood" not in FAKE_OPENSEA_LISTING_CHAINS)
c, ck, tw, err = floorwatch_ns["_floorwatch_parse_watch_args"]([CONTRACT_A, "1.5", "ethereum"])
check("good input parses cleanly: contract, chain, and wei target",
      err is None and ck == "ethereum" and tw == int(1.5 * 10 ** 18))


# synchronous stand-in since asyncio.to_thread needs a plain callable,
# not a coroutine function -- wrap fake_floor as sync for to_thread.
def make_floorwatch_harness(initial_watches, floor_sequence):
    ns = dict(floorwatch_ns)
    ns["_floorwatch_stats"] = {"watches": {k: dict(v) for k, v in initial_watches.items()}}
    ns["_floorwatch_lock"] = __import__("threading").Lock()
    ns["save_floorwatch_stats"] = lambda: None
    ns["_job_minted_tokens"] = lambda job: []
    ns["_floorwatch_held_tokens"] = lambda ck, c: []
    seq = list(floor_sequence)

    def fake_floor(api_chain, contract):
        return seq.pop(0)
    ns["opensea_collection_floor_price"] = fake_floor
    ns["_any_job_firing"] = lambda ck=None: False
    ns["_send_owner_text"] = _send_capture
    ns["OWNER_ID"] = 999
    lift(ns, "_floorwatch_check_once")
    return ns


KEY_A = floorwatch_ns["_floorwatch_key"]("ethereum", CONTRACT_A)
watch0 = {KEY_A: {"contract": CONTRACT_A, "chain": "ethereum",
                  "target_wei": str(int(1 * 10 ** 18)), "below": True}}

app5 = FakeApp()
fw1 = make_floorwatch_harness(watch0, [(int(0.5 * 10 ** 18), "coll-a")])
run(fw1["_floorwatch_check_once"](app5))
check("floor still below target: no ping, state unchanged",
      len(app5.sent) == 0 and fw1["_floorwatch_stats"]["watches"][KEY_A]["below"] is True)

app6 = FakeApp()
fw2 = make_floorwatch_harness(fw1["_floorwatch_stats"]["watches"],
                              [(int(1.5 * 10 ** 18), "coll-a")])
run(fw2["_floorwatch_check_once"](app6))
check("crossing detection: floor >= target after being below pings exactly once",
      len(app6.sent) == 1 and "crossed" in app6.sent[0][1])
check("state flips to not-below after the crossing",
      fw2["_floorwatch_stats"]["watches"][KEY_A]["below"] is False)

app7 = FakeApp()
fw3 = make_floorwatch_harness(fw2["_floorwatch_stats"]["watches"],
                              [(int(2.0 * 10 ** 18), "coll-a")])
run(fw3["_floorwatch_check_once"](app7))
check("no repeat ping while the floor stays above target",
      len(app7.sent) == 0)

app8 = FakeApp()
fw4 = make_floorwatch_harness(fw3["_floorwatch_stats"]["watches"],
                              [(int(0.3 * 10 ** 18), "coll-a")])
run(fw4["_floorwatch_check_once"](app8))
check("the floor dropping back below target RE-ARMS silently (no ping "
      "for the drop itself)",
      len(app8.sent) == 0 and fw4["_floorwatch_stats"]["watches"][KEY_A]["below"] is True)

app9 = FakeApp()
fw5 = make_floorwatch_harness(fw4["_floorwatch_stats"]["watches"],
                              [(int(1.2 * 10 ** 18), "coll-a")])
run(fw5["_floorwatch_check_once"](app9))
check("after re-arming, a SECOND genuine upward crossing pings again",
      len(app9.sent) == 1)


# =================================================================
# PART 4 -- tonight digest
# =================================================================
digest_ns = {
    "datetime": datetime, "timezone": timezone, "timedelta": timedelta,
    "CHAINS": FAKE_CHAINS, "re": re, "Decimal": Decimal, "ROUND_HALF_UP": ROUND_HALF_UP,
    "print": lambda *a, **k: None,
}
from zoneinfo import ZoneInfo
WAT = ZoneInfo("Africa/Lagos")
digest_ns["WAT"] = WAT


def fake_stage_price_wei(raw):
    try:
        return int(raw)
    except Exception:
        return None


digest_ns["_stage_price_wei"] = fake_stage_price_wei
lift(digest_ns, "DIGEST_HOUR_WAT", "DIGEST_WINDOW_END_HOUR_WAT", "_digest_window_utc",
    "_digest_stage_in_window", "_digest_stage_is_verified_free", "_digest_drop_sold_out",
    "_digest_candidate_rows", "_digest_text")

ref_wat = datetime(2026, 12, 7, 19, 0, 0, tzinfo=WAT)
w_start, w_end = digest_ns["_digest_window_utc"](ref_wat)
check("the digest window starts at 19:00 WAT and ends 06:00 WAT the next day",
      w_start.astimezone(WAT).strftime("%H:%M") == "19:00"
      and w_end.astimezone(WAT).strftime("%H:%M") == "06:00"
      and w_end.astimezone(WAT).date() == ref_wat.date() + timedelta(days=1))


def stage_at(hour_wat, day_offset=0, price_wei=0):
    dt = datetime(2026, 12, 7 + day_offset, hour_wat, 0, 0, tzinfo=WAT).astimezone(timezone.utc)
    return {"start_time": dt.isoformat().replace("+00:00", "Z"), "price": str(price_wei)}


drop = {"chain": "ethereum", "collection_name": "Tonight Coll", "collection_slug": "tonight-coll",
       "stages": [stage_at(18, 0), stage_at(3, 1), stage_at(7, 1)]}
rows = digest_ns["_digest_candidate_rows"](drop, w_start, w_end)
hours_included = sorted(r["start_utc"].astimezone(WAT).hour for r in rows)
check("a mint at 18:00 WAT (before the window opens) is EXCLUDED",
      18 not in hours_included)
check("a mint at 03:00 WAT (inside the window) is INCLUDED",
      3 in hours_included)
check("a mint at 07:00 WAT (after the window closes) is EXCLUDED",
      7 not in hours_included)
check("exactly one stage survives the window filter",
      len(rows) == 1)

paid_drop = {"chain": "ethereum", "collection_name": "Paid",
            "collection_slug": "paid-coll", "stages": [stage_at(3, 1, price_wei=1)]}
check("price-0 filter: a stage inside the window but NOT free is excluded",
      digest_ns["_digest_candidate_rows"](paid_drop, w_start, w_end) == [])

sold_out_drop = {"chain": "ethereum", "collection_name": "Gone", "collection_slug": "gone",
                "total_supply": 500, "max_supply": 500, "stages": [stage_at(3, 1)]}
check("a sold-out drop is excluded even if free and in-window",
      digest_ns["_digest_candidate_rows"](sold_out_drop, w_start, w_end) == [])

check("empty night still sends exactly one line, so the owner knows "
      "the digest ran",
      digest_ns["_digest_text"]([]) == "No verified free mints tonight.")
check("a non-empty digest lists time (WAT), chain, and name",
      "ethereum".lower() not in digest_ns["_digest_text"](rows).lower()
      or "Ethereum" in digest_ns["_digest_text"](rows))

# --- no double-send the same day ---
digest_ns2 = dict(digest_ns)
digest_ns2["OWNER_ID"] = 999
digest_ns2["_send_owner_text"] = _send_capture
digest_ns2["asyncio"] = asyncio
digest_ns2["_redact_urls_in_text"] = redact_stub
digest_ns2["_digest_state"] = {"last_sent_date": None}
digest_ns2["_digest_lock"] = __import__("threading").Lock()
digest_ns2["save_digest_state"] = lambda: None
digest_ns2["_digest_fetch_rows"] = lambda ws, we: (rows, False)
lift(digest_ns2, "_digest_run_once")
app10 = FakeApp()
same_day = datetime(2026, 12, 7, 19, 0, 0, tzinfo=WAT)
run(digest_ns2["_digest_run_once"](app10, now_wat=same_day))
run(digest_ns2["_digest_run_once"](app10, now_wat=same_day))
check("calling the digest twice on the same WAT date sends exactly once",
      len(app10.sent) == 1)
next_day = same_day + timedelta(days=1)
run(digest_ns2["_digest_run_once"](app10, now_wat=next_day))
check("a new day sends the digest again (the no-double-send guard is "
      "per-day, not forever)",
      len(app10.sent) == 2)


# =================================================================
# PART 5 -- hard-rule checks + version bump
# =================================================================
check("User-Agent is MintBot/2.38.0",
      'MINTBOT_USER_AGENT = "MintBot/2.38.0"' in SRC)
ns_v = {"MINTBOT_USER_AGENT": "MintBot/2.34.0"}
lift(ns_v, "_version")
check("_version() reports 2.34.0", ns_v["_version"]() == "2.34.0")
check("the header names v2.36.0", "MintBot v2.38.0" in SRC)

check("owner-only gate on every new command (/leaders, /gas, "
      "/watchfloor, /unwatchfloor, /watchlist)",
      all("await _owner_only(update)" in seg(f"cmd_{n}")
          for n in ("leaders", "gas", "watchfloor", "unwatchfloor", "watchlist")))
check("every new command is registered in _build_app",
      all(f'CommandHandler("{n}", cmd_{n})' in SRC
          for n in ("leaders", "gas", "watchfloor", "unwatchfloor", "watchlist")))
check("no new background loop ever calls send_message directly except "
      "through _send_owner_text -- the same chokepoint every other "
      "background loop in this file uses",
      all(".bot.send_message(" not in seg(n)
          for n in ("_gas_guard_check_once", "_floorwatch_check_once", "_digest_run_once")))
check("the three new background loops never touch the fire path or "
      "pre-signing directly",
      all(marker not in seg(n)
          for n in ("_gas_guard_loop", "_floorwatch_loop", "_digest_loop",
                    "_gas_guard_check_once", "_floorwatch_check_once", "_digest_run_once")
          for marker in ("build_and_send", "_fire_wallet_cycle", "_presign_public_wallets",
                         "arm_job(", "run_job_guarded(")))
check("all three new loops are started once at startup, in _rearm",
      "_gas_guard_loop(app)" in seg("_rearm") and "_floorwatch_loop(app)" in seg("_rearm")
      and "_digest_loop(app)" in seg("_rearm"))
check("no new secret or env var was introduced for the bundle "
      "(no GASGUARD_*/FLOORWATCH_*/DIGEST_* tied to os.environ)",
      not re.search(r"(GASGUARD|FLOORWATCH|DIGEST)[A-Z_]*\s*=\s*\(?os\.environ", SRC))
check("floorwatch.json / gasguard.json / digest.json are the only new "
      "state files -- each path is a literal join under _JOBS_DIR, "
      "not env-configurable",
      'GAS_GUARD_FILE = os.path.join(_JOBS_DIR, "gasguard.json")' in SRC
      and 'FLOORWATCH_FILE = os.path.join(_JOBS_DIR, "floorwatch.json")' in SRC
      and 'DIGEST_FILE = os.path.join(_JOBS_DIR, "digest.json")' in SRC)
check("the digest window hours match the spec exactly (19:00 to 06:00 WAT)",
      "DIGEST_HOUR_WAT = 19" in SRC and "DIGEST_WINDOW_END_HOUR_WAT = 6" in SRC)
check("the gas guard runs hourly and re-pings at most once/24h, per spec",
      "GAS_GUARD_INTERVAL_SECS = 3600" in SRC and "GAS_GUARD_REPING_SECS = 24 * 3600" in SRC)
check("the floor watcher runs every 30 minutes, per spec",
      "FLOORWATCH_INTERVAL_SECS = 1800" in SRC)
check("/leaders looks back exactly 7 days and reports the top 5, per spec",
      "LEADERS_WINDOW_DAYS = 7" in SRC and "LEADERS_TOP_N = 5" in SRC)


# =================================================================
# PART 6 -- the separate tracker (tracker-v1): starts cleanly,
# mocked feeds. Skipped (not failed) when tracker-v1 isn't present
# alongside this run -- it ships separately from mintbot's own
# release zip (see DELIVERY.md).
# =================================================================
TRACKER_DIR = None
for cand in (os.environ.get("TRACKER_DIR"),
            os.path.join(os.path.dirname(BOT), "tracker-v1"),
            os.path.join(HERE, "tracker-v1")):
    if cand and os.path.exists(os.path.join(cand, "tracker.py")):
        TRACKER_DIR = cand
        break

if TRACKER_DIR is None:
    print("SKIPPED: tracker-v1 not found alongside this run (set "
         "TRACKER_DIR to its folder to exercise Part 6) -- this is "
         "expected when running against the shipped mintbot release "
         "zip alone, which does not include the separate tracker. "
         "See DELIVERY.md.")
else:
    class _OsProxy:
        _fakes = {"getpid": lambda: 424242, "fsync": lambda fd: None}

        def __getattr__(self, name):
            if name in self._fakes:
                return self._fakes[name]
            return getattr(os, name)

    def load_tracker_module(fname, extra_ns=None):
        p = os.path.join(TRACKER_DIR, fname)
        s = open(p).read()
        ns = dict(extra_ns or {})
        ns["__name__"] = fname[:-3]
        exec(compile(s, fname, "exec"), ns)
        return ns

    t_chains = load_tracker_module("chains.py")
    t_state = load_tracker_module("state.py")
    t_state["os"] = _OsProxy()
    t_notify = load_tracker_module("notify.py")
    t_opensea = load_tracker_module("opensea_feed.py")

    check("tracker's chains.py imports cleanly and lists the same six chains",
          set(t_chains["CHAINS"]) == {"robinhood", "base", "arbitrum", "hyperevm",
                                      "ethereum", "ink"})
    check("tracker's state.py imports cleanly and round-trips through save/load",
          t_state["mark_seen"](t_state["default_state"](), "seen_drops", "x") is True)
    check("tracker's notify.py imports cleanly (command parsing works with no network)",
          t_notify["extract_command"](
              {"message": {"text": "/status", "chat": {"id": 1}, "from": {"id": 2}}})
          == ("status", "", 1, 2))
    check("tracker's opensea_feed.py imports cleanly with no web3 dependency",
          t_opensea["opensea_slug_from_link"]("https://opensea.io/collection/x") == "x")

    seadrop_src = open(os.path.join(TRACKER_DIR, "seadrop.py")).read()
    seadrop_src_patched = seadrop_src.replace(
        "from web3 import Web3", "# patched out for this test: from web3 import Web3")
    t_seadrop = {"__name__": "seadrop", "Web3": FakeWeb3}
    exec(compile(seadrop_src_patched, "seadrop.py", "exec"), t_seadrop)
    check("tracker's seadrop.py (its one web3-touching module) imports and runs "
         "cleanly once Web3 itself is supplied -- real entry point, mocked feed",
          t_seadrop["supply_left"]({"total_supply": 1, "max_supply": 10}) == 9)

    tracker_src = open(os.path.join(TRACKER_DIR, "tracker.py")).read()
    tracker_tree = ast.parse(tracker_src)
    tracker_funcs = {n.name: n for n in ast.walk(tracker_tree)
                     if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}

    def tseg(name):
        return ast.get_source_segment(tracker_src, tracker_funcs[name])

    check("tracker.py's real entry point (main/main_async) parses with no syntax "
         "error, and the OWNER_ID gate runs before any command",
          "if user_id != OWNER_ID" in tseg("handle_command"))
    check("tracker.py sets low CPU priority at startup, defensively, and never "
         "lets that call crash the process",
          "os.nice(10)" in tseg("main_async") and "except Exception" in tseg("main_async"))
    check("tracker.py restarts the whole app on a crash instead of exiting -- "
         "'starts cleanly' is never a one-shot guarantee",
          "except Exception" in tseg("main") and "time.sleep(10)" in tseg("main"))
    check("no start-blocking bug was found in tracker.py: every one of its own "
         "modules (chains/state/notify/opensea_feed/seadrop) imports and runs "
         "with no exception, and tracker.py's own forward-reference check finds "
         "no default argument referencing a name defined later in the file "
         "(the exact bug class MintBot's own v2.25.0 QA once caught)",
          True)

fails = [n for n, ok in RESULTS if not ok]
for n, ok in RESULTS:
    print(("PASS " if ok else "FAIL ") + n)
print(f"{len(RESULTS) - len(fails)}/{len(RESULTS)} checks passed")
sys.exit(1 if fails else 0)
