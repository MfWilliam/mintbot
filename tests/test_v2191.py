"""v2.19.1: /fund never tops up a wallet twice while an earlier top-up
is pending or uncertain, and an NFT send needs positive ownership.
Functions are lifted out of mintbot.py with ast and run against a fake
node with a mempool (txs stay pending until mined).
Run: python tests/test_v2191.py   (or set MINTBOT_DIR)."""
import ast, hashlib, json, os, sys, threading, time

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


class Node:
    """Fake chain: broadcast puts a tx in the mempool (pending); mine()
    applies it. mode 'lost_ack' accepts but reports failure; 'reject'
    drops it."""

    def __init__(self, bals):
        self.bals = dict(bals)
        self.mined_nonce = 0
        self.mempool = {}
        self.receipts = {}
        self.mode = "ok"
        self.broadcasts = 0

    def broadcast(self, raw):
        self.broadcasts += 1
        h = "0x" + hashlib.sha256(repr(sorted(raw.items())).encode()).hexdigest()
        if self.mode == "reject":
            return None, "rejected"
        self.mempool[h] = dict(raw)
        return (None, "timed out") if self.mode == "lost_ack" else (h, None)

    def mine(self):
        for h, tx in sorted(self.mempool.items(), key=lambda kv: kv[1]["nonce"]):
            self.bals["SRC"] -= tx["value"]
            self.bals[tx["to"]] = self.bals.get(tx["to"], 0) + tx["value"]
            self.mined_nonce = max(self.mined_nonce, tx["nonce"] + 1)
            self.receipts[h] = {"status": 1}
        self.mempool.clear()


def make_ns(node):
    class Acct:
        address = "SRC"

        def sign_transaction(self, tx):
            return type("S", (), {"raw_transaction": dict(tx)})()

    class Eth:
        account = type("A", (), {"from_key": staticmethod(lambda k: Acct())})

        def get_transaction_count(self, a, blk):
            return node.mined_nonce + (len(node.mempool) if blk == "pending" else 0)

        def get_balance(self, a):
            return node.bals.get(a, 0)

        def get_transaction_receipt(self, h):
            if h in node.receipts:
                return node.receipts[h]
            raise Exception("not found")

        def get_transaction(self, h):
            if h in node.mempool or h in node.receipts:
                return {"hash": h}
            raise Exception("not found")

    class W3:
        eth = Eth()

    class Web3:
        to_checksum_address = staticmethod(lambda a: a)
        from_wei = staticmethod(lambda v, u: v)
        keccak = staticmethod(lambda raw: hashlib.sha256(repr(sorted(raw.items())).encode()).digest())
        to_hex = staticmethod(lambda b: "0x" + bytes(b).hex())

    store = []
    ns = {"threading": threading, "Web3": Web3, "os": os, "json": json,
          "time": type("T", (), {"time": staticmethod(time.time), "sleep": staticmethod(lambda s: None)}),
          "CHAINS": {"robinhood": {"chain_id": 1, "symbol": "ETH", "explorer": "x"}},
          "BUSY_WINDOW_SECS": 120, "_source_busy": lambda c, a: None, "get_w3": lambda c: W3(),
          "_wallet_snapshot_batch": lambda w3, c, addrs: {"balances": {a: node.bals.get(a, 0) for a in addrs}},
          "_fee_fields": lambda w3, c, att: {"maxFeePerGas": 1, "maxPriorityFeePerGas": 1},
          "_broadcast_raw_tx": lambda c, raw, slot=0: node.broadcast(raw),
          "_wait_receipt": lambda w3, h, t: node.receipts.get(h),
          "_redact_urls_in_text": lambda t: t,
          # (v2.19.2) wallet-1 reserve: off in this test
          "_fund_reserve_wei": lambda w3, c: 0, "_fund_reserve_error": lambda *a: None, "print": lambda *a, **k: None,
          "_fund_pending_load": lambda: list(store),
          "_fund_pending_save": lambda recs: store.__setitem__(slice(None), list(recs))}
    for a in TREE.body:
        if isinstance(a, ast.Assign) and any(isinstance(t, ast.Name) and t.id in
                                             ("_FUND_LOCK", "FUND_LOCK_WAIT_SECS",
                                              "FUND_UNKNOWN_TX_GRACE_SECS") for t in a.targets):
            exec(ast.get_source_segment(SRC, a), ns)
    exec("\n\n".join(ast.get_source_segment(SRC, F[n]) for n in
                     ("_fund_amounts", "_fund_balances", "_fund_reconcile", "_fund_execute")), ns)
    return ns, store


