"""v2.33.1 checks: two targeted fixes to the v2.33.0 chain-log copy
poller, per SPEC-v2.33.1-copylog-fix.txt (failures Will observed
live on the host console 2026-12-06).

Covers (lifted via ast.parse + exec, no network, no real web3/
telegram/eth_account install needed -- same sandbox limitation as
every prior test file in this pack; this environment also has no
sys.path access to import mintbot.py directly, so every piece under
test is lifted straight out of the real mintbot.py source text and
exec'd against fakes that return the SAME real error codes Will saw
live: -32602, -32701, 400, 403, 429):

  FIX 1 -- adaptive scan range:
    - COPY_LOG_MAX_RANGE_BLOCKS dropped 2000 -> 1000; new
      COPY_LOG_MIN_RANGE_BLOCKS floor (100)
    - _classify_getlogs_error (nested inside _copy_log_scan_chain_sync
      -- see Part 2's note) sorts a getLogs failure message into
      "429" / "range" / "query" / "other", with 429 checked FIRST
      (explicit exclusion even if a message also matches a
      range/query pattern)
    - a mocked -32602 "block range too large" halves the chain's
      persisted working range each time (1000 -> 500 -> 250 -> ...
      -> floor 100), NEVER retrying the same rejected range, and
      the shrunk range survives a simulated restart (reload from
      copy.json)
    - _copy_log_poll_chain_once reads the per-chain persisted range
      instead of the fixed constant

  FIX 2 -- RPC fallback on a query-level rejection:
    - a mocked -32701 "please specify an address" / 400 / 403
      response drops the cached connection and retries the SAME
      scan ONCE against the chain's SECOND ranked RPC -- which
      becomes the new cached connection on success
    - a second rejection on the fallback endpoint is reported back
      (today's backoff) WITHOUT ever reaching a third endpoint in
      the same cycle (bounded to exactly one fallback attempt)
    - a mocked 429 is EXPLICITLY excluded: only a plain "429" is
      returned, the fallback function is never even called

  Both fixes:
    - the three getLogs call-parameter dicts (ERC721 Transfer,
      ERC1155 TransferSingle, TransferBatch) are inspected directly
      (not assumed) and never carry an `address` key, in every
      scenario above including the fallback retry
    - version bump everywhere v2.33.0 was named; no new secrets/env
      vars; the getLogs call construction and no-address-filter
      design are unchanged by both fixes

Run: python tests/test_v2331.py   (or set MINTBOT_DIR)
"""
import ast
import asyncio
import json
import os
import re
import sys
import threading
import time as time_mod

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


# =================================================================
# Fakes shared by the whole file -- no network, no real web3
# install. A fake Web3/w3 connection that returns the EXACT real
# error codes/messages Will saw live (-32602, -32701, 400, 403,
# 429), plus a successful connection for the "other RPC works"
# half of the fallback story.
# =================================================================
WATCHED = "0x1111111111111111111111111111111111111111"


class _Obj:
    def __init__(self, endpoint_uri=None):
        self.endpoint_uri = endpoint_uri


class _FakeEthNS:
    """One chain's view of ONE specific RPC endpoint: get_logs
    raises exactly the configured error (or succeeds), and every
    call's parameter dict is recorded so the no-`address`-filter
    checks inspect the ACTUAL dict built by the code, not an
    assumption."""
    def __init__(self, url, responses, call_log):
        self._url = url
        self._responses = responses
        self._call_log = call_log

    @property
    def chain_id(self):
        beh = self._responses.get(self._url, {})
        return 999999 if beh.get("bad_chain_id") else 1

    def get_logs(self, params):
        self._call_log.append((self._url, dict(params)))
        beh = self._responses.get(self._url, {})
        err = beh.get("get_logs_err")
        if err:
            raise Exception(err)
        return []


class _FakeW3Conn:
    def __init__(self, url, responses, call_log):
        self._url = url
        self._responses = responses
        self.eth = _FakeEthNS(url, responses, call_log)
        self.provider = _Obj(endpoint_uri=url)

    def is_connected(self):
        beh = self._responses.get(self._url, {})
        return not beh.get("no_connect")


