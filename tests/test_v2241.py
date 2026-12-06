"""v2.24.1 check: Base's own chain-level default priority fee is now
2.0 gwei (was implicitly 0.1 via the missing-key fallback), set in
chains.py per the owner's decision -- Base orders transactions by
priority fee within each block, so the old flat default tuned for
arrival-order chains (Robinhood) simply lost races there.

Run: python tests/test_v2241.py   (or set MINTBOT_DIR)
"""
import ast
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BOT_DIR = None
for cand in (os.environ.get("MINTBOT_DIR"), os.path.dirname(HERE),
             os.path.join(os.path.dirname(HERE), "mintbot")):
    if cand and os.path.exists(os.path.join(cand, "mintbot.py")):
        BOT_DIR = cand
        break
if BOT_DIR is None:
    sys.exit("mintbot.py not found (set MINTBOT_DIR)")

CHAINS_SRC = open(os.path.join(BOT_DIR, "chains.py")).read()
MINTBOT_SRC = open(os.path.join(BOT_DIR, "mintbot.py")).read()
RESULTS = []


def check(name, cond):
    RESULTS.append((name, bool(cond)))


# Load chains.py for real (it's plain data, no unsafe top-level
# imports beyond what it needs) to read the actual CHAINS dict,
# rather than regex-scraping the source.
ns = {"__name__": "chains_under_test"}
exec(compile(CHAINS_SRC, "chains.py", "exec"), ns)
CHAINS = ns["CHAINS"]

check("Base has an explicit priority_fee_gwei key now (not relying "
      "on the missing-key 0.1 fallback any more)",
      "priority_fee_gwei" in CHAINS["base"])
check("Base's new default is exactly 2.0 gwei, per the owner's decision",
      CHAINS["base"]["priority_fee_gwei"] == 2.0)
check("Robinhood is UNCHANGED -- it orders first-come-first-served, "
      "so it correctly has no explicit override (falls back to 0.1)",
      "priority_fee_gwei" not in CHAINS["robinhood"])
check("Ethereum's own existing 1.0 gwei default is untouched",
      CHAINS["ethereum"].get("priority_fee_gwei") == 1.0)
check("Arbitrum, HyperEVM and Ink were not touched by this change "
      "(no priority_fee_gwei added where none existed before)",
      all("priority_fee_gwei" not in CHAINS[c]
          for c in ("arbitrum", "hyperevm", "ink") if c in CHAINS))

# Confirm the live fee-building function actually picks this up
# (not just that the dict has the right key) -- lift _fees_from_history
# straight from mintbot.py and run it against the real CHAINS.
TREE = ast.parse(MINTBOT_SRC)
F = {}
for n in ast.walk(TREE):
    if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
        F.setdefault(n.name, n)


class FakeWeb3Static:
    @staticmethod
    def to_wei(value, unit):
        assert unit == "gwei"
        return int(round(float(value) * 1_000_000_000))


ns2 = {"CHAINS": CHAINS, "Web3": FakeWeb3Static}
exec(ast.get_source_segment(MINTBOT_SRC, F["_fees_from_history"]), ns2)
fees_from_history = ns2["_fees_from_history"]

base_fees = fees_from_history(1_000_000_000, "base", attempt=0)
check("the real fee-building function reads Base's new 2.0 gwei "
      "default end to end (not just present in the data file)",
      base_fees["maxPriorityFeePerGas"] == 2_000_000_000)

robinhood_fees = fees_from_history(1_000_000_000, "robinhood", attempt=0)
check("Robinhood still gets the old 0.1 gwei fallback through the "
      "same function, confirming no cross-chain bleed from this change",
      robinhood_fees["maxPriorityFeePerGas"] == 100_000_000)

tip_override = fees_from_history(1_000_000_000, "base", attempt=0,
                                 tip_override_wei=5_000_000_000)
check("a per-job --tip (v2.24.0) still overrides Base's new chain "
      "default exactly as it overrode the old one -- the two "
      "features compose correctly, neither broke the other",
      tip_override["maxPriorityFeePerGas"] == 5_000_000_000)

fails = [n for n, ok in RESULTS if not ok]
for n, ok in RESULTS:
    print(("PASS " if ok else "FAIL ") + n)
print(f"{len(RESULTS) - len(fails)}/{len(RESULTS)} checks passed")
sys.exit(1 if fails else 0)