A, B = {"address": "A"}, {"address": "B"}
SRCW = {"address": "SRC", "private_key": "k"}


def plan(node, target=1000):
    return {"chain": "robinhood", "src": SRCW, "targets": [A, B], "target_wei": target,
            "gas_each": 21000, "fee_fields": {"maxFeePerGas": 1},
            "sends": [(A, target - node.bals["A"]), (B, target - node.bals["B"])]}


# ---- 1. receipts time out: the second /fund must not top up again
node = Node({"SRC": 10 ** 9, "A": 0, "B": 0})
ns, store = make_ns(node)
r1 = ns["_fund_execute"](plan(node))
check("timed-out top-ups are reported as held, and recorded",
      len(store) == 2 and all("held until it settles" in l for l in r1 if l.startswith(("A:", "B:"))))
r2 = ns["_fund_execute"](plan(node))
check("second /fund while both are pending sends nothing",
      node.broadcasts == 2 and len(node.mempool) == 2 and "Nothing sent." in r2
      and sum("still pending" in l for l in r2) == 2)
node.mine()
r3 = ns["_fund_execute"](plan(node))
check("once they land, the records clear and nothing is re-sent",
      node.broadcasts == 2 and node.bals["A"] == 1000 and node.bals["B"] == 1000
      and not store and any("landed" in l for l in r3))

# ---- 2. one wallet pending, the other free: only the free one is funded
node = Node({"SRC": 10 ** 9, "A": 0, "B": 1000})
ns, store = make_ns(node)
ns["_fund_execute"]({**plan(node), "targets": [A], "sends": [(A, 1000)]})
node.bals["B"] = 0
r = ns["_fund_execute"](plan(node))
check("a pending wallet is skipped, the other still funded",
      node.broadcasts == 2 and any(l.startswith("A") and "skipped" in l for l in r)
      and [tx["to"] for tx in node.mempool.values()].count("B") == 1)

# ---- 3. lost acknowledgement: recorded, held, never doubled
node = Node({"SRC": 10 ** 9, "A": 0, "B": 0})
ns, store = make_ns(node)
node.mode = "lost_ack"
r = ns["_fund_execute"]({**plan(node), "targets": [A], "sends": [(A, 1000)]})
check("a lost ack is held as uncertain, not 'not sent'",
      len(store) == 1 and any("may still land" in l for l in r))
node.mode = "ok"
r = ns["_fund_execute"]({**plan(node), "targets": [A], "sends": [(A, 1000)]})
check("the next /fund holds that wallet", node.broadcasts == 1 and "Nothing sent." in r)
node.mine()
r = ns["_fund_execute"]({**plan(node), "targets": [A], "sends": [(A, 1000)]})
check("once the lost-ack tx lands, nothing is re-sent",
      node.bals["A"] == 1000 and node.broadcasts == 1 and not store)

# ---- 4. never reached the network: held for the grace period, then cleared
node = Node({"SRC": 10 ** 9, "A": 0, "B": 0})
ns, store = make_ns(node)
node.mode = "reject"
ns["_fund_execute"]({**plan(node), "targets": [A], "sends": [(A, 1000)]})
node.mode = "ok"
r = ns["_fund_execute"]({**plan(node), "targets": [A], "sends": [(A, 1000)]})
check("an unseen tx is held during the grace period", "Nothing sent." in r and len(store) == 1)
store[0]["at"] -= 10_000
r = ns["_fund_execute"]({**plan(node), "targets": [A], "sends": [(A, 1000)]})
check("after the grace period it is cleared and the wallet funded",
      any("never reached" in l for l in r) and len(node.mempool) == 1)

# ---- 5. nonce used by another tx: our record can never land, cleared
node = Node({"SRC": 10 ** 9, "A": 0, "B": 0})
ns, store = make_ns(node)
store.append({"chain": "robinhood", "from": "SRC", "to": "A", "amount": "5",
              "nonce": 0, "hash": "0xdead", "at": time.time()})
node.mined_nonce = 1
r = ns["_fund_execute"]({**plan(node), "targets": [A], "sends": [(A, 1000)]})
check("a replaced tx is cleared and the wallet funded",
      any("replaced" in l for l in r) and len(node.mempool) == 1)