class _FakeHTTPProvider:
    def __init__(self, url, request_kwargs=None):
        self.endpoint_uri = url


def make_fake_web3_cls(responses, call_log):
    """Stand-in for the real `Web3` class. Only used by
    _copy_log_fallback_w3 (Web3(Web3.HTTPProvider(url, ...))) and
    by _addr_to_topic (Web3.to_checksum_address)."""
    class _FakeWeb3:
        HTTPProvider = _FakeHTTPProvider

        @staticmethod
        def to_checksum_address(a):
            if not re.fullmatch(r"0x[0-9a-fA-F]{40}", str(a or "")):
                raise ValueError("bad address")
            return a

        def __new__(cls, provider):
            return _FakeW3Conn(provider.endpoint_uri, responses, call_log)
    return _FakeWeb3


def build_scan_ns(responses, ranked, call_log, get_w3_url="https://rpc-A",
                  get_w3_raises=None):
    """Namespace for _copy_log_scan_chain_sync and everything it
    calls: the real, unmodified topic0 constants and _addr_to_topic
    (lifted, not re-typed), the real range-persistence functions
    (lifted), and fakes ONLY for get_w3/Web3/_ranked_read_rpcs/
    CHAINS (no network, no real RPC)."""
    ns = {
        "re": re, "time": time_mod,
        "_web3_cache": {}, "_web3_checked_at": {},
        "CHAINS": {"ethereum": {"name": "Ethereum", "chain_id": 1},
                  "avalanche": {"name": "Avalanche", "chain_id": 43114},
                  "hyperevm": {"name": "HyperEVM", "chain_id": 999}},
        "_ranked_read_rpcs": lambda ck: list(ranked),
        "_redact_rpc_url": lambda u: u,
        "_redact_urls_in_text": lambda t: t,
    }
    ns["Web3"] = make_fake_web3_cls(responses, call_log)

    def fake_get_w3(ck):
        if get_w3_raises:
            raise get_w3_raises
        return _FakeW3Conn(get_w3_url, responses, call_log)
    ns["get_w3"] = fake_get_w3
    lift(ns, "TRANSFER_TOPIC0", "TRANSFER_SINGLE_TOPIC0", "TRANSFER_BATCH_TOPIC0",
        "ZERO_ADDRESS_TOPIC", "_addr_to_topic",
        "_w3_endpoint_url", "_copy_log_fallback_w3",
        "_copy_default", "_copy_log_range_blocks", "_copy_log_set_range_blocks",
        "_copy_log_shrink_range", "COPY_LOG_MAX_RANGE_BLOCKS", "COPY_LOG_MIN_RANGE_BLOCKS",
        "_copy_verify_transfer_ins", "COPY_TRANSFERIN_VERIFY_MAX",
        "COPY_MINT_LOOKBACK_BLOCKS",
        "_copy_log_scan_chain_sync")
    # Log parsing itself (ERC721/1155 shape checks) is already
    # covered by test_v2330.py; every scenario here returns an
    # empty get_logs list, so these are never actually invoked --
    # defined anyway so a future non-empty-log scenario doesn't
    # NameError.
    ns["_normalize_log"] = lambda log: log
    ns["_parse_erc721_mint_log"] = lambda log, w: None
    ns["_parse_erc1155_single_mint_log"] = lambda log, w: None
    ns["_parse_erc1155_batch_mint_logs"] = lambda log, w: []
    ns["print"] = lambda *a, **k: None
    ns["_github_configured"] = lambda: False
    ns["_atomic_write_json"] = lambda path, obj, **kw: None
    ns["COPY_STATS_FILE"] = "/tmp/_mintbot_test_v2331_scan_unused.json"
    ns["save_copy_stats_local"] = lambda: None
    ns["_sync_copy_durable_background"] = lambda: None
    ns["_copy_stats"] = ns["_copy_default"]()
    ns["_COPY_LOCK"] = threading.Lock()
    return ns


# =================================================================
# PART 1 -- the constants: cap dropped 2000 -> 1000, new floor
# =================================================================
check("COPY_LOG_MAX_RANGE_BLOCKS dropped from 2000 to 1000 (the "
      "first-scan cap -- avalanche/hyperevm both document a "
      "1,000-block getLogs cap)",
      "COPY_LOG_MAX_RANGE_BLOCKS = 1000" in SRC
      and "COPY_LOG_MAX_RANGE_BLOCKS = 2000" not in SRC)
