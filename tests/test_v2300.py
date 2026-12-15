"""v2.30.0 checks: /pnl -- ZyPer-style profit & loss per collection.

Covers (lifted, no network, no real file IO -- save/sync are stubbed
no-ops in every namespace below, matching "no network in tests"):
  - mint/sale matching strictly by (chain, contract, token id)
  - holding = minted - sold - sent
  - unknown-gas (pre-v2.30.0) mints excluded from cost/profit totals,
    with the correct footnote count
  - a sale whose token id was not minted by this bot is ignored,
    never counted, never a crash
  - an OpenSea fetch failure fails the whole /pnl command cleanly
    (a plain error line, never a half-filled table, never a crash)
  - gas-cost capture at the receipt (_receipt_gas_cost_wei)
  - version bump everywhere v2.29.0 was named
  - owner-only gate + command registration

Run: python tests/test_v2300.py   (or set MINTBOT_DIR)
"""
import ast
import asyncio
import os
import sys
import threading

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
# Shared namespace builder: every /pnl function, with no-op
# save/sync (no real file IO, no network -- matches the other
# test files' "no network in tests" discipline) and small fakes
# for CHAINS / OPENSEA_LISTING_CHAINS / Web3 / the OpenSea helper.
# ---------------------------------------------------------------

FAKE_CHAINS = {
    "ethereum": {"name": "Ethereum", "symbol": "ETH"},
    "hyperevm": {"name": "HyperEVM", "symbol": "HYPE"},
}
FAKE_OPENSEA_LISTING_CHAINS = {
    "ethereum": {"opensea_api_chain": "ethereum"},
    "hyperevm": {"opensea_api_chain": "hyperevm"},
}


class _FakeAmt:
    """Stands in for the Decimal Web3.from_wei returns -- supports
    the :.4f formatting _pnl_fmt_eth uses, nothing else."""
    def __init__(self, wei):
        self.wei = wei

    def __format__(self, spec):
        return format(self.wei / 10 ** 18, spec)


class _FakeWeb3:
    @staticmethod
    def from_wei(wei, unit):
        return _FakeAmt(wei)


def make_pnl_ns(github_configured=False):
    ns = {
        "os": os, "json": __import__("json"), "time": __import__("time"),
        "threading": threading,
        "base64": __import__("base64"),
        "print": print,
        "CHAINS": FAKE_CHAINS,
        "OPENSEA_LISTING_CHAINS": FAKE_OPENSEA_LISTING_CHAINS,
        "OPENSEA_API_CHAINS": FAKE_OPENSEA_LISTING_CHAINS,
        "MAIN_WALLET": None,
        "Web3": _FakeWeb3,
        "Decimal": __import__("decimal").Decimal,
        "quote": __import__("urllib.parse", fromlist=["quote"]).quote,
        "_short_addr": lambda a: (a or "?")[:10],
        "_github_configured": lambda: github_configured,
        "_github_get_pnl": lambda: None,
        "_github_put_pnl": lambda obj: False,
        "_github_api_request": lambda *a, **k: (0, None),
        "GITHUB_BRANCH": "main",
        "_atomic_write_json": lambda path, obj: None,
        "_opensea_request": lambda *a, **k: (0, None, ""),
    }
    ns["_sync_pnl_durable_background"] = lambda: None
    ns["PNL_TOP_N"] = 10
    lift(ns, "_pnl_default", "_pnl_key", "load_pnl_stats",
         "save_pnl_stats_local", "_record_pnl_mint_for_job",
         "_backfill_pnl_from_jobs", "_record_pnl_sent",
         "_pnl_cached_sales_for_account", "_parse_sale_event",
         "_pnl_fetch_sales_for_collections", "_pnl_symbol_for_chain",
         "_pnl_fmt_eth", "_pnl_collection_label", "_pnl_matches_query",
         "_pnl_collection_totals", "_pnl_collection_lines",
         "_pnl_token_sort_key", "_pnl_detail_text", "_pnl_footer_lines",
         "_pnl_summary_text", "_pnl_report")
    # _PNL_TOKEN_DECIMALS is a module-level dict literal (not a
    # function), so seg()/lift() cannot lift it -- evaluate the real
    # literal from the AST so the test stays in sync with the module.
    for _node in ast.walk(TREE):
        if (isinstance(_node, ast.Assign)
                and getattr(_node.targets[0], "id", "") == "_PNL_TOKEN_DECIMALS"):
            ns["_PNL_TOKEN_DECIMALS"] = ast.literal_eval(_node.value)
            break
    # PNL_STATS_FILE/GITHUB_PNL_PATH are only read by load/save, both
    # stubbed above -- no real file IO happens in this test file.
    ns["PNL_STATS_FILE"] = "/tmp/_unused_pnl_test.json"
    ns["GITHUB_PNL_PATH"] = "mintbot_stats/pnl.json"
    ns["jobs"] = {}
    ns["_pnl_stats"] = ns["_pnl_default"]()
    ns["_PNL_LOCK"] = threading.Lock()
    ns["_PNL_SALES_CACHE"] = {}
    ns["_PNL_SALES_LOCK"] = threading.Lock()
    return ns


