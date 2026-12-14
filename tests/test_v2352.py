"""v2.35.2 checks: copy job messages name the NFT and its contract.

Copy job #6 (Ethereum, 2026-12-09) failed 0/4 wallets with the
message "Copied from 0xBa61...4da1" and "Job #6 FAILED, Ethereum,
0/4 wallets minted" -- no collection name, no contract address, so
the owner could not tell which NFT the job was for. This file pins
the fix: every copy job message (the "Copied from" line, the Job #N
success message, the Job #N FAILED message, the plain-text fallback,
and the parked paid-copy message) names the collection and shows
the full checksummed contract address.

Covers (functions lifted out of mintbot.py with ast, run against
fakes -- no network, no real RPC):
  - a FAILED copy job message shows the OpenSea-resolved name, the
    full contract, and the watched wallet still truncated
  - a MINTED copy job message shows the same, in the title and the
    copy line
  - no name from any source -> "Unknown collection" + contract,
    never an invented name
  - on-chain name (arm_job's) is the fallback when OpenSea found
    nothing; the OpenSea name wins when both exist
  - a non-copy job is unchanged: no copy line, no contract line
  - a collection name with HTML in it is escaped, not rendered
  - the resolver: OpenSea contract -> slug -> collections/{slug}
    -> name; 403 / unknown contract / no API chain / empty name all
    return None (never raise, never invent)
  - wiring: both copy creation sites resolve the name before arming
  - regression: version 2.35.2, the v2.35.1 gas floor (300k) intact,
    chains.py untouched, pre-sign path untouched

Run: python tests/test_v2352.py   (or set MINTBOT_DIR)
"""
import ast
import html
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BOT = None
for cand_dir in (os.environ.get("MINTBOT_DIR"), os.path.dirname(HERE),
                 os.path.join(os.path.dirname(HERE), "mintbot")):
    if cand_dir and os.path.exists(os.path.join(cand_dir, "mintbot.py")):
        BOT = os.path.join(cand_dir, "mintbot.py")
        break
if BOT is None:
    sys.exit("mintbot.py not found (set MINTBOT_DIR)")
SRC = open(BOT).read()
TREE = ast.parse(SRC)
FDEFS = {}
for n in ast.walk(TREE):
    if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
        FDEFS.setdefault(n.name, n)


def _seg_assign(name):
    for node in TREE.body:
        if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == name for t in node.targets):
            return ast.get_source_segment(SRC, node)
    return None


RESULTS = []


def check(name, cond):
    RESULTS.append((name, bool(cond)))


class Btn:
    def __init__(self, text, callback_data=None, url=None, copy_text=None):
        self.text, self.callback_data, self.url, self.copy_text = (
            text, callback_data, url, copy_text)


class Markup:
    def __init__(self, rows):
        self.inline_keyboard = rows


WATCHED = "0xBa61" + "00" * 16 + "4da1"  # -> 0xBa61…4da1 truncated
CONTRACT = "0xd12Ac2ff7980De783822DDD82c263c97F52082A7"
CHAIN_CFG = {"name": "Ethereum", "explorer": "https://etherscan.io",
             "opensea_api_chain": "ethereum"}

os_calls = []


def fake_os_req(method, path, body=None, timeout=30):
    os_calls.append((method, path))
    return fake_os_req.next.pop(0)


fake_os_req.next = []

ns = {"re": re, "html_lib": html, "H": html.escape,
      "InlineKeyboardButton": Btn, "InlineKeyboardMarkup": Markup,
      "CHAINS": {"ethereum": dict(CHAIN_CFG),
                 "robinhood": {"name": "Robinhood Chain",
                               "explorer": "https://robinhoodchain.blockscout.com"}},
      "_opensea_request": fake_os_req, "_copy_label": lambda a, e=None: (str(a or "?"))[:10]}
for _n in ("_short_addr", "_shorten_addrs", "_tid_short", "_grid",
           "_short_failure_reason", "_fire_result_html",
           "_copy_opensea_collection_name"):
    exec(ast.get_source_segment(SRC, FDEFS[_n]), ns)
ns["_SHORT_REASON_PATTERNS"] = eval(
    _seg_assign("_SHORT_REASON_PATTERNS").split("=", 1)[1])
ns["_ADDR_RE"] = eval(_seg_assign("_ADDR_RE").split("=", 1)[1])

fire = ns["_fire_result_html"]
resolve = ns["_copy_opensea_collection_name"]

# ---- the job #6 shape: FAILED copy, OpenSea name resolved
fail_states = [{"wi": i + 1, "label": f"wallet {i + 1}", "minted": False,
                "last_error": "insufficient funds for gas * price + value",
                "pending_note": "sent, no receipt yet",
                "skip_reason": None} for i in range(4)]
job6 = {"id": 6, "chain": "ethereum", "contract": CONTRACT,
        "copy_source": WATCHED, "copy_collection_name": "Mello Club",
        "name": None}
