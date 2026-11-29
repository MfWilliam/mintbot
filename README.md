# MintBot — a first-come-first-served minting bot for Telegram

Tell it about a mint over Telegram and it prepares the transaction
ahead of time, then submits it the moment the mint opens. No browser
clicking, no waiting on a mint page. Whether the mint lands still
depends on the chain's sequencer, network latency, transaction
validity, and available supply.

## Code and tests

The bot is one Python file (`mintbot.py`) plus `chains.py` for the
chain list. The tests live in `tests/`, one file per release, and
each one prints its own pass/fail count at the bottom. Run one
from the repo root:

```
python tests/test_v2193.py
```

A release is one commit, and the changelog below is the release
history.

## Multi-wallet (v2.7+)

One job can fire once from **each** mint wallet, so a 1-per-wallet
mint becomes one per wallet you have. Two ways to add wallets:

- **Bot generates one (safest):** send `/newwallet` to the bot. It
  makes a fresh wallet on the host and shows you only its address.
  Fund that address with a little gas on the chain you want to mint
  on. Its key is stored on the host only. Back it up with
  `/showkey <n>`, save it somewhere safe, then delete that message.
- **A wallet you already own:** add its key to `EXTRA_PRIVATE_KEYS`
  (comma-separated) in `.env` on your laptop, or in the host's
  Environment tab. Never paste a key in a Telegram chat. The one
  exception is `/showkey`, which shows a bot-generated wallet's key
  once so you can back it up — save it somewhere safe, then delete
  that message. Never paste or import your main wallet's key
  anywhere in this bot, in any field.

`/wallets` lists them all, `/balance` shows every wallet's balance on
every chain, and `/send` finds whichever wallet holds an NFT and moves
it to your main wallet.

## Picking wallets per mint (v2.8)

A job does **not** have to use every wallet. When you schedule a mint
the bot asks which wallets it should use: send `all`, or numbers like
`1,2`. In one line: `/mint robinhood 0xABC... 1 0 2026-11-15T18:00
--wallets 1,2`. Most mints only need one wallet; save the rest for
the 1-per-wallet drops where each extra wallet is an extra NFT.

Give a wallet a nickname with `/rename <n> <name>` (stored in
`aliases.json` next to `wallets.json`). `/rename <n>` with no name
clears it. Nicknames show up in `/wallets`, in the confirm screen,
and in the mint result, so you can tell wallets apart at a glance.

## Start-time warning (v2.9)

When you arm a job the bot reads the drop's on-chain start time. If
your job fires before the drop opens, it says so right in the armed
message, with the exact second the drop opens and a time to re-arm
for. This catches the samali miss: a job set for 23:04 against a drop
that opens at 23:04:56. Rule of thumb stays the same: set the job
1-2 minutes after the announced start, never before it.

Two warnings: a generated wallet only exists on the host. If the host
deployment is ever deleted (e.g. you miss the Bot-Hosting renewal and
the grace period runs out), that wallet is gone with it, so keep only
gas money in it and back the key up with `/showkey`. And never use
your main wallet's key anywhere in this bot, in any field. The
`/showkey` exception above is the only time a key ever appears in a
chat, and only for a bot-generated wallet, once, so you can back it up.

## Collection names on jobs (v2.13)

Every job now shows the collection name, not just the contract
address, because nobody can memorise 0x addresses. When a job is
armed the bot reads name() off the NFT contract and stores it, so the
armed message, /jobs, the /confirm reply and the fired result all say
e.g. "Job #1 (samali)". Jobs armed before v2.13 get their name filled
in the first time you run /jobs after updating. If a contract has no
name(), the job just shows the address like before.

## Wait for open (v2.14)

A job no longer has to fire at a fixed clock time. In the guided
flow, after the start time, the bot asks: fire at your time, or wait
for the drop to open? Waiting means it checks the drop on-chain
every 2 seconds from your start time and fires the moment the exact
mint call stops reverting, up to 10 minutes past the drop's on-chain
start time. Since v2.16.2, when the drop's on-chain start time is
known, the bot also tries the exact mint call right at that second
instead of only noticing the open on a later poll; if that try
still fails (the bot's clock and the chain can differ by about a
second), it just keeps polling every 2 seconds. If the drop never opens, the job fails without sending
anything, so no gas is wasted on a revert. In one line:
`/mint robinhood 0xABC... 1 0 2026-11-15T18:00 --wait-open`

This fixes the samali miss for good: a job set for 23:04 against a
drop that opens at 23:04:56 now waits those 56 seconds instead of
firing into a closed drop. The start-time warning (v2.9) still shows
when you arm, as a heads-up. Set the job for about a minute before
the announced open; the bot watches from there.

One limit, now lifted in v2.15: this used to work for public drops
only, because an allowlist / GTD mint needs a merkle proof the bot
does not have. Since v2.15 the bot asks OpenSea to build the mint
for allowlist stages instead, so waiting works for those too (see
"Allowlist mints (v2.15)" above). Public is what most of the bot's
mints are.

v2.14.1: the start-time warning no longer tells a waiting job to
cancel and re-arm; it just notes when the drop opens on-chain.

## What's new in v2.15.1

Three things, all from the Asperites miss and the OpenSea flow.

**Wait-for-open actually waits (the Asperites fix).** On Nov 14 the
bot watched Asperites' 60-second public window until 23:10 and
reported it "never opened", while 1,274 real mints landed. Two bugs:
the sim treated an RPC that never answered as a closed drop, and the
deadline was built from the drop's start time as armed, so when the
owner moved the window after arming, the bot waited for a window
that no longer existed. Fixed: the sim now tells apart a revert
(drop closed) from a transport failure (RPC never answered); the
wait loop re-reads the SeaDrop drop every 15 polls and moves the
deadline if the owner moved the window, fails fast if the drop was
zeroed, and fails over to the next RPC after five straight transport
failures; and at launch the bot re-reads the drop and rebuilds the
mint call from the current fee recipient. A free job can never
silently become paid: if the price rose after arming, the armed
call is left alone and the sim fails instead of firing.

**Stage start time button.** In the guided OpenSea flow, the time
step now offers "Use stage time (10:03 WAT)" when the picked stage
has a start time. It sets the job's start to the stage's start and
continues to the wait-mode step as normal. Manual entry is
unchanged: In 5 / 15 / 30 min and Custom time are all still there.
If the stage already opened, the button starts watching now.

**/start is readable.** The help text is rewritten: short lines,
blank lines between sections, same information, about 150 fewer
characters. Nothing was dropped: both /mint examples, all flags,
the OpenSea note, and all nine commands are still there.

## What's new in v2.16

Four things, all asked for after the OPEN BOTS GTD job failed on
Nov 15 because wallet 1 was not on the allowlist.

**/history.** Finished jobs are no longer invisible: `/history`
lists them, most recent first, up to 10. Each line shows the job
number, collection name, status, when it fired, and the result:
the token id and tx hash when it minted, the failure reason when
it did not. `/jobs` still shows only jobs waiting to fire.
Finished jobs are kept in `jobs.json`, but pruned to the 50 most
recent, so the file cannot grow forever on the free host.

**Re-arm button.** When a job fails, its message now has a
"🔁 Re-arm this job" button. Tap it and the bot re-creates the
same job (same contract, chain, qty, price, mode, wallets,
wait-for-open, and the OpenSea slug and stage when it was an
allowlist mint) and re-runs preflight. If the old start time is
still in the future it is reused; if it is past, the bot asks for
a new start time with the normal time step. If a live job for the
same contract already exists, you get the duplicate warning
instead of a second job.

**Duplicate warning.** Arming a second job for a mint you already
have armed is usually a mistake (the samali job was once armed
twice at the wrong time). At arm time the bot now checks: in the
guided flow it shows the existing job (number, status, start
time) and asks "Arm anyway / Cancel new one" before doing
anything; one-line `/mint` warns in the armed message and still
arms. A different contract or a different chain never triggers it.

**Chain auto-detect.** Paste a bare contract address and the bot
checks all six chains for code at once, in one quick check (no
polling, nothing running in the background). If exactly one chain
has the contract, it uses that chain automatically, even if you
tapped a different one in step 1, and tells you which one it
found. If several have it, you pick from buttons. If none has it,
you get a plain "no code on any chain" message instead of a job
preflight will refuse. OpenSea links are unaffected: the drop's
own chain still wins. If the checks all fail to reach an RPC, the
bot falls back to the chain you picked and preflight decides, as
before. Don't know the chain at all? Tap 🔍 Detect chain from
contract at the first step of the guided flow instead of picking
one: the bot jumps straight to the contract step and detects it
from the address you paste. If the checks can't reach any chain
and you haven't picked one yet, it asks you to pick one.

None of this adds polling or background work, so the free host's
256 MB and 512 MB limits are unaffected: /history is a read of
jobs.json, chain detect runs once per paste, and the re-arm and
duplicate checks only run when you arm something.

## What's new in v2.16.2

One thing, from the Jesters Hood mint landing 2 seconds after the
drop opened. Wait-for-open used to notice the open only on a
2-second poll, so the mint could fire up to 2 seconds late. Now,
when the drop's on-chain start time is known, the bot sleeps until
that second and tries the exact mint call right at the open. If
that try still fails, it just keeps polling every 2 seconds as
before: the bot's clock and the chain's block timestamps can differ
by about a second, so a drop may only become mintable in the next
block, and that is expected, not an error. The start-time try and
the poll loop use the same sim call, so the job can only fire once.
If the owner moves the window mid-wait, the loop re-reads the drop
and lines the try up with the new start, both while polling and
while sleeping toward the start. A start already in the past still
means poll at once. Nothing else changed: same 10-minute deadline,
same price-rise guard, same RPC failover.

## What's new in v2.19.3

**Three polish items.** The fire path, pre-signing, sequencer reads and RPC logic are untouched.

- **`/start` is short now.** It's a greeting and the button hub; the full command list moved to **`/help`**.
- **The leftover "asperites" OpenSea example link is gone.** It showed up in `/start`'s old text and in the `/mint opensea` usage error; both now use a plain placeholder instead of a real-looking link.
- **`/addkey <private key>`** adds a wallet you already own, without ever putting a keys file on the host. Private chat only. Your message is deleted the instant the bot has read it — before the key is even checked — so it's off Telegram either way. The key is never logged, echoed, or shown back; the confirmation only names the wallet number and its short address. `/showkey` and the wallet screen now explain plainly that an added wallet's key isn't shown back (you already have it), instead of the old line about the host's Environment tab, which was wrong for this case.

