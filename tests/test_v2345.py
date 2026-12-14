"""
Test suite for MintBot v2.34.6 (/leaders format fix).

Will's live v2.34.4 report worked (31 Robinhood mints, 5 wallets) but:
  1. Wallet addresses were truncated EVERYWHERE, including the
     "/copy <address>" hint -- a truncated address cannot be fed to
     /copy, which breaks the whole point of the feature. The
     truncation was not in the report: the hub's _ui_clean shortens
     every full address in the edited message.
  2. The leaderboard was one flat line per wallet, hard to scan.
  3. The ranking was polluted by DeFi LP position NFTs with
     meaningless floors: #1 was "395 ETH" from a Ramses V3 position.

Covers:
  - Part 1: the LP filter -- every position collection observed live
    in the feed is excluded (Uniswap V3/V4, Ramses V3, Slipstream V3,
    per-pool position collections), by slug pattern and by verified
    position-manager contract; "position" alone is NOT enough
    ("up-position-nft" stays), and ordinary collections are untouched.
  - Part 2: the ranker skips LP mints, counts them, and keeps the
    paid-mint and malformed-event guards.
  - Part 3: the report format -- full addresses in rows AND in the
    /copy hint, one block per wallet, LP-excluded note, "mint(s)"
    wording (never "free mint(s)"), and failure/empty/429 behaviour
    unchanged from v2.34.4.
  - Part 4: the send path -- _ui_edit's shorten=False keeps full
    addresses (functional test with a fake query), the leaderschain
    branch uses it while still shortening the status part, and the
    hub title no longer claims "last 7 days".
  - Part 5: regression -- the fire path never touches the leaders
    code, and the version bump landed in both places.

Live evidence (see DELIVERY_v2.34.6.md): 500 live mint events
fetched 2026-12-07; the LP slugs/contracts in Part 1 are the ones
actually in that feed, and the Slipstream/Ramses/Uniswap V3
position-manager contracts were verified via the OpenSea collection
endpoint.

Run: python tests/test_v2345.py   (or set MINTBOT_DIR)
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
# Verified live position-manager contracts (see DELIVERY_v2.34.6.md)
UNI_V3_MANAGER = "0xc36442b4a4522e871399cd717abdd847ab11fe88"
SLIPSTREAM_MANAGER = "0x4857db576ee0e45f10525ec59527bfd10beec60b"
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


def live_mint_ev(to, slug, token_id, chain="robinhood", price=None,
                 transfer_type="mint", etype="transfer", frm=None,
                 contract=CONTRACT_A):
    """A mint event in the shape the live /events feed actually
    returns: event_type "transfer", transfer_type "mint", from ==
    to (the minter, never the zero address), no payment field at
    all."""
    ev = {"event_type": etype, "transfer_type": transfer_type,
          "from_address": frm if frm is not None else to,
          "to_address": to,
          "nft": {"contract": contract, "identifier": token_id,
                  "collection": slug},
          "chain": chain, "event_timestamp": 1796652995}
    if price is not None:
        ev["payment"] = {"quantity": str(price)}
    return ev


# =================================================================
# Part 1: the LP filter -- live-observed slugs and contracts
# =================================================================
lp_ns = {"re": re}
lift(lp_ns, "_LP_POSITION_SLUG_RE", "_LP_POSITION_CONTRACTS",
     "_is_lp_position_collection")
is_lp = lp_ns["_is_lp_position_collection"]

# Every LP position slug actually observed in the 500-event live
# probe (probe_lp.log) must be excluded.
for slug in (
        "uniswap-v3-positions-nft-polygon",
        "uniswap-v3-positions-nft-arbitrum",
        "uniswap-v4-positions-nft-4",
        "uniswap-v4-positions-nft-2",
        "uniswap-v4-positions-nft-798558314",
        "slipstream-v3-deposit-28349579",
        "slipstream-v3-deposit-555104402",
        "slipstream-v3-deposit-731348830",
        "ramses-v3-non-fungible-position-721360026",
        "rocket-markets-detonators-positions-836429382",
        "rocket-markets-detonators-positions-398527056",
        "aquaspace-position-295884823"):
    check(f"LP filter excludes live slug {slug!r}",
          is_lp(slug, CONTRACT_A))

# The contract arm catches slug-less events from a known position
# manager (the slug is None when the feed omits the collection).
check("LP filter excludes a slug-less event from the Uniswap V3 "
      "position-manager contract",
      is_lp(None, UNI_V3_MANAGER))
check("LP filter excludes a slug-less event from the Slipstream V3 "
      "position-manager contract",
      is_lp("", SLIPSTREAM_MANAGER))
check("LP filter excludes a slug-less event from the Ramses V3 "
      "position-manager contract",
      is_lp(None, RAMSES_MANAGER))
check("LP filter is case-insensitive on slug and contract",
      is_lp("UNISWAP-V3-POSITIONS-NFT-2", CONTRACT_A)
      and is_lp(None, UNI_V3_MANAGER.upper()))

# "position" on its own is NOT enough -- the judgment call that
# keeps the filter honest. up-position-nft is live on Robinhood
# (7 mints in the probe) and nothing about it proves it is a
# liquidity position, so it stays.
check("'up-position-nft' is NOT excluded: 'position' alone proves "
      "nothing",
      not is_lp("up-position-nft", CONTRACT_A))
# Ordinary collections, including ones with numeric suffixes or
# "v3" nowhere near a position, are untouched.
for slug in ("coll-a", "off-the-grid", "courtyard-nft",
             "spacenauts-730158526", "breeze-275225930",
             "quantum-vault-guardians", "afterbyte-units",
             "rh-mutant-dogs", "mutant-lab-326912939"):
    check(f"ordinary collection {slug!r} is NOT excluded",
          not is_lp(slug, CONTRACT_A))
check("empty slug + unknown contract is NOT excluded",
      not is_lp(None, CONTRACT_A) and not is_lp("", ""))


# =================================================================
# Part 2: the ranker skips LP mints and counts them
# =================================================================
rank_ns = {"ZERO_ADDRESS": ZERO_ADDRESS, "re": re}
lift(rank_ns, "_parse_global_mint_event", "_leaders_rank_free_mints",
     "_is_lp_position_collection", "_LP_POSITION_SLUG_RE",
     "_LP_POSITION_CONTRACTS")

rank_events = [
    live_mint_ev(W1, "coll-a", 10),
    live_mint_ev(W1, "coll-a", 11),
    live_mint_ev(W1, "ramses-v3-non-fungible-position-721360026", 12,
                 contract=RAMSES_MANAGER),
    live_mint_ev(W2, "coll-c", 13),
    live_mint_ev(W2, "slipstream-v3-deposit-28349579", 14,
                 contract=SLIPSTREAM_MANAGER),
    live_mint_ev(W1, "coll-a", 15, price=500),  # PAID -- never counts
    "not-a-dict",                               # malformed -- never crashes
]
by_wallet, lp_excluded = rank_ns["_leaders_rank_free_mints"](rank_events)
check("LP mints do not count toward any wallet's total",
      by_wallet[W1]["count"] == 2 and by_wallet[W2]["count"] == 1)
check("LP mints are counted in lp_excluded so the report can say so",
      lp_excluded == 2)
check("the excluded collections never appear in any wallet's colls",
      "ramses-v3-non-fungible-position-721360026" not in by_wallet[W1]["colls"]
      and "slipstream-v3-deposit-28349579" not in by_wallet[W2]["colls"])
check("the paid-mint guard still applies (a paid mint is never "
      "counted, and is not counted as LP-excluded either)",
      sum(w["count"] for w in by_wallet.values()) == 3
      and lp_excluded == 2)

lp_only = [live_mint_ev(W1, "uniswap-v3-positions-nft-arbitrum", 20,
                        contract=UNI_V3_MANAGER),
           live_mint_ev(W2, "slipstream-v3-deposit-28349579", 21,
                        contract=SLIPSTREAM_MANAGER)]
by_wallet2, lp_excluded2 = rank_ns["_leaders_rank_free_mints"](lp_only)
check("an all-LP window ranks nobody, but counts the excluded mints",
      by_wallet2 == {} and lp_excluded2 == 2)


# =================================================================
# Part 3: the report format -- full addresses, blocks, LP note
# =================================================================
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
    floor_calls = []
    ns["opensea_collection_floor"] = (
        lambda api_chain, contract: (floor_calls.append(contract),
                                      (Decimal("2"), "ETH", Decimal("2"), "coll-a"))[1])
    ns["_floor_calls"] = floor_calls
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


# Will's live shape, minus the LP pollution: W1 has 6 real mints,
# W2 has 2, plus 1 Ramses position mint that must vanish.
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

check("the row shows the FULL wallet address as a <code> span, never "
      "the shortened form and never bare plain text (v2.34.6: "
      "one-tap copy in Telegram)",
      f"1. <code>{W1}</code>" in fmt_text and short_addr_stub(W1) not in fmt_text
      and f"1. {W1}" not in fmt_text.replace(f"1. <code>{W1}</code>", ""))
check("the /copy hint carries the FULL address inside a <code> span "
      "(the v2.34.4 bug: the hint was truncated to 0x1234…abcd, "
      "which /copy cannot use; v2.34.6 makes the address one-tap "
      "copyable)",
      f"/copy <code>{W1}</code>" in fmt_text and f"/copy <code>{W2}</code>" in fmt_text
      and short_addr_stub(W2) not in fmt_text)
check("no truncated WALLET address appears anywhere in the report "
      "(v2.35.0: contract addresses in the unrealised line ARE "
      "shortened by design -- only wallet addresses must stay full)",
      short_addr_stub(W1) not in fmt_text
      and short_addr_stub(W2) not in fmt_text)
check("one block per wallet (v2.35.0 shape): rank line, mints/sold/"
      "realised line, hold/earliness line, unrealised-floor line, "
      "copyability line, Copy line, blank line between blocks",
      "\n\n" in fmt_text
      and f"1. <code>{W1}</code>\n   6 mint(s) · 0 sold (0%) · realised $0.00 · avg n/a/mint\n"
          f"   Hold (median): n/a · Earliness: 0.0h after first seen mint\n"
          f"   Unsold floor now: ~$12.00 -- {short_addr_stub(CONTRACT_A)} (12 ETH, ~$12.00)\n"
          f"   Copyable now: unknown (could not check)\n"
          f"   Copy this wallet: /copy <code>{W1}</code>" in fmt_text)
check("the wallet with 6 real mints ranks above the wallet with 2",
      fmt_text.index(W1) < fmt_text.index(W2))
check("the LP mint is excluded from the count AND from the floor "
      "lookup: W1 shows 6 mints, and the Ramses contract was never "
      "priced",
      "6 mint(s)" in fmt_text
      and RAMSES_MANAGER not in fmt_ns["_floor_calls"])
check("the report says how many liquidity-position mints were "
      "excluded, so the exclusion is visible, not silent",
      "1 liquidity-position mint(s) excluded" in fmt_text)
check("rows say 'mint(s)', never 'free mint(s)' -- the feed cannot "
      "prove a mint was free (v2.34.4 review finding 1)",
      "free mint" not in fmt_text.lower())
check("the header and the gas-excluded note are unchanged",
      "Top mint wallets on Robinhood Chain" in fmt_text
      and "from 9 mint events" in fmt_text
      and "scanned 500" in fmt_text
      and "gas" in fmt_text.lower() and "excluded" in fmt_text.lower())

# No LP mints at all: no exclusion note, format otherwise identical.
clean_ns = make_report_ns(
    lambda api_chain, after_ts: ([live_mint_ev(W1, "coll-a", 70)], None, 500),
    {W1.lower(): ([hist_mint(CONTRACT_A, 70)], [], None)})
clean_text = clean_ns["_leaders_report_text"]("robinhood", "robinhood")
check("with zero LP mints there is no exclusion note",
      "liquidity-position" not in clean_text
      and f"1. <code>{W1}</code>" in clean_text)

# All-LP window: genuine empty, not a crash, with the new wording.
lp_only_ns = make_report_ns(lambda api_chain, after_ts: (lp_only, None, 500))
lp_only_text = lp_only_ns["_leaders_report_text"]("robinhood", "robinhood")
check("an all-LP window returns the empty line (new 'No mints "
      "found' wording), never a crash or a bogus ranking",
      lp_only_text == "No mints found on Robinhood Chain in the "
                      "500 most recent mint events scanned.")

# --- failure / empty / 429 behaviour unchanged from v2.34.4 ---
fail_ns = make_report_ns(
    lambda api_chain, after_ts: ([], "OpenSea events lookup failed (status 403)", 120))
fail_text = fail_ns["_leaders_report_text"]("robinhood", "robinhood")
check("a failed lookup still says 'lookup failed' WITH the reason, "
      "never the empty line",
      "lookup failed" in fail_text.lower() and "403" in fail_text
      and "no mints found" not in fail_text.lower())
empty_ns = make_report_ns(lambda api_chain, after_ts: ([], None, 500))
empty_text = empty_ns["_leaders_report_text"]("robinhood", "robinhood")
check("a genuine empty still returns the exact honest wording",
      empty_text == "No mints found on Robinhood Chain in the "
                    "500 most recent mint events scanned.")
rl_ns = make_report_ns(lambda api_chain, after_ts: ([], "rate-limited", 0))
check("a 429 keeps its own rate-limit message, unchanged",
      "rate-limit" in rl_ns["_leaders_report_text"]("robinhood", "robinhood").lower())


# =================================================================
# Part 4: the send path -- _ui_edit shorten=False (functional)
# =================================================================
class _FakeRetryAfter(Exception):
    def __init__(self, retry_after=1):
        super().__init__("slow down")
        self.retry_after = retry_after


class _FakeBadRequest(Exception):
    pass


class _FakeQuery:
    def __init__(self):
        self.calls = []

    async def edit_message_text(self, text, parse_mode=None,
                                reply_markup=None, **kw):
        self.calls.append({"text": text, "parse_mode": parse_mode})
        return "ok"


ui_ns = {"re": re, "html_lib": html_lib, "asyncio": asyncio,
         "urllib": urllib.parse, "urlparse": urllib.parse.urlparse,
         "CHAINS": FAKE_CHAINS,
         "print": lambda *a, **k: None,
         "_NO_PREVIEW": {}, "_RetryAfter": _FakeRetryAfter,
         "_BadRequest": _FakeBadRequest}
lift(ui_ns, "TELEGRAM_CHUNK_CHARS", "_ADDR_RE", "_URL_IN_TEXT_RE",
     "_V2_KEY_RE", "_short_addr", "_shorten_addrs", "_redact_rpc_url",
     "_safe_link_hosts", "_is_safe_link", "_redact_urls_in_text",
     "_html_to_plain", "_ui_clean", "_ui_edit")

FULL_ADDR = "0x432b1234567890abcdef1234567890abcdef1234"
LEADERS_BODY = (f"<b>Leaders (Robinhood Chain)</b>\n<pre>1. {FULL_ADDR}\n"
                f"   1 mint(s)\n   Copy this wallet: /copy {FULL_ADDR}</pre>")


async def _run_ui_edits():
    q_short = _FakeQuery()
    r_short = await ui_ns["_ui_edit"](q_short, LEADERS_BODY, [])
    q_full = _FakeQuery()
    r_full = await ui_ns["_ui_edit"](q_full, LEADERS_BODY, [],
                                     shorten=False)
    return q_short, r_short, q_full, r_full


_q_short, _r_short, _q_full, _r_full = asyncio.run(_run_ui_edits())
check("default _ui_edit (shorten=True) still shortens full addresses "
      "-- the old house rule, unchanged for every other screen",
      _r_short == "ok" and FULL_ADDR not in _q_short.calls[0]["text"]
      and "0x432b…1234" in _q_short.calls[0]["text"])
check("shorten=False keeps the FULL address in the edited message -- "
      "the v2.34.4 truncation bug, fixed at the send path",
      _r_full == "ok" and FULL_ADDR in _q_full.calls[0]["text"]
      and _q_full.calls[0]["text"].count(FULL_ADDR) == 2)
KEYED_BODY = ("<b>Status</b>\n<pre>https://eth-mainnet.alchemyapi.io"
              "/v2/abcdef1234567890abcdef</pre>")


async def _run_keyed():
    q = _FakeQuery()
    r = await ui_ns["_ui_edit"](q, KEYED_BODY, [], shorten=False)
    return q, r


_q_keyed, _r_keyed = asyncio.run(_run_keyed())
check("shorten=False still redacts a keyed RPC URL",
      _r_keyed == "ok"
      and "abcdef1234567890abcdef" not in _q_keyed.calls[0]["text"]
      and "https://eth-mainnet.alchemyapi.io" in _q_keyed.calls[0]["text"])

# --- the leaderschain branch wires it up ---
dispatch_src = seg("_ui_dispatch")
check("the leaderschain branch passes shorten=False to _ui_edit",
      "shorten=False" in dispatch_src)
check("the leaderschain branch pre-shortens the STATUS part itself "
      "(the bot's own wallet addresses stay shortened -- only the "
      "report keeps full addresses)",
      "_shorten_addrs(text)" in dispatch_src)
check("the leaderschain branch still calls _leaders_text -- the "
      "EXACT function cmd_leaders uses, never a second report",
      "_leaders_text" in dispatch_src)
check("the hub title no longer claims 'last 7 days' (the scan "
      "covers only the most recent minutes)",
      'title = f"Leaders ({_chain_name(chain_key)})"' in dispatch_src
      and 'Leaders ({_chain_name(chain_key)}, last 7 days)'
      not in dispatch_src)
check("_ui_edit's shorten parameter defaults to True, so every "
      "other caller is unaffected",
      "def _ui_edit(query, text, rows, must=False, shorten=True)" in SRC)


# =================================================================
# Part 5: regression + version bump
# =================================================================
check("the fire path never touches the leaders code: arm_job has no "
      "leaders references",
      "_leaders" not in seg("arm_job") and "_opensea_mint_events" not in seg("arm_job"))
check("the fire path never touches the leaders code: run_job has no "
      "leaders references",
      "_leaders" not in seg("run_job") and "_opensea_mint_events" not in seg("run_job"))
check("the LP filter and the ranker are never called from the fire "
      "path either",
      "_is_lp_position_collection" not in seg("arm_job")
      and "_is_lp_position_collection" not in seg("run_job"))

check("User-Agent is MintBot/2.40.0",
      'MINTBOT_USER_AGENT = "MintBot/2.40.0"' in SRC)
check("the header names v2.36.0", "MintBot v2.40.0" in SRC)

fails = [n for n, ok in RESULTS if not ok]
for n, ok in RESULTS:
    print(("PASS " if ok else "FAIL ") + n)
print(f"{len(RESULTS) - len(fails)}/{len(RESULTS)} checks passed")
sys.exit(1 if fails else 0)
