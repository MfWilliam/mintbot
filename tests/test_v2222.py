"""v2.22.2 check: a node that rejects a broadcast with an
"already known"-style message as PLAIN TEXT on an HTTP error status
(not a JSON-RPC body) is now recognised as a success, not a flat
failure -- the check used to only run inside _send_one_result, which
the HTTPError branch never reached when the body wasn't valid JSON.
Run: python tests/test_v2222.py   (or set MINTBOT_DIR)."""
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


SEND_INFO = {}


def fake_set_send_info(warm, ms):
    SEND_INFO["warm"], SEND_INFO["ms"] = warm, ms


ns = {"json": json, "time": time, "urllib": type("U", (), {
          "request": urllib.request, "error": urllib.error})(),
      "urlparse": __import__("urllib.parse", fromlist=["urlparse"]).urlparse,
      "_set_send_info": fake_set_send_info,
      "_redact_rpc_url": lambda u: u,
      "MINTBOT_USER_AGENT": "MintBot/test"}
lift(ns, "_send_one_result")
ns["_send_one_rpc"] = None  # placeholder, lifted properly below
lift(ns, "_send_one_rpc")


class FakeHTTPError(urllib.error.HTTPError):
    def __init__(self, body_bytes, code=400):
        self.code = code
        self._body = body_bytes
        self._read = False

    def read(self):
        self._read = True
        return self._body


def fake_urlopen_plaintext_already_known(req, timeout=10):
    raise FakeHTTPError(b"already known", code=400)


def fake_urlopen_plaintext_genuine_rejection(req, timeout=10):
    raise FakeHTTPError(b"insufficient funds for gas * price + value", code=400)


def fake_urlopen_json_already_known(req, timeout=10):
    raise FakeHTTPError(
        json.dumps({"jsonrpc": "2.0", "id": 1,
                    "error": {"code": -32000, "message": "already known"}}).encode(),
        code=400)


class FakeUrllibRequest:
    Request = staticmethod(lambda *a, **k: object())

    @staticmethod
    def urlopen(req, timeout=10):
        raise NotImplementedError


ns["urllib"] = type("U", (), {"request": FakeUrllibRequest, "error": urllib.error})()

ok1, err1 = (None, None)
ns["urllib"].request.urlopen = staticmethod(fake_urlopen_plaintext_already_known)
ok1, err1 = ns["_send_one_rpc"]("https://node.example", b"raw")
check("a PLAIN-TEXT 'already known' rejection on an HTTP error status is now a success, "
      "not a flat failure (the bug: this used to fall straight to 'HTTP 400')",
      ok1 is True)

ns["urllib"].request.urlopen = staticmethod(fake_urlopen_plaintext_genuine_rejection)
ok2, err2 = ns["_send_one_rpc"]("https://node.example", b"raw")
check("a plain-text GENUINE rejection on an HTTP error status still fails as before "
      "(the fix does not turn every HTTP error into a success)",
      ok2 is False and "HTTP 400" in err2)

ns["urllib"].request.urlopen = staticmethod(fake_urlopen_json_already_known)
ok3, err3 = ns["_send_one_rpc"]("https://node.example", b"raw")
check("a JSON-RPC-wrapped 'already known' rejection on an HTTP error status still works "
      "(the existing, already-correct path through _send_one_result)",
      ok3 is True)

fails = [n for n, ok in RESULTS if not ok]
for n, ok in RESULTS:
    print(("PASS " if ok else "FAIL ") + n)
print(f"{len(RESULTS) - len(fails)}/{len(RESULTS)} checks passed")
sys.exit(1 if fails else 0)
