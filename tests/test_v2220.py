"""v2.22.0 checks: the winrate tracker.
- a win = a job that minted (status "done"); an attempt = a job
  that fired at least one send; a cancelled job counts as neither.
- the stats survive a simulated fresh start: load_winrate_stats
  reads the local file back, or (when that is missing) the durable
  store's copy.
- _record_winrate_for_job is idempotent (a job counted once is
  never counted again) and per-wallet breakdown only counts wallets
  that actually sent.
Run: python tests/test_v2220.py   (or set MINTBOT_DIR)."""
import ast
import json
import os
import sys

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


import tempfile
import threading

TMPDIR = tempfile.mkdtemp()
STATS_FILE = os.path.join(TMPDIR, "stats.json")


def fake_atomic_write_json(path, obj, keep_backup=False, private=False, text=None):
    with open(path, "w") as f:
        json.dump(obj, f)


ns = {"threading": threading, "json": json, "os": os,
      "STATS_FILE": STATS_FILE, "_atomic_write_json": fake_atomic_write_json,
      "_github_configured": lambda: False,
      "_github_get_stats": lambda: None,
      "_sync_winrate_durable_background": lambda: None,
      "CHAINS": {"robinhood": {"name": "Robinhood Chain"}}}
lift(ns, "_winrate_default", "_job_wallet_summary", "_job_is_attempt",
     "_record_winrate_for_job", "_backfill_winrate_from_jobs",
     "_winrate_pct", "_winrate_text", "save_winrate_stats_local",
     "load_winrate_stats")
ns["_winrate_stats"] = ns["_winrate_default"]()
ns["_WINRATE_LOCK"] = threading.Lock()

jws = ns["_job_wallet_summary"]
jia = ns["_job_is_attempt"]
record = ns["_record_winrate_for_job"]


def reset():
    ns["_winrate_stats"] = ns["_winrate_default"]()


# ---------------------------------------------------------------- win / attempt / cancel definitions
job_win = {"id": 1, "chain": "robinhood", "status": "done",
          "_wallet_summary": [{"wi": 1, "minted": True, "tx_hash": "0xabc", "skip_reason": None}]}
job_fired_not_minted = {"id": 2, "chain": "robinhood", "status": "failed",
                        "_wallet_summary": [{"wi": 1, "minted": False, "tx_hash": "0xdef", "skip_reason": None}]}
job_cancelled = {"id": 3, "chain": "robinhood", "status": "cancelled"}
job_never_fired = {"id": 4, "chain": "robinhood", "status": "failed",
                   "_wallet_summary": [{"wi": 1, "minted": False, "tx_hash": None, "skip_reason": None}]}

reset()
record(job_win)
record(job_fired_not_minted)
check("a win counts as 1 win and 1 attempt; a fired-but-failed job counts as 1 attempt, not a win "
      "(both recorded together: overall shows 1/2)",
      ns["_winrate_stats"]["overall"] == {"wins": 1, "attempts": 2})

reset()
check("a never-fired failure (no sends, e.g. a wait-for-open timeout) is NOT an attempt",
      jia(job_never_fired) is False)
record(job_never_fired)
check("recording a never-fired job leaves overall at 0/0 but still marks it counted "
      "(so a later backfill pass does not keep re-checking it)",
      ns["_winrate_stats"]["overall"] == {"wins": 0, "attempts": 0}
      and job_never_fired["id"] in ns["_winrate_stats"]["counted_jobs"])

# "a cancelled job counts as neither" -- _mark_finished (the real call site)
# never calls _record_winrate_for_job for status "cancelled" at all; verified
# directly against the real source rather than by calling record() on a
# cancelled job here (which would behave like job_never_fired, since this
# function itself does not special-case status -- the exclusion lives in
# _mark_finished's own gate).
mf_src = seg("_mark_finished")
check("_mark_finished only calls _record_winrate_for_job for status done/failed, "
      "never for cancelled",
      '_record_winrate_for_job(job)' in mf_src
      and 'if status in ("done", "failed"):' in mf_src)

