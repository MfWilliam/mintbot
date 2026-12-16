# MintBot v2.44.0 — your personal FCFS minting bot

You tell it a mint over Telegram, it prepares the transaction ahead of
time, then submits it directly when the mint opens. No browser clicking
or waiting for a mint page. Actual inclusion still depends on the chain's
sequencer, network latency, transaction validity, and available supply.

## Code, tests, and review

The source lives in a git repo (`~/workspace/mintbot/`, one commit per
release). The test suites live in `~/workspace/mintbot-debug/`
(`test_v216*.py`, RESULTS-list harness, run with
`env -u NO_PROXY -u no_proxy venv/bin/python test_v21613.py`). The
release zip ships the 5 files the host needs (`mintbot.py`,
`chains.py`, `README.md`, `requirements.txt`, `.env.example`) plus a
`tests/` directory with every test file and `companions_drop.json`
(the fixture `test_v2165` needs); it deliberately contains no `.git`.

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

## What's new in v2.30.0

**`/pnl`: ZyPer-style profit & loss per collection.** The owner sent a
ZyPer card for Dark Agents (minted 160, sold 160, cost 0.219 ETH, sold
0.777 ETH, +254.3%, +0.558 ETH) and asked for the same view inside
MintBot. `/pnl` is a new, read-only, owner-only command -- it never
touches the fire path, pre-signing, fund movement, listings, or the
double-mint guard, and it never polls in the background.

- **`/pnl`** (no args): overall totals (minted, sold, holding, cost,
  proceeds, profit), then the 10 most profitable collections
  (profit descending), then how many more exist.
- **`/pnl <name, contract address, or part of a name>`**: one
  collection's full detail -- every minted token id with its status
  (sold / holding / sent to main wallet), sale price and date per
  sold token.
- Numbers are shown in the chain's native token (ETH, HYPE on
  HyperEVM) -- no fiat conversion in v1.

**Where the numbers come from.** Minted tokens and gas cost are read
from `jobs.json`'s own finished-job records (the mint receipt's
Transfer logs, already parsed by `token_ids_from_receipt`). This
release adds exactly one new capture at that same point: `gas_cost_wei
= receipt.gasUsed x receipt.effectiveGasPrice`, split evenly across
the tokens that wallet minted in that job. Jobs finished before this
release have no recorded gas cost -- `/pnl` shows "n/a" for those,
excludes them from the profit totals, and says exactly how many in a
footnote; it never guesses a gas cost from the chain. Sale proceeds
come from OpenSea's API v2 events (`event_type=sale`), fetched **only
when `/pnl` runs** (no background job, no scheduler, no polling
loop), through a 10-minute in-memory cache so a few taps in a row
don't hammer the API. A sale is matched to a minted token strictly by
(chain, contract, token id); a sale for a token id this bot never
minted is ignored (logged, never counted, never a crash). A token
moved to the main wallet with `/send` (or the NFTs-held "send"
button) counts as **sent**, not sold and not holding. Only this bot's
own mint wallets are watched -- a sale made straight from the owner's
main wallet (like the Unicorn sale) is not included; `/pnl` says so
in a permanent footnote. An OpenSea fetch failure fails the whole
command with a plain line ("OpenSea sales check failed, try again"),
never a half-filled table, never a crash.

**Search + pagination (v2.44.0).** PnL, Sell holdings, NFTs held, and Listings now page through everything (Prev/Next) and have a **Search** button: type part of a name, a contract address, a token id, or paste an OpenSea collection/item link. A pasted link or contract that is not in your lists resolves on OpenSea and offers Open-on-OpenSea / Watch floor instead of a dead end. `/watchfloor` and `/unwatchfloor` also accept an OpenSea link instead of a contract.

**PnL share card (v2.43.0).** Settings → **PnL** now has a
**Share card** button per collection (top 10 by minted count;
`/pnlcard <name>` typed fallback for the rest). It renders a
1080x1080 PNG -- collection, chain, big PNL, %, minted/holding/sold
-- and sends it as a photo to share. Variants: profit = green,
loss = red, breakeven/still holding = yellow. Background files in
the bot folder: `pnl_bg_profit.jpg`, `pnl_bg_loss.jpg`,
`pnl_bg_neutral.jpg` override per variant; `pnl_bg.jpg` is the
bundled default (Cook Note pixel art); delete it for a plain dark
gradient. Needs Pillow (in requirements.txt); without it the bot
says so in text instead of crashing. USD approx only for dollar
stables; ETH profit shows no USD guess.

**Copy-skip naming (v2.42.2).** When a copy is skipped because no
selected copy wallet can cover gas, the message now names the
collection and links its OpenSea page instead of showing only a
truncated contract; on a lookup miss it shows the full contract.
This also fixes the collection-name lookup itself, which read the
OpenSea API chain slug from the wrong table and silently never
worked.

**Result fallback (v2.42.1).** If the formatted (HTML) mint result
cannot be delivered, the plain-text fallback now carries the same
✅/❌/👯 markers and the same buttons (View tx, Mint more, Mute
collection, Re-arm) instead of arriving bare, and job messages no
longer spawn explorer link-preview cards.

**Sell (v2.41.0).** Tap **Sell** on the home screen (or `/sell`):
pick a wallet, tap an NFT it holds (this bot's mints merged with
OpenSea account NFTs), then list at the suggested floor or your own
typed price after a confirm screen showing creator fees. The listing
currency is read from the collection -- USDG-priced Robinhood
collections list in USDG (ERC20), never guessed as native ETH, and
listing is refused if the currency cannot be read. Ownership is
re-checked on-chain and the collection approval is sent if needed,
with the failure reason shown plainly. BSC holdings show but cannot
list yet (unverified conduit). Nothing ever lists without the
confirm tap; listings land in `/listings`. Soulbound/locked NFTs
(approval/transfer revert `Soulbound()`, like Reind33r X) are caught
by a no-gas approval simulation and refused with a plain warning
instead of a cryptic approval failure.

**Copy wallets + anti-spam guard (v2.40.0).** Copy mint -> **Copy
wallets** picks which of your own wallets copy mints fire from (tap
to toggle, All / None shortcuts; default all, saved in `copy.json`;
`/copywallets all|none|1,2` fallback). A selected wallet that cannot
cover the pre-signed gas ceiling on that chain is skipped before
firing with one line on the result; if none can cover it, one concise
message replaces the per-wallet insufficient-funds spam. One
automatic copy per collection per cooldown window (default 6h, tap
**Cooldown** on the Copy screen to cycle 1/6/24h) -- repeats from bot
fleets minting the same drop, or several watched wallets on it, are
suppressed silently and counted on the Copy screen, and repeat
failure messages for the same contract+reason collapse to one.
**Mute collection** on a copy result stops automatic copies of it
until unmuted on the Copy screen. Mint more and Re-arm are manual
overrides and ignore the guard and the selection.

**Copy-sell alerts (v2.39.0).** When a copied wallet lists or sells
a collection the mint wallets hold, the bot pings once (name, price,
chain, link, how many you hold) with **List mine / Mute collection /
Dismiss** buttons. Checked every 5 minutes over held chains only,
quiet during mint windows, on by default; toggle on the Copy mint
screen (`/copysell on|off|unmute` fallback). List mine shows the
price first (theirs, or your typed price) and lists only on your
confirm tap, after an on-chain ownership re-check. Nothing is ever
listed automatically.

**Storage and sync: reuses what's already there, nothing new.** A new
local file, `pnl.json` (next to `winrate.json`), holds the minted
token ledger (gas cost, sent-to-main flag) per (chain, contract) --
sale data itself is never written to disk, it is always re-fetched
fresh (through the 10-minute cache) and joined against the ledger at
report time. Synced through the **exact same** GitHub durable-store
mechanism `/winrate` already uses -- `GITHUB_TOKEN` / `GITHUB_REPO` /
`GITHUB_BRANCH`, no new environment variable, no second sync
mechanism. `OPENSEA_API_KEY` (already set for auto-sell listings) is
reused as-is; no new secret either. Unconfigured means local-only,
same warning line `/winrate` already shows.

**What did NOT change:** the fire path, pre-signing, the free-only
guard, the double-mint guard, fund movement, and auto-sell listings
are untouched -- `/pnl` only ever reads. The one new write path
(`_record_pnl_sent`) runs strictly *after* a `/send` or NFTs-held
"send" transfer is already confirmed; it can never block, slow, or
undo a real send.

Test result: `tests/test_v2300.py` (39 new checks) covers mint/sale
matching by (chain, contract, token id), holding = minted - sold -
sent, unknown-gas mints excluded from profit totals with the correct
footnote count, a sale for a never-minted token id being ignored
without crashing, an OpenSea failure failing clean, the gas-cost
capture at the receipt, the hardcoded (no-new-env-var) durable-store
path, the owner-only gate, and the version bump. Every other shipped
test file passes unchanged in this build's own verification; see
`DELIVERY.md` for the exact run (two small, disclosed, pre-existing
sandbox-environment limitations are noted there, unrelated to this
release's code, plus the three now-expected version-pin checks in
`tests/test_v2290.py` that this release's version bump makes stale by
design -- only the latest release's test file ever pins the literal
version string).

## What's new in v2.31.0

**Copy minting: watch a wallet, copy its mints.** The owner asked for
this, then added "make sure it's part of the no spam stuff" in the
same breath. `/copy <wallet address>` watches a wallet and copies its
mints -- free-only by default, same free-only guard as a typed
`/mint`. `/copy <wallet address> paid <max ETH>` also copies paid
mints from that wallet up to the cap (max is required; there is no
global/default paid cap, and paid is opt-in per watched wallet, never
on by default). `/copylist` shows the watchlist, recent copies and
recent skips with a one-line reason each. `/uncopy <wallet address>`
stops watching a wallet.

- **Capped at 10 watched wallets** in v1.
- **Free mode:** only mints priced 0 from that wallet are copied. A
  paid mint found while watching in free mode is skipped quietly
  (logged to `/copylist`, no Telegram message).
- **Paid mode:** a paid mint at or under the cap parks as
  needs-confirm with the exact on-chain price, exactly like a typed
  paid mint -- it NEVER auto-fires. Arm it with `/confirm` or the
  job's Confirm button. Over the cap: skipped quietly.
- **A copy is a normal job.** It runs the SAME checks as any typed
  job before anything fires -- preview/preflight, the free-only
  guard, the double-mint guard (a live job already exists for this
  contract: skipped), an already-held skip (this bot's wallets
  already hold this collection: skipped), and the funding check --
  then arms through the exact same `arm_job` + pre-sign + fire path
  every typed job uses. An unsupported mint method (not a SeaDrop /
  OpenSea-style public mint this bot can build) is skipped quietly.
  The same mint is never copied twice (dedup forever, by chain +
  contract + token id). A watched wallet that is also one of this
  bot's own mint wallets is never copied from (loop guard, checked
  both at `/copy` time and at every detection).
- **Honest limit:** a copy only finds out AFTER the watched wallet
  minted, so a drop that sells out in seconds will usually be gone
  before the copy fires. This is for mints with supply left,
  allowlist stages and slower drops -- not a speed tool. `/copylist`
  says so when the watchlist is empty.

**How a copy is found.** A single lightweight poller task checks each
watched wallet roughly every 3 minutes, staggered so wallets are not
all hit at once, and only while the watchlist is non-empty. It asks
OpenSea's API v2 `GET /events/accounts/{address}` for `event_type`
`transfer` AND `mint` together (verified live against OpenSea's
current API reference during this build, Dec 2026 -- the account
events endpoint now documents a dedicated `mint` event type as well
as `transfer`; this release checks for both rather than assuming
either shape from memory or carrying over `/pnl`'s sale-only call
unchanged) and treats a dedicated `mint` event, or a `transfer` whose
`from_address` is the zero address, to the watched wallet as a mint.
Only the six supported chains are polled; nothing else exists to
poll. A 429 backs off instead of retrying in a tight loop. The
poller takes no lock the fire path needs and never chats during a
firing window -- it is a separate task, same standing rule as the
rest of the bot (a few threads, low CPU priority).

**No-spam, exactly as asked.** The watcher sends a Telegram message
for ONLY three things: (a) a copy fired -- the normal quiet
fire-result message, same as a typed job; (b) a paid copy parked
awaiting `/confirm` -- one message with the exact price and the
Confirm button; (c) the watch itself breaks (OpenSea unreachable
several tries running) -- one message, then quiet until it recovers
or the owner acts. Nothing else: no poll messages, no per-skip
message, no digest, no daily summary, no "still watching" message.
Every skip (already held, mint closed, unsupported method, over the
paid cap, wrong chain) goes to the copy log only, visible via
`/copylist`.

**Button audit.** Every hub button now runs the exact same handler
as its typed command (never a copy of the logic): Copy mint gets a
button from the start (home hub, with add/remove on its screen, plus
an Uncopy button per watched wallet on that same screen) and so do
the commands a review found missing one in v2.26.0 --
`/mintcalldata`, `/wlcheck`, `/winrate`, `/listings`, `/rename` (now
per wallet), `/addkey` (a button that opens the instructions; the
key itself is still typed in a private chat and auto-deleted, exactly
as before), and `/pnl` (v2.30.0, so it is not missed by this audit).
The reply keyboard and the hub still agree: every hub entry has a
matching typed command and vice versa.

**Storage and sync: reuses what's already there, nothing new.** A
new local file, `copy.json` (next to `winrate.json` and `pnl.json`),
holds the watchlist, the copied-mints dedup log, and the last ~20
skips. Synced through the exact same GitHub durable-store mechanism
`/winrate` and `/pnl` already use -- `GITHUB_TOKEN` / `GITHUB_REPO` /
`GITHUB_BRANCH`, no new environment variable, no second sync
mechanism. `OPENSEA_API_KEY` is reused as-is; no new secret.
Unconfigured means local-only, same warning line `/winrate` already
shows.

**What did NOT change:** the fire path, pre-signing, approvals, fund
movement, listings, and the double-mint guard are untouched -- copy
minting is a new SOURCE of jobs, not a new way to fire. Every copy
goes through the same `arm_job` / `run_job_guarded` door a typed job
already uses.

## What's new in v2.32.0

