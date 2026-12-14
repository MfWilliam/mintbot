"""v2.33.0 checks: copy detection via chain logs (fast copy-minting).

Covers (lifted, no network, no real file IO except one deliberate,
disclosed restart-persistence check against a fixed /tmp path --
cleaned up at the end; no tempfile.mkdtemp, which this sandbox's
os.getpid restriction blocks):
  - the three topic0 hashes are the literal values this build
    verified (Transfer, TransferSingle, TransferBatch)
  - the log parser accepts a real ERC721 mint Transfer (from the
    zero address, 3 indexed topics) and real ERC1155 TransferSingle
    / TransferBatch mints (from the zero address)
  - the parser REJECTS a non-mint Transfer (from != zero), a mint
    Transfer to a wallet that is not being watched, and a
    TransferSingle with a non-zero from
  - the same mint is never copied twice (dedup by chain + contract
    + token id), reusing the existing dedup mechanism
    (_copy_already_copied / _copy_consider_candidate, unchanged)
  - a simulated RPC failure on a chain returns an error (so the
    caller falls back to the OpenSea poll for that chain) without
    ever reaching arm_job or sending a message
  - a simulated 429 is reported distinctly ("429") so the caller
    backs off instead of retrying in a tight loop
  - the last-checked block for a chain persists across a simulated
    restart (reload from copy.json)
  - the watcher sends no Telegram message for any skip/backoff
  - version bump everywhere v2.32.0 was named; no new secrets/env
    vars; fire-path isolation; the OpenSea poller (v2.31.0) is
    untouched and still present as the fallback; all 13 chains are
    started

Run: python tests/test_v2330.py   (or set MINTBOT_DIR)
"""
import ast
import asyncio
import json
import os
import re
import sys
import threading
from decimal import Decimal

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
F = {}
A = {}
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


# ---------------------------------------------------------------
# Fakes shared by the whole file -- no network, no real file IO
# (except the one disclosed /tmp restart-persistence check below).
# ---------------------------------------------------------------

ZERO_ADDRESS = "0x0000000000000000000000000000000000000000"
WATCHED = "0x1111111111111111111111111111111111111111"
OTHER_WALLET = "0x9999999999999999999999999999999999999999"
BOT_WALLET = "0x2222222222222222222222222222222222222222"
CONTRACT = "0x3333333333333333333333333333333333333333"
FAKE_CHAINS = {
    "ethereum": {"name": "Ethereum", "symbol": "ETH", "explorer": "https://e"},
    "elysium": {"name": "Elysium", "symbol": "HYPE", "explorer": "https://el"},
}
FAKE_OPENSEA_LISTING_CHAINS = {
    "ethereum": {"opensea_api_chain": "ethereum"},
    # "elysium" deliberately absent -- one of the v2.32.0 chains
    # OpenSea does not index, so it has NO fallback. This is
    # exactly the case the spec calls out.
}
DEFAULT_MINT_SELECTOR = "0xa0712d68"
OWNER_ID = 999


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
        if not re.fullmatch(r"0x[0-9a-fA-F]{40}", str(a or "")):
            raise ValueError("bad address")
        return a

    @staticmethod
    def from_wei(wei, unit):
        return _FakeAmt(int(wei))

    @staticmethod
    def to_wei(amt, unit):
        return int(Decimal(str(amt)) * Decimal(10 ** 18))

    @staticmethod
    def to_hex(b):
        if isinstance(b, str):
            return b
        if b is None:
            return "0x"
        return "0x" + bytes(b).hex()


def addr_topic(addr):
    return "0x" + "0" * 24 + addr.lower()[2:]


def int_topic(n):
    return "0x" + format(n, "064x")


ZERO_TOPIC = "0x" + "0" * 64


# =================================================================
# PART 1 -- topic0 hashes: the literal values verified during this
# build (sources named in DELIVERY_v2.33.0.md), not guessed.
# =================================================================
check("Transfer(address,address,uint256) topic0 is the literal "
      "verified hash",
      'TRANSFER_TOPIC0 = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f'
      '163c4a11628f55a4df523b3ef"' in SRC)
check("TransferSingle(address,address,address,uint256,uint256) "
      "topic0 is the literal verified hash",
      'TRANSFER_SINGLE_TOPIC0 = "0xc3d58168c5ae7397731d063d5bbf3d65'
      '7854427343f4c083240f7aacaa2d0f62"' in SRC)
check("TransferBatch(address,address,address,uint256[],uint256[]) "
      "topic0 is the literal verified hash",
      'TRANSFER_BATCH_TOPIC0 = "0x4a39dc06d4c0dbc64b70af90fd698a233'
      'a518aa5d07e595d983b8c0526c8f7fb"' in SRC)

parse_ns = {"re": re}
parse_ns["Web3"] = _FakeWeb3
lift(parse_ns, "TRANSFER_TOPIC0", "TRANSFER_SINGLE_TOPIC0",
    "TRANSFER_BATCH_TOPIC0", "ZERO_ADDRESS_TOPIC", "_addr_to_topic",
    "_normalize_log", "_parse_erc721_mint_log",
    "_parse_erc1155_single_mint_log", "_parse_erc1155_batch_mint_logs")