# ---------------------------------------------------------------- idempotency
reset()
record(job_win)
first_snapshot = json.loads(json.dumps(ns["_winrate_stats"]))
record(job_win)  # same job id again
check("recording the same job id twice does not double-count it",
      ns["_winrate_stats"] == first_snapshot)

# ---------------------------------------------------------------- per-wallet: only sent wallets count
reset()
job_multi = {"id": 10, "chain": "base", "status": "done",
            "_wallet_summary": [
                {"wi": 1, "minted": True, "tx_hash": "0x1", "skip_reason": None},
                {"wi": 2, "minted": False, "tx_hash": None, "skip_reason": "allocation exhausted"},
            ]}
record(job_multi)
check("a skipped wallet (never sent) does not appear in the per-wallet breakdown at all",
      "2" not in ns["_winrate_stats"]["by_wallet"])
check("a wallet that sent and minted shows 1/1 in the per-wallet breakdown",
      ns["_winrate_stats"]["by_wallet"].get("1") == {"wins": 1, "attempts": 1})

# ---------------------------------------------------------------- fallback for pre-v2.21.2 jobs (no _wallet_summary)
job_old = {"id": 20, "chain": "ethereum", "status": "done",
          "fire_metrics": [{"wallet": 1}, {"wallet": 2}],
          "minted_tokens": [{"wallet": 1}]}
check("an old job with no _wallet_summary falls back to fire_metrics+minted_tokens: "
      "wallet 1 sent and minted, wallet 2 sent and did not",
      jws(job_old) == [{"wi": 1, "minted": True, "sent": True},
                       {"wi": 2, "minted": False, "sent": True}])
check("that old job still registers as an attempt via the fallback",
      jia(job_old) is True)

# ---------------------------------------------------------------- stats survive a simulated fresh start
reset()
record(job_win)
record(job_fired_not_minted)
ns["save_winrate_stats_local"]()
check("the local stats file was actually written", os.path.exists(STATS_FILE))

# "restart": a fresh namespace, nothing in memory, loading from the
# same STATS_FILE the previous "run" wrote to.
ns_fresh = dict(ns)
ns_fresh["_winrate_stats"] = ns["_winrate_default"]()
# Re-lift against ns_fresh: a function compiled via exec keeps its
# __globals__ pointing at the dict it was compiled with, so merely
# copying the dict (dict(ns)) does not change what an already-
# compiled function reads for _winrate_stats.
lift(ns_fresh, "load_winrate_stats")
ns_fresh["load_winrate_stats"]()
check("after a simulated restart, load_winrate_stats reloads the exact counts "
      "that were saved before the 'restart' (1 win, 2 attempts)",
      ns_fresh["_winrate_stats"]["overall"] == {"wins": 1, "attempts": 2})

# ---------------------------------------------------------------- durable-store fallback when local file is missing
os.remove(STATS_FILE)
remote_calls = []


def fake_remote():
    remote_calls.append(1)
    return ("fakesha", {"overall": {"wins": 9, "attempts": 10}, "by_chain": {},
                        "by_wallet": {}, "counted_jobs": [99]})


ns_wiped = dict(ns)
ns_wiped["_winrate_stats"] = ns["_winrate_default"]()
ns_wiped["_github_get_stats"] = fake_remote
ns_wiped["save_winrate_stats_local"] = lambda: None  # don't recreate the file for this check
lift(ns_wiped, "load_winrate_stats")
ns_wiped["load_winrate_stats"]()
check("with no local file (a fresh/wiped server), load_winrate_stats falls back to the "
      "durable store's copy",
      remote_calls == [1] and ns_wiped["_winrate_stats"]["overall"] == {"wins": 9, "attempts": 10})

# ---------------------------------------------------------------- GitHub Contents API never includes a private key
put_src = seg("_github_put_stats")
check("_github_put_stats only ever serialises the stats object itself, never a wallet key "
      "(no private_key/PRIVATE_KEY reference anywhere in its source)",
      "private_key" not in put_src.lower())

fails = [n for n, ok in RESULTS if not ok]
for n, ok in RESULTS:
    print(("PASS " if ok else "FAIL ") + n)
print(f"{len(RESULTS) - len(fails)}/{len(RESULTS)} checks passed")
sys.exit(1 if fails else 0)