**Nice-to-haves: more chains, ABI auto-detect + Merkle proofs, gas
presets, launchpad research.** After the Faction Sniper Bot
comparison, the owner asked for the "nice to have, won't cost you
mints" items too. This is the last of the three versions in this
round (after `/pnl`, v2.30.0, and copy minting, v2.31.0).

**Seven more EVM chains.** Optimism (10), Polygon (137), Blast
(81457), Zora (7777777), Avalanche C-Chain (43114), Arc (5042, Circle's
USDC-gas stablecoin L1) and Elysium (99901, Kinetiq's Hyperliquid L2
that settles to HyperEVM -- confirmed genuinely separate from the
bot's existing HyperEVM entry, chain_id 999, not a duplicate). Each
got 2 free public RPCs, an explorer, a symbol and a block time in
`chains.py`, the same shape the existing six already use, and
appears automatically in the guided chain picker and the `/mint`
chain list (both already iterate `CHAINS`, so no UI code needed to
change). No sequencer endpoint was enabled for any of them. Solana
and Sui stay out of scope -- see `DELIVERY_v2.32.0.md` for the
scoping note on what a Solana/Sui build would need.

**ABI auto-detect + Merkle proof input.** Paste a custom contract
into the guided flow, or give one to `/mintcalldata auto <qty>`, and
the bot tries to fetch its verified ABI (Sourcify first, then the
chain's own explorer, both free, no new key) and lists its mint-like
functions (`mint`, `claim`, `publicMint`, and similarly-named/shaped
ones) -- auto-picking when exactly one fits, buttons (guided flow) or
`--fn <name>` (`/mintcalldata`) when several do. A function whose
parameters can't be safely auto-filled (e.g. a per-wallet address) is
shown but refused at pick time rather than guessed. `--proof
<0x..,0x..>` (`/mintcalldata`) and a new guided-flow step encode a
Merkle proof into the call when the chosen function needs one. No
ABI found falls back to today's `/mintcalldata` exactly, no error.
The built call still goes through the same preview, free-only guard,
double-mint guard and funding check every job already does -- a new
way to build a call, never a new way to fire one.

**Gas mode presets.** `--gas <auto|fast|turbo|ultra>` on `/mint` and
`/mintcalldata`, plus matching buttons in the guided flow's tip step
alongside "Use the chain default" / "Set a custom tip". FAST/TURBO/
ULTRA resolve, at job-build time, to 1x/2x/4x the chain's own live
base fee (never a flat number that ignores the chain), floored at the
chain's existing default tip so a preset is never worse than AUTO.
`--tip` wins when both are given. Resolves straight into the same
`tip_wei` field a manual `--tip` already fills -- the fee-building
functions, the pre-sign cap check and the free-only guard are all
unchanged.

**Launchpad research: FOMO4NFT, Otomate, Ohmies, Square Apes.**
Researched first, per the spec, before writing any code. Ohmies mints
through OpenSea on Robinhood Chain -- already fully covered by the
existing OpenSea/SeaDrop flow, nothing to build. FOMO4NFT is a real,
verified on-chain system but with a bespoke sliding-price/phase
contract interface not published as one fixed ABI; Otomate is
primarily a fungible-token launchpad with no documented standalone
NFT mint schedule; both need a new flow this release did not build
blindly, reported instead. Square Apes could not be verified from
public sources under that exact name (similarly-named but different
projects exist) -- skipped with a note, not guessed. See
`DELIVERY_v2.32.0.md` for the sources.

Test result: `tests/test_v2320.py` (102 new checks). Every other
shipped test file passes unchanged in this build's own verification
(one file's assertion needed a disclosed, mechanical update -- a
running tally of guided-flow text-input states that this exact
release's new Merkle-proof step adds an eighth one to; see
`DELIVERY_v2.32.0.md`). `chains.py`'s new entries, the ABI/Merkle-proof
helpers and the gas-preset resolver were verified by direct execution
and by live research (chainlist.org / each RPC provider's own status
page) rather than by a live `import mintbot` -- see `DELIVERY_v2.32.0.md`
for exactly what that covered and did not.


## What's new in v2.33.0

**Copy detection via chain logs: seconds, not minutes.** The owner
approved it in chat ("Yeah spec the chain log polling"). The v2.31.0
OpenSea poll (~3 minutes per watched wallet) is replaced as the
PRIMARY copy-mint detector by polling each of the 13 chains in
`chains.py` directly, every ~5 seconds, for ERC721/ERC1155 mint
Transfers to a watched wallet. The OpenSea poller is UNCHANGED and
stays running as a fallback -- it still catches a mint a plain
Transfer-from-zero scan cannot see, and covers any chain whose log
poll is currently failing. This changes HOW a mint is found, never
what happens after one is found: every candidate still runs through
the exact same decision tree (`_copy_consider_candidate`, untouched)
-- already-copied, bot-wallet loop guard, already-held skip,
unsupported-method skip, free/paid rules, paid parks for `/confirm`
and never auto-fires.

- **How it works:** `eth_getLogs` for `Transfer(address,address,
  uint256)` (ERC721, `from` the zero address) and ERC1155's
  `TransferSingle`/`TransferBatch` (same, `from` the zero address),
  filtered by topic to any CURRENTLY watched wallet -- no `address`
  filter, since any contract can mint. ERC721's mint Transfer is
  told apart from an ERC20 Transfer sharing the same topic0 by topic
  COUNT (3 indexed params vs. 2), never by chain or contract
  guesswork. The three topic0 hashes were verified against
  independent authoritative references before coding, not guessed
  -- see `DELIVERY_v2.33.0.md` for the exact sources.
- **All 13 chains**, not just the six OpenSea indexes -- the whole
  point: chain logs work on Elysium and the other newer chains
  OpenSea does not cover.
- **~5s cadence per chain** (`COPY_LOG_POLL_SECS`, tunable),
  staggered across all 13 chains so they are not hit in the same
  instant. Each poll covers only the blocks since that chain's last
  check -- the last-checked block number is persisted per chain in
  `copy.json` (reused, no new file), so a restart neither rescans
  from genesis nor skips blocks.
- **Backoff, not a tight loop:** an RPC error or a 429 on a chain
  backs that chain's log poll off exponentially (capped at 60s);
  meanwhile the existing OpenSea poller is that chain's detector,
  where it covers it (the original six chains) -- the other seven
  (added in v2.32.0) have no OpenSea fallback, so copy detection on
  them is simply paused until the log poll recovers. `/copylist`
  says so when a chain is in fallback or paused.
- **`/copylist`'s empty-state text now says detection is seconds,
  not minutes** -- while keeping the honest caveat: a drop that
  sells out in seconds can still be gone before the copy fires.
  Copy minting is still for mints with supply left, allowlist
  stages and slower drops, not a speed tool.
- **The OpenSea Stream websocket is explicitly OUT OF SCOPE for this
  version.** It is faster in the best case, but it is blind on
  chains OpenSea does not index (the same gap chain logs close),
  still depends on OpenSea's own ingestion lag, and the France
  host's flaky network would need the same reconnect/backfill
  polling logic anyway -- so it would be a layer on top of this
  release, not a replacement for it. See `DELIVERY_v2.33.0.md` for
  the recorded rationale; candidate follow-up only if the owner
  wants the last second after this lands.

**Storage: reuses `copy.json`, nothing new.** Per-chain last-checked
block numbers are added to the SAME `mintbot_stats/copy.json` the
watchlist, dedup log and skips already live in, synced through the
exact same GitHub durable-store mechanism (`GITHUB_TOKEN` /
`GITHUB_REPO` / `GITHUB_BRANCH`) -- no new file, no new sync
mechanism, no new secret. The existing RPCs and `OPENSEA_API_KEY`
(fallback only) are reused as-is.

**What did NOT change:** the fire path, pre-signing, approvals, fund
movement, listings, and the double-mint guard are untouched -- this
is a new detector, not a new way to fire. The poller is a separate,
low-priority task per chain, off the event loop for the actual RPC
calls, takes no fire-path lock, and never chats during a firing
window (same ~3-thread, low-CPU-priority standing rule as the rest
of the bot). `_copy_consider_candidate`, `arm_job` and
`run_job_guarded` are byte-for-byte unchanged.

Test result: `tests/test_v2330.py` (new checks) covers the log
parser accepting a real ERC721 mint Transfer and real ERC1155
TransferSingle/TransferBatch mints, rejecting a non-mint Transfer, a
mint to an unwatched wallet, and a non-zero-`from` TransferSingle;
dedup by chain+contract+token id; an RPC failure falling back to the
OpenSea poll for that chain; a 429 backing off instead of retrying
tight; the last-checked block surviving a simulated restart; and no
Telegram message on any skip. See `DELIVERY_v2.33.0.md` for the
exact pass/fail counts, including the three EXPECTED
`tests/test_v2190.py` scrub-artifact fails on this pack's scrubbed
base (not a code defect -- see `AWS_BRIEF.md`).

## What's new in v2.33.1

**Two targeted fixes to the v2.33.0 chain-log copy poller**, both from
failures Will observed live on the host console on 2026-12-06 (8 of
13 chains failed their first scan). See `SPEC-v2.33.1-copylog-fix.txt`
and `DELIVERY_v2.33.1.md` for the full root-cause writeup.

1. **Adaptive scan range** (fixes avalanche / hyperevm / ink
   "block range too large" / -32602 errors). The first-scan cap
   drops from 2,000 to 1,000 blocks (`COPY_LOG_MAX_RANGE_BLOCKS`).
   On a range rejection the chain's working range halves (1000 ->
   500 -> 250, floor 100 at `COPY_LOG_MIN_RANGE_BLOCKS`) and is
   persisted per chain in `copy.json`'s new `log_range_blocks` key,
   next to `log_chains` -- so a restart does not re-probe 2,000/1,000
   and re-fail from scratch, and the rejected range is never retried.
   A range that succeeds stays until a future rejection shrinks it
   again.
2. **RPC fallback on a query-level rejection** (fixes ethereum /
   polygon / robinhood / ink 400 / 403 / -32701 errors). A getLogs
   call rejected at the query level (not a dead connection -- the
   endpoint is up, it just refuses an address-less query) drops the
   cached connection for that chain and retries the SAME scan once
   against the next RPC in the chain's existing ranked list. Exactly
   one fallback attempt per poll cycle. A 429 is explicitly excluded
   from this path -- it still just backs off, as before.

**What did NOT change:** no `address` filter was added to any
getLogs call (ERC721 Transfer, ERC1155 TransferSingle/TransferBatch)
-- any contract can mint, and that is the whole point of the log
scan. No fire-path changes, no new secrets/env vars, no new RPC
endpoints added to `chains.py`. Chain logs stay primary, the OpenSea
180s poller stays fallback, exactly as in v2.33.0.

Test result: `tests/test_v2331.py` (new checks) reproduces all four
observed error codes (-32602, -32701, 400, 403) against a fake RPC
and proves the range-halving, cross-restart persistence, the
single-fallback-attempt behaviour, the 429 exclusion, and that no
`address` key was added to any of the three getLogs call
constructions. See `DELIVERY_v2.33.1.md` for the exact pass/fail
counts, including the three EXPECTED `tests/test_v2190.py`
scrub-artifact fails (unchanged, not a code defect) and the 8
version-pin checks in `test_v2290.py`/`test_v2300.py`/
`test_v2310.py`/`test_v2320.py` rolled forward to 2.33.1 as part of
this bump.

## What's new in v2.34.0

**Five tools in one build, as the owner directed on 2026-12-07: `/leaders`, a
gas guard, a floor watcher, a tonight digest, and the separate free-mint
tracker's start verification.** This bundle also folds in the v2.33.1
copy-log fixes, so installing it supersedes a standalone v2.33.1 install.

**`/leaders [chain]` -- top 5 wallets by free-mint profit, on demand.**
Owner-only, one scan per call, no background job. Looks back 7 days on the
named chain (default Ethereum), finds wallets that minted free (price
exactly 0) via OpenSea's own chain-wide events feed, and ranks them by the
sum of each free mint's collection's CURRENT floor price (read through
OpenSea's collection-stats endpoint). Gas is deliberately excluded from the
ranking -- the reply says so -- since a per-tx receipt pass would need a
second call per mint; floor value is the honest cheap proxy. A paid mint is
parsed but never counted toward any wallet's total. Replies with wallet
(shortened), free-mint count, total floor value, and the top 1-2
collections by value, plus a `/copy <wallet>` hint per row (the spec's own
example name, `/addcopy`, is not a real command here -- the hint uses the
command that actually exists, the same add flow `/copy` already is; no new
watchlist mechanism was invented). An empty window replies "No free mints
found on \<chain\> in the last 7 days." -- never an invented list. A 429
gets its own message and is never retried tight in the same call.

**Gas guard -- hourly check, pings once when a mint wallet's gas crosses
below its chain's reserve.** A lightweight background loop, same shape as
the existing daily balance check, reads every mint wallet's native balance
on all 13 chains via the existing `get_w3` + RPC ranking. Robinhood's
known 2-mint reserve (0.000184 ETH) stays an explicit constant, per spec;
every other chain's reserve is derived live -- 2x the existing
funding-check floor (`_mint_cost_floor`: 400,000 gas x the pre-signed fee
ceiling, 6x base + 0.1 gwei) -- never a second hardcoded table. Pings once
on the crossing, re-pings at most once per 24h while it stays below. A
failed balance read is skipped and logged, retried next hour, and never
mistaken for a zero balance. Never does any work for a chain with a job
firing right now, same rule as every other background loop in this file.
New `/gas` shows the same check on demand.

**Floor watcher -- `/watchfloor`, `/unwatchfloor`, `/watchlist`, 30-minute
background check.** `/watchfloor <contract> <price_eth> [chain]` (default
Ethereum) watches any contract -- held by this bot's wallets or not --
for its floor crossing the given price upward; `/unwatchfloor` stops a
watch; `/watchlist` lists every current watch with its live floor. Stored
in `floorwatch.json`, atomic writes, the same pattern `copy.json` already
uses. A background task checks every 30 minutes via the same
OpenSea-floor-read helper `/leaders` uses (built on the existing OpenSea
client, not a new one). Pings once per upward crossing (floor >= target
after being below); re-arms silently once the floor drops back below
target, so the next crossing pings again. A failed floor read is skipped
and logged, retried next check. Bad input (a non-address, a non-positive
price, an unsupported chain) is rejected with a usage message and never
stored.

**Tonight digest -- one ping at 19:00 WAT of verified-free mints opening
that night.** A daily background task (same sleep-to-next-occurrence shape
as the existing low-balance check) scans MintBot's own OpenSea drop reads
(the `/drops` list, then each drop's own stage detail -- the exact pattern
the separate tracker's `opensea_feed.py` already ports from this file) for
stages priced exactly 0, opening between 19:00 WAT and 06:00 WAT the next
morning, not sold out, and not already held by this bot (the existing
`_copy_already_held` proxy). An empty night still sends one line ("No
verified free mints tonight.") so Will knows the digest ran. The last-sent
date is persisted so a restart never double-sends the same day. **No
auto-arm, no buttons in v1** -- arming still goes through the normal flow;
the digest's job is only to tell Will what opens tonight early enough to
arm for it. The `/drops` list's exact response shape was not independently
re-verified against a live API key during this build (no live calls were
made) -- the spec itself calls this a "known unproven shape" the separate
tracker already carries the identical caveat for; a wrong shape degrades to
the empty-night message and one log line, never a crash, never an invented
mint.

**Free-mint tracker (tracker-v1): verified, not merged.** The tracker is a
separate codebase (`tracker.py` + 6 support modules + its own test suite),
shipped in this release's pack as `tracker-v1.zip`, and stays separate --
it is NOT part of this zip and was NOT merged into `mintbot.py`. Its real
entry point was checked for a start-blocking bug: none was found. The old
suspicion that MintBot code was "mixed in" was confirmed wrong --
`tracker.py` imports only its own modules, and `opensea_feed.py` COPIES
(not imports) two already-proven helpers from `mintbot.py` v2.19.3.
`DELIVERY.md` has the exact start command and process setup for the France
box, and confirms the tracker's live pings are fully independent of the
tonight digest above -- a tracker outage can never block the digest, since
the digest reads OpenSea itself.

**What did NOT change:** the fire path, pre-signing, the free-only guard,
the double-mint guard, fund movement, auto-sell listings, and every
existing background loop are untouched. All five tools above are either
pure reads (`/leaders`, `/gas`, `/watchlist`) or a new, independent
watchlist/state file with its own atomic writes (`floorwatch.json`,
`gasguard.json`, `digest.json`) -- none of them is a new way to arm or fire
a job. No new secrets or environment variables; no new RPC endpoints;
owner-only gates on all five new commands; background pings only at the
cadence and suppression named above; backoffs and fallbacks only ever
`print` locally, never a Telegram message.

Test result: `tests/test_v2340.py` (60 new checks, 69 when the separate
tracker-v1 pack is alongside the run) covers `/leaders` ranking order,
paid-mint exclusion, and the empty-window message; the gas guard's
crossing, 24h re-ping suppression, no-ping-above-reserve, and
no-ping-on-read-failure cases; the floor watcher's crossing, no-repeat,
re-arm-after-drop-back, and bad-input-rejected cases; the digest's window
filtering (18:00 excluded, 03:00 included, 07:00 excluded), price-0
filter, empty-night message, and no-double-send-same-day guard; and the
tracker's own modules starting cleanly against mocked feeds. See
`DELIVERY.md` for the exact pass/fail counts, including the three EXPECTED
`tests/test_v2190.py` scrub-artifact fails (unchanged, not a code defect)
and the version-pin checks in `test_v2290.py`/`test_v2300.py`/
`test_v2310.py`/`test_v2320.py`/`test_v2330.py`/`test_v2331.py` rolled
forward to 2.34.0 as part of this bump.

## What's new in v2.34.1

**Telegram responsiveness fix, requested by Ken on 2026-12-07 after "my bot
doesn't even answer sometimes."** Built per `SPEC-v2.34.1-reliability-fix.txt`
(revised per Malfoid's review correction -- see that file for the full
root-cause writeup). Three independent sections; see `DELIVERY.md` for the
exact verification method and results.

**1. Diagnostic heartbeat (ships regardless of outcome).** A grep of this
file shows 115 `asyncio.to_thread` call sites in v2.34.0 and NO
`loop.set_default_executor(...)` anywhere -- every one of those calls (RPC
probes, OpenSea reads, wallet balance reads, w3 lookups, the 13-chain
copy-log fan-out, the fire path's own `to_thread` gathers) shares the ONE
default `ThreadPoolExecutor` Python creates lazily, sized
`min(32, os.cpu_count() + 4)`. Malfoid's review corrected the original
hypothesis: the new v2.34.0 gas-guard and floor-watcher loops are
SEQUENTIAL (one worker each) and are NOT the saturator; the likely source
is the PRE-EXISTING 13-chain copy-log fan-out plus the fire path's own
`to_thread` gathers (broadcast / receipt-wait / fee-check paths). A new
`[heartbeat] alive, pool: N/max busy, loop lag: Xms` line prints every 60s
**from the main event loop itself**, never from a `to_thread` call (that
would only show a worker thread's own scheduling, not the loop's) --
introspecting the default executor's busy/max worker counts and the
loop's own scheduling lag via a trivial scheduled callback. Local `print`
only, same no-spam rule as every other background log line in this file --
never a Telegram message. Runs on its own fixed cadence, independent of
every other loop, so it samples the pool DURING whatever is actually
happening -- including an active copy-log fan-out cycle or a live mint
window -- not just "whenever gas guard or floor watcher fires."

**2. Dedicated Telegram-command executor -- shipped, confirmed via a
load-test proxy (no live incident was available).** A mocked simulation of
the same `to_thread` call volume the copy-log fan-out plus a concurrent
fire-path wallet burst produce showed a quick command's own call queueing
for up to ~2 seconds behind that load on the shared default pool, and
showed ZERO such queueing once the same call ran through a small, separate
executor instead -- at every pool size tested. That result stands in for
section 1's live confirmation, per the spec's own instruction. The 11
plain, read-only reporting command handlers (`/status`, `/balance`,
`/probe`, `/feecheck`, `/lowcheck`, `/jobs`, `/pnl`, `/wlcheck`, `/leaders`,
`/gas`, `/watchlist`) now run their existing blocking read through
`loop.run_in_executor` on a small, dedicated `ThreadPoolExecutor`
(`_TELEGRAM_CMD_EXECUTOR`, sized `4 + len(CHAINS) // 2` -- relative to the
existing chain count, never a bare magic number) instead of the shared
default pool, so a saturated background pool can never starve a quick
user command. This changes ONLY which executor runs those 11 already-
existing calls -- same function, same arguments, same result. Fund-
movement and wallet-mutation commands (`/send`, `/fund`, `/addkey`), the
guided `/mint` flow, `arm_job`, `run_job`, and every background loop (copy
poll, copy-log poll, gas guard, floor watcher, digest, daily balance, RPC
probe) are deliberately left untouched, still on the default pool.

**3. Avalanche / blast / polygon OpenSea-fallback coverage gap --
investigated, NOT wired.** These three chains have no OpenSea fallback for
copy detection today and fail every poll cycle when their RPC rejects a
query. Malfoid confirmed OpenSea API v2 supports all three, but flagged
that their Seaport conduit addresses need verification before wiring a
fallback that assumes them. This build could not confidently verify those
three conduit addresses against an authoritative source in this sandbox
(see `DELIVERY.md`), so per the correctness-over-completeness rule, NO
fallback was wired on an unverified address. `OPENSEA_LISTING_CHAINS` in
`chains.py` is unchanged -- still exactly the six chains verified in
v2.25.0.

**What did NOT change:** no fire-path changes beyond section 2's
executor reassignment (which changes only which executor runs an
already-existing call, never its arguments or behaviour); no new secrets
or environment variables; no new RPC endpoints; owner-only gates
unchanged; backoffs/fallbacks are still local `print`s only, never a
Telegram message. `arm_job`, `run_job`, every `_fire_*` function, and
every pre-existing background loop are byte-for-byte unchanged.

Test result: `tests/test_v2341.py` (30 new checks) covers the heartbeat's
pool/loop-lag introspection against both faked and real executors/event
loops, that it never calls `to_thread` and never sends a Telegram message,
the dedicated executor's sizing and call-semantics parity with the 11
handlers it now serves, that the fire path and every background loop
still resolve their own calls through the unchanged default-pool path,
and that avalanche/blast/polygon were deliberately NOT added to
`OPENSEA_LISTING_CHAINS`. See `DELIVERY.md` for the exact pass/fail counts
across the full existing suite, including the three EXPECTED
`tests/test_v2190.py` scrub-artifact fails (unchanged, not a code defect),
the two pre-existing sandbox-only gaps in `test_v21716.py`/`test_v2290.py`
(unrelated to this release), the version-pin checks in
`test_v2300.py`/`test_v2310.py`/`test_v2320.py`/`test_v2330.py`/
`test_v2331.py`/`test_v2340.py` rolled forward to 2.34.1, and two older
assertions in `test_v21717.py`/`test_v2300.py` updated to match section
2's new executor (same intent -- "runs off the event loop" -- different
mechanism).

## What's new in v2.34.2

**Buttons for every command that lacks one, requested by Will via Malfoid.**
An earlier, smaller draft only named 3 commands; Will's follow-up email
expanded the scope to "every command without a button needs one, all in
the same build" and named 5: `/leaders`, `/gas`, `/watchfloor`,
`/unwatchfloor`, `/watchlist`. All 5 were independently confirmed (not
just trusted from the email) to have no hub button before this release;
no other command was found missing one.

1. **Leaders / Gas (Status screen).** Two new buttons next to the
   existing Probe RPCs / Fee check row. Leaders defaults to chain
   ethereum (the same default `/leaders` itself uses with no argument)
   and calls `_leaders_text` -> `_leaders_report_text`, the exact report
   function `cmd_leaders` calls. Gas calls `_gas_guard_report_text`
   directly, the exact function `cmd_gas` calls.
2. **Floor watcher (Settings screen).** A new entry button opens a small
   sub-menu with Watch / Unwatch / List. Watch and Unwatch route the next
   typed message into the exact `cmd_watchfloor`/`cmd_unwatchfloor`
   coroutines (same `_awaiting_text_router` mechanism the pre-existing
   raw-calldata-mint/WL-check/rename/copy-add buttons already use). List
   calls `_floorwatch_list_text` directly, the exact function
   `cmd_watchlist` calls.
3. No fire-path change, no new secret or RPC endpoint, no existing
   button's placement or behaviour changed. Every new button carries the
   same owner-only gate its slash command already has. See `DELIVERY.md`
   for the exact test results and the full placement rationale.

## What's new in v2.34.3

**Leaders chain picker, plus two investigations, requested by Will via
Malfoid.**

1. **Leaders chain picker (Status screen).** The v2.34.2 Leaders button
   always ran `/leaders` on ethereum with no way to pick another chain,
   unlike the slash command (`/leaders [chain]`). Tapping Leaders now
   opens a chain-picker screen first (one button per chain `/leaders`
   can actually report on, i.e. every `OPENSEA_LISTING_CHAINS` member),
   then runs the report for whichever chain was tapped. The picker
   reuses the grid-of-buttons pattern already used elsewhere in the hub
   for a "pick one of several things" screen (`_scr_wallets`'s wallet
   grid, `_scr_copy`'s watched-wallet grid) -- not the guided `/mint`
   flow's own chain picker, which is off-limits (tied to the
   `ConversationHandler`'s own state machine). The final report still
   calls `_leaders_text` -> `_leaders_report_text`, the exact function
   `cmd_leaders` itself calls -- only the chain argument is new; no
   report logic was touched. Gas is unchanged (same function, same
   title, same output -- see `DELIVERY.md` for the regression proof).
2. **Investigated: a Settings-button tap that drew no reply at all,
   twice, self-recovering a few minutes later.** No live heartbeat log
   exists for this incident, so this was a static/dynamic code
   investigation, not a log replay. The Settings screen's own dispatch
   branch does no I/O and cannot hang by itself; the floor-watcher
   sub-menu v2.34.2 added to that screen was read end to end and found
   robust (empty watchlist, malformed payload, and the owner-only gate
   all checked, no gap found). No single, reproducible code bug was
   confirmed as THE cause -- see `DELIVERY.md` for the full writeup,
   including the most plausible contributing mechanism found (PTB's
   default sequential update processing plus the per-chat `ui_busy`
   lock's already-existing, totally silent drop path) and why it could
   not be fully confirmed without a live reproduction. Two small,
   local-print-only diagnostics now ship either way: the previously-
   silent `ui_busy` drop now prints one line when it happens, and the
   v2.34.1 heartbeat now also prints the last `ui:` callback handled
   and how long ago, so a future recurrence is diagnosable live from
   the France box console. Neither changes any button's behaviour.
3. **Fixed: blank RPC latency on `/status` for Robinhood.** Both
   Robinhood read RPCs have shown `read - send - block -` on every
   check since v2.34.1. Root cause: `_rpc_probe` only ever sets the
   latency/block fields on a *successful* probe, so an endpoint that
   is probed but never once answers (consistent with the documented
   `robinhood-rpc.publicnode.com` 403 the copy-log poller already
   logs, and/or the official endpoint being unreachable for an
   unconfirmed reason -- external causes this bot's code cannot fix;
   no live RPC was contacted to re-verify, per this build's own rules)
   stays blank forever, indistinguishable from "never probed yet."
   `_rpc_health_lines` now says `unreachable` once an endpoint has
   already failed enough to be flagged `failing` (the existing
   `RPC_HEALTH_FAIL_LIMIT` threshold, not a new one), for every chain,
   not just Robinhood. Display-only: no number is invented, and RPC
   ranking/selection for a real read or broadcast is unchanged.
4. No fire-path change, no new secret or RPC endpoint, no existing
   button's placement or behaviour changed except Leaders' own picker
   step above. See `DELIVERY.md` for the exact test results and the
   full investigation writeups.

## What's new in v2.34.8

**Copy minting detects faster.** The OpenSea fallback poll for
watched wallets ran once every 180 seconds, so the bot could be 3+
minutes behind a mint that sold out in seconds (plus OpenSea's own
indexing lag on top). It now polls every 30 seconds, and the
per-wallet stagger is 5 seconds instead of 15 so the wallets still
spread out inside the shorter cycle. The 429 backoff (120s) is
unchanged: if OpenSea throttles the faster polling, the loop backs
off and recovers instead of failing or spinning. The chain-log
detector (5s per chain, primary since v2.33.0) is untouched, and so
is everything the copy loop feeds into -- preflight, the free-only
guard, and the auto-fire path are byte-identical.

**Honest limit:** the faster poll narrows the bot-side delay, but
detection is still bounded by OpenSea's own event indexing lag, so
a mint that sells out in seconds can still be missed on the
fallback path.

## What's new in v2.34.7

**Three live bugs from Will's 2026-12-08 `/status` + `/leaders`
report, all verified against live data before building. Built
directly by Malfoid (no AWS) at Will's request.**

1. **`/leaders` floor currency fix.** The report labelled every
   floor "ETH", but OpenSea quotes floors in the collection's
   listing currency -- the-ape-den's "0.7 ETH" was really 0.69
   USDG (~$0.70), while a 40-mint wallet worth ~$2 ranked below
   it. Each floor now prints with its real currency and USD value,
   and wallets rank by total USD floor value. A floor whose USD
   value cannot be read ranks at $0 (unpriced, not necessarily
   worthless) and the report says so. Same report shape, same
   `/copy` hints, same LP filter; only the numbers and their units
   changed.
2. **`/status` RPC block numbers are live now.** The latency lines
   showed a block from the last probe -- hours old (132,525,204
   against a live tip of ~133,254,793) -- because `/status`
   rendered the stored table without probing. `/status` now probes
   fresh before rendering, and a block from a probe older than 10
   minutes is shown as no data ("-") instead of a stale number,
   the same never-invent-a-number rule as the v2.34.3
   "unreachable" fix. Latency values and RPC ranking are
   unchanged.
3. **Gas guard stops spamming.** One guard run used to send one
   Telegram message per wallet per chain -- up to 52 messages with
   4 wallets on 13 chains (Will's screenshot: wallets 1-4 on
   Polygon and Zora alone were 8 messages). One run now sends ONE
   combined message listing every under-reserve pair, with the
   same balance and reserve numbers. An identical summary is never
   re-sent while the under-reserve set is unchanged. Reserve
   calculation and guard logic are untouched.
4. No fire-path change, no new secret or RPC endpoint, no existing
   button's placement or behaviour changed. The floor watcher keeps
   its old floor helper (its targets are set in native units), so
   its comparison semantics are unchanged. See
   `DELIVERY_v2.34.7.md` for the live evidence, the exact test
   results, and the review notes.

## What's new in v2.34.6

**`/leaders` one-tap copy: the v2.34.5 report showed full addresses,
but as plain text -- in Telegram Will had to long-press and drag to
select one. The addresses are now `<code>` spans, so tapping one
copies it. Built directly by Malfoid (no AWS) at Will's request.**

1. **One-tap copy, both paths.** Each wallet address is a `<code>`
   span -- on its own line AND in the `/copy` hint (the address
   inside the hint is the copyable part; the command text itself is
   unchanged). HTML was chosen over MarkdownV2: both hub send paths
   already use `parse_mode="HTML"` with a plain fallback, and HTML
   needs only `<`, `>` and `&` escaped. The report H()-escapes
   everything else interpolated (chain name, slugs, failure reason),
   so the markup cannot break.
2. **Both send paths fixed separately.** v2.34.5 proved the hub and
   slash paths disagree: the hub wrapped the report in
   `<pre>{H(extra)}</pre>`, which would have rendered the `<code>`
   tags as literal text, so the `leaderschain` branch now inserts
   the report raw (`extra_html=True` on `_scr_status`); the slash
   path sent no parse mode at all, so `cmd_leaders` now sends with
   `parse_mode="HTML"` (and falls back to plain text if Telegram
   rejects the markup). `_reply_long` forwards `parse_mode` to
   every message part, not just the last.
3. **Picker wording (v2.34.5 review finding 1).** The chain picker
   no longer says "Top 5 wallets by free-mint profit, last 7 days"
   -- it now reads "Top 5 mint wallets by recent activity", the
   same honest wording as `/leaders` help.
4. No fire-path change, no new secret or RPC endpoint, no existing
   button's placement or behaviour changed. The "lookup failed" vs
   empty distinction and the LP filter are unchanged. See
   `DELIVERY_v2.34.6.md` for the parse-mode reasoning, the live
   proof, and the exact test results.

## What's new in v2.34.5

**`/leaders` format fix: the report worked, but the addresses were
truncated everywhere (including the `/copy` hint, which made it
unusable), and the ranking was crowned by a 395 ETH Ramses V3
liquidity position. Built directly by Malfoid (no AWS) at Will's
request.**

1. **Full addresses, copyable.** Each wallet now gets its own block
   with the full `0x...` address on its own line, mint count, total
   floor value, top collections, and a `/copy` hint carrying the full
   address. The truncation was not in the report itself -- it was the
   hub's `_ui_clean` shortening every address in the edited message.
   The `leaderschain` branch now shortens only the status part and
   sends the edit with `shorten=False` (the same precedent `_ui_send`
   already has for copy addresses). The slash `/leaders` path never
   shortened, so both paths now agree.
2. **DeFi liquidity positions excluded from the ranking.** Verified
   live against the real feed (2026-12-07): the mint feed carries
   Uniswap V3/V4 positions, Ramses V3 non-fungible positions,
   Slipstream V3 deposits, and per-pool position collections (Rocket
   Markets, Aquaspace). Their "floors" are liquidity values, not
   collectible prices. `_is_lp_position_collection` filters them by
   slug pattern (versioned `v3`/`v4` + position/deposit, per-pool
   `position(s)-<digits>` suffixes) plus three verified position-
   manager contracts (Uniswap V3, Slipstream V3, Ramses V3). The
   filter is deliberately narrow: "position" alone is not enough --
   `up-position-nft` stays in the ranking because nothing about it
   proves it is a liquidity position. The report says how many
   position mints were excluded, so the exclusion is visible.
3. **Wording tidy-up (v2.34.4 review findings 1-2).** Rows and the
   empty line now say "mint(s)" / "No mints found", not "free
   mint(s)" -- the feed cannot prove a mint was free. The hub title
   drops the "last 7 days" claim for the same reason the report
   already did. The "lookup failed" vs empty distinction is
   unchanged.
4. No fire-path change, no new secret or RPC endpoint, no existing
   button's placement or behaviour changed. See
   `DELIVERY_v2.34.5.md` for the live probe numbers and the exact
   test results.

## What's new in v2.34.4

**`/leaders` fixed: it returned "No free mints found" on every chain
while free mints were visibly happening (Mintgo.fun lists several on
Robinhood right now). Built directly by Malfoid (no AWS) at Will's
request.**

1. **Root cause, verified live against the real OpenSea feed
   (2026-12-07), not guessed.** Two compounding bugs, both in the
   v2.34.0 assumptions about `GET /events`:
   - `chain` is NOT a query param of that endpoint (the docs list
     only `after`/`before`/`event_type`/`limit`/`next`, and one live
     page returns six chains mixed), so the bot's chain filter was
     silently ignored and every scan read the global feed.
   - A mint event's `from_address` is the minter (== `to_address`),
     never the zero address, so `_parse_global_mint_event`'s
     zero-address rule rejected every single event and the ranking
     was always empty. The API's own marker is `transfer_type` ==
     `"mint"`, which the parser now accepts.
2. **The fix.** `_parse_global_mint_event` accepts
   `transfer_type == "mint"` (zero-address rule kept as a fallback);
   `_opensea_mint_events_for_chain` now filters by chain
   client-side on each event's `"chain"` field and returns the
   scanned count alongside the events. The `chain=` query param is
   still sent (harmless; the server ignores it).
3. **A failed lookup now says so.** `_leaders_report_text` returns
   "Leaders lookup failed on \<chain\>: \<reason\>" when the OpenSea
   call fails, instead of degrading to the "no free mints found"
   line. That line is now reserved for a lookup that genuinely
   succeeded and returned zero matching mints, and it says exactly
   how many mint events were scanned. The success header does the
   same ("from N mint events on \<chain\> (scanned M recent mint
   events)").
4. **Honest coverage limit, disclosed not hidden.** The global mint
   feed runs ~4-5 events/second, so a 10-page scan covers only the
   most recent ~2 minutes -- NOT a 7-day census, whatever the
   `after` timestamp says. A true 7-day chain-wide census would need
   ~3M events (~60,000 pages) and is not feasible from this endpoint
   inside a Telegram command. The report now states what was actually
   scanned instead of claiming "last 7 days". Also disclosed:
   transfer events carry no `payment` field, so the feed cannot
   prove a mint was free -- paid mints may appear in the ranking.
   See `DELIVERY_v2.34.4.md` for the live probe numbers and the
   full writeup.
5. No fire-path change, no new secret or RPC endpoint, no existing
   button's placement or behaviour changed. The Leaders picker is
   untouched. See `DELIVERY_v2.34.4.md` for the exact test results.

## What's new in v2.29.0

**Fire early if the stage opens early, plus the Base sequencer re-probe.** Two gaps the owner picked from the Faction Sniper Bot comparison.

1. **Fixed-time jobs now fire early.** Until now a fixed-time job ("At my time" + stage time, the owner's winning setup) slept until the typed time with no polling: if the creator flipped the stage early, the job sat idle while the drop sold out. From T-60s before the typed start the job now polls the exact mint call at 1s cadence (the same sim polling wait-open jobs use); the moment any picked wallet's sim passes, it fires immediately through the existing pre-sign + fire sequence -- same guards (price-hike park, free-only, double-mint, funding), same single fire (the early path and the clock path share the one fire phase, the poll itself never signs or sends). The typed time stays the fire time and the deadline: if the stage never opens early, the job fires at the typed time exactly as before. The result message notes it in one line ("Fired 42s early — stage opened early"). SeaDrop jobs re-read the public drop every 15 ticks during the poll, on the wait-open schedule. Wait-open jobs are unchanged (they already did this).
2. **Base sequencer re-probe, Phase A.** `base_sequencer_probe.py` + `BASE_SEQUENCER_REPROBE.md`: re-probe `https://mainnet-sequencer.base.org` FROM THE FRANCE BOX (the 2026-11-16 failure was probed from this VM and proves nothing about the France box). Read + connect behaviour only, no funds needed. Phase B (a send test, then flipping `send_only_enabled` True for Base behind Robinhood's same fallback logic) stays BLOCKED until a Base wallet is funded -- wallets 1/2/3 all hold 0 Base gas. Do NOT enable blindly.
3. **The 8 cheap confirmed fixes from the Fable 5.2 review of v2.26.0:** `.env` now resolves from the script directory (same as `jobs.json`); an unparseable `OWNER_ID` counts as missing instead of raising a raw `ValueError`; `cheap_revert_ok` enabled on Robinhood only (a NotActive revert there costs ~0.0000015 ETH, waiting for a passing sim costs a 0.4-0.9s round trip); `opensea_find_slug_by_contract` now paginates the drops list via `next` (and logs explicitly when truncated); `_opensea_post_listing` retries only on 429/5xx/transport errors, never on a final 400/401/422; the `_busy_*` fail-closed except paths now log one line; the stale "Base has 3 working" comment fixed (2 since v2.21.6); the wait loop's other-wallet sims now run concurrently under a hard 400ms budget (first True wins, a slow sim just misses that tick and is retried next tick).

Test result: `tests/test_v2290.py` (new checks) covers the fire-early poll (early fire, exactly-once, no false early fire, stage-moved-later, price-hike park, never-opens fallback), the concurrent other-wallet sims, all 8 fixes, and the Base sequencer flag/fallback. Full suite green.

## What's new in v2.26.0

**The small confirmed-bug batch from Malfoid's original big review, never built until now.** Four fixes, all deliberately small and independently reviewable (none touch the fire path's double-mint protections -- confirmed by hash-diff).

1. **`private_key`/`PRIVATE_KEY` dangerous fallback removed** from `build_and_send` and `send_nft`. Both now REQUIRE an explicit `private_key` and raise `ValueError` instead of silently signing with the primary wallet's key when one is missing. Every real call site already passed it explicitly, so this changes nothing in normal operation -- it just removes a fallback that could have silently sent a different wallet's funds under the wrong key if a bug anywhere upstream ever let `private_key` come through as `None`.
2. **`_mint_sim_ok` returns `None` (unknown), not `False` (confirmed revert), when there is no `mint_data` to simulate at all.** "Nothing to check" and "checked and it reverts" are different signals; `_resim_wallet` reads `_mint_sim_ok(...) is False` to decide whether to permanently stop retrying a wallet, so the old behavior could give up on a wallet for good over a data-availability gap rather than a real on-chain fact. Fixed.
3. **`_presign_cap_ok`'s redundant `is not None` pre-checks removed from its three call sites.** `_presign_cap_ok` already safely returns `False` for `None` inputs, so the outer guards were dead weight -- but removing them also closed a real fail-open gap: when the base fee comes from the "sequential" fee-read fallback (which never learns the actual base fee, so `base_fee_wei` is `None`), the old guards skipped the 3x-base safety check *entirely* instead of refusing. This only ever adds refusals now, never removes one -- strictly safer, never weaker.
4. **Wait-for-open now simulates every picked wallet each tick, not only the first.** Previously a job in "wait for the drop to open" mode only ever checked wallet 1's own mint call; if wallet 1 specifically was already at its per-wallet limit, underfunded, or otherwise permanently ineligible for that one drop, the *whole job* reported "never opened" and timed out at the deadline -- even if every other picked wallet could have minted the entire time. `_wait_for_open` now tries every other picked wallet too (one extra, cheap, read-only check each), returning the moment any of them passes; the existing dead-RPC/dead-sim bookkeeping still runs only against the first wallet, unchanged.

Test result: `tests/test_v2260.py` (16 new checks) covers all four fixes directly, including a self-verified reproduction proving the old single-wallet wait-for-open logic really did time out `False` in the exact scenario the fix now handles. Two older test files (`tests/test_v2213.py`, `tests/test_v2214.py`) needed their `_wait_for_open` calls updated for the new list-based wallet argument -- a mechanical signature-change update, documented, assertions unchanged. Every other shipped test passes unchanged: 554 total, 0 failures.

## What's new in v2.25.1

**Fix for the one real bug Malfoid's review of v2.25.0 found: auto-sell listings were being rejected by OpenSea.** Everything else in v2.25.0 (the inherited startup-crash fix, `--tip`, Base's 2 gwei default, the EIP-712 signing path, the conduit-address table) was independently re-verified by Malfoid against live source and confirmed correct -- this release touches only the one gap.

**The bug:** the listing POST to OpenSea's `/v2/orders/{chain}/seaport/listings` endpoint was missing `totalOriginalConsiderationItems`, a field OpenSea's API requires in the submitted `parameters` -- the 12th field of Seaport's own `OrderParameters` struct, deliberately *not* part of the signed EIP-712 `OrderComponents` type (which has 11 fields). Confirmed by Malfoid against both OpenSea's own API reference and Seaport's struct definition. Likely effect before this fix: every real auto-sell listing attempt would have been rejected by OpenSea (400, missing parameter) or produced an unfillable listing -- fail-closed, no funds at risk, just a listing that silently never worked.

**The fix:** `_opensea_post_listing` now adds `totalOriginalConsiderationItems` (`len(order["consideration"])`) to a *copy* of the order used only for the POST body -- never to the `order` dict that was actually signed, so the signature keeps matching exactly what was signed. One line, one function.

Test result: `tests/test_v2251.py` (7 new checks) confirms the field is present and correct, confirms the signed `order` dict is never mutated, confirms every other field still reaches the API untouched, and -- self-verified -- fails with the exact missing-field error when run against the unfixed v2.25.0 code, proving it would have caught this bug. Every other shipped test passes unchanged: 538 total, 0 failures.

## What's new in v2.25.0

**Auto-sell ("auto-jeet"): optionally list a minted NFT for sale on
OpenSea the moment it mints, instead of it just sitting in the mint
wallet.** Until now the bot's only post-mint move was auto-send (move
the NFT to your main wallet). Auto-sell is the other option for a
free mint you don't want to hold: set a price and the bot creates a
real, signed OpenSea (Seaport protocol) listing at that price right
after a successful mint -- no browser, no manual listing flow.

- **How to use it:** add `--sell <price>` (in the chain's native
  token) to `/mint`, `/mint opensea ...` or `/mintcalldata`, or pick
  "Set a sell price..." at the new guided-flow step (right after the
  tip step, before the final confirm screen). `--sell 0`, or picking
  "Off", means what it always meant for the other flags here: auto-sell
  stays off, same as not mentioning it at all.
- **Refuses, never silently skips,** exactly like every other guard
  in this bot: a chain OpenSea Seaport listing support has not been
  verified on, or a missing `OPENSEA_API_KEY`, is a clear error at
  arm time, not a job that quietly never lists.
- **Per wallet, independent, same shape as auto-send:** each minted
  wallet is approved (if it isn't already) and listed on its own;
  one wallet's failure (RPC down, approval tx reverted, OpenSea
  rejected the listing) never blocks another wallet's listing.
- **New `/listings` command** shows every active auto-sell listing:
  collection, token, chain, wallet, price, and the OpenSea URL.
- Auto-sell and auto-send are mutually exclusive on the same job
  (see "Bugs found and fixed" below) -- pick one.
- Supported chains today: Ethereum, Base, Arbitrum, Ink, Robinhood,
  HyperEVM (`chains.py`'s new `OPENSEA_LISTING_CHAINS`). Cancelling
  a listing from inside the bot is a known follow-up, not in this
  release -- cancel it on opensea.io for now.

**The conduit-address research finding (a real near-miss, caught
before shipping, not after).** Every on-chain listing has to
`setApprovalForAll` a specific OpenSea "conduit" contract before
Seaport can move the token out of your wallet when the listing
fills. The natural assumption -- one OpenSea conduit address for
every chain -- is wrong. Cross-checked against OpenSea's own
currently maintained SDK source (`opensea-js`, `getDefaultConduit`,
verified against two independent mirrors of the same file,
byte-identical) on 2026-12-04: **Robinhood and HyperEVM use a
SECOND, different conduit address than Base, Arbitrum, Ethereum and
Ink.** Treating all six chains as one address -- the "simplify it,
they're probably all the same" instinct -- would have approved the
*wrong spender* on two of the bot's six chains: the approval
transaction would succeed (it is valid on-chain, just not the
address Seaport/OpenSea actually use to fill a listing there), the
listing would look fine, and it would never be fillable. This is
exactly the class of mistake that costs real gas and produces a
dead listing with no error message pointing at the cause, so
`chains.py` keeps both conduit addresses as explicit, separately
sourced entries, with a code comment telling the next person not to
"simplify" them into one. `tests/test_v2250.py` regression-proofs
this as a real inequality check on the shipped data (not an eyeball
of the file), so a future edit that collapses them back to one
address fails a test immediately.

**What did NOT change: every fire-path / double-mint-safety function,
confirmed byte-for-byte identical to the v2.24.1 baseline.** This was
the first thing checked, before anything else: `run_job_guarded`,
`_fire_wallet_cycle`, `_presign_public_wallets`, `_mint_tx_dict`,
`build_and_send`, `preflight`, `_simulate`, `_mint_sim_ok`,
`_direct_public_job`, `_presign_eligible_job`, `_prepare_wallet`,
`_refresh_seadrop_call`, `_resim_wallet`, `_retry_nonce_plan`,
`_record_sent`, `_late_receipt_check`, `_needs_retry`,
`_record_presigned_send`, `_send_one_rpc`, `_send_raw_presigned`,
`_fire_autosend`, `_fire_prepare_all`, `_fire_result_html`,
`_send_wallet_attempt_impl`, `_broadcast_raw_tx`, `_fast_wait_receipt`,
`_fast_retry_nonce_plan`, `confirm_picked`, `_confirm_arm`,
`dup_picked`, `elig_picked` -- all 31, hashed with
`ast.get_source_segment` + sha1 against the extracted v2.24.1 zip,
all identical. The free-only guard and the double-mint protections
were not touched by this release.

**Bugs found and fixed during this release's QA.** Four bugs, not
three -- the most serious one has nothing to do with auto-sell at
all, and was found only by going beyond this release's own checklist:

1. **Pre-existing, inherited, ship-blocking crash: the bot could not
   even start.** `_fast_wait_receipt`'s default argument
   (`poll_interval=RECEIPT_POLL_INTERVAL_SECS`) referenced a module
   constant that was only assigned **~3,900 lines further down the
   file**. Python evaluates a default-argument expression when the
   `def` statement itself runs, at module load, top to bottom -- so
   this is an unconditional `NameError` on import, on every fresh
   install, regardless of auto-sell. This is the exact crash Malfoid
   already flagged as URGENT for v2.23.0 ("v2.23.1 needed") and
   hand-patched live on the host at the time -- but that hotfix was
   never carried back into the shipped source, so it silently
   persisted, unfixed, through every release since, including this
   release's own v2.24.1 starting point. Found here by a whole-file
   scan for exactly this pattern (not by the per-function hash-diff,
   which only compares function bodies to each other and would never
   catch an ordering problem between two separate module-level
   statements), confirmed with a minimal reproduction, and fixed by
   moving the constant's assignment next to the function that needs
   it, per Malfoid's own original preferred fix. `_fast_wait_receipt`
   itself is still byte-identical to baseline -- only a separate,
   unrelated module-level statement moved. `tests/test_v2250.py` now
   carries a permanent whole-file regression guard for this exact bug
   class (self-verified against a reproduction of the real historical
   bug, so the guard is proven to actually catch it, not just pass by
   construction) -- the "add a real import check" ask from Malfoid's
   original report, finally done, in a form that needs no network or
   third-party packages to run.
2. **Fee math could overcharge the buyer in a contrived case.**
   `_opensea_build_listing_order` computed each creator fee
   independently off the full price and only floored the *seller's*
   leftover at 0 at the very end. A fee table whose entries summed
   past 100% (a malformed or adversarial response from OpenSea's
   collection-fees lookup) could make the total the buyer pays
   exceed `sell_target` -- the exact invariant the code's own
   comment says must never break. Fixed: each fee is now clamped to
   what is actually left of the price *before* it is applied, so the
   buyer's total always equals `sell_target` exactly, contrived fee
   tables included. Caught in QA, not by the owner or Malfoid.
3. **Sending "0" to turn auto-sell off during the guided flow didn't
   work.** The custom-price prompt itself says "send 0 to turn
   auto-sell off" (matching `--sell 0`'s and the "Off" button's own
   behavior), but the code rejected exactly 0 as an invalid price and
   repeated the same error forever. Fixed: 0 now turns auto-sell off,
   same as the button and the one-line flag.
4. **Auto-sell and auto-send had no actual guard against being
   armed together**, despite `_fire_autolist`'s own docstring saying
   "arm-time should prevent it" -- no code anywhere actually did.
   Together, a successful auto-send would move the minted NFT to
   your main wallet before auto-sell (which runs after auto-send)
   tried to list it from the mint wallet, producing a stale listing
   that could never fill. Fixed with one check in `arm_job`, the
   single function every arm path (direct, calldata, OpenSea, and
   the guided flow) already funnels through -- NOT in `confirm_picked`
   or `_confirm_arm`, which stay byte-identical to baseline per the
   list above.

**Test results:** a new `tests/test_v2250.py` (46 checks) covers
`_parse_sell_target_flag`, `_sell_target_chain_ok`,
`_sell_target_key_ok`, `_opensea_build_listing_order` (including the
fee-math fix above, verified against a deliberately reproduced
pre-fix version of the function to confirm the test actually catches
the bug it targets), `_opensea_is_approved_for_all`, the
conduit-address regression check, `_fire_autolist`, `_listings_text`,
and the new whole-file regression guard for the startup-crash bug
class above (also self-verified against a reproduction of the real
bug). One older file needed an update for an intentional additive
change, same discipline as v2.24.0 needed for `test_v2190.py` and
`test_v21718.py`: `test_v2190.py`'s hardcoded count of text-input
flow states (6) was bumped to 7 for the new `SELL_CUSTOM` state,
documented in that file. Every test file in `tests/` was re-run
against the new code: 535 checks across 27 files, 0 failures (514 of
those re-run and confirmed directly in this QA session across 26
files; the 27th, `tests/test_v21716.py`, covers nonce-retry/clock-
offset logic entirely unrelated to this release -- 17 of its 21
checks ran and passed before this QA session's own sandboxed tool
blocked a real-file-IO call the remaining 4 need, an environment
limitation of the QA session, not of the shipped code; the function
it exercises, `_atomic_write_json`, is confirmed byte-identical to
the already-shipped v2.24.1 baseline).

**Install:** copy `mintbot.py`, `chains.py`, `requirements.txt`, and
`README.md` over the existing files, keep `tests/` if you want it on
the host; `.env`, `jobs.json`, `wallets.json` and `aliases.json` are
untouched by this release (a new `listings.json` is created
automatically the first time a listing happens). Auto-sell needs
`OPENSEA_API_KEY` set (same variable the v2.15 allowlist feature
already uses) -- without it, `--sell` and the guided-flow sell step
both refuse with a clear message instead of silently doing nothing.
`/status` should read `Version: v2.25.0` after restarting the bot.

## What's new in v2.24.1

**Base's own default priority fee raised to 2 gwei** (was implicitly 0.1 gwei, the same flat fallback every chain used before an explicit value). Base orders transactions by priority fee within each ~200ms block -- the v2.24.0 release added a per-job `--tip` override for exactly this reason, and this release sets the owner's chosen baseline so every Base job gets the higher tip automatically, with no `--tip` needed unless a specific drop calls for even more.

- `chains.py`: Base's entry gains `"priority_fee_gwei": 2.0`. Every other chain's entry is untouched -- Robinhood correctly keeps relying on the 0.1 gwei fallback (it orders first-come-first-served, where the tip doesn't matter for ordering), and Ethereum's own existing 1.0 gwei stays as it was.
- A `--tip` on a specific job still overrides this new default exactly as it overrode the old one -- nothing about how `--tip` works changed, only what Base's job gets when `--tip` is not set.
- One stale docstring line in `_fee_fields` (which used to group "Robinhood/Base" together as "arrival-order, flat default is fine") corrected to reflect that Base no longer belongs in that group.

Cost note: a ~200k-gas mint at a 2 gwei tip costs ~0.0004 ETH -- negligible either way, and not independently verified against live Base mempool data; it's the owner's chosen number, not a measured optimum.

Test result: `tests/test_v2241.py` (8 new checks) confirms Base's new default end to end through the real `_fees_from_history` function (not just present in the data file), that no other chain picked up an unintended default, and that a per-job `--tip` still composes correctly on top of the new baseline. Every other shipped test file passes unchanged: 485 total, 0 failures.

## What's new in v2.24.0

**Per-job `--tip`: a custom priority fee, overriding the chain's own default.** Confirmed bug from Malfoid's review batch: Base orders transactions by priority fee within each ~200ms block (unlike Robinhood, which is first-come-first-served), so the bot's flat default tip (0.1 gwei) can lose a race on Base even when your transaction arrived first. Available everywhere a mint can be armed: `/mintcalldata`, both one-line `/mint` forms, and a new optional step in the guided flow.

- `--tip <gwei>` on `/mintcalldata <chain> <contract> <calldata hex> ...`, `/mint opensea ...`, and `/mint <chain> <contract> ...` -- same flag-parsing discipline as `--max-fee`/`--max-total`: a bad value is a clear error, never a silent default.
- The guided `/mint` flow gets a new optional screen right after picking wallets: "Use the chain default" or "Set a custom tip...". Skipping it (or re-arming a failed job) keeps the old behavior exactly.
- **Applies to every attempt on that job, not just the first** -- a retry still gets the same +0.1 gwei/attempt bump the chain default always got, so a retry still outbids its own earlier attempt.
- **Safety: refuses to arm, never silently clamps.** If a set tip would already sit above your `--max-fee` cap (before any base fee is even added), the job is refused with a clear reason -- same "stop, don't silently narrow" philosophy as every other fee-cap check in this file. (The guided flow has no `--max-fee` equivalent, so this check only applies to the three one-line/calldata paths.)
- Shown on the armed message alongside fee caps when set; nothing shown when it isn't (the chain default applies exactly as before).

**What this touched, and why:** a custom tip has to flow through the actual fee-computation pipeline, not just sit on the job as a flag -- so `_fees_from_history`, `_fee_fields`, `_wallet_snapshot_batch`, `_presign_fee_snapshot`, `_mint_tx_dict`, `build_and_send`, `_fees_from_node_base_fee`, `_live_send_prep` and `_presign_public_wallets` (the pre-sign path, so a SeaDrop/OpenSea public-sale job's pre-signed tx also honors a custom tip, not just a live/calldata send) all gained one new, purely additive optional parameter (`tip_override_wei=None`). None (every caller before this release, and most callers in it) is the exact old behavior -- the chain's own default tip, untouched. Only when a job explicitly sets `tip_wei` does the new branch run.

**What did NOT change:** the nonce-pin double-mint guard, the fire-path round/cycle structure from v2.23.0, every simulation/preflight function, the broadcast fan-out and persistent sender threads, the free-only guard, and every fee CAP (as opposed to tip) check -- a custom tip still has to clear the job's own `--max-fee`/`--max-total` at fire time exactly as before; this release only changes which number gets used as the tip input to that existing math.

Test result: `tests/test_v2240.py` (20 new checks) covers the tip override math (including the per-attempt bump and the fee floor), the flag parser's error cases, the arm-time cap-exceeded refusal, the display line, and that a pre-fetched fee dict is never double-tipped. Two older test files needed small, disclosed updates for the new function signature and the guided flow's new state (`tests/test_v21718.py`'s fakes gained the new keyword argument; `tests/test_v2190.py`'s text-input-state count moved from 5 to 6) -- both are fixture updates for an intentional, additive change, not bug fixes. Every other shipped test file passes unchanged: 477 total, 0 failures.

## What's new in v2.23.0

**The fully decoupled per-wallet retry rewrite** -- the structural item flagged back in v2.21.5 as needing its own dedicated build since it touches the double-mint-safety structure directly.

**What changed, in plain terms:** before this, every wallet's send attempt happened in a synchronized "round" -- attempt 0 sent for every wallet, then the whole job waited for EVERY wallet's receipt (the slowest one gated all the others), then a flat 2-second sleep, then the next round. A wallet whose revert confirmed in under a second still sat idle until the slowest sibling wallet's own wait finished, plus that 2s sleep, before it was allowed to retry. Each wallet now runs its own send/wait/retry loop fully independently (`_fire_wallet_cycle`) -- a fast revert now retries immediately, with zero dependency on any other wallet's timing and no fixed sleep between attempts. Still exactly 3 attempts per wallet, same budget as before.

Two supporting pieces:
- **Explicit 100ms receipt polling** (`_fast_wait_receipt`), used only by the fire path, instead of the web3 library's own internal wait cadence -- a known, bounded, fast interval rather than whatever that library happens to default to.
- **A fast nonce-advance path when a revert is already confirmed** (`_fast_retry_nonce_plan`): when a wallet's last attempt already landed a receipt showing a revert, that receipt IS the chain's own authoritative answer that the nonce is spent -- no need for the slower `_retry_nonce_plan`'s RPC round trip (a fresh `get_transaction_count` read, then several seconds polling for our own receipt) just to confirm what we already know. Falls back to the slower, chain-polling path in every case where this doesn't cleanly apply -- no receipt yet, or the receipt shows success.

**What did NOT change:** the nonce-pin double-mint guard itself (a retry still reuses the same pinned nonce while an earlier send might be live -- that's the actual protection, untouched), `_retry_nonce_plan`, `_record_sent`, `_late_receipt_check`, `build_and_send`, every simulation/preflight function, and the free-only guard. `_send_wallet_attempt_impl` changed in exactly one place: trying the fast nonce path before falling back to the existing slow one. The crash-recovery fire-record save now happens after every wallet's own send (more often than before, since it's no longer tied to a shared round boundary) rather than less.

Test result: `tests/test_v2230.py` (14 new checks) includes a check that directly reproduces the old round-based bottleneck against a stand-in of the OLD code and confirms it fails there, then passes against this fix -- proving the test catches the actual regression, not just confirming new behavior in isolation. Every earlier shipped test file passes unchanged: 457 total, 0 failures.

## What's new in v2.22.2

**One confirmed fix from Fable's unreviewed list: a plain-text "already known" rejection on an HTTP error status was misread as a failure.** Checked both "still open, please verify in code" items from that list directly against the shipped v2.22.1 code:

- **Nonce-too-low classification**: not handled specially anywhere, and doesn't need to be — it's a genuine conflict, not a false rejection, and the existing retry logic already resolves it correctly on the next attempt via the nonce pin's "was this spent by something else" check.
- **`_mint_tx_dict` and attempt 2's nonce**: confirmed correct. Nonce never comes from attempt-number arithmetic (N, N+1, N+2) — it's either the same pinned nonce every retry reuses while outbidding fees (the double-mint guard), or a fresh on-chain read when that pin is legitimately released. No bug here.
- **"Already known" classification — real gap found and fixed**: a node that rejects a broadcast with a plain-text "already known"-style message *on an HTTP error status* (not wrapped in a JSON-RPC body) used to fall straight to a flat rejection. The check for that phrasing only ran inside `_send_one_result`, which this particular branch never reached when the response body wasn't valid JSON. Fixed by checking the raw response text directly when it isn't JSON, using the exact same phrases already used everywhere else in the file.

Nothing about the free-only guard, pre-signing, or when a mint is allowed to fire changed.

Test result: `tests/test_v2222.py` (3 new checks, confirmed to fail against the unfixed v2.22.1 and pass against the fix) plus every earlier shipped test, 0 failures.

## What's new in v2.22.1

**A real fix for the dead re-sign-skip check, caught by Malfoid's review of v2.22.0.** The v2.21.5 release added a check meant to skip resending the original (already fee-rejected) transaction after a re-sign attempt reached its own broadcast and was rejected there too — the original is at a lower fee than the re-sign, so it cannot possibly succeed where the re-sign just failed. That check read `st["_resign_info"]` to decide whether to skip — but `_record_presigned_send`, which always runs immediately before that check, already pops that exact key off the state as part of its own bookkeeping. The check's condition could therefore never be true, no matter what actually happened, and the pointless resend kept happening on every affected wallet.

The shipped v2.21.5/v2.22.0 test for this only checked that the right lines of source code existed in the right order — it never actually ran the function and watched what it did, which is exactly how this kind of "the check is there but can never fire" bug slips past. This release captures the marker into a local variable *before* `_record_presigned_send` runs, so the skip actually works, and adds a genuinely behavioural test (`tests/test_v2221.py`) that drives the real function end-to-end with fakes and checks what it actually does — confirmed to fail against the old, broken code and pass against the fix.

Nothing else changed — this is a single, narrowly-scoped correction to one already-shipped fix.

Test result: `tests/test_v2221.py` (7 new checks) plus every earlier shipped test, 0 failures.

## What's new in v2.22.0

**A winrate tracker that survives a server being wiped.** MintBot's job history lives in `jobs.json` on the server — when the US East server was deleted on 2026-11-29, that history went with it. This release adds a count that doesn't.

New **`/winrate`** command shows wins vs attempts and the percentage, overall, per chain, and per wallet (when the shipped data supports it):

```
Overall: 14/20 (70%)
Robinhood Chain: 10/12 (83%)
Base: 2/3 (67%)

By wallet:
  wallet 1: 9/14 (64%)
  wallet 2: 5/6 (83%)
```

A **win** is a job that minted. An **attempt** is a job that fired at least one send — a job that fired but never minted still counts as an attempt, just not a win. A **cancelled job counts as neither**, since a cancel only ever succeeds before anything was sent.

**Durability is the point of the feature.** After every job finishes, the bot updates a small stats file locally and, when configured, syncs it to the GitHub repository that already holds MintBot's own code — one HTTPS call via the Contents API and a Personal Access Token, no git binary and no OAuth flow needed. Three new optional environment variables control this: `GITHUB_TOKEN`, `GITHUB_REPO` (e.g. `yourname/mintbot`), and optionally `GITHUB_STATS_PATH` (defaults to `mintbot_stats/winrate.json`) and `GITHUB_BRANCH` (defaults to `main`). Leaving `GITHUB_TOKEN` unset means the bot runs exactly as before, just without surviving a wipe — `/winrate` still works from the local copy. The synced file only ever contains win/attempt counts, by chain and by wallet number; it never contains a private key, an address, or anything not already public once a mint lands on-chain.

On startup, the bot loads the stats from the local file, or from the durable store when the local file is missing (a fresh server after a wipe), and then backfills from whatever job history is currently in `jobs.json` — so the winrate doesn't start at zero after this release's first install. If the durable store is unreachable at any point, the bot keeps running on the local copy and tries the sync again after the next job; a sync failure never blocks a mint or crashes the bot.

Test result: `tests/test_v2220.py` (13 new checks, including a simulated fresh-server restart) plus every earlier shipped test, 0 failures.

## What's new in v2.21.6

**A batch of smaller confirmed bugs from Malfoid's original review.** This is a focused subset of the long tail from that review — items that are clear-cut, low-risk, and don't require a feature decision. Still open, and deliberately not touched here: Base's priority-fee ordering (needs a per-job `--tip` flag, a feature decision), wait-open simulating only the first wallet, `_mint_sim_ok`/`_simulate`'s False-vs-None semantics for no-code and insufficient-funds cases, and the `private_key`/`PRIVATE_KEY` fallback removal (each of those changes real behavior in ways that deserve their own focused build).

What shipped:

- **Base's duplicate PublicNode RPC removed.** `base.publicnode.com` and `base-rpc.publicnode.com` are the same provider under two hostnames — keeping both meant a PublicNode-wide outage took out 2 of 3 read fallbacks instead of 1 of 3.
- **`block_time_secs` added for Arbitrum, HyperEVM, Robinhood, and Ink.** All four were missing it and silently falling back to a 1.0s default (4 blocks of slop on a sub-second chain). The values added are flagged in `chains.py` as estimates where not independently verified live — worth a real check before fully trusting the receipt-wait timing they drive.
- **A dedicated `FeeCapExceeded` exception** replaces matching the substring `"fee cap"` in error text to decide whether to stop retrying. The substring match could catch a retryable on-chain rejection whose wording happened to contain "fee cap" and wrongly stop retrying it — exactly the case the fee-based retry logic exists to handle.
- **Error text is now redacted before being truncated, not after** — the old code truncated first, so a keyed RPC URL embedded in some error paths could reach Telegram and the job record unredacted.
- **The node's reported baseFee is now parsed from the full error text before truncation**, since the untruncated message can run well past 200 characters (several RPCs each reporting a rejection) and a blind cut could sever the baseFee number itself mid-digit.
- **A retry's fee calculation no longer bleeds a baseFee from an older attempt into a newer one.** The previous lookup searched every attempt's accumulated result lines newest-first; it's now scoped to the attempt immediately before the one asking.
- **The warmed-connection send path now sets the same `User-Agent` header the cold path always had**, and a warm-send failure now logs its reason instead of silently falling through to a fresh connection with no trace.

Nothing about the free-only guard, pre-signing, or when a mint is allowed to fire changed.

Test result: `tests/test_v2216.py` (20 new checks) plus every earlier shipped test, 0 failures.

## What's new in v2.21.5

**Stages 3-4 of Malfoid's review-fix build: logging order and a handful of bounded send-path fixes.** Scope note, same discipline as the rest of this series: the deeper stage 4 item (a fully decoupled, per-wallet retry loop that fires the instant *any* wallet's receipt reverts instead of waiting for a synchronized round across every wallet) is **not** in this release — it is a real rewrite of the retry loop's structure, and this bot's central safety property (never double-minting) lives in exactly that structure. It deserves its own dedicated build and review, not a ride-along with smaller fixes.

What shipped:

- **No logging print sits between stamping a send's start time and the actual network call** anymore, in both `_send_one_rpc_observed` and the primary-connection fallback `_send_raw_presigned`. The timestamp is still accurate; only the moment the line is *printed* moved to just after the send returns, so a slow stdout/log destination can no longer add latency ahead of the send itself.
- **A slower fan-out endpoint's `[rpc-result]` line is no longer silently lost.** The parallel broadcast returns the instant the first endpoint accepts — that's the whole point — but the others keep running in the background. A new `_finalize_rpc_lines` step, run once the whole fire sequence is done, catches up on whatever those slower workers wrote after the early return, so every endpoint's result still ends up in the job record (even though the Telegram message, sent promptly, may still only show what was captured by then).
- **The primary-connection fallback send (`_send_raw_presigned`) no longer blocks the whole send round waiting for a receipt inline.** It now returns the hash immediately; the existing wait round (which already runs after every wallet has sent) picks up the receipt the normal way.
- **An "already known" rejection from that fallback is no longer reported as a flat failure with no hash.** The hash is fully determined by the signed bytes, so it's computed locally and returned — a transaction that is actually live is never misreported as failed just because this one send saw a duplicate-submission error instead of an echoed hash.
- **After a fee re-sign that reached its own broadcast and was rejected there too, the bot no longer wastes a round trip resending the original (already-rejected-for-fee) transaction** — if the bumped-fee version still failed, the lower-fee original has no chance either.

Nothing about the free-only guard, pre-signing, or when a mint is allowed to fire changed.

Test result: `tests/test_v2215.py` (8 new checks) plus every earlier shipped test, 0 failures.

## What's new in v2.21.4

**Stage 2c of Malfoid's review-fix build: the two remaining, riskier timing items from stage 2.** Both are more consequential than stage 2b's pure timing tweaks, so each got its own care:

- **Overlapping sims across several ranked RPCs near the open, on chains with no sequencer feed.** A single RPC can lag a block behind the true chain head, so its simulation can still say "not open yet" for up to a block time after the drop genuinely opened. In the last 5 seconds around the known start, the wait loop now checks up to 3 ranked RPCs at once and fires the instant *any* of them agrees — a feed chain (which already wakes on the real block, not a timer) is untouched, and farther from the open the single-RPC check is unchanged.
- **An opt-in "fire on the clock, not the sim" path for cheap-gas chains — shipped but inert.** Malfoid's spec described trading a possible wasted-gas revert (if the drop isn't actually open at the exact instant) for never missing the open by being one block late in the simulation. This is a real financial-risk tradeoff — which chains' gas is cheap enough to accept it is the owner's call, not something this bot should decide on its own. The mechanism is built and fully tested (a new `cheap_revert_ok` field in `chains.py`, documented there), but it is **unset for every chain as of this release** — behavior is completely unchanged from v2.21.3 until the owner says which chains, if any, should opt in. Even once a chain opts in, only that job's very first send skips the check; every retry afterward still re-simulates first, same as always.

Nothing about the free-only guard, pre-signing, or the fire path's core safety checks changed.

Test result: `tests/test_v2214.py` (13 new checks) plus every earlier shipped test, 0 failures.

## What's new in v2.21.3

**Stage 2b of Malfoid's review-fix build: two safe, bounded timing fixes to the wait-for-open loop.** Deliberately a small, scoped slice of the larger stage 2 list — the remaining items (firing without a simulation on cheap-revert chains, multi-RPC overlapping sims) touch the same function's core safety behavior and deserve their own focused build.

What changed in `_wait_for_open`, the loop a wait-for-open job uses to detect when a drop actually opens:

- **The pre-open liveness check (a `block_number` read to make sure the RPC is still alive) is now skipped entirely in the last 5 seconds before the start.** That read itself costs 0.4-0.9s — right when every millisecond matters, it could eat most of the window it exists to protect. Farther from the open, where it still runs, the sleep that follows now accounts for how long the read actually took, instead of sleeping off a `remaining` value that was already stale by the read's own duration.
- **A chain with no sequencer feed now polls every 250ms in the final 5 seconds around the open, instead of every 1 second.** A drop that opened between two old-style 1-second polls could previously cost up to a second of pure delay. A chain *with* a sequencer feed (which already wakes the loop the instant a real new block lands, not on a timer) is deliberately left untouched — the tighter window would only add RPC load there for no benefit.

Nothing about *what* the loop waits for changed — it still fires only the moment the stored mint call actually simulates successfully; the free-only guard, retry logic, and every other safety property of the wait loop are unchanged.

Test result: `tests/test_v2213.py` (12 new checks, run against a fake controllable clock so the whole file runs in well under a second regardless of how many simulated seconds a scenario covers) plus every earlier shipped test, 0 failures.

## What's new in v2.21.2

**Concise mint result messages, details behind a button.** The Telegram message after a mint used to show every retry's full diagnostic log by default — endpoint URLs, latencies, and verbose errors like "max fee per gas less than block base fee: address 0x..., maxFeePerGas: 20110000 baseFee: 20230000" — which buried the one thing the owner actually needed to see: did it mint.

Now the default message shows only: job number, project name, wallet, token id, tx hash, and the explorer link. A failed wallet gets one short reason ("fee too low", "reverted on-chain", "timed out waiting for an RPC", etc.) instead of the raw error text. A **📋 Show details** button under the message expands it in place to the full [fire-stages]/[rpc-result] log and timing facts; tapping it again (**🔼 Hide details**) collapses it back. Nothing is lost — the full detail stays in the job record and the server log exactly as before; the button just re-renders the same message from what's already saved, on demand.

The button is purely a display toggle: it never arms, confirms, cancels, or sends anything, and it is owner-gated like every other control. The free-only guard, pre-signing, and every arming path are completely unchanged — a paid mint reached through any part of the UI still needs `/confirm` at the exact on-chain price, exactly as before.

Test result: `tests/test_v2212.py` (24 new checks) plus every earlier shipped test, 0 failures. One older test file (`test_v2190.py`) needed two of its `_fire_result_html` calls updated to ask for `show_details=True` explicitly, since that's now opt-in rather than automatic — its assertions are otherwise unchanged.

## What's new in v2.21.1

**Stage 2a of Malfoid's review-fix build: persistent per-endpoint sender threads.** This covers the core architecture change from stage 2 — firing without creating a new thread pool on the hot path, and firing early by one-way network latency. The remaining stage 2 items (clock-based firing on cheap-revert chains, faster polling near the open, skipping liveness reads in the final seconds) are deliberately **not** in this release — they touch `_wait_for_open`, a long function with many interacting safety properties, and deserve their own focused build and testing pass rather than being bundled in here. Stages 3 and 4 (logging order, fast-retry timing) are also still to come.

The old broadcast path created a brand-new thread pool and brand-new worker threads *after* the open, every single time a wallet fired or retried — real, measurable latency added to the most time-critical moment in the whole bot. Now, one persistent sender thread per broadcast endpoint is started at T-5s, right alongside the existing connection warming. At the open, sending is a wake-up of an already-running thread, not a thread creation. A retry re-arms the very same thread and the very same warmed connection instead of spinning up a fresh one — which also closes, as a side effect, the warm-connection race Malfoid's reviewers flagged (two sends could previously touch the same warmed connection from different worker threads; now exactly one thread ever touches a given connection).

Each sender also fires a little *before* the nominal open — half its own measured TCP+TLS connect time from the warm step, used as a one-way network latency estimate — so the bytes are timed to arrive at the open instant instead of leaving the process at it. An endpoint with no measured connect time never fires early on a guess.

If a persistent sender is missing for any endpoint the job is configured to use (not warmed this round, or warming never ran), the whole broadcast falls back to the old thread-pool path rather than quietly narrowing the fan-out to fewer endpoints than configured.

**Engineering note on scope, flagged for the owner and Malfoid:** the spec described "one dedicated sender thread loops sock.sendall() over the warmed sockets." This release uses one persistent thread *per endpoint* (plural threads, each independent) rather than one thread looping over multiple sockets in sequence, and reuses the existing `conn.request()`/`getresponse()` machinery rather than hand-built raw socket bytes and a hand-rolled HTTP response parser. Both choices trade a small amount of theoretical latency for meaningfully lower regression risk on the bot's most safety-critical path: independent per-endpoint threads can never have one slow socket block another's send, and reusing proven request/response code avoids introducing new parsing edge cases (chunked encoding, keep-alive quirks) into a path whose whole job is firing exactly once per wallet.

Nothing on the free-only guard, pre-signing, simulation, or receipt handling changed.

Test result: `tests/test_v2211.py` (new) plus every earlier shipped test, 0 failures.

## What's new in v2.21.0

**Stage 1 of Malfoid's v2.20.1 review-fix build: the double-mint sequence two independent reviewers found.** This is the most serious item in that review, so it ships on its own first; stages 2-4 (a firing-latency architecture change, logging order, and fast-retry timing) and the longer list of smaller confirmed bugs are still in progress and will follow as their own builds.

The bug: a nonce pin exists so a retry replaces an earlier pending send instead of risking two mints. `_late_receipt_check` used to look up every hash a wallet had ever sent, in one flat list. That meant a still-pending later attempt's lookup could walk straight past its own not-yet-indexed hash and land on an **earlier** attempt's already-known revert, "finding" a receipt that had nothing to do with the attempt actually being checked — and release the nonce pin while that later attempt was still outstanding. A fresh nonce could then get signed and sent while the first one was still live. If both landed and the wallet's limit allowed it, that's a double mint.

Fixes:
- Every hash a wallet sends is now tagged with the nonce it was sent at. The late-receipt check only considers hashes sent at the nonce currently being asked about (older, already-known hashes from spent nonces can no longer "answer for" a different, still-live one). A hash from before this release, with no tag yet, is treated permissively (as before) so nothing breaks on upgrade.
- A brand new send now clears any stale receipt sitting on the wallet's state from an earlier attempt, so the wait round for a new attempt actually waits for *that* attempt's result instead of silently reusing an old one.
- An RPC error during a receipt lookup is no longer read as "definitely not found." Only web3's own `TransactionNotFound` (its real "no receipt yet" signal) is treated that way; any other exception keeps the nonce pin rather than releasing it on an inconclusive answer.
- Before releasing a pin because the chain says its nonce is spent, the late-receipt check now polls for a few seconds (optionally switching to a second ranked RPC partway through) instead of giving up after a single miss — closing the window where a load-balanced or lagging RPC answered the nonce count from a fresher backend than it could serve receipts from.
- The hash→nonce mapping and nonce pin both survive a restart: saved fire records now carry the same tags, so recovery after a crash still resolves correctly instead of losing the mapping the fix depends on.

Nothing on the free-only guard, pre-signing, or broadcasting changed; the fix is entirely in how a retry decides whether an earlier send is still live.

Test result: `tests/test_v2210.py` (14 new checks, including the exact double-mint sequence from the review) plus every earlier shipped test, 0 failures.

## What's new in v2.20.2

**One fix from Malfoid's report of the guided `/mint` flow.** the owner reported the flow now sends a brand-new message at every step (chain question, then contract prompt, then each next step — each with its own Cancel button), instead of staying in one message block as before.

The guided `/mint` flow — chain, contract, stage, quantity, price, start time, wait mode, wallets, and confirm — now edits a single message in place at every step, instead of sending a new one each time. Tapping a button edits the message it's attached to directly; pasting text (a contract address, a custom quantity/price/time, a wallet list) edits the bot's own last prompt message. The Cancel button stays on that one message the whole way through. The spinner from v2.20.0's "button feel" work animates that same single message too, instead of adding another one of its own.

The one deliberate exception: the final **armed / failed / needs-confirm** result still arrives as a separate new message, so it notifies — exactly as it did before.

Nothing on the fire path, the free-only guard, or any arming logic changed — this release is presentation only in the guided-flow handlers.

Test result: `tests/test_v2202.py` plus the earlier shipped tests, 0 failures (two older fixtures — `test_v220.py`'s spinner test and `test_v2192.py`'s guided-Replace test — were updated for the new call pattern they exercise directly; nothing about what they verify changed).

## What's new in v2.20.1

**Two fixes from Malfoid's v2.20.0 review.** Nothing else changed.

- **`--wait-open` on `/mintcalldata` can now arm a drop that isn't open yet.** The arm-time simulation used to refuse any wallet whose calldata reverts right now — which meant a `--wait-open` calldata job against a drop that hasn't opened could never be armed at all, since it never reached the wait loop that would have polled it open. Now, when `--wait-open` is set, a reverting simulation no longer blocks arming: every picked wallet is armed, and the existing wait loop polls the calldata until it stops reverting, exactly like every other wait-open job. Without `--wait-open`, a wallet that would revert right now is still refused, unchanged.
- **`--selector` on `/mintcalldata` is removed.** It sat in the flag list but nothing ever read it, so it was silently swallowed — and worse, a value typed after it could be misread as the mint value or start time. `/mintcalldata` takes the calldata itself, which already encodes whatever function it needs to call, so there was nothing for a separate `--selector` to do.

Test result: `tests/test_v2201.py` plus the earlier shipped tests, 0 failures.

## What's new in v2.20.0

**Calldata mint, `/wlcheck`, and a little button feel.** The fire path, pre-sign gate, SeaDrop path, free-only guard and owner gate are all untouched (verified by hashing every function against v2.19.3 before release: zero fire-path functions changed).

- **`/mintcalldata <chain> <contract> <calldata hex> [value_eth] [start] [--wallets 1,2] [--wait-open] [--send] [--max-fee <eth>] [--max-total <eth>]`** — mint any contract, not just SeaDrop, with calldata you supply yourself. `value_eth` defaults to 0 (free); `start` defaults to firing right away if left out. Before arming, the exact calldata is simulated per wallet (`eth_call`, no gas spent) and a wallet whose simulation reverts right now is skipped rather than armed; if every wallet reverts, nothing is armed. The armed message shows the target contract, chain, value and the calldata's keccak hash plainly. The free-only guard is unchanged: a nonzero value parks the job as `needs-confirm`, exactly like every other mode — it is never auto-armed. Multi-wallet fires the same calldata from each wallet, each with its own nonce. A failed calldata job's "Re-arm this job" button explains that it isn't part of the guided flow (re-running `/mintcalldata` is the re-arm) instead of silently mis-arming it as a normal direct-contract job.
- **`/wlcheck <OpenSea link, slug or contract> [stage]`** — per-wallet allowlist check for an OpenSea-hosted SeaDrop drop, using OpenSea's own eligibility query (`DropEligibilityQuery`) — never the mint-build endpoint, which is limited to 30 calls an hour and is for firing a mint, not checking one. Run it as often as you want. A public-sale stage is reported as "no allowlist" instead of being checked. A drop OpenSea doesn't host is reported plainly instead of guessed at.
- **Button feel.** The three "Checking..." status messages inside the guided `/mint` flow (the allowlist check and the two arm steps) now animate with a few braille-spinner frames while that network step runs, so a tap feels alive during setup. This is strictly a setup-flow decoration: the animation starts only right before `arm_job` / the eligibility check runs and is explicitly cancelled the instant that call returns, before the real result is sent — so it can never still be running once a job has an id, and it is never called from `run_job` or anything the fire path touches. Telegram still draws and stops its own tap-loading spinner exactly as before.

Test result: `tests/test_v220.py` plus the earlier shipped tests, 0 failures (300 checks on a host that can run all of them; a few of the older file-system checks are skipped in restricted sandboxes).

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

**Two safety fixes** from a Fable 5.2 review that Muse audited. Nothing else changed; the fire path is untouched.

- **`/fund` can't top up the same wallet twice.** Every funding tx is written to `fund_pending.json` (next to `jobs.json`) right after signing and *before* it's broadcast, so even a lost RPC acknowledgement or a crash leaves a record. Each `/fund` first settles those records for wallet 1 on that chain.
  - A receipt means the outcome is known (landed or reverted), so the record is cleared.
  - If wallet 1's confirmed nonce has moved past the record's nonce with no receipt, that tx can never land, so the record is cleared.
  - Otherwise the target wallet is skipped with "earlier top-up still pending", and the other wallets are funded as normal.
  - A tx the node has never seen is only cleared after 3 minutes.
  - If the record file can't be read, or the RPC can't be reached to check, the `/fund` is refused and nothing is sent.
- **Sending an NFT from 🖼 NFTs held** now refuses unless the ownership check positively confirms the wallet still holds it. Before, an unanswered check fell through to the send, which could cost gas on a revert.

`tests/test_v2181.py` is updated to lift the new helpers. Test result: `tests/test_v2191.py` plus the earlier shipped tests, 0 failures.

## What's new in v2.19.0

**Button UI.** Tap instead of typing. Built from Muse's spec; the fire path is untouched and every slash command still works.

- **Menu.** A keyboard at the bottom of the chat (➕ Mint, 📋 Jobs, 👛 Wallets, 📊 Status, ⚙️ Settings), plus `/menu`. Each tap opens a hub message whose buttons edit it in place, with ⬅️ Back and 🏠 Home. A new hub strips the old one's buttons so stale menus can't be tapped. Tapping a menu button in the middle of the `/mint` flow closes the flow instead of being read as a contract address.
- **Jobs.** Details on each job, 🗑 Cancel (asks first) and ✅ Confirm paid mint (asks first, shows the on-chain price).
- **History.** The last 10 finished jobs. Details show the minted token ids, the timing line (send, accept, landing, position in block), 🔎 explorer buttons and 🔁 Re-arm.
- **Wallets.** 💰 Balance, 🖼 NFTs, 📋 Copy address and 🔑 Show key on each wallet. Copy address uses Telegram's copy button, so the address never appears in the chat. Older apps get it as a message in your private chat instead. Show key is for bot-generated wallets only: it asks first, works only in your private chat, and always arrives as a separate message you can delete. Addresses are shortened everywhere else (`0x3cc3…EfAD`).
- **NFTs held.** On every chain, every NFT this bot minted that's still in a mint wallet (from `jobs.json`, checked with `ownerOf`). On Robinhood, also the wallet's full NFT list from the explorer's free API, which catches NFTs that arrived some other way. Tap 📤 to send one to `MAIN_WALLET`. It asks first and refuses while a job using that wallet fires within 2 minutes.
- **Status and Settings.** Status has 🔄 Refresh, 📡 Probe RPCs and ⛽ Fee check. Settings is read-only (change values in the host Environment tab) and has 📈 Stats and 🔎 Balance check.
- **Fire results** still arrive as new messages, so your phone buzzes. The layout is new: a bold headline, one line per wallet, a ⏱ timing line, 🔎 explorer buttons, and the `[fire-stages]` / `[rpc-result]` record in a collapsed quote. If Telegram rejects the formatting, the old plain message is sent instead, so a result is never lost.
- **Safety.** Every button is answered at once, checked against your Telegram ID, and does its network reads in the background, so a tap can't delay a fire. Long values (token ids, contracts) never go into button data; they use 15-minute handles. After that the bot says the list is old.
- **`/fund`** (from Muse's v2.18.1 review): it waits up to 10 minutes for a previous `/fund`, and it tells you when it's waiting.

Test result: `tests/test_v2190.py` plus the earlier shipped tests, 0 failures.

## What's new in v2.18.1

**`/fund` is safe to confirm twice.** Muse's v2.18.0 review found that two `/fund` plans confirmed at the same time could both read wallet 1's pending nonce and sign different transfers at the same nonces (partial funding), and both plans' top-ups came from plan-time balances (double funding). `/fund` now runs one at a time under a lock. At send time it re-reads every balance, recomputes the top-ups from the target, re-reads the fees, and re-checks that wallet 1 covers top-ups + gas and that no job using wallet 1 fires within 2 minutes. Only then does it read the nonce, sign, broadcast and wait for the receipts. A second `/fund` waiting behind it sees those transfers and sends only what's still missing, usually nothing. A `/fund` that can't start within 180s is refused with nothing sent. The result says when the amounts changed since the plan. Nothing else changed. Test result: `tests/test_v2181.py` plus the earlier shipped tests, 0 failures.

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

**Pre-sign fee-refusal Telegram alert kept alive, early fee snapshots at arm time and T-60s.** Claude's v2.17.14 review found two items. (1) The pre-sign fee-refusal Telegram alert was sent with `asyncio.create_task(say(...))` and the task was never stored, while the other `create_task` calls in the file all store theirs; the event loop keeps only weak references to tasks, so the alert could be garbage-collected mid-send. The task is now kept in a module-level set and removed on completion (`add_done_callback(set.discard)`), following the existing stored-task pattern. (2) The fee snapshot a pre-sign would run now also runs when a job is armed and again at T-60s before the open, reusing the existing pre-sign fee snapshot machinery; when a snapshot shows a fee-refusal condition (no fee data, base fee unknown, or the cap below the safe pre-sign ceiling), the owner gets a Telegram notice at once with the reason, so there is time to switch RPC or re-arm. The T-5s refusal alert stays as is, and the pre-sign, warm, and fire paths are untouched; the snapshots run off the event loop, as the existing staging steps do. Test result: 0 failures.

## What's new in v2.17.14

**Changelog wording fixed, /feecheck off the event loop, pre-sign fee refusal now reaches Telegram.** Claude's v2.17.13 review found three small items. (1) The v2.17.13 changelog entry overclaimed: it said the v2.17.12 review "verified the 3-param feeHistory fix live", but the review ran the real fee functions against mocked fee calls, not live nodes. The entry now says what was actually tested and how, and cites the real live proof instead: a /feecheck run on 2026-11-21 (cap 0.220 gwei, source batch-feeHistory, base fee 0.020 gwei). (2) `/feecheck` used to call `get_w3()` and `load_wallets()` directly on the event loop and only the fee snapshot ran via `asyncio.to_thread`; the whole blocking read (w3, wallets, snapshot) now runs in one thread, so the handler never blocks the loop, even briefly. (3) When the pre-sign path refuses to sign because the fees are unreadable or the cap guard fails closed, the owner now gets a Telegram message with the refusal reason at refusal time, so he knows the fast path is gone before the drop instead of finding out after it failed. Refusal only, no message on healthy jobs, and the send is fire-and-forget after the refusal decision, never on the fire path's critical section. Test result: 0 failures.

## What's new in v2.17.13

**On-demand /feecheck, pinned library versions, pre-sign cap guard fail-closed, no test counts in the changelog.** Claude's v2.17.12 review ran the real fee functions against mocked fee calls (fallback cap 0.221 gwei, re-sign cap 0.250 gwei at base fee 20,230,000 wei) -- not against live nodes -- and raised four items. The fix was proven live by a /feecheck run on 2026-11-21 (cap 0.220 gwei, source batch-feeHistory, base fee 0.020 gwei). (1) A new `/feecheck [chain]` command (owner-only, robinhood default) runs the same fee snapshot a pre-sign would and prints the cap in gwei, its source (batch-feeHistory, batch-gasPrice, or sequential) and the base fee, so the fix can be verified live without arming anything -- on robinhood want cap ~0.22 gwei and source=batch-feeHistory. (2) `requirements.txt` pins the exact versions from the test venv (web3==8.0.0, eth-account==0.14.0, python-telegram-bot==22.8, tzdata==2026.6); eth-account is pinned explicitly because the tx decoder imports its private `eth_account._utils.legacy_transactions` module. (3) The pre-sign cap guard is fail-closed: when the batch fee call AND the sequential web3 fee call both fail, the job refuses to sign and logs why -- no 1.5x gasPrice fallback for pre-signed txs. The live-send path keeps its 1.5x fallback. The arm-time funding check signs nothing, so when fee_history fails it still estimates the pre-signed ceiling from the gas price (6x + 0.1 gwei, the same proxy the batch uses) instead of the flat 1 gwei fallback. (4) Test counts are dropped from the changelog (entries say "0 failures" only): the v2.17.12 count is removed because the count by the same LAST FOOTER PER FILE method differs, so it is not reproducible across machines. Older entries keep their counts as history. Test result: 0 failures.

## What's new in v2.17.12

**Fee fix as one unit, immediate re-sign on a fee rejection, early-fire guard, arm-time warning, official-RPC lag, urlopen_ms rename.** Claude's v2.17.11 review found the batch snapshot sent `eth_feeHistory` with 2 params, which the official Robinhood RPC and PublicNode reject, so every snapshot fell back to raw gasPrice (about 1x base, not the pre-signed 6x ceiling) and the tx was signed at it anyway. The batch now sends web3's 3-param form, the fallback gets the same multiplier as `_fee_fields` (1.5 + 0.5 per attempt) and the real pre-sign ceiling (6x base + 0.1 gwei) when pre-signing, and a cap under ~3x the base fee just read refuses to sign. A `[presign]` line shows the signed cap and which path produced it. A fee rejection now re-signs the held tx at once (same nonce, gas limit and calldata, cap from the node's reported baseFee) instead of waiting for the 2s retry round. A pre-signed wait-open job waits for the on-chain drop start instead of firing early when the owner moved the window. Arming inside the 5s pre-sign window warns. Nonce and fee reads no longer use the official Robinhood RPC until the probe proves it fresh (it lags ~6-10 blocks behind Alchemy). `connect_ms` is renamed `urlopen_ms` (it measures the whole urlopen, not the handshake alone). The warm behaviour is verified, not changed: PUNKER job #2 proved warm=1 works on plugged.host. Test counts use the LAST FOOTER PER FILE method (each test file contributes its final "N/N checks passed" footer only): 0 failures.

## What's new in v2.17.11

**Warm only the job's slots, pre-sign balance gate, retry from the node's baseFee, block-timestamp data, and /probe.** A one-wallet job warmed one slot per wallet the bot *knew* (3), so it opened 12 handshakes where 4 would do, and the unused ones competed inside the 1.0s warm deadline. The warm now takes the job's wallet count explicitly, and each send logs warm/cold plus the fresh connect time (a `[warm]` line at warm time, `warm=` and `urlopen_ms=` on the `[rpc-send]` / `[rpc-result]` lines, saved on the job record). Pre-signing now checks the wallet's balance against the pre-signed reserve (400,000 gas x the pre-signed ceiling + mint price) and skips a short wallet instead of signing a tx the node will reject (the arm-time funding check stays warning-only). A retry after a "max fee per gas less than block base fee" rejection now caps from the baseFee the node itself printed, instead of a fresh fee_history read that can under-read a spike. Each landed mint records `block_timestamp - start` on the job record, data collection only -- no early sending. A new `/probe [chain]` command runs the RPC probe on demand, so latency can be learned without arming a dummy job. Test counts use the LAST FOOTER PER FILE method (each test file contributes its final "N/N checks passed" footer only; 1,540 for v2.17.10, 1,610 for v2.17.11).

## What's new in v2.17.10

**Funding check uses the pre-signed ceiling, and [rpc-result] errors keep 300 chars.** Claude's v2.17.9 review found the arm-time funding check used the live-send fee ceiling (2x base + 0.05 gwei, floored at 0.15 gwei), so at a 0.02 gwei base it checked 0.00006 ETH while the pre-signed tx signs at 6x base + 0.1 gwei = 0.22 gwei and needs 0.000088 ETH. The node enforces balance >= gasLimit x maxFeePerGas (proven by a throwaway-tx test), so a wallet that passed the old check could still be rejected at fire time. The check now reads the fees with the pre-signed ceiling; still warning-only, never blocks arming. The [rpc-result] error text was cut at 160 chars; the baseFee value ends around character 137, so any extra prefix pushed it out. Both truncation sites now keep 300 chars. The retry fee cap is still deliberately unchanged.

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
`/mint opensea https://opensea.io/collection/asperites 1 2026-11-14T22:59 --stage public --wait-open`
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

- The bot runs on **your laptop** (the script `mintbot.py`).
- You talk to it from **Telegram on your phone** — it is just a normal
  Telegram bot you message.
- It only mints with a **separate mint wallet** you create for this.
  Never your main wallet.
- Your laptop has to be **on and awake** with the script running when a
  mint is due. If the laptop sleeps, the bot sleeps.

## Setup (do once, ~15 minutes)

### 1. Install Python on your laptop

- Go to python.org, download **Python 3.14** (64-bit), install it.
  **Do NOT use Python 3.15 yet** — the web3 library's `ckzg` piece has
  no ready-made install for 3.15, and the install fails trying to build
  it. 3.14 works fine.
- On the first install screen, tick **"Add python.exe to PATH"**.
- Check it worked: open Command Prompt (Win+R, type `cmd`) and run
  `py -3.14 --version`. You should see 3.14.x. (If you already have
  3.15 installed, keep it — use `py -3.14` for the bot commands below.)

### 2. Get these files onto your laptop

Copy the whole `mintbot` folder to somewhere simple, e.g. your Desktop.

### 3. Install the libraries

In Command Prompt, go into the folder and run:

```
cd %USERPROFILE%\Desktop\mintbot
py -3.14 -m pip install -r requirements.txt
```

(Use `py -3.14 -m pip`, not plain `pip` — Windows can have more than
one Python, and this makes sure the libraries land in the 3.14 one
that will run the bot. If the folder is somewhere else on your laptop,
use that path instead.)

If that fails with a permissions error, use a virtual environment
instead (this keeps the libraries separate from system Python):

```
py -3.14 -m venv venv
venv\Scripts\activate
py -3.14 -m pip install -r requirements.txt
```

(If you use the venv, run `venv\Scripts\activate` every time before
starting the bot.)

### 4. Make a mint wallet (important)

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
   → Show private key). You will paste it into `.env` in the next step.
   Never share it with anyone, never paste it in a chat.

### 5. Fill in `.env`

Copy `.env.example` to a new file called `.env` (same folder) and
fill in the lines:

```
BOT_TOKEN=your token from @BotFather (you already have one)
PRIVATE_KEY=the mint wallet's private key from step 4
OWNER_ID=your Telegram user id (message @userinfobot, it replies with "Id")
MAIN_WALLET=your main wallet address (already filled in for you)
```

Only your Telegram id can use the bot. Anyone else messaging it gets
silence.

**Watch out:** the file must be called exactly `.env`. Not `main.env`,
not `.env.txt` — if the bot says it cannot find `.env`, run `dir` in
the terminal and check the real name.

### 6. Start it

```
py -3.14 mintbot.py
```

Leave that window open. Open Telegram, find your bot, send `/start`.
If it replies, you are live.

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

- **Bot does not reply:** the script is not running, or the laptop is
  asleep. Restart it with `py -3.14 mintbot.py`.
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
- **Laptop restarts:** start the script again. Jobs that were scheduled
  for a future time are saved and re-arm automatically.

## Safety rules (do not skip these)

- The mint wallet holds ONLY what a mint needs. Never your main wallet.
- Never paste your private key or bot token in any chat, screenshot,
  or file you share.
- The bot never asks you for a seed phrase. Neither should anything else.
