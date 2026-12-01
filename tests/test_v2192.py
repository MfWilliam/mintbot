"""v2.19.2 checks: double-arm hard block (+ Replace), New wallet button,
/fund wallet-1 reserve, and the cleanup (per-wallet /stats for old jobs,
unknown-chain message, dead feed-wake global gone, hub/start guards).
Functions are lifted out of mintbot.py with ast and run against fakes.
Run: python tests/test_v2192.py   (or set MINTBOT_DIR)."""
import ast, asyncio, html, os, re, secrets, sys, time
from datetime import datetime, timezone, timedelta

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


def lift_assigns(ns, *names):
    for a in TREE.body:
        if isinstance(a, ast.Assign) and any(isinstance(t, ast.Name) and t.id in names
                                             for t in a.targets):
            exec(ast.get_source_segment(SRC, a), ns)


def run(c):
    return asyncio.run(c)


class Btn:
    def __init__(self, text, callback_data=None, url=None, copy_text=None):
        self.text, self.callback_data, self.url, self.copy_text = text, callback_data, url, copy_text


class Markup:
    def __init__(self, rows):
        self.inline_keyboard = rows


def buttons(markup_or_rows):
    rows = getattr(markup_or_rows, "inline_keyboard", markup_or_rows) or []
    return [b for row in rows for b in row]


W1 = "0x1111111111111111111111111111111111111111"
W2 = "0x" + "ab" * 20
NFT = "0x" + "11" * 20
now = datetime.now(timezone.utc)
CHAINS = {"robinhood": {"name": "Robinhood Chain", "symbol": "ETH", "explorer": "x"},
          "base": {"name": "Base", "symbol": "ETH", "explorer": "y"}}


def fmt_time(dt):
    return dt.strftime("%d %b %H:%M")


def jobs_fixture():
    return {
        5: {"id": 5, "status": "scheduled", "chain": "robinhood", "contract": NFT, "name": "Sample Collection",
            "start_utc": (now + timedelta(minutes=30)).isoformat()},
        6: {"id": 6, "status": "failed", "chain": "robinhood", "contract": NFT,
            "start_utc": now.isoformat()},
        7: {"id": 7, "status": "done", "chain": "robinhood", "contract": NFT, "start_utc": now.isoformat()},
        8: {"id": 8, "status": "cancelled", "chain": "robinhood", "contract": NFT,
            "start_utc": now.isoformat()},
        9: {"id": 9, "status": "needs-confirm", "chain": "base", "contract": NFT,
            "start_utc": now.isoformat()},
    }


ns = {"jobs": jobs_fixture(), "CHAINS": CHAINS, "fmt_time": fmt_time, "datetime": datetime,
      "InlineKeyboardButton": Btn, "InlineKeyboardMarkup": Markup, "time": time,
      "secrets": secrets, "re": re, "H": html.escape}
lift(ns, "find_duplicate_jobs", "duplicate_warning_text", "_dup_block_text", "_dup_blocks_replace",
     "_cb", "_btn", "_ui_handle", "_ui_payload", "_dup_ui_markup", "_grid")
lift_assigns(ns, "UI_CB_MAX", "UI_HANDLE_TTL_SECS", "UI_HANDLE_MAX", "_UI_HANDLES")

# ---- 1. what blocks
fd = ns["find_duplicate_jobs"]
check("a scheduled job blocks the same contract + chain", [j for j, _ in fd("robinhood", NFT)] == [5])
check("finished, failed and cancelled jobs never block", all(j not in (6, 7, 8) for j, _ in fd("robinhood", NFT)))
check("another chain is separate", [j for j, _ in fd("base", NFT)] == [9]
      and fd("base", "0x" + "22" * 20) == [])
check("contract match ignores case", [j for j, _ in fd("robinhood", NFT.upper().replace("0X", "0x"))] == [5])
txt = ns["_dup_block_text"](fd("robinhood", NFT), "robinhood")
check("refusal names the live job and says not armed",
      txt.startswith("⛔ Not armed") and "Job #5 (Sample Collection)" in txt and "Replace" in txt)