# ---- 6. fail closed
node = Node({"SRC": 10 ** 9, "A": 0, "B": 0})
ns, store = make_ns(node)
ns["_fund_pending_load"] = lambda: None
r = ns["_fund_execute"](plan(node))
check("unreadable record file refuses, nothing sent", "can't be read" in r[0] and node.broadcasts == 0)
ns, store = make_ns(node)
store.append({"chain": "robinhood", "from": "SRC", "to": "A", "nonce": 0, "hash": "0x1", "at": time.time()})


class DeadEth:
    def get_transaction_count(self, a, b):
        raise Exception("rpc down")
ns["get_w3"] = lambda c: type("W", (), {"eth": DeadEth()})()
r = ns["_fund_execute"](plan(node))
check("unreachable RPC with an open record refuses", "couldn't check" in r[0] and node.broadcasts == 0)
check("records for another chain are left alone",
      make_ns(node)[0]["_fund_reconcile"](None, "robinhood", "SRC",
                                          [{"chain": "base", "from": "SRC", "hash": "0x2"}])[0][0]["chain"] == "base")

# ---- 7. the real file round trip
p = os.path.join(HERE, "_tmp_fund_pending.json")
ns_io = {"os": os, "json": json, "FUND_PENDING_FILE": p, "kept": [],
         "_preserve_unreadable": lambda path, e: ns_io["kept"].append(path)}
ns_io["_atomic_write_json"] = lambda path, obj: open(path, "w").write(json.dumps(obj))
exec("\n\n".join(ast.get_source_segment(SRC, F[n]) for n in
                 ("_fund_pending_load", "_fund_pending_save")), ns_io)
try:
    if os.path.exists(p):
        os.remove(p)
    check("no file means no records", ns_io["_fund_pending_load"]() == [])
    ns_io["_fund_pending_save"]([{"hash": "0x1", "nonce": 3}])
    check("records survive a restart", ns_io["_fund_pending_load"]() == [{"hash": "0x1", "nonce": 3}])
    open(p, "w").write("[{")
    check("a torn file fails closed", ns_io["_fund_pending_load"]() is None and ns_io["kept"] == [p])
finally:
    if os.path.exists(p):
        os.remove(p)

# ---- 8. NFT send needs positive ownership
sent = []
W1 = "0x" + "ab" * 20
ns_h = {"CHAINS": {"robinhood": {"explorer": "x"}}, "MAIN_WALLET": "0xmain",
        "BUSY_WINDOW_SECS": 120, "_source_busy": lambda c, a: None,
        "load_wallets": lambda: [{"address": W1, "private_key": "k"}],
        "get_w3": lambda c: object(), "_short_addr": lambda a: a[:6],
        "_tid_short": lambda t: str(t),
        "send_nft": lambda *a, **k: (sent.append(a) or "0xs", {"status": 1}),
        # (v2.30.0, disclosed fixture update -- assertions unchanged)
        # _hold_send now also calls this after a confirmed send, for
        # /pnl's "sent to main wallet" bookkeeping. No-op stub here.
        "_record_pnl_sent": lambda *a, **k: None}
exec(ast.get_source_segment(SRC, F["_hold_send"]), ns_h)
item = {"chain": "robinhood", "contract": "0xc", "token_id": "5", "addr": W1,
        "wallet_no": 1, "name": "N"}
ns_h["_owner_of"] = lambda w3, c, t: None
ok, text, _ = ns_h["_hold_send"](item)
check("unanswered ownerOf: refused, no send", not ok and "couldn't confirm" in text and not sent)


def raises(*a):
    raise Exception("rpc down")
ns_h["_owner_of"] = raises
ok, text, _ = ns_h["_hold_send"](item)
check("ownerOf error: refused, no send", not ok and not sent)
ns_h["_owner_of"] = lambda w3, c, t: "0x" + "cd" * 20
ok, text, _ = ns_h["_hold_send"](item)
check("another owner: refused, no send", not ok and "no longer" in text and not sent)
ns_h["_owner_of"] = lambda w3, c, t: W1.upper().replace("0X", "0x")
ok, text, _ = ns_h["_hold_send"](item)
check("confirmed owner (any case): sent", ok and len(sent) == 1)

fails = [n for n, ok in RESULTS if not ok]
for n, ok in RESULTS:
    print(("PASS " if ok else "FAIL ") + n)
print(f"{len(RESULTS) - len(fails)}/{len(RESULTS)} checks passed")
sys.exit(1 if fails else 0)
