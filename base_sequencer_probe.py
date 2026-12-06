"""Base sequencer re-probe -- MintBot v2.29.0, Phase A.

Re-probe https://mainnet-sequencer.base.org FROM THE FRANCE BOX
(plugged.host), not from this VM. The 2026-11-16 failure (closed
the connection without a response) was a probe from THIS VM, so it
proves nothing about the France box -- the bot runs there, so the
France box is the only probe that matters.

Phase A ONLY (this script): read + connect behaviour. No funds
needed, nothing is sent, nothing is signed. It asks the sequencer
for eth_chainId and eth_blockNumber and reports exactly what
happens: answers, closes the connection, times out, or rejects.

Phase B is NOT in this script: a send test through the sequencer,
then flipping send_only_enabled True for Base in chains.py, behind
the SAME fallback logic Robinhood uses (sequencer rejects or is
unavailable -> the other RPCs take over). Phase B stays BLOCKED
until a Base wallet is funded -- wallets 1/2/3 all hold 0 Base gas.
See BASE_SEQUENCER_REPROBE.md for the Phase B steps.

Run on the France box, in the MintBot folder:
    python3 base_sequencer_probe.py

Exit code 0 = the sequencer answered reads (Phase A PASS -- still
does NOT enable it; Phase B is a separate, funded step). Exit code
1 = it did not answer (leave send_only_enabled False, report what
happened).
"""
import json
import sys
import time
import urllib.error
import urllib.request

SEQUENCER_URL = "https://mainnet-sequencer.base.org"
TIMEOUT_SECS = 10
# A browser User-Agent: some endpoints 403 Python's default UA.
USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36"


def jsonrpc(method, params=None):
    payload = json.dumps({
        "jsonrpc": "2.0", "id": 1, "method": method,
        "params": params or [],
    }).encode()
    req = urllib.request.Request(
        SEQUENCER_URL, data=payload, method="POST",
        headers={"Content-Type": "application/json",
                 "User-Agent": USER_AGENT})
    t0 = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_SECS) as r:
            raw = r.read().decode("utf-8", errors="replace")
            ms = int((time.monotonic() - t0) * 1000)
            return True, ms, json.loads(raw)
    except urllib.error.HTTPError as e:
        ms = int((time.monotonic() - t0) * 1000)
        try:
            body = e.read().decode("utf-8", errors="replace")[:200]
        except Exception:
            body = ""
        return False, ms, f"HTTP {e.code}: {body}"
    except Exception as e:
        ms = int((time.monotonic() - t0) * 1000)
        return False, ms, f"{type(e).__name__}: {e}"


def main():
    print(f"Probing {SEQUENCER_URL} (Phase A: reads only, nothing sent)")
    ok_all = True
    for method in ("eth_chainId", "eth_blockNumber"):
        ok, ms, data = jsonrpc(method)
        if ok and isinstance(data, dict) and "result" in data:
            print(f"  {method}: OK in {ms}ms -> {data['result']}")
            if method == "eth_chainId" and data["result"] != "0x2105":
                print("  !! chainId is not Base (0x2105 = 8453) -- "
                      "wrong chain, treat as FAIL")
                ok_all = False
        else:
            print(f"  {method}: FAIL in {ms}ms -> {data}")
            ok_all = False
    if ok_all:
        print("Phase A PASS: the sequencer answers reads from this box.")
        print("This does NOT enable it. Phase B (funded send test) is "
              "still required -- see BASE_SEQUENCER_REPROBE.md.")
        return 0
    print("Phase A FAIL: the sequencer did not answer reads from this "
          "box. Leave send_only_enabled False for Base and report "
          "the exact output above.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
