"""v2.19.3 checks: short /start + full /help, no real-looking example
link in user-facing text, and /addkey (validate, dedupe,
delete-first, never echo the key). Functions are lifted out of
mintbot.py with ast and run against fakes.
Run: python tests/test_v2193.py   (or set MINTBOT_DIR)."""
import ast, asyncio, os, re, sys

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


# ---- 1. /start is short, /help carries the full list, no leaked link
start_src = seg("cmd_start")
help_src = seg("cmd_help")
check("cmd_help exists as its own function", help_src is not None)
check("no real-looking example link in /start", "opensea.io/collection/" not in start_src.lower())
check("no real-looking example link in /help", "opensea.io/collection/" not in help_src.lower())
check("/start keeps the hub call", "_ui_send_hub(context, _chat_id_of(update), *_scr_home())" in start_src
      and "except Exception" in start_src)
check("/start text is short (no command list)", "/jobs" not in start_src and "/wallets" not in start_src)
check("/help carries the full command list, including the new one",
      all(cmd in help_src for cmd in ("/jobs", "/wallets", "/newwallet", "/fund", "/addkey", "/stats")))
check("/help's OpenSea example uses a placeholder, not a real-looking link",
      "<OpenSea collection link>" in help_src)
ba = seg("_build_app")
check("/help is registered to cmd_help, not cmd_start", 'CommandHandler("help", cmd_help)' in ba
      and 'CommandHandler("help", cmd_start)' not in ba)
check("/addkey is registered", 'CommandHandler("addkey", cmd_addkey)' in ba)
mint_err = seg("cmd_mint_oneline_opensea")
check("the one-line usage error's example is a placeholder too",
      "opensea.io/collection/" not in mint_err.lower() and "<OpenSea collection link>" in mint_err)
check("opensea_slug_from_link's docstring example uses a placeholder slug",
      "'my-collection' in seg('opensea_slug_from_link')")
check("the regex and behaviour of opensea_slug_from_link are unchanged",
      'r"opensea\\.io/collection/([a-z0-9][a-z0-9\\-_]*)"' in seg("opensea_slug_from_link"))

# ---- 2. add_wallet_from_key: validate, derive, dedupe, save, never raise
class FakeAcct:
    def __init__(self, key):
        self.key = key

    @property
    def address(self):
        return "0x" + self.key[-40:].upper()


class FakeEthAccount:
    @staticmethod
    def from_key(key):
        if "bad" in key:
            raise ValueError("bad key")
        return FakeAcct(key.replace("0x", ""))


class FakeWeb3:
    def __init__(self):
        self.eth = type("E", (), {"account": FakeEthAccount()})()


saved = {"wallets": []}


def fake_load_wallets():
    return [{"address": w["address"], "source": w.get("source", "generated"),
             "private_key": w["private_key"]} for w in saved["wallets"]]


def fake_load_generated():
    return list(saved["wallets"])


def fake_save_generated(wallets):
    if saved.get("refuse"):
        raise RuntimeError("wallets.json can't be read")
    saved["wallets"] = list(wallets)


ns = {"re": re, "Web3": FakeWeb3, "load_wallets": fake_load_wallets,
      "load_generated_wallets": fake_load_generated,
      "save_generated_wallets": fake_save_generated, "_ADDR_CACHE": {}}
lift(ns, "add_wallet_from_key")
add = ns["add_wallet_from_key"]

check("rejects a short / non-hex string", add("not-a-key")[0] is None
      and "doesn't look like" in add("not-a-key")[1])
check("error text never contains the bad input", "not-a-key" not in (add("not-a-key")[1] or ""))
GOOD = "a" * 64
w, err = add(GOOD)
check("a good key (no 0x) is accepted and saved", w is not None and err is None
      and saved["wallets"] and saved["wallets"][0]["private_key"] == "0x" + GOOD)
check("the saved record is tagged 'added'", saved["wallets"][0]["source"] == "added")
w2, err2 = add("0x" + GOOD)
check("adding the same key again is refused as a duplicate (0x prefix tolerated)",
      w2 is None and "already added" in err2 and len(saved["wallets"]) == 1)
w3, err3 = add("0x" + "b" * 64)
check("a second distinct key is accepted", w3 is not None and len(saved["wallets"]) == 2)


class RaisingAccount:
    @staticmethod
    def from_key(key):
        raise ValueError("bad")
ns["Web3"] = lambda: type("W", (), {"eth": type("E", (), {"account": RaisingAccount()})()})()
w4, err4 = add("c" * 64)
check("a key that fails to load is refused, not crashed", w4 is None and "could not be loaded" in err4)
saved["refuse"] = True
ns["Web3"] = FakeWeb3
w5, err5 = add("d" * 64)
check("an unreadable wallets.json refuses the save, doesn't raise",
      w5 is None and "Could not save" in err5)
saved["refuse"] = False

# ---- 3. cmd_addkey: owner + private chat gates, delete-before-validate, never echoes
events = []


class FakeMessage:
    def __init__(self, raise_on_delete=False):
        self.raise_on_delete = raise_on_delete

    async def delete(self):
        events.append("deleted")
        if self.raise_on_delete:
            raise Exception("delete failed")

    async def reply_text(self, text, **kw):
        events.append(("reply", text))


