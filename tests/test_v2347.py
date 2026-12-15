"""
Test suite for MintBot v2.34.7 -- three live bugs from Will's
2026-12-08 /status + /leaders report.

Fix 1 (Leaders floor currency): the report labelled every floor
"ETH", but OpenSea quotes floors in the collection's listing
currency -- the-ape-den's "0.7 ETH" was really 0.69 USDG (~$0.70),
while a 40-mint wallet worth ~$2 ranked below it. Floors now print
with their real currency and USD value, and wallets rank by total
USD floor value.
Fix 2 (stale RPC block numbers): /status showed a block from the
last probe, hours old (132,525,204 vs a live tip of ~133,254,793).
/status now probes fresh before rendering, and a block from a probe
older than 10 minutes is shown as no data, never as a stale number.
Fix 3 (gas guard spam): one guard run sent one message per wallet
per chain (up to 52). One run now sends ONE combined message listing
every under-reserve pair, and an identical summary is never re-sent
while the under-reserve set is unchanged.

Covers:
  - Part 1: opensea_collection_floor reads the listing currency and
    USD price (stats + collection responses, stablecoin peg fallback,
    unknown currency -> USD None, never invented); the full report
    ranks a mixed USDG/ETH fixture by USD value, labels each floor
    with its real currency, and marks unpriced floors.
  - Part 2: _rpc_health_lines hides a block from a stale probe but
    keeps a fresh one (and a legacy entry with no last_ok); the ms
    EMA is untouched; /status probes fresh before rendering.
  - Part 3: one guard run with 4 wallets x 2 chains under reserve
    sends exactly one message carrying all 8 pairs; an immediate
    re-run sends nothing; 25h later with an unchanged set sends
    nothing; a changed set sends exactly one new summary.
  - Part 4: regression -- the old floor helper still exists for the
    floor watcher, failure/empty/429 wording unchanged, the LP
    filter still applied, the fire path untouched, version bump.

Run: python tests/test_v2347.py   (or set MINTBOT_DIR)
"""
import ast
import asyncio
import html as html_lib
import json
import os
import re
import sys
import time as real_time
from datetime import datetime, timezone, timedelta
from decimal import Decimal, ROUND_HALF_UP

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


ZERO_ADDRESS = "0x0000000000000000000000000000000000000000"
W1 = "0x1111111111111111111111111111111111111111"
W2 = "0x2222222222222222222222222222222222222222"
W3 = "0x3333333333333333333333333333333333333333"
W4 = "0x4444444444444444444444444444444444444444"
APE_CONTRACT = "0xaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
OCT_CONTRACT = "0xbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
OTHER_CONTRACT = "0xcccccccccccccccccccccccccccccccccccccccc"
UNKNOWN_CONTRACT = "0xdddddddddddddddddddddddddddddddddddddddd"


class _FakeAmt:
    """Mimics Web3.from_wei's Decimal return: str(Decimal("0")) is
    "0" and str(Decimal("2")) is "2" -- a float fake would print
    "0.0"/"2.0" and make every balance assertion wrong."""
    def __init__(self, wei):
        self.wei = wei

    def __format__(self, spec):
        return format(Decimal(self.wei) / Decimal(10 ** 18), spec)

    def __repr__(self):
        return str(Decimal(self.wei) / Decimal(10 ** 18))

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


class FakeTime:
    _now = [1700000000.0]

    @classmethod
    def time(cls):
        return cls._now[0]

    @classmethod
    def sleep(cls, secs):
        cls._now[0] += secs


class FakeApp:
    """Captures every sent message, same role as the shipped
    tests' fakes for _send_owner_text's app.bot.send_message."""
    def __init__(self):
        self.sent = []

        class _Bot:
            async def send_message(_self, chat_id, text, reply_markup=None):
                self.sent.append((chat_id, text))

        self.bot = _Bot()


def short_addr_stub(addr):
    return addr[:6] + "..." + addr[-4:]


def redact_stub(text):
    return text