ns["jobs"][5]["status"] = "firing"
d_fire = fd("robinhood", NFT)
check("firing job: no Replace offered", ns["_dup_blocks_replace"](d_fire)
      and "firing right now" in ns["_dup_block_text"](d_fire, "robinhood"))
mk = ns["_dup_ui_markup"](d_fire, {"chain": "robinhood", "contract": NFT})
check("one-line block while firing: only Keep", [b.text for b in buttons(mk)] == ["❌ Keep the old job"])
ns["jobs"][5]["status"] = "scheduled"
mk = ns["_dup_ui_markup"](fd("robinhood", NFT), {"chain": "robinhood", "contract": NFT})
cbs = [b.callback_data for b in buttons(mk)]
check("one-line block: Replace + Keep, data fits and carries no contract",
      [b.text for b in buttons(mk)] == ["🔁 Replace", "❌ Keep the old job"]
      and all(len(c.encode()) <= 64 and NFT not in c for c in cbs))

# ---- 2. arm_job: the final guard runs before anything else
called = []


async def fake_opensea(app, job, chat_id):
    called.append("opensea")
    return "armed opensea"
ns_a = dict(ns, _arm_opensea_job=fake_opensea, asyncio=asyncio)
lift(ns_a, "arm_job")
r = run(ns_a["arm_job"](None, {"chain": "robinhood", "contract": NFT, "mode": "opensea"}, 1))
check("arm_job refuses a second job before preflight", r.startswith("⛔ Not armed") and not called)
r = run(ns_a["arm_job"](None, {"chain": "robinhood", "contract": "0x" + "33" * 20, "mode": "opensea"}, 1))
check("arm_job arms when no live job holds the contract", r == "armed opensea" and called == ["opensea"])
for name in ("cmd_mint_oneline", "cmd_mint_oneline_opensea"):
    sg = seg(name)
    check(f"{name}: refuses with Replace before arming",
          "_dup_ui_markup(dups, job)" in sg
          and sg.index("_dup_ui_markup(dups, job)") < sg.index("await arm_job("))
check("the old 'armed too' warning is gone", "This new job is armed too" not in SRC
      and 'callback_data="dup:arm"' not in SRC)

# ---- 3. Replace from the one-line block
sent, armed = [], []


class FakeBot:
    async def send_message(self, chat_id=None, text=None, **kw):
        sent.append(text)
        return type("M", (), {"message_id": 99})()


def do_cancel(jid):
    j = ns_r["jobs"][jid]
    if j["status"] == "firing":
        return f"Job #{jid} is firing"
    j["status"] = "cancelled"
    return f"Job #{jid} cancelled."


async def fake_arm(app, job, chat_id):
    armed.append(job["contract"])
    return "Job #10 armed"
ns_r = dict(ns, jobs=jobs_fixture(), _do_cancel=do_cancel, arm_job=fake_arm,
            _redact_urls_in_text=lambda t: t, print=lambda *a, **k: None)
lift(ns_r, "find_duplicate_jobs", "_ui_do_replace")
tok = ns["_ui_handle"]({"job": {"chain": "robinhood", "contract": NFT}, "old": [5]})
ns_r["_UI_HANDLES"] = ns["_UI_HANDLES"]
note = run(ns_r["_ui_do_replace"](None, FakeBot(), 1, tok))
check("Replace cancels the live job and arms the new one",
      ns_r["jobs"][5]["status"] == "cancelled" and armed == [NFT] and sent == ["Job #10 armed"]
      and "cancelled" in note)
check("a Replace button works once", "expired" in run(ns_r["_ui_do_replace"](None, FakeBot(), 1, tok)))
ns_r["jobs"] = jobs_fixture()
ns_r["jobs"][5]["status"] = "firing"
armed.clear()
tok = ns["_ui_handle"]({"job": {"chain": "robinhood", "contract": NFT}, "old": [5]})
note = run(ns_r["_ui_do_replace"](None, FakeBot(), 1, tok))
check("Replace refuses while the old job is firing",
      ns_r["jobs"][5]["status"] == "firing" and not armed and "firing" in note)

# ---- 4. Replace / Keep in the guided flow (and re-arm)
flow = []


class Q:
    def __init__(self, data):
        self.data = data
        self.message = self

    async def answer(self, *a, **k):
        pass

    async def reply_text(self, text, reply_markup=None):
        flow.append((text, reply_markup))