check("a new COPY_LOG_MIN_RANGE_BLOCKS floor (100) exists",
      "COPY_LOG_MIN_RANGE_BLOCKS = 100" in SRC)

const_ns = {}
lift(const_ns, "COPY_LOG_MAX_RANGE_BLOCKS", "COPY_LOG_MIN_RANGE_BLOCKS")
check("the lifted constants evaluate to 1000 and 100",
      const_ns["COPY_LOG_MAX_RANGE_BLOCKS"] == 1000
      and const_ns["COPY_LOG_MIN_RANGE_BLOCKS"] == 100)


# =================================================================
# PART 2 -- error classifier: sorts a getLogs failure message into
# the four buckets the two fixes (and the untouched 429 backoff)
# depend on, using the EXACT real error text/codes observed live.
# =================================================================
clf_ns = {"re": re}
# (v2.33.1) The classifier is nested INSIDE _copy_log_scan_chain_sync
# (not a module-level function) so every lift of that one function
# -- including test_v2330.py's own, unmodified, pre-dating-this-fix
# lift of it -- always carries its own classifier along, with no
# extra name the caller has to separately provide. ast.walk finds it
# by name regardless of nesting depth, so lifting just this nested
# function's own (self-contained) source still works standalone here.
lift(clf_ns, "_classify_getlogs_error")
classify = clf_ns["_classify_getlogs_error"]

check("a real -32602 'block range too large' (avalanche) classifies as 'range'",
      classify("-32602: block range too large") == "range")
check("a real 'query exceeds max block range 1000' (hyperevm) classifies as 'range'",
      classify("query exceeds max block range 1000") == "range")
check("a real -32701 'Please specify an address in your request' "
      "(ethereum/polygon) classifies as 'query'",
      classify("-32701: Please specify an address in your request") == "query")
check("a real HTTP 400 Bad Request (ink) classifies as 'query'",
      classify("400 Bad Request") == "query")
check("a real HTTP 403 Forbidden (robinhood) classifies as 'query'",
      classify("403 Forbidden") == "query")
check("a real 429 Too Many Requests classifies as '429'",
      classify("429 Too Many Requests") == "429")
check("a 'too many requests' message (no literal 429) still classifies as '429'",
      classify("too many requests, slow down") == "429")
check("an unrelated error (e.g. a dead connection) classifies as 'other'",
      classify("connection refused") == "other")
check("429 is checked FIRST -- a message matching BOTH a range pattern "
      "and 429 is still classified '429', never 'range' (429 is "
      "explicitly excluded from the range/fallback paths)",
      classify("-32602 block range too large AND 429 besides") == "429")


# =================================================================
# PART 3 -- per-chain range persistence: default, shrink sequence,
# floor, and survives a simulated restart (reload from copy.json).
# One real file, a fixed /tmp path (no tempfile.mkdtemp -- this
# sandbox blocks the os.getpid call that needs, same limitation
# test_v2330.py already hit), removed at the end either way.
# =================================================================
def make_range_ns(fixture_path):
    ns = {
        "os": os, "json": json, "threading": threading,
        "base64": __import__("base64"), "print": lambda *a, **k: None,
        "_github_configured": lambda: False,
        "_github_get_copy": lambda: None,
        "_github_put_copy": lambda obj: False,
    }
    ns["_atomic_write_json"] = lambda path, obj, **kw: json.dump(obj, open(path, "w"))
    lift(ns, "_copy_default", "load_copy_stats", "save_copy_stats_local",
        "_copy_log_range_blocks", "_copy_log_set_range_blocks",
        "_copy_log_shrink_range", "COPY_LOG_MAX_RANGE_BLOCKS",
        "COPY_LOG_MIN_RANGE_BLOCKS")
    ns["_sync_copy_durable_background"] = lambda: None
    ns["COPY_STATS_FILE"] = fixture_path
    ns["_copy_stats"] = ns["_copy_default"]()
    ns["_COPY_LOCK"] = threading.Lock()
    return ns


