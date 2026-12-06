"""v2.29.0 checks: fire early if the stage opens early (fixed-time
jobs) + Base sequencer re-probe (Phase A) + the 8 cheap confirmed
fixes from the Fable 5.2 review of v2.26.0.

Part 1 -- fire-early poll (_poll_for_early_open, lifted):
  an early-open stage fires early (mock sim); it fires exactly
  once (the poll only reports -- it never signs/sends, and run_job
  has one fire phase shared by both paths); it does NOT fire early
  when the sim fails; a stage moved later does not trigger an
  early fire; a price-hike still parks an early fire (via
  _refresh_seadrop_call, the shared fire-phase guard); a job whose
  stage never opens fires at the typed time as today (poll returns
  False at the deadline, run_job's clock path intact).
Part 2 -- concurrent other-wallet sims (_other_wallets_any_open,
  lifted): first True wins, 400ms budget, slow sims miss a tick.
Part 3 -- the 8 fixes: .env from the script dir, OWNER_ID typo,
  cheap_revert_ok on Robinhood only, drops pagination, listing
  retry policy, busy-except log lines, Base comment, Base
  sequencer flag respected + fallback to read RPCs.
Part 4 -- version bump.

Run: python tests/test_v2290.py   (or set MINTBOT_DIR)
"""
import ast
import asyncio
import io
import os
import sys
import time
import urllib.error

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


import datetime as _dt

# ---------------------------------------------------------------
# Shared fakes for the poll tests
# ---------------------------------------------------------------

def make_poll_ns(sim_results, mode=None, re_read=None):
    """sim_results: {addr: [sim1, sim2, ...]} -- one value consumed
    per call to that address, in order. re_read: what
    _refresh_seadrop_deadline returns (None = drop removed)."""
    import datetime as dt
    ns = {
        "datetime": dt.datetime,
        "timezone": dt.timezone,
        "timedelta": dt.timedelta,
        "asyncio": asyncio,
        "CHAINS": {}, "FEED_URLS": {},
        "VERY_NEAR_OPEN_WINDOW_SECS": 5,
        "EARLY_FIRE_POLL_SECS": 0.01,  # 1s in prod; fast in tests
        "EARLY_FIRE_OTHER_TIMEOUT_SECS": 0.4,
    }
    calls = {"re_read": 0}

    def fake_sim(w3, addr, pw, job):
        vals = sim_results.get(addr, [])
        return vals.pop(0) if vals else False

    def fake_sim_multi(w3, chain_key, addr, pw, job):
        return fake_sim(w3, addr, pw, job)

    def fake_re_read(w3, job, deadline):
        calls["re_read"] += 1
        return re_read if re_read is not None else deadline

    ns["_mint_sim_ok"] = fake_sim
    ns["_mint_sim_ok_multi"] = fake_sim_multi
    ns["_refresh_seadrop_deadline"] = fake_re_read
    ns["_calls"] = calls
    lift(ns, "_other_wallets_any_open")
    lift(ns, "_poll_for_early_open")
    job = {"mode": mode} if mode else {}
    return ns, job


def poll_deadline(seconds=5):
    return _dt.datetime.now(_dt.timezone.utc) + _dt.timedelta(seconds=seconds)


# ---------------------------------------------------------------
# Part 1: _poll_for_early_open
# ---------------------------------------------------------------

# Early open: primary sim fails once, then passes on the 2nd tick.
ns, job = make_poll_ns({"0xA": [False, True]})
fired, secs = run(ns["_poll_for_early_open"](
    None, job, [("0xA", {})], poll_deadline(5)))
check("early-open stage: poll reports fired with seconds-early > 0",
      fired is True and secs > 4)
check("early-open stage: seconds-early is sane (deadline minus "
      "detection time, not a wild number)",
      0 < secs <= 5)

# Second wallet passes while the first never does.
ns, job = make_poll_ns({"0xA": [False] * 50, "0xB": [False, True]})
fired, secs = run(ns["_poll_for_early_open"](
    None, job, [("0xA", {}), ("0xB", {})], poll_deadline(5)))
check("second wallet's sim passing fires the poll too (every "
      "picked wallet is checked, not only the first)",
      fired is True and secs > 0)