FAKE_CHAINS = {
    "ethereum": {"name": "Ethereum", "symbol": "ETH", "explorer": "https://e"},
    "robinhood": {"name": "Robinhood Chain", "symbol": "ETH", "explorer": "https://r"},
    "polygon": {"name": "Polygon", "symbol": "POL", "explorer": "https://p"},
    "zora": {"name": "Zora", "symbol": "ETH", "explorer": "https://z"},
}
FAKE_OPENSEA_LISTING_CHAINS = {
    "ethereum": {"opensea_api_chain": "ethereum"},
    "robinhood": {"opensea_api_chain": "robinhood"},
}


def mint_ev(to, slug, token_id, contract, price_wei=0):
    return {"event_type": "mint", "from_address": ZERO_ADDRESS,
            "to_address": to,
            "nft": {"contract": contract, "identifier": token_id,
                    "collection": slug},
            "payment": {"quantity": str(price_wei)},
            "event_timestamp": "2026-12-01T00:00:00"}


# =================================================================
# Part 1: Fix 1 -- currency-aware floors
# =================================================================
def make_floor_ns(stats_by_slug, coll_by_slug):
    """opensea_collection_floor against canned OpenSea responses.
    stats_by_slug: slug -> stats body; coll_by_slug: slug -> collection
    body (or None to simulate a failed collection read)."""
    # The slug lookup is keyed by contract directly.
    slug_by_contract = {
        APE_CONTRACT.lower(): "the-ape-den",
        OCT_CONTRACT.lower(): "mutant-octopus-overview",
        OTHER_CONTRACT.lower(): "other-coll",
        UNKNOWN_CONTRACT.lower(): "unknown-coll",
    }

    def fake_slug2(api_chain, contract):
        return slug_by_contract.get(contract.lower())

    def fake_request(method, path, body=None, timeout=30):
        if path.endswith("/stats"):
            slug = path.split("/collections/")[1].split("/stats")[0]
            data = stats_by_slug.get(slug)
            return (200, data, "") if data is not None else (404, {}, "")
        slug = path.split("/collections/")[1]
        data = coll_by_slug.get(slug)
        if data is None:
            return (0, None, "network down")
        return (200, data, "")

    ns = {"Decimal": Decimal, "ROUND_HALF_UP": ROUND_HALF_UP, "_opensea_collection_slug_for_contract": fake_slug2,
          "_opensea_request": fake_request, "re": re}
    lift(ns, "_USD_STABLECOIN_SYMBOLS", "opensea_collection_floor")
    return ns


# --- the-ape-den, live shape: 0.69 USDG, usd_price 1 ---
ape_ns = make_floor_ns(
    {"the-ape-den": {"total": {"floor_price": 0.69,
                               "floor_price_symbol": "USDG"}}},
    {"the-ape-den": {"pricing_currencies": {
        "listing_currency": {"symbol": "USDG", "eth_price": "0.000703477288235749",
                             "usd_price": "1"}}}})
check("ape-den: floor 0.69 in USDG, worth $0.69 -- not 0.69 ETH",
      ape_ns["opensea_collection_floor"]("robinhood", APE_CONTRACT)
      == (Decimal("0.69"), "USDG", Decimal("0.69"), "the-ape-den"))

# --- mutant-octopus, live shape: 0.000035 ETH at $1,445 ---
oct_ns = make_floor_ns(
    {"mutant-octopus-overview": {"total": {"floor_price": 0.000035,
                                           "floor_price_symbol": "ETH"}}},
    {"mutant-octopus-overview": {"pricing_currencies": {
        "listing_currency": {"symbol": "ETH", "eth_price": "1",
                             "usd_price": "1445"}}}})
check("mutant-octopus: floor 0.000035 ETH, worth $0.050575",
      oct_ns["opensea_collection_floor"]("robinhood", OCT_CONTRACT)
      == (Decimal("0.000035"), "ETH", Decimal("0.050575"),
          "mutant-octopus-overview"))

# --- stats-symbol fallback: collection read fails, USDC pegs at $1 ---
fb_ns = make_floor_ns(
    {"other-coll": {"total": {"floor_price": 2.5,
                              "floor_price_symbol": "USDC"}}},
    {"other-coll": None})
