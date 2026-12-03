"""v2.23.0 checks: the fully decoupled per-wallet retry cycle.

Covers three things:
1. _fast_retry_nonce_plan only fires the no-poll path when there is
   a receipt in hand confirming a revert for the pinned nonce, and
   defers to the slow/safe path in every other case.
2. _fast_wait_receipt polls at the fast, explicit cadence and
   returns the instant a receipt (success OR revert) appears.
3. _fire_wallet_cycle: the actual decoupling -- a wallet whose own
   revert lands fast retries immediately, without waiting on a
   sibling wallet whose own wait is still slow. Also: resim runs
   before every retry except attempt 0; the loop stops the moment
   _needs_retry says no; and it never exceeds 3 attempts.

Run: python tests/test_v2230.py   (or set MINTBOT_DIR)
"""
import ast
import asyncio
import os
import sys
import time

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
for n in ast.walk(TREE):
    if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
        F.setdefault(n.name, n)
RESULTS = []


def check(name, cond):
    RESULTS.append((name, bool(cond)))


def seg(name):
    return ast.get_source_segment(SRC, F[name])


def lift(ns, *names):
    exec("\n\n".join(seg(n) for n in names), ns)


# ---------------------------------------------------------------
# Part 1: _fast_retry_nonce_plan (pure, no fakes needed beyond dicts)
# ---------------------------------------------------------------
ns1 = {}
lift(ns1, "_fast_retry_nonce_plan")
fast_plan = ns1["_fast_retry_nonce_plan"]

check("no receipt yet -> defers to the slow path (returns None)",
      fast_plan({"pin_nonce": 5}) is None)

check("no pinned nonce at all -> defers (returns None), nothing to advance past",
      fast_plan({"receipt": {"status": 0}}) is None)

check("receipt shows the mint SUCCEEDED -> defers (returns None); should not be "
      "retrying, let alone fast-advancing, at all",
      fast_plan({"pin_nonce": 5, "receipt": {"status": 1}}) is None)

r = fast_plan({"pin_nonce": 5, "receipt": {"status": 0}})
check("receipt confirms a REVERT at the pinned nonce -> advances to pin+1 "
      "with no replace_fees (nothing to outbid)",
      r == (6, None))

# ---------------------------------------------------------------
# Part 2: _fast_wait_receipt polls at the fast cadence
# ---------------------------------------------------------------
ns2 = {"time": time, "TransactionNotFound": type("TransactionNotFound", (Exception,), {}),
       "RECEIPT_POLL_INTERVAL_SECS": 0.1}
lift(ns2, "_fast_wait_receipt")
fast_wait = ns2["_fast_wait_receipt"]

SLEEP_CALLS = []


class FakeW3Eth:
    def __init__(self, misses_before_hit):
        self.calls = 0
        self.misses_before_hit = misses_before_hit

    def get_transaction_receipt(self, tx_hash):
        self.calls += 1
        if self.calls <= self.misses_before_hit:
            raise ns2["TransactionNotFound"]()
        return {"status": 1, "hit_on_call": self.calls}


class FakeW3:
    def __init__(self, misses_before_hit):
        self.eth = FakeW3Eth(misses_before_hit)


def fake_sleep(secs):
    SLEEP_CALLS.append(secs)


real_sleep = ns2["time"].sleep
ns2["time"] = type("T", (), {"monotonic": staticmethod(time.monotonic),
                              "sleep": staticmethod(fake_sleep)})

w3a = FakeW3(misses_before_hit=3)
r = fast_wait(w3a, "0xabc", timeout=10)
check("returns the receipt the moment one appears, after polling past the misses",
      r is not None and r["status"] == 1)
check("polled at the explicit 0.1s cadence passed through, not some other interval",
      len(SLEEP_CALLS) == 3 and all(x == 0.1 for x in SLEEP_CALLS))

SLEEP_CALLS.clear()
w3b = FakeW3(misses_before_hit=10**9)  # never resolves


def fake_monotonic_sequence():
    t = [0.0]

    def f():
        t[0] += 0.1
        return t[0]
    return f


ns2["time"] = type("T", (), {"monotonic": staticmethod(fake_monotonic_sequence()),
                              "sleep": staticmethod(fake_sleep)})
r2 = fast_wait(w3b, "0xdef", timeout=0.5)
check("times out to None when no receipt ever appears, instead of hanging forever",
      r2 is None)

# ---------------------------------------------------------------
# Part 3: _fire_wallet_cycle -- the actual decoupling
# ---------------------------------------------------------------
EVENTS = []


def make_ns3():
    ns = {"asyncio": asyncio}

    def fake_needs_retry(st):
        return not (st.get("skip_reason") or st.get("minted") or st.get("stopped")) and (
            st.get("receipt") is None or st.get("receipt", {}).get("status") != 1)
    ns["_needs_retry"] = fake_needs_retry

    def fake_resim_wallet(w3, job, st):
        EVENTS.append((st["wi"], "resim", st.get("attempt")))

    def fake_send_wallet_attempt(w3, job, st, attempt):
        st["attempt"] = attempt
        EVENTS.append((st["wi"], "send", attempt, time.monotonic()))
        plan = st.get("_plan", {}).get(attempt, {})
        st["tx_hash"] = plan.get("tx_hash", f"0xhash{st['wi']}{attempt}")
        if plan.get("no_send"):
            st["tx_hash"] = None
        st["receipt"] = None

    def fake_wait_wallet_receipt(w3, st):
        attempt = st.get("attempt")
        plan = st.get("_plan", {}).get(attempt, {})
        delay = plan.get("wait_delay", 0)
        if delay:
            time.sleep(delay)
        EVENTS.append((st["wi"], "wait_done", attempt, time.monotonic()))
        status = plan.get("status", 0)
        st["receipt"] = {"status": status}
        if status == 1:
            st["minted"] = True

    saved = {"count": 0}

    def fake_sync_fire_record(job, states):
        saved["count"] += 1

    async def fake_save_jobs_async():
        return

    ns["_resim_wallet"] = fake_resim_wallet
    ns["_send_wallet_attempt"] = fake_send_wallet_attempt
    ns["_wait_wallet_receipt"] = fake_wait_wallet_receipt
    ns["_sync_fire_record"] = fake_sync_fire_record
    ns["_save_jobs_async"] = fake_save_jobs_async
    ns["time"] = time
    ns["_saved_counter"] = saved
    return ns