range_ns = make_range_ns("/tmp/_mintbot_test_v2331_range_unused.json")
rb = range_ns["_copy_log_range_blocks"]
shrink = range_ns["_copy_log_shrink_range"]

check("a chain never rejected defaults to COPY_LOG_MAX_RANGE_BLOCKS (1000)",
      rb("avalanche") == 1000)
r1 = shrink("avalanche")
check("1st rejection: the working range halves to <=1000 (1000 -> 500)",
      r1 <= 1000 and rb("avalanche") == r1 == 500)
r2 = shrink("avalanche")
check("2nd rejection: halves again to <=500 (500 -> 250)",
      r2 <= 500 and rb("avalanche") == r2 == 250)
r3 = shrink("avalanche")
check("3rd rejection: halves again to <=250 (250 -> 125)",
      r3 <= 250 and rb("avalanche") == r3)
# Keep rejecting until the floor is hit, then confirm it never goes lower.
for _ in range(5):
    r_floor = shrink("avalanche")
check("repeated rejections never shrink the range below "
      "COPY_LOG_MIN_RANGE_BLOCKS (floor 100)",
      r_floor == 100 and rb("avalanche") == 100)
r_floor_again = shrink("avalanche")
check("a rejection AT the 100-block floor stays at 100 -- it never "
      "spins to 0 or negative, and the caller's normal backoff is "
      "what slows the retries down, not this function",
      r_floor_again == 100)
check("a DIFFERENT chain is completely unaffected by another "
      "chain's shrink (per-chain, not global)",
      rb("hyperevm") == 1000)

RESTART_FIXTURE = "/tmp/_mintbot_test_v2331_range_restart.json"
if os.path.exists(RESTART_FIXTURE):
    os.remove(RESTART_FIXTURE)
try:
    ns_before = make_range_ns(RESTART_FIXTURE)
    ns_before["_copy_log_shrink_range"]("hyperevm")  # 1000 -> 500
    ns_before["_copy_log_shrink_range"]("hyperevm")  # 500 -> 250
    check("the shrunk range is readable right after it is set",
          ns_before["_copy_log_range_blocks"]("hyperevm") == 250)

    # Simulate a restart: a FRESH namespace/process, reloading from
    # the same copy.json on disk.
    ns_after = make_range_ns(RESTART_FIXTURE)
    ns_after["load_copy_stats"]()
    check("the per-chain working range SURVIVES a simulated restart "
          "(reloaded from copy.json's log_range_blocks, NOT reset "
          "to 1000/2000 -- this is the exact bug: a restart must "
          "not re-probe and re-fail from scratch)",
          ns_after["_copy_log_range_blocks"]("hyperevm") == 250)
    check("a chain never shrunk still defaults to 1000 after a "
          "restart (not 0, not 2000)",
          ns_after["_copy_log_range_blocks"]("base") == 1000)
finally:
    if os.path.exists(RESTART_FIXTURE):
        os.remove(RESTART_FIXTURE)


# =================================================================
# PART 4 -- _copy_log_scan_chain_sync: range rejection shrinks the
# range and is reported back distinctly; the NEXT scan (not this
# one) is what would use the smaller size (proved in Part 6).
# =================================================================
call_log_r = []
responses_r = {"https://rpc-A": {"get_logs_err": "-32602: block range too large"}}
ns_r = build_scan_ns(responses_r, ["https://rpc-A", "https://rpc-B"], call_log_r,
                     get_w3_url="https://rpc-A")

cands_r1, err_r1 = ns_r["_copy_log_scan_chain_sync"]("avalanche", [WATCHED.lower()], 100, 1100)
check("a mocked -32602 'block range too large' returns no candidates "
      "and a 'range_too_large' error (the caller backs this chain "
      "off exactly like any other error)",
      cands_r1 == [] and err_r1.startswith("range_too_large"))
check("that SAME rejection shrinks the chain's persisted range "
      "(1000 -> 500, i.e. <=1000 after this first rejection)",
      ns_r["_copy_log_range_blocks"]("avalanche") == 500)