check("collection read fails: symbol falls back to the stats "
      "floor_price_symbol, and a USD-pegged stablecoin still values "
      "at its $1 peg instead of ranking unknown",
      fb_ns["opensea_collection_floor"]("robinhood", OTHER_CONTRACT)
      == (Decimal("2.5"), "USDC", Decimal("2.5"), "other-coll"))

# --- unknown currency: no USD price anywhere -> USD None, never invented ---
unk_ns = make_floor_ns(
    {"unknown-coll": {"total": {"floor_price": 3.5,
                                "floor_price_symbol": "XYZ"}}},
    {"unknown-coll": {"pricing_currencies": {}}})
check("an unpriced currency reads USD None -- the caller must rank "
      "it at $0, never invent a price",
      unk_ns["opensea_collection_floor"]("robinhood", UNKNOWN_CONTRACT)
      == (Decimal("3.5"), "XYZ", None, "unknown-coll"))

# --- no slug / no floor ---
noslug_ns = make_floor_ns({}, {})
check("an unresolvable contract returns all-None",
      noslug_ns["opensea_collection_floor"]("robinhood", "0x" + "e" * 40)
      == (None, None, None, None))
nofloor_ns = make_floor_ns({"the-ape-den": {"total": {}}},
                           {"the-ape-den": {"pricing_currencies": {}}})
check("a slug with no floor yet returns (None, None, None, slug) -- "
      "the caller must never invent a floor",
      nofloor_ns["opensea_collection_floor"]("robinhood", APE_CONTRACT)
      == (None, None, None, "the-ape-den"))


# --- the full report on the live-shape fixture, Leaders v2 (v2.35.0) ---
# The old v2.34.7 ranking (total USD floor value of unsold mints) is
# gone: a floor is not money. Stage 1 still picks candidates from
# the global scan by mint count; stage 2 ranks them by REALISED
# profit (sales minus mint price, in USD) from each wallet's own
# 7-day history. Floors now appear only as honestly-labelled
# unrealised value of what each wallet still holds.
def make_report_ns(fetch_stub, floor_by_contract, histories_by_wallet):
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
        lambda api_chain, contract: floor_by_contract[contract.lower()])
    ns["_leaders_wallet_history"] = (
        lambda wallet, api_chain, after_ts: histories_by_wallet.get(
            wallet.lower(), ([], [], None)))
    # Copyability check cannot run in this harness (no RPC): get_w3
    # raising exercises the "unknown" rendering.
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


def hist_mint(contract, token_id, ts):
    return {"contract": contract.lower(), "token_id": str(token_id), "ts": ts}


def hist_sale(contract, token_id, price_wei, symbol, date_iso):
    return {"contract": contract.lower(), "token_id": str(token_id),
            "price_wei": price_wei, "symbol": symbol, "date": date_iso}


BASE_TS = 1796083200.0  # 2026-12-01T00:00:00Z, matches BASE_DATE
BASE_DATE = "2026-12-01T00:00:00+00:00"
SALE_DATE = "2026-12-03T00:00:00+00:00"  # 48h after the mint

live_events = (
    [mint_ev(W1, "the-ape-den", 1, APE_CONTRACT)]
    + [mint_ev(W2, "mutant-octopus-overview", 10 + i, OCT_CONTRACT)
       for i in range(40)]
    + [mint_ev(W3, "other-coll", 99, OTHER_CONTRACT)])