# Sim never passes: no early fire, returns False AT the deadline.
ns, job = make_poll_ns({"0xA": [False] * 100})
t0 = time.monotonic()
fired, secs = run(ns["_poll_for_early_open"](
    None, job, [("0xA", {})], poll_deadline(0.3)))
elapsed = time.monotonic() - t0
check("sim never passes: poll returns (False, 0.0) -- no early fire",
      fired is False and secs == 0.0)
check("sim never passes: poll waits until the typed deadline "
      "instead of returning early or running past it",
      0.25 <= elapsed < 1.5)

# Stage moved later: sim stays False, re-read runs on schedule,
# the typed deadline is NOT moved (poll still ends at it).
ns, job = make_poll_ns({"0xA": [False] * 200}, mode="seadrop")
t0 = time.monotonic()
fired, secs = run(ns["_poll_for_early_open"](
    None, job, [("0xA", {})], poll_deadline(0.4)))
elapsed = time.monotonic() - t0
check("stage moved later (sim still failing): no early fire",
      fired is False and secs == 0.0)
check("stage moved later: the SeaDrop re-read ran on schedule "
      "(every 15 ticks) instead of never being consulted",
      ns["_calls"]["re_read"] >= 1)
check("stage moved later: the poll still ends at the typed "
      "deadline -- a re-read never moves the fire time",
      elapsed < 1.5)

# Drop removed on-chain mid-poll: re-read returns None -> stop,
# no early fire.
ns, job = make_poll_ns({"0xA": [False] * 200}, mode="seadrop",
                       re_read=None)
# re_read=None means "use deadline" in make_poll_ns; force the
# removed-drop case explicitly:
ns["_refresh_seadrop_deadline"] = lambda w3, j, d: None
t0 = time.monotonic()
fired, secs = run(ns["_poll_for_early_open"](
    None, job, [("0xA", {})], poll_deadline(5)))
elapsed = time.monotonic() - t0
check("drop removed on-chain mid-poll: poll stops with no early "
      "fire instead of polling to the deadline",
      fired is False and secs == 0.0 and elapsed < 2)

# RPC stays unreachable (sim None): give up after 5 straight, do
# not hang to the deadline and never report an open.
ns, job = make_poll_ns({"0xA": [None] * 50})
t0 = time.monotonic()
fired, secs = run(ns["_poll_for_early_open"](
    None, job, [("0xA", {})], poll_deadline(5)))
elapsed = time.monotonic() - t0
check("RPC unreachable (sim None 5x): poll gives up with no early "
      "fire instead of hanging to the deadline",
      fired is False and secs == 0.0 and elapsed < 2)

# Exactly-once, structurally: the poll only REPORTS. It contains
# no fire/send/sign/broadcast/presign call at all, so the early
# path and the clock path physically cannot both fire -- the one
# fire lives in run_job's shared fire phase.
poll_src = seg("_poll_for_early_open")
check("the poll function contains no fire/send/sign/broadcast "
      "call -- it only reports, so early + clock cannot both fire",
      "_fire_wallet_cycle" not in poll_src
      and "broadcast" not in poll_src
      and "presign" not in poll_src.lower()
      and ".sign_" not in poll_src)

# run_job wiring: one poll task, event-aware sleeps, one shared
# fire phase, early-fire line in the result.
run_src = seg("run_job")
check("run_job starts exactly one fire-early poll task",
      run_src.count("create_task(_early_poll_runner())") == 1)
check("run_job's staged sleeps wake on the early-fire event",
      "_sleep_staged(" in run_src)
check("run_job's final sleeps return at once on the early-fire "
      "event instead of sleeping to the typed time",
      "stop_event=_early_event" in run_src)
check("run_job records the early fire on the job for the result "
      "message",
      'job["fired_early_secs"]' in run_src)
check("run_job's clock path is intact: a job whose stage never "
      "opens still sleeps to the typed start and fires there",
      "_sleep_until(start_utc, clock_offset" in run_src)
check("the result message carries the one early-fire line",
      "Fired {int(job['fired_early_secs'])}s early" in SRC)
check("wait-open jobs do not get a second poll (they already poll)",
      "if not job.get(\"wait_open\") and remaining > 0:" in run_src)

