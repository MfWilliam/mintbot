"""v2.26.0 checks: the small confirmed-bug batch from Malfoid's
original big review (never built until now):
1. private_key/PRIVATE_KEY dangerous fallback removed from
   build_and_send and send_nft -- both now require an explicit
   private_key and raise ValueError instead of silently falling
   back to the primary wallet's key.
2. _mint_sim_ok returns None (unknown), not False (confirmed
   revert), when there is no mint_data to simulate at all.
3. _presign_cap_ok's redundant None pre-checks removed from its
   three call sites -- which also closes a real fail-open gap: a
   None base_fee_wei (the "sequential" fee-read fallback, which
   never learns the base fee) used to skip the 3x-base safety
   check entirely instead of refusing.
4. _wait_for_open now simulates every picked wallet each tick, not
   only the first, so a job's wait no longer times out as "never
   opened" just because wallet 1 specifically can't ever pass
   (already at its limit, underfunded) while another wallet could.

Run: python tests/test_v2260.py   (or set MINTBOT_DIR)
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
# Part 1: private_key/PRIVATE_KEY fallback removed
# ---------------------------------------------------------------
class FakeAcct:
    address = "0xACCT"

    def sign_transaction(self, tx):
        raise AssertionError("should never reach signing with no private_key")


class FakeEth:
    account = type("A", (), {"from_key": staticmethod(lambda k: FakeAcct())})()


class FakeW3:
    eth = FakeEth()


ns1 = {"PRIVATE_KEY": "0xDANGEROUS_PRIMARY_KEY"}
lift(ns1, "_mint_tx_dict", "_fee_fields", "_fees_from_history",
     "_wallet_snapshot_batch", "_fee_cap_ok", "FeeCapExceeded",
     "_broadcast_raw_tx", "_wait_receipt")
ns1["Web3"] = type("W", (), {
    "to_checksum_address": staticmethod(lambda a: a),
    "to_wei": staticmethod(lambda v, u: int(float(v) * 1e9)),
    "keccak": staticmethod(lambda b: b"\x00" * 32),
})
lift(ns1, "build_and_send")
try:
    ns1["build_and_send"](FakeW3(), "base", "0xC", 1, 0, "0xsel")
    check("build_and_send with no private_key raises instead of "
          "silently using the primary wallet's PRIVATE_KEY", False)
except ValueError as e:
    check("build_and_send with no private_key raises instead of "
          "silently using the primary wallet's PRIVATE_KEY",
          "private_key" in str(e))
except Exception:
    check("build_and_send with no private_key raises instead of "
          "silently using the primary wallet's PRIVATE_KEY", False)

ns2 = {"PRIVATE_KEY": "0xDANGEROUS_PRIMARY_KEY", "CHAINS": {"base": {"chain_id": 8453}}}
ns2["Web3"] = ns1["Web3"]
lift(ns2, "_fee_fields", "_fees_from_history")
lift(ns2, "send_nft")
try:
    ns2["send_nft"](FakeW3(), "base", "0xC", 1, "0xTO")
    check("send_nft with no private_key raises instead of silently "
          "using the primary wallet's PRIVATE_KEY", False)
except ValueError as e:
    check("send_nft with no private_key raises instead of silently "
          "using the primary wallet's PRIVATE_KEY",
          "private_key" in str(e))
except Exception:
    check("send_nft with no private_key raises instead of silently "
          "using the primary wallet's PRIVATE_KEY", False)

# ---------------------------------------------------------------
# Part 2: _mint_sim_ok no-mint_data -> None, not False
# ---------------------------------------------------------------
ns3 = {}


def fake_simulate(w3, wallet, mint_to, mint_data, price_wei):
    return False  # would only be reached if mint_data existed


ns3["_simulate"] = fake_simulate
lift(ns3, "_mint_sim_ok")
sim_ok = ns3["_mint_sim_ok"]

check("no mint_data anywhere (pw and job both empty) -> None, not "
      "False -- 'nothing to check' is not the same signal as "
      "'checked and it reverts'",
      sim_ok(None, "0xW", {}, {}) is None)
check("mint_data present on the job (even if pw's own is empty) -> "
      "still simulates normally",
      sim_ok(None, "0xW", {}, {"mint_data": "0xabcd"}) is False)

# _resim_wallet: with the fixed _mint_sim_ok, a wallet with no
# mint_data (refresh failed to produce one) is NOT marked stopped --
# it keeps retrying instead of being permanently given up on.
ns4 = {"_needs_retry": lambda st: not st.get("stopped") and not st.get("minted"),
       "_late_receipt_check": lambda w3, st: None,
       "_refresh_seadrop_call": lambda w3, job: (_ for _ in ()).throw(Exception("no refresh")),
       "_mint_sim_ok": sim_ok}
lift(ns4, "_resim_wallet")
st_no_data = {"pw": {}, "addr": "0xW", "last_error": ""}
ns4["_resim_wallet"](None, {}, st_no_data)
check("_resim_wallet: a wallet with genuinely no mint_data to check "
      "is NOT stopped (the old bug: _mint_sim_ok's False for "
      "'nothing to check' looked identical to a real on-chain "
      "revert, so this wallet would have been permanently given "
      "up on over a data gap, not a fact)",
      not st_no_data.get("stopped"))

st_with_data = {"pw": {"mint_data": "0xabcd"}, "addr": "0xW", "last_error": ""}
ns4b = dict(ns4)
ns4b["_mint_sim_ok"] = lambda w3, addr, pw, job: False  # confirmed revert
lift(ns4b, "_resim_wallet")
ns4b["_resim_wallet"](None, {}, st_with_data)
check("_resim_wallet: a wallet with real mint_data that genuinely "
      "reverts IS still stopped as before -- the fix only changes "
      "the no-data case, not a real confirmed revert",
      st_with_data.get("stopped") is True)

# ---------------------------------------------------------------
# Part 3: _presign_cap_ok's own None-safety is unchanged; the
# removed guards were redundant AND hid a fail-open gap for a None
# base_fee_wei at the call sites (confirmed via the source itself).
# ---------------------------------------------------------------
ns5 = {}
lift(ns5, "_presign_cap_ok")
cap_ok = ns5["_presign_cap_ok"]
check("_presign_cap_ok(None, anything) is still safely False",
      cap_ok(None, 100) is False)
check("_presign_cap_ok(anything, None) is still safely False",
      cap_ok(100, None) is False)
check("_presign_cap_ok(cap, base) still says True for a healthy "
      "3x+ cap",
      cap_ok(300, 100) is True)

for fname in ("_early_fee_refusal", "_presign_public_wallets", "_live_send_prep"):
    src = seg(fname)
    check(f"{fname} no longer pre-guards _presign_cap_ok's call with "
          f"its own 'is not None' check (closes the fail-open gap "
          f"for the sequential fee-read path, which never learns "
          f"the base fee)",
          "is not None and not _presign_cap_ok" not in src
          and "is not None\n                and not _presign_cap_ok" not in src)

# ---------------------------------------------------------------
# Part 4: _wait_for_open simulates every picked wallet, not just
# the first.
# ---------------------------------------------------------------
CALL_LOG = []


def make_wait_ns(sim_results):
    """sim_results: {addr: [sim1, sim2, ...]} -- one value consumed
    per call to that address, in order."""
    ns = {
        "datetime": __import__("datetime").datetime,
        "timezone": __import__("datetime").timezone,
        "timedelta": __import__("datetime").timedelta,
        "asyncio": asyncio,
        "CHAINS": {}, "FEED_URLS": {},
        "VERY_NEAR_OPEN_WINDOW_SECS": 5,
        # (v2.29.0) _wait_for_open now checks other wallets via the
        # concurrent _other_wallets_any_open helper: lift the real
        # one so this file tests the real call path.
        "EARLY_FIRE_OTHER_TIMEOUT_SECS": 0.4,
    }

    def fake_mint_sim_ok(w3, addr, pw, job):
        CALL_LOG.append(addr)
        vals = sim_results.get(addr, [])
        return vals.pop(0) if vals else False

    def fake_mint_sim_ok_multi(w3, chain_key, addr, pw, job):
        return fake_mint_sim_ok(w3, addr, pw, job)

    async def fake_sleep_or_wake(secs):
        return

    def fake_poll_interval_secs(remaining, has_feed):
        return 0.01

    ns["_mint_sim_ok"] = fake_mint_sim_ok
    ns["_mint_sim_ok_multi"] = fake_mint_sim_ok_multi
    ns["_sleep_or_wake"] = fake_sleep_or_wake
    ns["_poll_interval_secs"] = fake_poll_interval_secs
    ns["_refresh_rpc"] = lambda chain_key: None
    ns["_realign_seadrop_wait"] = lambda *a, **k: None
    lift(ns, "_other_wallets_any_open")
    return ns


ns6 = make_wait_ns({"0xA": [False, False], "0xB": [True]})
lift(ns6, "_wait_for_open")
CALL_LOG.clear()
import datetime as _dt
deadline = _dt.datetime.now(_dt.timezone.utc) + _dt.timedelta(seconds=5)
result = run(ns6["_wait_for_open"](
    None, {}, [("0xA", {}), ("0xB", {})], deadline, chain_key=None))
check("wallet A can never pass (already at its limit) but wallet B "
      "can -- _wait_for_open now returns True because it checks "
      "every picked wallet each tick, not only the first (the old "
      "bug: a job like this reported 'never opened' for the whole "
      "job every time, timing out at the deadline)",
      result is True)
check("wallet B (the second, not the first) was actually checked "
      "-- confirms the extra wallets are really simulated, not "
      "just accepted on faith",
      "0xB" in CALL_LOG)

# A job where EVERY wallet fails must still correctly time out
# (the fix adds opportunities to succeed, it must never invent a
# false positive).
ns7 = make_wait_ns({"0xA": [False] * 50, "0xB": [False] * 50})
lift(ns7, "_wait_for_open")
deadline_short = _dt.datetime.now(_dt.timezone.utc) + _dt.timedelta(seconds=0.05)
result2 = run(ns7["_wait_for_open"](
    None, {}, [("0xA", {}), ("0xB", {})], deadline_short, chain_key=None))
check("when every picked wallet's sim fails, the wait still times "
      "out False as before -- the fix never invents a false "
      "'opened' when nothing actually passed",
      result2 is False)

# A single-wallet job (the overwhelmingly common case) must behave
# exactly as before: wallets_pw with one entry, no extra calls.
ns8 = make_wait_ns({"0xOnly": [True]})
lift(ns8, "_wait_for_open")
CALL_LOG.clear()
deadline3 = _dt.datetime.now(_dt.timezone.utc) + _dt.timedelta(seconds=5)
result3 = run(ns8["_wait_for_open"](
    None, {}, [("0xOnly", {})], deadline3, chain_key=None))
check("a single-wallet job (wallets_pw with exactly one entry) "
      "still works exactly as before -- no behavior change for "
      "the overwhelmingly common case",
      result3 is True and CALL_LOG == ["0xOnly"])

fails = [n for n, ok in RESULTS if not ok]
for n, ok in RESULTS:
    print(("PASS " if ok else "FAIL ") + n)
print(f"{len(RESULTS) - len(fails)}/{len(RESULTS)} checks passed")
sys.exit(1 if fails else 0)
