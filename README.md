# MintBot - my first-come-first-served minting bot for Telegram

MintBot is my personal Telegram bot for FCFS minting. I tell it
about a mint over Telegram and it prepares the transaction ahead of
time, then submits it the moment the mint opens. No browser
clicking, no waiting on a mint page. Whether the mint lands still
depends on the chain's sequencer, network latency, transaction
validity, and available supply.

This repo is public so the code can be read. It is written for my
own use, not as a guide for anyone else to set up their own copy.

## Code and tests

The bot is one Python file (`mintbot.py`) plus `chains.py` for the
chain list. The tests live in `tests/`, one file per release, and
each one prints its own pass/fail count at the bottom. Run one
from the repo root:

```
python tests/test_v2220.py
```

A release is one commit, and the changelog below is the release
history.

## How it's run

One Python process (Python 3.14; the web3 library's `ckzg` piece
has no ready-made install for 3.15 yet). It runs on a small host,
not on my laptop, so it is awake when a mint is due. Config comes
from environment variables:

```
BOT_TOKEN=the bot's token from @BotFather
PRIVATE_KEY=the mint wallet's private key
OWNER_ID=my Telegram user id
MAIN_WALLET=my main wallet address
```

Only my Telegram id can use it. Anyone else messaging it gets
silence.

The mint wallet is a separate wallet made just for minting, never
the main wallet. It holds only gas money and what a mint needs.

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
  once so you can back it up, save it somewhere safe, then delete
  that message. Never paste or import your main wallet's key
  anywhere in this bot, in any field.

`/wallets` lists them all, `/balance` shows every wallet's balance on
every chain, and `/send` finds whichever wallet holds an NFT and moves
it to your main wallet.

## Picking wallets per mint (v2.8)