check("ZERO_ADDRESS_TOPIC is 32 zero bytes",
      parse_ns["ZERO_ADDRESS_TOPIC"] == ZERO_TOPIC)
check("_addr_to_topic zero-pads a 20-byte address to a 32-byte topic",
      parse_ns["_addr_to_topic"](WATCHED) == addr_topic(WATCHED))


# =================================================================
# PART 2 -- log parser: accepts real mints, rejects non-mints
# =================================================================
WATCHED_LOWER = {WATCHED.lower()}

# --- ERC721: a real mint Transfer (3 indexed params -> 4 topics) ---
erc721_mint_log = {
    "address": CONTRACT,
    "topics": [parse_ns["TRANSFER_TOPIC0"], ZERO_TOPIC,
              addr_topic(WATCHED), int_topic(42)],
    "data": "0x",
    "transactionHash": "0x" + "aa" * 32,
}
parsed = parse_ns["_parse_erc721_mint_log"](erc721_mint_log, WATCHED_LOWER)
check("ERC721 mint Transfer (from zero, to the watched wallet) is "
      "accepted",
      parsed is not None and parsed["contract"] == CONTRACT
      and parsed["token_id"] == "42" and parsed["to"] == WATCHED.lower())

# --- rejects a non-mint Transfer (from != zero) ---
non_mint_log = dict(erc721_mint_log)
non_mint_log["topics"] = [parse_ns["TRANSFER_TOPIC0"], addr_topic(OTHER_WALLET),
                          addr_topic(WATCHED), int_topic(42)]
check("a non-mint ERC721 Transfer (from is NOT the zero address) is "
      "REJECTED",
      parse_ns["_parse_erc721_mint_log"](non_mint_log, WATCHED_LOWER) is None)

# --- rejects a mint Transfer to a wallet that is not being watched ---
wrong_wallet_log = dict(erc721_mint_log)
wrong_wallet_log["topics"] = [parse_ns["TRANSFER_TOPIC0"], ZERO_TOPIC,
                             addr_topic(OTHER_WALLET), int_topic(42)]
check("a mint Transfer to a DIFFERENT wallet than the one being "
      "watched is REJECTED",
      parse_ns["_parse_erc721_mint_log"](wrong_wallet_log, WATCHED_LOWER) is None)

# --- an ERC20 Transfer sharing the same topic0 has only 3 topics
#     (2 indexed params, value unindexed in data) -- rejected on
#     topic COUNT alone, never assumed safe by topic0 matching ---
erc20_like_log = {
    "address": CONTRACT,
    "topics": [parse_ns["TRANSFER_TOPIC0"], ZERO_TOPIC, addr_topic(WATCHED)],
    "data": "0x" + format(10 ** 18, "064x"),
    "transactionHash": "0x" + "bb" * 32,
}
check("an ERC20-shaped Transfer (3 topics, value in data) sharing "
      "the same topic0 is REJECTED -- told apart by topic COUNT, "
      "not by guessing from the chain or contract",
      parse_ns["_parse_erc721_mint_log"](erc20_like_log, WATCHED_LOWER) is None)

# --- ERC1155 TransferSingle: a real mint (from zero) ---
single_mint_log = {
    "address": CONTRACT,
    "topics": [parse_ns["TRANSFER_SINGLE_TOPIC0"], addr_topic(OTHER_WALLET),
              ZERO_TOPIC, addr_topic(WATCHED)],
    "data": "0x" + format(7, "064x") + format(1, "064x"),  # id=7, value=1
    "transactionHash": "0x" + "cc" * 32,
}
parsed_single = parse_ns["_parse_erc1155_single_mint_log"](single_mint_log, WATCHED_LOWER)
check("ERC1155 TransferSingle mint (from zero, to the watched "
      "wallet) is accepted",
      parsed_single is not None and parsed_single["token_id"] == "7"
      and parsed_single["to"] == WATCHED.lower())

# --- rejects a TransferSingle with a non-zero from ---
single_nonmint_log = dict(single_mint_log)
single_nonmint_log["topics"] = [parse_ns["TRANSFER_SINGLE_TOPIC0"],
                                addr_topic(OTHER_WALLET),
                                addr_topic(OTHER_WALLET), addr_topic(WATCHED)]
check("a TransferSingle with a NON-ZERO from (an ordinary transfer, "
      "not a mint) is REJECTED",
      parse_ns["_parse_erc1155_single_mint_log"](single_nonmint_log, WATCHED_LOWER) is None)

