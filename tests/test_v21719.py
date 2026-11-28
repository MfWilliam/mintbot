"""v2.17.19: explorer links keep their path, keys are still redacted.
Run: python tests/test_v21719.py   (or set MINTBOT_DIR)."""
import ast, os, re, sys
from urllib.parse import urlparse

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
ns = {"urlparse": urlparse, "re": re,
      "CHAINS": {"robinhood": {"explorer": "https://robinhoodchain.blockscout.com"}}}
for a in TREE.body:
    if isinstance(a, ast.Assign) and any(isinstance(t, ast.Name) and t.id in
                                         ("_URL_IN_TEXT_RE", "_V2_KEY_RE") for t in a.targets):
        exec(ast.get_source_segment(SRC, a), ns)
exec("\n\n".join(ast.get_source_segment(SRC, F[n]) for n in
                 ("_redact_rpc_url", "_safe_link_hosts", "_is_safe_link",
                  "_redact_urls_in_text")), ns)
f = ns["_redact_urls_in_text"]
TX = "0x" + "b1" * 32
RESULTS = [
    ("explorer link kept whole",
     f"/tx/{TX})" in f(f"MINTED tx {TX} (https://robinhoodchain.blockscout.com/tx/{TX})")),
    ("Alchemy key still removed",
     "SECRET" not in f("x https://robinhood-mainnet.g.alchemy.com/v2/SECRET y")),
    ("bare /v2/ key still blanked", "SECRET" not in f("url: /v2/SECRET)")),
    ("OpenSea link kept", "/collection/foo" in f("https://opensea.io/collection/foo")),
    ("look-alike host redacted", "KEY" not in f("https://robinhoodchain.blockscout.com.evil.io/v2/KEY")),
    ("other RPC path still cut", "/p/q" not in f("https://rpc.example.com/p/q")),
]
fails = [n for n, ok in RESULTS if not ok]
for n, ok in RESULTS:
    print(("PASS " if ok else "FAIL ") + n)
print(f"{len(RESULTS) - len(fails)}/{len(RESULTS)} checks passed")
sys.exit(1 if fails else 0)
