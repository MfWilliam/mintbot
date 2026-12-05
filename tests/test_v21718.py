"""v2.17.18 checks: live-send prep at T-5s for wallets that cannot
pre-sign, and auto-send of every minted token. Functions are lifted
out of mintbot.py with ast and run against fakes.
Run: python tests/test_v21718.py   (or set MINTBOT_DIR)."""
import ast, asyncio, os, sys, time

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
FDEFS = {}
for n in ast.walk(ast.parse(SRC)):
    if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
        FDEFS.setdefault(n.name, n)
RESULTS = []


def check(name, cond):
    RESULTS.append((name, bool(cond)))


def lift(ns, *names):
    exec("\n\n".join(ast.get_source_segment(SRC, FDEFS[n]) for n in names), ns)


class FakeWeb3:
    @staticmethod
    def to_hex(b):
        return b if isinstance(b, str) else "0x" + bytes(b).hex()

    @staticmethod
    def from_wei(v, unit):
        return v / 10 ** 9

    @staticmethod
    def to_checksum_address(a):
        return a


TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
ZERO = "0x" + "0" * 64
WAL = "0x" + "ab" * 20
OTHER = "0x" + "cd" * 20
NFT = "0x" + "11" * 20


def pad(addr):
    return "0x" + "0" * 24 + addr[2:]


def tok(n):
    return "0x" + format(n, "064x")


def log(addr, to, tid):
    return {"address": addr, "topics": [TRANSFER, ZERO, pad(to), tok(tid)]}


ns = {"Web3": FakeWeb3, "TRANSFER_TOPIC": TRANSFER, "print": lambda *a, **k: None,
      "time": time, "PRESIGN_GAS_LIMIT": 400000, "LIVE_PREP_GAS_PER_EXTRA": 100000,
      "LIVE_PREP_GAS_MAX": 1500000, "LIVE_PREP_MAX_AGE_SECS": 30}
lift(ns, "_topic_hex", "token_ids_from_receipt", "token_id_from_receipt",
     "_live_prep_gas", "_usable_prefetch", "_fee_cap_ok", "_live_send_prep")
tids = ns["token_ids_from_receipt"]
r = {"logs": [log(NFT, WAL, 5), log(NFT, WAL, 6), log(NFT, OTHER, 9),
              {"address": NFT, "topics": [TRANSFER, pad(OTHER), pad(WAL), tok(1)]}]}
check("all tokens minted to the wallet", tids(r, NFT, WAL) == [5, 6])
check("first-token helper still works", ns["token_id_from_receipt"](r, NFT, WAL) == 5)
check("transfers not from 0x0 ignored", 1 not in tids(r))
check("wrong contract address falls back to wallet filter",
      tids({"logs": [log("0x" + "22" * 20, WAL, 7)]}, NFT, WAL) == [7])
check("bytes topics handled",
      tids({"logs": [{"address": NFT, "topics": [bytes.fromhex(TRANSFER[2:]), bytes(32),
                                                 bytes.fromhex(pad(WAL)[2:]),
                                                 (3).to_bytes(32, "big")]}]}, NFT, WAL) == [3])
check("empty receipt", tids(None) == [] and tids({"logs": []}) == [])

g = ns["_live_prep_gas"]
check("gas: qty 1 = 400k, qty 3 = 600k, capped", g(1) == 400000 and g(3) == 600000 and g(50) == 1500000)

up = ns["_usable_prefetch"]
pf = {"nonce": 4, "fees": {"maxFeePerGas": 220, "maxPriorityFeePerGas": 100},
      "gas": 400000, "balance": 10 ** 9, "at": time.monotonic()}
job = {}
st = {"prefetch": dict(pf), "price_wei": 0}
check("fresh prep is used on attempt 0", up(job, st, 0) is not None)
check("never on a retry", up(job, st, 1) is None)
check("never with a nonce pin", up(job, dict(st, pin_nonce=3), 0) is None)
old = dict(st, prefetch=dict(pf, at=time.monotonic() - 31))
check("not when older than 30s", up(job, old, 0) is None and "30s" in old["prefetch_skip"])
poor = dict(st, prefetch=dict(pf, balance=1000))
check("not when balance cannot cover gas x cap", up(job, poor, 0) is None)
pricey = dict(st, price_wei=10 ** 9)
check("price counted in the balance gate", up(job, pricey, 0) is None)
capped = {"max_fee_wei": 1000}
check("not over the job's fee cap", up(capped, dict(st), 0) is None)


class Snap:
    calls = []


