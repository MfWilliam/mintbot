"""
Test suite for MintBot v2.34.4 (/leaders fix: it returned "No free
mints found" on every chain while free mints were visibly happening).

Same shape as every other test file in this project: resolve
mintbot.py's location, lift the exact functions/constants it needs
out with `ast` (no live network, no real Telegram, no web3 /
python-telegram-bot import required), and run them against small
fakes.

Root cause (verified live 2026-12-07 against the real OpenSea feed,
see DELIVERY_v2.34.4.md -- the v2.34.0 assumptions were wrong in two
ways):
  - `chain` is NOT a query param of GET /events (the docs list only
    after/before/event_type/limit/next, and one live page returns six
    chains mixed), so the bot's chain filter was silently ignored.
  - A mint event's from_address is the minter (== to_address), never
    the zero address, so _parse_global_mint_event's zero-address rule
    rejected every single event and the ranking was always empty.

Covers:
  - Part 1: the parser accepts the LIVE mint-event shape (a transfer
    with transfer_type "mint", from == to, non-zero), keeps the old
    dedicated-"mint" and zero-address acceptances, and still rejects
    ordinary transfers and sales.
  - Part 2: the fetcher filters by chain client-side on each event's
    "chain" field, counts every raw event scanned, follows
    pagination, and reports 429 / non-200 distinctly.
  - Part 3: the report says "lookup failed" WITH the reason when the
    OpenSea call fails (never the "no free mints found" line), keeps
    the exact honest empty wording with the scanned count, keeps the
    429 message, and the success header states what was actually
    scanned instead of claiming "last 7 days".
  - Part 4: regression -- the fire path never touches the leaders
    code, _leaders_text still defaults to ethereum, and the version
    bump landed in both places.

Run: python tests/test_v2344.py   (or set MINTBOT_DIR)
"""
import ast
import html as html_lib
import os
import re
import sys
import urllib.parse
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


CHAINS_SRC = open(CHAINS_PY).read()
CHAINS_NS = {}
exec(compile(CHAINS_SRC, CHAINS_PY, "exec"), CHAINS_NS)
REAL_CHAINS = CHAINS_NS["CHAINS"]
REAL_OPENSEA_LISTING_CHAINS = CHAINS_NS["OPENSEA_LISTING_CHAINS"]
REAL_OPENSEA_API_CHAINS = CHAINS_NS["OPENSEA_API_CHAINS"]

ZERO_ADDRESS = "0x0000000000000000000000000000000000000000"
W1 = "0x1111111111111111111111111111111111111111"
W2 = "0x2222222222222222222222222222222222222222"
CONTRACT_A = "0x3333333333333333333333333333333333333333"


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
    "robinhood": {"opensea_api_chain": "robinhood"},
}


def redact_stub(s):
    return str(s)


def short_addr_stub(a):
    a = str(a or "")
    return f"{a[:6]}...{a[-4:]}" if len(a) >= 12 else a


def live_mint_ev(to, slug, token_id, chain="ethereum", price=None,
                 transfer_type="mint", etype="transfer", frm=None):
    """A mint event in the shape the live /events feed actually
    returns: event_type "transfer", transfer_type "mint", from ==
    to (the minter, never the zero address), no payment field at
    all. `price` adds a payment block when given, to prove the
    price read-through still works when one exists."""
    ev = {"event_type": etype, "transfer_type": transfer_type,
          "from_address": frm if frm is not None else to,
          "to_address": to,
          "nft": {"contract": CONTRACT_A, "identifier": token_id,
                  "collection": slug},
          "chain": chain, "event_timestamp": 1796652995}
    if price is not None:
        ev["payment"] = {"quantity": str(price)}
    return ev


# =================================================================
# Part 1: the parser accepts the live mint-event shape
# =================================================================
parser_ns = {"ZERO_ADDRESS": ZERO_ADDRESS}
lift(parser_ns, "_parse_global_mint_event")
parse = parser_ns["_parse_global_mint_event"]

check("parser accepts a live-shape mint: transfer with transfer_type "
      "'mint', from == to, non-zero (the shape the real feed returns)",
      parse(live_mint_ev(W1, "coll-a", 1)) is not None)
check("parser still accepts a dedicated event_type 'mint' event",
      parse({"event_type": "mint", "from_address": ZERO_ADDRESS,
             "to_address": W1,
             "nft": {"contract": CONTRACT_A, "identifier": 2,
                     "collection": "coll-a"}}) is not None)
check("parser still accepts a 'transfer' from the zero address",
      parse({"event_type": "transfer", "from_address": ZERO_ADDRESS,
             "to_address": W1,
             "nft": {"contract": CONTRACT_A, "identifier": 3,
                     "collection": "coll-a"}}) is not None)