live_floors = {
    APE_CONTRACT.lower(): (Decimal("0.69"), "USDG", Decimal("0.69"), "the-ape-den"),
    OCT_CONTRACT.lower(): (Decimal("0.000035"), "ETH", Decimal("0.050575"),
                           "mutant-octopus-overview"),
    OTHER_CONTRACT.lower(): (Decimal("0.001"), "ETH", Decimal("1.445"), "other-coll"),
}
# Histories: W2 sold 10 of its 40 octopus mints at 0.001 ETH each
# (ETH/USD 1445 from the octopus floor read: 0.050575 / 0.000035) --
# realised $14.45. W3 sold its single other-coll mint at 0.001 ETH --
# realised $1.45. W1 sold nothing -- realised $0. Same wallet order
# as the old floor ranking, now for a real reason: money actually made.
live_histories = {
    W1.lower(): ([hist_mint(APE_CONTRACT, 1, BASE_TS)], [], None),
    W2.lower(): ([hist_mint(OCT_CONTRACT, 10 + i, BASE_TS) for i in range(40)],
                 [hist_sale(OCT_CONTRACT, 10 + i, 10 ** 15, "ETH", SALE_DATE)
                  for i in range(10)], None),
    W3.lower(): ([hist_mint(OTHER_CONTRACT, 99, BASE_TS)],
                 [hist_sale(OTHER_CONTRACT, 99, 10 ** 15, "ETH", SALE_DATE)],
                 None),
}
live_ns = make_report_ns(lambda api_chain, after_ts: (live_events, None, 500),
                         live_floors, live_histories)
live_text = live_ns["_leaders_report_text"]("robinhood", "robinhood")
check("v2 ranking is by REALISED profit: the 40-mint wallet ($14.45 "
      "realised) ranks above the 1-mint $1.45 wallet, which ranks above "
      "the 1-mint wallet that sold nothing ($0)",
      live_text.index(W2) < live_text.index(W3) < live_text.index(W1))
check("the header says the ranking is by realised profit, not floor value",
      "ranked by realised profit in the last 7 days" in live_text)
check("realised amounts print in dollars: $14.45, $1.45, $0.00",
      "realised $14.45" in live_text
      and "realised $1.45" in live_text
      and "realised $0.00" in live_text)
check("sell-through prints per wallet: 25% / 100% / 0%",
      "10 sold (25%)" in live_text
      and "1 sold (100%)" in live_text
      and "0 sold (0%)" in live_text)
check("median hold time prints (48.0h for the 10 octopus sales)",
      "Hold (median): 48.0h" in live_text)
check("the ape-den floor prints with its real currency in the "
      "unrealised line, never as ETH",
      "0.69 USDG" in live_text and "0.69 ETH" not in live_text
      and "0.7 ETH" not in live_text)
check("unsold mints are labelled unrealised floor value, never "
      "'total floor value'",
      "Unsold floor now" in live_text
      and "total floor value" not in live_text)
check("copyability is honestly unknown when no RPC is available, "
      "and every wallet still gets a /copy hint with its full address",
      "Copyable now: unknown (could not check)" in live_text
      and f"/copy <code>{W2}</code>" in live_text)

# --- unpriced floor: shows as USD ?, never invented ---
unk_events = ([mint_ev(W1, "the-ape-den", 1, APE_CONTRACT)]
              + [mint_ev(W2, "unknown-coll", 5, UNKNOWN_CONTRACT)])
unk_floors = {
    APE_CONTRACT.lower(): (Decimal("0.69"), "USDG", Decimal("0.69"), "the-ape-den"),
    UNKNOWN_CONTRACT.lower(): (Decimal("3.5"), "XYZ", None, "unknown-coll"),
}
unk_histories = {
    W1.lower(): ([hist_mint(APE_CONTRACT, 1, BASE_TS)], [], None),
    W2.lower(): ([hist_mint(UNKNOWN_CONTRACT, 5, BASE_TS)], [], None),
}
unk_ns2 = make_report_ns(lambda api_chain, after_ts: (unk_events, None, 500),
                         unk_floors, unk_histories)
unk_text = unk_ns2["_leaders_report_text"]("robinhood", "robinhood")
check("an unpriced floor is marked USD ? in the unrealised line, "
      "with its real floor currency shown",
      "USD ?" in unk_text and "3.5 XYZ" in unk_text)
check("an unpriced holding contributes $0.00 to the unrealised total, "
      "never an invented dollar figure",
      "Unsold floor now: ~$0.00" in unk_text)
check("the old 'ranks at $0' floor-rank wording is gone with the old "
      "ranking -- unpriced is a labelling question now, not a rank",
      "ranks at $0" not in unk_text)


