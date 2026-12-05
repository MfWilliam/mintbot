"""v2.25.1 check: Malfoid's review found the listing POST was
missing totalOriginalConsiderationItems, a required field in
OpenSea's own POST /v2/orders/{chain}/seaport/listings body that is
NOT part of the signed EIP-712 OrderComponents type. Confirms the
fix: the field is present in the submitted payload and equals the
consideration list's length, while the signed `order` dict passed in
is never mutated (so the signature keeps matching what was actually
signed).

Run: python tests/test_v2251.py   (or set MINTBOT_DIR)."""
import ast
import json
import os
import sys
import time
import urllib.error
import urllib.request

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


CAPTURED = {}


class FakeRequest:
    def __init__(self, url, data=None, method=None, headers=None):
        self.url, self.data, self.method, self.headers = url, data, method, headers
        CAPTURED["request"] = self


class FakeResponse:
    def __init__(self, body):
        self._body = body

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def fake_urlopen(req, timeout=15):
    CAPTURED["payload"] = json.loads(req.data.decode())
    return FakeResponse(json.dumps({"order_hash": "0xabc123"}).encode())


FakeUrllibRequest = type("R", (), {
    "Request": staticmethod(FakeRequest),
    "urlopen": staticmethod(fake_urlopen),
})
ns = {
    "json": json, "time": time,
    "urllib": type("U", (), {"request": FakeUrllibRequest, "error": urllib.error})(),
    "OPENSEA_API_KEY": "test-key",
    "MINTBOT_USER_AGENT": "MintBot/test",
    "SEAPORT_1_6_ADDRESS": "0x0000000000000068F116a894984e2DB1123eB395",
    "_redact_urls_in_text": lambda t: t,
}
lift(ns, "_opensea_post_listing")
post_listing = ns["_opensea_post_listing"]

order = {
    "offerer": "0xaaaa000000000000000000000000000000000000",
    "zone": "0x000056f7000000ece9003ca63978907a00ffd100",
    "offer": [{"itemType": 2, "token": "0xcccc000000000000000000000000000000000000",
               "identifierOrCriteria": "42", "startAmount": "1", "endAmount": "1"}],
    "consideration": [
        {"itemType": 0, "token": "0x0000000000000000000000000000000000000000",
         "identifierOrCriteria": "0", "startAmount": "950", "endAmount": "950",
         "recipient": "0xaaaa000000000000000000000000000000000000"},
        {"itemType": 0, "token": "0x0000000000000000000000000000000000000000",
         "identifierOrCriteria": "0", "startAmount": "50", "endAmount": "50",
         "recipient": "0xdddd000000000000000000000000000000000000"},
    ],
    "orderType": 2, "startTime": "1000", "endTime": "2000",
    "zoneHash": "0x" + "00" * 32, "salt": "123", "conduitKey": "0x" + "ab" * 32,
    "counter": "0",
}
order_snapshot = json.loads(json.dumps(order))  # deep copy, to detect mutation

CAPTURED.clear()
order_hash, listing_url, err = post_listing("ethereum", order, "0xsig")

check("the POST succeeds and returns the order hash OpenSea gave back",
      order_hash == "0xabc123" and err is None)
check("totalOriginalConsiderationItems IS present in the submitted parameters "
      "(the bug: it was missing entirely before this fix)",
      "totalOriginalConsiderationItems" in CAPTURED["payload"]["parameters"])
check("it equals the number of consideration items (2 here: seller + one fee)",
      CAPTURED["payload"]["parameters"]["totalOriginalConsiderationItems"] == 2)
check("the signed `order` dict passed in is NEVER mutated -- the field is added "
      "only to a copy used for the POST body, so the signature over the "
      "original order keeps matching what was actually signed",
      order == order_snapshot)
check("every original OrderComponents field still reaches the API untouched "
      "(the fix adds a field, it doesn't drop or rename any existing one)",
      all(CAPTURED["payload"]["parameters"].get(k) == v for k, v in order.items()))
check("protocol_address and signature are still submitted exactly as before",
      CAPTURED["payload"]["protocol_address"] == ns["SEAPORT_1_6_ADDRESS"]
      and CAPTURED["payload"]["signature"] == "0xsig")

# A single-item listing (no creator fee) must report 1, not a
# hardcoded 2 -- proves this isn't a magic constant.
order2 = dict(order)
order2["consideration"] = [order["consideration"][0]]
CAPTURED.clear()
post_listing("ethereum", order2, "0xsig2")
check("a listing with only the seller's own consideration item (no creator "
      "fee) reports totalOriginalConsiderationItems=1, not a hardcoded 2 -- "
      "confirms it is derived from len(consideration), not copy-pasted",
      CAPTURED["payload"]["parameters"]["totalOriginalConsiderationItems"] == 1)

fails = [n for n, ok in RESULTS if not ok]
for n, ok in RESULTS:
    print(("PASS " if ok else "FAIL ") + n)
print(f"{len(RESULTS) - len(fails)}/{len(RESULTS)} checks passed")
sys.exit(1 if fails else 0)