check("parser rejects a plain transfer with a non-zero from and "
      "transfer_type 'transfer' (an ordinary transfer, not a mint)",
      parse(live_mint_ev(W1, "coll-a", 4, transfer_type="transfer")) is None)
check("parser rejects a plain transfer with a non-zero from and NO "
      "transfer_type key at all",
      parse({"event_type": "transfer", "from_address": W2,
             "to_address": W1,
             "nft": {"contract": CONTRACT_A, "identifier": 5,
                     "collection": "coll-a"}}) is None)
check("parser rejects a 'sale' event outright",
      parse({"event_type": "sale", "from_address": W2,
             "to_address": W1,
             "nft": {"contract": CONTRACT_A, "identifier": 6,
                     "collection": "coll-a"}}) is None)
p = parse(live_mint_ev(W1, "coll-a", 7))
check("parser reads contract/identifier/to/slug from a live-shape "
      "event, and the price defaults to 0 when (as live) there is no "
      "payment field at all",
      p is not None and p["contract"] == CONTRACT_A.lower()
      and p["token_id"] == "7" and p["to"] == W1.lower()
      and p["slug"] == "coll-a" and p["price_wei"] == 0)
check("parser still reads a paid price through, unmodified, when a "
      "payment block exists (exclusion stays at the ranking layer)",
      parse(live_mint_ev(W1, "coll-a", 8, price=500))["price_wei"] == 500)
check("parser does not look at the chain at all -- chain filtering "
      "is the fetcher's job, not the parser's (a wrong-chain mint "
      "event still parses)",
      parse(live_mint_ev(W1, "coll-a", 9, chain="base")) is not None)


# =================================================================
# Part 2: the fetcher filters by chain client-side
# =================================================================
def make_fetch_ns(pages):
    """pages: list of (status, data-or-None) in call order. Records
    every path the fetcher asks for."""
    seen = {"paths": [], "i": 0}

    def fake_req(method, path, timeout=30):
        seen["paths"].append(path)
        status, data = pages[min(seen["i"], len(pages) - 1)]
        seen["i"] += 1
        return status, data, ""

    ns = {"quote": urllib.parse.quote}
    lift(ns, "LEADERS_MAX_PAGES", "_opensea_mint_events_for_chain")
    ns["_opensea_request"] = fake_req
    return ns, seen


mixed_page = {"asset_events": [
    live_mint_ev(W1, "coll-a", 10, chain="robinhood"),
    live_mint_ev(W1, "coll-a", 11, chain="base"),
    live_mint_ev(W2, "coll-b", 12, chain="robinhood"),
    live_mint_ev(W2, "coll-b", 13, chain="ethereum"),
    {"event_type": "transfer", "transfer_type": "transfer",
     "from_address": W2, "to_address": W1,
     "nft": {"contract": CONTRACT_A, "identifier": 14,
             "collection": "coll-c"},
     "chain": "robinhood", "event_timestamp": 1796652990},
], "next": None}
fetch_ns, seen = make_fetch_ns([(200, mixed_page)])
evs, err, scanned = fetch_ns["_opensea_mint_events_for_chain"]("robinhood", 0)
check("fetcher returns ONLY the requested chain's events from a "
      "mixed-chain page (the server ignores the chain param, so the "
      "filter must happen here) -- the plain transfer on robinhood "
      "is kept too: chain filtering is the fetcher's job, mint "
      "parsing is the ranking layer's",
      len(evs) == 3 and all(e.get("chain") == "robinhood" for e in evs)
      and sorted(str((e.get("nft") or {}).get("identifier")) for e in evs)
      == ["10", "12", "14"])
check("scanned counts EVERY raw event on the page, not just the "
      "matching ones (the report's coverage line needs the true "
      "number)",
      scanned == 5)
check("the query still asks for event_type=mint (the mint filter "
      "itself works server-side; only the chain filter is ignored)",
      seen["paths"] and "event_type=mint" in seen["paths"][0])

page1 = {"asset_events": [live_mint_ev(W1, "coll-a", 20, chain="robinhood"),
                          live_mint_ev(W1, "coll-a", 21, chain="base")],
         "next": "cursor-1"}
page2 = {"asset_events": [live_mint_ev(W2, "coll-b", 22, chain="robinhood")],
         "next": None}
fetch_ns2, seen2 = make_fetch_ns([(200, page1), (200, page2)])
evs2, err2, scanned2 = fetch_ns2["_opensea_mint_events_for_chain"]("robinhood", 0)
check("fetcher follows the pagination cursor across pages",
      len(seen2["paths"]) == 2 and "next=cursor-1" in seen2["paths"][1])