class Upd:
    def __init__(self, data):
        self.callback_query = Q(data)


class Ctx:
    def __init__(self, draft):
        self.user_data = {"draft": draft}


async def owner_ok(u):
    return True


async def fake_confirm(update, context, d):
    flow.append(("CONFIRM", None))
    return "ARMED"


async def fake_continue(message, context):
    flow.append(("REARM", None))
    return "NEXT"


# (v2.20.2) dup_picked shows the duplicate-block prompt via
# _flow_show now instead of query.message.reply_text directly; this
# fake keeps appending to the same `flow` list the rest of the test
# already asserts against, so the capture point moves but what it
# captures doesn't.
async def fake_flow_show(update, context, text, reply_markup=None):
    flow.append((text, reply_markup))
CH = type("CH", (), {"END": "END"})
ns_d = dict(ns, jobs=jobs_fixture(), _owner_only=owner_ok, _confirm_arm=fake_confirm,
            _continue_rearm=fake_continue, ConversationHandler=CH, DUPCHECK="DUPCHECK",
            _draft=lambda ctx: ctx.user_data.setdefault("draft", {}), _do_cancel=None,
            _flow_show=fake_flow_show)
ns_d["_do_cancel"] = lambda jid: (ns_d["jobs"][jid].__setitem__("status", "cancelled")
                                  or f"Job #{jid} cancelled.")
ns_d["Update"] = ns_d["ContextTypes"] = type("X", (), {"DEFAULT_TYPE": None})
lift(ns_d, "find_duplicate_jobs", "dup_picked")
draft = {"chain": "robinhood", "contract": NFT}
r = run(ns_d["dup_picked"](Upd("dup:replace"), Ctx(dict(draft))))
check("guided Replace: cancels the live job, then continues to arm",
      r == "ARMED" and ns_d["jobs"][5]["status"] == "cancelled" and ("CONFIRM", None) in flow)
ns_d["jobs"] = jobs_fixture()
flow.clear()
r = run(ns_d["dup_picked"](Upd("dup:arm"), Ctx(dict(draft))))
check("an old 'Arm anyway' button is refused while the job is live",
      r == "DUPCHECK" and ns_d["jobs"][5]["status"] == "scheduled" and flow[0][0].startswith("⛔"))
flow.clear()
ctx = Ctx(dict(draft))
r = run(ns_d["dup_picked"](Upd("dup:cancel"), ctx))
check("Keep drops the new draft", r == "END" and "draft" not in ctx.user_data)
flow.clear()
r = run(ns_d["dup_picked"](Upd("dup:replace"), Ctx(dict(draft, rearm=True))))
check("re-arm Replace continues the re-arm", r == "NEXT" and ("REARM", None) in flow)
ns_d["jobs"] = jobs_fixture()
ns_d["jobs"][5]["status"] = "firing"
flow.clear()
r = run(ns_d["dup_picked"](Upd("dup:replace"), Ctx(dict(draft))))
check("guided Replace refused while firing", r == "END" and ns_d["jobs"][5]["status"] == "firing")
check("guided flow and re-arm use the hard block",
      seg("confirm_picked").count("_dup_block_text(dups") == 1
      and seg("rearm_entry").count("_dup_block_text(dups") == 1)

# ---- 5. New wallet screen
class CopyText:
    def __init__(self, text):
        self.text = text
ADDR_RE = re.compile(r"\b0x[0-9a-fA-F]{40}\b")
ns_w = dict(ns, CopyTextButton=CopyText, load_wallets=lambda: [{"address": W1, "source": "primary"}],
            wallet_label=lambda ws, w: "wallet 1")
lift(ns_w, "_short_addr", "_wallet_parts", "_nav", "_scr_wnew", "_scr_wallets")
text, rows = ns_w["_scr_wnew"](3, {"address": W2, "source": "generated", "private_key": "SECRETKEY"})
cbs = [b.callback_data for b in buttons(rows) if b.callback_data]
check("new wallet screen: short address, back-up note, no key, no full address",
      "0xabab…abab" in text and "Back this key up now" in text
      and "SECRETKEY" not in text and not ADDR_RE.search(text))