A job does **not** have to use every wallet. When you schedule a mint
the bot asks which wallets it should use: send `all`, or numbers like
`1,2`. In one line: `/mint robinhood 0xABC... 1 0 2026-12-01T18:00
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
for. This catches a mint that opened a minute after the job's start
time. Rule of thumb stays the same: set the job
1-2 minutes after the announced start, never before it.

Two warnings: a generated wallet only exists on the host. If the host
deployment is ever deleted (for example, if a free plan lapses and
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
e.g. "Job #1 (collection-name)". Jobs armed before v2.13 get their name filled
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
`/mint robinhood 0xABC... 1 0 2026-12-01T18:00 --wait-open`

This fixes that for good: a job set a minute before the drop opens
now waits instead of firing into a closed drop. The start-time warning (v2.9) still shows
when you arm, as a heads-up. Set the job for about a minute before
the announced open; the bot watches from there.

One limit, now lifted in v2.15: this used to work for public drops
only, because an allowlist / GTD mint needs a merkle proof the bot
does not have. Since v2.15 the bot asks OpenSea to build the mint
for allowlist stages instead, so waiting works for those too (see
"Allowlist mints (v2.15)" below). Public is what most of the bot's
mints are.

v2.14.1: the start-time warning no longer tells a waiting job to
cancel and re-arm; it just notes when the drop opens on-chain.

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
`/mint opensea <OpenSea collection link> 1 2026-12-01T18:00 --stage public --wait-open`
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
is the right mode for a short public window.

## No-code preflight (v2.15)

If a contract has no code on the chain you picked, preflight now
says so plainly: "this contract has no code on HyperEVM - did you
pick the wrong chain?" instead of the confusing "mint is not open
yet" and "sold out (totalSupply 0, remaining 0)" lines, which were
false alarms caused by empty reads. A job armed on the wrong chain
fails exactly this way.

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
- It has to be running when a mint is due. It runs on a small host
  so it is awake when a mint is due; on a laptop it would sleep
  with the machine.

## Using it - buttons (easiest)

Send `/mint` with nothing after it, or tap **➕ New mint** on `/start`.
The bot asks you one thing at a time:

1. **Chain**, tap Robinhood, Base, Arbitrum, HyperEVM, Ethereum or Ink.
2. **Contract**, paste the contract address. The bot checks all
   six chains for it (v2.16): if it lives on a different chain
   than the one you tapped, the bot uses the right one and tells
   you. Paste an OpenSea mint link instead for an allowlist / GTD
   mint.
3. **Qty**, tap 1, 2, 5 or Custom.
4. **Price**, tap Free (0) or Custom.
5. **Start**, tap In 5 min, In 15 min, In 30 min or Custom time
   (you can also type `2026-12-01T18:00` or `in45m`).
6. **Confirm**, check the summary, tap **✅ Arm it**.

At the confirm step you can also tap **✅ Arm + send to main wallet**
(see Auto-send below).

## Using it - one line (fastest)

```
/mint robinhood 0xCONTRACT 1 0 2026-12-01T18:00
/mint robinhood 0xCONTRACT 1 0 in45m
/mint base 0xCONTRACT 1 0 in15m --send
```

- `robinhood` = the chain (robinhood, base, arbitrum, hyperevm).
- `0xCONTRACT` = the NFT contract address.
- `1` = how many to mint.
- `0` = price in ETH. `0` means free.
- `2026-12-01T18:00` = start time in WAT, or `in45m` for 45 minutes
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
| Robinhood Chain | ETH | OpenSea mints on Robinhood Chain |
| Base | ETH | Base OpenSea mints |
| Arbitrum One | ETH | Arbitrum OpenSea mints |
| HyperEVM | HYPE | Hyperliquid ecosystem mints |
| Ethereum | ETH | Ethereum mainnet mints |
| Ink | ETH | Ink OpenSea mints |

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
purpose. A paid mint never fires by accident.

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

## If something goes wrong

- **Bot does not reply:** the process is not running, or the host
  is down. Restart it.
- **"NetworkError" / "httpx.ConnectError":** the connection to
  Telegram dropped. The bot restarts itself after 10 seconds and
  keeps its jobs.
- **"Preflight found problems":** read the list it gives. Common
  ones: mint not open yet (wrong start time), sold out, wallet already
  minted, not enough balance. With several wallets, a wallet that
  already minted is just skipped and the others still fire, the armed
  message says which ones were skipped.
- **Job failed after 3 tries:** the mint probably sold out, or the
  contract rejected the call. Check the transaction on the explorer.
- **Restarts:** scheduled jobs are saved in jobs.json and re-arm
  automatically. Generated wallets live in wallets.json on the host,
  so they survive restarts too, but not a deleted deployment, so back
  them up with `/showkey`.

## Safety rules (do not skip these)

- The mint wallet holds ONLY what a mint needs. Never your main wallet.
- Never paste your private key or bot token in any chat, screenshot,
  or file you share.
- The bot never asks you for a seed phrase. Neither should anything else.

## Changelog

- **v2.23.0:** The fully decoupled per-wallet retry rewrite, the structural item flagged since v2.21.5. Before this, every wallet's send happened in a synchronized round: attempt 0 for every wallet, then the whole job waited for EVERY wallet's receipt together (the slowest wallet gated every other wallet's retry), then a flat 2-second sleep, then the next round. Each wallet now runs its own send/wait/retry loop (_fire_wallet_cycle) via asyncio.gather, so a fast revert retries immediately with no dependency on any sibling wallet's timing and no fixed sleep. Still exactly 3 attempts per wallet. Two supporting pieces: _fast_wait_receipt polls for a wallet's own receipt at an explicit 0.1s cadence instead of the library's internal wait, and _fast_retry_nonce_plan advances straight to pin+1 when a receipt already in hand confirms a revert, falling back to the slow chain-polling _retry_nonce_plan in every other case. The nonce-pin double-mint guard itself is untouched, _retry_nonce_plan is unchanged, and the fire record is now saved after every wallet's own send. A new test file (tests/test_v2230.py, 14 checks) includes a real timing check proving a fast wallet's retry no longer waits on a slow sibling; the old round-function names in tests/test_v220.py's check list are updated to _fire_wallet_cycle.
- **v2.22.2:** One confirmed fix from the review's unreviewed list: a node that rejects a broadcast with a plain-text "already known"-style message on an HTTP error status (not wrapped in a JSON-RPC body) used to fall straight to a flat "HTTP 400" rejection, because the phrase check only ran inside _send_one_result, which that branch never reached when the body wasn't valid JSON. The raw body text is now checked directly for the same phrases and returns success, exactly like the JSON path. A new behavioural test (tests/test_v2222.py) fails on the old code and passes on the fix, including a guard check that a genuine plain-text rejection still fails. The other two items from that list were checked in code and left alone: nonce-too-low needs no special handling, and _mint_tx_dict's attempt-2 nonce is correct.
- **v2.22.1:** The v2.21.5 skip never actually fired: its check read the re-sign marker after _record_presigned_send had already popped it, so the condition could never be true and the original (already fee-rejected) raw was always resent anyway. The fix captures the marker into a local before the pop runs, and the skip check reads that local. A new behavioural test drives the real send function end to end and fails on the old code, passes on the fix; the old source-order check is updated to the new variable name and kept as a cheap sanity check.
- **v2.22.0:** The winrate tracker. A new /winrate command shows wins vs attempts overall, per chain and per wallet (wallet number, not address). A win is a job that minted; an attempt is a job that fired at least one send; cancelled jobs never count. Counts survive a server wipe through an optional sync to a GitHub repo via the Contents API and a Personal Access Token (GITHUB_TOKEN, GITHUB_REPO, with GITHUB_STATS_PATH and GITHUB_BRANCH defaulted); without a token the bot keeps a local stats.json and /winrate still works, it just cannot survive a wipe. The synced file holds only win/attempt counts and counted job ids, no addresses or keys. On startup the bot loads the local file (or the durable copy when the local file is missing, e.g. a fresh server) and backfills from whatever finished jobs are in jobs.json, idempotent via the counted-jobs list so a restart never double-counts. The whole feature hooks through exactly one chokepoint, _mark_finished, which already runs for every job that reaches done/failed/cancelled; stats recording never raises, so a stats failure can never stop a job from being marked finished.
- **v2.21.6:** A batch of smaller confirmed bugs from the original review, the clear-cut low-risk subset. Base's duplicate PublicNode RPC removed (base-rpc.publicnode.com dropped, one provider was taking 2 of 3 read-fallback slots). block_time_secs added for Arbitrum, HyperEVM, Robinhood and Ink, which were silently falling back to the 1.0s default; the values are estimates where not independently verified live, flagged inline in chains.py. A dedicated FeeCapExceeded exception replaces matching the substring "fee cap" in error text to decide whether to stop retrying, so a retryable on-chain rejection whose wording happens to contain it can no longer be mistaken for the job's own deliberate cap refusal. Error text is now redacted before being truncated, and the node's reported baseFee is parsed from the full message before the cut and stored attempt-tagged, so a retry's fee calculation no longer bleeds an older attempt's baseFee into a newer one. The warmed-connection send path now sets the same User-Agent the cold path always had, and a warm-send failure logs its reason instead of silently falling through.
- **v2.21.5:** Stages 3-4 of the review-fix build: logging order and a handful of bounded send-path fixes. No log print sits between stamping a send's start time and the actual network call anymore, in both the fan-out send and the primary-connection fallback, so a slow stdout can no longer add latency ahead of the send itself. A slower fan-out endpoint's [rpc-result] line is no longer silently lost: a new _finalize_rpc_lines step, run once the whole fire sequence is done, catches up on whatever those workers wrote after the early return, mark-based so nothing duplicates. The primary-connection fallback no longer blocks the whole send round waiting for a receipt inline; it returns the hash immediately and the existing wait round picks it up. An "already known" rejection from that fallback is no longer reported as a flat failure with no hash: the hash is computed locally from the signed bytes and returned, so a live tx is never misreported as failed. After a fee re-sign that reached its own broadcast and was rejected there too, the bot skips resending the original lower-fee raw. The deeper stage 4 item (a fully decoupled per-wallet retry loop) is not in this release; it needs its own build.
- **v2.21.4:** Stage 2c, closing out stage 2: within 5 seconds of a known start on a feed-less chain, the sim is overlapped across up to 3 ranked read RPCs instead of only the primary connection, so one lagging RPC can no longer delay detecting the open. Also a per-chain opt-in (cheap_revert_ok in chains.py): the very first attempt can fire on the clock without waiting for a passing sim, trading a possible wasted-gas revert for never missing the open by being one block late in the sim. Unset for every chain as shipped, so behaviour is identical to v2.21.3 until someone enables it per chain; retries still re-simulate first.
- **v2.21.3:** Stage 2b of the review-fix build: two timing fixes in the wait loop. Within 5 seconds of the start, on a chain with no sequencer feed, it polls every 250ms instead of 1s; a feed chain is untouched since it already wakes on the real block. The pre-open block-number liveness read is skipped inside that final window (the sim a moment later is itself a liveness check), and when it does run further out, the remaining time is recomputed after the read instead of sleeping off a stale value. What the loop waits for is unchanged: it still only returns the moment the exact mint call simulates successfully.
- **v2.21.2:** The mint result message is quiet by default: job number, project name, wallet, token id, tx hash and explorer link, plus one short failure reason per failed wallet instead of the raw error text. The [fire-stages] / [rpc-result] log and the timing-facts line moved behind a Show details button that edits the same message in place; the button re-renders from a small JSON-safe snapshot saved on the job record, so it works after the fact and never arms, cancels or sends anything. The job record and server log still hold the full detail. Nothing on the fire path changed.
- **v2.21.1:** Stage 2a of the review-fix build: persistent per-endpoint sender threads. One long-lived thread per warmed broadcast endpoint is started at T-5s alongside the connection warming, so at the open sending is a wake-up, not a thread creation, and a retry re-arms the same thread and the same warmed connection. Each sender fires early by half its own measured TCP+TLS connect time, so the bytes are timed to arrive at the open instead of leaving the process at it; an endpoint with no measured connect time never fires early. If a persistent sender is missing for any configured endpoint, the whole broadcast falls back to the old thread-pool path instead of firing to fewer endpoints. The rest of stage 2 (clock-based firing, faster polling near the open) and stages 3 and 4 are not in this release.
- **v2.21.0:** Stage 1 of the review-fix build: the double-mint sequence. The late-receipt check used to look up every hash a wallet had ever sent, so a still-pending later attempt's lookup could land on an earlier attempt's already-known revert and release the nonce pin while the later attempt was still live; a fresh nonce could then be signed and sent while the first one was still outstanding. Every hash is now tagged with the nonce it was sent at and the check only considers hashes at the current pinned nonce; a new send clears any stale receipt on the wallet's state; an RPC error during a receipt lookup no longer reads as "not found"; and the pin is only released after polling for a few seconds. The hash-to-nonce mapping and the pin survive a restart through saved fire records. The free-only guard, pre-signing and broadcasting are untouched.
- **v2.20.2:** The guided /mint flow edits one message instead of sending a new one per step. Tapping a button edits the message it is attached to; pasting text edits the bot's own last prompt. The Cancel button stays on that one message the whole way through, and the v2.20.0 spinner animates the same message instead of adding its own. The final armed / failed / needs-confirm result still arrives as a separate message so it notifies. Nothing on the fire path changed; this is presentation only in the guided-flow handlers.
- **v2.20.1:** Two fixes. --wait-open on /mintcalldata can now arm a drop that is not open yet: a reverting simulation no longer blocks arming, and the existing wait loop polls until the calldata stops reverting. --selector is removed: it was never read, so it was silently swallowed.
- **v2.20.0:** Calldata mint, /wlcheck, and a little button feel. /mintcalldata mints any contract with calldata you supply, simulated per wallet before arming; a wallet that reverts right now is skipped, and a paid value parks the job as needs-confirm. /wlcheck checks each wallet against an OpenSea allowlist using the eligibility query, never the mint-build endpoint. The guided flow's Checking messages animate with a short spinner during setup only. The fire path, pre-sign gate, SeaDrop path, free-only guard and owner gate are untouched.
- **v2.19.3:** /start is a short greeting with a button hub; the full command list moved to /help. /addkey adds a wallet you already own from a private chat; the message is deleted as soon as it is read. The /mint opensea usage error uses a plain placeholder instead of a real-looking example link. The fire path, pre-signing, sequencer reads, and RPC logic are untouched.
- **v2.19.2:** Arming a second live job for the same contract on the same chain is refused on every path; the refusal offers Replace, which cancels the old job and arms the new one in one tap. The Wallets screen has a New wallet button with Back up key now, Fund it, and Copy address. /fund refuses any plan that would leave wallet 1 with less than 2 pre-signed mints' worth of gas. The fire path is untouched.
- **v2.19.1:** /fund records every funding tx in fund_pending.json right after signing and settles those records before funding again, so the same wallet cannot be topped up twice. A tx the node has never seen is only cleared after 3 minutes. Sending an NFT from NFTs held now refuses unless the ownership check positively confirms the wallet still holds it.
- **v2.19.0:** Button UI: a reply-keyboard menu, job details with Cancel and Confirm paid mint, wallet screens with Balance, NFTs, Copy address and Show key, and an NFTs held list with send to MAIN_WALLET. Show key is for bot-generated wallets only: it asks first, works only in a private chat, and always arrives as a separate message you can delete. Addresses are shortened everywhere else. Fire results arrive as new messages with a timing line and explorer buttons. Buttons are answered at once, owner-checked, and do their network reads in the background; long values (token ids, contracts) never go into button data, they use 15-minute handles. /fund waits up to 10 minutes for a previous /fund. Every slash command still works.
- **v2.18.1:** /fund runs one at a time under a lock. At send time it re-reads every balance, recomputes the top-ups from the target, re-reads the fees, and re-checks that wallet 1 covers top-ups plus gas and that no job using wallet 1 fires within 2 minutes. A /fund that cannot start within 180s is refused with nothing sent.
- **v2.18.0:** /newwallet <n> creates up to 10 wallets in one save. /fund <eth> [chain] [wallets] tops picked wallets up to <eth> from wallet 1, showing a plan with Send/Cancel first; top-ups are signed with consecutive nonces, and each receipt is confirmed with an explorer link. Low-balance alerts run after every job that sent a tx and once a day, with a ready /fund line; set LOW_BALANCE_CHAINS (default robinhood) and LOW_BALANCE_HOUR (default 9) to change them. /stats [n] shows recent mints with timing medians. The sequencer-feed wake is per job, connection warming covers up to 10 wallets, and /showkey only answers in a private chat.
- **v2.17.19:** Explorer links in Telegram results keep their full path. URLs on block-explorer hosts from chains.py or on opensea.io keep their path; every other URL is still reduced to scheme and host, and /v2/<key> paths are still blanked.
- **v2.17.18:** Jobs and wallets that cannot pre-sign now do their prep at T-5s: warm the connections, build the states, and read one batched snapshot (pending nonce, balance, fees at the pre-signed ceiling of 6x base + 0.1 gwei), so the first send at the open is one broadcast. Gas limit is 400,000 plus 100,000 per extra token, max 1,500,000. Auto-send now moves every minted NFT, not just the first. New [prefetch] log lines show what was prepared and why a wallet did not use it.
- **v2.17.17:** A restart mid-fire cannot mint twice: the fire record (tx hashes, pinned nonces, fees) is saved to jobs.json, and a firing job is never fired again after restart. Crashed jobs are reported instead of staying scheduled. The pre-sign window is re-read from the clock after each staged step and still runs with 1.5s left. Long messages are split at Telegram's 4096-character limit. Each wait-for-open poll makes one call (the sim) instead of two. /balance, /status, /jobs, /send, arming, and the T-5s pre-sign and state build run their RPC and HTTPS calls in threads. New log lines: [recover], [crash], [fire-record], [telegram].
- **v2.17.16:** Retries pin the nonce of the first send and replace at the same nonce, outbidding by 12.5%, so at most one tx per wallet can land. The pre-signed receipt wait is per chain: 3x block_time_secs from chains.py, floor 10s (36s on Ethereum, 10s on Robinhood and Base). State files (wallets.json, jobs.json, aliases.json) are written atomically (temp file, fsync, swap); wallets.json keeps a .bak and is written owner-only (0600). Clock alignment takes 3 samples and corrects only when the host is provably behind or ahead, otherwise trusting the NTP-synced clock; CLOCK_ALIGN=legacy restores the old behavior, CLOCK_ALIGN=off disables it. If the host clock is not synced, set CLOCK_ALIGN=legacy until it is. Tx hashes are 0x-prefixed again. New log lines: [nonce], [late-receipt].
- **v2.17.15:** The pre-sign fee-refusal Telegram alert is kept in a module-level set and removed on completion (add_done_callback(set.discard)), so it cannot be garbage-collected mid-send. The fee snapshot also runs at arm time and at T-60s, and a fee-refusal condition notifies the owner at once.
- **v2.17.14:** /feecheck runs its whole blocking read (w3, wallets, snapshot) in one thread. When the pre-sign path refuses to sign, the owner gets a Telegram message with the reason at refusal time.
- **v2.17.13:** New /feecheck [chain] command (owner-only, Robinhood default) prints the fee cap, its source (batch-feeHistory, batch-gasPrice, or sequential), and the base fee; on Robinhood, expect cap around 0.22 gwei and source batch-feeHistory. requirements.txt pins exact versions (web3==8.0.0, eth-account==0.14.0, python-telegram-bot==22.8, tzdata==2026.6). The pre-sign cap guard is fail-closed: if both fee calls fail, the job refuses to sign.
- **v2.17.12:** The batch fee snapshot sends web3's 3-param eth_feeHistory form. The fallback gets the same multiplier as _fee_fields (1.5 + 0.5 per attempt) and the real pre-sign ceiling (6x base + 0.1 gwei); a cap under about 3x the base fee just read refuses to sign. A fee rejection re-signs the held tx at once. A pre-signed wait-open job waits for the on-chain drop start instead of firing early. Arming inside the 5s pre-sign window warns. Nonce and fee reads skip an RPC until the probe proves it fresh. connect_ms is renamed urlopen_ms.
- **v2.17.11:** The warm takes the job's wallet count explicitly, and each send logs warm/cold plus the fresh connect time. Pre-signing checks the wallet's balance against the pre-signed reserve (400,000 gas x the pre-signed ceiling + mint price) and skips a short wallet. A retry after a fee rejection caps from the baseFee the node printed. Each landed mint records block_timestamp - start. New /probe [chain] command.
- **v2.17.10:** The arm-time funding check uses the pre-signed ceiling. [rpc-result] error text keeps 300 chars instead of 160. The retry fee cap is unchanged.
- **v2.17.9:** Wallet states are built at T-5s next to the pre-sign and reused at fire time, so the states stage after the trigger costs almost nothing. RPC posts send an honest MintBot User-Agent. [rpc-result] lines are saved on the job record and sent to Telegram with the result. The arm-time funding check uses the 400,000 gas limit. The retry fee cap is unchanged (2x/3x/4x + 0.05 gwei).
- **v2.17.8:** The pre-sign fee buffer is 6x base + 0.1 gwei, which survives a 5x base-fee spike; maxFeePerGas is only a ceiling, so the tx pays the base fee at inclusion. Live sends, the funding check, and the auto-send keep the old 2x + 0.05 gwei.
- **v2.17.7:** The [fire-stages] line is stored on the wallet state and appended to the job's MINTED/FAILED result message (attempt 0 only, one line per wallet).
- **v2.17.6:** The prepare phase is skipped when every wallet is already pre-signed, and the states loop reuses the wallets loaded once. A new [fire-stages] line breaks the trigger-to-first-send gap into stages.
- **v2.17.5:** The direct-contract flow gains the "Use stage time" button, which fills the job's start time from the drop's own on-chain start (SeaDrop getPublicDrop). A contract with no SeaDrop drop, or a drop whose start is 0 or unreadable, shows no button. The other time options (In 5 min, In 15 min, In 30 min, Custom time) are all still there.
- **v2.17.4:** The Robinhood sequencer joins the broadcast set as a send-only destination, alongside the existing RPCs; every endpoint receives the same signed raw tx. Each RPC prints [rpc-send] and [rpc-result]; [fire-send] prints after the first accepted response. The 400,000 pre-sign gas limit is unchanged. The sequencer endpoint has no uptime guarantee, so the other RPCs stay in the race. The Base sequencer stays disabled.
- **v2.17.3:** Keyed RPC URLs are redacted at the chokepoints: say redacts every job message before sending, and _mark_finished redacts the result before saving to jobs.json. Tests resolve paths through a shared helper (MINTBOT_DIR env var, release-zip layout, workspace layout, then the old hardcoded path) instead of hardcoding one machine's paths.
- **v2.17.2:** The T-10 check is direction-aware: a start moved later still aborts, a start moved earlier means the drop is already open, so the job proceeds. /balance errors go through _redact_urls_in_text. The internal-GraphQL allowlist hammer is capped at 120s (INTERNAL_HAMMER_DEADLINE_SECS). Tests ship in the release zip.
- **v2.17.1:** The busy check only counts another job as busy when it fires within 120 seconds (BUSY_WINDOW_SECS) of this job's start; a missing or unparseable start still counts as busy. Every pre-sign refusal is logged and recorded on the job, and the [presign] line includes the reason when the count is 0. When a launch re-read finds a price above the armed price, the job prints a [wait] warning and tells the owner once on Telegram. The price refusal stays, and the wait loop still has no fail-fast on a price rise.
- **v2.17:** The internal-GraphQL allowlist route, adapted from the public osnm-z minter. Per-wallet sessions on gql.opensea.io/graphql with SIWE auth; the swap() query returns transactionSubmissionData for an allowlist stage. From T-2s, swap() is requested every 250ms with error classification (PREOPEN / TRANSIENT / REAUTHENTICATE / TERMINAL). Sessions re-authenticate from T-20 until T-2, and a __typename query warms the connection at T-10. All wallets go into one GraphQL request via field aliases (w0, w1, ...). DropEligibilityQuery checks a non-live stage at arm time. If the internal endpoint fails, the job falls back to the public API flow. The endpoint is undocumented, so it can break on an OpenSea redeploy; the public API fallback is the safety net. The internal route is for allowlist stages only; public stages keep the pre-signed path.
- **v2.16.14:** Wallet snapshots and the SeaDrop read group go out as single JSON-RPC batches with a sequential fallback. At T-10 the public drop is re-read and the job aborts, nothing sent, when the window moved or the drop was removed. Funding is re-checked at T-45, pending nonces are refreshed at T-10 and frozen at T-2. Before the stage opens, OpenSea 422s are treated as PREOPEN and retried a bounded number of times (2 retries, 2s apart).
- **v2.16.13:** RPC URLs are redacted everywhere they are printed, via one _redact_rpc_url helper. Each wallet slot gets its own warmed connection per URL. The direct SeaDrop wait-open refresh is skipped when pre-signed on cheap-revert chains; on Ethereum the guard stays. Pre-signing fetches the fee read once per chain, fetches pending nonces in parallel, and logs a [presign] duration line. Wait-loop reads run in threads, and the probe latency table is visible in the final 10 minutes before an open and in /status.
- **v2.16.12:** _fee_fields floors maxFeePerGas at tip + 0.05 gwei. /cancel stops the probe loop on every exit (try/finally). Open-second cleanup: the fire trigger is stamped the instant the sleep ends, the pre-sign connection is reused, post-open reads are skipped when every wallet is already pre-signed, and connections are warmed at T-5s with a deadline-bounded warm. Pre-signing extends to fixed-time public jobs and direct SeaDrop jobs. The sequencer-feed wake now wakes the wait loop on every message.
- **v2.16.11:** Two public sniper repos were read as a second opinion (morsyxbt/nft-public-mint and gowthamaran/Robinhood-nft-sniper); only the genuinely new ideas landed here. Sequencer endpoints are defined as send-only blast destinations, disabled until a funded send test lands a tx; flip send_only_enabled in chains.py only after that test. Optional keyed free RPC via RPC_URL_ROBINHOOD / RPC_URL_BASE. Connection warming reuses warmed TCP+TLS connections at fire time. The [fire] log prints transactionIndex. Spin-wait: sleep until 100ms before the open, then 5ms steps. The funding check covers gasLimit x maxFeePerGas + price. The sequencer-feed wake listens to the Nitro sequencer feed alongside the 1s poll. RPC health scoring picks the live-fastest endpoint. Per-job --max-fee / --max-total caps.
- **v2.16.10:** Guided-flow buttons sit two to a row in a grid (one helper, _grid); long labels keep their own full-width row. No button text or callback changed.
- **v2.16.9:** Wallets now fire concurrently instead of one at a time, which used to leave 12 to 24 seconds of dead time on Ethereum. Every wallet's tx is sent first, then all receipts are waited on together, then auto-send runs last, also concurrently. Blocking fire-path calls run in threads. The bot aligns to the chain's clock from the latest block's timestamp. A pre-signed tx is broadcast to every RPC at once. Priority fee is per chain: Ethereum 1.0 gwei at attempt 0, Robinhood and Base 0.1. Retries re-simulate first. A restart mid-wait re-arms the job when its 10-minute deadline has not passed, and /cancel drops parked (needs-confirm) jobs too.
- **v2.16.8:** Direct SeaDrop path and pre-signed fire for public sales. For OpenSea jobs whose stage is a public sale on a SeaDrop contract, the bot builds the mint tx locally and never calls OpenSea to build it; in the final 5 seconds before the open it pre-signs each wallet's tx after a last on-chain check that start, price, per-wallet limit, and fee recipient still match. At the open it sends only the raw tx: one call. If that fails or takes more than 10 seconds to confirm, it falls back to the normal path, checking the mint still simulates first. A reverted tx on Robinhood costs about 0.0000015 ETH.
- **v2.16.7:** The bot polls every 1 second within 60 seconds either side of the job's start time, every 2 seconds otherwise. The 120-second window caps the extra calls at about 60 per job. Robinhood gains a second public RPC, PublicNode, as failover.
- **v2.16.6:** The SeaDrop per-wallet limit check reads the right word (word 3, the limit, not word 4, the fee). A qty over the drop's limit is refused at arm time.
- **v2.16.5:** When you arm a job, the bot shows a supply outlook line: how many have minted vs total supply, and what the stages opening before yours can take. For a direct contract mint the bot reads minted vs supply on-chain and, when the drop can be found on OpenSea, adds the stage counts the same way. The numbers are a worst case, so it warns, never blocks.
- **v2.16.4:** Ink chain added (chain ID 57073, ETH gas, 1-second blocks). /mint ink works like any other chain, and chain auto-detect checks Ink too. Ink wallets start at 0 ETH, so fund them before arming.
- **v2.16.3:** Two arm-time checks, both running once in the existing arm flow. Allowlist check: when the stage is already live, the bot asks OpenSea once per wallet whether it is on the list, and the armed message says so plainly; ineligible wallets are left out, and if none is on the list the bot refuses to arm. If the stage has not opened yet, nothing is checked at arm time, and the armed message says eligibility has not been checked yet. The built transaction is thrown away and rebuilt at fire time, since the stage can change, and eligibility is checked again then as before. Funding check: the bot reads each wallet's native balance at arm time; a wallet is short when it cannot pay the mint price plus 300,000 gas at the current gas price (1 gwei if the RPC cannot report one). The armed message warns plainly; this is a warning, never a block. It applies to every job type (SeaDrop direct, OpenSea allowlist, contract), not just allowlist. If the RPC cannot be reached, the bot says so and arms anyway. OpenSea allows 30 mint-builds an hour; a job with 2 wallets costs 4 builds total.
- **v2.16.2:** When the drop's on-chain start time is known, the bot sleeps until that second and tries the exact mint call right at the open; if that try fails, it keeps polling every 2 seconds. The start-time try and the poll loop use the same sim call, so the job can only fire once. If the window moves mid-wait, the loop re-reads the drop and lines the try up with the new start. Same 10-minute deadline, same price-rise guard, same RPC failover.
- **v2.16:** /history lists finished jobs, most recent first, up to 10; finished jobs are kept in jobs.json, pruned to the 50 most recent. A failed job's message has a Re-arm button that re-creates the same job and re-runs preflight. Arming a second job for a mint you already have armed shows a duplicate warning in the guided flow ("Arm anyway / Cancel new one"); one-line /mint warns in the armed message and still arms. Chain auto-detect: paste a bare contract address and the bot checks all six chains for code at once; exactly one match is used automatically, several gives you buttons, none gives a plain "no code on any chain" message. None of this adds polling or background work.
- **v2.15.1:** The sim tells apart a revert (drop closed) from a transport failure (RPC never answered). The wait loop re-reads the SeaDrop drop every 15 polls and moves the deadline if the window moved, fails fast if the drop was zeroed, and fails over to the next RPC after five straight transport failures. At launch the bot re-reads the drop and rebuilds the mint call from the current fee recipient. A free job can never silently become paid: if the price rose after arming, the armed call is left alone and the sim fails instead of firing. The guided OpenSea flow offers a "Use stage time" button when the picked stage has a start time. /start is rewritten with short lines and blank lines between sections, about 150 fewer characters, same information.