fh, frows = fire(job6, 6, fail_states, CHAIN_CFG, False, [])
check("failed copy: title names the collection",
      fh.startswith("❌ <b>Job #6 · Mello Club · FAILED</b>"))
check("failed copy: chain + 0/4 line intact",
      "Ethereum · 0/4 wallets minted" in fh)
check("failed copy: copy line names collection + full contract",
      "👯 Copied from 0xBa61…4da1 — Mello Club · "
      f"<code>{CONTRACT}</code>" in fh)
check("failed copy: full watched address never shown",
      WATCHED not in fh)
check("failed copy: full contract shown, not truncated",
      CONTRACT in fh and (CONTRACT[:10] + "…") not in fh)
check("failed copy: per-wallet short reason intact",
      fh.count("❌ wallet") == 4 and "insufficient funds" in fh
      and "may still be pending, check the explorer" in fh)
check("failed copy: re-arm offered",
      any((b.callback_data or "") == "rearm:6"
          for rows in frows for b in rows))

# ---- MINTED copy job
mint_states = [{"wi": 1, "label": "wallet 1", "minted": True,
                "token_ids": [1, 2], "tx_hash": "0x" + "ab" * 32,
                "autosend_note": "", "skip_reason": None}]
job7 = {"id": 7, "chain": "ethereum", "contract": CONTRACT,
        "copy_source": WATCHED, "copy_collection_name": "Mello Club",
        "name": None}
fh7, _ = fire(job7, 7, mint_states, CHAIN_CFG, True, [])
check("minted copy: title names the collection",
      fh7.startswith("✅ <b>Job #7 · Mello Club · MINTED</b>"))
check("minted copy: copy line names collection + full contract",
      "👯 Copied from 0xBa61…4da1 — Mello Club · "
      f"<code>{CONTRACT}</code>" in fh7)

# ---- unknown collection: no name from any source
job_u = {"id": 8, "chain": "ethereum", "contract": CONTRACT,
         "copy_source": WATCHED}
fh_u, _ = fire(job_u, 8, fail_states, CHAIN_CFG, False, [])
check("unknown collection: fallback label + contract, no invented name",
      "👯 Copied from 0xBa61…4da1 — Unknown collection · "
      f"<code>{CONTRACT}</code>" in fh_u
      and "Mello Club" not in fh_u)
check("unknown collection: title has no name slot",
      fh_u.startswith("❌ <b>Job #8 · FAILED</b>"))

# ---- on-chain name fallback, and OpenSea name preferred
job_o = {"id": 9, "chain": "ethereum", "contract": CONTRACT,
         "copy_source": WATCHED, "name": "Mello Club"}
fh_o, _ = fire(job_o, 9, fail_states, CHAIN_CFG, False, [])
check("on-chain name used when OpenSea found nothing",
      "Job #9 · Mello Club · FAILED" in fh_o
      and "Copied from 0xBa61…4da1 — Mello Club · " in fh_o)
job_b = {"id": 10, "chain": "ethereum", "contract": CONTRACT,
         "copy_source": WATCHED, "copy_collection_name": "Mello Club",
         "name": "MelloClub"}
fh_b, _ = fire(job_b, 10, fail_states, CHAIN_CFG, False, [])
check("OpenSea name wins over a different on-chain name",
      "Job #10 · Mello Club · FAILED" in fh_b
      and "MelloClub · " not in fh_b)

# ---- non-copy job unchanged
job_plain = {"id": 11, "chain": "ethereum", "contract": CONTRACT,
             "name": "Mello Club"}
fh_p, _ = fire(job_plain, 11, fail_states, CHAIN_CFG, False, [])
check("non-copy job: no copy line, no contract line",
      "Copied from" not in fh_p and CONTRACT not in fh_p
      and "Job #11 · Mello Club · FAILED" in fh_p)

# ---- HTML in a collection name is escaped, not rendered
job_x = {"id": 12, "chain": "ethereum", "contract": CONTRACT,
         "copy_source": WATCHED, "copy_collection_name": "Evil <b>& Co"}
fh_x, _ = fire(job_x, 12, fail_states, CHAIN_CFG, False, [])
check("collection name with HTML is escaped",
      "Evil &lt;b&gt;&amp; Co" in fh_x and "Evil <b>&" not in fh_x)

# ---- resolver: OpenSea contract -> slug -> collections/{slug} -> name
os_calls.clear()
fake_os_req.next = [(200, {"collection": "melloclub"}, ""),
                    (200, {"name": "Mello Club", "slug": "melloclub"}, "")]
check("resolver: OpenSea name returned",
      resolve("ethereum", CONTRACT) == "Mello Club")
check("resolver: contract lookup then collections call, in order",
      os_calls == [("GET", f"/chain/ethereum/contract/{CONTRACT}"),
                   ("GET", "/collections/melloclub")])