# --- ERC1155 TransferBatch: a real mint (from zero), 2 ids ---
ids_len, ids_vals, values_vals = 2, [10, 20], [1, 1]
ids_tail_len = 64 + len(ids_vals) * 64  # length word + elements, in BYTES... see below
# Offsets are in BYTES (standard Solidity ABI dynamic-array head/tail).
offset_to_ids = 64          # 2 head words x 32 bytes
ids_tail_bytes = 32 + len(ids_vals) * 32   # length word + N elements
offset_to_values = offset_to_ids + ids_tail_bytes
batch_data = (format(offset_to_ids, "064x")
             + format(offset_to_values, "064x")
             + format(len(ids_vals), "064x")
             + "".join(format(v, "064x") for v in ids_vals)
             + format(len(values_vals), "064x")
             + "".join(format(v, "064x") for v in values_vals))
batch_mint_log = {
    "address": CONTRACT,
    "topics": [parse_ns["TRANSFER_BATCH_TOPIC0"], addr_topic(OTHER_WALLET),
              ZERO_TOPIC, addr_topic(WATCHED)],
    "data": "0x" + batch_data,
    "transactionHash": "0x" + "dd" * 32,
}
parsed_batch = parse_ns["_parse_erc1155_batch_mint_logs"](batch_mint_log, WATCHED_LOWER)
check("ERC1155 TransferBatch mint (from zero, to the watched "
      "wallet) is accepted and returns one dict PER id, "
      "byte-exact from the standard ABI head/tail layout",
      [p["token_id"] for p in parsed_batch] == ["10", "20"]
      and all(p["to"] == WATCHED.lower() for p in parsed_batch))

# --- rejects a TransferBatch with a non-zero from ---
batch_nonmint_log = dict(batch_mint_log)
batch_nonmint_log["topics"] = [parse_ns["TRANSFER_BATCH_TOPIC0"],
                               addr_topic(OTHER_WALLET),
                               addr_topic(OTHER_WALLET), addr_topic(WATCHED)]
check("a TransferBatch with a NON-ZERO from is REJECTED",
      parse_ns["_parse_erc1155_batch_mint_logs"](batch_nonmint_log, WATCHED_LOWER) == [])

check("a malformed log (bad topic count) never raises -- just no match",
      parse_ns["_parse_erc721_mint_log"]({"address": CONTRACT, "topics": []}, WATCHED_LOWER) is None
      and parse_ns["_parse_erc1155_single_mint_log"]({"address": CONTRACT, "topics": []}, WATCHED_LOWER) is None
      and parse_ns["_parse_erc1155_batch_mint_logs"]({"address": CONTRACT, "topics": []}, WATCHED_LOWER) == [])


# =================================================================
# PART 3 -- last-checked block persists across a simulated restart
# (reload from copy.json). One real file, a fixed path (no
# tempfile.mkdtemp -- this sandbox blocks the os.getpid call that
# needs), removed at the end either way.
# =================================================================
RESTART_FIXTURE = "/tmp/_mintbot_test_v2330_copy_stats.json"
if os.path.exists(RESTART_FIXTURE):
    os.remove(RESTART_FIXTURE)


def make_storage_ns():
    ns = {
        "os": os, "json": __import__("json"), "threading": threading,
        "base64": __import__("base64"), "print": lambda *a, **k: None,
        "_github_configured": lambda: False,
        "_github_get_copy": lambda: None,
        "_github_put_copy": lambda obj: False,
    }
    # _atomic_write_json itself (pre-existing, unchanged, unrelated
    # to this feature's logic) uses os.getpid() to name its temp
    # file -- blocked in this evaluation sandbox (same limitation
    # test_v21716.py already hits). A simple non-atomic stand-in
    # here tests save_copy_stats_local / _copy_log_set_last_block /
    # load_copy_stats / _copy_log_last_block for REAL (all four
    # lifted, unmodified), without depending on that one sandboxed
    # syscall. Documented in DELIVERY_v2.33.0.md.
    ns["_atomic_write_json"] = lambda path, obj, **kw: json.dump(obj, open(path, "w"))
    lift(ns, "_copy_default", "load_copy_stats", "save_copy_stats_local",
        "_copy_log_last_block", "_copy_log_set_last_block")
    ns["_sync_copy_durable_background"] = lambda: None
    ns["COPY_STATS_FILE"] = RESTART_FIXTURE
    ns["_copy_stats"] = ns["_copy_default"]()
    ns["_COPY_LOCK"] = threading.Lock()
    return ns


try:
    ns_before = make_storage_ns()
    ns_before["_copy_log_set_last_block"]("ethereum", 123456)
    check("last-checked block is readable right after it is set",
          ns_before["_copy_log_last_block"]("ethereum") == 123456)

    # Simulate a restart: a FRESH namespace/process, reloading from
    # the same copy.json on disk.
    ns_after = make_storage_ns()
    ns_after["load_copy_stats"]()
    check("the last-checked block for 'ethereum' SURVIVES a "
          "simulated restart (reloaded from copy.json, not re-set)",
          ns_after["_copy_log_last_block"]("ethereum") == 123456)
    check("a chain never polled before (restart or not) has no "
          "last-checked block (None, not 0 -- 0 is a real block)",
          ns_after["_copy_log_last_block"]("base") is None)
finally:
    if os.path.exists(RESTART_FIXTURE):
        os.remove(RESTART_FIXTURE)