ns3 = make_ns3()
lift(ns3, "_fire_wallet_cycle")
cycle = ns3["_fire_wallet_cycle"]


async def run_decoupling_scenario():
    # Wallet 1: reverts on attempt 0 instantly, mints on attempt 1.
    # Wallet 2: its attempt-0 wait takes a long (simulated) time to
    # resolve. If the two cycles were still coupled (one gather
    # waiting on both before either could retry, as in the old
    # round design) wallet 1's attempt-1 send could only happen
    # AFTER wallet 2's slow wait finished. Decoupled, it should not.
    st1 = {"wi": 1, "_plan": {0: {"status": 0, "wait_delay": 0},
                               1: {"status": 1, "wait_delay": 0}}}
    st2 = {"wi": 2, "_plan": {0: {"status": 1, "wait_delay": 1.0}}}
    EVENTS.clear()
    t0 = time.monotonic()
    await asyncio.gather(cycle(None, {"id": 99}, st1, [st1, st2]),
                         cycle(None, {"id": 99}, st2, [st1, st2]))
    return t0


t0 = asyncio.run(run_decoupling_scenario())
w1_send1_t = next(e[3] for e in EVENTS if e[0] == 1 and e[1] == "send" and e[2] == 1)
w2_wait_done_t = next(e[3] for e in EVENTS if e[0] == 2 and e[1] == "wait_done" and e[2] == 0)
check("wallet 1's attempt-1 (retry) send happens BEFORE wallet 2's slow wait "
      "finishes -- the actual decoupling, not just 'both eventually complete'",
      w1_send1_t < w2_wait_done_t)
check("wallet 1 still only sent attempt 1 once (no duplicate retries once minted)",
      sum(1 for e in EVENTS if e[0] == 1 and e[1] == "send") == 2)
check("wallet 2 minted on its very first attempt and never needed a retry at all",
      sum(1 for e in EVENTS if e[0] == 2 and e[1] == "send") == 1)

# Resim-before-every-retry-except-attempt-0, and the 3-attempt cap.
EVENTS.clear()
ns3b = make_ns3()
lift(ns3b, "_fire_wallet_cycle")
cycle_b = ns3b["_fire_wallet_cycle"]
st3 = {"wi": 3, "_plan": {0: {"status": 0}, 1: {"status": 0}, 2: {"status": 0}}}
EVENTS.clear()
asyncio.run(cycle_b(None, {"id": 1}, st3, [st3]))
sends = [e for e in EVENTS if e[0] == 3 and e[1] == "send"]
resims = [e for e in EVENTS if e[0] == 3 and e[1] == "resim"]
check("never exceeds the 3-attempt budget (0, 1, 2) even when every attempt reverts",
      len(sends) == 3)
# resim fires before the retry send that follows it, so by the time
# it runs the attempt counter on st still holds the PREVIOUS send's
# attempt number -- check by send/resim interleaving order instead.
order = [e[1] for e in EVENTS if e[0] == 3 and e[1] in ("send", "resim")]
check("resim runs before attempts 1 and 2 (the retries) but NOT before attempt 0 "
      "(send, send, resim, send, resim -- no leading resim before the first send)",
      len(resims) == 2 and order == ["send", "resim", "send", "resim", "send"])

# A wallet that gets stopped mid-retry (e.g. the resim found it sold
# out) must not be sent into again.
EVENTS.clear()


def make_ns3_stop():
    ns = make_ns3()

    def stopping_resim(w3, job, st):
        EVENTS.append((st["wi"], "resim", st.get("attempt")))
        st["stopped"] = True
    ns["_resim_wallet"] = stopping_resim
    return ns


ns3c = make_ns3_stop()
lift(ns3c, "_fire_wallet_cycle")
cycle_c = ns3c["_fire_wallet_cycle"]
st4 = {"wi": 4, "_plan": {0: {"status": 0}, 1: {"status": 0}}}
EVENTS.clear()
asyncio.run(cycle_c(None, {"id": 1}, st4, [st4]))
sends4 = [e for e in EVENTS if e[0] == 4 and e[1] == "send"]
check("a wallet stopped by its own resim (e.g. sold out) is never sent into again",
      len(sends4) == 1)

# The fire-record save happens after every send, so a crash mid-fire
# loses at most one wallet's one unsent attempt.
ns3d = make_ns3()
lift(ns3d, "_fire_wallet_cycle")
cycle_d = ns3d["_fire_wallet_cycle"]
st5 = {"wi": 5, "_plan": {0: {"status": 0}, 1: {"status": 1}}}
asyncio.run(cycle_d(None, {"id": 1}, st5, [st5]))
check("the fire record is saved after every send this wallet made (2 sends -> 2 saves)",
      ns3d["_saved_counter"]["count"] == 2)

fails = [n for n, ok in RESULTS if not ok]
for n, ok in RESULTS:
    print(("PASS " if ok else "FAIL ") + n)
print(f"{len(RESULTS) - len(fails)}/{len(RESULTS)} checks passed")
sys.exit(1 if fails else 0)