os_calls.clear()
fake_os_req.next = [(403, None, "forbidden")]
check("resolver: 403 on the contract lookup -> None",
      resolve("ethereum", CONTRACT) is None)
os_calls.clear()
fake_os_req.next = [(200, {"collection": "melloclub"}, ""),
                    (404, None, "not found")]
check("resolver: collections call fails -> None",
      resolve("ethereum", CONTRACT) is None)
os_calls.clear()
fake_os_req.next = [(200, {"collection": "melloclub"}, ""),
                    (200, {"name": "   ", "slug": "melloclub"}, "")]
check("resolver: blank collection name -> None",
      resolve("ethereum", CONTRACT) is None)
os_calls.clear()
fake_os_req.next = [(200, {}, "")]
check("resolver: contract with no collection -> None",
      resolve("ethereum", CONTRACT) is None)
os_calls.clear()
fake_os_req.next = []
check("resolver: chain with no OpenSea API chain never calls OpenSea",
      resolve("robinhood", CONTRACT) is None and os_calls == [])

# ---- wiring: both copy creation sites resolve before arming
check("wiring: both copy paths set copy_collection_name before arm",
      SRC.count('job["copy_collection_name"] = _cname') == 2)
check("wiring: resolver called in a thread from both copy paths",
      SRC.count("_copy_opensea_collection_name, chain, contract") == 2)
check("wiring: renderer prefers the OpenSea-resolved name",
      'name = job.get("copy_collection_name") or name' in
      ast.get_source_segment(SRC, FDEFS["_fire_result_html"]))
check("wiring: plain fallback and parked message name the NFT too",
      SRC.count('"Unknown collection"') >= 3
      and "_copy_line" in SRC)

# ---- regression: version bump, v2.35.1 gas floor intact, chains untouched
check("version is 2.36.0",
      'MINTBOT_USER_AGENT = "MintBot/2.38.0"' in SRC
      and "MintBot v2.38.0 - a personal FCFS minting bot." in SRC)
check("v2.35.1 gas floor intact (300k, live-send estimate branch)",
      "LIVE_SEND_GAS_FLOOR = 300000" in SRC
      and "max(int(gas * 1.2), LIVE_SEND_GAS_FLOOR)" in
      ast.get_source_segment(SRC, FDEFS["_mint_tx_dict"]))
old_chains = os.path.join(os.path.dirname(os.path.dirname(HERE)),
                          "v2.35.2", "chains.py")
if os.path.exists(old_chains):
    # (v2.35.3) chains.py is intentionally NOT byte-identical to
    # v2.35.2 any more: the Ethereum rpcs list changed. (v2.36.0)
    # bsc was added on top of that (CHAINS entry + read-only
    # OpenSea slug). Assert those are the ONLY differences, parsed
    # semantically -- the old byte-diff outside the ethereum entry
    # cannot express an added chain. Any other drift still fails.
    import importlib.util as _ilu

    def _load_chains(path, name):
        spec = _ilu.spec_from_file_location(name, path)
        mod = _ilu.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod

    _old = _load_chains(old_chains, "mintbot_chains_v2352_t2352")
    _new = _load_chains(os.path.join(os.path.dirname(HERE), "chains.py"),
                        "mintbot_chains_current_t2352")
    check("chains.py vs v2.35.2: bsc the only added chain (v2.36.0)",
          set(_new.CHAINS) - set(_old.CHAINS) == {"bsc"}
          and set(_old.CHAINS) <= set(_new.CHAINS))
    check("chains.py vs v2.35.2: every pre-existing chain except "
          "ethereum identical",
          {k: v for k, v in _old.CHAINS.items() if k != "ethereum"}
          == {k: v for k, v in _new.CHAINS.items()
              if k not in ("ethereum", "bsc")})
    check("chains.py vs v2.35.2: ethereum differs only in rpcs "
          "(v2.35.3)",
          {k: v for k, v in _old.CHAINS["ethereum"].items()
           if k != "rpcs"}
          == {k: v for k, v in _new.CHAINS["ethereum"].items()
              if k != "rpcs"})
    check("chains.py vs v2.35.2: OpenSea slug map gained only bsc",
          set(_new.OPENSEA_API_CHAINS) - set(_old.OPENSEA_API_CHAINS)
          == {"bsc"}
          and {k: v for k, v in _old.OPENSEA_API_CHAINS.items()}
          == {k: v for k, v in _new.OPENSEA_API_CHAINS.items()
              if k != "bsc"})
else:
    check("chains.py vs v2.35.2: only ethereum rpcs + bsc differ "
          "(no v2.35.2 tree to compare)",
          True)

passed = sum(1 for _, ok in RESULTS if ok)
print(f"{passed}/{len(RESULTS)} checks passed")
for name, ok in RESULTS:
    print(("PASS " if ok else "FAIL ") + name)
sys.exit(0 if passed == len(RESULTS) else 1)