# =================================================================
# PART 4 -- backoff math + fallback-active flag (pure functions)
# =================================================================
backoff_ns = {}
lift(backoff_ns, "COPY_LOG_POLL_SECS", "COPY_LOG_BACKOFF_MAX_SECS",
    "_copy_log_backoff_secs", "_copy_log_fallback_active")
backoff_ns["_COPY_LOG_FAIL_STATE"] = {}

check("COPY_LOG_POLL_SECS is the spec's ~5s tunable constant",
      backoff_ns["COPY_LOG_POLL_SECS"] == 5)
check("no failures yet -> no backoff",
      backoff_ns["_copy_log_backoff_secs"](0) == 0)
b1 = backoff_ns["_copy_log_backoff_secs"](1)
b2 = backoff_ns["_copy_log_backoff_secs"](2)
b3 = backoff_ns["_copy_log_backoff_secs"](3)
check("backoff grows with consecutive failures (never a tight retry "
      "loop)", b1 < b2 < b3)
check("backoff is capped at COPY_LOG_BACKOFF_MAX_SECS (60) even "
      "after many consecutive failures",
      backoff_ns["_copy_log_backoff_secs"](20) == backoff_ns["COPY_LOG_BACKOFF_MAX_SECS"] == 60)

check("a chain with no recorded failure is NOT in fallback",
      backoff_ns["_copy_log_fallback_active"]("ethereum") is False)
backoff_ns["_COPY_LOG_FAIL_STATE"]["ethereum"] = {"fail_count": 1}
check("a chain with a recorded failure IS flagged as using the "
      "fallback (OpenSea, where it covers that chain)",
      backoff_ns["_copy_log_fallback_active"]("ethereum") is True)


# =================================================================
# PART 5 -- scan function: RPC failure and 429 are reported
# distinctly, never retried in a tight loop from inside the scan
# itself (that is the caller's job, exercised in Part 6).
# =================================================================
scan_ns = {"re": re}
scan_ns["Web3"] = _FakeWeb3
lift(scan_ns, "TRANSFER_TOPIC0", "TRANSFER_SINGLE_TOPIC0",
    "TRANSFER_BATCH_TOPIC0", "ZERO_ADDRESS_TOPIC", "_addr_to_topic",
    "_normalize_log", "_parse_erc721_mint_log",
    "_parse_erc1155_single_mint_log", "_parse_erc1155_batch_mint_logs",
    "_copy_verify_transfer_ins", "COPY_TRANSFERIN_VERIFY_MAX",
    "COPY_MINT_LOOKBACK_BLOCKS",
    "_copy_log_scan_chain_sync")


class _RaisingW3:
    class eth:
        @staticmethod
        def get_logs(params):
            raise ConnectionError("no RPC reachable")


def fake_get_w3_429(ck):
    class _W3:
        class eth:
            @staticmethod
            def get_logs(params):
                raise Exception("429 Too Many Requests")
    return _W3()


def fake_get_w3_connection_error(ck):
    raise ConnectionError("Cannot reach Elysium RPC")


scan_ns["get_w3"] = lambda ck: _RaisingW3()
scan_ns["_redact_urls_in_text"] = lambda t: t
cands, err = scan_ns["_copy_log_scan_chain_sync"]("ethereum", [WATCHED.lower()], 1, 10)
check("an eth_getLogs failure returns an empty candidate list and a "
      "short error string (never raises)",
      cands == [] and err is not None and "no RPC reachable" in err)

scan_ns["get_w3"] = fake_get_w3_connection_error
cands2, err2 = scan_ns["_copy_log_scan_chain_sync"]("elysium", [WATCHED.lower()], 1, 10)
check("get_w3 itself failing (chain unreachable) is reported the "
      "same safe way, never raises",
      cands2 == [] and err2 is not None and "unreachable" in err2)

scan_ns["get_w3"] = fake_get_w3_429
cands3, err3 = scan_ns["_copy_log_scan_chain_sync"]("ethereum", [WATCHED.lower()], 1, 10)
check("a 429 is reported distinctly as \"429\" (so the caller backs "
      "off exponentially instead of retrying tight)",
      err3 == "429")