# Price-hike still parks an early fire: the guard lives in the
# shared fire phase (_refresh_seadrop_call leaves the calldata
# alone when the fresh price is above the armed price, so the sim
# fails and nothing fires). An early fire goes through that same
# phase, so it parks the same way.
ns_price = {"SEADROP_ADDRESS": "0xSEADROP"}


def fake_drop_risen(w3, contract):
    return {"fee_recipients": ["0xF"], "price": 5}


def fake_drop_same(w3, contract):
    return {"fee_recipients": ["0xF"], "price": 0}


ns_price["_seadrop_drop"] = fake_drop_risen
ns_price["_seadrop_public_data"] = lambda c, f, a, q: "0xNEW"
lift(ns_price, "_refresh_seadrop_call")
job_risen = {"contract": "0xC", "qty": 1, "price_wei": 0,
             "per_wallet": {"0xA": {"mint_data": "0xOLD",
                                    "mint_to": "0xOLD",
                                    "price_wei": "0"}}}
ns_price["_refresh_seadrop_call"](None, job_risen)
check("price-hike park: when the fresh on-chain price is above "
      "the armed price, the stored calldata is left alone (the "
      "fire-phase sim then fails and nothing fires) -- an early "
      "fire parks exactly like a typed-time fire",
      job_risen["per_wallet"]["0xA"]["mint_data"] == "0xOLD"
      and job_risen["per_wallet"]["0xA"]["price_wei"] == "0")
ns_price["_seadrop_drop"] = fake_drop_same
job_same = {"contract": "0xC", "qty": 1, "price_wei": 0,
            "per_wallet": {"0xA": {"mint_data": "0xOLD",
                                   "mint_to": "0xOLD",
                                   "price_wei": "0"}}}
ns_price["_refresh_seadrop_call"](None, job_same)
check("price-hike park (control): when the price did NOT rise, "
      "the calldata IS rebuilt from the fresh drop as before",
      job_same["per_wallet"]["0xA"]["mint_data"] == "0xNEW")

# ---------------------------------------------------------------
# Part 2: _other_wallets_any_open -- concurrent, 400ms budget
# ---------------------------------------------------------------
ns_c = {"asyncio": asyncio, "EARLY_FIRE_OTHER_TIMEOUT_SECS": 0.4}
CALLS_C = []


def sim_slow_true(w3, addr, pw, job):
    CALLS_C.append(addr)
    time.sleep(0.3)
    return True


def sim_slow_false(w3, addr, pw, job):
    CALLS_C.append(addr)
    time.sleep(0.3)
    return False


ns_c["_mint_sim_ok"] = sim_slow_true
lift(ns_c, "_other_wallets_any_open")
CALLS_C.clear()
t0 = time.monotonic()
res = run(ns_c["_other_wallets_any_open"](
    None, [("0xA", {}), ("0xB", {})], {}))
elapsed = time.monotonic() - t0
check("concurrent other-wallet sims: first True wins",
      res is True)
check("concurrent other-wallet sims: two 0.3s sims finish in "
      "~0.3s, not ~0.6s (sequential would take twice as long)",
      elapsed < 0.5 and sorted(CALLS_C) == ["0xA", "0xB"])

# A slow wallet (2s) must not hold the loop: 400ms budget, then
# False for this tick (retried next tick).
ns_d = {"asyncio": asyncio, "EARLY_FIRE_OTHER_TIMEOUT_SECS": 0.4}


def sim_very_slow(w3, addr, pw, job):
    # 0.6s: still over the 400ms budget, but short enough that the
    # worker thread is done before the test process exits (a 2s
    # sleep left a live thread racing teardown and flaked once
    # with "Invalid file descriptor: -1" in a back-to-back run).
    time.sleep(0.6)
    return True


def sim_fast_false(w3, addr, pw, job):
    return False


ns_d["_mint_sim_ok"] = lambda w3, a, p, j: (
    sim_very_slow(w3, a, p, j) if a == "0xSLOW"
    else sim_fast_false(w3, a, p, j))
lift(ns_d, "_other_wallets_any_open")
t0 = time.monotonic()
res = run(ns_d["_other_wallets_any_open"](
    None, [("0xSLOW", {}), ("0xFAST", {})], {}))