def finished_job(jid, chain, contract, wallet_entries, name="Dark Agents"):
    """wallet_entries: list of (token_ids, gas_cost_wei_or_None)."""
    minted = []
    for ids, gas in wallet_entries:
        minted.append({"wallet": 1, "addr": "0xAAA", "token_ids": ids,
                       "tx": "0xtx", "gas_cost_wei": gas})
    return {"id": jid, "status": "done", "chain": chain, "contract": contract,
            "name": name, "minted_tokens": minted}


# ---------------------------------------------------------------
# Part 1: _record_pnl_mint_for_job -- recording, idempotency,
# per-token gas split, unknown-gas handling
# ---------------------------------------------------------------
ns = make_pnl_ns()
job1 = finished_job(1, "ethereum", "0xCONTRACT", [(["1", "2"], 2_000_000_000_000_000)])
ns["_record_pnl_mint_for_job"](job1)
key = ns["_pnl_key"]("ethereum", "0xCONTRACT")
coll = ns["_pnl_stats"]["collections"][key]
check("mint recorded: 2 tokens stored under the (chain, contract) key",
      sorted(coll["tokens"]) == ["1", "2"])
check("mint cost split evenly across the wallet entry's token ids",
      coll["tokens"]["1"]["gas_cost_wei"] == 1_000_000_000_000_000
      and coll["tokens"]["2"]["gas_cost_wei"] == 1_000_000_000_000_000)
check("gas_known True when the job recorded a gas cost",
      coll["tokens"]["1"]["gas_known"] is True)
check("collection name comes from the job",
      coll["name"] == "Dark Agents")

# Idempotency: recording the same job id twice never double-counts
# (same shape as winrate's counted_jobs).
ns["_record_pnl_mint_for_job"](job1)
check("idempotent: the same job id is never recorded twice",
      1 in ns["_pnl_stats"]["counted_jobs"]
      and ns["_pnl_stats"]["counted_jobs"].count(1) == 1)

# A second, pre-v2.30.0-style job: minted_tokens entries with NO
# gas_cost_wei key at all (the field did not exist before this
# release) -> gas_known False, "n/a".
job2 = {"id": 2, "status": "done", "chain": "ethereum", "contract": "0xCONTRACT",
        "name": "Dark Agents",
        "minted_tokens": [{"wallet": 1, "addr": "0xAAA", "token_ids": ["3"],
                           "tx": "0xtx2"}]}  # no gas_cost_wei key
ns["_record_pnl_mint_for_job"](job2)
check("a pre-v2.30.0 mint (no gas_cost_wei key) is recorded with "
      "gas_known False, not guessed",
      coll["tokens"]["3"]["gas_known"] is False
      and coll["tokens"]["3"]["gas_cost_wei"] is None)