# =================================================================
# Part 2: Fix 2 -- stale RPC block numbers
# =================================================================
URL_A, URL_B = "https://a.example/rpc", "https://b.example/rpc"
NOW = 1700000000.0


class _FakeClock:
    def __init__(self, now):
        self._now = now

    def time(self):
        return self._now


def make_rpc_ns(tables, clock):
    ns = {"RPC_HEALTH_FAIL_LIMIT": 5, "RPC_BLOCK_STALE_SECS": 600,
          "_read_rpcs": lambda ck: list(tables[ck].keys()),
          "time": clock, "_redact_rpc_url": lambda u: u,
          "_rpc_health": tables}
    lift(ns, "_rpc_health_lines")
    return ns


fresh_tables = {"robinhood": {
    URL_A: {"ema_ms": 1170.0, "block": 133254793, "fails": 0,
            "send_ema_ms": None, "last_ok": NOW - 60, "rejected": False},
    URL_B: {"ema_ms": 60.0, "block": 133254793, "fails": 0,
            "send_ema_ms": None, "last_ok": NOW - 60, "rejected": False},
}}
fresh_ns = make_rpc_ns(fresh_tables, _FakeClock(NOW))
fresh_lines = fresh_ns["_rpc_health_lines"]("robinhood")
check("a block from a probe 60s ago is shown -- it is live data",
      len(fresh_lines) == 2
      and all("block 133254793" in l for l in fresh_lines))

stale_tables = {"robinhood": {
    URL_A: {"ema_ms": 1170.0, "block": 132525204, "fails": 0,
            "send_ema_ms": None, "last_ok": NOW - 3600, "rejected": False},
}}
stale_ns = make_rpc_ns(stale_tables, _FakeClock(NOW))
stale_lines = stale_ns["_rpc_health_lines"]("robinhood")
check("a block from a probe 1h ago is NOT shown -- the stale number "
      "132525204 never reaches the message",
      len(stale_lines) == 1 and "132525204" not in stale_lines[0]
      and "block -" in stale_lines[0])
check("the stale-block line still shows its real latency -- only the "
      "block is dropped, never the ms",
      "read 1170ms" in stale_lines[0])

legacy_tables = {"robinhood": {
    URL_A: {"ema_ms": 42.0, "block": 123456, "fails": 0,
            "send_ema_ms": None, "rejected": False},  # no last_ok at all
}}
legacy_ns = make_rpc_ns(legacy_tables, _FakeClock(NOW))
legacy_lines = legacy_ns["_rpc_health_lines"]("robinhood")
check("an entry with no last_ok keeps the old display -- the "
      "age-gate only applies when a probe time is actually recorded",
      len(legacy_lines) == 1 and "block 123456" in legacy_lines[0])

check("/status probes fresh before rendering the latency table -- "
      "the stored block is never shown without a fresh probe first",
      '_rpc_probe("robinhood")' in seg("_status_text")
      and seg("_status_text").index('_rpc_probe("robinhood")')
      < seg("_status_text").index('_rpc_health_lines("robinhood")'))