check("new wallet screen: key behind one tap, Fund it, Copy address",
      any(c.startswith("ui:wkeyok:3:") for c in cbs) and any(c.startswith("ui:wfund:3:") for c in cbs)
      and any(b.copy_text and b.copy_text.text == W2 for b in buttons(rows)))
check("Wallets screen has a New wallet button",
      any(b.callback_data == "ui:wnew" for b in buttons(ns_w["_scr_wallets"]()[1])))
disp = seg("_ui_dispatch")
check("router handles wnew, wfund, replace and keep",
      all(f'a == "{x}"' in disp for x in ("wnew", "wfund", "replace", "keep")))
check("Back up key now goes through the private-chat check",
      disp.index('if not _is_private(update):') < disp.index('if w.get("source") != "generated":'))

# ---- 6. wallet-1 reserve
class W:
    from_wei = staticmethod(lambda v, u: v)
    to_checksum_address = staticmethod(lambda a: a)
ns_f = {"Web3": W, "FUND_RESERVE_MINTS": 2}
lift(ns_f, "_fund_reserve_error")
check("reserve: refused when it would dip below", "reserve of 500" in (ns_f["_fund_reserve_error"](1000, 600, 500, "ETH") or ""))
check("reserve: fine when it stays above", ns_f["_fund_reserve_error"](1000, 500, 500, "ETH") is None)
SRCW = {"address": "SRC", "private_key": "k"}
A = {"address": "A"}
ns_p = dict(ns_f, CHAINS=CHAINS, BUSY_WINDOW_SECS=120, FUND_GAS_FALLBACK=21000,
            load_wallets=lambda: [SRCW, A], _source_busy=lambda c, a: None,
            get_w3=lambda c: type("X", (), {"eth": type("E", (), {
                "estimate_gas": staticmethod(lambda tx: 1),
                "get_balance": staticmethod(lambda a: 0)})()})(),
            _wallet_snapshot_batch=lambda w3, c, addrs: {"balances": {"SRC": 1000, "A": 0}},
            _fee_fields=lambda w3, c, att: {"maxFeePerGas": 1},
            _fund_reserve_wei=lambda w3, c: 500)
lift(ns_p, "_fund_amounts", "_fund_plan")
plan, err = ns_p["_fund_plan"]("robinhood", 600, [A])
check("plan refused below the reserve", plan is None and err.startswith("Not planned") and "reserve" in err)
plan, err = ns_p["_fund_plan"]("robinhood", 400, [A])
check("plan kept above the reserve, reserve shown", err is None and plan["reserve"] == 500)
fe = seg("_fund_execute")
check("send-time reserve re-check inside the lock",
      fe.index("_FUND_LOCK.acquire") < fe.index("_fund_reserve_error(")
      < fe.index("get_transaction_count(acct.address"))

# ---- 7. /fund chain argument
ns_c = {"CHAINS": CHAINS, "re": re}
lift(ns_c, "_fund_chain_arg")
fc = ns_c["_fund_chain_arg"]
check("chain names and wallet picks",
      fc(["robinhood", "2"])[:2] == ("robinhood", ["2"]) and fc(["BASE"])[0] == "base"
      and fc(["2-5"])[:2] == ("robinhood", ["2-5"]) and fc(["all"])[2] is None and fc([])[0] == "robinhood")
check("unknown chain is named, not 'Bad wallet pick'",
      "Unknown chain 'basee'" in (fc(["basee", "2"])[2] or ""))