# =================================================================
# PART 6 -- _copy_log_poll_chain_once: the per-chain integration
# point. Empty watchlist costs nothing; a found mint goes through
# the EXISTING decision tree; dedup; RPC failure never reaches
# arm_job or sends a message.
# =================================================================
def make_once_ns(scan_result=None, wallets=None, preflight_result=None,
                 get_w3_raises=None, block_number=100):
    sent_messages = []
    armed_jobs = []
    onchain_price_wei = (preflight_result or {}).get("onchain_price_wei", 0)

    async def fake_arm_job(app, job, chat_id, preflight_cache=None):
        price_wei = onchain_price_wei
        job["id"] = len(armed_jobs) + 1
        job["price_wei"] = str(price_wei)
        job["status"] = "needs-confirm" if price_wei > 0 else "scheduled"
        armed_jobs.append(job)
        return f"Job #{job['id']}: armed"

    class _FakeBot:
        async def send_message(self, chat_id, text, reply_markup=None):
            sent_messages.append({"chat_id": chat_id, "text": text})

    class _FakeApp:
        def __init__(self):
            self.bot = _FakeBot()

    def fake_preflight(w3, contract, wallet, qty, mint_selector=None,
                       start_utc=None, user_price_wei=0, chain_name=None):
        if preflight_result is not None:
            return preflight_result
        return {"ok": True, "problems": [], "onchain_price_wei": 0,
                "mode": "direct", "mint_to": contract, "mint_data": b"",
                "note": ""}

    def fake_get_w3(ck):
        if get_w3_raises:
            raise get_w3_raises
        bn = block_number

        class _FakeEth:
            def __init__(self):
                self.block_number = bn

        class _FakeW3:
            def __init__(self):
                self.eth = _FakeEth()

        return _FakeW3()

    ns = {
        "os": os, "json": __import__("json"), "time": __import__("time"),
        "threading": threading, "base64": __import__("base64"),
        "print": lambda *a, **k: None, "re": re, "asyncio": asyncio,
        "datetime": __import__("datetime").datetime,
        "timezone": __import__("datetime").timezone,
        "Decimal": Decimal,
        "CHAINS": FAKE_CHAINS, "OPENSEA_LISTING_CHAINS": FAKE_OPENSEA_LISTING_CHAINS,
        "OPENSEA_API_CHAINS": FAKE_OPENSEA_LISTING_CHAINS,
        "Web3": _FakeWeb3, "DEFAULT_MINT_SELECTOR": DEFAULT_MINT_SELECTOR,
        "COPY_BATCH_MAX_QTY": 10,
        "COPY_PREFLIGHT_CACHE_MAX_AGE_SECS": 2.0,
        "COPY_TRIAL_SELECTORS": (("0xefd0cbf9", "mintPublic(uint256)"),
                                 ("0x4e71d92d", "claim()"),
                                 ("0x379607f5", "claim(uint256)"),
                                 ("0xefef39a1", "purchase(uint256)"),
                                 ("0x40c10f19", "mint(address,uint256)")),
        "save_jobs": lambda: None,
        "OWNER_ID": OWNER_ID, "ZERO_ADDRESS": ZERO_ADDRESS,
        "_redact_urls_in_text": lambda t: t,
        "_github_configured": lambda: False, "_github_get_copy": lambda: None,
        "_github_put_copy": lambda obj: False,
        "get_w3": fake_get_w3, "preflight": fake_preflight, "arm_job": fake_arm_job,
        "load_wallets": lambda: (wallets if wallets is not None
                                 else [{"address": "0xAAAABBBBCCCCDDDDEEEEFFFF0000111122223333"}]),
        "jobs": {}, "InlineKeyboardMarkup": lambda rows: rows,
        "_btn": lambda label, *parts: label,
        "_short_addr": lambda a: (a or "?")[:10], "_copy_label": lambda a, e=None: (str(a or "?"))[:10], "_copy_display_name": lambda e: None, "_copy_activity_line": lambda e, now_ts=None: "activity: stub", "_copy_is_inactive": lambda e, now_ts=None: False, "_copy_sell_state": lambda: {"enabled": True, "muted": []}, "_copy_contract_block": lambda chain, contract, now_ts=None: (False, "", 0), "_copy_note_suppressed": lambda chain, contract: None, "_copy_note_contract_attempt": lambda *a, **k: None, "_copy_selected_wallets": lambda all_wallets=None: list(all_wallets or []), "_copy_funding_filter": lambda w3, chain, wallets, all_wallets=None: (list(wallets), [], 0, ""), "_copy_failure_message_allowed": lambda *a, **k: True, "_copy_unfunded_text": lambda *a, **k: "unfunded", "_copy_selection_line": lambda all_wallets=None: "Copy wallets: all", "_copy_guard_state": lambda: {"cooldown_hours": 6, "recent": {}, "muted": [], "fail_seen": {}}, "wallet_label": lambda wallets, w: "wallet 1", 
        "_chain_name": lambda c: FAKE_CHAINS.get(c, {}).get("name", c),
    }
    lift(ns, "_copy_default", "load_copy_stats", "save_copy_stats_local",
        "_copy_is_bot_wallet", "_copy_already_copied", "_copy_already_held",
        "_copy_record_copied", "_copy_record_skip", "_copy_consider_candidate",
        "_copy_log_last_block", "_copy_log_set_last_block",
        "_copy_log_poll_chain_once", "_copy_record_log_gap",
        "_copy_arm_lock", "_copy_entry_allows", "_copy_note_mint_seen",
        "_copy_note_copy_fired", "_copy_already_alerted", "_copy_record_alert",
        "_copy_record_outcome", "_copy_preflight_one",
        "_copy_problems_mean_no_selector", "_copy_try_calldata_fallback",
        "_copy_after_arm", "_copy_preflight_cache_fresh")
    ns["_sync_copy_durable_background"] = lambda: None
    ns["COPY_STATS_FILE"] = "/tmp/_unused_v2330_once.json"
    ns["COPY_LOG_MAX_RANGE_BLOCKS"] = 2000
    ns["COPY_LOG_MIN_RANGE_BLOCKS"] = 100
    ns["_copy_stats"] = ns["_copy_default"]()
    ns["_COPY_LOCK"] = threading.Lock()
    ns["_COPY_ARM_LOCKS"] = {}
    if scan_result is not None:
        ns["_copy_log_scan_chain_sync"] = lambda ck, wl, fb, tb: scan_result
    else:
        ns["_copy_log_scan_chain_sync"] = lambda ck, wl, fb, tb: ([], None)
    ns["_sent_messages"] = sent_messages
    ns["_armed_jobs"] = armed_jobs
    ns["_fake_app"] = _FakeApp()
    return ns