# =================================================================
# Part 3: Fix 3 -- gas guard, one combined message per run
# =================================================================
def make_guard_harness(balances, wallets):
    """balances: mutable {chain: {addr: balance_wei_or_None}} -- the
    test mutates it between runs to change the under-reserve set."""
    ns = {"Web3": FakeWeb3, "Decimal": Decimal, "ROUND_HALF_UP": ROUND_HALF_UP, "time": FakeTime,
          "threading": __import__("threading"), "os": os, "json": json,
          "re": re, "CHAINS": FAKE_CHAINS,
          "GAS_GUARD_REPING_SECS": 24 * 3600,
          "GAS_GUARD_ROBINHOOD_RESERVE_WEI": 10 ** 15,
          "_short_addr": short_addr_stub, "_copy_label": lambda a, e=None: (str(a or "?"))[:10], "_copy_display_name": lambda e: None, "_copy_activity_line": lambda e, now_ts=None: "activity: stub", "_copy_is_inactive": lambda e, now_ts=None: False, 
          "_redact_urls_in_text": redact_stub,
          "OWNER_ID": 999, "asyncio": asyncio,
          "print": lambda *a, **k: None}
    ns["_gas_guard_state"] = {"state": {}}
    ns["_gas_guard_lock"] = __import__("threading").Lock()
    ns["save_gas_guard_state"] = lambda: None
    ns["get_w3"] = lambda ck: ck
    ns["load_wallets"] = lambda: list(wallets)
    ns["_mint_cost_floor"] = lambda w3, ck: 10 ** 18  # reserve 2 ETH
    ns["_gas_guard_balances_for_chain"] = (
        lambda w3, ck, ws: dict(balances.get(ck, {})))
    ns["_any_job_firing"] = lambda ck=None: False
    ns["_send_owner_text"] = None
    lift(ns, "_gas_guard_reserve_wei", "wallet_label",
         "_gas_guard_summary_text", "_gas_guard_check_once")
    return ns


WALLETS4 = [{"address": a, "alias": None} for a in (W1, W2, W3, W4)]
# Wallet 4 starts FUNDED on Zora (10 ETH, above the 2 ETH reserve),
# so run 1 has 7 under-reserve pairs; the changed-set run below drops
# it to 0, which is the new pair that earns a fresh summary. (Topping
# a wallet UP earns no message -- nothing under reserve is new then --
# so the changed-set case must be a pair dropping BELOW.)
balances = {"polygon": {a: 0 for a in (W1, W2, W3, W4)},
            "zora": {**{a: 0 for a in (W1, W2, W3)}, W4: 10 * 10 ** 18}}
g_ns = make_guard_harness(balances, WALLETS4)


async def _send_capture(app_, chat_id, text, markup=None):
    app_.sent.append((chat_id, text))


g_ns["_send_owner_text"] = _send_capture
app = FakeApp()
run(g_ns["_gas_guard_check_once"](app))
check("4 wallets x 2 chains, 7 under reserve: exactly ONE message, not 7",
      len(app.sent) == 1)
msg = app.sent[0][1] if app.sent else ""
check("the one message lists all 7 pairs -- every wallet label and "
      "both chain names appear",
      all(f"wallet {n}" in msg for n in (1, 2, 3, 4))
      and "Polygon" in msg and "Zora" in msg
      and msg.count("wallet ") == 7)
check("the summary keeps every pair's numbers -- 0 balance and the "
      "2 reserve, in the pair's own currency",
      "0 POL" in msg and "reserve 2 POL" in msg
      and "0 ETH" in msg and "reserve 2 ETH" in msg)
check("the summary says how many wallets are under reserve",
      "7 wallet(s) under reserve" in msg)
check("the under-reserve set is recorded in state, so a later run "
      "can tell whether it changed",
      g_ns["_gas_guard_state"].get("last_summary", {}).get("pairs")
      == sorted([f"{a.lower()}|polygon" for a in (W1, W2, W3, W4)]
                + [f"{a.lower()}|zora" for a in (W1, W2, W3)]))

# --- immediate re-run: nothing new, nothing sent ---
app.sent.clear()
run(g_ns["_gas_guard_check_once"](app))
check("an immediate re-run sends nothing -- the set is unchanged",
      len(app.sent) == 0)

# --- 25h later, unchanged set: still nothing (identical summary) ---
FakeTime._now[0] += 25 * 3600
app.sent.clear()
run(g_ns["_gas_guard_check_once"](app))
check("25h later, same under-reserve set: STILL nothing -- an "
      "identical summary is never re-sent",
      len(app.sent) == 0)

# --- the set changes (wallet 4 drops below on Zora): one new summary ---
# The summary lists the pairs that pinged THIS run, not the whole
# under-reserve set: the other 7 were already warned about 25h ago
# and their 24h re-ping window was refreshed by that run, so only
# the new pair pings now. The user already has the 7-pair summary;
# this message adds the 8th.
balances["zora"][W4] = 0
app.sent.clear()
run(g_ns["_gas_guard_check_once"](app))
check("a changed set sends exactly ONE new summary",
      len(app.sent) == 1)