def fake_snapshot(w3, chain, addrs, attempt=0, presigned=False, tip_override_wei=None):
    Snap.calls.append((tuple(addrs), presigned))
    return {"nonces": {a: 7 for a in addrs}, "balances": {a: 10 ** 9 for a in addrs}}


ns.update({"_wallet_snapshot_batch": fake_snapshot,
           "_presign_fee_snapshot": lambda w3, c, a, attempt=0, snap=None, batch_attempted=False, tip_override_wei=None:
               ({"maxFeePerGas": 220, "maxPriorityFeePerGas": 100}, "batch-feeHistory", 20),
           "_presign_cap_ok": lambda cap, base: cap >= 3 * base,
           "_wallet_busy_elsewhere": lambda job, addr: addr == "0xbusy"})
states = [{"wi": 1, "addr": "0xa", "raw": None, "key": "k", "skip_reason": None},
          {"wi": 2, "addr": "0xb", "raw": b"signed", "key": "k", "skip_reason": None},
          {"wi": 3, "addr": "0xbusy", "raw": None, "key": "k", "skip_reason": None},
          {"wi": 4, "addr": "0xc", "raw": None, "key": "k", "skip_reason": "not eligible"}]
n = ns["_live_send_prep"](object(), {"id": 1, "chain": "robinhood", "qty": 1}, states)
check("prep only for wallets not pre-signed, not busy, not skipped",
      n == 1 and states[0]["prefetch"]["nonce"] == 7 and "prefetch" not in states[1]
      and "prefetch" not in states[2] and "prefetch" not in states[3])
check("one batched snapshot at the pre-signed ceiling", Snap.calls == [(("0xa",), True)])
st5 = [{"wi": 1, "addr": "0xa", "raw": None, "key": "k", "skip_reason": None}]
ns["_live_send_prep"](object(), {"id": 1, "chain": "robinhood", "qty": 1,
                                 "_t10_nonces": {"0xa": 3}}, st5)
check("frozen T-10 nonce wins", st5[0]["prefetch"]["nonce"] == 3)
ns["_presign_fee_snapshot"] = lambda *a, **k: (None, None, None)
st6 = [{"wi": 1, "addr": "0xa", "raw": None, "key": "k", "skip_reason": None}]
check("no fee data -> no prep (old path)",
      ns["_live_send_prep"](object(), {"id": 1, "chain": "robinhood"}, st6) == 0
      and "prefetch" not in st6[0])

# ---- auto-send every token
sends = []


def fake_send_nft(w3, chain, contract, tid, to, private_key=None):
    sends.append(tid)
    if tid == 9:
        raise Exception("transfer reverted")
    return f"0xs{tid}", {"status": 1}


async def to_thread(fn, *a, **k):
    return fn(*a, **k)


class AIO:
    gather = staticmethod(asyncio.gather)
    to_thread = staticmethod(to_thread)


ns2 = {"asyncio": AIO, "send_nft": fake_send_nft, "MAIN_WALLET": "0xmain",
       "_redact_urls_in_text": lambda t: t}
lift(ns2, "_fire_autosend")
sts = [{"minted": True, "token_ids": [5, 6], "token_id": 5, "label": "wallet 1", "key": "k"},
       {"minted": True, "token_ids": [8, 9], "token_id": 8, "label": "wallet 2", "key": "k"},
       {"minted": False, "token_ids": [], "token_id": None, "label": "wallet 3", "key": "k"}]
asyncio.run(ns2["_fire_autosend"](None, {"autosend": True, "chain": "robinhood",
                                         "contract": NFT}, sts))
check("every token is sent, in order", sends == [5, 6, 8, 9])
check("full auto-send note lists both ids", "#5, #6" in sts[0].get("autosend_note", ""))
check("partial auto-send says what is left",
      "#8" in sts[1]["autosend_note"] and "failed for #9" in sts[1]["autosend_note"])
check("unminted wallet untouched", "autosend_note" not in sts[2])

rj = ast.get_source_segment(SRC, FDEFS["run_job"])
check("run_job runs the prep for jobs that cannot pre-sign",
      rj.count("_live_send_prep") >= 2)
imp = ast.get_source_segment(SRC, FDEFS["_send_wallet_attempt_impl"])
check("the send uses the prep's nonce, fees and gas", "gas_limit=_pf_gas" in imp)

fails = [n for n, ok in RESULTS if not ok]
for n, ok in RESULTS:
    print(("PASS " if ok else "FAIL ") + n)
print(f"{len(RESULTS) - len(fails)}/{len(RESULTS)} checks passed")
sys.exit(1 if fails else 0)