elapsed = time.monotonic() - t0
check("a slow other-wallet sim misses the tick instead of holding "
      "the hot loop: 400ms budget, returns False promptly",
      res is False and elapsed < 1.0)
# Let the cancelled worker thread finish before the process moves
# on: a live thread at teardown flaked once in a back-to-back run.
time.sleep(0.8)

ns_e = {"asyncio": asyncio, "EARLY_FIRE_OTHER_TIMEOUT_SECS": 0.4}
ns_e["_mint_sim_ok"] = lambda *a: (_ for _ in ()).throw(
    AssertionError("must not be called"))
lift(ns_e, "_other_wallets_any_open")
check("no other wallets: False with no sim calls at all",
      run(ns_e["_other_wallets_any_open"](None, [], {})) is False)

# _wait_for_open uses the concurrent helper now, not the sequential loop.
wait_src = seg("_wait_for_open")
check("_wait_for_open now checks other wallets via the concurrent "
      "helper instead of the old sequential loop",
      "_other_wallets_any_open(w3, other_wallets_pw, job)" in wait_src
      and "Sequential, not concurrent" not in wait_src)

# _sleep_until honours the stop event.
ns_s = {"asyncio": asyncio, "SPIN_WAIT_SECS": 0.1,
        "SPIN_WAIT_STEP_SECS": 0.005,
        "_chain_now": lambda off=0.0: _dt.datetime.now(_dt.timezone.utc)}
lift(ns_s, "_sleep_until")


async def _sleep_until_early_case():
    ev = asyncio.Event()
    ev.set()
    t0 = time.monotonic()
    await ns_s["_sleep_until"](
        _dt.datetime.now(_dt.timezone.utc) + _dt.timedelta(seconds=60),
        0.0, stop_event=ev)
    return time.monotonic() - t0


check("_sleep_until returns at once when the stop event is set, "
      "even with 60s left on the clock",
      run(_sleep_until_early_case()) < 0.5)

# ---------------------------------------------------------------
# Part 3: the 8 cheap fixes
# ---------------------------------------------------------------

# Fix 1: .env resolves from the script directory, like jobs.json.
check(".env is loaded from the script's own directory, not the "
      "working directory",
      "load_env(_ENV_PATH)" in SRC
      and "_ENV_PATH = os.path.join(_SCRIPT_DIR, \".env\")" in SRC)

# Fix 2: OWNER_ID typo -> treated as missing, not a raw ValueError.
check("an unparseable OWNER_ID is caught and treated as missing "
      "(0) instead of raising a raw ValueError before the "
      "friendly missing-keys block",
      "except (TypeError, ValueError):\n    OWNER_ID = 0" in SRC)

# Fix 3: cheap_revert_ok on Robinhood only.
chains_src = open(os.path.join(os.path.dirname(BOT), "chains.py")).read()
chains_ns = {}
exec(chains_src, chains_ns)
CHAINS = chains_ns["CHAINS"]
check("cheap_revert_ok is enabled on Robinhood",
      CHAINS["robinhood"].get("cheap_revert_ok") is True)
check("cheap_revert_ok is NOT set on any other chain",
      all(not c.get("cheap_revert_ok")
          for k, c in CHAINS.items() if k != "robinhood"))
check("the chains.py header comment now says which chains have "
      "cheap_revert_ok (Robinhood only)",
      "Robinhood ONLY" in chains_src or "Robinhood only" in chains_src)

# Fix 4: drops pagination follows `next`, truncates loudly.
ns_o = {"OPENSEA_API_BASE": "https://api.opensea.io/api/v2"}


def fake_drops_pages(method, path, body=None, timeout=30):
    if "cursor=abc" in path:
        return 200, {"drops": [
            {"contract_address": "0xTARGET",
             "collection_slug": "target-drop"}]}, ""
    if path == "/drops?limit=100":
        return 200, {"drops": [
            {"contract_address": "0xOTHER",
             "collection_slug": "other"}],
            "next": "/drops?limit=100&cursor=abc"}, ""
    return 200, {"drops": []}, ""