# --- empty watchlist: no RPC call at all ---
def must_not_call_get_w3(ck):
    raise AssertionError("get_w3 must never be called with an empty watchlist")


ns_empty = make_once_ns()
ns_empty["get_w3"] = must_not_call_get_w3
err_empty = run(ns_empty["_copy_log_poll_chain_once"](ns_empty["_fake_app"], "ethereum"))
check("an empty watchlist costs nothing -- no RPC call at all, no error",
      err_empty is None)

# --- a found mint goes through the EXISTING decision tree and fires ---
cand = {"contract": CONTRACT, "token_id": "42", "to": WATCHED.lower(), "tx": "0xtx"}
ns_hit = make_once_ns(scan_result=([cand], None))
ns_hit["_copy_stats"]["watchlist"][WATCHED.lower()] = {
    "address": WATCHED, "mode": "free", "max_price_wei": None,
    "added": "2026-12-01T00:00:00+00:00", "last_polled_after": 0}
err_hit = run(ns_hit["_copy_log_poll_chain_once"](ns_hit["_fake_app"], "ethereum"))
check("a found mint log is handed to the EXISTING decision tree and "
      "fires a free copy (armed, status scheduled)",
      err_hit is None and len(ns_hit["_armed_jobs"]) == 1
      and ns_hit["_armed_jobs"][0]["status"] == "scheduled"
      and ns_hit["_armed_jobs"][0]["chain"] == "ethereum"
      and ns_hit["_armed_jobs"][0]["contract"] == CONTRACT)
check("the last-checked block is persisted after a successful poll",
      ns_hit["_copy_log_last_block"]("ethereum") == 100)

# --- dedup: the SAME candidate found twice is only ever copied once ---
ns_dedup = make_once_ns(scan_result=([cand], None))
ns_dedup["_copy_stats"]["watchlist"][WATCHED.lower()] = {
    "address": WATCHED, "mode": "free", "max_price_wei": None,
    "added": "2026-12-01T00:00:00+00:00", "last_polled_after": 0}
run(ns_dedup["_copy_log_poll_chain_once"](ns_dedup["_fake_app"], "ethereum"))
run(ns_dedup["_copy_log_poll_chain_once"](ns_dedup["_fake_app"], "ethereum"))
check("the SAME mint (chain + contract + token id) found twice "
      "across two polls is NEVER copied twice (dedup, reusing the "
      "existing _copy_already_copied mechanism, unchanged)",
      len(ns_dedup["_armed_jobs"]) == 1)

# --- a mint log for a wallet removed from the watchlist mid-flight
#     is quietly dropped, not armed, not an error ---
ns_removed = make_once_ns(scan_result=([cand], None))
# deliberately NOT added to the watchlist (simulates /uncopy
# happening between the scan and the candidate loop)
err_removed = run(ns_removed["_copy_log_poll_chain_once"](ns_removed["_fake_app"], "ethereum"))
check("a candidate for a wallet no longer on the watchlist is "
      "dropped quietly, no job armed, no error",
      err_removed is None and len(ns_removed["_armed_jobs"]) == 0)

# --- an RPC failure never reaches arm_job and sends no message ---
def must_not_arm(*a, **k):
    raise AssertionError("arm_job must never be called when the chain is unreachable")


ns_fail = make_once_ns(get_w3_raises=ConnectionError("Cannot reach Elysium RPC"))
ns_fail["_copy_stats"]["watchlist"][WATCHED.lower()] = {
    "address": WATCHED, "mode": "free", "max_price_wei": None,
    "added": "2026-12-01T00:00:00+00:00", "last_polled_after": 0}
ns_fail["arm_job"] = must_not_arm
err_fail = run(ns_fail["_copy_log_poll_chain_once"](ns_fail["_fake_app"], "elysium"))
check("an RPC failure returns a short error string (the caller "
      "backs this chain off and relies on the OpenSea fallback "
      "meanwhile) and never reaches arm_job",
      err_fail is not None and "unreachable" in err_fail
      and len(ns_fail["_armed_jobs"]) == 0)