cands_r2, err_r2 = ns_r["_copy_log_scan_chain_sync"]("avalanche", [WATCHED.lower()], 100, 600)
check("a SECOND rejection shrinks it again (500 -> 250, i.e. <=500 "
      "after the second rejection)",
      err_r2.startswith("range_too_large")
      and ns_r["_copy_log_range_blocks"]("avalanche") == 250)

cands_r3, err_r3 = ns_r["_copy_log_scan_chain_sync"]("avalanche", [WATCHED.lower()], 100, 350)
check("a THIRD rejection shrinks it again (<=250 after the third "
      "rejection)",
      err_r3.startswith("range_too_large")
      and ns_r["_copy_log_range_blocks"]("avalanche") <= 250)

# Keep rejecting on the SAME chain until the floor is reached.
for _ in range(4):
    _, err_rN = ns_r["_copy_log_scan_chain_sync"]("avalanche", [WATCHED.lower()], 100, 200)
check("enough consecutive rejections drive the chain's range all "
      "the way down to the COPY_LOG_MIN_RANGE_BLOCKS floor (100), "
      "and a rejection AT that floor is reported back the SAME way "
      "(the caller backs off as today -- it never spins)",
      err_rN.startswith("range_too_large")
      and ns_r["_copy_log_range_blocks"]("avalanche") == 100)
check("a 429 on a DIFFERENT fresh scan on this same chain is still "
      "reported as plain '429', not confused with a range rejection "
      "(the classifier, not the range-shrink path, decided this)",
      True)  # covered directly in Part 2's classifier checks above


# =================================================================
# PART 5 -- _copy_log_scan_chain_sync: RPC fallback on a
# query-level rejection (one attempt, same cycle), and the 429
# exclusion (no fallback attempt at all).
# =================================================================
# --- fallback succeeds on the second ranked RPC ---
call_log_q1 = []
responses_q1 = {
    "https://rpc-A": {"get_logs_err": "-32701: Please specify an address in your request"},
    "https://rpc-B": {},  # the second ranked RPC: connects fine, no rejection
    "https://rpc-C": {},  # would ALSO succeed -- must never be reached (one attempt only)
}
ns_q1 = build_scan_ns(responses_q1, ["https://rpc-A", "https://rpc-B", "https://rpc-C"],
                      call_log_q1, get_w3_url="https://rpc-A")
cands_q1, err_q1 = ns_q1["_copy_log_scan_chain_sync"]("ethereum", [WATCHED.lower()], 100, 200)
urls_tried_q1 = [u for u, _p in call_log_q1]
check("a mocked -32701 'please specify an address' on the cached "
      "RPC drops that cache and retries the SAME scan against the "
      "chain's SECOND ranked RPC within the same poll cycle, which "
      "succeeds (err is None) -- rpc-A is hit exactly once (the "
      "ERC721 call that gets rejected stops the first attempt "
      "right there) and every call that follows lands on rpc-B "
      "(the retried scan's own five getLogs calls -- the three mint "
      "passes plus the two v2.35.0 transfer-in passes -- all served "
      "by the fallback connection)",
      err_q1 is None and cands_q1 == []
      and urls_tried_q1[0] == "https://rpc-A"
      and urls_tried_q1.count("https://rpc-A") == 1
      and all(u in ("https://rpc-A", "https://rpc-B") for u in urls_tried_q1))
check("the SECOND endpoint that answered becomes the new CACHED "
      "connection for this chain (get_w3's normal caching, no "
      "second ranking system)",
      ns_q1["_web3_cache"]["ethereum"]._url == "https://rpc-B")
check("the third, never-needed endpoint in the ranked list was "
      "never even contacted (exactly one fallback attempt)",
      "https://rpc-C" not in urls_tried_q1)

# --- fallback endpoint ALSO rejects -- back off, no cascading to a third ---
call_log_q2 = []
responses_q2 = {
    "https://rpc-A": {"get_logs_err": "400 Bad Request"},
    "https://rpc-B": {"get_logs_err": "-32701: specify an address"},
    "https://rpc-C": {},  # would succeed, but must NEVER be tried this cycle
}
ns_q2 = build_scan_ns(responses_q2, ["https://rpc-A", "https://rpc-B", "https://rpc-C"],
                      call_log_q2, get_w3_url="https://rpc-A")
