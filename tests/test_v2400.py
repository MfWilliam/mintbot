"""v2.40.0 checks: choose copy wallets + anti-spam guard.

Live pain 2026-12-14: copy jobs #130-#132 fired from all 4 wallets,
all insufficient-funds on Robinhood, same drop re-firing endlessly.
Owner asks: pick which wallets copy (buttons), stop the spam.

Covers (fakes only, no network):
  - selection: default all, toggle persist, all/none, screen buttons
  - copy fires only from selected wallets
  - unfunded selected wallets skipped pre-fire (one result line);
    none funded = ONE concise message, repeats suppressed
  - dedupe: same contract repeats and two watched wallets on the
    same drop produce one copy per cooldown window
  - failure-message collapse per contract+reason
  - mute/unmute collection, cooldown choices, Mint more override
  - version/help/handler/dispatch wiring, old copy.json defaults

Run: python tests/test_v2400.py
"""
import ast
import asyncio
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = None
for cand_dir in (os.environ.get("MINTBOT_DIR"), os.path.dirname(HERE),
                 os.path.join(os.path.dirname(HERE), "mintbot")):
    if cand_dir and os.path.exists(os.path.join(cand_dir, "mintbot.py")):
        ROOT = cand_dir
        break
if ROOT is None:
    sys.exit("mintbot.py not found (set MINTBOT_DIR)")

os.environ.setdefault("BOT_TOKEN", "dummy")
os.environ.setdefault(
    "PRIVATE_KEY",
    "0x0000000000000000000000000000000000000000000000000000000000000001")
os.environ.setdefault("OWNER_ID", "1")
os.environ.setdefault("OPENSEA_API_KEY", "dummy")
sys.path.insert(0, ROOT)
import mintbot as B

SRC = open(os.path.join(ROOT, "mintbot.py")).read()
RESULTS = []


def check(name, cond):
    RESULTS.append((name, bool(cond)))


def seg(fname):
    tree = ast.parse(SRC)
    for n in ast.walk(tree):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) \
                and n.name == fname:
            return ast.get_source_segment(SRC, n) or ""
    return ""


def btn_data(rows):
    return [b.callback_data or "" for row in rows for b in row]


WATCHED = "0x" + "a" * 40
WATCHED2 = "0x" + "b" * 40
CONTRACT = "0x" + "c" * 40
OTHER = "0x" + "d" * 40
WALLETS = [{"address": "0x" + str(i) * 40, "private_key": "0x" + "f" * 64,
            "source": "generated", "alias": None} for i in (1, 2, 3, 4)]
SHORT = set()          # lowercase addrs funding_check calls short
ARMS = []              # jobs arm_job was asked to arm
SENDS = []             # telegram texts


class FakeBot:
    async def send_message(self, chat_id=None, text=None, **kw):
        SENDS.append(text or "")


class FakeApp:
    bot = FakeBot()


def fake_funding(w3, chain, wallet_prices):
    short, lines = [], []
    for w, price in wallet_prices:
        needed = int(price) + 90366400000000
        bal = 0 if w["address"].lower() in SHORT else 10**18
        lines.append((w, bal, needed))
        if bal < needed:
            short.append((w, bal, needed))
    return short, lines, ""


async def fake_preflight(w3, addr, chain, contract, qty, sel):
    await asyncio.sleep(0.01)
    return {"ok": True, "problems": [], "onchain_price_wei": 0,
            "mode": "seadrop", "mint_to": addr, "mint_data": "0x",
            "note": ""}


async def fake_arm(app, job, chat_id, preflight_cache=None):
    await asyncio.sleep(0.01)
    job["id"] = 100 + len(ARMS)
    job["status"] = "scheduled"
    ARMS.append(job)
    B.jobs[job["id"]] = job
    return "armed"


B.save_copy_stats_local = lambda: None
B._sync_copy_durable_background = lambda: None
B.load_wallets = lambda: list(WALLETS)
B.get_w3 = lambda chain: object()
B.funding_check = fake_funding
B._copy_lp_position_check_sync = lambda *a, **k: (False, None)
B._copy_opensea_collection_name = lambda chain, contract: "Test2029"
B._copy_preflight_one = fake_preflight
B.arm_job = fake_arm


def reset():
    B._copy_stats = B._copy_default()
    B._copy_stats["watchlist"] = {
        WATCHED: {"address": WATCHED, "mode": "free",
                  "alias": "alzaeama50"},
        WATCHED2: {"address": WATCHED2, "mode": "free",
                   "alias": "ehab3"},
    }
    B.jobs = {}
    B._COPY_FUND_CACHE.clear()
    SHORT.clear()
    ARMS.clear()
    SENDS.clear()


def cand(contract=CONTRACT, token="1"):
    return {"chain": "robinhood", "contract": contract,
            "token_id": token, "token_ids": [token]}