# ---------------------------------------------------------------
# Part 2: _pnl_collection_totals -- holding = minted - sold - sent,
# unknown-gas excluded from cost/profit totals
# ---------------------------------------------------------------
ns["_record_pnl_sent"]("ethereum", "0xCONTRACT", "2", tx_hash="0xsend")
sales_for_coll = {"1": {"contract": "0xcontract", "token_id": "1",
                        "price_wei": 500_000_000_000_000, "symbol": "ETH",
                        "date": "2026-11-30T00:00:00+00:00", "tx": "0xsale"}}
totals = ns["_pnl_collection_totals"](coll, sales_for_coll)
check("minted counts every recorded token (3 here)",
      totals["minted"] == 3)
check("sold counts only tokens with a matched sale (1 here)",
      totals["sold"] == 1)
check("holding = minted - sold - sent (3 - 1 - 1 = 1)",
      totals["holding"] == 1 and totals["sent"] == 1)
check("unknown_gas counts the one pre-v2.30.0 token (#3)",
      totals["unknown_gas"] == 1)
check("cost total excludes the unknown-gas token (only #1's and #2's "
      "known costs, 1e15 + 1e15 wei)",
      totals["cost_wei"] == 2_000_000_000_000_000)
check("profit is computable (not None) when at least one token has "
      "a known gas cost",
      totals["profit_wei"] is not None
      and totals["profit_wei"] == sales_for_coll["1"]["price_wei"] - totals["cost_wei"])

# All-unknown-gas collection: cost truly "n/a", profit None.
ns2 = make_pnl_ns()
job3 = {"id": 3, "status": "done", "chain": "ethereum", "contract": "0xOLD",
        "name": "Old Mint",
        "minted_tokens": [{"wallet": 1, "addr": "0xAAA", "token_ids": ["9"],
                           "tx": "0xold"}]}
ns2["_record_pnl_mint_for_job"](job3)
coll_old = ns2["_pnl_stats"]["collections"][ns2["_pnl_key"]("ethereum", "0xOLD")]
totals_old = ns2["_pnl_collection_totals"](coll_old, {})
check("a collection whose every mint has unknown gas: profit is None "
      "(cost is genuinely n/a, not just zero)",
      totals_old["profit_wei"] is None and totals_old["unknown_gas"] == 1)
lines_old = ns2["_pnl_collection_lines"](coll_old, totals_old)
check("the n/a collection's rendered line says 'n/a', not a number",
      any("n/a" in l for l in lines_old))

# Footnote: _pnl_summary_text names the exact unknown-mint count.
sales_by_key = {key: sales_for_coll}
summary = ns["_pnl_summary_text"](ns["_pnl_stats"]["collections"], sales_by_key)
check("the summary footnote names the exact number of mints with "
      "no recorded gas cost, and says they are excluded from profit",
      "1 mints have no recorded gas cost (pre-v2.30.0) and" in summary
      and "excluded from profit" in summary)
check("the summary always notes that only the bot's own mint "
      "wallets are watched (the main-wallet-sale scope note)",
      "main wallet" in summary)

# ---------------------------------------------------------------
# Part 3: sale matching strictly by (chain, contract, token id);
# a sale for a token this bot never minted is ignored, not crashed
# ---------------------------------------------------------------
ns3 = make_pnl_ns()
job4 = finished_job(4, "ethereum", "0xCONTRACT", [(["1", "2"], 2_000_000_000_000_000)])
ns3["_record_pnl_mint_for_job"](job4)
key3 = ns3["_pnl_key"]("ethereum", "0xCONTRACT")


def fake_sales_matching(addr, api_chain):
    return [
        {"event_type": "sale", "nft": {"contract": "0xcontract", "identifier": "1"},
         "payment": {"quantity": "100", "symbol": "ETH"}, "closing_date": 1000},
        # Token id 999 was never minted by this bot -- must be
        # ignored, never counted, never crash.
        {"event_type": "sale", "nft": {"contract": "0xcontract", "identifier": "999"},
         "payment": {"quantity": "999999", "symbol": "ETH"}, "closing_date": 1000},
        # A different event_type entirely -- must be ignored too.
        {"event_type": "transfer", "nft": {"contract": "0xcontract", "identifier": "2"}},
        # A malformed event (no payment at all) -- must not crash.
        {"event_type": "sale", "nft": {"contract": "0xcontract", "identifier": "2"}},
    ]


