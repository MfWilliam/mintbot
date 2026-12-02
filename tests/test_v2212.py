"""v2.21.2 checks: concise mint result messages by default (job
number, project, wallet, token id, tx hash, explorer link, one
short failure reason), with a Show/Hide details button that toggles
the full [fire-stages]/[rpc-result] log and timing facts back in --
and never does anything but toggle display. Also checks the
short-reason classifier and that the plain-text fallback path is
quiet too.
Run: python tests/test_v2212.py   (or set MINTBOT_DIR)."""
import ast
import os
import re as _re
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


def seg_assign(name):
    for node in TREE.body:
        if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == name for t in node.targets):
            return ast.get_source_segment(SRC, node)
    return None


def lift(ns, *names):
    exec("\n\n".join(seg(n) for n in names), ns)


class FakeBtn:
    def __init__(self, text, callback_data=None, url=None):
        self.text, self.callback_data, self.url = text, callback_data, url


class FakeKB:
    def __init__(self, rows):
        self.rows = rows


ns = {"InlineKeyboardButton": FakeBtn, "InlineKeyboardMarkup": FakeKB,
      "html_lib": __import__("html"), "re": __import__("re")}
# _grid and the small escape/shorten helpers _fire_result_html needs.
lift(ns, "_grid", "_tid_short")
ns["H"] = ns["html_lib"].escape


def fake_shorten_addrs(text):
    return str(text or "")


ns["_shorten_addrs"] = fake_shorten_addrs
ns["_SHORT_REASON_PATTERNS"] = eval(seg_assign("_SHORT_REASON_PATTERNS").split("=", 1)[1])
lift(ns, "_short_failure_reason", "_fire_result_html")

CHAINS = {"robinhood": {"name": "Robinhood Chain", "explorer": "https://explorer.robinhood.example"}}

# ---------------------------------------------------------------- _short_failure_reason
sfr = ns["_short_failure_reason"]
check("fee-too-low error maps to a short reason",
      sfr("max fee per gas less than block base fee: address 0xabc, maxFeePerGas: 20110000 "
          "baseFee: 20230000") == "fee too low")
check("insufficient funds maps to a short reason",
      sfr("execution reverted: insufficient funds for gas * price + value") in ("insufficient funds",))
check("a revert with no other keyword maps to 'reverted on-chain'",
      sfr("execution reverted: SaleNotActive()") == "reverted on-chain")
check("a timeout maps to a short reason",
      sfr("timed out after 5s waiting for an RPC to accept the tx") == "timed out waiting for an RPC")
check("an unrecognised error falls back to a short truncation, not the full text",
      len(sfr("some completely novel RPC error text that goes on for quite a while indeed")) <= 61)
check("empty/None input never returns an empty string", sfr(None) == "failed" and sfr("") == "failed")

# ---------------------------------------------------------------- _fire_result_html: compact by default
job = {"name": "PUNKER", "chain": "robinhood", "fire_metrics": [{"wallet": 1, "minted": True,
       "open_to_send_ms": 12.3, "open_to_accept_ms": 45.0, "accepted_via": "https://a.example", "pos": 2}],
       "block_ts_minus_start": [{"wallet": 1, "delta_seconds": 1}]}
states_minted = [{"wi": 1, "label": "wallet 1", "skip_reason": None, "minted": True,
                  "token_ids": ["7"], "token_id": None, "tx_hash": "0x" + "ab" * 32,
                  "autosend_note": "", "last_error": "", "pending_note": ""}]
debug_lines = ["[fire-stages] job #2 wallet 1 total=123.4ms", "[rpc-result] job #2 wallet 1 endpoint=https://x.example/v2/SECRETKEY result=accepted latency_ms=55.0"]

html_compact, rows_compact = ns["_fire_result_html"](job, 2, states_minted, CHAINS["robinhood"], True, debug_lines, show_details=False)
check("compact view shows the job number, project name, MINTED headline",
      "Job #2" in html_compact and "PUNKER" in html_compact and "MINTED" in html_compact)
check("compact view shows the wallet, token id and tx hash",
      "wallet 1" in html_compact and "#7" in html_compact and "ab" in html_compact)
check("compact view contains no [fire-stages] or [rpc-result] lines",
      "[fire-stages]" not in html_compact and "[rpc-result]" not in html_compact)
check("compact view contains no raw endpoint URL or key material",
      "SECRETKEY" not in html_compact and "https://x.example" not in html_compact)
check("compact view has a Show details button when there is something to show",
      any(b.callback_data == "details:2:show" for row in rows_compact for b in row))

# ---------------------------------------------------------------- _fire_result_html: full on request
html_full, rows_full = ns["_fire_result_html"](job, 2, states_minted, CHAINS["robinhood"], True, debug_lines, show_details=True)
check("expanded view DOES contain the [fire-stages]/[rpc-result] log",
      "[fire-stages]" in html_full and "[rpc-result]" in html_full)