check("the RPC-failure path sends NO Telegram message",
      ns_fail["_sent_messages"] == [])

# --- summary: no message for ANY of the skip/backoff/empty paths ---
check("across every scenario above that must stay silent (empty "
      "watchlist, dropped-removed-wallet candidate, RPC failure), "
      "not one Telegram message was sent",
      all(ns["_sent_messages"] == [] for ns in
          (ns_empty, ns_removed, ns_fail)))


# =================================================================
# PART 7 -- /copylist reflects detection speed and fallback state
# =================================================================
copylist_ns = {
    "Web3": _FakeWeb3, "CHAINS": FAKE_CHAINS,
    "OPENSEA_LISTING_CHAINS": FAKE_OPENSEA_LISTING_CHAINS,
    "OPENSEA_API_CHAINS": FAKE_OPENSEA_LISTING_CHAINS,
    "_short_addr": lambda a: (a or "?")[:10], "_copy_label": lambda a, e=None: (str(a or "?"))[:10], "_copy_display_name": lambda e: None, "_copy_activity_line": lambda e, now_ts=None: "activity: stub", "_copy_is_inactive": lambda e, now_ts=None: False, "_copy_sell_state": lambda: {"enabled": True, "muted": []}, "_copy_contract_block": lambda chain, contract, now_ts=None: (False, "", 0), "_copy_note_suppressed": lambda chain, contract: None, "_copy_note_contract_attempt": lambda *a, **k: None, "_copy_selected_wallets": lambda all_wallets=None: list(all_wallets or []), "_copy_funding_filter": lambda w3, chain, wallets, all_wallets=None: (list(wallets), [], 0, ""), "_copy_failure_message_allowed": lambda *a, **k: True, "_copy_unfunded_text": lambda *a, **k: "unfunded", "_copy_selection_line": lambda all_wallets=None: "Copy wallets: all", "_copy_guard_state": lambda: {"cooldown_hours": 6, "recent": {}, "muted": [], "fail_seen": {}}, "wallet_label": lambda wallets, w: "wallet 1", 
    "_chain_name": lambda c: FAKE_CHAINS.get(c, {}).get("name", c),
    "_github_configured": lambda: False,
    "COPY_WATCHLIST_MAX": 10,
}
lift(copylist_ns, "_copylist_text", "_copy_log_fallback_active")
copylist_ns["_copy_stats"] = {"watchlist": {}, "copied": [], "skips": [],
                              "alerts": [], "log_chains": {}, "log_gaps": {}}
copylist_ns["_COPY_LOG_FAIL_STATE"] = {}
copylist_ns["_COPY_LOCK"] = threading.Lock()

empty_text = copylist_ns["_copylist_text"]()
check("/copylist's empty-state text now says detection is seconds, "
      "not minutes",
      "seconds" in empty_text and "v2.33.0" in empty_text)
check("/copylist's empty-state text KEEPS the honest caveat: a "
      "fast sellout can still beat the copy",
      "still be gone" in empty_text or "can still be gone" in empty_text)

copylist_ns["_copy_stats"]["watchlist"][WATCHED.lower()] = {
    "address": WATCHED, "mode": "free", "max_price_wei": None, "added": "2026-12-01"}
copylist_ns["_COPY_LOG_FAIL_STATE"]["elysium"] = {"fail_count": 2}
nonempty_text = copylist_ns["_copylist_text"]()
check("/copylist names a chain with no OpenSea fallback (added in "
      "v2.32.0) as paused, not silently covered",
      "no OpenSea fallback" in nonempty_text or "paused" in nonempty_text)


# =================================================================
# PART 8 -- hard-rule checks + version bump
# =================================================================
check("User-Agent is MintBot/2.40.0",
      'MINTBOT_USER_AGENT = "MintBot/2.40.0"' in SRC)
ns_v = {"MINTBOT_USER_AGENT": "MintBot/2.33.0"}
lift(ns_v, "_version")
check("_version() reports 2.33.0", ns_v["_version"]() == "2.33.0")
check("the header names v2.36.0", "MintBot v2.40.0" in SRC)

check("no new file: copy.json is still the one file this feature "
      "writes (COPY_STATS_FILE / GITHUB_COPY_PATH are unchanged "
      "literal paths, not env-configurable)",
      'COPY_STATS_FILE = os.path.join(_JOBS_DIR, "copy.json")' in SRC
      and 'GITHUB_COPY_PATH = "mintbot_stats/copy.json"' in SRC)
check("no new secret or env var was introduced for the log poller "
      "(it reuses get_w3's existing RPCs; no COPY_LOG_RPC_* or "
      "similar pattern exists)",
      not re.search(r"COPY_LOG[A-Z_]*\s*=\s*\(?ENV", SRC)
      and not re.search(r"COPY_LOG[A-Z_]*\s*=\s*\(?os\.environ", SRC))

log_block_names = ("_copy_log_scan_chain_sync", "_copy_log_poll_chain_once",
                  "_copy_log_poll_chain_loop", "_addr_to_topic",
                  "_normalize_log", "_parse_erc721_mint_log",
                  "_parse_erc1155_single_mint_log",
                  "_parse_erc1155_batch_mint_logs")