check("scanned accumulates across pages, and only the matching "
      "chain's events are kept",
      scanned2 == 3 and len(evs2) == 2)

fetch_ns3, _ = make_fetch_ns([(429, {"errors": ["slow down"]})])
evs3, err3, scanned3 = fetch_ns3["_opensea_mint_events_for_chain"]("robinhood", 0)
check("a 429 still returns the distinct 'rate-limited' error",
      err3 == "rate-limited" and evs3 == [] and scanned3 == 0)

fetch_ns4, _ = make_fetch_ns([(403, {"errors": ["forbidden"]})])
evs4, err4, scanned4 = fetch_ns4["_opensea_mint_events_for_chain"]("robinhood", 0)
check("a non-200 returns an error string naming the status (this is "
      "what the report must now surface instead of hiding)",
      err4 is not None and "403" in err4 and evs4 == [])

fetch_ns5, _ = make_fetch_ns([(200, None)])
evs5, err5, _scanned5 = fetch_ns5["_opensea_mint_events_for_chain"]("robinhood", 0)
check("a 200 with a non-dict body is an error, never a silent empty",
      err5 is not None and evs5 == [])

no_chain_page = {"asset_events": [
    {"event_type": "transfer", "transfer_type": "mint",
     "from_address": W1, "to_address": W1,
     "nft": {"contract": CONTRACT_A, "identifier": 30,
             "collection": "coll-a"},
     "event_timestamp": 1796652995},
], "next": None}
fetch_ns6, _ = make_fetch_ns([(200, no_chain_page)])
evs6, _err6, scanned6 = fetch_ns6["_opensea_mint_events_for_chain"]("robinhood", 0)
check("an event with no 'chain' field at all is dropped, never "
      "counted as matching (and still counts toward scanned)",
      evs6 == [] and scanned6 == 1)


# =================================================================
# Part 3: the report distinguishes failure from empty
# =================================================================
def make_report_ns(fetch_stub, histories_by_wallet=None):
    ns = {"Web3": FakeWeb3, "Decimal": Decimal, "ROUND_HALF_UP": ROUND_HALF_UP, "datetime": datetime,
          "timezone": timezone, "timedelta": timedelta,
          "ZERO_ADDRESS": ZERO_ADDRESS,
          "CHAINS": FAKE_CHAINS,
          "OPENSEA_LISTING_CHAINS": FAKE_OPENSEA_LISTING_CHAINS,
          "OPENSEA_API_CHAINS": FAKE_OPENSEA_LISTING_CHAINS,
          "_short_addr": short_addr_stub, "_copy_label": lambda a, e=None: (str(a or "?"))[:10], "_copy_display_name": lambda e: None, "_copy_activity_line": lambda e, now_ts=None: "activity: stub", "_copy_is_inactive": lambda e, now_ts=None: False, 
          "_redact_urls_in_text": redact_stub,
          "print": lambda *a, **k: None, "quote": lambda s: s, "re": re,
          "H": html_lib.escape}
    ns["_opensea_mint_events_for_chain"] = fetch_stub
    ns["opensea_collection_floor"] = (
        lambda api_chain, contract: (Decimal("0.001"), "ETH", Decimal("1.445"), "coll-a"))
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
         "_is_lp_position_collection",
         "_parse_global_mint_event", "_leaders_rank_free_mints",
         "_usd2", "_dec_str", "_LEADERS_STABLE_DECIMALS",
         "_USD_STABLECOIN_SYMBOLS", "_leaders_usd_value", "_leaders_median",
         "_leaders_wallet_metrics", "_leaders_coll_text", "_leaders_report_text")
    return ns


def hist_mint(contract, token_id, ts):
    return {"contract": contract.lower(), "token_id": str(token_id), "ts": ts}


def hist_sale(contract, token_id, price_wei, symbol, date_iso):
    return {"contract": contract.lower(), "token_id": str(token_id),
            "price_wei": price_wei, "symbol": symbol, "date": date_iso}


# --- failure: a 403 must say so, with the reason ---
fail_ns = make_report_ns(
    lambda api_chain, after_ts: ([], "OpenSea events lookup failed (status 403)", 120))
fail_text = fail_ns["_leaders_report_text"]("robinhood", "robinhood")
check("a failed lookup returns a 'lookup failed' message WITH the "
      "reason (the status), not a silent empty",
      "lookup failed" in fail_text.lower() and "403" in fail_text)
check("a failed lookup NEVER prints the empty line",
      "no mints found" not in fail_text.lower())

# --- genuine empty: exact honest wording, with the scanned count ---
empty_ns = make_report_ns(lambda api_chain, after_ts: ([], None, 500))
empty_text = empty_ns["_leaders_report_text"]("robinhood", "robinhood")
check("a genuine empty returns the exact honest wording, with the "
      "scanned count",
      empty_text == "No mints found on Robinhood Chain in the "
                    "500 most recent mint events scanned.")
