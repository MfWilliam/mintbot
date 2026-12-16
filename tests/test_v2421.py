"""v2.42.1: green check survives the plain-text fire-result fallback.

Job #5 (Pigeonhood, 2026-12-15) landed as bare plain text with no
✅, no buttons and a Blockscout link-preview card when the HTML
result send failed. The fallback now carries the same markers and
buttons as the formatted result, and job messages disable previews.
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

check("version is 2.42.1", B._version() == "2.42.1")

CFG = B.CHAINS["robinhood"]
TX = "0x7c57782a36ba55a99c4340eeb6d77fac1feca880ec7783c4af7d2499d1f30699"
JOB = {"name": "Pigeonhood", "copy_collection_name": "Pigeonhood",
       "copy_source": "0x73de9e93ea48b0d65148e1b042867b48c4986140",
       "contract": "0x0e152347538e08F4518ecff36be83d8FCc70e6E4",
       "chain": "robinhood"}
STATES = [{"label": "wallet 1", "short": "0x3cc3…EfAD", "wi": 1,
           "minted": True, "token_ids": [54], "token_id": 54,
           "tx_hash": TX}]

# The exact job #5 shape, plain fallback.
plain = B._fire_result_plain(JOB, 5, STATES, CFG, True)
print(plain)
check("plain headline has green check",
      plain.startswith("✅ Job #5 (Pigeonhood) MINTED:"))
check("plain wallet line has green check + token",
      "✅ wallet 1 (0x3cc3…EfAD): MINTED #54" in plain)
check("plain copied-from line has 👯 + full contract",
      "👯 Copied from" in plain
      and "Pigeonhood · 0x0e152347538e08F4518ecff36be83d8FCc70e6E4" in plain)
check("plain keeps tx + explorer link",
      TX in plain and f"{CFG['explorer']}/tx/{TX}" in plain)

# Failure + skip markers.
fail_states = [
    {"label": "wallet 1", "short": "0x3cc3…EfAD", "wi": 1,
     "minted": False, "last_error": "execution reverted: sold out"},
    {"label": "wallet 2", "short": "0xc6B4…ab99", "wi": 2,
     "skip_reason": "skipped (no gas on this chain)"},
]
plain_fail = B._fire_result_plain(JOB, 6, fail_states, CFG, False)
check("plain failure headline has ❌",
      plain_fail.startswith("❌ Job #6 (Pigeonhood) FAILED:"))
check("plain failure wallet line has ❌", "❌ wallet 1" in plain_fail)
check("plain skip line has ⏭", "⏭ wallet 2" in plain_fail)

# Non-copy success still gets the check, no copied-from line.
plain_solo = B._fire_result_plain({"name": "Solo"}, 7, STATES, CFG, True)
check("non-copy plain has ✅ and no 👯",
      plain_solo.startswith("✅ Job #7 (Solo) MINTED:")
      and "👯" not in plain_solo)

# Fallback buttons: View tx / Mint more / Mute on copy success.
rows = B._fire_result_fallback_rows(JOB, 5, STATES, CFG, True)
flat = [b for r in rows for b in r]
texts = [b.text for b in flat]
cbs = [b.callback_data for b in flat]
check("fallback has View tx url button",
      any(b.url == f"{CFG['explorer']}/tx/{TX}" for b in flat))
check("fallback has Mint more", "mintmore:5" in cbs)
check("fallback has Mute collection", "copymute:5" in cbs)
check("fallback success has no Re-arm", "rearm:5" not in cbs)
check("fallback callbacks within 64 bytes",
      all(len((c or "").encode()) <= 64 for c in cbs))

# Fallback buttons on copy failure: Re-arm + Mute, no Mint more.
rows_f = B._fire_result_fallback_rows(JOB, 6, fail_states, CFG, False)
cbs_f = [b.callback_data for r in rows_f for b in r]
check("fallback failure has Re-arm + Mute, no Mint more",
      "rearm:6" in cbs_f and "copymute:6" in cbs_f
      and "mintmore:6" not in cbs_f)

# HTML path for the same job: valid, short, checks present, and the
# copied-wallet label is escaped (a name with < or & used to be able
# to break Telegram's HTML parser and force the plain fallback).
html, hrows = B._fire_result_html(JOB, 5, STATES, CFG, True, ["[fire-stages] x"])
clean = B._ui_clean(html)
check("html headline + wallet checks present",
      clean.startswith("✅ <b>Job #5") and "✅ wallet 1" in clean)
check("html under chunk limit", len(clean) <= B.TELEGRAM_CHUNK_CHARS)
check("html rows carry Mint more + Mute",
      {"mintmore:5", "copymute:5"} <=
      {b.callback_data for r in hrows for b in r})

orig_label = B._copy_label
try:
    B._copy_label = lambda a, e=None: "A<B & C> (0x73de…6140)"
    html_esc, _ = B._fire_result_html(JOB, 5, STATES, CFG, True, [])
    check("copied-wallet label escaped in HTML",
          "A&lt;B &amp; C&gt;" in html_esc and "A<B" not in html_esc)
finally:
    B._copy_label = orig_label

# say() disables link previews on job messages (source check: say is
# a closure inside run_job, not directly callable here).
src = open(os.path.join(ROOT, "mintbot.py"), encoding="utf-8").read()
tree = ast.parse(src)
run_job = next(n for n in ast.walk(tree)
               if isinstance(n, ast.AsyncFunctionDef) and n.name == "run_job")
say = next(n for n in ast.walk(run_job)
           if isinstance(n, ast.AsyncFunctionDef) and n.name == "say")
say_src = ast.get_source_segment(src, say)
check("say() sends with _NO_PREVIEW on both paths",
      say_src.count("**_NO_PREVIEW") == 2)
check("_NO_PREVIEW disables previews when lib supports it",
      B._NO_PREVIEW == {} or
      B._NO_PREVIEW["link_preview_options"].is_disabled is True)

# run_job fallback wiring: plain builder + buttons, no bare rearm-only.
rj_src = ast.get_source_segment(src, run_job)
check("run_job uses _fire_result_plain", "_fire_result_plain(" in rj_src)
check("run_job fallback reuses/builds button rows",
      "_html_rows if _html_rows is not None" in rj_src
      and "_fire_result_fallback_rows(" in rj_src)
check("run_job logs HTML failure exception type",
      "type(e).__name__" in rj_src)

print("FAILURES:", fails)
sys.exit(1 if fails else 0)
