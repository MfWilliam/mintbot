"""v2.18.1: /fund is safe when two plans are confirmed at once.
_fund_execute is lifted out of mintbot.py with ast and run against a
fake chain that, like a real node, rejects a second tx at a nonce that
is already used. Run: python tests/test_v2181.py   (or set MINTBOT_DIR)."""
import ast, os, sys, threading, time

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
F = {n.name: n for n in ast.walk(TREE) if isinstance(n, ast.FunctionDef)}
RESULTS = []


def check(name, cond):
    RESULTS.append((name, bool(cond)))


class Chain:
    """Fake node: one pending nonce per sender, balances move on accept."""

    def __init__(self, bals, read_delay=0.0):
        self.bals = dict(bals)
        self.nonce = 0
        self.accepted = []      # (nonce, to, value)
        self.rejected = []
        self.read_delay = read_delay
        self.lock = threading.Lock()

    def broadcast(self, tx):
        time.sleep(0.01)
        with self.lock:
            if tx["nonce"] != self.nonce:
                self.rejected.append(tx["nonce"])
                return None, "nonce too low"
            self.nonce += 1
            self.bals["SRC"] -= tx["value"]
            self.bals[tx["to"]] = self.bals.get(tx["to"], 0) + tx["value"]
            self.accepted.append((tx["nonce"], tx["to"], tx["value"]))
            return f"0x{len(self.accepted):064x}", None


class Signed:
    def __init__(self, tx):
        self.raw_transaction = tx


def make_ns(chain, busy=None):
    class Acct:
        address = "SRC"

        def sign_transaction(self, tx):
            return Signed(dict(tx))

    class Eth:
        account = type("A", (), {"from_key": staticmethod(lambda k: Acct())})

        def get_transaction_count(self, a, blk):
            time.sleep(chain.read_delay)
            return chain.nonce

        def get_balance(self, a):
            return chain.bals.get(a, 0)

        def get_transaction_receipt(self, h):
            raise Exception("not found")

        def get_transaction(self, h):
            raise Exception("not found")

    class W3:
        eth = Eth()

    class Web3:
        to_checksum_address = staticmethod(lambda a: a)
        from_wei = staticmethod(lambda v, u: v)
        keccak = staticmethod(lambda raw: repr(sorted(raw.items())).encode()
                              if isinstance(raw, dict) else bytes(raw))
        to_hex = staticmethod(lambda b: "0x" + bytes(b).hex()[:64])

    ns = {"threading": threading, "Web3": Web3, "time": time,
          "CHAINS": {"robinhood": {"chain_id": 1, "symbol": "ETH", "explorer": "x"}},
          "BUSY_WINDOW_SECS": 120, "_source_busy": lambda c, a: busy,
          "get_w3": lambda c: W3(),
          "_wallet_snapshot_batch": lambda w3, c, addrs: {"balances": {a: chain.bals.get(a, 0) for a in addrs}},
          "_fee_fields": lambda w3, c, att: {"maxFeePerGas": 1, "maxPriorityFeePerGas": 1},
          "_broadcast_raw_tx": lambda c, raw, slot=0: chain.broadcast(raw),
          "_wait_receipt": lambda w3, h, t: {"status": 1},
          "_redact_urls_in_text": lambda t: t,
          # (v2.19.2) wallet-1 reserve: off in this test
          "_fund_reserve_wei": lambda w3, c: 0, "_fund_reserve_error": lambda *a: None,
          # (v2.19.1) funding records, in memory for this test
          "_fund_pending_load": lambda: list(store),
          "_fund_pending_save": lambda recs: store.__setitem__(slice(None), list(recs))}
    store = []
    for a in TREE.body:
        if isinstance(a, ast.Assign) and any(isinstance(t, ast.Name) and t.id in
                                             ("_FUND_LOCK", "FUND_LOCK_WAIT_SECS") for t in a.targets):
            exec(ast.get_source_segment(SRC, a), ns)
    exec("\n\n".join(ast.get_source_segment(SRC, F[n]) for n in
                     ("_fund_amounts", "_fund_balances", "_fund_reconcile",
                      "_fund_execute")), ns)
    return ns