Test result: `tests/test_v2193.py` plus the earlier shipped tests, 0 failures.

## What's new in v2.19.2

**Double-arm hard block, a New wallet button, a wallet-1 reserve for `/fund`, and cleanup.** The fire path is untouched.

- **One live job per drop.** Arming a second job for a contract that already has a live job (scheduled, waiting for `/confirm`, or firing) on the same chain is now refused on every path: the guided flow, re-arm, and both one-line `/mint` forms. A last check sits at the start of arming. Two jobs on one drop stop pre-signing for both (Doodle Mob #14 landed ~28.5s late). The refusal names the live job and offers **🔁 Replace**, which cancels it and arms the new one in one tap. Replace isn't offered while the old job is firing. Finished, failed and cancelled jobs never block, so re-arming after a failure still works.
- **➕ New wallet** on the Wallets screen creates one wallet and shows its short address. Three buttons:
  - **🔑 Back up key now** (one tap, private chat only, the key arrives as a separate message)
  - **💰 Fund it** (a `/fund` plan for that wallet, enough for 3 pre-signed mints, with the usual Send / Cancel)
  - **📋 Copy address**

  The key is never shown automatically.
- **Wallet 1 keeps a reserve.** `/fund` refuses any plan that would leave wallet 1 with less than 2 pre-signed mints' worth of gas. It checks at plan time and again when it sends. The plan message shows the reserve.
- **Cleanup.**
  - The unused feed-wake leftover is removed.
  - `/stats` reads old jobs per wallet instead of assuming wallet 1.
  - `/fund` with a wrong chain name says "Unknown chain" instead of "Bad wallet pick".
  - `/start`, `/menu` and the hub no longer crash on a context or update without chat data.

`tests/test_v2181.py` and `tests/test_v2191.py` get a one-line fixture addition (the reserve is switched off in those tests); no assertion changed. Test result: `tests/test_v2192.py` plus the earlier shipped tests, 0 failures.

## What's new in v2.19.1

**Two safety fixes** from an external review. Nothing else changed; the fire path is untouched.

- **`/fund` can't top up the same wallet twice.** Every funding tx is written to `fund_pending.json` (next to `jobs.json`) right after signing and *before* it's broadcast, so even a lost RPC acknowledgement or a crash leaves a record. Each `/fund` first settles those records for wallet 1 on that chain.
  - A receipt means the outcome is known (landed or reverted), so the record is cleared.
  - If wallet 1's confirmed nonce has moved past the record's nonce with no receipt, that tx can never land, so the record is cleared.
  - Otherwise the target wallet is skipped with "earlier top-up still pending", and the other wallets are funded as normal.
  - A tx the node has never seen is only cleared after 3 minutes.
  - If the record file can't be read, or the RPC can't be reached to check, the `/fund` is refused and nothing is sent.
- **Sending an NFT from 🖼 NFTs held** now refuses unless the ownership check positively confirms the wallet still holds it. Before, an unanswered check fell through to the send, which could cost gas on a revert.

`tests/test_v2181.py` is updated to lift the new helpers. Test result: `tests/test_v2191.py` plus the earlier shipped tests, 0 failures.

## What's new in v2.19.0

**Button UI.** Tap instead of typing. Built from a written spec; the fire path is untouched and every slash command still works.

- **Menu.** A keyboard at the bottom of the chat (➕ Mint, 📋 Jobs, 👛 Wallets, 📊 Status, ⚙️ Settings), plus `/menu`. Each tap opens a hub message whose buttons edit it in place, with ⬅️ Back and 🏠 Home. A new hub strips the old one's buttons so stale menus can't be tapped. Tapping a menu button in the middle of the `/mint` flow closes the flow instead of being read as a contract address.
- **Jobs.** Details on each job, 🗑 Cancel (asks first) and ✅ Confirm paid mint (asks first, shows the on-chain price).
- **History.** The last 10 finished jobs. Details show the minted token ids, the timing line (send, accept, landing, position in block), 🔎 explorer buttons and 🔁 Re-arm.
- **Wallets.** 💰 Balance, 🖼 NFTs, 📋 Copy address and 🔑 Show key on each wallet. Copy address uses Telegram's copy button, so the address never appears in the chat. Older apps get it as a message in your private chat instead. Show key is for bot-generated wallets only: it asks first, works only in your private chat, and always arrives as a separate message you can delete. Addresses are shortened everywhere else (`0x1234…AbCD`).
- **NFTs held.** On every chain, every NFT this bot minted that's still in a mint wallet (from `jobs.json`, checked with `ownerOf`). On Robinhood, also the wallet's full NFT list from the explorer's free API, which catches NFTs that arrived some other way. Tap 📤 to send one to `MAIN_WALLET`. It asks first and refuses while a job using that wallet fires within 2 minutes.
- **Status and Settings.** Status has 🔄 Refresh, 📡 Probe RPCs and ⛽ Fee check. Settings is read-only (change values in the host Environment tab) and has 📈 Stats and 🔎 Balance check.
- **Fire results** still arrive as new messages, so your phone buzzes. The layout is new: a bold headline, one line per wallet, a ⏱ timing line, 🔎 explorer buttons, and the `[fire-stages]` / `[rpc-result]` record in a collapsed quote. If Telegram rejects the formatting, the old plain message is sent instead, so a result is never lost.
- **Safety.** Every button is answered at once, checked against your Telegram ID, and does its network reads in the background, so a tap can't delay a fire. Long values (token ids, contracts) never go into button data; they use 15-minute handles. After that the bot says the list is old.
- **`/fund`** (from a v2.18.1 review): it waits up to 10 minutes for a previous `/fund`, and it tells you when it's waiting.

Test result: `tests/test_v2190.py` plus the earlier shipped tests, 0 failures.

## What's new in v2.18.1

**`/fund` is safe to confirm twice.** A review of v2.18.0 found that two `/fund` plans confirmed at the same time could both read wallet 1's pending nonce and sign different transfers at the same nonces (partial funding), and both plans' top-ups came from plan-time balances (double funding). `/fund` now runs one at a time under a lock. At send time it re-reads every balance, recomputes the top-ups from the target, re-reads the fees, and re-checks that wallet 1 covers top-ups + gas and that no job using wallet 1 fires within 2 minutes. Only then does it read the nonce, sign, broadcast and wait for the receipts. A second `/fund` waiting behind it sees those transfers and sends only what's still missing, usually nothing. A `/fund` that can't start within 180s is refused with nothing sent. The result says when the amounts changed since the plan. Nothing else changed. Test result: `tests/test_v2181.py` plus the earlier shipped tests, 0 failures.

## What's new in v2.18.0

**Bulk wallets, /fund, low-balance alerts, /stats, and the three rare fixes.** Nothing on the fire path changed.

- **`/newwallet <n>`** makes up to 10 wallets in one go (one save to `wallets.json`). Back up each key with `/showkey <n>`.
- **`/fund <eth> [chain] [wallets]`** tops each picked wallet up to `<eth>` from wallet 1. For example, `/fund 0.0003 robinhood 2-5`, or `/fund 0.0003` for every wallet on Robinhood. It first shows the plan with a ✅ Send / ✖️ Cancel button: who gets how much, the total with gas, and wallet 1's balance after. It refuses when wallet 1 can't pay the total, and while a job using wallet 1 on that chain fires within 2 minutes, because a send would take the nonce its pre-signed tx holds. The top-ups are signed with consecutive nonces, and each receipt is confirmed with an explorer link. Wallet 1 itself is funded from your main wallet as before.
- **Low-balance alerts.** After every job that sent a tx, and once a day at 09:00 WAT, every wallet is checked against the cost of one pre-signed free mint (400,000 gas × the pre-signed fee cap). You only get a message when a wallet is low: under 2 mints, or unable to pre-sign at all. It comes with a ready `/fund` line. `/lowcheck [chain]` runs the check on demand. Set `LOW_BALANCE_CHAINS` (default `robinhood`) and `LOW_BALANCE_HOUR` (default `9`) in the Environment tab to change it.
- **`/stats [n]`** shows your last mints: open → send, open → accepted and which endpoint accepted, block delta, and position in block. It ends with medians, the share that landed in the open second, and which endpoint accepts first most often. Each fired job now saves a `fire_metrics` record in `jobs.json`. Older jobs (from v2.17.9 on) are read from their saved `[rpc-result]` / `[fire-stages]` / block-ts data, so job #3 shows up too.
- **Rare fixes.**
  - The sequencer-feed wake is now per job, so two wait-for-open jobs no longer clear each other's wake.
  - Connection warming covers up to 10 wallets (was 4), so wallets 5-10 send on warm connections.
  - `/showkey` only answers in a private chat with the bot.

Test result: `tests/test_v2180.py` plus the v2.17.16-19 tests, 0 failures.

## What's new in v2.17.19

**Explorer links in Telegram are whole again.** Since v2.17.3 the redaction that keeps a keyed RPC URL out of Telegram and `jobs.json` cut every URL down to its host, which also cut the result's explorer link to e.g. `https://robinhoodchain.blockscout.com` with no `/tx/<hash>` (job #3, teset). URLs on a block-explorer host from `chains.py`, or on opensea.io, now keep their path. Every other URL is still reduced to scheme+host, and `/v2/<key>` paths are still blanked everywhere. Test result: 0 failures.

## What's new in v2.17.18

**Fast first send for jobs that can't pre-sign, and auto-send for every minted NFT.** The two gaps left by v2.17.17.

- **Live-send prep at T-5s.** Jobs and wallets that can't pre-sign used to do all their prep after the open: warm the connections, build the wallet states, then read the nonce and fees and estimate gas for each wallet. That cost about 0.5-1s before the first send. This covers custom non-SeaDrop contracts, allowlist stages built by OpenSea at the open, and SeaDrop wallets the pre-sign gate refused. Now at T-5s the bot warms the connections, builds the states, and reads one batched snapshot (pending nonce, balance, fees at the pre-signed ceiling of 6x base + 0.1 gwei) for every wallet that isn't pre-signed. At the open each of those wallets signs locally with that nonce, those fees and a fixed gas limit (400,000 plus 100,000 per extra token, max 1,500,000), so its first send is one broadcast. Estimating gas would revert before the open, and unused gas is refunded.
- **The prep is only used when it's safe.** That means it's under 30s old, the wallet's balance covers price + gas × cap, the job's `--max-fee` / `--max-total` caps allow it, and no other job uses the wallet near this one. Otherwise the wallet takes the old path, unchanged. A wait-for-open job that fires minutes after its start reads fresh, and a stale nonce is caught by the v2.17.16 nonce pin on the retry.
- **Limits.** The OpenSea build itself still happens at the open, because OpenSea only signs then, and the internal-route allowlist path is unchanged. New `[prefetch]` log lines show what was prepared, how long it took, and why a wallet didn't use it.
- **Auto-send moves every minted NFT.** It used to send only the first token. The bot now reads every Transfer-from-zero log for the NFT contract and the minting wallet, and sends each token to `MAIN_WALLET` in turn. The result lists every token id, and a partial auto-send says which ids are still in the mint wallet.

This zip ships `mintbot.py`, `chains.py`, `README.md`, `requirements.txt` and `tests/test_v21716.py` / `test_v21717.py` / `test_v21718.py`. Keep your existing `.env.example`, older tests and `companions_drop.json`. Test result: 0 failures.

## What's new in v2.17.17

**Restart-safe firing, crash reports, a full pre-sign window, and no more event-loop freezes.** Fixes from a second review of v2.17.16.

- **A restart mid-fire can no longer mint twice.** A job now goes to `firing` when its first send goes out, and its fire record (every tx hash, plus each wallet's pinned nonce and fees) is saved to `jobs.json`. It's saved at T-5s for pre-signed txs (their hashes are known before the open), before the send for live sends, and after every send round. On restart a `firing` job is never fired again: the bot looks up the saved hashes and reports MINTED, reverted or may-still-be-pending. If the restart lands in the moment between the open and that first save, the job is re-run with each wallet pinned to its saved nonce, so the send replaces the old tx instead of adding a second one. If the saved txs already landed, it just reports the mint.
- **Crashed jobs are reported.** An unexpected exception marks the job failed and messages you instead of leaving it `scheduled` forever. A crash before anything was sent comes with the Re-arm button. A crash while firing lists the tx hashes and is never retried.
- **The pre-sign window no longer shrinks.** The time to the open is re-read from the clock after each staged step (T-60, T-45, T-10) instead of assuming each step took no time. If a step overran, the pre-sign still runs as long as 1.5s are left.
- **Long messages are split, not lost.** Job messages over Telegram's 4096-character limit go out in parts, and a failed send is logged as a `[telegram]` line.
- **/cancel on a firing job tells the truth.** It says the txs are already out and lets the job report its result, instead of saying "cancelled".
- **Commands no longer freeze the bot.** `/balance`, `/status`, `/jobs`, `/send`, arming (preflight, supply, funding), the OpenSea stage wait, and the T-5s pre-sign and state build now run their RPC and HTTPS calls in threads. A command sent near an open can no longer delay a fire. `/balance` reads every wallet and chain in parallel.
- **Faster wait-for-open.** Each poll makes one call (the sim) instead of two.
- **Fewer round trips.** `get_w3` skips its is_connected check when the connection was proven alive in the last 10s.
- **Small fixes.** Key-to-address derivation is cached, send and fallback nonces read `pending`, and `/status` shows the running version.

New log lines: `[recover]`, `[crash]`, `[fire-record]`, `[telegram]`.

This zip ships `mintbot.py`, `chains.py`, `README.md`, `requirements.txt`, `tests/test_v21716.py` and `tests/test_v21717.py`. Keep your existing `.env.example`, older tests and `companions_drop.json` alongside them. Test result: 0 failures.

## What's new in v2.17.16

**No double mint on a retry, crash-safe state files, and no built-in fire delay.** Three fixes from Quick's v2.17.15 review.

- **Retries can no longer mint twice.** A retry used to build a brand-new tx at the wallet's fresh pending nonce. When the first tx was still pending (the pre-signed receipt wait was 10s, shorter than one Ethereum block) or its receipt read had just failed, that was a second, independent mint next to the first, and both could land: two NFTs and two payments on a paid drop. Each wallet now pins the nonce of its first send, and every retry is a same-nonce replacement that outbids it by 12.5% (above geth's 10% rule), so at most one of its txs can ever land. Before a retry the bot looks up every hash it sent for that wallet, so a late landing counts as MINTED instead of FAILED. The pin is dropped only when the nonce was provably used by a tx that is not one of ours (for example a stale frozen nonce), and then the retry uses a fresh nonce as before. A final check after the last retry catches a tx that lands at the very end, and a tx that may still be pending is reported as pending instead of failed. The pre-signed receipt wait is now per chain: 3x `block_time_secs` from `chains.py`, floor 10s (36s on Ethereum, 10s on Robinhood and Base). New log lines: `[nonce]`, `[late-receipt]`.
- **Crash-safe wallets.json / jobs.json / aliases.json.** They used to be written in place, so a restart or redeploy mid-write could leave a file empty or torn. The loaders then treated it as empty, and the next save made that permanent: one `/newwallet` after a torn `wallets.json` would have replaced every earlier generated key with the single new one. Every state file is now written to a temp file, fsynced and swapped in atomically. `wallets.json` keeps its previous version as `wallets.json.bak` and is written owner-only (0600). A state file that exists but cannot be parsed is copied aside as `<name>.unreadable-<time>`, the owner gets a Telegram message at startup, and `wallets.json` in that state is never overwritten: `/newwallet` refuses with a plain message until the file is restored.
- **Clock alignment no longer delays the fire.** The old offset (host time minus the latest block's timestamp) measured block age + the 1-second timestamp floor + RPC latency, not clock skew, so a correctly synced host fired roughly 0.5-1.5s after the open. The bot now takes 3 samples and treats them as bounds. It corrects only when the host is provably behind (fires earlier, never early) or provably ahead (the old safe correction), and otherwise trusts the NTP-synced host clock. It re-measures at T-45s and logs a `[clock]` line with both bounds. `CLOCK_ALIGN=legacy` in the host Environment tab restores the old behaviour, and `CLOCK_ALIGN=off` disables alignment.
- **Tx hashes are 0x-prefixed again.** hexbytes 1.x dropped the `0x` from `.hex()`, so the explorer links in result messages were missing it.

Check before trusting it in a race: run the host's NTP status (`timedatectl` / `chronyc tracking`). If the host clock is not synced, set `CLOCK_ALIGN=legacy` until it is. The first live `[clock]` line and the recorded `block_timestamp - start` will show how much the fix gained. Test result: `tests/test_v21716.py`, 0 failures.

## What's new in v2.17.15

**Pre-sign fee-refusal Telegram alert kept alive, early fee snapshots at arm time and T-60s.** The v2.17.14 review found two items. (1) The pre-sign fee-refusal Telegram alert was sent with `asyncio.create_task(say(...))` and the task was never stored, while the other `create_task` calls in the file all store theirs; the event loop keeps only weak references to tasks, so the alert could be garbage-collected mid-send. The task is now kept in a module-level set and removed on completion (`add_done_callback(set.discard)`), following the existing stored-task pattern. (2) The fee snapshot a pre-sign would run now also runs when a job is armed and again at T-60s before the open, reusing the existing pre-sign fee snapshot machinery; when a snapshot shows a fee-refusal condition (no fee data, base fee unknown, or the cap below the safe pre-sign ceiling), the owner gets a Telegram notice at once with the reason, so there is time to switch RPC or re-arm. The T-5s refusal alert stays as is, and the pre-sign, warm, and fire paths are untouched; the snapshots run off the event loop, as the existing staging steps do. Test result: 0 failures.

## What's new in v2.17.14

**Changelog wording fixed, /feecheck off the event loop, pre-sign fee refusal now reaches Telegram.** The v2.17.13 review found three small items. (1) The v2.17.13 changelog entry overclaimed: it said the v2.17.12 review "verified the 3-param feeHistory fix live", but the review ran the real fee functions against mocked fee calls, not live nodes. The entry now says what was actually tested and how, and cites the real live proof instead: a /feecheck run on 2026-11-21 (cap 0.220 gwei, source batch-feeHistory, base fee 0.020 gwei). (2) `/feecheck` used to call `get_w3()` and `load_wallets()` directly on the event loop and only the fee snapshot ran via `asyncio.to_thread`; the whole blocking read (w3, wallets, snapshot) now runs in one thread, so the handler never blocks the loop, even briefly. (3) When the pre-sign path refuses to sign because the fees are unreadable or the cap guard fails closed, the owner now gets a Telegram message with the refusal reason at refusal time, so he knows the fast path is gone before the drop instead of finding out after it failed. Refusal only, no message on healthy jobs, and the send is fire-and-forget after the refusal decision, never on the fire path's critical section. Test result: 0 failures.

## What's new in v2.17.13

**On-demand /feecheck, pinned library versions, pre-sign cap guard fail-closed, no test counts in the changelog.** The v2.17.12 review ran the real fee functions against mocked fee calls (fallback cap 0.221 gwei, re-sign cap 0.250 gwei at base fee 20,230,000 wei) -- not against live nodes -- and raised four items. The fix was proven live by a /feecheck run on 2026-11-21 (cap 0.220 gwei, source batch-feeHistory, base fee 0.020 gwei). (1) A new `/feecheck [chain]` command (owner-only, robinhood default) runs the same fee snapshot a pre-sign would and prints the cap in gwei, its source (batch-feeHistory, batch-gasPrice, or sequential) and the base fee, so the fix can be verified live without arming anything -- on robinhood want cap ~0.22 gwei and source=batch-feeHistory. (2) `requirements.txt` pins the exact versions from the test venv (web3==8.0.0, eth-account==0.14.0, python-telegram-bot==22.8, tzdata==2026.6); eth-account is pinned explicitly because the tx decoder imports its private `eth_account._utils.legacy_transactions` module. (3) The pre-sign cap guard is fail-closed: when the batch fee call AND the sequential web3 fee call both fail, the job refuses to sign and logs why -- no 1.5x gasPrice fallback for pre-signed txs. The live-send path keeps its 1.5x fallback. The arm-time funding check signs nothing, so when fee_history fails it still estimates the pre-signed ceiling from the gas price (6x + 0.1 gwei, the same proxy the batch uses) instead of the flat 1 gwei fallback. (4) Test counts are dropped from the changelog (entries say "0 failures" only): the v2.17.12 count is removed because the count by the same LAST FOOTER PER FILE method differs, so it is not reproducible across machines. Older entries keep their counts as history. Test result: 0 failures.

## What's new in v2.17.12

**Fee fix as one unit, immediate re-sign on a fee rejection, early-fire guard, arm-time warning, official-RPC lag, urlopen_ms rename.** The v2.17.11 review found the batch snapshot sent `eth_feeHistory` with 2 params, which the official Robinhood RPC and PublicNode reject, so every snapshot fell back to raw gasPrice (about 1x base, not the pre-signed 6x ceiling) and the tx was signed at it anyway. The batch now sends web3's 3-param form, the fallback gets the same multiplier as `_fee_fields` (1.5 + 0.5 per attempt) and the real pre-sign ceiling (6x base + 0.1 gwei) when pre-signing, and a cap under ~3x the base fee just read refuses to sign. A `[presign]` line shows the signed cap and which path produced it. A fee rejection now re-signs the held tx at once (same nonce, gas limit and calldata, cap from the node's reported baseFee) instead of waiting for the 2s retry round. A pre-signed wait-open job waits for the on-chain drop start instead of firing early when the owner moved the window. Arming inside the 5s pre-sign window warns. Nonce and fee reads no longer use the official Robinhood RPC until the probe proves it fresh (it lags ~6-10 blocks behind Alchemy). `connect_ms` is renamed `urlopen_ms` (it measures the whole urlopen, not the handshake alone). The warm behaviour is verified, not changed: PUNKER job #2 proved warm=1 works on plugged.host. Test counts use the LAST FOOTER PER FILE method (each test file contributes its final "N/N checks passed" footer only): 0 failures.

## What's new in v2.17.11

**Warm only the job's slots, pre-sign balance gate, retry from the node's baseFee, block-timestamp data, and /probe.** A one-wallet job warmed one slot per wallet the bot *knew* (3), so it opened 12 handshakes where 4 would do, and the unused ones competed inside the 1.0s warm deadline. The warm now takes the job's wallet count explicitly, and each send logs warm/cold plus the fresh connect time (a `[warm]` line at warm time, `warm=` and `urlopen_ms=` on the `[rpc-send]` / `[rpc-result]` lines, saved on the job record). Pre-signing now checks the wallet's balance against the pre-signed reserve (400,000 gas x the pre-signed ceiling + mint price) and skips a short wallet instead of signing a tx the node will reject (the arm-time funding check stays warning-only). A retry after a "max fee per gas less than block base fee" rejection now caps from the baseFee the node itself printed, instead of a fresh fee_history read that can under-read a spike. Each landed mint records `block_timestamp - start` on the job record, data collection only -- no early sending. A new `/probe [chain]` command runs the RPC probe on demand, so latency can be learned without arming a dummy job. Test counts use the LAST FOOTER PER FILE method (each test file contributes its final "N/N checks passed" footer only; 1,540 for v2.17.10, 1,610 for v2.17.11).

## What's new in v2.17.10

**Funding check uses the pre-signed ceiling, and [rpc-result] errors keep 300 chars.** The v2.17.9 review found the arm-time funding check used the live-send fee ceiling (2x base + 0.05 gwei, floored at 0.15 gwei), so at a 0.02 gwei base it checked 0.00006 ETH while the pre-signed tx signs at 6x base + 0.1 gwei = 0.22 gwei and needs 0.000088 ETH. The node enforces balance >= gasLimit x maxFeePerGas (proven by a throwaway-tx test), so a wallet that passed the old check could still be rejected at fire time. The check now reads the fees with the pre-signed ceiling; still warning-only, never blocks arming. The [rpc-result] error text was cut at 160 chars; the baseFee value ends around character 137, so any extra prefix pushed it out. Both truncation sites now keep 300 chars. The retry fee cap is still deliberately unchanged.

## What's new in v2.17.9

**States hoisted to T-5s, honest User-Agent, and [rpc-result] persisted.** Job #19 (Broker Muss, Nov 2026) fired in 300.9ms, but 299.4ms of that was the states stage (loading wallets, deriving addresses, looking up labels), none of which depends on the open. That work is now built at T-5s next to the pre-sign and reused at fire time, so the states stage after the trigger is ~0ms. The retry fee cap is deliberately unchanged (still 2x/3x/4x + 0.05 gwei) until live data settles the fee numbers. The raw RPC posts now send an honest `MintBot/2.17.9` User-Agent instead of Python urllib's default: the official Robinhood RPC returns HTTP 403 (Cloudflare 1010) to Python-urllib but accepts curl, no UA, and python-requests, so the filter blocks Python, not non-browser UAs. The [rpc-result] lines are now saved on the job record (jobs.json) and sent to Telegram with the result, so the per-endpoint errors and base fee numbers survive log rotation. The arm-time funding check now uses the 400,000 gas limit the pre-signed tx actually signs with, instead of 300,000; still warning-only.

## What's new in v2.17.8

**Pre-signed fee buffer raised to 6x base + 0.1 gwei.** Job #19 (Broker Muss, Nov 2026) fired fast ([fire-stages] total 300.9ms, down from 1099.6ms on Man ego) but failed after 3 tries: Alchemy rejected the pre-signed tx, "max fee per gas less than block base fee". A pre-signed tx locks its fee at pre-sign time (T-5s) from the old 2x base + 0.05 gwei cap, and the base fee spiked past it when the mint burst started (192 others minted). The pre-sign path now pays 6x base + 0.1 gwei, which survives a 5x base-fee spike with margin; maxFeePerGas is only a ceiling (the tx pays the base fee at inclusion), so on Robinhood (~0.02 gwei base) the cost stays negligible. Only the pre-sign path changed; live sends, the funding check, and the auto-send keep the old 2x + 0.05 gwei. No change to fire-path timing, gas limit, RPC order, or pre-sign logic.

## What's new in v2.17.7

**The [fire-stages] line is now sent to Telegram with the job result.** Job #18 (Bamboo Ronins, Nov 2026) failed on a sellout, but its [fire-stages] measurement could not be read: the host log buffer only keeps about 100 lines and floods with Telegram polling errors, so the line rotated away before it could be pulled. The line is now stored on the wallet state when it is printed and appended to the job's MINTED/FAILED result message (attempt 0 only, one line per wallet), so it lives in the chat and cannot rotate away. No change to the fire path, pre-signing, broadcast, gas limit, or sequencer settings; the log line itself is unchanged.

## What's new in v2.17.6

**Fire-path trim for the ~1.1s trigger-to-first-send gap.** On the
Man ego mint (Nov 2026) the bot took ~1.1s from the fire trigger to
the first broadcast even though the tx was pre-signed, with no
single slow call in the path. Two changes: the prepare phase is now
skipped when every wallet is already pre-signed (that step does
nothing for a SeaDrop job, its body only runs for OpenSea mode, but
the await cost a full thread dispatch on a throttled host), and the
states loop reuses the wallets loaded once instead of re-reading the
wallet files per wallet. A new `[fire-stages]` line also breaks the
trigger-to-first-send gap into stages, so the next live mint shows
where the remaining time goes. Pre-signing, broadcast, gas limit,
and sequencer settings are untouched. The bigger second-hop skip is
deliberately deferred until v2.17.6 is measured live.

## What's new in v2.17.5

**"Use stage time" button for direct-contract mints.** The
direct-contract flow never had the button the OpenSea flow has had
since v2.15.1, so the start time always had to be typed in by hand.
Now, at the time step, the bot reads the drop's own on-chain start
(SeaDrop `getPublicDrop`) and offers it as the same button:
"Use stage time (23:00 WAT)". Tapping it fills the job's start
time from the drop, exactly as typing `2026-11-17T23:00:00` would.

- **Graceful fallback.** A raw custom contract with no SeaDrop drop,
  or a drop whose start is 0 or unreadable, shows no button at all;
  the step looks exactly as before and manual entry works unchanged.
- **No fire-path change.** The read is one batched `eth_call` at
  arming time. Pre-signing, broadcast, gas limit, and sequencer
  settings are untouched, so this cannot slow a mint down. The
  button is an addition, not a replacement: "In 5 min", "In 15 min",
  "In 30 min", and "Custom time" are all still there.

## What's new in v2.17.4

**Robinhood sequencer fan-out and launch-time proof.** The Robinhood
sequencer is now an additional, parallel broadcast destination. The
existing Alchemy/private RPC and configured public RPCs remain in the
same fan-out; no endpoint is replaced, and every endpoint receives the
same signed raw transaction/hash. The Base sequencer remains disabled
because it has not been verified with a funded wallet.

- **Direct Robinhood sequencer submission.** The endpoint
  `https://sequencer.mainnet.chain.robinhood.com` joins the broadcast
  set but never the read set. A sequencer rejection or timeout does not
  stop the other RPCs. Robinhood documents FCFS ordering by arrival at
  its sequencer, which is why direct submission is the most relevant
  routing improvement for Robinhood mints. This is an additional path,
  not a guarantee of a winning position or successful mint.
- **Per-endpoint send timing.** Each RPC now prints `[rpc-send]` when
  its HTTP submission begins and `[rpc-result]` when it acknowledges or
  rejects the transaction. This still logs the slow endpoints after the
  first RPC has accepted the transaction, without waiting for them on
  the mint path.
- **Launch-to-send measurement.** `[fire-send]` prints immediately after
  the first accepted response, with the opening trigger, first endpoint
  send start, acknowledgement time, and both elapsed times. The older
  post-receipt `[fire]` line remains and now includes the same timing
  fields. This separates bot-side delay from network acceptance and
  on-chain inclusion delay.
- **No gas-limit change.** The 400,000 pre-sign limit is unchanged. The
  Foxora receipt used 38,422 gas before reverting because supply was
  already exhausted, so that particular failure was a contract-level
  sold-out revert, not an out-of-gas failure.

The sequencer endpoint has no uptime guarantee, so the other RPCs stay
in the race. The logs from the next live Robinhood mint will show which
endpoint acknowledged first and whether the delay is before HTTP send,
inside RPC acknowledgement, or after acceptance while waiting for block
inclusion. The host's Germany location is not changed by this release.

## What's new in v2.17.3

**The v2.17.2 audit fixes.** Two changes from the review of v2.17.2. Neither touches the fire path: no new RPC calls, no added delay at the open, and minting is not slower.

- **The key leak is fixed at the chokepoint, not one call site.** v2.17.2 redacted `/balance`, but a raw web3 exception could still reach Telegram and `jobs.json` from the fire path: `_mint_tx_dict` makes direct web3 calls (nonce, gas estimate) on the keyed connection, and a failure flows into `last_error` / `skip_reason`, then into the job result message and the saved job result. A real Alchemy 401 embeds the key at position 83, inside both `[:200]` and `[:120]`. The fix redacts once at the chokepoints: `say` redacts every job message before it is sent, and `_mark_finished` redacts the result before it is saved to `jobs.json`. The direct sends are covered too (`/send`'s reply, `arm_job`'s "could not reach" return), and the `[presign]` reason lines now use `_redact_urls_in_text` instead of `_redact_rpc_url` (which returned `"?"` for a whole sentence, losing the message). One finding on the way: `get_w3`'s own redaction was incomplete — its `.replace(url, ...)` only caught errors that embed the full URL (a 401); a requests-style connection error names the host and the `/v2/<key>` path separately, so the key survived. `get_w3` now uses `_redact_urls_in_text` too. The launch failure path and `_broadcast_raw_tx` were already safe and are unchanged.
- **The tests are portable.** All 19 test files hardcoded `/home/hatch/workspace/mintbot/...`, so they only ran on one machine. They now resolve paths through a shared helper (`mintbot_test_paths.py`, next to the tests) that tries, in order: a `MINTBOT_DIR` env var, the release-zip layout (code at the zip root, tests in `tests/`), the workspace layout (code in `../mintbot/`), and the old hardcoded path as a last fallback only. `companions_drop.json` (the fixture `test_v2165` needs) now ships in the zip's `tests/` directory. No test assertions changed, only the path resolution.

Nothing else changed: same pre-sign path, same wait loop, same allowlist route, same hammer, same T-10 check, same sequencer endpoints still DISABLED, same early-send still deferred.

## What's new in v2.17.2

**The v2.17 audit fixes.** Four small changes from the review of v2.17. None of them touches the fire path: no new RPC calls, no added delay at the open, and minting is not slower.

- **T-10 check is direction-aware.** `_t10_drop_check` used to abort the job on any start change. A start moved *later* still aborts, but a start moved *earlier* means the drop is already open, so the job proceeds instead of aborting. The end-time comparison is unchanged (any end change still aborts), and `_presign_gate` is untouched.
- **/balance can no longer leak the RPC key.** The `/balance` handler interpolated a raw web3 exception into Telegram, and a failed balance read can embed the full keyed RPC URL. The exception now goes through `_redact_urls_in_text`, which replaces any embedded http(s) URL with its scheme+host form and blanks any `/v2/<key>` path. This only runs when the user sends `/balance`; it never runs during a mint.
- **Hammer deadline capped at 120s.** The internal-GraphQL allowlist hammer used the wait-for-open deadline (600s), worst case ~2,400 POSTs to an undocumented endpoint. It now uses its own cap, `INTERNAL_HAMMER_DEADLINE_SECS` (120s). The 250ms interval and the T-2s lead are unchanged, the hammer still stops the moment every wallet has calldata (the normal case resolves in seconds), and the public-API fallback is untouched. The old `INTERNAL_HAMMER_AFTER_OPEN_SECS` constant was defined but never used; the new cap replaces it.
- **Tests ship in the release zip.** The release zip gains a `tests/` directory with every test file, so a reviewer can see them. The test files themselves stay in `mintbot-debug/` (the repo still tracks only the 5 release files).

Nothing else changed: same pre-sign path, same wait loop, same allowlist route, same sequencer endpoints still DISABLED, same early-send still deferred.

## What's new in v2.17.1

**The Robin Claus patch release.** Two live jobs pre-signed 0 wallets on 2026-11-17, and one waited 385s. The diagnosis (verified on-chain and in code) is three small fixes, not a rewrite:

- **Busy check now has a time window.** `_wallet_busy_elsewhere` treated ANY co-scheduled job on the same chain as busy, ignoring fire times. vForks (firing 09:42) pre-signed 0 because Robin Claus (firing 10:00, 18 minutes later) was scheduled, even though jobs minutes apart cannot collide on a nonce. The check now only counts a job as busy when the other job fires within 120 seconds (`BUSY_WINDOW_SECS`) of this job's start. A missing or unparseable start still counts as busy (safe).
- **Pre-sign refusals are logged, not silent.** Every refusal — the gate reason, a busy wallet (with the other job id), a missing key, a missing nonce, a fee-cap refusal, any build/sign exception (redacted) — is printed to the host log and recorded on the job, and the `[presign]` line includes the reason(s) when the count is 0. Robin Claus pre-signed 0 because the gate correctly refused (the on-chain price was 0.00003 ETH vs armed 0), but the log said nothing.
- **The price-wait is explained.** When the launch drop re-read finds a price above the armed price, the job prints a `[wait]` warning to the host log and tells the user once on Telegram, so a long wait reads as "waiting for the price to drop" instead of looking stuck. Robin Claus waited 385s because the price was 0.00003 ETH at the open and dropped to 0 at ~10:06:24Z; waiting was correct (it got #17 free), only the silence was the defect.

Nothing else changed: same gate (the price refusal stays), same wait loop (no fail-fast on a price rise), same allowlist route, same T-10 check, same sequencer endpoints still DISABLED, same early-send still deferred.

## What's new in v2.17

**The internal-GraphQL allowlist route.** Zun2025's osnm-z repo is the first public minter with a working recipe for competitive allowlist minting, and this release ports it to MintBot's multi-wallet Telegram bot:

- **Internal endpoint.** Per-wallet sessions on `gql.opensea.io/graphql` (`x-app-id: os2-web`, HTTP/1.1 keepalive via httpx; HTTP/2 needs the `h2` package, which is not installed, and a sequential hammer loop gains nothing from multiplexing). SIWE auth per wallet: GET `/__api/auth/siwe/nonce`, sign the SIWE message with the wallet's own key, POST `/__api/auth/siwe/verify`, server cookies persist in the session.
- **swap() query.** The internal endpoint returns `transactionSubmissionData {to, data, value}` for an allowlist stage, which the public mint-build API cannot do before the stage opens.
- **Hammer loop.** From T-2s before the open, `swap()` is requested every 250ms with error classification (PREOPEN / TRANSIENT / REAUTHENTICATE / TERMINAL): before the open, ineligible / insufficient funds / limit errors are PREOPEN and retried, only after the open are they terminal. The calldata is in hand ~250ms after the open instead of seconds.
- **Re-auth loop + warm-up.** Sessions are re-authenticated from T-20 until T-2, and a trivial `__typename` query warms the connection at T-10 (3s timeout, failure tolerated).
- **Multi-wallet aliasing.** Both wallets go into ONE GraphQL request via field aliases (`w0`, `w1`, ...), one round trip serves all wallets, and per-alias errors are handled individually (a wallet whose alias fails on auth is retried on its own session; the batch never aborts for one wallet).
- **Eligibility query at arm time.** `DropEligibilityQuery` (GET with the persisted-query hash, falling back to POST) can check a non-live stage, which the public mint-build cannot; a null `isEligible` never blocks arming, it is just reported.
- **Fallback.** The public mint-build API path is fully kept. If the internal endpoint fails, auth fails, or the endpoint breaks, the job falls back to the public API flow (wait-for-open poll + one build per wallet), not to a failure. The internal route is for allowlist stages only; public stages keep the existing pre-signed path, which allowlist stages still cannot use (the signature only exists at/after the open).

Honest expectation: this is the first version that can race an allowlist drop at bot speed instead of watching the public API take seconds per wallet. It cannot be fully proven without a live allowlist drop (none is scheduled, and the bot's wallets hold no allowlist spots), so the live proof is pending a real drop; the undocumented endpoint can also break on an OpenSea redeploy, and then the fallback is the whole safety net. Same sequencer endpoints still DISABLED, same early-send still deferred.

## What's new in v2.16.14

**The osnm-z batching release.** Zun2025's osnm-z repo (read 2026-11-17) is the first public minter with ideas MintBot did not have. Four of them are small, free, and safe to take without the big internal-GraphQL allowlist build (that stays a separate v2.17 decision):

- **Batched contract reads.** The wallet snapshot (balance + pending nonces + fee data) and the SeaDrop read group (`getPublicDrop` + `getAllowedFeeRecipients` + `getMintStats`) each go out as one JSON-RPC batch instead of 3-6 sequential round trips, with a sequential fallback when an endpoint rejects batches. The batch saves ~2 round trips (0.6-1s on slow RPCs) in the pre-sign prep and on the fire path.
- **T-10 re-read with abort.** 10s before the open the public drop is re-read and the job aborts, nothing sent, when the owner moved the window or removed the drop after arming (the Asperites lesson as a hard abort instead of trusting armed values). A drop that cannot be read says nothing and never aborts.
- **Nonce window + T-45 funding check.** Funding is re-checked 45s out with the existing funding warning (warn only, never abort), and pending nonces are refreshed at T-10 and frozen at T-2, so the pre-sign at T-5 signs with the T-10 nonces instead of re-reading in the hot window.
- **Pre-open retry classification for allowlist stages.** Before the stage opens, OpenSea 422s (not eligible / insufficient funds / limit exceeded) are treated as PREOPEN and the build is retried a bounded number of times instead of skipping the wallet, because OpenSea returns those spuriously pre-open; only after the open are they terminal. The retries are few (2) and 2s apart, not the 250ms hammer osnm-z runs against the unmetered internal endpoint, because the public mint-build endpoint is limited to 30 calls/hour.

Nothing else changed: same pre-signed fire, same 5s window, same redaction, same per-wallet warmed connections, same sequencer endpoints still DISABLED, same early-fire guard still deferred.

## What's new in v2.16.13

**The second audit fix release.** A diff of v2.16.12 against v2.16.11 and a test of the warmed-connection code; all five fixes checked out, and three new problems and one miss were found. What changed:

- **Security: RPC URLs are redacted everywhere they are printed.** A keyed RPC URL (Alchemy is `.../v2/<key>`) used to reach Telegram, `jobs.json`, and the host logs through error text and the `[fire] via` field. One `_redact_rpc_url` helper now reduces every printed URL to scheme+host. The key was checked on the host before this release and had not leaked anywhere, and this lands before the first successful pre-signed mint, which would have been the first leak.
- **One warmed connection per wallet slot.** `http.client` is not thread-safe and the fire phase sends every wallet in its own thread, so one thread could close the socket under another. Each wallet slot now gets its own connection per URL, and a closed one is dropped from its pool instead of being reused.
- **The direct SeaDrop wait-open refresh is skipped when pre-signed.** That was the read v2.16.12 meant to delete, in the branch it had just made pre-signable. It is skipped on cheap-revert chains (Robinhood and the other L2s, where a NotActive revert costs ~0.0000015 ETH); on Ethereum the guard stays, because a revert there costs real gas.
- **Pre-signing is faster and measured.** The fee read is fetched once per chain and shared across wallets, pending nonces are fetched in parallel, and the step logs a `[presign]` duration line. The 5s window stays until the logs show an overrun.
- **The wait loop's reads run in threads.** Block number, sim, re-align, and RPC refresh no longer freeze the event loop for 0.4-0.9s each, so the sequencer-feed wake can actually interrupt a wait.
- **The probe latency table is now visible.** The probe loop prints it in the final 10 minutes before an open, and `/status` shows it too, so the host's real latency to each RPC is known before a mint instead of after it.

Early-send and the sequencer endpoints both stay out: early-send needs live `[fire]` numbers, the sequencer needs a funded send test.

Honest expectation: the open second is now one send latency per wallet on the warm path, and the `[presign]` and `[rpc]` lines say what is left.

## What's new in v2.16.12

**The audit fix release.** A review of v2.16.11 named 9 things; 7 checked out against the live code, and this release is all of them. Its "no git or tests" line was wrong (the repo has 3 commits and 13 test files), and the Alchemy key it asked for was already set on the host. What changed:

- **Fee clamp.** `_fee_fields` floors maxFeePerGas at tip + 0.05 gwei. At low base fees the old 2xbase + 0.05 gwei math built a cap below the tip, which nodes reject outright. Ethereum's base fee was ~0.126 gwei when this was found, so an Ethereum mint would have been rejected on all 3 attempts.
- **/cancel no longer leaks the probe loop.** `run_job` is wrapped in try/finally that stops the probe on every exit. Before, cancelling a job left its probe hitting the RPCs every 5 seconds forever.
- **Open-second cleanup.** On the pre-signed path, sleep-end to first send used to cost 4 round trips plus waiting for the slowest handshake: a `get_w3` re-check, a second `get_w3`, a SeaDrop re-read the pre-sign gate had already covered, and connection warming after the open. Now the fire trigger is stamped the instant the sleep ends, the pre-sign connection is reused, the post-open reads are skipped when every wallet is already pre-signed, and connections are warmed at T-5s with a deadline-bounded warm that never waits for the slowest endpoint. The `[fire]` log now shows the true open-to-send delay.
- **Pre-signing extended.** Fixed-time public jobs and direct SeaDrop jobs now pre-sign too, not just wait-for-open OpenSea public stages. Same trick in each case: calldata known at arm time, fixed 400,000 gas, pending nonce at T-5s, and the same T-5s gate (re-read the drop, only pre-sign if start, price, limit and fee recipient still match). Allowlist stages still cannot be pre-signed: OpenSea must supply the signature at fire time.
- **Feed wake keeps listening.** The sequencer-feed wake used to stop after its first message; it now wakes the wait loop on every message.

Early-send (firing half a round trip before the open) stays out: it needs live `[fire]` latency numbers first, and only makes sense on Robinhood.

Honest expectation: the open second now costs the sim and the send, not the reads. The first live `[fire]` line will say how much is left.

## What's new in v2.16.11

**Faster detection and a faster fire path.** Two public sniper
repos were read as a second opinion (morsyxbt/nft-public-mint and
gowthamaran/Robinhood-nft-sniper) and only the genuinely new ideas
landed here; the "up to 90% faster" claim in the tweet that surfaced
one of them is marketing with no benchmark, and the bot already
pre-signs, which one of those repos does not. What changed:

- **Sequencer endpoints as blast-only RPCs.** Robinhood's
  sequencer (`sequencer.mainnet.chain.robinhood.com`) and Base's
  (`mainnet-sequencer.base.org`) are now defined as send-only
  endpoints: they are blasted with the signed tx alongside the
  public RPCs, never used for reads. The Robinhood one was verified
  live with a keyless probe (a 0-balance wallet's tx was ingested
  and rejected for the right reasons), but it stays **disabled**
  until a real send test from a funded mint wallet lands a tx
  through it, so the blast set today is unchanged. Flip
  `send_only_enabled` in `chains.py` only after that test.
- **Optional keyed free RPC.** Set `RPC_URL_ROBINHOOD` (or
  `RPC_URL_BASE`) in the host's Environment tab and that RPC is
  tried first for reads and broadcasts, falling back to the public
  list when unset. Alchemy lists Robinhood at
  `robinhood-mainnet.g.alchemy.com` on its free tier: sign up free
  at alchemy.com, create an app, copy the HTTPS URL, paste it as
  the host env var. No account or key was created for you and none
  is stored here; with the variable unset the bot behaves exactly
  as before.
- **Connection warming.** The broadcast connections are opened
  during the pre-fire window, so the fire-time send reuses a warmed
  TCP+TLS connection instead of paying a fresh handshake per RPC
  per wallet.
- **Position in block.** The `[fire]` timing log now prints
  `transactionIndex` from the receipt, so the log says how close
  the race actually was.
- **Spin-wait.** The final wait sleeps until 100ms before the open
  (chain time), then spins in 5ms steps. Worth tens of ms at most.
- **Funding check uses the fee ceiling.** The arm-time check now
  covers gasLimit x maxFeePerGas + price, the number a node
  actually enforces, not the current gas price. Still a warning,
  never a block.
- **Sequencer-feed wake.** While a wait-for-open job polls, the bot
  also listens to the Nitro sequencer feed
  (`wss://feed.mainnet.chain.robinhood.com`) and wakes the wait
  loop the instant a message arrives, then sims to decide, exactly
  as the poll does. The feed is a complement, not a replacement:
  the 1s poll stays as fallback, messages are never decoded and
  nothing is ever submitted through the feed.
- **RPC health scoring.** Every RPC is scored live (latency EMA +
  block-freshness lag + reliability penalty) and re-probed
  continuously while a job waits, so reads and the broadcast use
  the live-fastest endpoint instead of a fixed order. Send-only
  endpoints are scored on send success only. A wrong chain_id
  still rejects an RPC outright.
- **Max fee caps per job.** `--max-fee <eth>` and
  `--max-total <eth>` on one-line `/mint` cap the network fee and
  the total spend (price + fee); a tx over either cap is never
  signed. Defaults are no cap, so Robinhood behaviour is
  unchanged. The caps matter on Ethereum mainnet.

Honest expectation: this shortens detection and gets the tx onto
the fastest path; in a sub-second sellout the race is still a race.

## What's new in v2.16.10

**Inline keyboards in a grid instead of one button per row.** The
guided flow's buttons used to stack vertically, one per row, which
made every step a long list to scroll through. They now sit two to
a row, like a menu: chain buttons pair up, qty is 1 and 2 then 5
and Custom, the start-time buttons pair up, and Arm it sits next
to Cancel on the confirm step. Long labels keep their own
full-width row so nothing is cramped or cut off: stage buttons
(their text carries the label, type, price and window), "Arm with
eligible wallets only", "Arm + send to main wallet", and "Re-arm
this job". One small helper (`_grid`) does the grouping for every
keyboard, so the layout rule lives in one place. No button's text
or callback changed and none was added or dropped, so every flow
works exactly as before. The confirm step also no longer leaves an
empty row in the menu when auto-send is off. Nothing else changed:
same fire path, same 1 second polling near the open, same
pre-signed fire.

## What's new in v2.16.9

**Concurrent wallet firing, chain-clock alignment, multi-RPC
broadcast, per-chain tip, and bug fixes.** A second review of the v2.16.6 code found the bot still did its slowest
work one wallet at a time: wallet 2 fired only after wallet 1's
mint receipt AND auto-send receipt were both in, which is 12 to 24
seconds of dead time on Ethereum, and the blocking calls froze the
event loop while it waited. Wallets now fire concurrently. Every
wallet's transaction is sent first, then all receipts are waited
on together, then auto-send runs last, also concurrently. Each
wallet has its own nonce, so concurrent sends cannot collide, and
retries within one wallet stay sequential. The blocking calls in
the fire path now run in threads, so the loop stays free for other
jobs. The bot also aligns to the chain's clock from the latest
block's timestamp instead of trusting its own clock, and a
pre-signed transaction is now broadcast to every RPC for the chain
at once (the first acceptance wins). The priority fee is per
chain: Ethereum pays 1.0 gwei at attempt 0, about 0.0002 ETH in tip
on a 200k-gas mint, while Robinhood and Base stay at 0.1. Retries
now re-simulate first, so a closed or sold-out drop is never
retried into. Two bugs fixed: a restart mid-wait now re-arms the
job when its 10 minute deadline has not passed, and /cancel now
drops parked (needs-confirm) jobs too, as the arm message always
said it did. The fire path logs one timing line per wallet
(trigger, broadcast, receipt, block, clock offset), so
host-to-RPC latency is finally measured from the host itself.
Honest expectation: this removes the bot's own serial delays; in a
sub-second sellout the race is still a race.

## What's new in v2.16.8

**Direct SeaDrop path and pre-signed fire for public sales.** The
Trovehaven Reliquary public stage opened and 737 mints landed in
that same second, in 2 blocks. The bot's OpenSea path did its
slowest work after the open: wait for OpenSea to show the stage
live, ask OpenSea to build the transaction, verify it, simulate
it, then send. That is 3 or 4 round-trips after the bell, while the
winners sent a transaction that was already signed before the bell.
The direct path alone would not have won that race, so this release
does both. For OpenSea jobs whose stage is a public sale on a
SeaDrop contract, the bot now builds the mint transaction locally
and never calls OpenSea to build it (allowlist stages still need
OpenSea's signature), and in the final 5 seconds before the open it
pre-signs each wallet's transaction, after a last on-chain check
that the start, price, per-wallet limit and fee recipient still
match the armed job. At the open second it sends only the raw
transaction: one call. If that fails or takes more than 10 seconds
to confirm, it falls back at once to the normal path, checking the
mint still simulates first, so a late-landing pre-signed tx cannot
cause a double mint. A reverted transaction on Robinhood costs
about 0.0000015 ETH, so a last-second change by the drop owner is
cheap. This puts the bot's transaction in the first wave after the
open; it does not guarantee a win in a sub-second sellout. Nothing
else changed: same 10 minute deadline, same 1 second polling near
the open, same price-rise guard, same RPC failover.

## What's new in v2.16.7

**Faster polling near the open, plus a second free Robinhood RPC.**
The Doodle World mint landed 7 seconds after its open, against 2
seconds for Jesters Hood. The job started on time, the delay was
detection: each round-trip to the RPC takes 0.4 to 0.9 seconds, and
one missed first check cost a whole 2 second poll. The bot now
polls every 1 second within 60 seconds either side of the job's
start time, every 2 seconds otherwise, in the sleep toward the
start, the on-chain poll loop, and the OpenSea stage wait. The
120 second window caps the extra calls at about 60 per job, so the
public RPCs' throttling stays a non-issue. Robinhood also gains a
second RPC, PublicNode, verified live: same speed as the official
one, its value is failover, not speed. Nothing else changed: same
10 minute deadline, same start-time attempt, same pre-fire sim
check that stops the bot firing into a closed drop.

## What's new in v2.16.6

**SeaDrop per-wallet limit fix.** The bot read the wrong word of
the SeaDrop drop data when checking the per-wallet limit: it took
the fee number (word 4) for the limit (word 3), so for a 10 percent
fee drop it thought the limit was 1000 and its qty check never
fired. The contract itself always enforced the real limit, and the
bot mints 1 per wallet anyway, so no mint ever broke because of
this. Now the check reads the right word and refuses a qty over
the drop's limit at arm time.

## What's new in v2.16.5

**Arm-time supply outlook.** When you arm a job, the bot now
shows one line about supply: how many have minted so far vs the
total supply, and what the stages opening before yours can take.
OpenSea lists how many wallets are on each stage's allowlist, so
for a public sale after a Guaranteed and a FCFS stage it can say
plainly that the earlier stages can take the lot, e.g. "4,038 GTD
+ 9,277 FCFS vs 5,555 supply, public likely gone by open". That is
the Companions by WFit case from Nov 16, where the math had to be
done by hand in chat.

The numbers are a worst case, every allowlisted wallet minting its
max, so it warns, never blocks: arming still costs nothing if the
drop never fires. For a direct contract mint the bot reads minted
vs supply on-chain and, when the drop can be found on OpenSea,
adds the stage counts the same way.

## What's new in v2.16.4

**Ink chain added.** Ink is Kraken's OP Stack L2 (chain ID 57073,
ETH gas, 1-second blocks), and OpenSea supports it for NFTs. The
bot now knows six chains: Robinhood, Base, Arbitrum, HyperEVM,
Ethereum and Ink.

Nothing about how you mint changes: `/mint ink 0xCONTRACT ...`
works like any other chain, chain auto-detect checks Ink too, and
SeaDrop and OpenSea allowlist mints work the same. Ink wallets
start at 0 ETH, so fund them before arming an Ink mint, the same
as any new chain. The bot's arm-time funding check warns you if a
wallet is short.

## What's new in v2.16.3

Two checks at arm time, both from jobs that only failed at fire
time, when it was too late to fix. Both run once, in the existing
arm flow (guided flow and one-line /mint). Nothing is polled, no
background work is added.

**Allowlist check.** On Nov 15 the OPEN BOTS GTD job failed at
fire time because wallet 1 was not on the allowlist, and the bot
only found out then. Now, when you arm an allowlist mint and the
stage is already live, the bot asks OpenSea once per wallet
whether that wallet is on the list, and the armed message says
so plainly: "wallet 1: on the allowlist", "wallet 2: NOT on the
allowlist, left out of this job". If some wallets are out, the
guided flow asks whether to proceed with the ones that are in or
cancel; one-line /mint arms with the eligible wallets only and
says who was left out. If no wallet is on the list, the bot
refuses to arm and says why and what to do (check the allowlist,
use another wallet). If the stage has not opened yet, nothing is
checked at arm time, the check would answer the wrong question,
and the armed message says eligibility has not been checked yet.
The built transaction is thrown away and rebuilt at fire time,
since the stage can change, and eligibility is checked again
then as before.

**Funding check.** A wallet with no gas on the job's chain used
to fail only at fire time. Now the bot reads each wallet's
native balance on the job's chain at arm time. A wallet is short
when it cannot pay the mint price plus 300,000 gas at the
current gas price (1 gwei if the RPC cannot report one). The
armed message warns plainly, with the balance and the chain:
"wallet 2 holds 0 ETH on Base, fund it before the open or it
will fail". When any wallet is short, every wallet's balance is
shown. This is a warning, never a block: a wait-for-open job
can be funded later, so the bot always lets you proceed. It
applies to every job type (SeaDrop direct, OpenSea allowlist,
contract), not just allowlist. If the RPC cannot be reached,
the bot says so and arms anyway.

**The mint-build budget.** OpenSea allows 30 mint-builds an
hour, and the bot never polls that endpoint. The arm-time
allowlist check uses the same mint-build call once per wallet,
and fire time uses one more per wallet, so a job with 2 wallets
costs 4 builds total, well inside 30 an hour. There is no
cheaper eligibility-only call in the OpenSea API the bot uses:
the drops endpoint cannot say per wallet whether it is on the
list, so the mint-build is the only signal. Arming several
allowlist jobs in the same hour still fits comfortably (7
two-wallet jobs is 28 builds), and the fire-time check already
existed, so the arm-time check only doubles a cost that was
already there.

## Allowlist mints (v2.15)

GTD / FCFS / signed-presale stages finally work. The old limit was
real: those stages have no merkle proof the bot could fetch and no
on-chain stage data to read. The fix is to ask OpenSea itself. When
you arm an allowlist mint, the bot calls OpenSea's mint-build
endpoint for each of your wallets at fire time, and since v2.16.3
once per wallet at arm time too when the stage is already live (see
above), and OpenSea hands back a ready-to-sign transaction for the
stage that is live right now, or says no if that wallet is not on
the allowlist. A wallet that is not eligible is skipped with a
plain message and the other wallets still fire.

How to use it. In the guided flow, paste the OpenSea mint link at
the contract step (opensea.io/collection/...) instead of an address.
The bot reads the drop's stages and shows them as buttons: label,
type, price, window. Tap the stage you want, then the flow continues
as normal (qty, price, start, wait mode, wallets, confirm). At the
start step the stage's own start time is offered as a button
(v2.15.1); manual entry still works. One line:
`/mint opensea <OpenSea collection link> 1 2026-11-14T22:59 --stage public --wait-open`
The stage defaults to the live one, else the next one to open;
`--stage` picks by label (e.g. `public`, `whitelisted`) or uuid.
Price comes from the stage, so there is no price argument. A contract
address works too: the bot looks it up in OpenSea's drops list.

Setup: make an API key at opensea.io/settings/developer and add it
as `OPENSEA_API_KEY` in the host's Environment tab, then Restart.
Without it, allowlist mints refuse with a plain message; direct and
public SeaDrop mints do not need it.

Safety, same as always: the bot never signs blind. Before signing
anything OpenSea returns, it simulates the exact transaction and
checks it goes to the SeaDrop contract for the stage price. Anything
else is refused and the job says why. A paid stage parks as
needs-confirm with the stage price, exactly like a paid SeaDrop drop.

Limits to know: OpenSea allows 30 mint-builds an hour, so the bot
never polls that endpoint. For a wait-for-open job it polls the
cheap drops list to see when the stage goes live, and builds once
per wallet at fire time. The bot only mints ERC-721 drops for now;
an ERC-1155 edition is refused plainly. And the stage times OpenSea
shows are its own schedule: the contract's window is still the
authority for whether a mint call succeeds, which is why wait-for-open
is the right mode for a 60-second window like Asperites public.

## No-code preflight (v2.15)

If a contract has no code on the chain you picked, preflight now
says so plainly: "this contract has no code on HyperEVM - did you
pick the wrong chain?" instead of the confusing "mint is not open
yet" and "sold out (totalSupply 0, remaining 0)" lines, which were
false alarms caused by empty reads. (Asperites was once re-armed on
HyperEVM by mistake and failed exactly this way.)

## Jobs list (v2.15)

`/jobs` now lists only jobs still waiting to fire: scheduled ones and
parked paid mints waiting for /confirm. Finished jobs (done,
cancelled, failed) are hidden, with one line at the bottom saying
how many: "(2 finished jobs hidden)". If nothing is waiting it says
"No jobs waiting." The result message a job sends when it fires is
unchanged. Finished jobs are not gone: see them with `/history`
(v2.16), most recent first, up to 10.

## If /mint goes quiet (v2.12)

A half-finished /mint used to get stuck: new /mint commands were
swallowed, while /jobs and /wallets kept working, and /cancel only
ever printed the job-cancel usage. Three fixes in v2.12: the bot now
installs the job queue, so the 15-minute timeout actually clears an
abandoned flow; /cancel inside a flow drops the draft (with a job id
it cancels that job); and sending /mint again restarts the flow
instead of being ignored. If it ever goes quiet again, restart the
bot on the host, that clears any stuck flow.

## How it works

- The bot is a normal Telegram bot. You message it, it messages you back.
- It only mints with a **separate mint wallet** made just for minting.
  Never your main wallet.
- It has to be running when a mint is due. Most people run it on a
  small host; it also runs on your own machine, but then that machine
  has to be on and awake, or the bot sleeps with it.

## Setup (do once, ~15 minutes)

### 1. Make a mint wallet

1. In MetaMask, create a **brand new wallet** just for minting.
   Call it "MintBot" so you never mix it up with your main wallet.
2. Add the Robinhood Chain network to MetaMask:
   - Network name: `Robinhood Chain`
   - RPC URL: `https://rpc.mainnet.chain.robinhood.com`
   - Chain ID: `4663`
   - Currency symbol: `ETH`
   - Block explorer: `https://robinhoodchain.blockscout.com`
   (Base, Arbitrum and HyperEVM work the same way — the details are
   in `chains.py` if you want to add them to MetaMask too.)
3. Send a **small** amount of ETH to this new wallet on Robinhood
   Chain — just enough for gas and any mint you plan (free mints only
   need gas, which is tiny, about 0.02 gwei).
4. In MetaMask, export this wallet's **private key** (Account details
   → Show private key). You will need it in the next step. Never
   share it with anyone, never paste it in a chat.

### 2. Run it somewhere

**On a host (recommended).** Any small Python host works — the bot
is one process and fits in ~256 MB, so a free tier is enough.
Upload the repo files, set these four values in the host's
environment settings, and set the start file to `mintbot.py`:

```
BOT_TOKEN=your token from @BotFather
PRIVATE_KEY=the mint wallet's private key from step 1
OWNER_ID=your Telegram user id (message @userinfobot, it replies with "Id")
MAIN_WALLET=your main wallet address
```

Only your Telegram id can use the bot. Anyone else messaging it
gets silence.

**On your own machine.** Install **Python 3.14** (64-bit) from
python.org. Do NOT use Python 3.15 yet — the web3 library's `ckzg`
piece has no ready-made install for 3.15, and the install fails
trying to build it. On the first install screen, tick
**"Add python.exe to PATH"**. Check it with `py -3.14 --version`
(Windows) or `python3.14 --version`. Copy the repo files somewhere
simple, e.g. your Desktop, then install the libraries:

```
cd %USERPROFILE%\Desktop\mintbot
py -3.14 -m pip install -r requirements.txt
```

(Use `py -3.14 -m pip`, not plain `pip` — Windows can have more than
one Python, and this makes sure the libraries land in the 3.14 one
that will run the bot. On macOS/Linux the same command is
`python3.14 -m pip install -r requirements.txt`. If the folder is
somewhere else, use that path instead. If pip complains about
permissions, use a virtual environment instead: `py -3.14 -m venv
venv`, then `venv\Scripts\activate`, then install again — and
activate it every time before starting the bot.)

Then copy `.env.example` to a new file called `.env` (same folder)
and fill in the four lines above. The file must be called exactly
`.env`, not `main.env` or `.env.txt` — if the bot says it cannot
find `.env`, check the real name in the terminal.

Start it with:

```
py -3.14 mintbot.py
```

### 3. Check it

Open Telegram, find your bot, send `/start`. If it replies, you
are live.

## Using it — buttons (easiest)

Send `/mint` with nothing after it, or tap **➕ New mint** on `/start`.
The bot asks you one thing at a time:

1. **Chain** — tap Robinhood, Base, Arbitrum, HyperEVM, Ethereum or Ink.
2. **Contract** — paste the contract address. The bot checks all
   six chains for it (v2.16): if it lives on a different chain
   than the one you tapped, the bot uses the right one and tells
   you. Paste an OpenSea mint link instead for an allowlist / GTD
   mint.
3. **Qty** — tap 1, 2, 5 or Custom.
4. **Price** — tap Free (0) or Custom.
5. **Start** — tap In 5 min, In 15 min, In 30 min or Custom time
   (you can also type `2026-11-15T18:00` or `in45m`).
6. **Confirm** — check the summary, tap **✅ Arm it**.

At the confirm step you can also tap **✅ Arm + send to main wallet**
(see Auto-send below).

## Using it — one line (fastest)

```
/mint robinhood 0xCONTRACT 1 0 2026-11-15T18:00
/mint robinhood 0xCONTRACT 1 0 in45m
/mint base 0xCONTRACT 1 0 in15m --send
```

- `robinhood` = the chain (robinhood, base, arbitrum, hyperevm).
- `0xCONTRACT` = the NFT contract address.
- `1` = how many to mint.
- `0` = price in ETH. `0` means free.
- `2026-11-15T18:00` = start time in WAT, or `in45m` for 45 minutes
  from now.
- `--send` at the end = auto-send to your main wallet after minting.

When you schedule one, the bot checks the contract first (is the mint
open, what is the real on-chain price, have you already minted, do you
have enough balance). If anything is wrong it tells you and does NOT
arm the job. If it is clean, it arms it and messages you the result
when it fires.

Other commands:

```
/jobs            list scheduled mints
/history         past mints (finished jobs, most recent first)
/cancel 3        cancel job 3
/confirm 3       approve a PAID mint (see below)
/balance         every mint wallet's balance on each chain
/wallets         list the mint wallets
/newwallet       generate a fresh mint wallet on the host
/showkey 2       show generated wallet 2's key once, to back it up
/rename 2 <name> nickname wallet 2 (or /rename 2 to clear it)
/status          bot and wallet status
```

## Chains

| Chain | Gas token | What it's for |
|---|---|---|
| Robinhood Chain | ETH | Lil Giraffies, Hood Terminals, OpenSea Robinhood mints |
| Base | ETH | Base OpenSea mints |
| Arbitrum One | ETH | Arbitrum OpenSea mints |
| HyperEVM | HYPE | Hyperliquid ecosystem mints |
| Ethereum | ETH | Ethereum mainnet mints (Asperites, 2026-11-14) |

Adding another EVM chain later is one entry in `chains.py`.

Each chain has two or three public RPCs (v2.10). If the first one is
down, the bot tries the next instead of failing the mint. No slowdown
when the first one answers: fallbacks are only touched when the
primary is dead.

**Solana is not supported** and can't be added the same way: it is not
an EVM chain, so this bot's library (web3.py) cannot sign for it at
all. A Solana minter would be a separate bot with a different wallet
format and different mint mechanics.

## Auto-send to your main wallet

At the confirm step, tap **✅ Arm + send to main wallet** (or add
`--send` to the one-line command). After a successful mint, the bot
sends the NFT straight to the MAIN_WALLET address from `.env` in a
second transaction. It costs a little extra gas.

- If the transfer works, the bot messages you both transaction hashes.
- If it fails (for example the NFT can't be transferred), the NFT stays
  in the mint wallet and the bot tells you, so nothing is lost silently.
- The bot only ever SENDS to your main wallet. It never signs with your
  main wallet's key.

If a mint already landed in the mint wallet and you want it moved over,
use `/send <contract> <tokenId>` (add the chain at the end if it is not
Robinhood, e.g. `/send 0xABC... 203 base`). The bot checks the mint wallet
actually owns that token first, then sends it to MAIN_WALLET.

## The paid-mint guard

If a mint costs anything above 0, the bot will NOT arm it on its own.
It tells you the price and waits for `/confirm <id>`. This is on
purpose — a paid mint never fires by accident.

If a mint uses a different mint function than the usual `mint(uint256)`,
add `--selector 0x........` at the end of the `/mint` command.

**OpenSea drops (SeaDrop):** most free mints on OpenSea have no `mint()`
function on the NFT contract at all. They mint through OpenSea's SeaDrop
contract instead. The bot detects this on its own: it reads the drop's
price and window from SeaDrop, builds the right call, and the armed
message says "(SeaDrop mint)". You do not need to do anything special,
just paste the NFT contract as usual. If the bot ever says "this contract
has no 0xa0712d68 function", it means the contract really cannot be
minted that way, and the bot refuses to arm the job instead of burning
three transactions on reverts.

Before arming any job, the bot now also simulates the exact mint call.
If the call would revert (wrong function, mint not open yet, sold out),
it tells you and does not arm. If the start time is still in the future
it arms anyway with a note, since the call cannot be verified yet.

## Test it before you trust it

1. Schedule a mint far in the future (`in2h`) on a contract you know,
   then `/cancel` it. This proves the whole chain works.
2. First real use: pick a free mint you do not care much about, watch
   what the bot reports, and check the result on the explorer.

## If something goes wrong

- **Bot does not reply:** the script is not running, or the machine
  it runs on is asleep. Restart it with `py -3.14 mintbot.py`.
- **"NetworkError" / "httpx.ConnectError" in the terminal:** the laptop
  lost its connection to Telegram. The bot now restarts itself after
  10 seconds and keeps your jobs. If it keeps happening, the internet
  is the problem, not the bot.
- **Running on a host (FadeHost, FPS.ms, ...):** you do not need a .env
  file there. Set BOT_TOKEN, PRIVATE_KEY, OWNER_ID and MAIN_WALLET as
  environment variables in the host's panel and the bot reads them.
  Set the start file to mintbot.py if the host asks for one.
- **FadeHost, exact settings:** the bot polls Telegram, so it needs no
  web address. On the Free plan the bot process stays on around the
  clock — only the free web address (`name.fadehost.app`) sleeps when
  idle, and the bot does not use it, so do NOT pay $2/month for Starter
  just to keep the bot awake. Set the Start command to
  `python mintbot.py` (FadeHost only auto-starts `bot.py` or `main.py`,
  and this bot's file is called `mintbot.py`). New FadeHost apps run
  Python 3.13, which the bot supports. Scheduled jobs are saved to
  `/data/jobs.json` on a host, so they survive a redeploy; on your
  laptop they stay in `jobs.json` next to the script.
- **Bot-Hosting.net, exact settings:** create an Application, then
  Python, source Archive (.zip) or GitHub. The entry file defaults to
  `main.py` — change it to `mintbot.py` in the **Startup** tab, or the
  bot never starts. Put the secrets in the **Environment** tab
  (BOT_TOKEN as a Secret, plus PRIVATE_KEY, OWNER_ID, MAIN_WALLET);
  saving restarts the deployment and installs `requirements.txt`.
  Upload the flat zip (files at the top level, not inside a folder),
  because the panel looks for `requirements.txt` at the root. The
  deployment's disk is persistent, so `jobs.json` next to the script
  survives restarts. Free is 256 MB with no sleep timer, but renew it
  by hand every 4 days or it goes offline. Once the hosted bot is up,
  STOP the bot on your laptop — two copies polling the same token
  fight each other (`terminated by other getUpdates request`).
  Generated wallets live in `wallets.json` on that same disk, so
  they survive restarts too, but not a deleted deployment — back
  them up with `/showkey`. To add a wallet you already own, add
  `EXTRA_PRIVATE_KEYS` in the Environment tab the same way.
- **"Preflight found problems":** read the list it gives you. Common
  ones: mint not open yet (wrong start time), sold out, wallet already
  minted, not enough balance. With several wallets, a wallet that
  already minted is just skipped and the others still fire, the armed
  message says which ones were skipped.
- **Job failed after 3 tries:** the mint probably sold out, or the
  contract rejected the call. Check the transaction on the explorer.
- **Machine restarts:** start the script again. Jobs that were scheduled
  for a future time are saved and re-arm automatically.

## Safety rules (do not skip these)

- The mint wallet holds ONLY what a mint needs. Never your main wallet.
- Never paste your private key or bot token in any chat, screenshot,
  or file you share.
- The bot never asks you for a seed phrase. Neither should anything else.