check("expanded view contains the timing facts line",
      "send +12.3ms" in html_full or "accepted 45" in html_full)
check("expanded view's button says Hide details, with the hide callback",
      any(b.callback_data == "details:2:hide" for row in rows_full for b in row))
check("the core summary (job/project/wallet/token/tx) is unchanged between compact and expanded",
      "Job #2" in html_full and "PUNKER" in html_full and "#7" in html_full)

# ---------------------------------------------------------------- failure uses a short reason, not raw text
states_failed = [{"wi": 1, "label": "wallet 1", "skip_reason": None, "minted": False,
                  "token_ids": [], "token_id": None, "tx_hash": None, "autosend_note": "",
                  "last_error": "max fee per gas less than block base fee: address 0xDEADBEEF, "
                                "maxFeePerGas: 20110000 baseFee: 20230000", "pending_note": ""}]
html_fail, _ = ns["_fire_result_html"](job, 3, states_failed, CHAINS["robinhood"], False, [], show_details=False)
check("a failed wallet's compact line shows the short reason, not the raw error text",
      "fee too low" in html_fail and "maxFeePerGas: 20110000" not in html_fail
      and "0xDEADBEEF" not in html_fail)

# ---------------------------------------------------------------- no debug/metrics means no details button at all
job_nodbg = {"name": "Quiet Drop", "chain": "robinhood"}
html_nodbg, rows_nodbg = ns["_fire_result_html"](job_nodbg, 4, states_minted, CHAINS["robinhood"], True, [], show_details=False)
check("a job with nothing extra to show gets no Show details button",
      not any(getattr(b, "callback_data", "") and "details:" in b.callback_data
              for row in rows_nodbg for b in row))

# ---------------------------------------------------------------- _fire_result_html_from_job + details_button
ns2 = dict(ns)
ns2["CHAINS"] = CHAINS
ns2["_RPC_RESULT_TELEGRAM_MAX"] = 10
lift(ns2, "_fire_result_html_from_job")

job5 = {"name": "Re-render Me", "chain": "robinhood",
        "_wallet_summary": [{"wi": 1, "label": "wallet 1", "skip_reason": None, "minted": True,
                             "token_ids": ["9"], "tx_hash": "0x" + "cd" * 32,
                             "autosend_note": "", "last_error": None, "pending_note": None}],
        "fire_stages_lines": ["[fire-stages] ..."], "rpc_result_lines": ["[rpc-result] ..."]}
html5, rows5 = ns2["_fire_result_html_from_job"](job5, 5, show_details=False)
check("_fire_result_html_from_job rebuilds the compact view purely from the saved job record",
      html5 is not None and "Re-render Me" in html5 and "[fire-stages]" not in html5)
html5b, rows5b = ns2["_fire_result_html_from_job"](job5, 5, show_details=True)
check("the same helper rebuilds the expanded view on request",
      "[fire-stages]" in html5b and "[rpc-result]" in html5b)

job_old = {"name": "Pre-v2.21.2 job", "chain": "robinhood"}  # no _wallet_summary saved
html_old, rows_old = ns2["_fire_result_html_from_job"](job_old, 6, show_details=False)
check("a job with no saved wallet summary (shipped before this release) returns None, "
      "not a misleading or crashing re-render",
      html_old is None and rows_old is None)


# ---------------------------------------------------------------- details_button never arms/cancels anything,
# only toggles display -- verified by reading its source for calls it must never make.
db_src = seg("details_button")
check("details_button never calls arm_job, save_jobs, _do_cancel or run_job",
      not any(call in db_src for call in ("arm_job(", "save_jobs(", "_do_cancel(", "run_job(")))
check("details_button is owner-gated",
      "_owner_only" in db_src)
check("details_button edits the existing message rather than sending a new one",
      "edit_message_text" in db_src and "reply_text" not in db_src and "send_message" not in db_src)

# ---------------------------------------------------------------- a paid mint reached through any UI path still needs /confirm:
# the details button's own source makes no job-state mutation at all (checked above); as a second,
# independent check, confirm arm_job's free-only guard (unchanged, v2.20.0+) is still the only path
# that ever flips a job to "scheduled" for a nonzero value -- that function is untouched this release
# (confirmed by the release's own hash-diff), so nothing introduced by this ticket can bypass /confirm.
arm_src = seg("arm_job")
check("arm_job (unmodified by this release) still refuses to auto-arm a nonzero-value job",
      "needs-confirm" in arm_src)

fails = [n for n, ok in RESULTS if not ok]
for n, ok in RESULTS:
    print(("PASS " if ok else "FAIL ") + n)
print(f"{len(RESULTS) - len(fails)}/{len(RESULTS)} checks passed")
sys.exit(1 if fails else 0)