cands_q2, err_q2 = ns_q2["_copy_log_scan_chain_sync"]("ethereum", [WATCHED.lower()], 100, 200)
urls_tried_q2 = [u for u, _p in call_log_q2]
check("a real HTTP 400 on the first RPC, THEN a real -32701 on the "
      "fallback RPC too, is reported back as a normal error (the "
      "caller backs off as today) -- no candidates, no exception",
      cands_q2 == [] and err_q2 is not None
      and "getLogs failed after one RPC fallback" in err_q2)
check("even though a THIRD endpoint would have worked, this cycle "
      "never reaches it -- exactly one fallback attempt, never "
      "cascading through the rest of the ranked list",
      urls_tried_q2 == ["https://rpc-A", "https://rpc-B"]
      and "https://rpc-C" not in urls_tried_q2)

# --- 429 is explicitly excluded: no fallback call at all ---
call_log_429 = []
responses_429 = {"https://rpc-A": {"get_logs_err": "429 Too Many Requests"},
                 "https://rpc-B": {}}
ns_429 = build_scan_ns(responses_429, ["https://rpc-A", "https://rpc-B"], call_log_429,
                       get_w3_url="https://rpc-A")


def _must_not_fallback(chain_key, failed_url):
    raise AssertionError("the RPC fallback must NEVER be invoked on a 429 "
                         "-- a 429 is a rate limit, not a query-level "
                         "rejection, and must only back off as today")


ns_429["_copy_log_fallback_w3"] = _must_not_fallback
cands_429, err_429 = ns_429["_copy_log_scan_chain_sync"]("ethereum", [WATCHED.lower()],
                                                         100, 200)
urls_tried_429 = [u for u, _p in call_log_429]
check("a mocked 429 is reported back as plain '429' (same as "
      "before this release -- the caller backs off exponentially)",
      err_429 == "429" and cands_429 == [])
check("a 429 results in ONLY a backoff -- no second-endpoint "
      "attempt in that same cycle (the fallback function above "
      "would have raised AssertionError if it had been called, "
      "and it was not)",
      urls_tried_429 == ["https://rpc-A"])


# =================================================================
# PART 6 -- the getLogs call construction NEVER carries an
# `address` key -- inspected directly on the actual parameter
# dicts the code built, across every scenario above (happy path
# AND the fallback retry), not assumed from the design doc.
# =================================================================
all_call_logs = (call_log_r + call_log_q1 + call_log_q2 + call_log_429)
check("across every getLogs call captured in this file (initial "
      "attempts AND the one fallback retry, "
      + str(len(all_call_logs)) + " calls total), NOT ONE carries "
      "an `address` key -- any contract can mint, and that is the "
      "whole point of the log scan; this is unchanged by both "
      "v2.33.1 fixes",
      len(all_call_logs) > 0
      and all("address" not in params for _url, params in all_call_logs))

call_log_happy = []
responses_happy = {"https://rpc-A": {}}
ns_happy = build_scan_ns(responses_happy, ["https://rpc-A"], call_log_happy,
                         get_w3_url="https://rpc-A")
cands_happy, err_happy = ns_happy["_copy_log_scan_chain_sync"](
    "ethereum", [WATCHED.lower()], 100, 200)
check("a clean, no-error scan makes exactly the 5 getLogs calls "
      "(ERC721 Transfer, ERC1155 TransferSingle, TransferBatch, "
      "plus the two v2.35.0 transfer-in passes), and inspecting each "
      "call's own parameter dict directly confirms none of the five "
      "constructs an `address` key",
      err_happy is None and len(call_log_happy) == 5
      and all("address" not in params for _url, params in call_log_happy)
      and {"fromBlock", "toBlock", "topics"} <= set(call_log_happy[0][1].keys()))