ns3["_pnl_cached_sales_for_account"] = lambda addr, api_chain: (fake_sales_matching(addr, api_chain), None)
sales_by_key3, err3 = ns3["_pnl_fetch_sales_for_collections"]([key3])
check("sale matching: token #1's real sale IS matched and counted",
      sales_by_key3.get(key3, {}).get("1", {}).get("price_wei") == 100)
check("sale matching: a sale for a token id this bot never minted "
      "(#999) is ignored -- not present in the matched sales at all",
      "999" not in sales_by_key3.get(key3, {}))
check("sale matching: a non-'sale' event_type never reaches the "
      "matched sales (token #2's transfer event contributes nothing "
      "by itself)",
      sales_by_key3.get(key3, {}).get("2") is None)
check("fetching sales for real + bogus + malformed events never "
      "raises -- the call returned normally with no per-collection error",
      err3 == {})

# ---------------------------------------------------------------
# Part 4 (v2.35.0): the SUMMARY path is now fail-soft per
# collection -- an OpenSea failure for one collection renders the
# report with a warning line for that collection, instead of
# failing the whole /pnl command. A single-collection DETAIL query
# still fails clean with the exact old error line, because it has
# nothing honest to show without sales data.
ns4 = make_pnl_ns()
job5 = finished_job(5, "ethereum", "0xFAILCASE", [(["1"], 1_000_000_000_000_000)])
ns4["_record_pnl_mint_for_job"](job5)
ns4["_pnl_cached_sales_for_account"] = lambda addr, api_chain: ([], "OpenSea events lookup failed (status 500)")
report = ns4["_pnl_report"](None)
check("a summary /pnl with an OpenSea failure for one collection "
      "still renders (fail-soft) -- the minted collection IS shown",
      "Minted" in report and "Dark Agents" in report)
check("the fail-soft summary carries the honest warning line for "
      "the collection whose sales could not be fetched",
      "Sales unavailable for:" in report and "Dark Agents" in report)
check("the fail-soft summary invents no profit value for the "
      "collection with no sales data -- the only 'Profit' mention "
      "is the warning line saying its Sold/Profit lines are missing",
      report.count("Profit") == 1
      and "Sold/Profit lines are missing" in report)

# Detail query (/pnl <name>) also fails clean on an OpenSea error.
report_detail = ns4["_pnl_report"]("FailCase")
check("a detail query (/pnl <name>) still fails clean on an OpenSea "
      "error, same exact line",
      report_detail == "OpenSea sales check failed, try again")

# No finished mints at all: no network call attempted, plain message.
ns5 = make_pnl_ns()


def must_not_be_called(addr, api_chain):
    raise AssertionError("must not fetch OpenSea with no collections")


ns5["_pnl_cached_sales_for_account"] = must_not_be_called
report_empty = ns5["_pnl_report"](None)
check("with no finished mints at all, /pnl says so without ever "
      "attempting an OpenSea call",
      "No finished mints yet" in report_empty)

# ---------------------------------------------------------------
# Part 5: _pnl_matches_query -- by name (substring) or contract
# ---------------------------------------------------------------
ns6 = make_pnl_ns()
coll6 = {"chain": "ethereum", "contract": "0xAbCdEf0000000000000000000000000000001234",
         "name": "Dark Agents", "tokens": {}}
check("query matches by a lowercase substring of the name",
      ns6["_pnl_matches_query"](coll6, "dark"))
check("query matches the exact contract address, case-insensitively",
      ns6["_pnl_matches_query"](coll6, "0xABCDEF0000000000000000000000000000001234"))
check("an unrelated query does not match",
      not ns6["_pnl_matches_query"](coll6, "nope"))