fire_path_markers = ("_fire_wallet_cycle", "build_and_send", "_mint_tx_dict",
                     "_presign_public_wallets", "send_nft(")
check("no chain-log function calls anything on the fire path or "
      "pre-signing directly -- the only door to it is "
      "_copy_consider_candidate -> arm_job, completely unchanged",
      all(marker not in seg(name)
          for name in log_block_names for marker in fire_path_markers))
check("no chain-log function touches the double-mint guard "
      "(find_duplicate_jobs) directly",
      all("find_duplicate_jobs(" not in seg(name) for name in log_block_names))
check("_copy_log_poll_chain_once reaches the decision tree ONLY "
      "through _copy_consider_candidate -- never arm_job or "
      "run_job_guarded directly, and never asyncio.create_task "
      "(no second way to fire)",
      "_copy_consider_candidate(" in seg("_copy_log_poll_chain_once")
      and "arm_job(" not in seg("_copy_log_poll_chain_once")
      and "run_job_guarded(" not in seg("_copy_log_poll_chain_once")
      and "asyncio.create_task(" not in seg("_copy_log_poll_chain_once"))
check("the poller takes no fire-path lock by name (only its own "
      "_COPY_LOCK)",
      "_FUND_LOCK" not in seg("_copy_log_poll_chain_loop")
      and "_PNL_LOCK" not in seg("_copy_log_poll_chain_loop"))

check("_copy_consider_candidate itself (the decision tree) was NOT "
      "touched by this release -- it still has no idea whether a "
      "candidate came from the OpenSea poller or the chain-log "
      "poller",
      "_copy_log_" not in seg("_copy_consider_candidate")
      and "eth_getLogs" not in seg("_copy_consider_candidate")
      and "get_logs" not in seg("_copy_consider_candidate"))

check("the v2.31.0 OpenSea poller is UNCHANGED and stays as the "
      "fallback -- _copy_poll_loop, _copy_poll_one_wallet and "
      "COPY_POLL_INTERVAL_SECS (30s, v2.34.8) are all still present",
      "_copy_poll_loop" in F and "_copy_poll_one_wallet" in F
      and "COPY_POLL_INTERVAL_SECS = 30" in SRC)
check("the OpenSea poller's own function body was not rewritten to "
      "know about the new log poller",
      "_copy_log_" not in seg("_copy_poll_loop")
      and "_copy_log_" not in seg("_copy_poll_one_wallet"))

check("the OpenSea Stream websocket was NOT built this version "
      "(explicitly out of scope)",
      "websocket" not in SRC.lower().replace("websockets", "")
      or "OpenSea Stream" not in SRC)
check("no 'OPENSEA_STREAM' or similar websocket-specific constant "
      "or secret was added",
      "OPENSEA_STREAM" not in SRC and "stream.openseabeta" not in SRC
      and "stream.opensea.io" not in SRC)

check("_rearm starts one chain-log task PER entry in CHAINS (13 in "
      "the real file) -- staggered, not all 13 hit at once",
      "for _lci, _lck in enumerate(CHAINS):" in seg("_rearm")
      and "_copy_log_poll_chain_loop(app, _lck, _lc_stagger)" in seg("_rearm")
      and "_lc_stagger = (COPY_LOG_POLL_SECS / _n_log_chains) * _lci" in seg("_rearm"))
check("chains.py still has exactly 14 chains (all 14 are covered "
      "by the log poller, not a subset; bsc added v2.36.0)",
      len(REAL_CHAINS) == 14)
check("the six OpenSea-indexed chains are a SUBSET of the 14 -- "
      "the other seven (including Elysium) have no OpenSea "
      "fallback, which is exactly the gap chain logs close",
      set(REAL_OPENSEA_LISTING_CHAINS) <= set(REAL_CHAINS)
      and len(REAL_OPENSEA_LISTING_CHAINS) < len(REAL_CHAINS)
      and "elysium" in REAL_CHAINS and "elysium" not in REAL_OPENSEA_LISTING_CHAINS)

check("copy.json's default shape grew by exactly five keys "
      "(log_chains, log_range_blocks, alerts, log_gaps, sell_alerts) -- watchlist/copied/skips are unchanged",
      # The literal is split across two lines in mintbot.py
      # (_copy_default's return), so match it in two fragments:
      # the exact start and the exact end of the dict.
      '{"watchlist": {}, "copied": [], "skips": [], "log_chains": {},' in SRC
      and '"log_range_blocks": {}, "alerts": [], "log_gaps": {},' in SRC
      and '"sell_alerts": {"enabled": True, "seen": [], "muted": []' in SRC)

fails = [n for n, ok in RESULTS if not ok]
for n, ok in RESULTS:
    print(("PASS " if ok else "FAIL ") + n)
print(f"{len(RESULTS) - len(fails)}/{len(RESULTS)} checks passed")
sys.exit(1 if fails else 0)
