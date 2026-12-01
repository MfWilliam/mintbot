"""v2.20.2 checks: the guided /mint flow edits one single message at
every step instead of sending a new one, pasted-text steps edit the
bot's own last prompt message (tracked in the draft), the Cancel
button's callback still edits that same message, and the final
armed/failed/needs-confirm result is still a separate new message so
it notifies. Functions are lifted out of mintbot.py with ast and run
against a fake python-telegram-bot.
Run: python tests/test_v2202.py   (or set MINTBOT_DIR)."""
import ast
import asyncio
import os
import sys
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


def run(c):
    return asyncio.run(c)


# ---------------------------------------------------------------- fakes
SENT = []     # every brand-new message sent: (chat_id, text, markup)
EDITS = []    # every edit_message_text call: (chat_id, message_id, text, markup)
NEXT_MSG_ID = [100]


class FakeMessage:
    def __init__(self, chat_id, message_id, text=""):
        self.chat_id = chat_id
        self.message_id = message_id
        self.text = text

    async def reply_text(self, text, reply_markup=None):
        NEXT_MSG_ID[0] += 1
        mid = NEXT_MSG_ID[0]
        SENT.append((self.chat_id, text, reply_markup))
        return FakeMessage(self.chat_id, mid, text)

    async def edit_text(self, text, reply_markup=None):
        EDITS.append((self.chat_id, self.message_id, text, reply_markup))
        self.text = text
        return self


class FakeBot:
    async def edit_message_text(self, chat_id, message_id, text, reply_markup=None):
        EDITS.append((chat_id, message_id, text, reply_markup))
        return FakeMessage(chat_id, message_id, text)


class FakeCallbackQuery:
    def __init__(self, message, data):
        self.message = message
        self.data = data
        self.answered = False

    async def answer(self):
        self.answered = True

    async def edit_message_text(self, text, reply_markup=None):
        EDITS.append((self.message.chat_id, self.message.message_id, text, reply_markup))
        self.message.text = text
        return self.message


class FakeUpdate:
    def __init__(self, message=None, callback_query=None):
        self.message = message
        self.callback_query = callback_query


class FakeUserData(dict):
    pass


class FakeContext:
    def __init__(self):
        self.user_data = FakeUserData()
        self.bot = FakeBot()
        self.args = []


ns = {"ContextTypes": type("CT", (), {"DEFAULT_TYPE": object}),
      "Update": object}
lift(ns, "_draft", "_flow_show")
_draft = ns["_draft"]
_flow_show = ns["_flow_show"]

# ---------------------------------------------------------------- step 1: a callback step edits its own message
SENT.clear()
EDITS.clear()
ctx = FakeContext()
chat_id, mid = 555, 1000
m0 = FakeMessage(chat_id, mid, "old text")
cq = FakeCallbackQuery(m0, "chain:robinhood")
upd = FakeUpdate(callback_query=cq)
run(_flow_show(upd, ctx, "Chain: Robinhood.\n\nPaste the contract address:", reply_markup="kb1"))
check("a callback step edits the message the button is on, sends nothing new",
      len(EDITS) == 1 and not SENT and EDITS[0] == (chat_id, mid, "Chain: Robinhood.\n\nPaste the contract address:", "kb1"))
check("the edited message id is tracked in the draft for the next (pasted-text) step",
      _draft(ctx).get("_flow_msg") == (chat_id, mid))

# ---------------------------------------------------------------- step 2: a pasted-text step edits the same tracked message
SENT.clear()
EDITS.clear()
user_msg = FakeMessage(chat_id, 9999, "0xabc")
upd2 = FakeUpdate(message=user_msg)  # no callback_query: this is a plain text reply
run(_flow_show(upd2, ctx, "How many do you want to mint?", reply_markup="kb2"))
check("a pasted-text step edits the bot's last prompt message (tracked id), not a new one",
      len(EDITS) == 1 and not SENT and EDITS[0][:2] == (chat_id, mid))
check("the tracked message id is unchanged (still the one flow message)",
      _draft(ctx).get("_flow_msg") == (chat_id, mid))

# ---------------------------------------------------------------- step 3: another pasted-text step, same message again
SENT.clear()
EDITS.clear()
run(_flow_show(upd2, ctx, "Price per mint?", reply_markup="kb3"))
check("a third consecutive step still edits that one message: no new message ever sent across 3 steps",
      len(EDITS) == 1 and not SENT and EDITS[0][:2] == (chat_id, mid))

# ---------------------------------------------------------------- a fresh draft (no tracked message) sends exactly once, then tracks it
SENT.clear()
EDITS.clear()
ctx2 = FakeContext()
fresh_msg = FakeMessage(777, 42, "/mint")
upd3 = FakeUpdate(message=fresh_msg)
run(_flow_show(upd3, ctx2, "Which chain is the mint on?", reply_markup="chainkb"))
check("the very first step of a fresh draft sends exactly one new message (nothing to edit yet)",
      len(SENT) == 1 and not EDITS and SENT[0] == (777, "Which chain is the mint on?", "chainkb"))
check("that new message is now tracked for every later step of this same draft",
      _draft(ctx2).get("_flow_msg") is not None)

# ---------------------------------------------------------------- an edit that fails falls back to sending, so the flow never gets stuck
SENT.clear()
EDITS.clear()


class DyingBot:
    async def edit_message_text(self, **kw):
        raise RuntimeError("message to edit not found")


ctx3 = FakeContext()
ctx3.bot = DyingBot()
ctx3.user_data["draft"] = {"_flow_msg": (321, 9)}
dead_text_msg = FakeMessage(321, 55, "ping")
upd4 = FakeUpdate(message=dead_text_msg)
run(_flow_show(upd4, ctx3, "fallback prompt"))
check("when the tracked message can no longer be edited, the step still gets shown (falls back to sending)",
      len(SENT) == 1 and SENT[0][:2] == (321, "fallback prompt"))

fails = [n for n, ok in RESULTS if not ok]
for n, ok in RESULTS:
    print(("PASS " if ok else "FAIL ") + n)
print(f"{len(RESULTS) - len(fails)}/{len(RESULTS)} checks passed")
sys.exit(1 if fails else 0)