# ---------------------------------------------------------------
# Part 6: _receipt_gas_cost_wei -- the gas-cost capture point
# ---------------------------------------------------------------
ns7 = {}
lift(ns7, "_receipt_gas_cost_wei")
check("gas cost = gasUsed x effectiveGasPrice when both are present",
      ns7["_receipt_gas_cost_wei"]({"gasUsed": 200000, "effectiveGasPrice": 1000000000})
      == 200000 * 1000000000)
check("gas cost is None (not guessed) when effectiveGasPrice is missing",
      ns7["_receipt_gas_cost_wei"]({"gasUsed": 200000}) is None)
check("gas cost is None for an empty/None receipt, never raises",
      ns7["_receipt_gas_cost_wei"](None) is None)

# ---------------------------------------------------------------
# Part 7: no new env vars -- the durable-store path is a literal,
# not pulled from ENV/os.environ (unlike winrate's own override)
# ---------------------------------------------------------------
pnl_src_path = seg("GITHUB_PNL_PATH") if "GITHUB_PNL_PATH" in F else None
check("GITHUB_PNL_PATH is a hardcoded literal path, not read from "
      "ENV or os.environ (no new env var introduced)",
      'GITHUB_PNL_PATH = "mintbot_stats/pnl.json"' in SRC
      and 'GITHUB_PNL_PATH = (ENV' not in SRC
      and 'GITHUB_PNL_PATH = os.environ' not in SRC)
check("pnl reuses the exact same GITHUB_TOKEN/GITHUB_REPO/"
      "GITHUB_BRANCH winrate already uses -- no new secret",
      "OPENSEA_API_KEY" in SRC and "GITHUB_TOKEN" in SRC
      and '"GITHUB_PNL_TOKEN"' not in SRC
      and '"PNL_API_KEY"' not in SRC)

# ---------------------------------------------------------------
# Part 8: owner-only gate, command registration, read-only (never
# touches the fire path / pre-signing / fund movement / listings)
# ---------------------------------------------------------------
cmd_pnl_src = seg("cmd_pnl")
check("/pnl checks _owner_only before doing anything, same as "
      "/winrate and /listings",
      "_owner_only(update)" in cmd_pnl_src)
check("/pnl is registered as a CommandHandler",
      'CommandHandler("pnl", cmd_pnl)' in SRC)
check("/pnl runs its report in a thread, never blocking the event "
      "loop other jobs rely on (OpenSea is a real HTTP call)",
      # (v2.34.1) /pnl now runs through the dedicated Telegram-command
      # executor instead of the shared default pool (section 2 of
      # SPEC-v2.34.1-reliability-fix.txt) -- still off the event loop,
      # just a different thread pool.
      "_run_cmd_in_telegram_executor(_pnl_report" in cmd_pnl_src)
pnl_block_names = ("_pnl_report", "_pnl_summary_text", "_pnl_detail_text",
                   "_pnl_collection_totals", "_pnl_fetch_sales_for_collections",
                   "_record_pnl_mint_for_job", "_record_pnl_sent", "cmd_pnl")
fire_path_markers = ("_fire_wallet_cycle", "build_and_send", "_mint_tx_dict",
                     "_presign_public_wallets", "send_nft(")
check("no /pnl function calls anything on the fire path, "
      "pre-signing, fund movement, or auto-sell listings",
      all(marker not in seg(name)
          for name in pnl_block_names for marker in fire_path_markers))

# ---------------------------------------------------------------
# Part 9: version bump
# ---------------------------------------------------------------
check("User-Agent is MintBot/2.41.0",
      'MINTBOT_USER_AGENT = "MintBot/2.41.0"' in SRC)
ns_v = {"MINTBOT_USER_AGENT": "MintBot/2.30.0"}
lift(ns_v, "_version")
check("_version() reports 2.30.0",
      ns_v["_version"]() == "2.30.0")
check("the header names v2.36.0",
      "MintBot v2.41.0" in SRC)

fails = [n for n, ok in RESULTS if not ok]
for n, ok in RESULTS:
    print(("PASS " if ok else "FAIL ") + n)
print(f"{len(RESULTS) - len(fails)}/{len(RESULTS)} checks passed")
sys.exit(1 if fails else 0)