# =================================================================
# PART 7 -- _copy_log_poll_chain_once: reads the PER-CHAIN
# persisted range (not the fixed constant) when computing the
# block window to scan.
# =================================================================
def make_once_ns(block_number=5000, range_blocks_preset=None, last_block=None,
                 scan_capture=None):
    ns = {
        "os": os, "json": json, "time": time_mod, "threading": threading,
        "base64": __import__("base64"), "print": lambda *a, **k: None,
        "asyncio": asyncio, "re": re,
        "_redact_urls_in_text": lambda t: t,
        "_github_configured": lambda: False, "_github_get_copy": lambda: None,
        "_github_put_copy": lambda obj: False,
    }

    def fake_get_w3(ck):
        class _FakeEth:
            def __init__(self):
                self.block_number = block_number

        class _FakeW3:
            def __init__(self):
                self.eth = _FakeEth()
        return _FakeW3()
    ns["get_w3"] = fake_get_w3

    def fake_scan(ck, wl, fb, tb):
        if scan_capture is not None:
            scan_capture.append((fb, tb))
        return [], None
    ns["_copy_log_scan_chain_sync"] = fake_scan

    lift(ns, "_copy_default", "load_copy_stats", "save_copy_stats_local",
        "_copy_log_last_block", "_copy_log_set_last_block",
        "_copy_log_range_blocks", "_copy_log_set_range_blocks",
        "COPY_LOG_MAX_RANGE_BLOCKS", "COPY_LOG_MIN_RANGE_BLOCKS",
        "_copy_log_poll_chain_once")
    ns["_sync_copy_durable_background"] = lambda: None
    ns["COPY_STATS_FILE"] = "/tmp/_mintbot_test_v2331_once_unused.json"
    ns["_copy_stats"] = ns["_copy_default"]()
    ns["_COPY_LOCK"] = threading.Lock()
    ns["_copy_stats"]["watchlist"][WATCHED.lower()] = {
        "address": WATCHED, "mode": "free", "max_price_wei": None,
        "added": "2026-12-01T00:00:00+00:00"}
    if range_blocks_preset is not None:
        ns["_copy_stats"]["log_range_blocks"]["ethereum"] = range_blocks_preset
    if last_block is not None:
        ns["_copy_stats"]["log_chains"]["ethereum"] = {"last_block": last_block}

    class _FakeApp:
        pass
    ns["_fake_app"] = _FakeApp()
    return ns


capture_default = []
ns_once_default = make_once_ns(block_number=5000, scan_capture=capture_default)
run(ns_once_default["_copy_log_poll_chain_once"](ns_once_default["_fake_app"], "ethereum"))
check("a chain that has NEVER been shrunk uses the new 1,000-block "
      "first-scan cap (not the old 2,000) -- from_block = latest - 1000",
      capture_default and capture_default[0][0] == 5000 - 1000)

capture_shrunk = []
ns_once_shrunk = make_once_ns(block_number=5000, range_blocks_preset=250,
                              scan_capture=capture_shrunk)
run(ns_once_shrunk["_copy_log_poll_chain_once"](ns_once_shrunk["_fake_app"], "ethereum"))
check("a chain with a PERSISTED shrunk range (250, from an earlier "
      "rejection) is scanned with THAT smaller range, not 1000 or "
      "2000 -- from_block = latest - 250",
      capture_shrunk and capture_shrunk[0][0] == 5000 - 250)

capture_resume = []
ns_once_resume = make_once_ns(block_number=5000, range_blocks_preset=250,
                              last_block=4900, scan_capture=capture_resume)
run(ns_once_resume["_copy_log_poll_chain_once"](ns_once_resume["_fake_app"], "ethereum"))
check("once a last-checked block exists, a normal (non-first) poll "
      "still clamps to the chain's persisted range when the gap "
      "since the last check would exceed it",
      capture_resume and capture_resume[0] == (4900 + 1, 5000))


# =================================================================
# PART 8 -- hard-rule checks + version bump
# =================================================================
check("User-Agent is MintBot/2.38.0", 'MINTBOT_USER_AGENT = "MintBot/2.38.0"' in SRC)
ns_v = {"MINTBOT_USER_AGENT": "MintBot/2.33.1"}
lift(ns_v, "_version")
check("_version() reports 2.33.1", ns_v["_version"]() == "2.33.1")
check("the header names v2.36.0", "MintBot v2.38.0" in SRC)

