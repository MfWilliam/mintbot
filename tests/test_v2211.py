"""v2.21.1 Stage 2a checks: the persistent per-endpoint sender
threads that replace a fresh ThreadPoolExecutor on the hot path --
started well before the fire, armed (not recreated) on retries,
firing early by half their own warmed connect time, falling back to
the slow path when any configured URL has no live sender, and the
accept-time bookkeeping shared between the fast and slow paths.
Uses a small, bounded number of real threads and a fake
_send_one_rpc_observed -- no real sockets. Every sender started is
stopped before the next scenario runs, so the thread count stays
low throughout.
Run: python tests/test_v2211.py   (or set MINTBOT_DIR)."""
import ast
import os
import sys
import threading
import time
from datetime import datetime, timezone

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
    if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        F.setdefault(n.name, n)
RESULTS = []
ALL_SENDERS = []  # every sender this file ever created, stopped at the end no matter what


def check(name, cond):
    RESULTS.append((name, bool(cond)))


def seg(name):
    return ast.get_source_segment(SRC, F[name])


def lift(ns, *names):
    exec("\n\n".join(seg(n) for n in names), ns)


class FakeWeb3:
    @staticmethod
    def to_hex(b):
        return "0x" + (b.hex() if isinstance(b, bytes) else str(b))

    @staticmethod
    def keccak(b=None, hexstr=None, text=None):
        data = b if b is not None else (hexstr or text or "").encode()
        return bytes(data)[:8].ljust(8, b"\x00")


SEND_CALLS = []
SEND_RESULTS = {}


def fake_send_one_rpc_observed(chain_key, url, raw, conn, context):
    SEND_CALLS.append((url, time.monotonic()))
    r = SEND_RESULTS.get(url, (True, ""))
    return r() if callable(r) else r


def fake_purge(chain_key, slot, url, conn):
    pass


SEQ_URLS = {"robinhood": ["https://seq.example"], "base": ["https://seqB.example"]}
READ_URLS = {"robinhood": ["https://read.example"], "base": ["https://readB.example"]}

ns = {"threading": threading, "time": time, "Web3": FakeWeb3,
      "datetime": datetime, "timezone": timezone,
      "_send_one_rpc_observed": fake_send_one_rpc_observed,
      "_purge_closed_warm_conn": fake_purge,
      "_redact_rpc_url": lambda u: u.split("//")[-1].split("/")[0],
      "_redact_urls_in_text": lambda t: t,
      "_ts_ms": lambda dt: dt.isoformat(),
      "WARM_SLOTS_MAX": 4,
      "_NO_FAST_SENDERS": object(),
      "_send_only_rpcs": lambda c: SEQ_URLS.get(c, []),
      "_ranked_read_rpcs": lambda c: READ_URLS.get(c, [])}
lift(ns, "_EndpointSender", "_start_fire_senders", "_record_broadcast_acceptance",
     "_broadcast_rpcs", "_broadcast_raw_tx_fast")


def mk_warm(chain_key, slot, urls, connect_ms=40.0):
    ns["_warm_conns"] = {(chain_key, slot): {u: object() for u in urls}}
    ns["_warm_last_report"] = {chain_key: [
        {"url": ns["_redact_rpc_url"](u), "slot": slot, "warmed": True,
         "urlopen_ms": connect_ms} for u in urls]}


def stop_all(chain_key, slot):
    pool = ns.get("_fire_senders", {}).get((chain_key, slot)) or {}
    for sender in pool.values():
        ALL_SENDERS.append(sender)
        sender.stop()