def consider(watched=WATCHED, **kw):
    entry = B._copy_stats["watchlist"][watched]
    asyncio.run(B._copy_consider_candidate(FakeApp(), entry, cand(**kw)))


# ---- selection -------------------------------------------------------
reset()
check("default selection is all wallets (old behaviour)",
      B._copy_selected_addresses() is None
      and len(B._copy_selected_wallets()) == 4
      and "all 4" in B._copy_selection_line())
B._copy_toggle_selected_wallet(WALLETS[1]["address"])
check("toggle one off persists the rest",
      B._copy_stats["copy_wallets"] is not None
      and [w["address"] for w in B._copy_selected_wallets()]
      == [WALLETS[0]["address"], WALLETS[2]["address"],
          WALLETS[3]["address"]])
B._copy_toggle_selected_wallet(WALLETS[1]["address"])
check("toggle back to all stores None again",
      B._copy_stats["copy_wallets"] is None)
B._copy_set_selected([WALLETS[0]["address"]])
check("wallet 1 only selection + line",
      [w["address"] for w in B._copy_selected_wallets()]
      == [WALLETS[0]["address"]]
      and "wallet 1 (1/4)" in B._copy_selection_line())
html, rows = B._scr_copy_wallets()
data = btn_data(rows)
check("selection screen: toggles + all/none buttons",
      "ui:copywtoggle:1" in data and "ui:copywall" in data
      and "ui:copywnone" in data
      and "✅ wallet 1" in [b.text for r in rows for b in r]
      and "⬜ wallet 2" in [b.text for r in rows for b in r])
B._copy_set_selected([])
check("none selected line warns paused",
      B._copy_selected_wallets() == []
      and "paused" in B._copy_selection_line())
consider()
check("none selected: no arm, no message", ARMS == [] and SENDS == [])
B._copy_set_selected(None)

# ---- copy fires only selected -----------------------------------------
reset()
B._copy_set_selected([WALLETS[0]["address"], WALLETS[2]["address"]])
consider()
check("copy arms once, only selected wallets",
      len(ARMS) == 1
      and ARMS[0]["wallets"] == [WALLETS[0]["address"],
                                 WALLETS[2]["address"]]
      and SENDS == [])

# ---- unfunded selected wallet skipped, funded still fires -------------
reset()
SHORT.add(WALLETS[1]["address"].lower())
consider()
check("unfunded wallet excluded pre-fire, others arm",
      len(ARMS) == 1
      and WALLETS[1]["address"] not in ARMS[0]["wallets"]
      and len(ARMS[0]["wallets"]) == 3)
check("unfunded skip recorded on job as one line's data",
      ARMS[0].get("copy_unfunded_skipped") == ["wallet 2"])
states = [{"label": "wallet 1", "wi": 1, "minted": True,
           "token_ids": ["7"], "tx_hash": "0x" + "e" * 64}]
html, rows = B._fire_result_html(ARMS[0], ARMS[0]["id"], states,
                                 B.CHAINS["robinhood"], True, [])
check("result shows one skipped-no-gas line + mute/mint-more buttons",
      "Skipped (no gas on this chain): wallet 2" in html
      and any(d.startswith("copymute:") for d in btn_data(rows))
      and any(d.startswith("mintmore:") for d in btn_data(rows)))

# ---- none funded: one message, repeats suppressed ----------------------
reset()
SHORT.update(w["address"].lower() for w in WALLETS)
consider(token="1")
consider(token="2")
consider(watched=WATCHED2, token="3")
check("none funded: no arms, exactly one concise message",
      ARMS == [] and len(SENDS) == 1
      and "none of your copy wallets" in SENDS[0]
      and "alzaeama50" in SENDS[0])
rec = B._copy_stats["copy_guard"]["recent"][
    B._copy_contract_key("robinhood", CONTRACT)]
check("repeats counted as suppressed, outcome unfunded",
      rec["outcome"] == "unfunded" and rec["suppressed"] == 2)
html, rows = B._scr_copy()
check("copy screen shows selection, cooldown, suppressed count",
      "Copy wallets: all 4" in html and "per 6h" in html
      and "2 repeat(s) suppressed" in html
      and "ui:copywallets" in btn_data(rows)
      and "ui:copycool" in btn_data(rows))

# ---- dedupe repeats + multiple watched, same drop ----------------------
reset()
consider(token="1")
consider(token="2")
consider(watched=WATCHED2, token="3")
check("same contract repeats: one copy per cooldown",
      len(ARMS) == 1 and SENDS == [])
reset()

async def two_at_once():
    e1 = B._copy_stats["watchlist"][WATCHED]
    e2 = B._copy_stats["watchlist"][WATCHED2]
    await asyncio.gather(
        B._copy_consider_candidate(FakeApp(), e1, cand(token="1")),
        B._copy_consider_candidate(FakeApp(), e2, cand(token="2")))