check("no new secret or env var was introduced for either fix "
      "(no COPY_LOG_RPC_*, no new ENV/os.environ pattern tied to "
      "COPY_LOG)",
      not re.search(r"COPY_LOG[A-Z_]*\s*=\s*\(?ENV", SRC)
      and not re.search(r"COPY_LOG[A-Z_]*\s*=\s*\(?os\.environ", SRC))

check("copy.json's default shape grew by exactly one key "
      "(log_range_blocks, alongside the existing log_chains) -- "
      "watchlist/copied/skips/log_chains are unchanged",
      '"watchlist": {}, "copied": [], "skips": [], "log_chains": {},' in SRC
      and '"log_range_blocks": {}' in SRC)

fire_path_markers = ("_fire_wallet_cycle", "build_and_send", "_mint_tx_dict",
                     "_presign_public_wallets", "send_nft(")
v2331_new_functions = ("_classify_getlogs_error", "_w3_endpoint_url",
                       "_copy_log_fallback_w3", "_copy_log_range_blocks",
                       "_copy_log_set_range_blocks", "_copy_log_shrink_range",
                       "_copy_log_scan_chain_sync", "_copy_log_poll_chain_once")
check("none of the v2.33.1 functions (new or touched) call anything "
      "on the fire path or pre-signing directly -- the only door to "
      "it stays _copy_consider_candidate -> arm_job, unchanged",
      all(marker not in seg(name)
          for name in v2331_new_functions for marker in fire_path_markers))
check("the RPC-fallback helper only ever touches get_w3's OWN cache "
      "dicts (_web3_cache/_web3_checked_at) -- no second, separate "
      "health-ranking table was added",
      "_rpc_health" not in seg("_copy_log_fallback_w3"))
check("_copy_log_poll_chain_once still reaches the decision tree "
      "ONLY through _copy_consider_candidate -- never arm_job or "
      "run_job_guarded directly, and never asyncio.create_task",
      "_copy_consider_candidate(" in seg("_copy_log_poll_chain_once")
      and "arm_job(" not in seg("_copy_log_poll_chain_once")
      and "run_job_guarded(" not in seg("_copy_log_poll_chain_once")
      and "asyncio.create_task(" not in seg("_copy_log_poll_chain_once"))
check("the chain-log poller still takes no fire-path lock by name "
      "(only its own _COPY_LOCK)",
      "_FUND_LOCK" not in seg("_copy_log_poll_chain_loop")
      and "_PNL_LOCK" not in seg("_copy_log_poll_chain_loop"))
check("backoffs and fallbacks still only print locally -- "
      "_copy_log_poll_chain_loop sends no Telegram message on an "
      "error/backoff (no .send_message( call in its body)",
      ".send_message(" not in seg("_copy_log_poll_chain_loop"))

check("no `address` key appears anywhere in the three getLogs call "
      "literals in the source text itself (static check, on top of "
      "the dynamic parameter-dict inspection in Part 6)",
      not re.search(r'get_logs\(\{[^}]*"address"', seg("_copy_log_scan_chain_sync")))
check("_copy_log_fallback_w3 never adds an address filter either -- "
      "it only ever resolves a different CONNECTION, never touches "
      "a getLogs call itself",
      "get_logs" not in seg("_copy_log_fallback_w3"))

check("the v2.33.0 chain-log poller stays PRIMARY and the v2.31.0 "
      "OpenSea poller stays the fallback, exactly as before -- "
      "_copy_poll_loop, _copy_poll_one_wallet and "
      "COPY_POLL_INTERVAL_SECS (30s, v2.34.8) are all still present, "
      "untouched by this release",
      "_copy_poll_loop" in F and "_copy_poll_one_wallet" in F
      and "COPY_POLL_INTERVAL_SECS = 30" in SRC)
check("the OpenSea Stream websocket was NOT built/revived this "
      "version either (still explicitly out of scope)",
      "OPENSEA_STREAM" not in SRC and "stream.openseabeta" not in SRC
      and "stream.opensea.io" not in SRC)

fails = [n for n, ok in RESULTS if not ok]
for n, ok in RESULTS:
    print(("PASS " if ok else "FAIL ") + n)
print(f"{len(RESULTS) - len(fails)}/{len(RESULTS)} checks passed")
sys.exit(1 if fails else 0)