# ---- 8. /stats reads old jobs per wallet
ns_s = {"re": re, "_redact_rpc_url": lambda u: u}
lift_assigns(ns_s, "_RPC_ACCEPT_RE", "_STAGES_TOTAL_RE", "_RPC_ACCEPT_W_RE", "_STAGES_W_RE", "_MINTED_RE")
lift(ns_s, "_job_minted_tokens", "_job_metrics")
old_job = {"status": "done", "wallets": [W1, W2],
           "result": f"wallet 1 ({W1[:6]}...{W1[-4:]}): FAILED after 3 tries. | "
                     f"wallet 2 ({W2[:6]}...{W2[-4:]}): MINTED #5 tx 0x{'c' * 64}",
           "rpc_result_lines": [
               "[rpc-result] job #4 wallet 1 try 0 endpoint=https://a.example result=accepted latency_ms=150.0 warm=1",
               "[rpc-result] job #4 wallet 2 try 0 endpoint=https://seq.example result=accepted latency_ms=101.5 warm=1",
               "[rpc-result] job #4 wallet 2 try 0 endpoint=https://b.example result=accepted latency_ms=180.0 warm=1"],
           "fire_stages_lines": ["[fire-stages] job #4 wallet 1 try 0 states=0.0ms total=1.1ms",
                                 "[fire-stages] job #4 wallet 2 try 0 states=0.0ms total=0.8ms"]}
m = {x["wallet"]: x for x in ns_s["_job_metrics"](old_job)}
check("old job: one entry per wallet", sorted(m) == [1, 2])
check("old job: per-wallet fastest accept and send",
      m[2]["open_to_accept_ms"] == 101.5 and "seq" in m[2]["accepted_via"]
      and m[1]["open_to_send_ms"] == 1.1 and m[2]["open_to_send_ms"] == 0.8)
check("old job: minted only where it minted", m[2]["minted"] and not m[1]["minted"])
single = {"status": "done", "rpc_result_lines": [
    "[rpc-result] job #3 wallet 1 try 0 endpoint=https://seq.example result=accepted latency_ms=106.8 warm=1"]}
check("single-wallet old job still reads as minted", ns_s["_job_metrics"](single)[0]["minted"])

# ---- 9. dead global gone
names = {n.id for n in ast.walk(TREE) if isinstance(n, ast.Name)}
check("the dead feed-wake global is gone", "_wait_wake_event" not in names
      and "module global set by run_job" not in seg("_sleep_or_wake"))

# ---- 10. hub / start guards
ns_h = {"_ui_send": None, "print": lambda *a, **k: None}
lift(ns_h, "_ui_send_hub", "_chat_id_of")
stripped = []


async def ok_send(bot, chat_id, text, rows):
    return type("M", (), {"message_id": 2})()


async def bad_send(bot, chat_id, text, rows):
    return None


class HBot:
    async def edit_message_reply_markup(self, chat_id=None, message_id=None, reply_markup=None):
        stripped.append(message_id)


class NoAttrs:
    pass
ns_h["_ui_send"] = ok_send
check("hub: context without chat_data or bot is fine", run(ns_h["_ui_send_hub"](NoAttrs(), 1, "t", [])) is None)
c = type("C", (), {"bot": HBot(), "chat_data": {"ui_hub": 1}})()
check("hub: no chat id, nothing sent", run(ns_h["_ui_send_hub"](c, None, "t", [])) is None)
run(ns_h["_ui_send_hub"](c, 1, "t", []))
check("hub: old hub stripped after the new one is out", stripped == [1] and c.chat_data["ui_hub"] == 2)
ns_h["_ui_send"] = bad_send
c2 = type("C", (), {"bot": HBot(), "chat_data": {"ui_hub": 2}})()
stripped.clear()
run(ns_h["_ui_send_hub"](c2, 1, "t", []))
check("hub: a failed send keeps the old hub's buttons", stripped == [] and c2.chat_data["ui_hub"] == 2)
cid = ns_h["_chat_id_of"]
check("chat id: effective_chat, then message.chat_id, else None",
      cid(type("U", (), {"effective_chat": type("C", (), {"id": 7})()})()) == 7
      and cid(type("U", (), {"message": type("M", (), {"chat_id": 8})()})()) == 8
      and cid(NoAttrs()) is None)
check("/start can't be broken by the hub", "_ui_send_hub(context, _chat_id_of(update)" in seg("cmd_start")
      and "except Exception" in seg("cmd_start"))
check("router reads chat_data safely", 'getattr(context, "chat_data", None)' in seg("ui_router"))

fails = [n for n, ok in RESULTS if not ok]
for n, ok in RESULTS:
    print(("PASS " if ok else "FAIL ") + n)
print(f"{len(RESULTS) - len(fails)}/{len(RESULTS)} checks passed")
sys.exit(1 if fails else 0)