asyncio.run(two_at_once())
check("two watched wallets same drop at once: one copy",
      len(ARMS) == 1)
consider(contract=OTHER, token="9")
check("different contract still copies", len(ARMS) == 2)

# ---- failure collapse ---------------------------------------------------
reset()
now = int(time.time())
check("first failure messages",
      B._copy_failure_message_allowed("robinhood", CONTRACT,
                                      "insufficient funds", now))
check("repeat same contract+reason collapsed",
      not B._copy_failure_message_allowed("robinhood", CONTRACT,
                                          "insufficient funds", now + 60))
check("different reason still messages",
      B._copy_failure_message_allowed("robinhood", CONTRACT,
                                      "reverted on-chain", now + 60))
check("after cooldown window messages again",
      B._copy_failure_message_allowed("robinhood", CONTRACT,
                                      "insufficient funds",
                                      now + 6 * 3600 + 1))
check("run_job collapses copy failure + low-balance ping",
      "_copy_failure_message_allowed" in seg("run_job")
      and "_copy_failure_suppressed" in seg("run_job")
      and "_copy_failure_suppressed" in seg("_post_job_balance_check"))

# ---- mute / unmute / cooldown -------------------------------------------
reset()
B._copy_mute_contract("robinhood", CONTRACT, "Test2029")
check("muted contract blocked",
      B._copy_contract_block("robinhood", CONTRACT)[:2]
      == (True, "muted"))
consider()
check("muted: no arm, no message", ARMS == [] and SENDS == [])
html, rows = B._scr_copy()
check("copy screen lists muted + unmute button",
      "Muted for copying" in html and "Test2029" in html
      and "ui:copyunmute:0" in btn_data(rows))
check("unmute works", B._copy_unmute_contract("robinhood", CONTRACT)
      and not B._copy_contract_muted("robinhood", CONTRACT))
consider()
check("unmuted copies again", len(ARMS) == 1)
check("cooldown choices 1/6/24 only",
      B._copy_set_cooldown_hours(1)
      and B._copy_cooldown_secs() == 3600
      and B._copy_set_cooldown_hours(24)
      and B._copy_cooldown_secs() == 24 * 3600
      and not B._copy_set_cooldown_hours(3))
B._copy_set_cooldown_hours(6)

# ---- Mint more manual override -------------------------------------------
reset()
consider(token="1")
check("setup copy armed + contract in cooldown",
      len(ARMS) == 1
      and B._copy_contract_block("robinhood", CONTRACT)[0])
mm = B._mintmore_job(ARMS[0], 2, [WALLETS[1]["address"].lower()])
check("mint more job builds with picked wallet despite cooldown",
      mm["wallets"] == [WALLETS[1]["address"].lower()]
      and mm["qty"] == 2 and mm.get("mintmore_of") == ARMS[0]["id"])
disp = seg("_ui_dispatch")
mmgo = disp[disp.find('if a == "mmgo"'):]
check("mint more dispatch never consults the guard",
      "_copy_contract_block" not in mmgo
      and "_copy_selected_wallets" not in mmgo)

# ---- wiring / defaults -----------------------------------------------------
check("dispatch: selection/cooldown/unmute actions",
      all(f'a == "{a}"' in disp for a in
          ("copywallets", "copywtoggle", "copywall", "copywnone",
           "copycool", "copyunmute")))
check("handlers registered",
      'CommandHandler("copywallets", cmd_copywallets)' in SRC
      and 'CallbackQueryHandler(copymute_button, pattern="^copymute:")'
      in SRC)
check("help lists copywallets", "/copywallets [all|none|1,2]" in SRC)
check("copylist shows selection + guard",
      "Copy wallets:" in B._copylist_text()
      and "Copy guard:" in B._copylist_text())
d = B._copy_default()
check("old copy.json gains selection/guard defaults",
      d["copy_wallets"] is None
      and d["copy_guard"]["cooldown_hours"] == 6
      and '"copy_wallets", "copy_guard"' in SRC)
check("consider checks guard before preflight, funding pre-fire",
      seg("_copy_consider_candidate").find("_copy_contract_block")
      < seg("_copy_consider_candidate").find("_copy_preflight_one")
      and "_copy_funding_filter" in seg("_copy_consider_candidate")
      and "_copy_selected_wallets" in seg("_copy_consider_candidate"))
check("version 2.40.0", B.MINTBOT_USER_AGENT == "MintBot/2.40.0"
      and "MintBot v2.40.0" in SRC)
check("14 chains intact", len(B.CHAINS) == 14)

failed = [n for n, ok in RESULTS if not ok]
for n, ok in RESULTS:
    print(("PASS " if ok else "FAIL ") + n)
print(f"{len(RESULTS) - len(failed)}/{len(RESULTS)} checks passed")
sys.exit(1 if failed else 0)