A = {"address": "A"}
B = {"address": "B"}
SRCW = {"address": "SRC", "private_key": "k"}


def plan_for(chain, target):
    return {"chain": "robinhood", "src": SRCW, "targets": [A, B], "target_wei": target,
            "gas_each": 21000, "fee_fields": {"maxFeePerGas": 1},
            "sends": [(A, target - chain.bals["A"]), (B, target - chain.bals["B"])]}


def run_two(ns, chain, target):
    p1, p2 = plan_for(chain, target), plan_for(chain, target)
    out = {}
    t1 = threading.Thread(target=lambda: out.__setitem__(1, ns["_fund_execute"](p1)))
    t2 = threading.Thread(target=lambda: out.__setitem__(2, ns["_fund_execute"](p2)))
    t1.start(); t2.start(); t1.join(); t2.join()
    return out


# ---- two plans confirmed at once, with a slow nonce read to force the race
chain = Chain({"SRC": 10 ** 9, "A": 100, "B": 0}, read_delay=0.1)
ns = make_ns(chain)
out = run_two(ns, chain, 1000)
nonces = [n for n, _, _ in chain.accepted]
check("no nonce is used twice", len(nonces) == len(set(nonces)) and not chain.rejected)
check("each wallet ends at the target, not double",
      chain.bals["A"] == 1000 and chain.bals["B"] == 1000)
check("only the missing amount was sent, once", len(chain.accepted) == 2)
check("the second /fund reports nothing to send",
      any("Nothing to send" in " ".join(v) for v in out.values()))

# ---- the same race without the lock really does collide (proves the test bites)
chain2 = Chain({"SRC": 10 ** 9, "A": 100, "B": 0}, read_delay=0.1)
ns2 = make_ns(chain2)


class NoLock:
    def acquire(self, timeout=None):
        return True

    def release(self):
        pass
ns2["_FUND_LOCK"] = NoLock()
run_two(ns2, chain2, 1000)
check("without the lock the race collides or double-funds",
      bool(chain2.rejected) or chain2.bals["A"] > 1000 or chain2.bals["B"] > 1000)

# ---- balance re-checked at send time
chain3 = Chain({"SRC": 500, "A": 0, "B": 0})
ns3 = make_ns(chain3)
res = ns3["_fund_execute"](plan_for(chain3, 1000))
check("wallet 1 too low at send time: nothing sent",
      "Not sent" in res[0] and not chain3.accepted)

# ---- busy re-checked at send time
chain4 = Chain({"SRC": 10 ** 9, "A": 0, "B": 0})
ns4 = make_ns(chain4, busy=7)
res = ns4["_fund_execute"](plan_for(chain4, 1000))
check("job firing soon at send time: nothing sent", "job #7" in res[0] and not chain4.accepted)

# ---- amounts recomputed when balances moved after the plan
chain5 = Chain({"SRC": 10 ** 9, "A": 100, "B": 0})
ns5 = make_ns(chain5)
p = plan_for(chain5, 1000)
chain5.bals["B"] = 600
res = ns5["_fund_execute"](p)
check("amounts recomputed from send-time balances",
      chain5.bals["A"] == 1000 and chain5.bals["B"] == 1000
      and any("recomputed" in l for l in res))

# ---- lock wait is bounded
chain6 = Chain({"SRC": 10 ** 9, "A": 0, "B": 0})
ns6 = make_ns(chain6)
ns6["FUND_LOCK_WAIT_SECS"] = 0.2
ns6["_FUND_LOCK"].acquire()
res = ns6["_fund_execute"](plan_for(chain6, 1000))
ns6["_FUND_LOCK"].release()
check("a /fund that cannot get the lock is refused", "Another /fund" in res[0] and not chain6.accepted)
check("the lock is released after a run", ns["_FUND_LOCK"].acquire(timeout=0.1))

fails = [n for n, ok in RESULTS if not ok]
for n, ok in RESULTS:
    print(("PASS " if ok else "FAIL ") + n)
print(f"{len(RESULTS) - len(fails)}/{len(RESULTS)} checks passed")
sys.exit(1 if fails else 0)
