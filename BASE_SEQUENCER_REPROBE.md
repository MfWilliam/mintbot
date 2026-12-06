# Base sequencer re-probe — MintBot v2.29.0

## Why

`chains.py` lists `https://mainnet-sequencer.base.org` under Base's
`send_only_rpcs` with `send_only_enabled: False`. The comment says
it "closed the connection without a response when probed from this
VM on 2026-11-16". That probe ran from the dev VM, not from the
France box (plugged.host) where the bot actually runs. The France
box may behave differently, so the 2026-11-16 failure is evidence,
not a verdict.

## Phase A — re-probe from the France box (do this now, no funds needed)

1. Copy `base_sequencer_probe.py` to the France box, into the
   MintBot folder (same folder as `mintbot.py`).
2. Run it there:
   `python3 base_sequencer_probe.py`
3. Record the exact output (which calls answered, latency, and any
   error text) and send it back. Do NOT change `chains.py` yet.

- **Phase A PASS** (both `eth_chainId` → `0x2105` and
  `eth_blockNumber` answer): the sequencer answers reads from the
  France box. This still does **not** enable it — go to Phase B.
- **Phase A FAIL** (closes the connection, no response, timeout, or
  wrong chain): leave `send_only_enabled: False` and report exactly
  what happened. Do NOT enable it blindly.

## Phase B — send test, then enable (BLOCKED until a Base wallet is funded)

Wallets 1, 2 and 3 all hold **0 gas on Base**, so no send test is
possible until the owner funds a Base wallet with a small amount of ETH
(enough for one test mint's gas — the owner decides the amount).

1. Fund one Base wallet (any of the three mint wallets).
2. Run a real send through the sequencer and confirm it lands:
   the simplest honest test is a real free Base mint job (or a
   tiny self-send from the funded wallet) with the sequencer as
   the broadcast target, then check the tx on Basescan.
3. Only after a successful send test, set `send_only_enabled: True`
   for Base in `chains.py`. It sits behind the SAME fallback logic
   Robinhood uses (`_send_only_rpcs` + `_broadcast_rpcs` in
   `mintbot.py`): if the sequencer rejects or is unavailable, the
   other RPCs take over — no job ever dies because the sequencer
   is down.
4. No changes to Base's read RPCs, tip defaults, or fee logic. The
   sequencer is send-only (blast); reads stay on the existing RPCs.

## What NOT to do

- Do not enable the sequencer from this VM's probe result, in
  either direction. Only the France-box probe counts.
- Do not enable it on a Phase A pass alone. A read answer is not a
  send test.
- Do not "test" it by flipping the flag and hoping a live mint
  works. The send test comes first, on a funded wallet, with
  the owner's say-so.
