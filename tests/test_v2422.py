"""v2.42.2: copy-skip (unfunded) message names + links the collection.

2026-12-15: OGlamozda minted Halfface on Ethereum, copy wallet 1 had
no ETH there, and the skip message only showed a truncated contract
(0xa143...96fb) -- the owner could not tell which mint was skipped.
The message now carries the OpenSea collection name + link, and on a
lookup miss shows the full contract instead of the truncated one.
"""
import ast, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
os.environ.setdefault("BOT_TOKEN", "dummy")
os.environ.setdefault("PRIVATE_KEY", "0x" + "0" * 63 + "1")
os.environ.setdefault("OWNER_ID", "1")
os.environ.setdefault("OPENSEA_API_KEY", "dummy")
sys.path.insert(0, ROOT)
import mintbot as B
fails = []
def check(n, c):
    print(("PASS " if c else "FAIL ") + n)
    if not c: fails.append(n)

check("version is 2.42.2", B._version() == "2.42.2")

CONTRACT = "0xa1436e57dbecc2782c573f2385b13cea4a5596fb"
WATCHED = "0x244200000000000000000000000000000000d284"
NEED = 623631469600000  # ~0.00062 ETH, the Halfface skip

# With name + slug (the Halfface shape).
text = B._copy_unfunded_text(
    "ethereum", CONTRACT, WATCHED, ["wallet 1"], NEED,
    collection_name="Halfface", slug="halfface")
print(text)
check("named skip shows collection name", "minted Halfface (" in text)
check("named skip keeps short contract", "0xa143" in text and "96fb" in text)
check("named skip links OpenSea collection",
      text.endswith("https://opensea.io/collection/halfface"))
check("named skip keeps chain + gas need",
      "Ethereum" in text and "0.0006236314696" in text)
check("named skip keeps cooldown line", "stay quiet for" in text)

# Lookup miss: full contract, no invented name, no link.
text2 = B._copy_unfunded_text(
    "ethereum", CONTRACT, WATCHED, ["wallet 1"], NEED)
print(text2)
check("miss shows full contract", CONTRACT in text2)
check("miss has no link", "opensea.io" not in text2)

# Name without slug still names it, no dangling link.
text3 = B._copy_unfunded_text(
    "ethereum", CONTRACT, WATCHED, ["wallet 1"], NEED,
    collection_name="Halfface")
check("name-only skip names collection", "minted Halfface (" in text3)
check("name-only skip has no link", "opensea.io" not in text3)

# _copy_opensea_collection: slug survives a name-lookup miss,
# (None, None) when the contract lookup fails, never raises.
calls = []
def fake_req(method, path, timeout=5):
    calls.append(path)
    if "/contract/" in path:
        return 200, {"collection": "halfface"}, ""
    return 200, {"name": "Halfface"}, ""
orig = B._opensea_request
B._opensea_request = fake_req
try:
    name, slug = B._copy_opensea_collection("ethereum", CONTRACT)
finally:
    B._opensea_request = orig
check("resolver returns name + slug", (name, slug) == ("Halfface", "halfface"))

def fake_req2(method, path, timeout=5):
    if "/contract/" in path:
        return 200, {"collection": "halfface"}, ""
    return 500, None, ""
B._opensea_request = fake_req2
try:
    name, slug = B._copy_opensea_collection("ethereum", CONTRACT)
finally:
    B._opensea_request = orig
check("resolver keeps slug on name miss", (name, slug) == (None, "halfface"))

def fake_req3(method, path, timeout=5):
    return 404, None, ""
B._opensea_request = fake_req3
try:
    name, slug = B._copy_opensea_collection("ethereum", CONTRACT)
finally:
    B._opensea_request = orig
check("resolver miss is (None, None)", (name, slug) == (None, None))

# Caller wiring: resolves in a thread, passes name/slug, no preview.
src = open(os.path.join(ROOT, "mintbot.py")).read()
tree = ast.parse(src)
check("module parses", tree is not None)
check("caller resolves collection in thread",
      "_copy_opensea_collection, chain, contract" in src)
check("caller passes name + slug",
      "collection_name=_cname, slug=_cslug" in src)
check("skip message disables link preview",
      "slug=_cslug),\n                    **_NO_PREVIEW)" in src)

print()
if fails:
    print(f"{len(fails)} FAILURES: {fails}")
    sys.exit(1)
print("ALL PASS")