class FakeBot:
    async def send_message(self, chat_id=None, text=None, **kw):
        events.append(("sent", chat_id, text))


class FakeChat:
    def __init__(self, type_):
        self.id, self.type = 1, type_


class FakeUpdate:
    def __init__(self, chat_type, args):
        self.message = FakeMessage()
        self.effective_chat = FakeChat(chat_type)
        self.effective_user = type("U", (), {"id": 42})()
        self._args = args


class FakeContext:
    def __init__(self, args):
        self.args = args
        self.bot = FakeBot()


async def owner_ok(update):
    return True


async def owner_stranger(update):
    return False


addkey_ns = dict(ns, asyncio=asyncio, print=lambda *a, **k: None,
                 _redact_urls_in_text=lambda t: t, load_wallets=fake_load_wallets,
                 _short_addr=lambda a: a[:6] + "...", _owner_only=owner_ok,
                 add_wallet_from_key=add)
addkey_ns["Update"] = addkey_ns["ContextTypes"] = type("X", (), {"DEFAULT_TYPE": None})
lift(addkey_ns, "cmd_addkey")

events.clear()
saved["wallets"] = []
upd = FakeUpdate("private", ["e" * 64])
run(addkey_ns["cmd_addkey"](upd, FakeContext(["e" * 64])))
check("good key: message deleted before any reply is sent",
      events[0] == "deleted" and any(ev[0] == "sent" and ev[1] == 1 for ev in events[1:]))
check("the confirmation never contains the key", not any("e" * 20 in str(ev) for ev in events))
check("the confirmation names the wallet number and a short address",
      any(isinstance(ev, tuple) and ev[0] == "sent" and "Wallet 1" in ev[2] for ev in events))

events.clear()
upd2 = FakeUpdate("group", ["f" * 64])
run(addkey_ns["cmd_addkey"](upd2, FakeContext(["f" * 64])))
check("refused outside a private chat: nothing deleted, key never touched",
      events == [("reply", events[0][1])] and "private chat" in events[0][1]
      and len(saved["wallets"]) == 1)

events.clear()
upd3 = FakeUpdate("private", [])
run(addkey_ns["cmd_addkey"](upd3, FakeContext([])))
check("no key given: usage shown, nothing deleted (nothing secret to delete)",
      events == [("reply", events[0][1])] and "Usage" in events[0][1])

events.clear()
addkey_ns2 = dict(addkey_ns, _owner_only=owner_stranger)
lift(addkey_ns2, "cmd_addkey")
run(addkey_ns2["cmd_addkey"](FakeUpdate("private", ["g" * 64]), FakeContext(["g" * 64])))
check("a non-owner is ignored entirely", events == [] and len(saved["wallets"]) == 1)

events.clear()
upd4 = FakeUpdate("private", ["1" * 64])
upd4.message = FakeMessage(raise_on_delete=True)
run(addkey_ns["cmd_addkey"](upd4, FakeContext(["1" * 64])))
check("a failed delete doesn't stop the key from being added",
      any(ev[0] == "sent" and "Wallet" in ev[2] for ev in events if isinstance(ev, tuple))
      and len(saved["wallets"]) == 2)

events.clear()
addkey_ns3 = dict(addkey_ns)
addkey_ns3["add_wallet_from_key"] = lambda k: (None, "That wallet is already added (wallet 1).")
lift(addkey_ns3, "cmd_addkey")
run(addkey_ns3["cmd_addkey"](FakeUpdate("private", ["i" * 64]), FakeContext(["i" * 64])))
check("a duplicate key is reported, still deleted first",
      events[0] == "deleted" and any("already added" in str(ev) for ev in events))

# ---- 4. /showkey and the wallet screen explain "added" correctly
ns4 = {"re": re}
lift(ns4, "_scr_wkey", "_scr_wallet")
ns4["load_wallets"] = lambda: [{"address": "0x" + "a" * 40, "source": "added", "alias": None}]
ns4["wallet_label"] = lambda ws, w: "wallet 1"
ns4["_short_addr"] = lambda a: a[:6] + "..."
ns4["H"] = lambda t: t
ns4["_wallet_parts"] = lambda i, w: (i, w["address"][-4:])
ns4["_btn"] = lambda label, *p: type("B", (), {"text": label, "callback_data": ":".join(map(str, p))})()
ns4["_nav"] = lambda **k: [[]]
ns4["InlineKeyboardButton"] = lambda *a, **k: None
ns4["CopyTextButton"] = None
w_added = {"address": "0x" + "a" * 40, "source": "added"}
text, rows = ns4["_scr_wkey"](1, w_added)
check("added wallet's key screen explains it won't be shown back, no env/host wording",
      "won't show its key back" in text and "Environment tab" not in text)
check("the added wallet's key screen offers no 'show it' button", "wkeyok" not in str(rows))
w_text, w_rows = ns4["_scr_wallet"](1, w_added)
check("the wallets screen never offers Show key for an added wallet",
      not any("wkey" in str(getattr(b, "callback_data", "")) for row in w_rows for b in row))

fails = [n for n, ok in RESULTS if not ok]
for n, ok in RESULTS:
    print(("PASS " if ok else "FAIL ") + n)
print(f"{len(RESULTS) - len(fails)}/{len(RESULTS)} checks passed")
sys.exit(1 if fails else 0)