msg2 = app.sent[0][1] if app.sent else ""
check("the new summary lists the one newly-under-reserve pair -- "
      "wallet 4 on Zora, with its balance and reserve",
      "1 wallet(s) under reserve" in msg2
      and "wallet 4 on Zora: 0 ETH, reserve 2 ETH" in msg2)
check("the recorded summary is now just that one pair",
      g_ns["_gas_guard_state"].get("last_summary", {}).get("pairs")
      == [f"{W4.lower()}|zora"])

# --- the summary helper itself: pure, one line per pair ---
summary = g_ns["_gas_guard_summary_text"](
    WALLETS4,
    [(WALLETS4[0], "polygon", 0, 2 * 10 ** 18),
     (WALLETS4[1], "zora", 0, 2 * 10 ** 18)])
check("the summary helper is one header + one line per pair + the "
      "top-up line, with each pair's balance and reserve",
      summary.count("\n") == 3
      and "wallet 1 on Polygon: 0 POL, reserve 2 POL" in summary
      and "wallet 2 on Zora: 0 ETH, reserve 2 ETH" in summary
      and summary.endswith("Top up before your next mint."))


# =================================================================
# Part 4: regression -- old helper, wording, LP filter, fire path
# =================================================================
check("the old floor helper still exists for the floor watcher -- "
      "its targets are set in native units, so its semantics are "
      "unchanged by this release",
      "def opensea_collection_floor_price" in SRC
      and "to_wei(Decimal(str(floor)), \"ether\")" in seg("opensea_collection_floor_price"))
fail_ns = make_report_ns(lambda api_chain, after_ts: (
    [], "OpenSea events lookup failed (status 403)", 120),
    {APE_CONTRACT.lower(): (Decimal("0.69"), "USDG", Decimal("0.69"), "the-ape-den")},
    {})
check("a failed lookup still returns the exact 'lookup failed' "
      "wording with the reason",
      fail_ns["_leaders_report_text"]("robinhood", "robinhood")
      == "Leaders lookup failed on Robinhood Chain: "
         "OpenSea events lookup failed (status 403). Try again in a bit.")
empty_ns = make_report_ns(lambda api_chain, after_ts: ([], None, 500),
                          {}, {})
check("a genuine empty still returns the exact honest wording",
      empty_ns["_leaders_report_text"]("robinhood", "robinhood")
      == "No mints found on Robinhood Chain in the "
         "500 most recent mint events scanned.")
rl_ns = make_report_ns(lambda api_chain, after_ts: ([], "rate-limited", 0), {}, {})
check("a 429 keeps its own rate-limit message, unchanged",
      "rate-limit" in rl_ns["_leaders_report_text"](
          "robinhood", "robinhood").lower())
check("the LP filter still excludes a Ramses mint from the ranking",
      "ramses-v3-non-fungible-position" not in live_text)
check("rows still say 'mint(s)', never 'free mint(s)'",
      "free mint" not in live_text.lower())
check("the fire path never touches the leaders code: arm_job has no "
      "leaders references",
      "_leaders" not in seg("arm_job")
      and "_opensea_mint_events" not in seg("arm_job"))
check("the fire path never touches the leaders code: run_job has no "
      "leaders or gas-guard references",
      "_leaders" not in seg("run_job")
      and "gas_guard" not in seg("run_job"))
check("the gas-guard change touches no mint-flow function: "
      "mint_entry has no gas-guard references",
      "gas_guard" not in seg("mint_entry"))
check("User-Agent is MintBot/2.41.0",
      'MINTBOT_USER_AGENT = "MintBot/2.41.0"' in SRC)
check("the header names v2.36.0", "MintBot v2.41.0" in SRC)

fails = [n for n, ok in RESULTS if not ok]
for n, ok in RESULTS:
    print(("PASS " if ok else "FAIL ") + n)
print(f"{len(RESULTS) - len(fails)}/{len(RESULTS)} checks passed")
sys.exit(1 if fails else 0)