ns_o["_opensea_request"] = fake_drops_pages
lift(ns_o, "opensea_find_slug_by_contract")
check("drops lookup follows `next` past page 1 instead of "
      "silently returning None past 100 drops",
      ns_o["opensea_find_slug_by_contract"]("0xTARGET") == "target-drop")
check("drops lookup still returns None when the contract is "
      "nowhere in the list",
      ns_o["opensea_find_slug_by_contract"]("0xNOPE") is None)


def fake_drops_full_url(method, path, body=None, timeout=30):
    if path == "/drops?limit=100":
        return 200, {"drops": [], "next":
                     "https://api.opensea.io/api/v2/drops?cursor=zz"}, ""
    if "cursor=zz" in path:
        return 200, {"drops": [
            {"contract_address": "0xTARGET2",
             "collection_slug": "target2"}]}, ""
    return 200, {"drops": []}, ""


ns_o["_opensea_request"] = fake_drops_full_url
lift(ns_o, "opensea_find_slug_by_contract")
check("drops lookup also follows a full-URL `next` value",
      ns_o["opensea_find_slug_by_contract"]("0xTARGET2") == "target2")


def fake_drops_weird_next(method, path, body=None, timeout=30):
    return 200, {"drops": [], "next": 12345}, ""


ns_o["_opensea_request"] = fake_drops_weird_next
lift(ns_o, "opensea_find_slug_by_contract")
buf = io.StringIO()
import contextlib
with contextlib.redirect_stdout(buf):
    res_weird = ns_o["opensea_find_slug_by_contract"]("0xNOPE")
check("an unrecognised `next` value truncates LOUDLY (log line) "
      "instead of silently claiming the contract is not listed",
      res_weird is None and "truncated" in buf.getvalue())

# Fix 5: listing retries only on 429 / 5xx / transport.
ns_l = {"OPENSEA_API_KEY": "key", "MINTBOT_USER_AGENT": "MintBot/2.29.0",
        "SEAPORT_1_6_ADDRESS": "0xSEAPORT",
        "_redact_urls_in_text": lambda s: s,
        "json": __import__("json"),
        "time": type("T", (), {"sleep": staticmethod(lambda s: None)})()}
import types as _types


class FakeResp:
    def __init__(self, payload):
        self._payload = payload
        self.status = 200

    def read(self):
        return self._payload

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def make_urllib(script):
    """script: list of ('ok', payload-dict) or ('http', code) or
    ('err',) -- one entry consumed per urlopen call."""
    calls = {"n": 0}
    fake_req = _types.SimpleNamespace(
        Request=lambda url, data=None, method=None, headers=None: None)

    def fake_urlopen(req, timeout=None):
        calls["n"] += 1
        kind = script.pop(0)
        if kind[0] == "ok":
            import json as _j
            return FakeResp(_j.dumps(kind[1]).encode())
        if kind[0] == "http":
            raise urllib.error.HTTPError(
                "http://x", kind[1], "err", {}, io.BytesIO(b"bad"))
        raise ConnectionError("dropped")

    fake_err = _types.SimpleNamespace(HTTPError=urllib.error.HTTPError)
    return _types.SimpleNamespace(request=fake_req, error=fake_err,
                                  ), calls, fake_urlopen


def run_listing(script):
    ns = dict(ns_l)
    urllib_fake, calls, fake_urlopen = make_urllib(list(script))
    ns["urllib"] = urllib_fake
    # urlopen is reached as urllib.request.urlopen
    urllib_fake.request.urlopen = fake_urlopen
    lift(ns, "_opensea_post_listing")
    order = {"offer": [{"token": "0xC", "identifierOrCriteria": "7"}],
             "consideration": [{"a": 1}]}
    return ns["_opensea_post_listing"]("base", order, "0xsig"), calls["n"]


res, n = run_listing([("http", 400)])
check("listing POST: a final 400 is NOT retried (one call only)",
      res[0] is None and n == 1)
res, n = run_listing([("http", 401)])
check("listing POST: a final 401 is NOT retried (one call only)",
      res[0] is None and n == 1)
res, n = run_listing([("http", 422)])
check("listing POST: a final 422 is NOT retried (one call only)",
      res[0] is None and n == 1)