check("the empty wording no longer claims 'last 7 days' -- the scan "
      "covers only the most recent minutes",
      "7 days" not in empty_text)

# --- 429 keeps its own message ---
rl_ns = make_report_ns(lambda api_chain, after_ts: ([], "rate-limited", 0))
check("a 429 keeps its own rate-limit message, unchanged",
      "rate-limit" in rl_ns["_leaders_report_text"]("robinhood", "robinhood").lower())

# --- success: ranked rows from live-shape events (v2.35.0: stage 2
# history decides the order -- realised profit, not mint count) ---
success_events = [
    live_mint_ev(W1, "coll-a", 40, chain="robinhood"),
    live_mint_ev(W1, "coll-a", 41, chain="robinhood"),
    live_mint_ev(W2, "coll-c", 42, chain="robinhood"),
]
COLL_A = "0x" + "aa" * 20
COLL_C = "0x" + "cc" * 20
success_histories = {
    W1.lower(): ([hist_mint(COLL_A, 40, 1796083200.0),
                  hist_mint(COLL_A, 41, 1796083200.0)],
                 [hist_sale(COLL_A, 40, 10 ** 15, "ETH",
                            "2026-12-03T00:00:00+00:00")], None),
    W2.lower(): ([hist_mint(COLL_C, 42, 1796083200.0)], [], None),
}
ok_ns = make_report_ns(lambda api_chain, after_ts: (success_events, None, 500),
                       success_histories)
ok_text = ok_ns["_leaders_report_text"]("robinhood", "robinhood")
check("success: wallet 1 (2 mints, 1 sold at 0.001 ETH = $1.45 "
      "realised) ranks ABOVE wallet 2 (1 mint, nothing sold, $0)",
      ok_text.index(W1) < ok_text.index(W2)
      and "realised $1.45" in ok_text
      and "realised $0.00" in ok_text)
check("success: the header states the matching count and the scanned "
      "count, so the reader knows exactly what was checked",
      "from 3 mint events" in ok_text and "scanned 500" in ok_text)
check("success: the header now honestly says the ranking IS by "
      "realised profit in the last 7 days -- stage 2 is a real 7-day "
      "history, unlike the old scan-only window",
      "ranked by realised profit in the last 7 days" in ok_text)
check("success: each row still offers the existing /copy add flow "
      "-- the hint's address is a <code> span (v2.34.6)",
      f"/copy <code>{W1}</code>" in ok_text)
check("success: the gas-excluded note is still present",
      "gas" in ok_text.lower() and "excluded" in ok_text.lower())
check("success: the header says 'mint wallets', not 'free-mint "
      "wallets' -- transfer events carry no payment field, so the "
      "feed cannot prove a mint was free",
      "Top mint wallets on Robinhood Chain" in ok_text)


# =================================================================
# Part 4: regression + version bump
# =================================================================
check("the fire path never touches the leaders code: arm_job has no "
      "leaders references",
      "_leaders" not in seg("arm_job") and "_opensea_mint_events" not in seg("arm_job"))
check("the fire path never touches the leaders code: run_job has no "
      "leaders references",
      "_leaders" not in seg("run_job") and "_opensea_mint_events" not in seg("run_job"))

text_ns = {"CHAINS": FAKE_CHAINS,
           "OPENSEA_LISTING_CHAINS": FAKE_OPENSEA_LISTING_CHAINS,
           "OPENSEA_API_CHAINS": FAKE_OPENSEA_LISTING_CHAINS}
_seen = {}


def _report_stub(chain_key, api_chain):
    _seen["chain_key"] = chain_key
    _seen["api_chain"] = api_chain
    return "stub-report"


text_ns["_leaders_report_text"] = _report_stub
lift(text_ns, "_leaders_text")
check("_leaders_text still defaults to ethereum (the picker/button "
      "contract is unchanged by this release)",
      text_ns["_leaders_text"]() == "stub-report"
      and _seen["chain_key"] == "ethereum"
      and _seen["api_chain"] == "ethereum")

check("User-Agent is MintBot/2.41.0",
      'MINTBOT_USER_AGENT = "MintBot/2.41.0"' in SRC)
check("the header names v2.36.0", "MintBot v2.41.0" in SRC)

fails = [n for n, ok in RESULTS if not ok]
for n, ok in RESULTS:
    print(("PASS " if ok else "FAIL ") + n)
print(f"{len(RESULTS) - len(fails)}/{len(RESULTS)} checks passed")
sys.exit(1 if fails else 0)