try:
    # ---------------------------------------------------------- start, idempotent top-up, replace-on-change
    ns["_fire_senders"] = {}
    mk_warm("robinhood", 0, ["https://seq.example"])
    ns["_start_fire_senders"]("robinhood", 0)
    s1 = ns["_fire_senders"][("robinhood", 0)]["https://seq.example"]
    check("a persistent sender is created for a warmed URL", s1.alive())
    check("lead_secs is half the measured connect time (40ms -> 0.02s)",
          abs(s1.lead_secs - 0.02) < 1e-9)
    ns["_start_fire_senders"]("robinhood", 0)
    s1b = ns["_fire_senders"][("robinhood", 0)]["https://seq.example"]
    check("re-running start on an unchanged warmed connection reuses the same sender "
          "(no new thread per top-up)", s1b is s1)
    # swap the warmed connection object: this one should be replaced, old one stopped
    ns["_warm_conns"][("robinhood", 0)]["https://seq.example"] = object()
    ns["_start_fire_senders"]("robinhood", 0)
    s2 = ns["_fire_senders"][("robinhood", 0)]["https://seq.example"]
    check("a changed warmed connection gets a fresh sender, and the old one is stopped",
          s2 is not s1 and not s1.alive() and s2.alive())

    # ---------------------------------------------------------- arm fires on its own thread; re-arm reuses it
    SEND_CALLS.clear()
    t0 = time.monotonic()
    s2.arm(b"raw0", t0 + 0.03, {})
    time.sleep(0.08)
    check("arming wakes the persistent thread and it sends by itself",
          len(SEND_CALLS) == 1 and SEND_CALLS[0][0] == "https://seq.example"
          and s2.result == (True, ""))
    SEND_CALLS.clear()
    s2.arm(b"raw1", time.monotonic() + 0.01, {})
    time.sleep(0.05)
    check("a re-arm (retry) reuses the same persistent thread, no new thread created",
          len(SEND_CALLS) == 1 and s2.alive())
    stop_all("robinhood", 0)

    # ---------------------------------------------------------- fast path: first acceptance wins
    ns["_fire_senders"] = {}
    mk_warm("base", 0, ["https://seqB.example", "https://readB.example"])
    ns["_start_fire_senders"]("base", 0)
    SEND_RESULTS["https://seqB.example"] = (False, "nope")
    SEND_RESULTS["https://readB.example"] = (True, "")
    accepted = []
    ns["_record_broadcast_acceptance"] = lambda ctx, url: accepted.append(url)
    result = ns["_broadcast_raw_tx_fast"]("base", b"raw", 0, {"job_id": 1, "wallet": 1})
    check("the fast path returns the accepting endpoint's tx hash/url, not the rejecting one",
          result[0] is not None and result[1] == "readB.example"
          and accepted == ["https://readB.example"])
    stop_all("base", 0)

    # ---------------------------------------------------------- fast path: every endpoint rejects
    SEND_CALLS.clear()
    SEND_RESULTS["https://seqB.example"] = (False, "nope1")
    SEND_RESULTS["https://readB.example"] = (False, "nope2")
    mk_warm("base", 1, ["https://seqB.example", "https://readB.example"])
    ns["_start_fire_senders"]("base", 1)
    result2 = ns["_broadcast_raw_tx_fast"]("base", b"raw", 1, None)
    check("every endpoint rejecting returns None with both errors joined",
          result2[0] is None and "nope1" in result2[1] and "nope2" in result2[1])
    stop_all("base", 1)

    # ---------------------------------------------------------- falls back when a sender is missing
    mk_warm("base", 2, ["https://seqB.example"])  # only one of the two configured URLs warmed
    ns["_start_fire_senders"]("base", 2)
    fallback = ns["_broadcast_raw_tx_fast"]("base", b"raw", 2, None)
    check("missing a sender for one configured URL falls back (sentinel), never silently "
          "narrows the fan-out to fewer endpoints", fallback is ns["_NO_FAST_SENDERS"])
    stop_all("base", 2)

    # no warm at all for a chain/slot that HAS configured URLs: also falls back cleanly
    fallback2 = ns["_broadcast_raw_tx_fast"]("base", b"raw", 9, None)
    check("no warmed senders at all for a chain/slot also falls back cleanly",
          fallback2 is ns["_NO_FAST_SENDERS"])

    # ---------------------------------------------------------- accept-time bookkeeping (no threads needed)
    ns2 = dict(ns)
    printed = []
    ns2["print"] = lambda *a, **k: printed.append(a)
    lift(ns2, "_record_broadcast_acceptance")
    ctx = {"job_id": 7, "wallet": 2, "trigger_mono": time.monotonic() - 0.1}
    ns2["_record_broadcast_acceptance"](ctx, "https://x.example")
    check("acceptance bookkeeping stamps accepted_at/accepted_rpc/open_to_ack_ms on the context",
          ctx.get("accepted_rpc") == "x.example" and ctx.get("accepted_at") is not None
          and ctx.get("open_to_ack_ms") is not None and ctx["open_to_ack_ms"] >= 0)
    check("acceptance bookkeeping never raises when context is None",
          ns2["_record_broadcast_acceptance"](None, "https://x.example") is None)
finally:
    # Stop every sender this file ever created, whatever happened above.
    for sender in ALL_SENDERS:
        try:
            sender.stop()
        except Exception:
            pass
    for pool in ns.get("_fire_senders", {}).values():
        for sender in pool.values():
            try:
                sender.stop()
            except Exception:
                pass

fails = [n for n, ok in RESULTS if not ok]
for n, ok in RESULTS:
    print(("PASS " if ok else "FAIL ") + n)
print(f"{len(RESULTS) - len(fails)}/{len(RESULTS)} checks passed")
sys.exit(1 if fails else 0)