res, n = run_listing([("http", 429), ("ok", {"order_hash": "0xH"})])
check("listing POST: a 429 IS retried and then succeeds",
      res[0] == "0xH" and n == 2)
res, n = run_listing([("http", 500), ("http", 500),
                           ("ok", {"order_hash": "0xH"})])
check("listing POST: 5xx errors ARE retried (up to 3 attempts)",
      res[0] == "0xH" and n == 3)
res, n = run_listing([("err",), ("ok", {"order_hash": "0xH"})])
check("listing POST: a transport error IS retried",
      res[0] == "0xH" and n == 2)
check("listing POST docstring records that re-posting the same "
      "signed order after a timeout is harmless (same order hash)",
      "same order hash" in seg("_opensea_post_listing"))

# Fix 6: busy-except paths log one line (still fail closed).
ns_b = {"_redact_urls_in_text": lambda s: s}


class RaisingJobs(dict):
    def values(self):
        raise RuntimeError("jobs store exploded")


class RaisingGet(dict):
    def get(self, *a, **k):
        raise RuntimeError("job unreadable")


lift(ns_b, "_parse_start_utc", "_busy_conflict", "_busy_job_for",
     "_wallet_busy_elsewhere")
ns_b["jobs"] = RaisingJobs()
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    r1 = ns_b["_busy_conflict"](RaisingGet(), {}, "0xA")
    r2 = ns_b["_busy_job_for"]({}, "0xA")
    r3 = ns_b["_wallet_busy_elsewhere"]({}, "0xA")
check("busy checks still fail closed on an exception "
      "(conflict True, no blocker named, busy True)",
      r1 is True and r2 is None and r3 is True)
check("busy except paths now print a log line instead of failing "
      "silently",
      buf.getvalue().count("[busy]") == 3)

# Fix 7: stale Base comment fixed.
check("chains.py no longer says 'Base has 3 working'",
      "Base has 3 working" not in chains_src)
check("chains.py now says Base has 2 working (true since v2.21.6)",
      "Base has 2 working" in chains_src)

# ---------------------------------------------------------------
# Part 3b: Base sequencer -- flag respected, fallback to reads
# ---------------------------------------------------------------
ns_send = {"CHAINS": CHAINS}
lift(ns_send, "_send_only_rpcs")
check("Base sequencer is NOT in the send list while disabled",
      ns_send["_send_only_rpcs"]("base") == [])
check("Robinhood sequencer IS in the send list while enabled",
      ns_send["_send_only_rpcs"]("robinhood")
      == ["https://sequencer.mainnet.chain.robinhood.com"])
check("Base read RPCs are unchanged (sequencer is send-only, "
      "reads stay on the existing RPCs)",
      CHAINS["base"]["rpcs"] == ["https://mainnet.base.org",
                                 "https://base.publicnode.com"])
check("Base sequencer stays DISABLED until the Phase B send test "
      "(no blind enable)",
      CHAINS["base"]["send_only_enabled"] is False)
check("the Base entry documents the Phase A re-probe procedure "
      "and the Phase B block",
      "base_sequencer_probe.py" in chains_src
      and "Do NOT enable blindly" in chains_src)

# ---------------------------------------------------------------
# Part 4: version bump
# ---------------------------------------------------------------
check("User-Agent is MintBot/2.29.0",
      'MINTBOT_USER_AGENT = "MintBot/2.29.0"' in SRC)
ns_v = {"MINTBOT_USER_AGENT": "MintBot/2.29.0"}
lift(ns_v, "_version")
check("_version() reports 2.29.0",
      ns_v["_version"]() == "2.29.0")
check("the header names v2.29.0",
      "MintBot v2.29.0" in SRC)
check("fire-early window is T-60s as specified",
      "EARLY_FIRE_LEAD_SECS = 60" in SRC)
check("fire-early poll cadence is 1s as specified",
      "EARLY_FIRE_POLL_SECS = 1.0" in SRC)

fails = [n for n, ok in RESULTS if not ok]
for n, ok in RESULTS:
    print(("PASS " if ok else "FAIL ") + n)
print(f"{len(RESULTS) - len(fails)}/{len(RESULTS)} checks passed")
sys.exit(1 if fails else 0)
