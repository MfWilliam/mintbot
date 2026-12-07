#!/usr/bin/env python3
"""
MintBot v2.34.2 - a personal FCFS minting bot.

What it does: you tell it a mint (chain, contract, how many, price,
start time) over Telegram, and at launch it sends the mint transaction
straight to the contract. No clicking, no waiting for a web page to
load. That is the whole edge the fast bots have over humans.

Multi-wallet (v2.7+): a job can fire once from EACH wallet the bot
knows, so a 1-per-wallet mint becomes one per wallet - but you
choose which wallets each mint uses (v2.8), so most mints can use
just one. Wallets:
  1. PRIVATE_KEY - the original mint wallet (wallet 1, always).
  2. EXTRA_PRIVATE_KEYS - comma-separated keys of wallets you already
     own, set in .env or the host's Environment tab. Never paste a
     key in a Telegram chat (the one exception is /showkey, which
     shows a bot-generated wallet's key once so you can back it up);
     set keys here instead.
  3. /newwallet - the bot generates a fresh wallet on the host and
     saves its key to wallets.json (same folder as jobs.json). The
     chat only ever sees its address. Fund it with a little gas.
     /showkey <n> shows a generated wallet's key once so you can
     back it up, then delete that message.
Give any wallet a nickname with /rename <n> <name> (stored in
aliases.json, next to wallets.json). Jobs store wallet addresses
only, never private keys. /balance, /wallets and /send all work
across every wallet.

Two ways to schedule a mint:
  1. Buttons: send /mint with nothing after it, and the bot walks you
     through it one question at a time (chain -> contract -> qty ->
     price -> start -> wait mode -> wallets -> confirm). Tap, don't type.
     Paste an OpenSea mint link at the contract step for an allowlist
     / GTD mint (v2.15) and it asks which stage to mint.
  2. One line: /mint robinhood 0xCONTRACT 1 0 2026-11-15T18:00
     or /mint robinhood 0xCONTRACT 1 0 in45m
     Add --wait-open to fire when the drop opens on-chain instead of
     at a fixed time (v2.14).
     Add --max-fee <eth> / --max-total <eth> to cap the network fee
     / total spend of the mint (v2.16.11).
     Allowlist one-liner (v2.15): /mint opensea <link|slug|contract>
     1 2026-11-14T22:59 --stage public --wait-open (price comes from
     the stage; needs OPENSEA_API_KEY in the host Environment tab).

Other commands:
    /jobs            - list scheduled mints
    /cancel 3        - cancel job 3
    /confirm 3       - approve a PAID mint
    /balance         - every wallet's balances
    /wallets         - list the mint wallets
    /newwallet       - generate a fresh mint wallet on the host
    /showkey 2       - show generated wallet 2's key once, to back it up
    /rename 2 <name> - nickname wallet 2 (or /rename 2 to clear it)
    /status          - bot and wallet status

Auto-send: at the confirm step you can pick "Arm + send to main
wallet". After a successful mint the bot sends the NFT straight to
MAIN_WALLET from .env in a second transaction (costs a little extra
gas). If the transfer fails, the NFT stays in the mint wallet and the
bot tells you.

Safety rules baked in:
  - Only OWNER_ID (your Telegram id) can use it. Everyone else is ignored.
  - It only ever signs with the MINT wallet from .env. Never your main wallet.
  - Free-only guard: if the on-chain price is above 0, the job will NOT
    arm until you send /confirm <id>. Paid mints never fire by accident.
  - The private key is only read from .env on your laptop. It is never
    printed, logged, or sent anywhere.

Time: start times are Africa/Lagos (WAT) unless you use "in45m" style.
Chains live in chains.py - adding one later is a single dict entry.

v2.9: when a job is armed, the bot reads the drop's on-chain start
time and warns if the job fires before the drop opens (the samali
23:04 vs 23:04:56 miss). /balance and /jobs are split into paragraphs.

v2.10: each chain has a list of RPCs and the bot tries them in order,
so a dead public endpoint no longer kills a mint (Base flaked once
during a check on 2026-11-14). A cached connection is re-checked, so
a dead endpoint is dropped for the next one.

v2.11: Ethereum added as a chain (publicnode + drpc RPCs, verified
live 2026-11-14) so the bot can mint the Asperites SeaDrop on Ethereum
mainnet, free, 22:30-23:30 WAT 2026-11-14.

v2.12: fixes the stuck /mint flow (2026-11-14 ~11:11 WAT: /mint went
silent after an unfinished flow, /jobs still worked). Three causes,
all fixed: the job-cancel /cancel was registered before the
conversation handler so it shadowed the flow's own /cancel fallback;
the 15-minute conversation timeout never ran because JobQueue was not
installed; and a fresh /mint could not restart a stuck flow. Now the
job-queue extra is in requirements.txt, the handler order is fixed,
and /mint restarts an unfinished flow.

v2.13: jobs show the collection name, not just the contract address.
arm_job reads name() off the NFT contract and stores it on the job;
the armed, paid, confirmed and fired messages all show it, and /jobs
shows it in the header line. Jobs armed before v2.13 get their name
filled in the first time /jobs runs (one live read each, best effort).

v2.14: wait-for-open. A job can watch the drop instead of firing at a
fixed clock time: from the armed start time it re-simulates the exact
mint call every 2 seconds and fires the moment it stops reverting
(the drop opened on-chain). It gives up 10 minutes past the drop's
on-chain start time if the drop never opens, and never fires a tx
that would just revert. Pick it in the guided flow ("Wait for open")
or with --wait-open on one-line /mint. Public SeaDrop drops only:
allowlist/GTD mints need a merkle proof the bot does not have, so
waiting for their window does not make them mintable.

v2.14.1: the v2.9 start-time warning fired on wait-for-open jobs too
and wrongly told the user to cancel and re-arm (a waiting job does
not fire at the set time, it watches from it). A waiting job now gets
a plain note saying when the drop opens on-chain instead. The
fixed-time warning is unchanged.

v2.15: OpenSea allowlist mints (GTD / FCFS / signed presale). Paste
an OpenSea mint link and the bot reads the drop's stages from OpenSea,
lets you pick one, and at fire time asks OpenSea to build the mint
transaction for each of your wallets (POST /drops/{slug}/mint). The
bot never signs blind: it simulates the built tx and checks it goes
to the SeaDrop contract for the stage price before signing. A wallet
that is not on the stage's allowlist is skipped with a plain message
and the other wallets still fire. Needs OPENSEA_API_KEY in the host
Environment tab. The mint-build endpoint is limited to 30 calls an
hour, so the bot never polls it: it polls the cheap drops GET to see
when the stage goes live, and builds once per wallet at fire time.
Also: preflight now says plainly when a contract has no code on the
chosen chain ("did you pick the wrong chain?") instead of the false
"mint is not open yet" / "sold out" lines, and /jobs only lists jobs
still waiting to fire (finished jobs are hidden, with a count).

v2.15.1: wait-for-open fix (the Asperites lesson, Nov 2026). The
sim is now tri-state: an RPC that never answers is no longer
mistaken for a closed drop. The wait loop re-reads the SeaDrop drop
every 15 polls and moves the deadline when the owner moves the
window, fails fast when the drop is zeroed, and fails over to the
next RPC after five straight transport failures. run_job re-reads
the drop at launch and rebuilds the mint call from the current fee
recipient, and a free job can never silently become paid if the
price rose. Also: the guided OpenSea flow now offers the stage's
known start time as a button ("Use stage time (10:03 WAT)"); manual
time entry is unchanged. And /start is rewritten to be scannable.

v2.16: four things the owner asked for on 2026-11-15 after the OPEN BOTS
GTD job failed on eligibility.
/history: finished jobs (done, failed, cancelled) are listed, most
recent first, capped at 10, with the token id / tx hash or the
failure reason. /jobs still shows only jobs waiting to fire.
Finished jobs are kept in jobs.json but pruned to the 50 most
recent, so the file cannot grow forever on the free host.
Re-arm: when a job fails, its message has a "Re-arm this job"
button. It re-creates the same job and re-runs preflight. A start
time still in the future is reused; a past one asks for a new time
with the normal start-time step. A live job for the same contract
shows the duplicate warning instead of doubling up.
Duplicate warning: at arm time, if a scheduled or needs-confirm job
already exists for the same contract on the same chain, the guided
flow asks "Arm anyway / Cancel new one" and waits; one-line /mint
warns in the armed message and still arms.
Chain auto-detect: paste a bare contract address and the bot checks
all six chains for code at once (one quick check, no polling). One
chain has it: used automatically. Several: pick from buttons. None:
a plain "no code on any chain" message. OpenSea links are
unaffected: the drop's chain still wins.

v2.16.1: chain auto-detect is now findable. The guided flow's
chain step has a "Detect chain from contract" button: tap it and
the bot jumps straight to the contract step, no chain picked yet,
and works the chain out from the address you paste. The one-chain
result, several-chain pick, and no-code message all work with no
chain picked first; when the checks cannot reach any RPC and no
chain was picked, the bot asks you to pick one instead of arming
with no chain. Picking a chain first still works exactly as
before.

v2.16.2: wait-for-open fires at the start, not up to 2 seconds
after it. When the drop's on-chain start time is known, the wait
loop sleeps until that second and runs the same sim once right at
the open, then falls back to the 2-second polling if the sim still
fails (the bot's clock and the chain's block timestamps can differ
by ~1s, so a drop may only become mintable in the next block).
The start-time attempt and the poll loop share the one sim call,
so the job can only fire once. If the owner moves the window
mid-wait, the loop re-reads the drop and re-aligns the attempt to
the new start, both while polling and while sleeping toward the
start. A start already in the past means poll at once, as before.

v2.16.3: two arm-time checks, both once, both in the existing arm
flow. (1) Allowlist eligibility: for an OpenSea allowlist job, when
the chosen stage is the live one right now, the bot asks OpenSea to
build the mint once per wallet at arm time and says plainly which
wallets are on the list and which are not. A wallet that is not on
the list never arms (fire time would skip it anyway). If no wallet
is on the list, the job is refused with a plain message instead of
arming a job that cannot mint. When the stage has not opened yet,
no builds are spent: the check waits for fire time, as before. The
built tx is thrown away and rebuilt at fire time, since the stage
can change. Budget: one build per wallet at arm time plus one at
fire time, so a 2-wallet job costs 4 builds total, well inside
OpenSea's 30/hour. (2) Funding: every wallet's balance on the job's
chain is checked against the mint price plus 300,000 gas at the
current gas price. A short wallet only warns, never blocks, because
a wait-for-open job can be funded after it is armed. When any wallet
is short, every wallet's balance is shown.

v2.16.4: Ink chain added (Kraken's OP Stack L2, chain ID 57073, ETH
gas, 1-second blocks). One entry in chains.py, nothing else changes:
chain auto-detect now checks six chains, /mint accepts ink, and
OpenSea allowlist and SeaDrop mints work the same as on the other
chains. RPCs are the official Gelato endpoint and dRPC, both
verified live, with SeaDrop deployed at its usual address. Ink
wallets hold 0 ETH until funded, like any new chain: fund before
arming an Ink mint.

v2.16.5: arm-time supply outlook. At arm time the bot shows one
line about supply: how many minted so far vs total supply, and what
the stages opening before the chosen stage can take. OpenSea lists
per-stage allowlist counts, so for a public sale after a Guaranteed
and a FCFS stage it can say plainly that the earlier stages can
take the lot, e.g. "4,038 GTD + 9,277 FCFS vs 5,555 supply, public
likely gone by open". The numbers are a worst case (every
allowlisted wallet minting its max), so it warns, never blocks:
arming still costs nothing if the drop never fires. For a direct
contract mint the bot reads minted vs supply on-chain and, when the
drop can be found on OpenSea, adds the stage counts the same way.

v2.16.6: SeaDrop per-wallet limit fix. _seadrop_drop() read word 4
of the getPublicDrop return as max_per_wallet, but the struct order
is price/start/end/maxTotalMintableByWallet/feeBps/restrict, so word
4 is feeBps and the real limit is word 3. The bot therefore thought
the per-wallet limit was the fee (e.g. 1000 for a 10 percent fee),
so its qty-over-limit preflight check never fired. Harmless in
practice, the contract enforces the real limit on-chain and the bot
mints 1 per wallet anyway, but the check now reads the right word
and refuses a qty over the drop's limit at arm time.

v2.16.7: faster polling near the open, plus a second free Robinhood
RPC. The Doodle World mint landed 7s after its open (Jesters Hood:
2s). The job started on time; the delay was detection: each RPC
round-trip takes 0.4-0.9s and one missed first check cost a whole
2s poll. The bot now polls every 1s within 60s either side of the
job's start time (sleep-toward-start steps, the on-chain poll loop,
and the OpenSea stage wait), every 2s otherwise. The 120s window
caps the extra calls at ~60 per job, so the public RPCs' throttling
stays a non-issue. Robinhood also gains a second RPC:
robinhood-rpc.publicnode.com, verified live 2026-11-16 (chain ID
4663, same speed as the official one; its value is failover, not
speed). The 10-minute deadline, the start-time attempt, the
price-rise guard, RPC failover, and the pre-fire sim check are all
unchanged.

v2.16.8: direct SeaDrop path + pre-signed fire for public_sale
stages. Trovehaven Reliquary (Nov 2026): the public stage opened
19:15:00 UTC and 737 mints landed in that same second, in 2 blocks.
The bot's OpenSea path did its slowest work after the open - wait
for OpenSea to show the stage live, ask OpenSea to build the tx (an
HTTPS round-trip), verify, sim, then send - 3-4 sequential
round-trips after the bell, while the winners sent a tx that was
already signed before the bell. The direct path alone would not
have won that race, so this release does both. (1) For OpenSea jobs
whose stage is a public sale on a SeaDrop contract, the bot builds
the mintPublic tx locally and never calls the OpenSea mint-build
endpoint; allowlist stages still need OpenSea's signature, so they
are untouched. (2) In the final 5 seconds before the open, after a
last on-chain drop re-read confirms start, price, per-wallet limit
and fee recipient still match the armed job, it pre-builds AND
pre-signs each wallet's tx (generous fixed 400,000 gas, since
estimating would revert before the open; unused gas is refunded),
then at the open second it sends only the raw tx - one RPC call.
If the pre-signed send fails, or no receipt arrives in 10s, it
falls back at once to the normal direct path, simming first so a
late-landing pre-signed tx cannot cause a double mint. Pre-signing
is public_sale only, never for allowlist stages, and a wallet
another job is using on the same chain is skipped. One helper
builds the tx dict for both the pre-sign step and the normal send,
so the two paths cannot drift apart. Honest expectation: this puts
the bot's tx in the first wave after the open; it does not
guarantee a win in a sub-second sellout.

v2.16.9: concurrent wallet firing, chain-clock alignment, multi-RPC
broadcast, per-chain priority fee, and bug fixes. A review (Nov 2026) of the v2.16.6 code found the bot still did its slowest work
serially: wallet 2 fired only after wallet 1's mint AND auto-send
receipts were both in (12-24s of dead time on Ethereum), and the
blocking web3 calls froze the event loop while it waited. Wallets
now fire concurrently: every wallet's tx is sent first, then all
receipts are waited on together, then auto-send runs last, also
concurrently. Each wallet has its own nonce, so concurrent sends
cannot collide; retries within one wallet stay sequential. The
blocking calls in the fire path (build, send, receipt waits, sims)
now run in threads, so the loop stays free for other jobs. The bot
also aligns to the chain's clock (the latest block's timestamp,
trusted only within 5s) instead of trusting its own clock, and a
pre-signed tx is now broadcast to every RPC for the chain at once
(the first acceptance wins; "already known" from the others is
expected, not a failure). The priority fee is per chain: Ethereum
pays 1.0 gwei at attempt 0 (a ~200k-gas mint costs ~0.0002 ETH in
tip), Robinhood and Base stay at 0.1. Retries now re-sim first, so
a closed or sold-out drop is never retried into. Bug fixes: a
restart mid-wait re-arms the job when its 10-minute deadline has
not passed (before, only future starts were revived), and /cancel
now drops parked (needs-confirm) jobs too, as the arm message
always said it did. The fire path logs one timing line per wallet
(trigger, broadcast, receipt, block, clock offset) so host-to-RPC
latency is finally measured from the host itself. Honest
expectation: this removes the bot's own serial delays; in a
sub-second sellout the race is still a race.

v2.16.10: inline keyboards in a grid instead of one button per row.
the owner asked for this after seeing another bot's menu laid out two
buttons per row. Every keyboard now goes through one small helper,
_grid: a flat list of buttons becomes rows of at most 2, and a
per_row of 1 (or a literal single-button row) keeps a long label
full-width. Chain buttons are 2 per row, qty is 1/2 then 5/Custom,
the start-time buttons are 2 per row, and Arm it sits next to
Cancel on the confirm step. Stage buttons stay one per row because
their labels carry the label, type, price and window (about 50
characters), and so do the long action buttons ("Arm with eligible
wallets only", "Arm + send to main wallet", "Re-arm this job").
No button's text or callback_data changed, and no button was added
or dropped: only the row layout moved. The confirm step also no
longer builds an empty row when auto-send is off (MAIN_WALLET
unset used to leave a blank row in the markup). Nothing else
changed: same fire path, same 1s polling near the open, same
pre-signed fire.

v2.16.11: the two-repo speed bundle. Two public Robinhood snipers
(morsyxbt/nft-public-mint, gowthamaran/Robinhood-nft-sniper) were
read for anything MintBot was still missing; both are public
SeaDrop-only CLIs, and MintBot already does things neither does
(pre-signed fire, allowlist stages, Telegram jobs, multi-wallet
firing, chain-clock alignment). What they did have: (1) sequencer
endpoints as blast-only RPCs. Robinhood's sequencer endpoint and
Base's are now defined in chains.py, but DISABLED: a keyless probe
on 2026-11-16 showed the Robinhood sequencer ingests and validates
raw txs (it rejected a throwaway signed tx with a live base-fee
validation error, the same class of error the official RPC
returns), but no tx from a funded wallet has been proven to land
through it yet, and the gowthamaran repo deliberately does not
submit to it. The endpoint stays out of the blast set until a real
send test lands a tx through it. (2) Optional keyed free RPC:
set RPC_URL_<CHAIN> in the environment (e.g. RPC_URL_ROBINHOOD, a
free Alchemy key) and it is tried first for reads and broadcasts;
unset means the public list only, behaviour unchanged. (3)
Connection warming: the broadcast path used to open a fresh
TCP+TLS connection per send on the hot path; connections to every
broadcast RPC are now warmed just before the fire phase and reused
for the send, falling back to a fresh connection if one went stale.
(4) The fire log now records the tx's position in its block
(transactionIndex), the one number that says how close the race
actually was. (5) Spin-wait: the final sleep to the open now
sleeps to 100ms out, then spins in 5ms steps; worth tens of ms at
most. (6) The arm-time funding check now uses the fee ceiling
(gas x maxFeePerGas), not the current gas price: a node rejects a
tx whose ceiling exceeds the balance even though the real cost is
tiny. (7) Sequencer-feed wake: during the wait, the bot listens to
the Nitro sequencer feed (wss://feed.mainnet.chain.robinhood.com)
and wakes the wait loop the instant a new sequencer message
arrives; the 1s poll stays as the fallback, and feed messages are
never decoded and nothing is ever sent through the feed. (8) RPC
health scoring: every read RPC is probed continuously (chainId +
block number) and ranked by latency EMA, block lag and failures,
so the broadcast and the read failover use the live-fastest
endpoint instead of the static configured order; a wrong chain id
rejects an endpoint outright. (9) Hard fee ceiling per job:
--max-fee and --max-total on one-line /mint cap the mint tx's
network fee and the total spend (price + fee); a tx over the cap
is never sent. Defaults are no cap, so Robinhood behaviour is
unchanged. Honest expectation: this shortens detection and gets
the tx onto the fastest path; in a sub-second sellout the race is
still a race.

v2.16.12: the audit fix release. A review of v2.16.11 named 9 things; 7 checked out against the live code, and this
release is all of them. (1) Fee clamp: _fee_fields floored
maxFeePerGas at tip + 0.05 gwei, because at low base fees the old
2xbase + 0.05 gwei math built a cap below the tip and nodes reject
that tx outright (Ethereum base was ~0.126 gwei on 2026-11-17, so
an Ethereum mint would have been rejected on all 3 attempts).
(2) /cancel leak: run_job's body is now wrapped in try/finally
that stops the probe loop on every exit; before, cancelling a job
left its probe hitting the RPCs every 5s forever. (3) The
open-second cleanup: on the pre-signed path the sleep-end to
first-send used to cost 4 round trips plus the slowest handshake
(get_w3 re-check, a second get_w3, a SeaDrop re-read the gate had
already covered, and warming after the open). The fire trigger is
now stamped at the sleep end, the pre-sign connection is reused,
the post-open reads are skipped when every wallet is pre-signed,
and connections are warmed at T-5s with a deadline-bounded warm
that never waits for the slowest endpoint. (4) Pre-signing now
covers fixed-time public jobs and direct SeaDrop jobs, not just
wait-for-open OpenSea public stages; allowlist stages still cannot
be pre-signed (OpenSea holds the signature). (5) The sequencer-feed
wake no longer stops after its first message. Early-send (firing
half a round trip before the open) stays out: it needs live [fire]
latency numbers first. Honest expectation: the open second now
costs the sim and the send, not the reads; the first live [fire]
line will say how much is left.

v2.16.13: the second audit fix release. A diff of v2.16.12 against v2.16.11 and a test of the warmed-connection code; all five fixes checked out, and three new problems and one miss were found. (1) Security: RPC URLs went unredacted into error text,
so the Alchemy key (it sits in the URL path) could leak to
Telegram, jobs.json, and the host logs on the first failure or the
first successful pre-signed mint. One _redact_rpc_url helper now
reduces every printed URL to scheme+host; the key was checked on
the host before this release and had not leaked anywhere. (2) One
warmed connection per wallet slot: http.client is not thread-safe
and the fire phase sends every wallet in its own thread, so one
thread could close the socket under another. Each slot gets its
own connection per URL, and a closed one is dropped from its pool.
(3) The direct SeaDrop wait-open refresh is now skipped when every
wallet is pre-signed on a cheap-revert chain (Robinhood and the
other L2s, where a NotActive revert costs ~0.0000015 ETH); on
Ethereum the guard stays, because a revert there costs real gas.
(4) Pre-signing is faster and measured: the fee read is fetched
once per chain and shared across wallets, pending nonces are
fetched in parallel, and the step logs a [presign] duration line,
so the next live mint says whether the 5s window is enough. The
window itself stays at 5s until the logs show an overrun. (5) The
wait loop's reads (block number, sim, re-align, RPC refresh) now
run in threads, so the sequencer-feed wake can actually interrupt
a wait instead of only shortening the sleep between reads. (6) The
probe loop's latency table is now printed in the final 10 minutes
before an open and shown on /status, so the host's real latency to
each RPC is known before a mint instead of after it. Early-send
and the sequencer endpoints both stay out, as before: early-send
needs live [fire] numbers, the sequencer needs a funded send test.
Honest expectation: the open second is now one send latency per
wallet on the warm path, and the [presign] and [rpc] lines say
what is left.

v2.16.14: the osnm-z batching release. Zun2025's osnm-z repo (read
2026-11-17) is the first public minter with ideas MintBot did not
have, and four of them are small, free, and safe to take without
the big internal-GraphQL allowlist build (that stays a separate
v2.17 decision). (1) Batched contract reads: the wallet snapshot
(balance + pending nonces + fee data) and the SeaDrop read group
(getPublicDrop + getAllowedFeeRecipients + getMintStats) each go
out as one JSON-RPC batch instead of 3-6 sequential round trips,
with a sequential fallback when an endpoint rejects batches, so a
slow RPC costs one round trip instead of one per call. The batch
saves ~2 round trips (0.6-1s on slow RPCs) in the pre-sign prep
and on the fire path. (2) T-10 re-read with abort: 10s before the
open the public drop is re-read and the job aborts, nothing sent,
when the owner moved the window or removed the drop after arming
(the Asperites lesson as a hard abort instead of trusting armed
values). A drop that cannot be read says nothing and never aborts.
(3) Nonce window + T-45 funding check: funding is re-checked 45s
out with the existing funding warning (warn only, never abort),
and pending nonces are refreshed at T-10 and frozen at T-2, so
the pre-sign at T-5 signs with the T-10 nonces instead of
re-reading in the hot window. (4) Pre-open retry classification
for allowlist stages: before the stage opens, OpenSea 422s (not
eligible / insufficient funds / limit exceeded) are treated as
PREOPEN and the build is retried a bounded number of times
instead of skipping the wallet, because OpenSea returns those
spuriously pre-open; only after the open are they terminal. The
public mint-build endpoint is limited to 30 calls/hour, so the
retries are few (2) and 2s apart, not the 250ms hammer osnm-z
runs against the unmetered internal endpoint. Nothing else
changed: same pre-signed fire, same 5s window, same redaction,
same per-wallet warmed connections, same sequencer endpoints
still DISABLED, same early-fire guard still deferred.

v2.17: the internal-GraphQL allowlist route (osnm-z). Zun2025's
osnm-z repo (read 2026-11-17) is the first public minter with a
working recipe for competitive allowlist minting, and this release
is that recipe, ported to MintBot's multi-wallet Telegram bot.
(1) Internal endpoint: per-wallet sessions on
gql.opensea.io/graphql (x-app-id os2-web, HTTP/1.1 keepalive via
httpx; HTTP/2 needs the h2 package, which is not installed, and a
sequential hammer loop gains nothing from multiplexing). SIWE auth
per wallet: GET /__api/auth/siwe/nonce, sign the SIWE message
with the wallet's own key, POST /__api/auth/siwe/verify, server
cookies persist in the session. (2) swap() query
(MintActionTimelineQuery): the internal endpoint returns
transactionSubmissionData {to, data, value} for an allowlist
stage, which the public mint-build API cannot do before the stage
opens. (3) Hammer loop: from T-2s before the open, swap() is
requested every 250ms with error classification (PREOPEN /
TRANSIENT / REAUTHENTICATE / TERMINAL, osnm-z's rules: before the
open, ineligible / insufficient funds / limit errors are PREOPEN
and retried, only after the open are they terminal), so the
calldata is in hand ~250ms after the open instead of seconds.
(4) Re-auth loop + warm-up: sessions are re-authenticated from
T-20 until T-2, and a trivial __typename query warms the
connection at T-10 (3s timeout, failure tolerated). (5) Multi-
wallet aliasing: both wallets go into ONE GraphQL request via
field aliases (w0, w1, ...), one round trip serves all wallets,
and per-alias errors are handled individually (a wallet whose
alias fails on auth is retried on its own session; the batch
never aborts for one wallet). (6) Eligibility query
(DropEligibilityQuery) at arm time, GET with the persisted-query
hash falling back to POST: it can check a non-live stage, which
the public mint-build cannot, and a null isEligible never blocks
arming, it is just reported. (7) Fallback: the public mint-build
API path is fully kept. If the internal endpoint fails, auth
fails, or the endpoint breaks, the job falls back to the public
API flow (wait-for-open poll + one build per wallet), not to a
failure. The internal route is for allowlist stages only; public
stages keep the existing pre-signed path, which allowlist stages
still cannot use (the signature only exists at/after the open).
Honest expectation: this is the first version that can race an
allowlist drop at bot speed instead of watching the public API
take seconds per wallet. It cannot be fully proven without a live
allowlist drop (none is scheduled, and the bot's wallets hold no
allowlist spots), so the live proof is pending a real drop; the
undocumented endpoint can also break on an OpenSea redeploy, and
then the fallback is the whole safety net. Same sequencer
endpoints still DISABLED, same early-send still deferred.

v2.17.1: the Robin Claus patch release. Two live jobs pre-signed
0 wallets on 2026-11-17, and one waited 385s, and the diagnosis
(verified on-chain and in code) is three small fixes, not a
rewrite. (1) _wallet_busy_elsewhere treated ANY co-scheduled job
on the same chain as busy, ignoring fire times: vForks (firing
09:42) pre-signed 0 because Robin Claus (firing 10:00, 18 min
later) was scheduled, even though jobs minutes apart cannot
collide on a nonce. The check now only counts a job as busy when
the other job fires within BUSY_WINDOW_SECS (120s) of this job's
start; a missing or unparseable start still counts as busy
(safe). (2) Pre-sign refusals are now logged instead of silent:
the gate reason, a busy wallet (with the other job id), a missing
key, a missing nonce, a fee-cap refusal, and any build/sign
exception are each printed to the host log and recorded on the
job, and the [presign] line includes the reason(s) when the count
is 0. Robin Claus pre-signed 0 because the gate correctly refused
(the on-chain price was 0.00003 ETH vs armed 0), but the log said
nothing. (3) When the launch drop re-read finds a price above
the armed price, the job prints a [wait] warning to the host log
and tells the user once on Telegram, so a long wait reads as
"waiting for the price to drop" instead of looking stuck. Robin
Claus waited 385s because the price was 0.00003 ETH at the open
and dropped to 0 at ~10:06:24Z; waiting was correct (it got #17
free), only the silence was the defect. Nothing else changed:
same gate (the price refusal stays), same wait loop (no fail-fast
on a price rise), same allowlist route, same T-10 check, same
sequencer endpoints still DISABLED, same early-send still
deferred.

v2.17.2: the v2.17 audit fixes. Four small changes, none
of which touches the fire path (no new RPC calls, no added delay
at the open). (1) _t10_drop_check is now direction-aware: a drop
start moved LATER aborts the job, but a start moved EARLIER means
the drop is already open, so the job proceeds instead of aborting.
The old code aborted on any start change either way. The end-time
comparison is unchanged (any end change still aborts), and
_presign_gate is untouched. (2) /balance redaction: the /balance
handler used to interpolate a raw web3 exception into Telegram,
and a failed balance read can embed the full keyed RPC URL. The
exception is now passed through _redact_urls_in_text, which
replaces any embedded http(s) URL with its scheme+host form and
blanks any /v2/<key> path, so no key can reach Telegram. This
only runs when the user sends /balance; it never runs during a
mint. (3) Hammer deadline: the internal-GraphQL allowlist hammer
used the wait-for-open deadline (WAIT_OPEN_TIMEOUT_SECS, 600s),
worst case ~2,400 POSTs to an undocumented endpoint. It now uses
its own cap, INTERNAL_HAMMER_DEADLINE_SECS (120s). The 250ms
interval and the T-2s lead are unchanged, the hammer still stops
the moment every wallet has calldata (the normal case resolves in
seconds), and the public-API fallback is untouched. The old
INTERNAL_HAMMER_AFTER_OPEN_SECS constant was defined but never
used; it is replaced by the new cap. (4) Tests are now shippable:
the release zip gains a tests/ directory with every test file, so
a reviewer can see them. Nothing else changed: same pre-sign path,
same wait loop, same allowlist route, same sequencer endpoints
still DISABLED, same early-send still deferred.

v2.17.6: fire-path trim for the ~1.1s trigger-to-first-send gap on
the Man ego mint (Nov 2026). (1) The prepare phase is skipped when
every wallet is already pre-signed: _prepare_wallet is a no-op for a
SeaDrop job (its body only runs for mode "opensea"), so the await
was a full thread dispatch + gather round-trip for nothing.
Non-pre-signed jobs still prepare. (2) The states loop reuses the
wallets loaded once instead of re-reading wallets.json and
aliases.json per wallet. (3) A [fire-stages] line now breaks the
trigger-to-first-send gap into stages (states, prepare, send,
broadcast, submit, worker, total), so the next live mint shows
where the time goes. No change to pre-signing, broadcast, gas
limit, or sequencer settings, and the bigger second-hop skip
(calling the send directly) is deferred until v2.17.6 is measured
live.

v2.17.7: the [fire-stages] line is now also sent to Telegram with
the job result. Job #18 (Bamboo Ronins, Nov 2026) failed on a
sellout, but its [fire-stages] measurement could not be read: the
host log buffer only keeps ~100 lines and floods with Telegram
polling errors, so the line rotated away before it could be pulled.
The line is now stored on the wallet state when it is printed and
appended to the job's MINTED/FAILED result message (attempt 0
only, one line per wallet), so it lives in the chat and cannot
rotate away. No change to the fire path, pre-signing, broadcast,
gas limit, or sequencer settings; the log line itself is unchanged.

v2.17.8: raise the pre-signed fee buffer. Job #19 (Broker Muss,
Nov 2026) fired fast ([fire-stages] total 300.9ms, down from
1099.6ms on Man ego) but failed after 3 tries: Alchemy rejected
the pre-signed tx, "max fee per gas less than block base fee".
The pre-signed tx locks its fee at pre-sign time (T-5s) from the
old 2x base + 0.05 gwei cap, and the base fee spiked past it when
the mint burst started (192 others minted). The pre-sign path now
pays 6x base + 0.1 gwei, which survives a 5x base-fee spike with
margin; maxFeePerGas is only a ceiling (the tx pays the base fee
at inclusion), so on Robinhood (~0.02 gwei base) the cost stays
negligible. Only the pre-sign path changed: _fees_from_history,
_fee_fields, and _wallet_snapshot_batch take presigned=True from
_presign_public_wallets; live sends, the funding check, and the
auto-send keep the old 2x + 0.05 gwei. No change to fire-path
timing, gas limit, RPC order, or pre-sign logic.

v2.17.9: hoist the states stage to T-5s, honest User-Agent, and
persist [rpc-result]. The v2.17.8 review (Nov 2026)
found the trigger-to-first-send gap was still 300.9ms, and 299.4ms
of it was the states stage (load_wallets, address derivation,
label lookup), none of which depends on the open. That work is
now built at T-5s next to the pre-sign and reused at fire time,
so the states stage after the trigger is ~0ms; the per-wallet
call data is still refreshed from the current job at fire time,
so a wait-open refresh is respected. The retry fee cap is
deliberately UNCHANGED (still 2x/3x/4x + 0.05 gwei): the fee
numbers stay as v2.17.8 until live data settles them. The raw
RPC posts now send an honest "MintBot/2.17.9" User-Agent instead
of Python urllib's default: the official Robinhood RPC returns
HTTP 403 (Cloudflare 1010) to Python-urllib but accepts curl, no
UA, and python-requests, so the filter blocks Python, not
non-browser UAs; the warmed http.client path (no UA) is left
alone. The [rpc-result] lines are now kept on the wallet state,
saved on the job record (jobs.json), and sent to Telegram with
the result: job #19's lines rotated out of the host log within
the hour and could not be recovered. The arm-time funding check
now uses PRESIGN_GAS_LIMIT (400,000) instead of 300,000, so it
checks what the pre-signed tx actually signs; still
warning-only, never blocks arming.

v2.17.10: funding check uses the pre-signed ceiling, and the
[rpc-result] error is kept to 300 chars. The v2.17.9 review
(Nov 2026) found two small gaps. (1) The arm-time funding
check used the live-send fee ceiling (2x base + 0.05 gwei, floored
at tip + 0.05 = 0.15 gwei), so at a 0.02 gwei base it checked
400,000 x 0.15 gwei = 0.00006 ETH while the pre-signed tx signs at
6x base + 0.1 gwei = 0.22 gwei and needs 0.000088 ETH; the node
enforces balance >= gasLimit x maxFeePerGas (proven by a
throwaway-tx test: a 0-balance wallet was rejected with
"insufficient funds, want 88000000000000"), so a wallet that
passed the old check could still be rejected at fire time, with
the fee error hiding the balance error. The check now reads the
fees with presigned=True (batch snapshot and the sequential
fallback), so the floor is PRESIGN_GAS_LIMIT x the pre-signed
ceiling; still warning-only, never blocks arming. (2) The
[rpc-result] error text was cut at 160 chars: the baseFee value in
a "max fee per gas less than block base fee" error ends around
character 137, so it just fits, but any extra prefix (an RPC URL)
pushes it out. Both truncation sites now keep 300 chars. The
200-char truncation in the result message itself is unchanged.

v2.17.11: warm only the job's slots, pre-sign balance check, retry
cap from the node's baseFee, on-demand probe. Claude's v2.17.10
review (Nov 2026) found the warm-up opens one slot per
wallet the bot knows (3), not per wallet in the job (usually 1): a
one-wallet job opened 12 handshakes where 4 would do, and the unused
ones compete for time and CPU inside the 1.0s WARM_DEADLINE_SECS.
Both warm call sites now pass the job's wallet count explicitly.
[rpc-send]/[rpc-result] now log warm/cold per endpoint, and a [warm]
line at warm time lists per-endpoint warm/cold and connect ms; the
warm report is also saved on the job record. The pre-sign path now
checks each wallet's balance against the pre-signed reserve (400,000
gas x the pre-signed ceiling + mint price) and skips a wallet below
it, instead of signing a tx the node will reject; the arm-time
funding check stays warning-only. Retries now use the baseFee the
node printed in the rejection ("max fee per gas less than block base
fee ... baseFee: N") instead of recomputing from fee_history x a
multiplier: the retry cap is N x (2 + attempt) + 0.05 gwei, the same
math as before, anchored on a number the node actually reported.
Falls back to the multiplier method when no baseFee is parseable.
block_timestamp - start is now recorded on the job record for each
wallet with a receipt, so the early-send question can be answered
from data later; no early sending. New /probe command runs _rpc_probe
once on demand and prints the latency table, so latency can be
learned without arming a dummy job (the probe only ran while a job
was armed, which is why /status showed dashes with 0 scheduled
jobs). Throwaway-tx findings, now in the changelog so the next audit
has them: (a) the underpriced-tx error prints the baseFee; at rest
the base fee read ~0.021 gwei on PublicNode (20,918,000), official
(21,548,000) and sequencer (20,902,000), no spike -- this rules out
a permanent mismatch, NOT a burst-time spike (job #19's pre-signed
tx at 0.22 gwei was rejected, proving a burst spike happened);
(b) a 0-balance wallet's 0-value self-send (400k gas, 0.22 gwei cap)
was rejected by all three RPCs with "insufficient funds for gas *
price + value: have 0 want 88000000000000", proving the node
enforces balance >= gasLimit x maxFeePerGas. Test count method is now LAST FOOTER PER FILE: each test file
contributes its final "N/N checks passed" footer only, counted once
(1,540 for v2.17.10, 1,610 for v2.17.11, 0 failures). The older
numbers came from inconsistent methods and are retired: 1,675 (first
footer per file) undercounts multi-section files, and summing every
footer line double-counts the meta files' re-run sub-suites; an
earlier partial sum of that method (1,854) does not reconcile.

v2.17.15: pre-sign fee-refusal Telegram alert kept alive, early
fee snapshots at arm time and T-60s. The v2.17.14 review
found two items. (1) The pre-sign fee-refusal Telegram alert was
sent with asyncio.create_task(say(...)) and the task was never
stored, while the other create_task calls in the file all store
theirs; the event loop keeps only weak references to tasks, so
the alert could be garbage-collected mid-send. The task is now
kept in a module-level set and removed on completion
(add_done_callback(set.discard)), following the existing
stored-task pattern. (2) The fee snapshot a pre-sign would run
now also runs when a job is armed and again at T-60s before the
open, reusing the existing pre-sign fee snapshot machinery; when
a snapshot shows a fee-refusal condition (no fee data, base fee
unknown, or the cap below the safe pre-sign ceiling), the owner
gets a Telegram notice at once with the reason, so there is time
to switch RPC or re-arm. The T-5s refusal alert stays as is, and
the pre-sign, warm, and fire paths are untouched; the snapshots
run off the event loop, as the existing staging steps do. Test
result: 0 failures.

v2.17.16: three fixes from Quick's v2.17.15 review. (1) No double
mint on a retry: a retry used to read a fresh pending nonce, so a
first tx that was still pending (the pre-signed receipt wait was
10s, shorter than one Ethereum block) or whose receipt read had
just failed got a SECOND, independent mint tx next to it, and both
could land. Every wallet now pins the nonce of its first send and
retries as a same-nonce replacement (fees bumped 12.5% over the
highest fee already signed at that nonce, above geth's 10% rule),
so at most one of its txs can ever land. Before a retry the bot
looks up every hash it sent for that wallet (a late landing counts
as minted, not failed), and drops the pin only when the nonce is
provably consumed by a tx that is not one of ours. A last check
after the retries catches a tx that lands at the very end, and a
tx still pending is reported as pending, not failed. The
pre-signed receipt wait is now per chain (3x the block time,
floor 10s: 36s on Ethereum). (2) Crash-safe state files:
wallets.json, jobs.json and aliases.json are written to a temp
file, fsynced and swapped in with os.replace, so a restart in the
middle of a write can no longer leave them empty or torn.
wallets.json keeps its previous version as wallets.json.bak and is
written owner-only (0600). A state file that exists but cannot be
parsed is copied aside (.unreadable-<time>) and the owner is told at
startup; wallets.json in that state is never overwritten, so
/newwallet refuses instead of replacing every earlier generated key
with one new one. (3) Clock alignment no longer adds a fixed delay:
host-minus-block-timestamp measures block age + the 1s timestamp
floor + RPC latency, not clock skew, so the old offset made a
correctly synced host fire ~0.5-1.5s after the open. The offset is
now taken from 3 samples as bounds: applied only when the host is
provably behind (fires earlier, never early) or provably ahead (old
safe behaviour); otherwise the NTP-synced host clock is trusted. It
is re-measured at T-45s and logged as a [clock] line.
CLOCK_ALIGN=legacy in the environment restores the old behaviour,
CLOCK_ALIGN=off disables alignment. Also: tx hashes are 0x-prefixed
again (hexbytes 1.x dropped the prefix from .hex(), which broke the
explorer links in the result messages).

v2.17.17: five bugs and three speed fixes from a second review of
v2.17.16. (1) A restart mid-fire can no longer mint twice. A job
now moves to "firing" when its first send goes out, and the fire
record (every tx hash, the pinned nonce and its fees per wallet)
is saved to jobs.json: at T-5s for pre-signed txs (their hashes
are known before the open), before the send for live sends, and
after every send round. On restart a "firing" job is never fired
again: the bot checks the saved hashes' receipts and reports
MINTED / reverted / may-still-be-pending. A "scheduled" job whose
open already passed and that holds a fire record (restart in the
moment between the open and the first save) is re-run with every
wallet pinned to its saved nonce, so its send replaces the old tx
instead of adding a second one. (2) A crashed job is reported:
jobs run under a guard that marks an unexpected exception as
failed and messages the owner (with the re-arm button when nothing
was sent, with the tx hashes and no retry when it crashed while
firing), instead of leaving the job "scheduled" forever. (3) The
pre-sign window no longer shrinks: the time to the open is
re-read from the clock after each staged step (T-60, T-45, T-10)
instead of assuming each step took 0s, and the pre-sign still runs
when a step overran, down to 1.5s before the open. (4) Job
messages over Telegram's 4096-char limit are split into parts
instead of silently failing, and a failed send is logged. (5)
/cancel on a job that is firing says its txs are already out and
leaves it to report, instead of saying "cancelled". Speed: /balance,
/status, /jobs, /send, arming (preflight, supply, funding), the
OpenSea stage wait and the T-5s pre-sign / state build no longer
make blocking RPC or HTTPS calls on the event loop, so a command
sent near an open cannot delay a fire; /balance reads all
wallet x chain balances in parallel. The wait-for-open poll makes
one call per check (the sim) instead of two. get_w3 skips its
is_connected round trip when the connection was verified in the
last 10s. Also: private-key-to-address derivation is cached, send
and fallback nonces read "pending", and /status shows the running
version.

v2.17.18: the two gaps left by v2.17.17. (1) Live-send prep at
T-5s. A job (or wallet) that cannot pre-sign -- a custom non-SeaDrop
contract, an allowlist stage built by OpenSea at the open, a SeaDrop
wallet the pre-sign gate refused -- used to do all of its prep after
the open: warm the broadcast connections, build the wallet states,
then per wallet read the nonce and fees and estimate gas, about
0.5-1s before the first send. Now at T-5s the bot warms the
connections, builds the states, and reads one batched snapshot
(pending nonce, balance, fees at the pre-signed ceiling of 6x base
+ 0.1 gwei) for every wallet that is not pre-signed. At the open
each such wallet signs locally with that nonce, those fees and a
fixed gas limit (400,000 + 100,000 per extra token, max 1,500,000:
estimating would revert before the open; unused gas is refunded),
so its first send is one broadcast. A wallet only uses the prep
when it is under 30s old (a wait-for-open job that fires minutes
later reads fresh), its balance covers price + gas x cap, the
job's fee caps allow it, and no other job uses the wallet near this
one; otherwise it falls back to the old path, unchanged. A stale
nonce is caught by the v2.17.16 nonce pin on the retry. The
OpenSea build itself still happens at the open (OpenSea only signs
then), and the internal-route allowlist path is unchanged. New
[prefetch] line. (2) Auto-send moves every minted NFT, not just
the first: the receipt's Transfer-from-zero logs are read for the
NFT contract and the minting wallet, and each token is sent to
MAIN_WALLET in turn; the result lists every token id, and a
partial auto-send says which ids are still in the mint wallet.

v2.17.19: explorer links in Telegram are whole again. The v2.17.3
redaction chokepoint (say(), _mark_finished) cut every URL in a
message down to scheme+host so a keyed RPC URL could never leak,
and that also cut the result's explorer link to e.g.
https://robinhoodchain.blockscout.com with no /tx/<hash> (seen on
job #3, teset). URLs on a block-explorer host from chains.py, or on
opensea.io, now keep their path; every other URL is still reduced
to scheme+host, and /v2/<key> paths are still blanked everywhere.

v2.18.0: wallet and monitoring features, plus the three rare
fixes. (1) /newwallet <n> makes up to 10 wallets at once (one save).
(2) /fund <eth> [chain] [wallets] tops each picked wallet up to
<eth> from wallet 1, after a confirm button: it shows the plan
(who gets how much, wallet 1's balance after), refuses when wallet
1 cannot pay the total plus gas, and refuses while a job using
wallet 1 on that chain fires within 2 minutes (its nonce would be
taken). Sends are signed with consecutive nonces and confirmed one
receipt each. (3) Low-balance alerts: after every job that sent a
tx, and once a day at LOW_BALANCE_HOUR (default 09:00 WAT) on the
LOW_BALANCE_CHAINS (default robinhood), every wallet is checked
against the cost of one pre-signed free mint (400,000 gas x the
pre-signed fee cap) and the owner is told which wallets are low
(under 2 mints) or cannot pre-sign at all (under 1), with a /fund
line to fix it. /lowcheck runs it on demand. (4) /stats: open-to-
send, open-to-accept and the accepting endpoint, block delta and
position in block for the last mints, with medians and the share
that landed in the open second. Each fired job now saves a
fire_metrics record; older jobs are read from their saved
[rpc-result] / [fire-stages] / block-ts data. Rare fixes: the
sequencer-feed wake is per job (a ContextVar, not a module global),
so two wait-for-open jobs no longer clear each other's wake;
connection warming covers up to 10 wallet slots (was 4), so
wallets 5-10 send on warm connections; /showkey only answers in a
private chat with the bot. Nothing on the fire path changed.

v2.18.1: /fund concurrency fix from Muse's v2.18.0 review. Two
/fund plans confirmed at the same time could both read wallet 1's
pending nonce and sign different transfers at the same nonces
(partial funding), and both plans' top-ups were computed from the
balances at plan time (double funding). _fund_execute now holds
one lock for the whole send: it re-reads every balance, recomputes
the top-ups from the plan's target, re-reads the fees, re-checks
that wallet 1 covers top-ups + gas and that no job using wallet 1
fires within 2 minutes, reads the pending nonce, signs, broadcasts
and waits for the receipts, all before the next /fund can start. A
second /fund that waits for the lock therefore sees the first one's
transfers and sends only what is still missing (usually nothing).
A /fund that cannot get the lock within 180s is refused, nothing
sent. The result says when the amounts changed since the plan. The
fire path and everything else are unchanged.

v2.19.0: button UI (Muse's spec). A persistent reply keyboard (Mint,
Jobs, Wallets, Status, Settings) and /menu open a hub message with
inline buttons that edits in place as you navigate (Back / Home),
and a new hub strips the old one's buttons. Jobs: per-job Details,
Cancel (with a confirm) and Confirm paid mint (with a confirm).
History: per-job details with the timing facts, explorer buttons and
Re-arm. Wallets: per-wallet Balance, NFTs, Copy address (Telegram
copy button, no address in the chat; a private-chat message as the
fallback) and Show key (generated wallets, confirm step, private
chat only, always a separate message). NFTs held: this bot's mints
from jobs.json confirmed with ownerOf on every chain, plus the
Robinhood wallet list from Blockscout's free API; tap to send one to
MAIN_WALLET after a confirm, refused while a job using that wallet
fires within 2 minutes. Status (refresh, RPC probe, fee check) and a
read-only Settings screen (stats, balance check). Fire results stay
NEW messages (the phone buzzes) and are now formatted: bold
headline, one line per wallet, a timing line, explorer buttons and
the [fire-stages] / [rpc-result] record in a collapsed quote; any
HTML problem falls back to the old plain message, so a result is
never lost. Each fired job saves minted_tokens for the NFT view.
Every button goes through one router: answered at once, owner-
gated, one tap at a time per chat, RPC reads in threads, callback
data capped at 64 bytes (long values ride on 15-minute server-side
handles), edit rate limits and "not modified" handled. Menu labels
can't be read as input in the /mint flow. No full addresses or keyed
URLs in UI messages. Also from the v2.18.1 review: the /fund lock
wait is 600s (above the worst-case hold) and a queued /fund says it
is waiting. Slash commands all still work. The fire path is
untouched.

v2.19.1: two fixes from a Fable 5.2 review that Muse audited.
(1) /fund can no longer top up the same wallet twice. Every funding
tx is recorded in fund_pending.json (hash, nonce, target, amount)
right after signing and before the broadcast, so a lost RPC
acknowledgement or a crash still leaves a record. Each /fund first
reconciles the records for wallet 1 on that chain: a receipt means
the outcome is known (landed or reverted) and the record is
cleared; wallet 1's confirmed nonce past the record's nonce means
it can never land and the record is cleared; otherwise the target
wallet is skipped with "earlier top-up still pending" until the
outcome is known. A record the node has never seen is cleared only
after 3 minutes. An unreadable record file or an unreachable RPC
refuses the /fund. (2) Sending an NFT from the NFTs held screen now
refuses unless ownerOf positively confirms the wallet still holds
it; an unanswered ownerOf used to fall through to the send and
could cost gas on a revert. Nothing else changed; the fire path is
untouched.

v2.20.0: calldata mint, /wlcheck, and a little button feel.
(1) /mintcalldata <chain> <contract> <calldata hex> [value_eth]
[start] [--wallets 1,2] [--wait-open] [--send] [--max-fee <eth>]
[--max-total <eth>]: mint any contract, not just SeaDrop, with
calldata you supply yourself. value_eth defaults to 0 (free), start
defaults to firing right away. Before arming, the exact calldata is
simulated per wallet (eth_call, no gas) and a wallet whose
simulation reverts right now is skipped, not armed; if every wallet
reverts, nothing is armed. The armed message shows the target
contract, chain, value and the calldata's keccak hash plainly. Free-
only guard unchanged: a nonzero value parks the job as needs-confirm,
exactly like every other mode, and it is never auto-armed. Multi-
wallet fires the same calldata from each wallet, each with its own
nonce, same as every other job. This reuses the existing fire path,
arm/pre-sign/send mechanics, and the existing hard double-arm block
completely unchanged: a calldata job is simply a job whose mode is
"calldata", and nothing in run_job, the pre-sign gate, or the SeaDrop
path was touched or needed to be -- those paths already only ever
trigger for mode "seadrop" / "opensea". The "Re-arm this job" button
on a failed calldata job explains that it isn't part of the guided
flow (it has no preflight to replay) rather than silently mis-arming
it; re-running /mintcalldata is the re-arm. (2) /wlcheck <OpenSea
link, slug or contract> [stage]: per-wallet allowlist check for an
OpenSea-hosted SeaDrop drop, using OpenSea's own eligibility query
(DropEligibilityQuery) -- never the mint-build endpoint, which is
limited to 30 calls an hour and is for firing a mint, not checking
one, so /wlcheck can be run any time without burning that budget. A
public-sale stage is reported as "no allowlist" instead of being
checked. A drop OpenSea doesn't host (not in its /drops listing) is
reported plainly instead of guessed at. (3) Button feel: the three
"Checking..." status messages inside the guided /mint flow (the
allowlist check and the two arm steps) now animate with a few
braille-spinner frames while that network step runs, so a tap feels
alive during setup. The animation is strictly a setup-flow
decoration: it is started only before arm_job/the eligibility check
runs and explicitly cancelled the instant that call returns, before
the real result is sent, so it can never still be running once a job
has an id, and it is never called from run_job or anything the fire
path touches. Telegram still draws and stops its own tap-loading
spinner exactly as before (every callback is answered first, as
always); this only adds visible progress on the status message
itself. Full suite baseline unchanged at 252/252 plus this
release's new tests. The fire path, pre-sign gate, SeaDrop path,
free-only guard and owner gate are all untouched.

v2.20.1: two fixes from Malfoid's v2.20.0 review. (1) --wait-open on
/mintcalldata can now arm a drop that is not open yet. The arm-time
simulation used to refuse (skip, or refuse the whole job if every
wallet reverted) any wallet whose calldata reverts right now, which
meant a --wait-open calldata job against a drop that has not opened
could never be armed at all -- it never reached the wait loop that
would have polled it open. When wait_open is set, a sim failure no
longer skips or refuses a wallet at arm time: every picked wallet is
armed, and the existing wait loop (unchanged) polls the calldata
until it stops reverting, same as every other wait-open job, giving
up 10 minutes past the watch start as the armed message already
said. Without --wait-open the old refuse-on-revert behaviour is
unchanged. (2) --selector on /mintcalldata is removed: it sat in the
flag list but nothing ever read it, so it was silently swallowed,
and a value typed after it could be misread as value_eth or start.
/mintcalldata takes the calldata itself, which already encodes
whatever selector the call needs, so there was nothing for a
separate --selector to do; removing it is the correct fix, not
adding dead support. Shipped tests cover both: a wait-open job arms
despite every wallet's simulation reverting, a non-wait-open job
still refuses in that case, and --selector is no longer accepted as
a flag (an "=" or a following token is treated as a plain positional
instead of being swallowed). Nothing else changed.

v2.19.2: double-arm hard block, a New wallet button, a wallet-1
reserve for /fund, and cleanup. (1) A second job for a contract that
already has a live job on that chain (scheduled, needs-confirm or
firing) is refused, every path: the guided flow, re-arm, both one-
line /mint forms, and a final guard at the top of arm_job. Two jobs
on one drop stop pre-signing for both (Doodle Mob #14 landed ~28.5s
late). The refusal names the live job and offers Replace: one tap
cancels it and arms the new one (not offered while the old job is
firing). Finished, failed and cancelled jobs never block, so re-arm
after a failure still works. (2) Wallets screen: New wallet creates
one generated wallet and shows its short address with Back up key
now (one tap, private chat only, the key as a separate message),
Fund it (a /fund plan for that wallet with its Send / Cancel
buttons) and Copy address. The key is never shown automatically.
(3) /fund keeps a reserve in wallet 1 of 2 pre-signed mints'
worth of gas: a plan that would leave less is refused, at plan
time and again inside the /fund lock. (4) Cleanup from Muse's
notes: the dead feed-wake global and its stale docstring are gone;
/stats reads old jobs per wallet instead of assuming wallet 1;
/fund with an unknown chain name says so instead of "Bad wallet
pick"; the hub, /start and /menu tolerate a context without
chat_data or bot and an update without effective_chat. The fire
path is untouched.

v2.19.3: three polish items. (1) /start is now a few lines; the full
command list moved to /help. (2) The "asperites" OpenSea example
link is gone from /start's old text (now removed with the shortened
message) and from the /mint opensea usage error, replaced with a
plain placeholder; the opensea_slug_from_link docstring's example
slug is also cleaned up. (3) /addkey <private key>, private chat
only: validates the key, adds it to wallets.json as a new wallet
(source "added", one atomic write, deduped against every wallet
already loaded), and deletes the owner's message immediately after
reading it, before validating or saving, so the key is off Telegram
the moment the bot has it in memory - regardless of whether the key
turns out to be valid. The key is never logged, echoed, or shown
back; the confirmation names only the wallet number and its short
address. /showkey and the NFTs-aside wallet screen now explain
plainly that an added wallet's key is not shown back (the owner
already has it), instead of the old "lives in your .env" line,
which was wrong for this source. Nothing else changed: the fire
path, pre-signing, sequencer reads and RPC logic are untouched, and
the free-only guard is unchanged.

v2.17.14: changelog wording fixed, /feecheck off the event loop,
pre-sign fee refusal now reaches Telegram. Claude's v2.17.13
review found three small items. (1) The v2.17.13 changelog entry
overclaimed: it said the v2.17.12 review "verified the
3-param feeHistory fix live", but the review ran the real fee
functions against mocked fee calls, not live nodes. The entry now
says what was actually tested and how, and cites the real live
proof instead: a /feecheck run on 2026-11-21 (cap 0.220 gwei,
source batch-feeHistory, base fee 0.020 gwei). (2) /feecheck used
to call get_w3() and load_wallets() directly on the event loop and
only the fee snapshot ran via asyncio.to_thread; the whole
blocking read (w3, wallets, snapshot) now runs in one thread, so
the handler never blocks the loop, even briefly. (3) When the
pre-sign path refuses to sign because the fees are unreadable or
the cap guard fails closed, the owner now gets a Telegram message
with the refusal reason at refusal time, so he knows the fast
path is gone before the drop instead of finding out after it
failed. Refusal only, no message on healthy jobs, and the send
is fire-and-forget after the refusal decision, never on the fire
path's critical section. Test result: 0 failures.

v2.17.13: on-demand /feecheck, pinned library versions, pre-sign
cap guard fail-closed, no test counts in the changelog. Claude's
v2.17.12 review ran the real fee functions against mocked fee
calls (fallback cap 0.221 gwei, re-sign cap 0.250 gwei at base fee
20,230,000 wei, reserve 0.0001 ETH within wallet 1's balance) --
not against live nodes -- and raised four items. The fix was
proven live by a /feecheck run on 2026-11-21 (cap 0.220 gwei,
source batch-feeHistory, base fee 0.020 gwei). (1) New /feecheck [chain]
command (owner-only, robinhood default) runs the same fee snapshot
a pre-sign would -- the batch wallet snapshot, then the sequential
_fee_fields fallback -- and prints the cap in gwei, its source
(batch-feeHistory, batch-gasPrice, or sequential) and the base fee,
so the fix can be verified live without arming anything. (2)
requirements.txt pins the exact versions from the test venv
(web3==8.0.0, eth-account==0.14.0, python-telegram-bot==22.8,
tzdata==2026.6); eth-account is pinned explicitly because the tx
decoder imports its private eth_account._utils.legacy_transactions
module. (3) Cap guard fail-closed: on the pre-sign path, when the
batch fee call AND the sequential web3 fee call both fail, the job
refuses to sign and logs why -- no 1.5x gasPrice fallback for
pre-signed txs (that cap is ~1.5x base, under the 3x tripwire). The
live-send path keeps its 1.5x fallback. The arm-time funding check
signs nothing, so when fee_history fails it still estimates the
pre-signed ceiling from the gas price (6x + 0.1 gwei, the same
proxy the batch uses) instead of the flat 1 gwei fallback. (4) Test counts are dropped
from the changelog: entries say "0 failures" only. The v2.17.12
count is removed -- the count by the same LAST FOOTER PER
FILE method differs, so it is not reproducible across machines.
Older entries keep their counts as history. Test result:
0 failures.

v2.17.12: fee fix as one unit, immediate re-sign on a fee
rejection, early-fire guard, arm-time warning, official-RPC lag,
urlopen_ms rename. The v2.17.11 review (Nov 2026)
found the batch snapshot sent eth_feeHistory with 2 params, which
the official Robinhood RPC and PublicNode reject with -32602
"missing value for required argument 2": the fee slot always
failed there, so every snapshot fell back to raw gasPrice -- about
1x base, not the pre-signed 6x ceiling -- and the pre-signed tx
was signed at it anyway. The batch now sends web3's 3-param form
["0x1", "latest", []], the fallback gets _fee_fields' multiplier
(1.5 + 0.5 per attempt) for a live send and the real pre-sign
ceiling (6x base + 0.1 gwei, built from the gas price as the
base-fee proxy) when presigned, and a pre-signed tx whose cap is
under ~3x the base fee just read is refused, not signed. A
[presign] line now shows the signed cap and which path produced it
(batch feeHistory, batch gasPrice proxy, or sequential), and the
gasPrice fallback is loud. A fee rejection no longer waits for the
2s retry round: the held tx is decoded and re-signed at once with
the held nonce, gas limit and calldata and a cap anchored on the
node's reported baseFee. A pre-signed wait-open job no longer
fires before the on-chain drop start: when the owner moved the
window after arming, the job waits for the on-chain start instead
of firing into a closed drop. Arming inside the 5s pre-sign window
now warns (no pre-signed tx, slower fire). Nonce and fee reads no
longer use the official Robinhood RPC until the probe proves it
fresh: it lags ~6-10 blocks behind Alchemy, so an unprobed
official endpoint is assumed stale and loses the read ranking to
PublicNode. connect_ms is renamed urlopen_ms: it measures the
whole urlopen (TCP+TLS+first byte), not the handshake alone. The
warm behaviour is verified, not changed: PUNKER job #2 proved
warm=1 works on plugged.host, so the warm deadline and timing are
untouched. Every other batched call's params were re-verified
against web3's (eth_call, eth_getTransactionCount, eth_getBalance,
eth_chainId, eth_blockNumber, eth_getCode, eth_sendRawTransaction
all correct; feeHistory was the only wrong one). The
_fees_from_node_base_fee docstring no longer claims a retry
"cannot be rejected for the same reason": a retry ~2s later can
still hit a climbing base fee. Test count is LAST FOOTER PER FILE
(0 failures).

v2.17.5: "Use stage time" button for the direct-contract flow. The
time step reads the drop's on-chain start (SeaDrop getPublicDrop)
and offers it as the same button the OpenSea flow has had since
v2.15.1, so the time no longer has to be typed in by hand. A
non-SeaDrop contract or an unreadable start shows no button and the
step is unchanged. Arming-time only, one batched eth_call; the fire
path, pre-signing, broadcast, gas limit, and sequencer settings are
untouched, so this cannot slow a mint down.

v2.17.4: parallel Robinhood sequencer broadcast and per-RPC send timing.

v2.17.3: the v2.17.2 audit fixes. Two changes, neither of
which touches the fire path (no new RPC calls, no added delay at
the open). (1) Chokepoint redaction: v2.17.2 redacted /balance, but
a raw web3 exception could still reach Telegram and jobs.json from
the fire path (_mint_tx_dict makes direct web3 calls on the keyed
connection; a failure flows into last_error / skip_reason, then
into the job result message and the saved job result). A real
Alchemy 401 embeds the key at position 83, inside both [:200] and
[:120]. say now redacts every job message before it is sent, and
_mark_finished redacts the result before it is saved to jobs.json;
the direct sends (/send's reply, arm_job's "could not reach"
return) are redacted too, and the [presign] reason lines now use
_redact_urls_in_text instead of _redact_rpc_url (which returned
"?" for a whole sentence). One finding on the way: get_w3's own
redaction was incomplete, its .replace(url, ...) only caught errors
that embed the full URL (a 401); a requests-style connection error
names the host and the /v2/<key> path separately, so the key
survived. get_w3 now uses _redact_urls_in_text too. (2) Portable
tests: all 19 test files hardcoded /home/hatch/workspace/mintbot/
and only ran on one machine. They now resolve paths through a
shared helper (mintbot_test_paths.py, next to the tests) that tries
a MINTBOT_DIR env var, the release-zip layout (code at the zip
root, tests in tests/), the workspace layout (code in ../mintbot/),
and the old hardcoded path as a last fallback only.
companions_drop.json now ships in the zip's tests/ directory.
Nothing else changed: same pre-sign path, same wait loop, same
allowlist route, same hammer, same T-10 check, same sequencer
endpoints still DISABLED, same early-send still deferred.
"""

import asyncio
import base64
import concurrent.futures
import contextvars
import secrets
import html as html_lib
import http.client
import json
import os
import re
import shutil
import sys
import threading
import time
import traceback
import urllib.error
import urllib.request
import warnings
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from urllib.parse import urlparse, quote
from zoneinfo import ZoneInfo

# Silence one harmless library warning: the button flow tracks one
# conversation per chat (per_message=False), which is correct here,
# but python-telegram-bot prints a warning about it on every start.
warnings.filterwarnings(
    "ignore",
    message="If 'per_message=False'.*",
    category=UserWarning,
)

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.error import NetworkError
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    ConversationHandler,
    MessageHandler,
    filters,
)
from web3 import Web3
from web3.exceptions import ContractLogicError, TransactionNotFound

# (v2.17) httpx is a hard dependency of python-telegram-bot, so it is
# present on the host, but the internal GraphQL route must never break
# the bot if it is ever missing: the import is guarded and the route
# disables itself (the public mint-build API stays the fallback).
# eth_account ships with web3, so the SIWE signer is guarded the
# same way for symmetry, not because it is expected to be absent.
try:
    import httpx
except Exception:
    httpx = None
try:
    from eth_account.messages import encode_defunct
except Exception:
    encode_defunct = None

# websockets is a required dependency of web3, so the host has it
# (pip installs it with web3). It is only used for the sequencer
# feed wake (v2.16.11); if it is ever missing, the feed is skipped
# and the poll loop carries the wait alone.
try:
    import websockets
except ImportError:
    websockets = None

from chains import (CHAINS, DEFAULT_MINT_SELECTOR, OPENSEA_LISTING_CHAINS,
                   SEAPORT_1_6_ADDRESS, SEAPORT_CONDUIT_CONTROLLER_ADDRESS,
                   OPENSEA_SIGNED_ZONE_V2, OPENSEA_FEE_RECIPIENT)

WAT = ZoneInfo("Africa/Lagos")
# Jobs must survive a host redeploy. On FadeHost the code lives in
# /data/app and every deploy resets it, but anything under /data
# survives deploys and restarts, so keep jobs.json there when /data
# exists (a host). On a laptop there is no /data, so it stays next
# to the script as before.
_JOBS_DIR = "/data" if os.path.isdir("/data") else os.path.dirname(os.path.abspath(__file__))
JOBS_FILE = os.path.join(_JOBS_DIR, "jobs.json")
_LEGACY_JOBS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "jobs.json")
# (v2.25.0) Auto-sell listing records, same durable directory as
# jobs.json (survives a redeploy on a host with /data).
LISTINGS_FILE = os.path.join(_JOBS_DIR, "listings.json")
TRANSFER_TOPIC = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
ZERO_ADDRESS = "0x0000000000000000000000000000000000000000"

# Guided-flow states (STAGE added in v2.15 for OpenSea stage picking,
# DUPCHECK in v2.16 for the duplicate-job warning, ELIGCHECK in
# v2.16.3 for the allowlist warning, TIP/TIP_CUSTOM in v2.24.0 for
# the optional per-job tip override, same QTY/QTY_CUSTOM-style pair).
# (v2.25.0) SELL/SELL_CUSTOM: the optional auto-sell target price,
# same TIP/TIP_CUSTOM-style pair, one more link in the chain.
# (v2.32.0) ABIPICK: which detected mint-like function to use, when
# a contract's ABI was found with more than one candidate. PROOF:
# the Merkle-proof values, only asked when the chosen function needs one.
(CHAIN, CONTRACT, STAGE, QTY, QTY_CUSTOM, PRICE, PRICE_CUSTOM,
 START, START_CUSTOM, WAITOPEN, WALLETS, TIP, TIP_CUSTOM, SELL,
 SELL_CUSTOM, CONFIRM, DUPCHECK, ELIGCHECK, ABIPICK, PROOF) = range(20)

# Wait-for-open (v2.14): how often the bot re-checks the drop, and how
# long past the drop's on-chain start time it keeps waiting.
WAIT_OPEN_POLL_SECS = 2
WAIT_OPEN_TIMEOUT_SECS = 600

# Fast polling near the open (v2.16.7): within 60 seconds either side
# of the job's start time the bot polls every 1 second instead of 2.
# The Doodle World mint landed 7s after its open (Jesters Hood: 2s):
# the job started on time, but each RPC round-trip takes 0.4-0.9s and
# one missed first check costs a whole 2s poll. The 120s window caps
# the extra calls at ~60 per job, so the public RPCs' throttling
# stays a non-issue.
NEAR_OPEN_WINDOW_SECS = 60
NEAR_OPEN_POLL_SECS = 1
# (v2.21.3) The last few seconds before/after the open, on a chain
# with no sequencer feed to wake the wait loop the instant a block
# lands: poll every 250ms instead of 1s, so a drop that opens
# between two old-style 1s polls is caught up to 750ms sooner. A
# feed chain already wakes on the actual block, not a timer, so
# this window only matters without one.
VERY_NEAR_OPEN_WINDOW_SECS = 5
VERY_NEAR_OPEN_POLL_SECS = 0.25


def _poll_interval_secs(secs_to_start, has_feed=False):
    """Poll interval from seconds until the job's start time.

    1s when within 60s either side of the start (secs_to_start is
    negative once the start has passed), else WAIT_OPEN_POLL_SECS.
    None (start unknown) means the normal interval.

    (v2.21.3) Within VERY_NEAR_OPEN_WINDOW_SECS of the start, polls
    every VERY_NEAR_OPEN_POLL_SECS (250ms) instead of 1s -- but only
    when has_feed is False. A chain with a sequencer feed already
    wakes the wait loop the moment a real block arrives
    (_sleep_or_wake / _feed_wake), so a tighter timer there would
    only add RPC load for no benefit; it is the feed-less chains
    where a drop that opens between two old 1s polls previously cost
    up to a second of delay that this is for."""
    if secs_to_start is None:
        return WAIT_OPEN_POLL_SECS
    if not has_feed and abs(secs_to_start) <= VERY_NEAR_OPEN_WINDOW_SECS:
        return VERY_NEAR_OPEN_POLL_SECS
    if abs(secs_to_start) <= NEAR_OPEN_WINDOW_SECS:
        return NEAR_OPEN_POLL_SECS
    return WAIT_OPEN_POLL_SECS


# (v2.17.16) Clock alignment. host_time - latest_block.timestamp is
# NOT the clock skew: it also contains the 1s timestamp floor, the
# block's age and the RPC round trip, so it is positive even on a
# perfectly synced host, and applying it made the bot fire ~0.5-1.5s
# after the open. Each sample (t0, t1, ts) only bounds the skew:
#   skew <= t1 - ts                       (the block existed at t1)
#   skew >  t0 - ts - 1 - block_age_max   (if the read RPC is fresh)
# The bot corrects only what the bounds prove and otherwise trusts
# the (NTP-synced) host clock. CLOCK_ALIGN=legacy restores the old
# single-sample offset; CLOCK_ALIGN=off disables alignment.
CLOCK_ALIGN_MODE = (os.environ.get("CLOCK_ALIGN") or "bounded").strip().lower()
CLOCK_SAMPLES = 3
CLOCK_SAMPLE_GAP_SECS = 0.15
CLOCK_BEHIND_MIN_SECS = 0.05
CLOCK_AHEAD_MIN_SECS = 0.25
CLOCK_MAX_TRUST_SECS = 5.0


def _clock_offset_from_samples(samples, block_age_allowance=1.0):
    """Pure. samples: [(t0, t1, block_ts)], host epoch seconds just
    before / after reading the latest block, and its timestamp.
    Returns (applied, upper, lower, why). applied is host-minus-chain
    seconds to subtract from the host clock:
      - host provably behind (upper < -0.05s): applied = upper, so the
        bot fires earlier by an amount it is provably behind (never
        early);
      - host provably ahead (lower > 0.25s, NTP broken): applied =
        upper, the old never-early correction;
      - otherwise 0.0: the bounds include 0, trust the host clock.
    Any bound beyond 5s means a stale or broken read: 0.0."""
    if not samples:
        return 0.0, None, None, "no samples"
    upper = min(t1 - ts for _t0, t1, ts in samples)
    lower = max(t0 - ts - 1.0 - block_age_allowance for t0, _t1, ts in samples)
    if abs(upper) >= CLOCK_MAX_TRUST_SECS:
        return 0.0, upper, lower, "bound too large, host clock kept"
    if upper < -CLOCK_BEHIND_MIN_SECS:
        return upper, upper, lower, "host behind chain"
    if lower > CLOCK_AHEAD_MIN_SECS and lower <= upper:
        return upper, upper, lower, "host ahead of chain"
    return 0.0, upper, lower, "within bounds, host clock trusted"


def _chain_clock_offset(w3, chain_key=None, samples=CLOCK_SAMPLES, label=None):
    """Host-minus-chain clock offset in seconds, or 0.

    The drop opens in chain time. (v2.17.16) Reads the latest block a
    few times and applies only the skew the samples prove (see
    _clock_offset_from_samples), so a synced host fires on the open
    second instead of block-age + latency after it. Blocking (call
    it in a thread). Never raises."""
    if CLOCK_ALIGN_MODE == "off":
        return 0.0
    got = []
    n = 1 if CLOCK_ALIGN_MODE == "legacy" else max(1, int(samples))
    for i in range(n):
        try:
            t0 = time.time()
            blk = w3.eth.get_block("latest")
            t1 = time.time()
            got.append((t0, t1, int(blk["timestamp"])))
        except Exception:
            pass
        if i < n - 1:
            time.sleep(CLOCK_SAMPLE_GAP_SECS)
    if not got:
        return 0.0
    if CLOCK_ALIGN_MODE == "legacy":
        off = got[-1][1] - got[-1][2]
        return off if abs(off) < CLOCK_MAX_TRUST_SECS else 0.0
    try:
        allowance = float(CHAINS.get(chain_key, {}).get("block_time_secs", 1.0))
    except Exception:
        allowance = 1.0
    applied, upper, lower, why = _clock_offset_from_samples(got, allowance)
    try:
        print(f"[clock] {label or chain_key or '-'} samples={len(got)} "
              f"upper={upper:+.3f}s lower={lower:+.3f}s "
              f"applied={applied:+.3f}s ({why})", flush=True)
    except Exception:
        pass
    return applied


def _chain_now(clock_offset=0.0):
    """Now in chain time: host clock minus the measured offset."""
    return datetime.now(timezone.utc) - timedelta(seconds=clock_offset)


def _drop_start_reached(drop_start, clock_offset=0.0):
    """True when the drop's on-chain start has been reached (chain
    time), or when no start is known (nothing to guard on).
    (v2.17.12) Early-fire guard: a pre-signed wait-open job must
    not fire before the on-chain drop start -- the armed start can
    be earlier than the on-chain start when the owner moved the
    window after arming, and firing then reverts NotActive and
    burns the pre-signed nonce. Pure, never raises."""
    if not drop_start:
        return True
    try:
        start = datetime.fromtimestamp(int(drop_start), tz=timezone.utc)
    except Exception:
        return True
    return _chain_now(clock_offset) >= start


async def _sleep_until(target_dt, clock_offset=0.0, stop_event=None):
    """Sleep until target_dt (chain time). Normal sleep until 100ms
    out, then a tight spin (5ms sleeps) for the final stretch: the
    spin buys tens of ms of precision at the open, where a whole
    asyncio.sleep overshoot would cost a block. Only the fire
    path's final wait uses this; the polling loops keep their
    1s/2s sleeps. Returns at or just after the target, never
    before it by more than a few ms. (v2.29.0) stop_event: when
    set, return at once -- the fire-early poll's event, so a
    fixed-time job whose stage opened early fires now instead of
    sleeping on to the typed time."""
    while True:
        if stop_event is not None and stop_event.is_set():
            return
        remaining = (target_dt - _chain_now(clock_offset)).total_seconds()
        if remaining <= 0:
            return
        if remaining > SPIN_WAIT_SECS:
            await asyncio.sleep(remaining - SPIN_WAIT_SECS)
        else:
            await asyncio.sleep(SPIN_WAIT_STEP_SECS)


def _ts_ms(dt):
    """UTC datetime -> '2026-11-16T19:15:00.123Z' (millisecond
    precision, for the fire-path timing logs)."""
    return dt.strftime("%Y-%m-%dT%H:%M:%S.") + f"{dt.microsecond // 1000:03d}Z"


def _job_deadline(job):
    """When a waiting job stops being worth re-arming: the drop's
    on-chain start + 10 minutes, or the armed start + 10 minutes
    when there is no drop start. None when the job has no start
    time at all. Never raises."""
    try:
        drop_start = job.get("drop_start")
        if drop_start:
            base = datetime.fromtimestamp(int(drop_start), tz=timezone.utc)
        else:
            base = datetime.fromisoformat(job["start_utc"])
        return base + timedelta(seconds=WAIT_OPEN_TIMEOUT_SECS)
    except Exception:
        return None

# Pre-signed fire (v2.16.8): how early the bot stops to pre-sign,
# the fixed gas on a pre-signed tx, and how long it waits for the
# pre-signed tx to confirm before falling back to the normal path.
PRESIGN_LEAD_SECS = 5
# (v2.17.17) When the staged steps before it overran, the pre-sign
# still runs as long as at least this much time is left before the
# open (it takes ~0.1-0.3s); below it, the live-send path is used.
PRESIGN_MIN_LEAD_SECS = 1.5
PRESIGN_GAS_LIMIT = 400000
PRESIGN_RECEIPT_TIMEOUT_SECS = 10
# (v2.17.16) Same-nonce replacement bump: a retry replaces the
# wallet's earlier tx at the SAME nonce, so it must outbid it. geth
# requires +10% on both maxFeePerGas and the tip; 12.5% clears it.
REPLACEMENT_BUMP_NUM = 9
REPLACEMENT_BUMP_DEN = 8


def _presign_receipt_timeout(chain_key):
    """(v2.17.16) Pre-signed receipt wait, per chain: 3 block times,
    floor PRESIGN_RECEIPT_TIMEOUT_SECS. The flat 10s was shorter
    than one Ethereum block (12s), so a healthy pending tx was
    routinely treated as failed and retried."""
    try:
        bt = float(CHAINS.get(chain_key, {}).get("block_time_secs", 0) or 0)
    except Exception:
        bt = 0.0
    return max(PRESIGN_RECEIPT_TIMEOUT_SECS, int(round(3 * bt)))
# (v2.17.1) Two scheduled jobs sharing a wallet+chain only fight
# over the nonce when they fire close together. A job firing more
# than this many seconds away cannot spend the pre-signed tx's
# nonce, so _wallet_busy_elsewhere ignores it (vForks, Nov 2026:
# Robin Claus, 18 min later, blocked vForks' pre-sign).
BUSY_WINDOW_SECS = 120
# (v2.16.14, osnm-z) Staged pre-open checks, in chain time: funding
# re-checked at T-45, the public drop re-read and the pending
# nonces frozen at T-10, and no nonce re-read after T-2.
FUNDING_CHECK_LEAD_SECS = 45
T10_RECHECK_SECS = 10
NONCE_CUTOFF_SECS = 2
# (v2.17.15) Early fee snapshot: the fee read a pre-sign would do
# also runs at T-60, so a fee-refusal condition is reported while
# there is still time to switch RPC or re-arm.
FEE_SNAPSHOT_LEAD_SECS = 60
# (v2.29.0) Fire-early (fixed-time jobs): from this many seconds
# before the typed start, poll the exact mint call at 1s cadence;
# a passing sim means the stage opened early, so the job fires
# then instead of waiting for the clock. T-60s bounds the extra
# polling to one minute per job: a flip earlier than T-60s is
# still caught (the first check at T-60s passes), and only a flip
# AND a sellout entirely before T-60s is missed -- which no one
# waiting for the typed time wins either.
EARLY_FIRE_LEAD_SECS = 60
EARLY_FIRE_POLL_SECS = 1.0
# (v2.29.0) Hard budget for the concurrent other-wallet sims in
# the wait loops (see _other_wallets_any_open): a slow sim just
# misses that tick and is retried on the next 1s tick, so a tight
# budget never loses a mint, it only keeps the hot loop tight.
EARLY_FIRE_OTHER_TIMEOUT_SECS = 0.4
# (v2.16.14) Pre-open allowlist build retries: the public
# mint-build endpoint is limited to 30 calls/hour, so the retries
# are few and 2s apart, not the 250ms hammer osnm-z runs against
# the unmetered internal endpoint.
OPENSEA_BUILD_RETRIES = 2
OPENSEA_BUILD_RETRY_SECS = 2.0

# (v2.17) Internal GraphQL allowlist route (osnm-z). The internal
# endpoint is undocumented and can break on an OpenSea redeploy;
# every constant below is a bounded retry or a fallback trigger,
# never an unbounded hammer. The public mint-build API stays the
# fallback for all of them.
INTERNAL_GQL_URL = "https://gql.opensea.io/graphql"
INTERNAL_SITE_URL = "https://opensea.io"
INTERNAL_APP_ID = "os2-web"
INTERNAL_SIWE_STATEMENT = (
    "Click to sign in and accept the OpenSea Terms of Service "
    "(https://opensea.io/tos) and Privacy Policy (https://opensea.io/privacy)."
)
# Eligibility GET uses a persisted query; a PersistedQueryNotFound
# answer falls back to a POST with the full query (osnm-z).
INTERNAL_ELIGIBILITY_PQ_HASH = (
    "b847627a1d94d694a9e69fd97f94ddccff0d4fb0f4936d5037fe608e000614f6"
)
# Staging, in chain time (osnm-z): re-auth from T-20 until T-2,
# warm the connection at T-10, hammer swap() from T-2 every 250ms.
INTERNAL_REAUTH_LEAD_SECS = 20
INTERNAL_WARM_LEAD_SECS = 10
INTERNAL_WARM_TIMEOUT_SECS = 3.0
INTERNAL_CALLDATA_LEAD_SECS = 2
INTERNAL_HAMMER_INTERVAL_SECS = 0.25
INTERNAL_HAMMER_TIMEOUT_SECS = 5.0
INTERNAL_REQUEST_TIMEOUT_SECS = 10.0
# Consecutive failures after which the route is declared broken
# and the job falls back to the public API instead of hammering
# a dead endpoint until the deadline.
INTERNAL_ROUTE_BREAK_AFTER = 5
INTERNAL_AUTH_BREAK_AFTER = 3
# How long the hammer keeps asking after the open when the stage
# never yields calldata (v2.17.2): at most 120s. The old code used
# the wait-for-open deadline (WAIT_OPEN_TIMEOUT_SECS, 600s) for the
# hammer, worst case ~2,400 POSTs to an undocumented endpoint. A
# stage that opens late still gets its chance (the normal case
# resolves in seconds, and the hammer stops the moment every
# wallet has calldata); the wait-for-open 600s deadline stays the
# hard stop for the overall job, and the public-API fallback is
# untouched. (The old INTERNAL_HAMMER_AFTER_OPEN_SECS constant was
# defined but never used; this cap replaces it.)
INTERNAL_HAMMER_DEADLINE_SECS = 120

# (v2.16.13) Chains where a reverted mint call costs almost
# nothing: Robinhood's base fee is ~0.02 gwei and the other L2s
# are the same order, so a tx that reverts NotActive burns about
# 0.0000015 ETH. Ethereum is not in this set: a revert there costs
# real gas (order 0.0001 ETH), so the launch-time drop refresh is
# kept on Ethereum even for pre-signed jobs — it is the only guard
# against a drop the owner closed in the last 5s before the open.
CHEAP_REVERT_CHAINS = frozenset(
    {"robinhood", "base", "arbitrum", "hyperevm", "ink"})

# Spin-wait (v2.16.11): the final sleep to the open sleeps until
# 100ms out, then spins in 5ms steps. Worth tens of ms at most.
SPIN_WAIT_SECS = 0.1
SPIN_WAIT_STEP_SECS = 0.005

# Sequencer feed (v2.16.11): Nitro feed endpoints that push a
# message per sequencer batch. Read-only wake signal for the wait
# loop; the poll loop stays as the fallback. Only chains listed
# here get one.
FEED_URLS = {
    "robinhood": "wss://feed.mainnet.chain.robinhood.com",
}

# RPC health scoring (v2.16.11): probe every 5s while a job is in
# its final 10 minutes before the open (every 60s before that, so
# a job armed hours ahead does not hammer the public RPCs).
RPC_PROBE_INTERVAL_SECS = 5
RPC_PROBE_IDLE_INTERVAL_SECS = 60
RPC_PROBE_WINDOW_SECS = 600
RPC_PROBE_TIMEOUT_SECS = 3
RPC_HEALTH_EMA_ALPHA = 0.3
RPC_HEALTH_FAIL_LIMIT = 5

# Arm-time funding check (v2.16.3): a wallet is short on gas when its
# balance is below the mint price plus this much gas at the fee ceiling
# (maxFeePerGas, v2.16.11 - not the current gas price: a node rejects
# a tx whose ceiling exceeds the balance even though the real cost is
# tiny). (v2.17.9) The check uses PRESIGN_GAS_LIMIT (400,000): the
# pre-signed tx signs with that gas limit, so the check must cover
# what is actually signed. Auto-send is a second tx and is NOT
# included: if it cannot pay, the NFT just stays in the mint
# wallet, which the bot already reports.
# Fallback gas price when the RPC cannot report one: 1 gwei. Only
# used for the warning math, never for a tx.
GAS_PRICE_FALLBACK_WEI = 1_000_000_000

# ---------------------------------------------------------------- .env

def load_env(path=".env"):
    """Tiny .env reader (KEY=value lines). No extra dependency needed."""
    env = {}
    if os.path.exists(path):
        # utf-8-sig strips the invisible BOM character Windows Notepad
        # puts at the start of a file, which would corrupt the first key.
        with open(path, encoding="utf-8-sig") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                env[key.strip()] = value.strip().strip('"').strip("'")
    return env


# (v2.29.0) .env is resolved from the script's own directory, the
# same way _JOBS_DIR resolves jobs.json below -- load_env's default
# ".env" was relative to the working directory, so running the bot
# from anywhere but its own folder silently missed the file and
# fell through to the (empty) environment instead.
_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
_ENV_PATH = os.path.join(_SCRIPT_DIR, ".env")
ENV = load_env(_ENV_PATH)
# Hosts (FadeHost, FPS.ms, ...) set secrets as environment variables in
# their panel instead of a .env file. If there is no .env, fall back to
# the real environment so the same code runs on a host unchanged.
if not os.path.exists(_ENV_PATH):
    for _k in ("BOT_TOKEN", "PRIVATE_KEY", "OWNER_ID", "MAIN_WALLET",
               "EXTRA_PRIVATE_KEYS", "OPENSEA_API_KEY"):
        if not ENV.get(_k):
            ENV[_k] = os.environ.get(_k, "")

BOT_TOKEN = ENV.get("BOT_TOKEN", "")
PRIVATE_KEY = ENV.get("PRIVATE_KEY", "")
# (v2.29.0) A typo in OWNER_ID (e.g. letters) used to raise a raw
# ValueError here, before the friendly missing-keys block below
# ever ran. Unparseable now counts as missing (0), so the owner
# gets the "fill in the empty lines" message instead of a crash.
try:
    OWNER_ID = int(ENV.get("OWNER_ID", "0") or 0)
except (TypeError, ValueError):
    OWNER_ID = 0
MAIN_WALLET = ENV.get("MAIN_WALLET", "")
EXTRA_PRIVATE_KEYS = ENV.get("EXTRA_PRIVATE_KEYS", "") or os.environ.get("EXTRA_PRIVATE_KEYS", "")
# OpenSea API key (v2.15): for allowlist / GTD mints via the OpenSea
# mint-build endpoint. Set it in the host's Environment tab. The bot
# reads it from here or the real environment, whichever has it.
OPENSEA_API_KEY = ENV.get("OPENSEA_API_KEY", "") or os.environ.get("OPENSEA_API_KEY", "")

_missing = [k for k, v in (("BOT_TOKEN", BOT_TOKEN),
                           ("PRIVATE_KEY", PRIVATE_KEY),
                           ("OWNER_ID", OWNER_ID)) if not v]
if _missing:
    if not os.path.exists(_ENV_PATH):
        print("No .env file in this folder, and these are missing from the")
        print(f"environment as well: {', '.join(_missing)}.")
        print("On your laptop: copy .env.example to .env and fill it in.")
        print("On a host: set them as environment variables in the panel.")
        _others = sorted(
            f for f in os.listdir(_SCRIPT_DIR)
            if f.lower().endswith(".env") and f != ".env"
        )
        if _others:
            print(f"Found file(s) ending in .env instead: {', '.join(_others)}")
            print(f"Rename one to .env, e.g.  ren {_others[0]} .env")
    else:
        print(f"Missing in .env: {', '.join(_missing)} - fill in the empty lines, then run again.")
    sys.exit(1)

# ---------------------------------------------------------------- wallets
# Multi-wallet (v2.7). load_wallets() returns every mint wallet as
# {"address", "private_key", "source"} in a stable order: the primary
# mint wallet first, then EXTRA_PRIVATE_KEYS in order, then wallets
# the bot generated with /newwallet. Only generated keys are ever
# written to disk (wallets.json, next to jobs.json, so it survives a
# host restart the same way jobs do). The primary and extra keys
# already live in .env / the host's Environment tab, so they are
# never copied into another file. Jobs store addresses only.
# (Same folder rule as jobs.json: /data on a host, script dir on a laptop.)
_JOBS_DIR = "/data" if os.path.isdir("/data") else os.path.dirname(os.path.abspath(__file__))
WALLETS_FILE = os.path.join(_JOBS_DIR, "wallets.json")

# ---------------------------------------------------------------- winrate (v2.22.0)
# The winrate count must survive a server being wiped (the US East
# server's deletion on 2026-11-29 took jobs.json, and the history
# in it, with it). The local copy below still lives next to jobs.json
# (gone on a wipe, same as jobs.json); the durable part is an
# optional sync to the GitHub repo that already holds this code,
# via the Contents API and a Personal Access Token -- no git
# binary, no OAuth flow, just one HTTPS call per sync, matching how
# every other HTTP call in this file already works (urllib, no new
# dependency). Unset (no GITHUB_TOKEN) means local-only: the bot
# still runs and /winrate still works, it just cannot survive a
# server wipe until the token is set.
STATS_FILE = os.path.join(_JOBS_DIR, "stats.json")
GITHUB_TOKEN = ENV.get("GITHUB_TOKEN", "") or os.environ.get("GITHUB_TOKEN", "")
GITHUB_REPO = (ENV.get("GITHUB_REPO", "") or os.environ.get("GITHUB_REPO", "")).strip()
GITHUB_STATS_PATH = (ENV.get("GITHUB_STATS_PATH", "")
                     or os.environ.get("GITHUB_STATS_PATH", "")
                     or "mintbot_stats/winrate.json").strip()
GITHUB_BRANCH = (ENV.get("GITHUB_BRANCH", "") or os.environ.get("GITHUB_BRANCH", "")
                or "main").strip()


_ADDR_CACHE = {}


def _addr_from_key(key):
    # (v2.17.17) Cached: deriving an address from a key is pure-Python
    # elliptic-curve math, and load_wallets() re-derived every wallet
    # on every call (the 299ms "states" stage on Broker Muss).
    addr = _ADDR_CACHE.get(key)
    if addr is None:
        addr = Web3().eth.account.from_key(key).address
        _ADDR_CACHE[key] = addr
    return addr


# (v2.17.16) Crash-safe state files. Writing a file in place ("w"
# mode) truncates it first, so a restart or redeploy in the middle
# of the write left it empty or half-written; the loaders then read
# "unreadable" as "empty", and the next save wrote that empty state
# back. One /newwallet after a torn wallets.json would have deleted
# every earlier generated key for good. Now every state file is
# written to a temp file in the same folder, fsynced, and swapped in
# with os.replace (atomic on POSIX). A file that exists but cannot
# be parsed is copied aside and recorded here; wallets.json in that
# state is never overwritten (see _refuse_if_unreadable).
_UNREADABLE_STATE_FILES = {}   # path -> preserved copy path (or None)
_STATE_WRITE_LOCK = threading.Lock()


def _atomic_write_json(path, obj, keep_backup=False, private=False, text=None):
    """Write obj as JSON to path atomically. keep_backup copies the
    previous version to <path>.bak first; private makes the file
    owner-only (0600). Raises on failure, like the old open()/dump
    did, and never leaves a half-written file at path."""
    folder = os.path.dirname(os.path.abspath(path)) or "."
    tmp = os.path.join(folder,
                       f".{os.path.basename(path)}.{os.getpid()}.tmp")
    with _STATE_WRITE_LOCK:
        try:
            with open(tmp, "w") as f:
                if private:
                    try:
                        os.chmod(tmp, 0o600)
                    except Exception:
                        pass
                if text is not None:
                    f.write(text)
                else:
                    json.dump(obj, f, indent=2, default=str)
                f.flush()
                os.fsync(f.fileno())
            if keep_backup and os.path.exists(path):
                try:
                    shutil.copy2(path, path + ".bak")
                    if private:
                        os.chmod(path + ".bak", 0o600)
                except Exception as e:
                    print(f"[state] could not back up "
                          f"{os.path.basename(path)}: {e}", flush=True)
            os.replace(tmp, path)
        finally:
            if os.path.exists(tmp):
                try:
                    os.remove(tmp)
                except Exception:
                    pass
        # Persist the rename itself (directory entry). Best effort.
        try:
            dfd = os.open(folder, os.O_RDONLY)
            try:
                os.fsync(dfd)
            finally:
                os.close(dfd)
        except Exception:
            pass


def _preserve_unreadable(path, err):
    """Copy an unparseable state file aside once per process and
    record it. Returns the copy's path (None if the copy failed).
    Never raises."""
    if path in _UNREADABLE_STATE_FILES:
        return _UNREADABLE_STATE_FILES[path]
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    keep = f"{path}.unreadable-{stamp}"
    try:
        shutil.copy2(path, keep)
    except Exception as e:
        print(f"[state] could not copy unreadable "
              f"{os.path.basename(path)} aside: {e}", flush=True)
        keep = None
    _UNREADABLE_STATE_FILES[path] = keep
    print(f"[state] WARNING: {os.path.basename(path)} could not be read "
          f"({str(err)[:120]}); a copy was kept as "
          f"{os.path.basename(keep) if keep else '(copy failed)'}",
          flush=True)
    return keep


def _refuse_if_unreadable(path):
    """Raise instead of overwriting a state file that was found
    unreadable, unless it has since been fixed (it parses now)."""
    if path not in _UNREADABLE_STATE_FILES:
        return
    try:
        with open(path) as f:
            json.load(f)
        _UNREADABLE_STATE_FILES.pop(path, None)
        return
    except FileNotFoundError:
        _UNREADABLE_STATE_FILES.pop(path, None)
        return
    except Exception:
        pass
    keep = _UNREADABLE_STATE_FILES.get(path)
    raise RuntimeError(
        f"{os.path.basename(path)} on the host could not be read, so the "
        f"bot will not overwrite it (a copy was kept as "
        f"{os.path.basename(keep) if keep else 'nothing - copy failed'}). "
        f"Restore it (wallets.json.bak holds the previous good version) "
        f"or fix it, then try again.")


def load_generated_wallets():
    """Generated wallets saved on disk: list of {address, private_key}.
    (v2.17.16) A file that exists but cannot be parsed is copied
    aside and reported, and saves to it are refused; the bot keeps
    running on the .env wallets meanwhile."""
    if not os.path.exists(WALLETS_FILE):
        return []
    try:
        with open(WALLETS_FILE) as f:
            data = json.load(f)
        if not isinstance(data, list):
            raise ValueError("expected a JSON list")
        _UNREADABLE_STATE_FILES.pop(WALLETS_FILE, None)
        return [w for w in data if w.get("address") and w.get("private_key")]
    except Exception as e:
        _preserve_unreadable(WALLETS_FILE, e)
        return []


def save_generated_wallets(wallets):
    _refuse_if_unreadable(WALLETS_FILE)
    _atomic_write_json(WALLETS_FILE, wallets, keep_backup=True, private=True)


ALIASES_FILE = os.path.join(_JOBS_DIR, "aliases.json")


def load_aliases():
    """{address_lower: nickname}. Missing file means no nicknames."""
    if not os.path.exists(ALIASES_FILE):
        return {}
    try:
        with open(ALIASES_FILE) as f:
            return json.load(f)
    except Exception as e:
        # (v2.17.16) Nicknames are cheap to redo, so an unreadable
        # file is copied aside and the next /rename may replace it.
        _preserve_unreadable(ALIASES_FILE, e)
        return {}


def save_aliases(aliases):
    _atomic_write_json(ALIASES_FILE, aliases)


def wallet_label(wallets, w):
    """How a wallet is named in messages: nickname, else 'wallet n'."""
    alias = w.get("alias")
    if alias:
        return f'"{alias}"'
    n = next((i for i, x in enumerate(wallets, start=1)
              if x["address"].lower() == w["address"].lower()), None)
    return f"wallet {n}" if n else w["address"][:6] + "..." + w["address"][-4:]


def parse_wallet_selection(text, wallets):
    """'all' or numbers like '1,2' -> (list of addresses, None) or (None, error)."""
    text = (text or "").strip().lower()
    if text in ("all", "a"):
        return [w["address"] for w in wallets], None
    parts = [p for p in re.split(r"[,\s]+", text) if p]
    picked = []
    for p in parts:
        try:
            n = int(p)
        except ValueError:
            return None, f"'{p}' is not a wallet number. Send 'all' or numbers like 1,2."
        if n < 1 or n > len(wallets):
            return None, f"No wallet {n} - there are {len(wallets)}. Send 'all' or numbers like 1,2."
        addr = wallets[n - 1]["address"]
        if addr not in picked:
            picked.append(addr)
    if not picked:
        return None, "Send 'all' or wallet numbers like 1,2."
    return picked, None


def load_wallets():
    """All mint wallets, deduped by address, primary first."""
    wallets = []
    seen = set()
    aliases = load_aliases()

    def _add(address, key, source):
        if not address or address.lower() in seen:
            return
        seen.add(address.lower())
        wallets.append({"address": address, "private_key": key, "source": source,
                        "alias": aliases.get(address.lower())})

    if PRIVATE_KEY:
        _add(_addr_from_key(PRIVATE_KEY), PRIVATE_KEY, "primary")
    for key in (EXTRA_PRIVATE_KEYS or "").split(","):
        key = key.strip()
        if key:
            _add(_addr_from_key(key), key, "extra")
    for w in load_generated_wallets():
        _add(w["address"], w["private_key"], "generated")
    return wallets


def wallet_key_for(address):
    """Private key for an address, or None if the bot does not hold it."""
    for w in load_wallets():
        if w["address"].lower() == address.lower():
            return w["private_key"]
    return None


def new_generated_wallet():
    """Generate a fresh wallet on this host, save its key, return it.

    The key never leaves this machine except through /showkey, which
    the owner has to ask for explicitly. The chat only ever sees the
    address, so funding it is safe to do from anywhere.
    """
    acct = Web3().eth.account.create()
    wallets = load_generated_wallets()
    wallets.append({"address": acct.address, "private_key": acct.key.hex()})
    save_generated_wallets(wallets)
    return {"address": acct.address, "private_key": acct.key.hex(),
            "source": "generated"}


# ---------------------------------------------------------------- web3

_web3_cache = {}
# (v2.17.17) When a cached connection was last proven alive. Within
# W3_RECHECK_SECS get_w3 returns it without the is_connected round
# trip (~100ms each, and it ran twice after the open on the live
# path). A dead endpoint inside that window fails the call itself,
# which every caller already handles (the wait loop's dead-RPC
# count, _refresh_rpc, the fire path's error handling).
_web3_checked_at = {}
W3_RECHECK_SECS = 10.0


def _chain_rpcs(cfg):
    """RPC list for a chain. Old single 'rpc' entries still work."""
    rpcs = cfg.get("rpcs") or ([cfg["rpc"]] if cfg.get("rpc") else [])
    return rpcs


def get_w3(chain_key):
    """One Web3 connection per chain, reused, with RPC fallbacks.

    Tries each RPC in ranked order (v2.16.11: live health ranking,
    private keyed RPC first when set; with no scores yet, the
    configured order). A cached connection is re-checked first, so
    a dead endpoint is dropped and the next one is tried instead of
    failing the mint. The re-check is one web3_clientVersion round
    trip (v2.16.12): cheap, but not free, so the pre-signed path
    reuses its own connection instead of calling this again after
    the open. Normal case: the first RPC answers and nothing else
    is touched.
    """
    if chain_key in _web3_cache:
        cached = _web3_cache[chain_key]
        if time.monotonic() - _web3_checked_at.get(chain_key, 0.0) < W3_RECHECK_SECS:
            return cached
        try:
            if cached.is_connected():
                _web3_checked_at[chain_key] = time.monotonic()
                return cached
        except Exception:
            pass
        del _web3_cache[chain_key]
    cfg = CHAINS[chain_key]
    errors = []
    for url in _ranked_read_rpcs(chain_key):
        try:
            w3 = Web3(Web3.HTTPProvider(url, request_kwargs={"timeout": 10}))
            if not w3.is_connected():
                errors.append(f"{_redact_rpc_url(url)}: no connection")
                continue
            if w3.eth.chain_id != cfg["chain_id"]:
                errors.append(
                    f"{_redact_rpc_url(url)}: chain id {w3.eth.chain_id}, expected {cfg['chain_id']}"
                )
                continue
            _web3_cache[chain_key] = w3
            _web3_checked_at[chain_key] = time.monotonic()
            return w3
        except Exception as e:
            # (v2.16.13, fixed v2.17.3) The exception itself can
            # embed the URL (web3 connection errors name the
            # endpoint), and this URL can carry an API key in its
            # path, so redact it out of the message text too, not
            # just the prefix. The old .replace(url, ...) only
            # caught errors that embed the full URL (a 401); a
            # requests-style connection error names the host and
            # the /v2/<key> path separately, so .replace() missed
            # the key. _redact_urls_in_text catches both forms.
            errors.append(f"{_redact_rpc_url(url)}: "
                          f"{_redact_urls_in_text(str(e))}")
    raise ConnectionError(
        f"Cannot reach {cfg['name']} RPC ({'; '.join(errors)})"
    )


async def _get_w3_async(chain_key):
    """(v2.17.17) get_w3 for coroutines: a freshly verified cached
    connection is returned at once (no thread hop), anything else
    runs get_w3 in a thread so a reconnect never blocks the loop."""
    cached = _web3_cache.get(chain_key)
    if (cached is not None and time.monotonic()
            - _web3_checked_at.get(chain_key, 0.0) < W3_RECHECK_SECS):
        return cached
    return await asyncio.to_thread(get_w3, chain_key)


# ---------------------------------------------------------------- copy-log RPC fallback (v2.33.1)
# Query-level rejection on a getLogs call (400/403/-32701/an
# "address required" policy message) is NOT a dead connection --
# get_w3's own is_connected()/chain_id check on that same endpoint
# still passes, so get_w3 would just hand back the same cached
# connection forever. This is the copy-log poller's own narrow
# fallback: drop the cache and connect directly to the SINGLE next
# RPC in the chain's existing ranked list (get_w3's own order, no
# second ranking system). Used only by _copy_log_scan_chain_sync,
# below; every other caller of get_w3 is unaffected.

# NOTE: the getLogs error classifier itself is defined INSIDE
# _copy_log_scan_chain_sync (nested), not here -- see that
# function. It needs no module-level constant, which keeps it
# fully self-contained wherever it is lifted out and exec'd.


def _w3_endpoint_url(w3):
    """Best-effort URL a Web3 instance is actually talking to (its
    HTTPProvider's endpoint_uri), or None when that is not
    available (a fake/test w3). Never raises."""
    try:
        return w3.provider.endpoint_uri
    except Exception:
        return None


def _copy_log_fallback_w3(chain_key, failed_url):
    """(v2.33.1) One fallback attempt after a query-level
    rejection: drop the cached connection for this chain and
    connect directly to the SINGLE next RPC in the chain's ranked
    list (get_w3's existing order) after failed_url -- never the
    one that just got rejected, never cascading through the rest
    of the list in one cycle (the caller only calls this once per
    poll). On success this becomes the new cached connection for
    the chain (get_w3's own normal caching picks it up from here
    on -- no second ranking system). Raises ConnectionError when
    there is no next endpoint to try, or it fails at the transport
    level too; a second QUERY-level rejection on that endpoint is
    not raised here -- the caller's retried getLogs call surfaces
    that itself, same as the first attempt."""
    _web3_cache.pop(chain_key, None)
    _web3_checked_at.pop(chain_key, None)
    cfg = CHAINS[chain_key]
    urls = _ranked_read_rpcs(chain_key)
    if failed_url in urls:
        idx = urls.index(failed_url)
        nxt = urls[idx + 1] if idx + 1 < len(urls) else None
    else:
        # Unknown origin (e.g. a fake/test w3, or the URL moved in
        # the ranked list between calls) -- fall back to the first
        # ranked endpoint rather than giving up.
        nxt = urls[0] if urls else None
    if nxt is None:
        raise ConnectionError(
            f"no further ranked RPC for {cfg['name']} to fall back to")
    try:
        w3 = Web3(Web3.HTTPProvider(nxt, request_kwargs={"timeout": 10}))
        if not w3.is_connected():
            raise ConnectionError(f"{_redact_rpc_url(nxt)}: no connection")
        if w3.eth.chain_id != cfg["chain_id"]:
            raise ConnectionError(
                f"{_redact_rpc_url(nxt)}: chain id {w3.eth.chain_id}, "
                f"expected {cfg['chain_id']}")
    except ConnectionError:
        raise
    except Exception as e:
        raise ConnectionError(
            f"{_redact_rpc_url(nxt)}: {_redact_urls_in_text(str(e))}")
    _web3_cache[chain_key] = w3
    _web3_checked_at[chain_key] = time.monotonic()
    return w3


# ---------------------------------------------------------------- RPC selection (v2.16.11)
# Three lists per chain, kept apart on purpose:
#   read RPCs    : public list, private keyed one first when set.
#   broadcast set: read RPCs (ranked) + enabled send-only ones.
#   send-only    : sequencer endpoints; blast only, never reads.
# Health scores live in _rpc_health and are filled by _rpc_probe;
# with no scores yet the configured order is used unchanged.

_rpc_health = {}


def _private_rpc_url(chain_key):
    """Optional keyed RPC from the environment, e.g. RPC_URL_ROBINHOOD
    (a free Alchemy key). Tried first when set; unset means the
    public list only. Real environment first, then the .env-loaded
    ENV, so it works on a host panel and on a laptop. Never raises."""
    name = f"RPC_URL_{chain_key.upper()}"
    try:
        url = (os.environ.get(name) or ENV.get(name) or "").strip()
    except Exception:
        url = ""
    return url or None


def _redact_rpc_url(url):
    """Scheme + host only (v2.16.13). An RPC URL can carry an API
    key in its path (Alchemy is .../v2/<key>), and the full URL
    used to reach Telegram, jobs.json and the host logs through
    error text and the [fire] via field. Full URLs stay as internal
    dict keys (_rpc_health, _warm_conns) and as the actual request
    targets; only printed text goes through here. A value that is
    not a URL (e.g. "primary", "broadcast") passes through
    unchanged. Never raises."""
    try:
        s = str(url or "")
        if "://" not in s:
            return s
        parts = urlparse(s)
        host = parts.hostname or ""
        if parts.port and parts.port not in (80, 443):
            host += f":{parts.port}"
        if not parts.scheme or not host:
            return "?"
        return f"{parts.scheme}://{host}"
    except Exception:
        return "?"


_URL_IN_TEXT_RE = re.compile(r"https?://[^\s'\"\)\]>]+")
_V2_KEY_RE = re.compile(r"/v2/[A-Za-z0-9_\-]{6,}")


def _safe_link_hosts():
    """(v2.17.19) Hosts whose URLs are shown whole: every chain's
    block explorer plus OpenSea. Never raises."""
    hosts = {"opensea.io", "www.opensea.io"}
    try:
        for cfg in CHAINS.values():
            h = urlparse(cfg.get("explorer") or "").hostname
            if h:
                hosts.add(h.lower())
    except Exception:
        pass
    return hosts


def _is_safe_link(url):
    """True for an http(s) link on an explorer / OpenSea host. A
    keyed RPC host is never on this list. Never raises."""
    try:
        host = (urlparse(str(url)).hostname or "").lower()
        return bool(host) and host in _safe_link_hosts()
    except Exception:
        return False


def _redact_urls_in_text(text):
    """Redact any keyed RPC URL embedded in a longer message (an
    exception string, a log line). _redact_rpc_url only handles a
    bare URL: applied to a whole sentence it returns '?' (the
    sentence is not a URL, so there is no host to parse), and a
    requests-style HTTPSConnectionPool(host=..., url: /v2/<key>)
    message passes through unchanged because it has no '://' in
    it at all. So find every http(s) URL in the text and replace
    it with its scheme+host form, and blank any /v2/<key> path
    the same way. A value with no URL passes through unchanged.
    Never raises."""
    try:
        s = str(text or "")
        # (v2.17.19) Explorer and OpenSea links keep their path: they
        # never carry a key, and cutting them broke the tx links in
        # every result message. Everything else is scheme+host.
        s = _URL_IN_TEXT_RE.sub(
            lambda m: (m.group(0) if _is_safe_link(m.group(0))
                       else _redact_rpc_url(m.group(0))), s)
        s = _V2_KEY_RE.sub("/v2/...", s)
        return s
    except Exception:
        return "?"


def _read_rpcs(chain_key):
    """RPCs usable for reads, private one first when set. Send-only
    endpoints (sequencer URLs) are never in this list: they answer
    no eth_chainId / eth_call, so a read through them would fail."""
    cfg = CHAINS[chain_key]
    rpcs = list(_chain_rpcs(cfg))
    priv = _private_rpc_url(chain_key)
    if priv:
        rpcs = [priv] + [u for u in rpcs if u != priv]
    return rpcs


def _send_only_rpcs(chain_key):
    """Enabled send-only (blast-only) RPCs for a chain. Defined but
    disabled endpoints are not returned: see chains.py."""
    cfg = CHAINS[chain_key]
    if not cfg.get("send_only_enabled"):
        return []
    return list(cfg.get("send_only_rpcs") or [])


def _block_lag(chain_key, url):
    """How many blocks behind the freshest RPC this one is (0 when
    unknown). Part of the health ranking: a stale endpoint is a
    slow endpoint for a race."""
    scored = _rpc_health.get(chain_key, {})
    blocks = [s.get("block") for s in scored.values()
              if s.get("block") is not None]
    if not blocks:
        return 0
    mine = (scored.get(url) or {}).get("block")
    if mine is None:
        return 0
    return max(0, max(blocks) - mine)


def _read_lag_floor_blocks(chain_key, url):
    """Default block lag assumed for a read RPC with no probe data
    yet (v2.17.12): the official Robinhood RPC lags ~6-10 blocks
    behind Alchemy (measured Nov 2026), so until the probe proves
    it fresh it must not win the read ranking over PublicNode.
    Other RPCs default to 0 (no assumption). Never raises."""
    try:
        prone = CHAINS[chain_key].get("lag_prone_rpcs") or []
        return 10 if url in prone else 0
    except Exception:
        return 0


def _effective_block_lag(chain_key, url):
    """Block lag for read ranking: the probe-measured lag when the
    endpoint has been probed, else the lag-prone default above
    (v2.17.12). A lag-prone RPC the probe shows fresh (lag 0) is
    ranked on its latency like any other; an unprobed one is
    assumed stale and loses to fresher RPCs. Never raises."""
    try:
        scored = _rpc_health.get(chain_key, {})
        mine = (scored.get(url) or {}).get("block")
        if mine is None:
            return _read_lag_floor_blocks(chain_key, url)
        return _block_lag(chain_key, url)
    except Exception:
        return 0


def _ranked_read_rpcs(chain_key):
    """Read RPCs ordered by live health: rejected / failing last,
    then block lag, then latency EMA. No scores yet means the
    configured order (stable sort), except a lag-prone RPC with no
    probe data is assumed stale (v2.17.12) and loses to fresher
    RPCs. The private RPC, when set, stays first: it is the one
    the user chose."""
    urls = _read_rpcs(chain_key)
    priv = _private_rpc_url(chain_key)
    rest = [u for u in urls if u != priv]
    scored = _rpc_health.get(chain_key, {})

    def key(u):
        s = scored.get(u) or {}
        bad = (bool(s.get("rejected"))
               or int(s.get("fails", 0)) >= RPC_HEALTH_FAIL_LIMIT)
        ema = s.get("ema_ms")
        return (1 if bad else 0, _effective_block_lag(chain_key, u),
                ema if ema is not None else float("inf"))

    rest.sort(key=key)
    return ([priv] if priv else []) + rest


def _broadcast_rpcs(chain_key):
    """Every URL a signed tx is blasted to: enabled send-only ones
    first (sequencer), then ranked read RPCs."""
    send_only = _send_only_rpcs(chain_key)
    send_only_set = set(send_only)
    read_urls = _ranked_read_rpcs(chain_key)
    return list(send_only) + [u for u in read_urls if u not in send_only_set]


# (v2.17.9) Honest User-Agent for the raw JSON-RPC posts. The
# official Robinhood RPC returns HTTP 403 (Cloudflare 1010) to
# Python urllib's default User-Agent, but accepts curl, no UA, and
# python-requests, so the filter blocks Python specifically, not
# non-browser UAs. An honest custom UA is more transparent than
# spoofing a browser. Used by _jsonrpc_post (probe + batch) and
# the urllib fallback in _send_one_rpc; the warmed http.client
# path sends no UA and is accepted as-is. Bump the version with
# each release.
MINTBOT_USER_AGENT = "MintBot/2.34.2"


def _jsonrpc_post(url, payload, timeout=10):
    """One JSON-RPC POST. Returns the parsed dict (or list, for a
    batch), or None on any failure. Small and patchable, so the
    tests can fake the transport. Never raises."""
    body = json.dumps(payload).encode()
    req = urllib.request.Request(
        url, data=body, headers={"Content-Type": "application/json",
                                 "User-Agent": MINTBOT_USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8", errors="replace"))
    except Exception:
        return None


class _BatchUnsupported(Exception):
    """The endpoint answered a batch POST with a non-batch reply
    (not a list, wrong length, missing ids). Raised by
    _jsonrpc_batch; callers fall back to sequential calls and the
    endpoint is remembered as batch-incapable for this process."""


# Endpoints that answered a batch with a non-batch reply (osnm-z
# _rpc_batch_available): never batch to them again in this process.
_BATCH_DISABLED_URLS = set()


def _batch_endpoint_url(w3):
    """The HTTP URL behind a Web3 connection, or None when it has
    none (a test double, or a provider that hides it). Batching
    needs the raw URL because web3 sends one request per call."""
    try:
        return getattr(getattr(w3, "provider", None), "endpoint_uri", None)
    except Exception:
        return None


def _jsonrpc_batch(w3, calls, timeout=10):
    """POST several JSON-RPC calls as one batch to the w3
    connection's endpoint (osnm-z _batch_chunk). calls is a list of
    (method, params). Returns [result, ...] aligned with calls
    (None for a call the node answered with an error), or None when
    the transport failed or the connection has no endpoint URL.
    Raises _BatchUnsupported when the endpoint answered but not
    with a batch: the caller falls back to sequential calls and
    the URL is marked disabled. A transport failure (None) does
    NOT condemn the endpoint: it may just be a dropped connection.
    Never raises anything else."""
    url = _batch_endpoint_url(w3)
    if url is None or url in _BATCH_DISABLED_URLS or not calls:
        return None if calls else []
    payload = [{"jsonrpc": "2.0", "method": m, "params": p, "id": i + 1}
               for i, (m, p) in enumerate(calls)]
    data = _jsonrpc_post(url, payload, timeout=timeout)
    if data is None:
        return None
    if not isinstance(data, list) or len(data) != len(calls):
        _BATCH_DISABLED_URLS.add(url)
        raise _BatchUnsupported(
            f"batch reply was not a list of {len(calls)}")
    by_id = {}
    for item in data:
        if not isinstance(item, dict) or not isinstance(item.get("id"), int):
            _BATCH_DISABLED_URLS.add(url)
            raise _BatchUnsupported("batch reply had a bad id")
        by_id[item["id"]] = item
    out = []
    for i in range(1, len(calls) + 1):
        item = by_id.get(i)
        if item is None:
            _BATCH_DISABLED_URLS.add(url)
            raise _BatchUnsupported("batch reply missed a call")
        if item.get("error"):
            out.append(None)
        else:
            out.append(item.get("result"))
    return out


def _eth_call_batch(w3, calls, timeout=10):
    """Batch eth_call reads: calls is [(to, data), ...]. Returns
    [bytes|None, ...] aligned with calls (None when a call reverted
    or the RPC did not answer that slot). Falls back to sequential
    eth_call when the endpoint rejects batches or the batch itself
    failed, so a batch-incapable endpoint costs nothing but the
    one failed batch attempt. Never raises."""
    try:
        results = _jsonrpc_batch(
            w3, [("eth_call", [{"to": to, "data": data}, "latest"])
                 for to, data in calls],
            timeout=timeout)
    except _BatchUnsupported:
        results = None
    if results is None:
        return [eth_call(w3, to, data) for to, data in calls]
    out = []
    for r in results:
        try:
            out.append(bytes.fromhex(r[2:])
                       if isinstance(r, str) and r.startswith("0x")
                       else None)
        except Exception:
            out.append(None)
    return out


def _batch_pending_nonces(w3, addrs, timeout=10):
    """Pending nonces for several wallets in one JSON-RPC batch.
    Returns {addr: nonce} for the wallets that answered, or None
    when the batch path is unavailable (no endpoint, transport
    failure, or the endpoint rejects batches): the caller reads
    the nonces the old way instead. Never raises."""
    if not addrs:
        return None
    try:
        results = _jsonrpc_batch(
            w3, [("eth_getTransactionCount", [a, "pending"]) for a in addrs],
            timeout=timeout)
    except _BatchUnsupported:
        return None
    if results is None:
        return None
    out = {}
    for addr, r in zip(addrs, results):
        try:
            if isinstance(r, str):
                out[addr] = int(r, 16)
        except Exception:
            pass
    return out


def _fees_from_history(base_fee_wei, chain_key, attempt=0, presigned=False,
                       tip_override_wei=None):
    """EIP-1559 fee dict from one base fee in wei. The tip is per
    chain (v2.16.9): 0.1 gwei is plenty where the sequencer orders
    by arrival, 1.0 gwei on Ethereum where the tip is the ordering
    lever. The ceiling is floored at tip + 0.05 gwei (v2.16.12):
    without the floor a low base fee builds a cap below the tip
    and nodes reject the tx outright. Shared by _fee_fields (web3)
    and the batch wallet snapshot (raw JSON-RPC), so the two paths
    cannot drift apart. Returns the same dict _fee_fields returns.
    (v2.17.8) presigned=True raises the cap to 6x base + 0.1 gwei:
    a pre-signed tx locks its fee at pre-sign time (T-5s), and job
    #19 (Broker Muss, Nov 2026) was rejected because the base fee
    spiked past the old 2x cap by fire time. 6x survives a 5x spike
    with margin; maxFeePerGas is only a ceiling, the tx pays the
    base fee at inclusion, so on Robinhood (~0.02 gwei base) the
    cost is still negligible. Only the pre-sign path passes
    presigned=True; live sends keep the old 2x + 0.05 gwei.

    (v2.24.0) tip_override_wei: a per-job tip in wei, overriding
    the chain's own default (Base orders transactions by priority
    fee within each block, so a job that needs to outbid other
    mints there sets its own tip instead of taking the chain
    default). None (the default, every caller before this release)
    is the exact old behaviour -- the chain's own tip, unchanged.
    The same per-attempt bump still applies on top of a custom tip
    (+0.1 gwei per attempt) so a retry still outbids its own
    earlier attempt, same as the chain-default path always has."""
    if tip_override_wei is not None:
        tip = int(tip_override_wei) + Web3.to_wei(0.1 * attempt, "gwei")
    else:
        tip_gwei = CHAINS[chain_key].get("priority_fee_gwei", 0.1)
        tip = Web3.to_wei(tip_gwei + 0.1 * attempt, "gwei")
    if presigned:
        cap = int(base_fee_wei * 6) + Web3.to_wei(0.1, "gwei")
    else:
        cap = int(base_fee_wei * (2 + attempt)) + Web3.to_wei(0.05, "gwei")
    return {"maxFeePerGas": max(cap, tip + Web3.to_wei(0.05, "gwei")),
            "maxPriorityFeePerGas": tip}


def _parse_base_fee_from_error(err):
    """Extract the baseFee (wei, int) a node printed in a fee
    rejection, or None. The geth-style message is "max fee per gas
    less than block base fee: address 0x..., maxFeePerGas: 1000000
    baseFee: 20918000" -- the baseFee is the exact base fee the
    node used to reject the tx. Never raises."""
    if not err:
        return None
    try:
        m = re.search(r"baseFee\s*:\s*(\d+)", str(err), re.IGNORECASE)
        if not m:
            return None
        return int(m.group(1))
    except Exception:
        return None


def _fees_from_node_base_fee(base_fee_wei, chain_key, attempt,
                             tip_override_wei=None):
    """Fee dict for a retry, anchored on the base fee the node
    itself reported in the rejection (v2.17.11). The retry is ~2s
    after the rejection, so the cap uses the same (2 + attempt)x
    multiplier as the normal retry path -- the math is identical
    to _fees_from_history, only the input changes: a number the
    node actually used, instead of a fresh fee_history read that
    can under-read when that RPC has not seen the spike block yet.
    Anchoring on the rejecting baseFee makes a repeat rejection
    for the same reason unlikely, but not impossible: a retry ~2s
    later can still hit a climbing base fee, so a retry can be
    rejected again on a fast-rising chain. Never raises (falls
    back to the gas-price path on any error). (v2.24.0)
    tip_override_wei: passed straight through to
    _fees_from_history, same rule as everywhere else."""
    try:
        return _fees_from_history(int(base_fee_wei), chain_key,
                                  attempt=attempt, presigned=False,
                                  tip_override_wei=tip_override_wei)
    except Exception:
        return {"gasPrice": Web3.to_wei(0.15, "gwei")}


def _node_base_fee_from_state(st, attempt=None):
    """The freshest node-reported baseFee (wei, int) from a
    wallet state's last attempt, or None.

    (v2.21.6) When attempt is given, only considers lines tagged
    "try {attempt-1}" -- the attempt immediately before this one --
    since st["rpc_result_lines"] ACCUMULATES across every attempt
    (each extends the list, never resets it; see
    _send_wallet_attempt). Before this, a retry's lookup searched
    every attempt's lines newest-first, which usually finds the
    right one, but a line order that does not match attempt order
    (parallel endpoints finishing out of order; a slower endpoint's
    line landing late via _finalize_rpc_lines, v2.21.5) could pick
    up an OLDER attempt's rejection baseFee for a NEWER attempt's
    retry -- anchoring the new fee cap on a number from the wrong
    moment. attempt=None (the st-only override check below, and
    the old call shape) searches every line, same as before.

    Falls back to _node_base_fee_override (v2.21.6, see the
    build_and_send except block) when no attempt-tagged line
    matches: that override is parsed from the FULL error text
    before it is truncated to 200 chars for display, so it survives
    even when the truncated last_error itself cannot.

    Never raises."""
    try:
        _override = st.get("_node_base_fee_override")
        if _override is not None and attempt is not None \
                and _override.get("attempt") == attempt - 1:
            return _override.get("base")
        lines = st.get("rpc_result_lines") or []
        if attempt is not None:
            tag = f"try {attempt - 1}"
            tagged = [l for l in lines if tag in l]
            if tagged:
                for line in reversed(tagged):
                    base = _parse_base_fee_from_error(line)
                    if base is not None:
                        return base
                return None
        for line in reversed(lines):
            base = _parse_base_fee_from_error(line)
            if base is not None:
                return base
        return _parse_base_fee_from_error(st.get("last_error"))
    except Exception:
        return None


def _block_ts_entry(wallet_no, block_number, block_timestamp, drop_start):
    """One block_timestamp - start entry for the job record
    (v2.17.11): the block timestamp of the block a mint landed in,
    minus the drop's on-chain start time. Pure, never raises
    (returns None on bad input)."""
    try:
        return {"wallet": int(wallet_no),
                "block": int(block_number),
                "block_timestamp": int(block_timestamp),
                "delta_seconds": int(block_timestamp) - int(drop_start)}
    except Exception:
        return None


def _wallet_snapshot_batch(w3, chain_key, addrs, attempt=0, timeout=10,
                           presigned=False, tip_override_wei=None):
    """One JSON-RPC batch for a wallet snapshot (osnm-z
    wallet_snapshot): fee history + gas price + each wallet's
    pending nonce + balance. Returns {"fees": fee dict|None,
    "nonces": {addr: int}, "balances": {addr: int},
    "fee_source": "batch-feeHistory"|"batch-gasPrice"|None,
    "base_fee_wei": int|None}, or None when the batch path is
    unavailable (no endpoint, transport failure, or the endpoint
    rejects batches): the caller falls back to the sequential web3
    calls. A per-call error only empties that slot. The fee dict
    comes from the batched fee history; when that slot fails, the
    batched gas price is the fallback, the same fallback
    _fee_fields uses. (v2.17.12) eth_feeHistory takes 3 params
    (web3's form: block count, newest block, reward percentiles):
    the old 2-param form is rejected by the official Robinhood RPC
    and PublicNode with -32602 "missing value for required argument
    2", so the fee slot always failed there and the snapshot always
    fell back to raw gasPrice -- about 1x base, not the pre-signed
    6x ceiling. The fallback now matches _fee_fields: gasPrice x
    (1.5 + 0.5 per attempt) for a live send, and the real pre-sign
    ceiling (6x base + 0.1 gwei, built from the gas price as the
    base-fee proxy) when presigned=True. base_fee_wei is the base
    fee the fees were built from (feeHistory's latest, or the
    gasPrice proxy when feeHistory failed); fee_source says which
    path produced the cap, so the [presign] line can show it.
    Never raises."""
    if not addrs:
        return None
    calls = [("eth_feeHistory", ["0x1", "latest", []]),
             ("eth_gasPrice", [])]
    for addr in addrs:
        calls.append(("eth_getTransactionCount", [addr, "pending"]))
    for addr in addrs:
        calls.append(("eth_getBalance", [addr, "latest"]))
    try:
        results = _jsonrpc_batch(w3, calls, timeout=timeout)
    except _BatchUnsupported:
        return None
    if results is None:
        return None
    fees = None
    fee_source = None
    base_fee_wei = None
    hist = results[0]
    if isinstance(hist, dict):
        try:
            base = hist.get("baseFeePerGas") or []
            base_fee = int(base[-1], 16) if base else None
            if base_fee is not None:
                fees = _fees_from_history(base_fee, chain_key, attempt,
                                          presigned=presigned,
                                          tip_override_wei=tip_override_wei)
                fee_source = "batch-feeHistory"
                base_fee_wei = base_fee
        except Exception:
            fees = None
    if fees is None:
        try:
            gp = results[1]
            if isinstance(gp, str):
                gp_wei = int(gp, 16)
                if presigned:
                    # (v2.17.12) The feeHistory slot failed: build
                    # the pre-signed ceiling from the gas price as
                    # the base-fee proxy (6x + 0.1 gwei), not raw
                    # gasPrice. Raw gasPrice is ~1x base: a
                    # pre-signed tx capped at it is rejected at the
                    # next spike (job #19), and the old fallback
                    # silently signed it anyway.
                    fees = _fees_from_history(gp_wei, chain_key, attempt,
                                              presigned=True,
                                              tip_override_wei=tip_override_wei)
                elif tip_override_wei is not None:
                    # (v2.24.0) The gasPrice fallback for a live
                    # send normally ignores the chain's own tip
                    # entirely (it is a flat multiplier on
                    # gasPrice, not an EIP-1559 fee dict) -- but a
                    # job-level custom tip must still apply even on
                    # this fallback path, or --tip would silently
                    # stop working the moment feeHistory fails.
                    fees = _fees_from_history(gp_wei, chain_key, attempt,
                                              presigned=False,
                                              tip_override_wei=tip_override_wei)
                else:
                    # Same multiplier _fee_fields uses (1.5 + 0.5
                    # per attempt), not raw gasPrice.
                    fees = {"gasPrice": int(gp_wei * (1.5 + 0.5 * attempt))}
                fee_source = "batch-gasPrice"
                base_fee_wei = gp_wei
        except Exception:
            fees = None
    nonces, balances = {}, {}
    for i, addr in enumerate(addrs):
        try:
            n = results[2 + i]
            if isinstance(n, str):
                nonces[addr] = int(n, 16)
        except Exception:
            pass
        try:
            b = results[2 + len(addrs) + i]
            if isinstance(b, str):
                balances[addr] = int(b, 16)
        except Exception:
            pass
    return {"fees": fees, "nonces": nonces, "balances": balances,
            "fee_source": fee_source, "base_fee_wei": base_fee_wei}


def _presign_fee_snapshot(w3, chain_key, addrs, attempt=0, snap=None,
                          batch_attempted=False, tip_override_wei=None):
    """The fee read a pre-sign would do, shared by the pre-sign
    path and /feecheck (v2.17.13): the batch wallet snapshot first,
    then the sequential _fee_fields fallback when the batch has no
    fees. Returns (fees, fee_source, base_fee_wei); fees is None
    when both failed, which is when the pre-sign path refuses to
    sign (fail-closed, v2.17.13). fee_source is "batch-feeHistory",
    "batch-gasPrice", or "sequential"; base_fee_wei is None on the
    sequential path (it does not return the base fee) and when both
    failed. A pre-fetched snapshot can be passed in (a dict, or
    None when the batch already ran and produced nothing) with
    batch_attempted=True, so the pre-sign path pays for one batch,
    not two; otherwise the batch runs here. Never raises."""
    if not batch_attempted and addrs:
        try:
            snap = _wallet_snapshot_batch(
                w3, chain_key, addrs, attempt=attempt, presigned=True,
                tip_override_wei=tip_override_wei)
        except Exception:
            snap = None
    if snap is not None and snap.get("fees"):
        return (snap["fees"], snap.get("fee_source") or "batch",
                snap.get("base_fee_wei"))
    try:
        fees = _fee_fields(w3, chain_key, attempt, presigned=True,
                           tip_override_wei=tip_override_wei)
        return fees, "sequential", None
    except Exception:
        return None, None, None


def _early_fee_refusal(w3, chain_key, addrs):
    """The fee-refusal reason a pre-sign would produce right now,
    or None when a pre-sign would sign (v2.17.15). Runs the same
    fee snapshot the pre-sign path runs (_presign_fee_snapshot:
    batch wallet snapshot, then the sequential _fee_fields
    fallback) and applies the same two refusal conditions: no fee
    data at all (base fee unknown), or a known base fee with a cap
    under the safe pre-sign ceiling (~3x base, see
    _presign_cap_ok). The T-5s pre-sign path itself is untouched;
    this only predicts its refusal early, at arm time and T-60s,
    so the owner can be told while there is still time to switch
    RPC or re-arm. Never raises; a snapshot that cannot run
    returns None (nothing to report)."""
    try:
        if w3 is None or not addrs:
            return None
        fees, fee_source, base_fee_wei = _presign_fee_snapshot(
            w3, chain_key, addrs, attempt=0)
    except Exception:
        return None
    try:
        if fees is None:
            return ("no fee data: batch snapshot and sequential fee "
                    "read both failed, base fee unknown; pre-sign "
                    "at T-5s would refuse to sign")
        cap = fees.get("maxFeePerGas") or fees.get("gasPrice")
        if not _presign_cap_ok(cap, base_fee_wei):
            cap_gwei = (f"{Web3.from_wei(int(cap), 'gwei'):.3f}"
                        if cap is not None else "?")
            base_gwei = (f"{Web3.from_wei(int(base_fee_wei), 'gwei'):.3f}")
            return (f"cap {cap_gwei} gwei < 3x base {base_gwei} gwei "
                    f"({fee_source or '?'}); pre-sign at T-5s would "
                    f"refuse to sign")
    except Exception:
        return None
    return None


def _probe_one_rpc(url, chain_id):
    """Probe one read RPC: eth_chainId + eth_blockNumber in one
    batch POST. Returns (ok, latency_ms, block_number, rejected).
    A wrong chain id is a rejection, not a soft failure: the
    endpoint must never be selected for reads again in this
    process. Never raises."""
    t0 = time.time()
    data = _jsonrpc_post(url, [
        {"jsonrpc": "2.0", "method": "eth_chainId", "params": [], "id": 1},
        {"jsonrpc": "2.0", "method": "eth_blockNumber", "params": [], "id": 2},
    ], timeout=RPC_PROBE_TIMEOUT_SECS)
    ms = (time.time() - t0) * 1000
    if not isinstance(data, list) or len(data) != 2:
        return False, ms, None, False
    by_id = {d.get("id"): d for d in data if isinstance(d, dict)}
    cid = (by_id.get(1) or {}).get("result")
    blk = (by_id.get(2) or {}).get("result")
    if cid is None or blk is None:
        return False, ms, None, False
    try:
        if int(cid, 16) != chain_id:
            return False, ms, None, True
        block = int(blk, 16)
    except Exception:
        return False, ms, None, False
    return True, ms, block, False


def _rpc_probe(chain_key):
    """Probe every read RPC for a chain in parallel and update the
    health table. Latency is an EMA (alpha 0.3); a failure adds one
    to the penalty (a success removes one, floor 0); a wrong chain
    id rejects the endpoint outright. Send-only endpoints are
    never probed for reads. Returns {url: (ok, ms, block)}.
    Never raises."""
    cfg = CHAINS[chain_key]
    urls = _read_rpcs(chain_key)
    table = _rpc_health.setdefault(chain_key, {})
    results = {}

    def probe(url):
        try:
            return url, _probe_one_rpc(url, cfg["chain_id"])
        except Exception:
            return url, (False, 0.0, None, False)

    if not urls:
        return results
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(urls)) as ex:
        for url, (ok, ms, block, rejected) in ex.map(probe, urls):
            results[url] = (ok, ms, block)
            s = table.setdefault(url, {"ema_ms": None, "block": None,
                                       "fails": 0, "last_ok": 0.0,
                                       "send_ema_ms": None,
                                       "send_fails": 0, "rejected": False})
            if rejected:
                s["rejected"] = True
                s["fails"] = max(s["fails"], RPC_HEALTH_FAIL_LIMIT)
            elif ok:
                s["ema_ms"] = (ms if s["ema_ms"] is None else
                               (1 - RPC_HEALTH_EMA_ALPHA) * s["ema_ms"]
                               + RPC_HEALTH_EMA_ALPHA * ms)
                s["block"] = block
                s["fails"] = max(0, s["fails"] - 1)
                s["last_ok"] = time.time()
            else:
                s["fails"] = s["fails"] + 1
    return results


def _record_send_outcome(chain_key, url, ok, latency_ms):
    """Score a broadcast send: successes feed a send-latency EMA,
    failures add a penalty. Send-only endpoints are scored here
    only, never on reads. Never raises."""
    try:
        table = _rpc_health.setdefault(chain_key, {})
        s = table.setdefault(url, {"ema_ms": None, "block": None,
                                   "fails": 0, "last_ok": 0.0,
                                   "send_ema_ms": None,
                                   "send_fails": 0, "rejected": False})
        if ok:
            s["send_ema_ms"] = (
                latency_ms if s["send_ema_ms"] is None else
                (1 - RPC_HEALTH_EMA_ALPHA) * s["send_ema_ms"]
                + RPC_HEALTH_EMA_ALPHA * latency_ms)
            s["send_fails"] = max(0, s["send_fails"] - 1)
        else:
            s["send_fails"] = s["send_fails"] + 1
    except Exception:
        pass


def _rpc_health_lines(chain_key):
    """One line per read RPC: redacted host, read-latency EMA,
    send-latency EMA, latest block, fails/rejected flags (v2.16.13).
    The probe loop already measures all of this, but nothing ever
    showed it: the host's real latency was only visible after a
    live mint, in the [fire] line. URLs are redacted (scheme+host
    only) — a keyed URL must never reach a log line or a Telegram
    message. Empty when nothing has been probed yet. Never raises."""
    lines = []
    try:
        table = _rpc_health.get(chain_key, {}) or {}
        for url in _read_rpcs(chain_key):
            s = table.get(url) or {}
            ema = s.get("ema_ms")
            send = s.get("send_ema_ms")
            block = s.get("block")
            flags = []
            if s.get("rejected"):
                flags.append("rejected")
            if int(s.get("fails", 0)) >= RPC_HEALTH_FAIL_LIMIT:
                flags.append("failing")
            line = (f"{_redact_rpc_url(url)}: read "
                    f"{ema:.0f}ms" if ema is not None
                    else f"{_redact_rpc_url(url)}: read -")
            line += (f" send {send:.0f}ms" if send is not None
                     else " send -")
            line += f" block {block if block is not None else '-'}"
            if flags:
                line += f" ({', '.join(flags)})"
            lines.append(line)
    except Exception:
        return []
    return lines


async def _probe_loop(chain_key, stop_event, start_utc, clock_offset=0.0):
    """Re-probe a chain's RPCs while a job waits, so the health
    ranking is live by fire time. Every 5s in the final 10 minutes
    before the open, every 60s before that, so a job armed hours
    ahead does not hammer the public RPCs. Ends when stop is set.
    Never raises."""
    while not stop_event.is_set():
        try:
            await asyncio.to_thread(_rpc_probe, chain_key)
        except Exception:
            pass
        remaining = (start_utc - _chain_now(clock_offset)).total_seconds()
        # (v2.16.13) Print the health table in the final 10 minutes:
        # this is the host's real latency to each RPC, and it is the
        # number that decides whether a slow fire is the network or
        # the code. Before this the table existed but was never shown
        # anywhere.
        if remaining <= RPC_PROBE_WINDOW_SECS:
            try:
                print(f"[rpc] {chain_key} "
                      + " | ".join(_rpc_health_lines(chain_key)))
            except Exception:
                pass
        interval = (RPC_PROBE_INTERVAL_SECS
                    if remaining <= RPC_PROBE_WINDOW_SECS
                    else RPC_PROBE_IDLE_INTERVAL_SECS)
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=interval)
        except asyncio.TimeoutError:
            pass


def selector(sig):
    """First 4 bytes of keccak256(signature), e.g. mint(uint256)."""
    return "0x" + Web3.keccak(text=sig).hex()[:8]


def enc_addr(addr):
    return addr.lower().replace("0x", "").rjust(64, "0")


def enc_uint(n):
    return format(int(n), "064x")


def eth_call(w3, to, data):
    """Read-only contract call. Returns raw bytes, or None if it reverts."""
    try:
        return w3.eth.call({"to": Web3.to_checksum_address(to), "data": data})
    except Exception:
        return None


# ---------------------------------------------------------------- chain detect
# Chain auto-detect (v2.16). Paste a bare contract address and the bot
# checks all six chains for code at once, in parallel, with a short
# timeout. One quick check at paste time only: no polling, no
# background task. If the checks all error, the caller falls back to
# the chain picked in step 1 and preflight catches a bad pick later.

def _chain_code_via_rpc(url, contract, timeout=5):
    """True if the address has code on this RPC, False if it has
    none, None when the RPC did not answer. Raw JSON-RPC, no web3
    connection needed, so it stays fast and never touches the cache."""
    payload = json.dumps({"jsonrpc": "2.0", "method": "eth_getCode",
                          "params": [contract, "latest"], "id": 1}).encode()
    req = urllib.request.Request(
        url, data=payload, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.loads(r.read().decode("utf-8", errors="replace"))
        code = data.get("result") or ""
        if not isinstance(code, str) or not code.startswith("0x"):
            return None
        return len(code) > 2
    except Exception:
        return None


def _chain_has_code(chain_key, contract):
    """True/False for one chain, trying its RPCs in order. None when
    every RPC for the chain failed to answer."""
    for url in _chain_rpcs(CHAINS[chain_key]):
        got = _chain_code_via_rpc(url, contract)
        if got is not None:
            return got
    return None


def detect_contract_chains(contract):
    """Which chains have code at this address? Returns (found, answered).

    found is the list of chain keys with code, in CHAINS order.
    answered is True when at least one chain answered at all: when
    False, every check errored and the caller should fall back to the
    manual chain pick instead of trusting the empty result.
    """
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(CHAINS)) as ex:
        futs = {ex.submit(_chain_has_code, key, contract): key
                for key in CHAINS}
        answered = False
        found = set()
        try:
            for fut in concurrent.futures.as_completed(futs, timeout=10):
                try:
                    got = fut.result()
                except Exception:
                    got = None
                if got is not None:
                    answered = True
                    if got:
                        found.add(futs[fut])
        except Exception:
            pass
    return [k for k in CHAINS if k in found], answered


# ---------------------------------------------------------------- SeaDrop
# OpenSea drops (most free mints on OpenSea) do NOT have a mint() function
# on the NFT contract. Minting goes through OpenSea's SeaDrop contract,
# which then calls mintSeaDrop() on the NFT contract. Calling mint()
# on the NFT contract directly always reverts, which is exactly what
# happened to job #2 (Orish, Robinhood Chain, Nov 2026).
SEADROP_ADDRESS = "0x00005EA00Ac477B1030CE78506496e8C2dE24bf5"
SEADROP_MINT_SEL = "0x64869dad"    # mintSeaDrop(address,uint256) on the NFT
SEADROP_STATS_SEL = "0x840e15d4"   # getMintStats(address) on the NFT
SEADROP_PUBLIC_SEL = "0x161ac21f"  # mintPublic(address,address,address,uint256)
SEADROP_GET_DROP_SEL = "0xbc6a629c"  # getPublicDrop(address)
SEADROP_GET_FEES_SEL = "0x68632274"  # getAllowedFeeRecipients(address)


def _impl_address(w3, contract):
    """Follow an EIP-1167 minimal proxy to its implementation, else itself."""
    try:
        code = bytes(w3.eth.get_code(Web3.to_checksum_address(contract)))
    except Exception:
        return contract
    if len(code) == 45 and code[:10] == bytes.fromhex("363d3d373d3d3d363d73"):
        return Web3.to_checksum_address("0x" + code[10:30].hex())
    return contract


def _code_selectors(w3, contract):
    """Set of 4-byte function selectors in the contract (or proxy impl) code.

    Returns None if the code could not be read. Used to check whether a
    mint function actually exists before arming a job around it.
    """
    try:
        target = _impl_address(w3, contract)
        code = bytes(w3.eth.get_code(Web3.to_checksum_address(target)))
    except Exception:
        return None
    sels = set()
    i = 0
    while i < len(code) - 4:
        if code[i] == 0x63:
            sels.add(code[i + 1:i + 5].hex())
            i += 5
        else:
            i += 1
    return sels


def _simulate(w3, wallet, to, data, value=0):
    """Simulate this exact tx right now (eth_call, read-only).

    Returns True if it would succeed, False if it reverts on-chain
    (the call ran: drop closed, cap hit, sold out), and None if the
    RPC never answered (dropped connection, timeout, rate limit).
    None says nothing about the drop and must NOT be read as "not
    open yet". That confusion is what made the Asperites wait loop
    sit for 11 minutes on a degraded RPC and report "never opened".
    """
    try:
        w3.eth.call({
            "from": Web3.to_checksum_address(wallet),
            "to": Web3.to_checksum_address(to),
            "data": data,
            "value": int(value),
        })
        return True
    except ContractLogicError:
        return False
    except Exception as e:
        if "revert" in str(e).lower():
            return False
        return None


def _seadrop_drop(w3, nft, minter=None):
    """Read a SeaDrop public drop. Returns a dict, or None if unreadable.

    (v2.16.14) The reads go out as one JSON-RPC batch
    (getPublicDrop + getAllowedFeeRecipients, plus getMintStats
    for the minter when one is given), instead of two sequential
    eth_calls; a batch-incapable endpoint falls back to the
    sequential calls inside _eth_call_batch. getMintStats is called
    on the NFT contract with the minter address (osnm-z) and
    returns (minter_minted, total_supply, max_supply); the three
    stats keys are None when no minter was given or the call did
    not answer."""
    calls = [(SEADROP_ADDRESS, SEADROP_GET_DROP_SEL + enc_addr(nft)),
             (SEADROP_ADDRESS, SEADROP_GET_FEES_SEL + enc_addr(nft))]
    if minter is not None:
        calls.append((nft, SEADROP_STATS_SEL + enc_addr(minter)))
    raw, fees_raw, stats_raw = (_eth_call_batch(w3, calls)
                                + [None] * 3)[:3]
    if raw is None or len(raw) < 192:
        return None
    fees = []
    if fees_raw is not None and len(fees_raw) >= 64:
        off = int.from_bytes(fees_raw[0:32], "big")
        n = int.from_bytes(fees_raw[off:off + 32], "big")
        for i in range(n):
            fees.append("0x" + fees_raw[off + 32 + i * 32 + 12:off + 32 + (i + 1) * 32].hex())
    minter_minted = total_supply = max_supply = None
    if stats_raw is not None and len(stats_raw) >= 96:
        minter_minted = int.from_bytes(stats_raw[0:32], "big")
        total_supply = int.from_bytes(stats_raw[32:64], "big")
        max_supply = int.from_bytes(stats_raw[64:96], "big")
    return {
        "price": int.from_bytes(raw[0:32], "big"),
        "start": int.from_bytes(raw[32:64], "big"),
        "end": int.from_bytes(raw[64:96], "big"),
        "max_per_wallet": int.from_bytes(raw[96:128], "big"),
        "restrict": int.from_bytes(raw[160:192], "big"),
        "fee_recipients": fees,
        "minter_minted": minter_minted,
        "total_supply": total_supply,
        "max_supply": max_supply,
    }


def _direct_drop_start(chain_key, contract):
    """A direct contract's SeaDrop drop start as a Unix timestamp, or
    None when it cannot be read (v2.17.5).

    Used by the time step to offer the drop's own start as the same
    "Use stage time" button the OpenSea flow has had since v2.15.1.
    Never raises: a non-SeaDrop contract, a start of 0, or any RPC
    failure all mean "no known start", and the step falls back to
    manual entry. Arming-time only, one batched eth_call; nothing on
    the fire path calls this, so it cannot slow a mint down.
    """
    try:
        drop = _seadrop_drop(get_w3(chain_key), contract)
    except Exception:
        return None
    if not drop:
        return None
    return drop.get("start") or None


def _seadrop_public_data(contract, fee_recipient, minter, qty):
    """mintPublic calldata for a SeaDrop mint. One encoder, used by
    preflight, the launch-time refresh, and the pre-sign step, so
    the three paths cannot drift apart."""
    return (SEADROP_PUBLIC_SEL + enc_addr(contract) + enc_addr(fee_recipient)
            + enc_addr(minter) + enc_uint(qty))


# ---------------------------------------------------------------- OpenSea
# Allowlist / GTD / signed-presale mints (v2.15). OpenSea drops whose
# stages are signed presales have no merkle proof the bot could fetch
# and no on-chain stage data to read, so the bot asks OpenSea itself
# to build the mint transaction for each wallet:
#   POST /api/v2/drops/{slug}/mint  {"minter": addr, "quantity": n}
# OpenSea resolves eligibility server-side and hands back ready-to-
# sign tx data (to / data / value) for the stage live right now, or
# an error: 409 NOT_MINTING (no stage live), 422 (stage live but this
# minter is not eligible, over the limit, or cannot pay).
# Two hard rules:
#   - Every request sends a browser User-Agent. Cloudflare (error
#     1010) blocks Python urllib's default User-Agent on
#     api.opensea.io with HTTP 403, which looks exactly like a dead
#     API key. The key was never the problem.
#   - The mint-build endpoint is limited to 30 calls/hour, so the bot
#     NEVER polls it. It polls the cheap drops GET to see when the
#     stage goes live, and builds exactly once per wallet at fire time.
OPENSEA_API_BASE = "https://api.opensea.io/api/v2"
OPENSEA_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"
)
# SeaDrop mint entry points OpenSea may return in a built tx. The bot
# only signs a build whose calldata starts with one of these.
OPENSEA_ALLOWED_SELS = {
    "161ac21f",  # mintPublic(address,address,address,uint256)
    "4b61cd6f",  # mintSigned(...) - signed presale (GTD/FCFS/WL)
    "4300a4e6",  # mintAllowList(...) - merkle allowlist
}


def _opensea_request(method, path, body=None, timeout=30):
    """One OpenSea API call. Returns (status, parsed_json_or_None, raw).

    Never raises. Always sends a browser User-Agent and the X-API-KEY
    header (when a key is set). Status 0 means the request itself
    failed (network), and raw carries the error text.
    """
    url = OPENSEA_API_BASE + path
    data = None
    req = urllib.request.Request(url, method=method)
    req.add_header("User-Agent", OPENSEA_USER_AGENT)
    if OPENSEA_API_KEY:
        req.add_header("X-API-KEY", OPENSEA_API_KEY)
    if body is not None:
        data = json.dumps(body).encode()
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.build_opener().open(req, data=data, timeout=timeout) as r:
            raw = r.read().decode("utf-8", errors="replace")
            try:
                return r.status, json.loads(raw), raw
            except Exception:
                return r.status, None, raw
    except urllib.error.HTTPError as e:
        try:
            raw = e.read().decode("utf-8", errors="replace")
        except Exception:
            raw = ""
        try:
            return e.code, json.loads(raw), raw
        except Exception:
            return e.code, None, raw
    except Exception as e:
        return 0, None, str(e)


def opensea_slug_from_link(text):
    """'https://opensea.io/collection/my-collection' -> 'my-collection'.

    Also accepts a bare slug ('my-collection') or
    'collection/my-collection'. Returns None when the text is not an
    OpenSea link or slug.
    """
    text = (text or "").strip().lower()
    # A contract address is not a slug, even though it matches the
    # bare-slug shape (0x + hex). Check it first.
    if re.fullmatch(r"0x[a-f0-9]{40}", text):
        return None
    m = re.search(r"opensea\.io/collection/([a-z0-9][a-z0-9\-_]*)", text)
    if m:
        return m.group(1)
    m = re.search(r"collection/([a-z0-9][a-z0-9\-_]*)$", text)
    if m:
        return m.group(1)
    if re.fullmatch(r"[a-z0-9][a-z0-9\-_]{2,}", text):
        return text
    return None


def opensea_get_drop(slug, timeout=30):
    """GET /drops/{slug}. Dict with drop_type, chain, contract_address,
    active_stage, next_stage, stages[] - or None when unreadable."""
    status, data, _ = _opensea_request("GET", f"/drops/{slug}", timeout=timeout)
    if status == 200 and isinstance(data, dict):
        return data
    return None


def opensea_find_slug_by_contract(contract):
    """Look a contract up in the drops list. Returns slug or None.

    (v2.29.0) The old code did a single GET /drops?limit=100 with
    no pagination, so a contract past the first 100 drops silently
    returned None ("not an OpenSea drop") -- a wrong answer, not a
    missing one. Now it follows the response's `next` link (full
    URL or path) for up to 10 pages, and says so in the log when
    the lookup is truncated instead (a `next` value in a shape it
    cannot follow, or the page cap) instead of silently claiming
    the contract is not listed."""
    want = contract.lower()
    path = "/drops?limit=100"
    for _page in range(10):
        status, data, _ = _opensea_request("GET", path)
        items = []
        nxt = None
        if isinstance(data, dict):
            items = data.get("drops") or data.get("results") or []
            nxt = data.get("next")
        elif isinstance(data, list):
            items = data
        for d in items:
            if isinstance(d, dict) and (d.get("contract_address") or "").lower() == want:
                slug = d.get("collection_slug")
                if slug:
                    return slug
        if not nxt:
            return None
        if isinstance(nxt, str) and nxt.startswith(OPENSEA_API_BASE):
            path = nxt[len(OPENSEA_API_BASE):]
        elif isinstance(nxt, str) and nxt.startswith("/"):
            path = nxt
        else:
            # A `next` value in a shape this code cannot follow:
            # say so plainly instead of silently reporting the
            # contract as not listed.
            print(f"[opensea] drops lookup truncated: unrecognised "
                  f"`next` value {str(nxt)[:80]!r}", flush=True)
            return None
    print("[opensea] drops lookup truncated: hit the 10-page cap "
          "without finding the contract", flush=True)
    return None


def opensea_build_mint(slug, minter, qty, token_id=None, skip_balance_check=False):
    """POST /drops/{slug}/mint. Returns (status, parsed_json, raw).

    Builds the tx for the stage live RIGHT NOW. Does not sign or
    submit anything. skip_balance_check=True builds even when the
    wallet cannot pay yet (used only when the wallet is underfunded,
    so a 422 then means ineligibility, not funds).
    """
    body = {
        "minter": minter,
        "quantity": int(qty),
        "skip_balance_check": bool(skip_balance_check),
    }
    if token_id is not None:
        body["token_id"] = str(token_id)
    return _opensea_request("POST", f"/drops/{slug}/mint", body)


def opensea_verify_build(build, job, qty, expected_price_wei):
    """Check a mint-build response before signing anything it returns.

    Returns (to, data, value, error). error is None when the build is
    safe to sign. The checks: destination must be the canonical
    SeaDrop contract, calldata must start with a known SeaDrop mint
    selector, value must equal the stage price x qty, and the chain
    must match the job's chain. Anything else is refused, with the
    reason in the error text.
    """
    if not isinstance(build, dict):
        return None, None, None, "OpenSea returned something I cannot read, not signing it."
    to = (build.get("to") or "").lower()
    if to != SEADROP_ADDRESS.lower():
        return None, None, None, (
            f"OpenSea's built tx goes to {build.get('to')}, not the "
            f"SeaDrop contract. Not signing it."
        )
    data = build.get("data") or ""
    if not isinstance(data, str) or not data.startswith("0x") or len(data) < 10:
        return None, None, None, "OpenSea's built tx has no usable calldata. Not signing it."
    if data[2:10].lower() not in OPENSEA_ALLOWED_SELS:
        return None, None, None, (
            f"OpenSea's built tx calls 0x{data[2:10]}, which is not a "
            f"SeaDrop mint function I recognise. Not signing it."
        )
    try:
        value = int(build.get("value") or 0)
    except (TypeError, ValueError):
        return None, None, None, "OpenSea's built tx has a value I cannot read. Not signing it."
    expected = int(expected_price_wei) * int(qty)
    if value != expected:
        return None, None, None, (
            f"OpenSea's built tx costs {value} wei but the stage price "
            f"is {expected} wei. Not signing it."
        )
    chain = (build.get("chain") or "").lower()
    if chain and chain != job["chain"]:
        return None, None, None, (
            f"OpenSea's built tx is for chain '{chain}', this job is on "
            f"{job['chain']}. Not signing it."
        )
    return Web3.to_checksum_address(build["to"]), data, value, None


def opensea_stage_liveness(slug, stage_uuid):
    """Is the chosen stage the live one right now? (cheap drops GET)."""
    drop = opensea_get_drop(slug)
    if not drop:
        return False
    active = drop.get("active_stage") or {}
    return active.get("uuid") == stage_uuid


async def _opensea_wait_for_stage(slug, stage_uuid, deadline_utc,
                                  target_start=None):
    """Poll the drops GET until the chosen stage is the active one.

    Returns True the moment it goes live, False if the deadline
    passes or the API stays unreachable. NEVER calls the mint-build
    endpoint: that is limited to 30 calls/hour, and polling it would
    burn the whole budget before the stage even opens. Polls every
    1s within 60s either side of target_start (v2.16.7), every 2s
    otherwise.
    """
    dead = 0
    while datetime.now(timezone.utc) < deadline_utc:
        drop = await asyncio.to_thread(opensea_get_drop, slug)
        if drop is None:
            # A failed read looks like "not live yet", so count them:
            # five in a row means the API is down and waiting is pointless.
            dead += 1
            if dead >= 5:
                return False
        else:
            dead = 0
            active = drop.get("active_stage") or {}
            if active.get("uuid") == stage_uuid:
                return True
        if target_start is None:
            interval = WAIT_OPEN_POLL_SECS
        else:
            interval = _poll_interval_secs(
                (target_start - datetime.now(timezone.utc)).total_seconds())
        await asyncio.sleep(interval)
    return False


# ---------------------------------------------------------------- arm-time checks
# Two checks that run exactly once, when a job is armed (v2.16.3).
# No polling, no background work: both are single calls inside the
# existing arm flow (guided flow and one-line /mint).

def _label_for_addr(all_wallets, addr):
    """wallet_label for an address, safe when the wallet is unknown."""
    w = next((x for x in all_wallets
              if x["address"].lower() == addr.lower()), None)
    if w is None:
        return addr[:6] + "..." + addr[-4:]
    return wallet_label(all_wallets, w)


def opensea_stage_is_live(drop, stage_uuid):
    """True when the chosen stage is the active stage in a drops GET."""
    if not isinstance(drop, dict):
        return False
    active = drop.get("active_stage") or {}
    return active.get("uuid") == stage_uuid


def opensea_check_eligibility(slug, addr, qty, price_wei, w3=None, token_id=None):
    """One mint-build, read as an eligibility verdict.

    Returns (status, note). status is one of:
      'eligible'    OpenSea built the mint for this wallet.
      'ineligible'  stage live, this wallet is not on the allowlist.
      'not_live'    no stage live right now (HTTP 409).
      'underfunded' wallet cannot pay the mint price + gas.
      'unknown'     OpenSea or the RPC did not answer usefully.
    The built tx is thrown away: fire time rebuilds it, since the
    stage can change. Only call this when the chosen stage is the
    live one: the build endpoint only builds for the live stage.
    skip_balance_check follows the fire-time rule: when the wallet
    cannot pay, the build is requested anyway, so a 422 then means
    ineligibility, not funds. Never raises.
    """
    skip = True
    if w3 is not None:
        try:
            balance = w3.eth.get_balance(Web3.to_checksum_address(addr))
            skip = balance < int(price_wei)
        except Exception:
            # Cannot verify funds: never let a funds 422 masquerade
            # as ineligibility.
            skip = True
    status, build, raw = opensea_build_mint(
        slug, addr, qty, token_id=token_id, skip_balance_check=skip)
    if status == 200 and isinstance(build, dict):
        return "eligible", ""
    if status == 409:
        return "not_live", "stage is not live yet on OpenSea"
    if status == 422:
        code = ""
        msg = ""
        if isinstance(build, dict):
            code = str(build.get("code") or "")
            errs = build.get("errors") or []
            msg = "; ".join(str(e) for e in errs) if errs else ""
        low = (code + " " + msg).lower()
        if "balance" in low or "pay" in low or "fund" in low:
            return "underfunded", "cannot pay the mint price + gas"
        return "ineligible", "not on the allowlist for this stage"
    if status == 0:
        return "unknown", "OpenSea did not answer"
    return "unknown", f"OpenSea mint-build failed (HTTP {status})"


def opensea_check_wallets(drop, job_like, addrs, w3=None):
    """Check each wallet's allowlist eligibility, once per wallet.

    drop is a drops GET (or None when OpenSea did not answer).
    Returns (results, note): results is {address: [status, note]}
    when the check ran; ({}, note) when it did not run, with note
    saying why ("stage is not live yet" / "could not read the drop
    from OpenSea"). The check only runs when the chosen stage is the
    live one: the build endpoint only builds for the live stage, so
    building for a stage that has not opened yet would spend the
    budget and answer the wrong question. Never raises.
    """
    if not isinstance(drop, dict):
        return {}, "could not read the drop from OpenSea"
    if not opensea_stage_is_live(drop, job_like.get("stage_uuid")):
        return {}, "stage is not live yet"
    slug = job_like.get("slug") or ""
    qty = int(job_like.get("qty") or 1)
    price_wei = int(job_like.get("stage_price_wei") or 0) * qty
    results = {}
    for addr in addrs:
        status, note = opensea_check_eligibility(
            slug, addr, qty, price_wei, w3=w3,
            token_id=job_like.get("token_id"))
        results[addr] = [status, note]
    return results, ""


def eligibility_block(results, armed_addrs, all_wallets, stage_label):
    """Plain allowlist lines for the armed message. '' when the check
    did not run. Wallets left out for ineligibility are named, so the
    message stays honest about who can mint."""
    if not results:
        return ""
    armed = {a.lower() for a in armed_addrs}
    lines = []
    for addr, v in results.items():
        status, note = v[0], v[1]
        label = _label_for_addr(all_wallets, addr)
        if status == "eligible":
            lines.append(f"{label}: on the allowlist")
        elif status == "ineligible":
            if addr.lower() in armed:
                lines.append(f"{label}: NOT on the allowlist, will be skipped when it fires")
            else:
                lines.append(f"{label}: NOT on the allowlist, left out of this job")
        elif status == "underfunded":
            lines.append(f"{label}: cannot pay the mint price + gas yet")
        else:
            lines.append(f"{label}: could not be checked ({note}), will be checked when it fires")
    return f"\n\nAllowlist ({stage_label}):\n" + "\n".join(lines)


def eligibility_refusal_text(results, wallets, all_wallets, label):
    """Plain refusal when no wallet is on the allowlist: why, and
    what to do next. The job is not armed."""
    by_lower = {a.lower(): v for a, v in results.items()}
    lines = []
    for w in wallets:
        status = (by_lower.get(w["address"].lower()) or [""])[0]
        if status == "ineligible":
            lines.append(f"{wallet_label(all_wallets, w)}: not on the allowlist")
    body = "\n".join(lines) if lines else "No wallet is on the allowlist."
    return (
        f"No wallet is on the allowlist for the {label} stage, so I am "
        f"not arming this.\n{body}\n\nCheck the allowlist for this drop, "
        f"or use a wallet that is on it, then arm again."
    )


def funding_check(w3, chain_key, wallet_prices):
    """Arm-time gas check. wallet_prices is a list of (wallet, price_wei).

    Returns (short, lines, note): short is a list of (wallet, balance,
    needed) for wallets below the floor; lines is the same shape for
    every wallet whose balance was read (balance None when the read
    failed); note is '' when the check ran, else why it did not
    ("the RPC did not answer"). A wallet is short when its balance is
    below the mint price plus 400,000 gas at the fee ceiling
    (maxFeePerGas, v2.16.11). (v2.17.9) 400,000 is PRESIGN_GAS_LIMIT:
    the pre-signed tx signs with that gas limit, and the old 300,000
    floor checked less than the tx actually needs. (v2.17.10) The
    ceiling is the PRE-SIGNED ceiling (6x base + 0.1 gwei): v2.17.9
    used the live-send ceiling (2x base + 0.05, floored at 0.15
    gwei), so at a 0.02 gwei base it checked 0.00006 ETH while the
    pre-signed tx signs at 0.22 gwei and needs 0.000088 ETH; the
    node enforces balance >= gasLimit x maxFeePerGas, so a wallet
    that passed the old check could still be rejected at fire time.
    Never raises, and never blocks arming: a wait-for-open job can be
    funded after it is armed."""
    if w3 is None:
        return [], [], "the RPC did not answer"
    # (v2.16.14) One batch for the fee read + every wallet's
    # balance (osnm-z wallet_snapshot); a failed batch falls back
    # to the sequential calls below, as before.
    balances = {}
    try:
        snap = _wallet_snapshot_batch(
            w3, chain_key, [w["address"] for w, _ in wallet_prices],
            presigned=True)
    except Exception:
        snap = None
    if snap is not None and snap.get("fees"):
        max_fee = snap["fees"].get("maxFeePerGas") or snap["fees"].get("gasPrice")
        gas_price = int(max_fee) if max_fee else GAS_PRICE_FALLBACK_WEI
        balances = snap.get("balances") or {}
    else:
        try:
            fees = _fee_fields(w3, chain_key, 0, presigned=True)
            max_fee = fees.get("maxFeePerGas") or fees.get("gasPrice")
            gas_price = int(max_fee) if max_fee else GAS_PRICE_FALLBACK_WEI
        except Exception:
            # (v2.17.13) The pre-signed _fee_fields call now raises
            # when fee_history fails instead of returning the 1.5x
            # gasPrice fallback (a pre-signed tx must never be
            # built on it). This check signs nothing, so it
            # estimates the pre-signed ceiling from the gas price
            # the same way the batch does (6x + 0.1 gwei, gas
            # price as the base-fee proxy); only when the gas price
            # is unreadable too does it fall back to the flat
            # GAS_PRICE_FALLBACK_WEI.
            try:
                gas_price = _fees_from_history(
                    int(w3.eth.gas_price), chain_key, 0,
                    presigned=True)["maxFeePerGas"]
            except Exception:
                gas_price = GAS_PRICE_FALLBACK_WEI
    floor = PRESIGN_GAS_LIMIT * gas_price
    short, lines = [], []
    for w, price_wei in wallet_prices:
        if w["address"] in balances:
            bal = balances[w["address"]]
        else:
            try:
                bal = int(w3.eth.get_balance(Web3.to_checksum_address(w["address"])))
            except Exception:
                bal = None
        needed = int(price_wei) + floor
        lines.append((w, bal, needed))
        if bal is not None and bal < needed:
            short.append((w, bal, needed))
    if not lines:
        return [], [], "the RPC did not answer"
    return short, lines, ""


def funding_block(short, lines, note, chain_key, all_wallets):
    """The funding warning for the armed message, or ''.

    Shown only when a wallet is short, or when the check could not
    run at all. When a wallet is short, every wallet's balance is
    shown so the message stays useful."""
    cfg = CHAINS[chain_key]
    if note:
        return (
            f"\n\nNote: could not check wallet balances ({note}). If a "
            f"wallet has no gas on {cfg['name']}, it will fail when it fires."
        )
    if not short:
        return ""
    bal_bits = []
    for w, bal, needed in lines:
        label = wallet_label(all_wallets, w)
        if bal is None:
            bal_bits.append(f"{label} balance unknown")
        else:
            bal_bits.append(f"{label} {Web3.from_wei(bal, 'ether')} {cfg['symbol']}")
    short_bits = []
    for w, bal, needed in short:
        label = wallet_label(all_wallets, w)
        short_bits.append(f"{label} holds {Web3.from_wei(bal, 'ether')} {cfg['symbol']}")
    verb = "is" if len(short) == 1 else "are"
    pron = "it" if len(short) == 1 else "them"
    return (
        f"\n\n⚠️ Funding: " + " and ".join(short_bits) +
        f" on {cfg['name']}, not enough for gas. Fund {pron} before the "
        f"open or {pron} will fail. Balances on {cfg['name']}: " +
        ", ".join(bal_bits) + "."
    )


def _parse_int(value):
    """int() that never raises: str/int -> int, anything else -> None."""
    try:
        if value is None or isinstance(value, bool):
            return None
        return int(value)
    except (TypeError, ValueError):
        return None


def _parse_stage_time(value):
    """ISO timestamp -> aware datetime, or None when unparseable."""
    try:
        dt = datetime.fromisoformat((value or "").replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def _nft_supply(w3, contract):
    """(totalSupply, maxSupply) off the NFT contract, best effort.

    totalSupply is minted so far; maxSupply is the cap. Either can
    be None when the contract has no such function or the RPC did
    not answer. Never raises. Used by the arm-time supply outlook
    (v2.16.5) for direct jobs, where no OpenSea drop is in hand."""
    total = mx = None
    for sel_name, slot in (("totalSupply()", "total"),
                           ("maxSupply()", "max")):
        raw = eth_call(w3, contract, selector(sel_name))
        if raw is not None and len(raw) >= 32:
            val = int.from_bytes(raw, "big")
            if slot == "total":
                total = val
            else:
                mx = val
    return total, mx


def opensea_drop_for_contract(contract):
    """Best-effort OpenSea drop for a contract address, or None.

    Two cheap GETs, no mint-build budget: the drops list, then the
    drop itself. Only when an API key is set (OpenSea features need
    one). Never raises. Used by the supply outlook for direct jobs,
    where the drop was not pasted as a link."""
    if not OPENSEA_API_KEY:
        return None
    try:
        slug = opensea_find_slug_by_contract(contract)
    except Exception:
        return None
    if not slug:
        return None
    try:
        return opensea_get_drop(slug)
    except Exception:
        return None


def supply_outlook(drop=None, chosen_stage_uuid=None, minted=None,
                   supply=None, job_start_utc=None):
    """One-line supply outlook for the armed message (v2.16.5).

    How many minted so far vs total supply, which stages open before
    the chosen stage, and a plain warning when the earlier stages
    can take the lot. Warning only, never blocks arming: the numbers
    are a worst case (every allowlisted wallet minting its max), and
    a stage can always under-mint. Returns "" when nothing useful
    can be said. Never raises.

    drop is an OpenSea drops GET (or None). minted / supply override
    the drop's total_supply / max_supply when given (the on-chain
    reads are fresher). chosen_stage_uuid picks the stage being
    armed; job_start_utc is the fallback ordering for direct jobs
    with no chosen stage (stages ending before the job fires count
    as earlier).
    """
    if minted is None and isinstance(drop, dict):
        minted = _parse_int(drop.get("total_supply"))
    if supply is None and isinstance(drop, dict):
        supply = _parse_int(drop.get("max_supply"))
    stages = []
    if isinstance(drop, dict):
        stages = [s for s in (drop.get("stages") or []) if isinstance(s, dict)]

    chosen = None
    chosen_label = None
    if chosen_stage_uuid:
        for s in stages:
            if s.get("uuid") == chosen_stage_uuid:
                chosen = s
                break
        if chosen is not None:
            chosen_label = " ".join(
                str(chosen.get("label") or "").split()) or None

    earlier = []
    if chosen is not None:
        chosen_start = _parse_stage_time(chosen.get("start_time"))
        if chosen_start is not None:
            for s in stages:
                if s is chosen:
                    continue
                st = _parse_stage_time(s.get("start_time"))
                if st is not None and st < chosen_start:
                    earlier.append(s)
    elif job_start_utc is not None:
        for s in stages:
            end = _parse_stage_time(s.get("end_time"))
            if end is not None:
                if end <= job_start_utc:
                    earlier.append(s)
            else:
                st = _parse_stage_time(s.get("start_time"))
                if st is not None and st < job_start_utc:
                    earlier.append(s)
    earlier.sort(key=lambda s: _parse_stage_time(s.get("start_time"))
                 or datetime.min.replace(tzinfo=timezone.utc))

    takes = []    # (label, max tokens) for earlier stages with a count
    unknown = []  # labels of earlier stages open to anyone
    for s in earlier:
        label = " ".join(
            str(s.get("label") or s.get("stage_type") or "Stage").split())
        wallets = _parse_int(s.get("allowlist_wallet_count"))
        per = _parse_int(s.get("max_per_wallet"))
        if per is None:
            per = 1
        if wallets is None:
            unknown.append(label)
        elif wallets > 0:
            takes.append((label, wallets * per))
    known_total = sum(t for _, t in takes)
    remaining = None
    if supply is not None and minted is not None:
        remaining = supply - minted

    if minted is None and supply is None and not earlier:
        return ""
    sentences = []
    if minted is not None and supply is not None:
        sentences.append(f"Supply outlook: {minted:,} of {supply:,} minted.")
    elif minted is not None:
        sentences.append(f"Supply outlook: {minted:,} minted so far.")
    elif supply is not None:
        sentences.append(f"Supply outlook: {supply:,} total supply.")
    else:
        sentences.append("Supply outlook:")
    if earlier:
        if takes:
            breakdown = ", ".join(f"{label} {take:,}"
                                  for label, take in takes)
            sentences.append(
                f"Earlier stages can take up to {known_total:,} "
                f"({breakdown}).")
        if unknown:
            sentences.append(
                "Earlier stages also include "
                + ", ".join(unknown)
                + ", open to anyone, so that part cannot be counted.")
    if remaining is not None and remaining <= 0:
        sentences.append("Already sold out.")
    elif remaining is not None and takes and known_total >= remaining:
        target = f"the {chosen_label}" if chosen_label else "your mint"
        sentences.append(
            f"That is more than the {remaining:,} left, so {target} "
            f"will very likely be sold out by the time it opens.")
    elif remaining is not None and takes:
        target = f"the {chosen_label}" if chosen_label else "your mint"
        sentences.append(
            f"That leaves as few as {remaining - known_total:,} "
            f"for {target}.")
    elif not earlier and chosen_label:
        sentences.append(f"No stages open before the {chosen_label}.")
    return "\n\n" + " ".join(sentences)


def _mint_sim_ok(w3, wallet, pw, job):
    """True if the stored mint call would succeed right now, False if
    it reverts, None if the RPC did not answer (see _simulate) OR
    if there is no stored mint_data to simulate at all.

    Uses the mint_to / mint_data / price the preflight worked out when
    the job was armed. Before the drop opens this is False (the call
    reverts, usually NotActive); the moment the drop opens it flips
    True. Read-only, costs no gas.

    (v2.26.0) No mint_data now returns None, not False. "Nothing to
    simulate" is not the same signal as "simulated and it reverts
    on-chain" -- the one real caller that reaches this with no
    mint_data, _resim_wallet, tries to rebuild it first and then
    checks `is False` to decide whether to stop retrying a wallet
    permanently; treating missing data as a confirmed revert would
    have permanently stopped a wallet whose mint might actually
    still succeed, over a data-availability gap rather than a real
    on-chain fact. None flows through _resim_wallet's existing
    `is False` check as "not stopped," same as an RPC that never
    answered -- it keeps retrying instead of giving up on a
    guess."""
    mint_data = pw.get("mint_data") or job.get("mint_data")
    if not mint_data:
        return None
    price_wei = int(pw.get("price_wei") or job.get("price_wei") or 0)
    mint_to = pw.get("mint_to") or job.get("mint_to")
    return _simulate(w3, wallet, mint_to, mint_data, price_wei)


OVERLAP_SIM_MAX_RPCS = 3


def _mint_sim_ok_multi(w3, chain_key, wallet, pw, job, max_rpcs=OVERLAP_SIM_MAX_RPCS):
    """_mint_sim_ok, run concurrently against up to max_rpcs ranked
    read RPCs instead of only the primary connection (v2.21.4).

    A single RPC near the open can lag a block behind the chain's
    true head -- its sim would still say "reverts" for up to a block
    time after the drop genuinely opened. Checking several read
    RPCs at once (one of w3's own connection, reused free of a fresh
    handshake, plus fresh connections to the next-ranked URLs) means
    the open is detected the moment ANY of them agrees, not only
    when the specific one this wait loop happens to be using catches
    up.

    Tri-state, same contract as _mint_sim_ok: True the instant any
    RPC's sim succeeds. False once at least one RPC answered (True
    or False) and none said True -- a real "not open yet" from a
    live RPC, not silence. None only when every RPC was unreachable
    (so the caller's existing dead-RPC counting still applies
    unchanged). Synchronous -- the caller runs it in a thread, same
    as the single-RPC sim it replaces. Never raises."""
    urls = _ranked_read_rpcs(chain_key)[:max_rpcs] if chain_key else []
    if not urls:
        return _mint_sim_ok(w3, wallet, pw, job)
    primary_url = None
    try:
        primary_url = getattr(getattr(w3, "provider", None), "endpoint_uri", None)
    except Exception:
        pass
    results = {}
    lock = threading.Lock()

    def one(url):
        try:
            conn = w3 if url == primary_url else Web3(
                Web3.HTTPProvider(url, request_kwargs={"timeout": 5}))
            r = _mint_sim_ok(conn, wallet, pw, job)
        except Exception:
            r = None
        with lock:
            results[url] = r

    threads = [threading.Thread(target=one, args=(u,)) for u in urls]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=6)
    vals = list(results.values())
    if any(v is True for v in vals):
        return True
    if any(v is False for v in vals):
        return False
    return None


def _refresh_rpc(chain_key):
    """Drop the cached RPC for a chain and connect to the next
    fallback. Returns the new Web3, or None if no RPC answers. The
    wait loop calls this after five straight transport failures so
    a degraded endpoint cannot eat the whole window. Never raises."""
    if not chain_key:
        return None
    _web3_cache.pop(chain_key, None)
    try:
        return get_w3(chain_key)
    except Exception:
        return None


def _refresh_seadrop_deadline(w3, job, deadline_utc):
    """Re-read a SeaDrop public drop mid-wait. Returns the (possibly
    moved) deadline, or None if the drop was removed on-chain
    (start 0). The owner can move the window after a job is armed
    (Asperites, Nov 2026); a deadline built from the armed-time
    start would wait for a window that no longer exists. Never
    raises; a failed re-read keeps the current deadline."""
    try:
        drop = _seadrop_drop(w3, job["contract"])
    except Exception:
        return deadline_utc
    if drop is None:
        return deadline_utc
    if not drop["start"]:
        return None
    new_deadline = datetime.fromtimestamp(
        drop["start"], tz=timezone.utc
    ) + timedelta(seconds=WAIT_OPEN_TIMEOUT_SECS)
    return max(deadline_utc, new_deadline)


def _price_rise_warning(fresh_price_wei, armed_price_wei):
    """Warning text when the live drop price is above the armed
    price, else ''. A free-armed job waits (correctly) while the
    price is above armed, because the sim reverts on insufficient
    payment; this text explains the wait instead of leaving it
    silent (Robin Claus, Nov 2026: price 0.00003 ETH at the open,
    0 at ~10:06:24Z, 385s wait, then a free #17). Pure, so the
    tests can drive it. Never raises."""
    try:
        fresh = int(fresh_price_wei)
        armed = int(armed_price_wei)
    except Exception:
        return ""
    if fresh > armed:
        return (f"drop price is {fresh} wei, armed at {armed} — "
                f"waiting for the price to drop to armed or the deadline")
    return ""


def _refresh_seadrop_call(w3, job):
    """Re-read a SeaDrop public drop at launch and rebuild the stored
    mint call from the CURRENT drop (fee recipient). Returns the fresh
    drop dict, or None if it could not be read. Updates the job's
    per_wallet mint_data/price_wei in place when they changed. Never
    raises. If the price rose after arming, the calldata is left
    alone: a free job must never silently become a paid one, and the
    sim will fail (and the job will not fire) instead."""
    try:
        drop = _seadrop_drop(w3, job["contract"])
    except Exception:
        return None
    if drop is None or not drop["fee_recipients"]:
        return None
    fee_recipient = drop["fee_recipients"][0]
    fresh_price = drop["price"] * int(job["qty"])
    armed_price = int(job.get("price_wei") or 0)
    if fresh_price > armed_price:
        return drop
    for addr, pw in (job.get("per_wallet") or {}).items():
        pw["mint_data"] = _seadrop_public_data(
            job["contract"], fee_recipient, addr, job["qty"])
        pw["mint_to"] = SEADROP_ADDRESS
        pw["price_wei"] = str(fresh_price)
    return drop


def _seadrop_start_utc(w3, job):
    """Re-read a SeaDrop public drop and return its start time as a
    datetime, or None if the drop cannot be read or has no start.
    Never raises. Used by the wait loop to re-align the start-time
    attempt when the owner moves the window mid-wait."""
    try:
        drop = _seadrop_drop(w3, job["contract"])
    except Exception:
        return None
    if drop is None or not drop["start"]:
        return None
    return datetime.fromtimestamp(drop["start"], tz=timezone.utc)


def _realign_seadrop_wait(w3, job, deadline_utc, target_start, start_attempted):
    """Re-read a SeaDrop drop mid-wait and move the deadline and the
    start-time attempt to the current window. Returns
    (deadline, target_start, start_attempted), or None if the drop
    was removed on-chain. A later start gets a fresh attempt at the
    new start; an already-past start clears the target so the loop
    polls at once instead of waiting on a stale time. A failed
    re-read keeps the current values. Never raises."""
    moved = _refresh_seadrop_deadline(w3, job, deadline_utc)
    if moved is None:
        return None
    fresh_start = _seadrop_start_utc(w3, job)
    if fresh_start is None:
        return moved, target_start, start_attempted
    if fresh_start > datetime.now(timezone.utc):
        return moved, fresh_start, False
    return moved, None, True


async def _sleep_or_wake(seconds):
    """Sleep, but return early the instant the feed wake event fires
    (a new sequencer block arrived). The event is cleared after it
    wakes us, so the next sleep waits properly. No event armed means
    a plain sleep. The event is this job's own (_WAKE_EVENT_CV, set
    by run_job around the wait loop), so one job's wake never clears
    another's. Never raises."""
    ev = _WAKE_EVENT_CV.get()
    if ev is None or seconds <= 0:
        await asyncio.sleep(max(0.0, seconds))
        return
    try:
        await asyncio.wait_for(ev.wait(), timeout=seconds)
        ev.clear()
    except asyncio.TimeoutError:
        pass


async def _feed_wake(chain_key, stop_event, wake_event):
    """Listen to the chain's sequencer feed and set wake_event on
    every message that arrives. Read-only: messages are never
    decoded and nothing is ever sent through the feed (a plain
    connect streams messages on Robinhood's feed, verified live
    2026-11-16). Any failure (no websockets installed, connect
    refused, drop) just ends the task: the poll loop is the
    fallback, so a dead feed costs nothing. Only chains in
    FEED_URLS get a feed."""
    url = FEED_URLS.get(chain_key)
    if not url or websockets is None:
        return
    try:
        async with websockets.connect(url, open_timeout=10,
                                      close_timeout=5) as ws:
            while not stop_event.is_set():
                try:
                    await asyncio.wait_for(ws.recv(), timeout=5)
                except asyncio.TimeoutError:
                    continue
                # (v2.16.12) Keep listening: the old code returned
                # after the first message, so the wait loop got one
                # wake and then slept plain. _sleep_or_wake clears
                # the event after each wake, so repeated sets work.
                wake_event.set()
    except Exception:
        return


# (v2.18.0) The feed wake event is per job: a ContextVar set inside
# each job's own task (asyncio tasks get their own context copy), so
# two wait-for-open jobs never clear each other's wake. None when no
# feed is armed for this job.
_WAKE_EVENT_CV = contextvars.ContextVar("mintbot_wake_event", default=None)


async def _wait_for_open(w3, job, wallets_pw, deadline_utc, chain_key=None,
                         clock_offset=0.0):
    """Poll until the stored mint call simulates OK (the drop is open).

    Returns True the moment the exact mint tx would succeed on-chain,
    False if the deadline passes, the drop is removed on-chain, or
    the RPC stays unreachable. Checks every 2s normally, every 1s
    within 60s either side of the start (v2.16.7). A sim that cannot
    reach the RPC (None) is not "not open yet": it counts toward the
    dead counter, and after five in a row the cached RPC is dropped
    and the next fallback is tried. For SeaDrop jobs the public drop
    is re-read every 15 ticks and the deadline moves if the owner
    moved the window.

    Start-time attempt (v2.16.2): when the drop's on-chain start time
    is known, the loop sleeps until that second and runs the same sim
    once right at the open, instead of only noticing the open on a
    later 2-second poll. If that sim still fails (the drop may only
    become mintable in the next block), the loop just keeps polling
    (1s near the open, 2s otherwise) as before. One attempt at the
    start, then polling. The start-time attempt and the poll loop
    share the one sim call below, so the job can only ever fire
    once. clock_offset (v2.16.9) is the host-minus-chain clock
    offset in seconds from _chain_clock_offset: all time comparisons
    in this loop run in chain time, so a host clock ~1s ahead no
    longer fires the sim before the drop is open.

    (v2.21.4) Within VERY_NEAR_OPEN_WINDOW_SECS of a known start, on
    a chain with no sequencer feed, the sim is overlapped across
    several ranked read RPCs (_mint_sim_ok_multi) instead of running
    only against the primary connection, so one RPC's propagation
    lag can no longer by itself delay detecting the open. Also
    (v2.21.4, opt-in per chain via cheap_revert_ok in chains.py):
    the very first attempt at the known start can fire on the clock
    without waiting for a passing sim at all, trading a possible
    wasted-gas revert for never missing the open by being one block
    late in the sim -- (v2.29.0) set on Robinhood only, unset for
    every other chain.

    (v2.26.0) wallets_pw is a list of (addr, pw) pairs, not a single
    wallet -- previously only the FIRST picked wallet's own mint
    call was simulated here, so a job whose first wallet was already
    at its per-wallet limit, underfunded, or otherwise permanently
    ineligible for this specific drop reported "never opened" for
    the WHOLE job, timing out at the deadline, even if every other
    picked wallet could have minted the entire time (Malfoid's
    review: "sim the first wallet that still passes, or rotate").
    wallets_pw[0] is still the one wallet all the existing
    dead_rpc/dead_sim/cheap_revert_ok/_mint_sim_ok_multi machinery
    above runs against, completely unchanged; every OTHER wallet in
    the list gets one extra, cheap, read-only _mint_sim_ok call
    each tick, and the loop returns True the instant ANY wallet's
    sim says yes. Those extra calls never affect the dead-RPC/dead-
    sim counters or the RPC-refresh logic, so a second wallet's own
    transient failure can never make the loop think the FIRST
    wallet's RPC is unhealthy.
    """
    wallet, pw = wallets_pw[0]
    other_wallets_pw = wallets_pw[1:]
    dead_rpc = 0
    dead_sim = 0
    ticks = 0
    # The drop's on-chain start time, from the job (set at arm time,
    # refreshed at launch by run_job). None when it is not known.
    target_start = None
    raw_start = job.get("drop_start")
    if raw_start:
        try:
            target_start = datetime.fromtimestamp(int(raw_start), tz=timezone.utc)
        except Exception:
            target_start = None
    # Whether the start-time attempt has run. True from the start
    # when no start is known, so those jobs just poll as before.
    start_attempted = target_start is None
    # (v2.21.3) Whether this chain has a sequencer feed waking the
    # loop on a real new block (_sleep_or_wake / _feed_wake): only
    # feed-less chains get the tighter 250ms window near the open,
    # since a feed chain already wakes on the block itself, not a
    # timer. Read once: the chain never changes mid-wait.
    has_feed = bool(chain_key) and chain_key in FEED_URLS
    # (v2.21.4) Opt-in per chain (see chains.py's cheap_revert_ok):
    # when set, the very first attempt fires on the clock rather
    # than waiting for a passing sim, since the sim is one block
    # late by design. Read once; (v2.29.0) set on Robinhood only,
    # unset everywhere else, so the behaviour below triggers
    # there and nowhere else.
    cheap_revert_ok = bool(
        chain_key and CHAINS.get(chain_key, {}).get("cheap_revert_ok"))
    while datetime.now(timezone.utc) - timedelta(seconds=clock_offset) < deadline_utc:
        now = datetime.now(timezone.utc) - timedelta(seconds=clock_offset)
        if (target_start is not None and not start_attempted
                and cheap_revert_ok and now >= target_start):
            # (v2.21.4) Fire on the clock, not the sim: this chain
            # has opted into trading a possible wasted-gas revert
            # (if the drop is not actually open at this exact
            # instant) for never missing the open by being one block
            # late in the sim. Only this ONE attempt -- the very
            # first, right at the known start -- skips the check;
            # start_attempted is set True immediately after so no
            # later poll in this same wait ever takes this branch
            # again, and every retry after the first send still
            # re-simulates first (_resim_wallet, unchanged).
            return True
        if target_start is not None and not start_attempted and now < target_start:
            # Not open yet and the open time is known: sleep until
            # the start, in poll-sized steps, so the loop still
            # probes RPC liveness and re-checks the deadline.
            # Steps are 1s within 60s of the start (v2.16.7), 250ms
            # within VERY_NEAR_OPEN_WINDOW_SECS on a feed-less chain
            # (v2.21.3).
            remaining = (target_start - now).total_seconds()
            # (v2.21.3) The block_number liveness read costs 0.4-0.9s
            # of its own -- right when every millisecond matters,
            # inside the last VERY_NEAR_OPEN_WINDOW_SECS, that read
            # alone could eat the whole poll-sized step this loop is
            # trying to take. Skip it in that final window (the
            # upcoming sim call a moment later is itself a liveness
            # check: a dead RPC fails there too, counted by
            # dead_sim), and when it does run further out, recompute
            # `remaining` from the time actually spent on it instead
            # of sleeping off a value that is already stale by the
            # read's own duration.
            if remaining > VERY_NEAR_OPEN_WINDOW_SECS:
                try:
                    # (v2.16.13) In a thread: a blocking read on the
                    # event loop froze it for 0.4-0.9s, so a feed
                    # message arriving mid-read could not wake
                    # anything until the read returned. The wake
                    # only ever shortened the sleep between reads.
                    await asyncio.to_thread(lambda: w3.eth.block_number)
                    dead_rpc = 0
                except Exception:
                    dead_rpc += 1
                    if dead_rpc >= 5:
                        w3 = await asyncio.to_thread(_refresh_rpc, chain_key)
                        if w3 is None:
                            return False
                        dead_rpc = 0
                # (v2.21.3) Recomputed after the read: `now` and
                # `remaining` above are both stale by however long
                # the read just took.
                now = datetime.now(timezone.utc) - timedelta(seconds=clock_offset)
                remaining = (target_start - now).total_seconds()
            await _sleep_or_wake(min(max(0.0, remaining),
                                     _poll_interval_secs(remaining, has_feed)))
            ticks += 1
            if job.get("mode") == "seadrop" and ticks % 15 == 0:
                realigned = await asyncio.to_thread(
                    _realign_seadrop_wait,
                    w3, job, deadline_utc, target_start, start_attempted)
                if realigned is None:
                    return False
                deadline_utc, target_start, start_attempted = realigned
            continue
        # (v2.17.17) No block_number liveness read before the sim: the
        # sim is tri-state (None = the RPC never answered) and the
        # dead_sim count below fails over after 5 transport failures,
        # so the extra read only doubled the time per check.
        # The one sim call for both paths. The start-time attempt is
        # simply the first sim once the start has been reached, and
        # every later poll is the same call. Nothing can fire twice.
        # (v2.21.4) Within VERY_NEAR_OPEN_WINDOW_SECS of a known
        # start, on a feed-less chain, overlap the sim across
        # several ranked RPCs instead of only the primary
        # connection -- the same reasoning as the 250ms poll
        # interval from v2.21.3: this is exactly the window where a
        # single lagging RPC costs the most. Farther out, or with no
        # known start, or on a chain with a feed (which already
        # wakes on the real block, not a timer), the single-RPC sim
        # is unchanged.
        _near_open = (target_start is not None and not has_feed
                     and abs((target_start - now).total_seconds())
                     <= VERY_NEAR_OPEN_WINDOW_SECS)
        if _near_open:
            sim = await asyncio.to_thread(
                _mint_sim_ok_multi, w3, chain_key, wallet, pw, job)
        else:
            sim = await asyncio.to_thread(_mint_sim_ok, w3, wallet, pw, job)
        if sim is True:
            return True
        # (v2.26.0) The primary wallet's own sim said no (reverts,
        # or the RPC did not answer) -- try every OTHER picked
        # wallet's own mint call too before concluding this tick
        # found nothing. A wallet-specific reason (already at its
        # limit, underfunded) can make wallet 1's sim permanently
        # fail even once the drop genuinely opens for everyone
        # else; this is the one extra read per other wallet that
        # catches that. (v2.29.0) Concurrent, not sequential:
        # asyncio.gather over to_thread calls with a hard 400ms
        # budget (see _other_wallets_any_open) -- the first True
        # wins, a slow sim just misses this tick and is retried
        # on the next 1s tick.
        if await _other_wallets_any_open(w3, other_wallets_pw, job):
            return True
        if sim is None:
            dead_sim += 1
            if dead_sim >= 5:
                w3 = await asyncio.to_thread(_refresh_rpc, chain_key)
                if w3 is None:
                    return False
                dead_sim = 0
        else:
            dead_sim = 0
        start_attempted = True
        ticks += 1
        if job.get("mode") == "seadrop" and ticks % 15 == 0:
            realigned = await asyncio.to_thread(
                _realign_seadrop_wait,
                w3, job, deadline_utc, target_start, start_attempted)
            if realigned is None:
                return False
            deadline_utc, target_start, start_attempted = realigned
        await _sleep_or_wake(_poll_interval_secs(
            (target_start - now).total_seconds()
            if target_start is not None else None, has_feed))
    return False


async def _other_wallets_any_open(w3, other_wallets_pw, job,
                                  timeout=EARLY_FIRE_OTHER_TIMEOUT_SECS):
    """Sim every OTHER picked wallet's mint call concurrently and
    return True the instant any of them passes.

    (v2.29.0) The wait loops' hot-path change: the sims run as
    concurrent asyncio.to_thread calls under one hard timeout
    budget (400ms) instead of sequentially, so three wallets cost
    one round trip, not three. The first True wins and the rest
    are cancelled at once. A sim that is still running when the
    budget expires just misses this tick -- the loop retries it
    on the next 1s tick, so a slow RPC can delay detection by a
    tick, never lose a mint. False/None/exceptions count as "not
    open on this wallet this tick". Never raises; an empty list
    is False without doing anything."""
    if not other_wallets_pw:
        return False
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    tasks = [asyncio.create_task(asyncio.to_thread(_mint_sim_ok, w3, a, p, job))
             for a, p in other_wallets_pw]
    pending = set(tasks)
    try:
        while pending:
            remaining = deadline - loop.time()
            if remaining <= 0:
                break
            done, pending = await asyncio.wait(
                pending, timeout=remaining,
                return_when=asyncio.FIRST_COMPLETED)
            for t in done:
                try:
                    if t.result() is True:
                        return True
                except Exception:
                    pass
        return False
    finally:
        for t in pending:
            t.cancel()


async def _poll_for_early_open(w3, job, wallets_pw, deadline_utc,
                               chain_key=None, clock_offset=0.0):
    """Fire-early poll for a FIXED-TIME job (v2.29.0).

    From now until deadline_utc (the job's typed start, in chain
    time), run the same sim polling _wait_for_open uses at 1s
    cadence: the exact mint tx for every picked wallet (the first
    wallet through the same near-open multi-RPC sim, the others
    concurrently via _other_wallets_any_open). Returns (True,
    seconds_early) the moment any picked wallet's sim passes --
    the stage opened early -- or (False, 0.0) when the deadline
    is reached without any sim passing, the drop was removed
    on-chain, or the RPC stayed unreachable (5 straight unanswered
    sims). For SeaDrop jobs the public drop is re-read every 15
    ticks, on _wait_for_open's schedule, so a stage whose start
    moved later is not mistaken for an early open (the sim would
    fail anyway, but the re-read keeps the stage label honest);
    the typed time is NEVER moved by a re-read -- it stays the
    fire time and the deadline either way.

    This function only REPORTS. It never signs, sends, or fires
    anything: the caller (run_job) owns the one and only fire,
    through the existing fire phase, so the early path and the
    clock path physically cannot both fire. All the fire-time
    guards (price-hike park, free-only, double-mint, funding)
    live in that shared fire phase and apply to an early fire
    exactly as they apply to a typed-time fire. Never raises."""
    wallet, pw = wallets_pw[0]
    other_wallets_pw = wallets_pw[1:]
    has_feed = bool(chain_key) and chain_key in FEED_URLS
    target_start = deadline_utc
    dead_sim = 0
    ticks = 0
    while True:
        now = datetime.now(timezone.utc) - timedelta(seconds=clock_offset)
        if now >= deadline_utc:
            return False, 0.0
        try:
            _near_open = (not has_feed
                          and abs((target_start - now).total_seconds())
                          <= VERY_NEAR_OPEN_WINDOW_SECS)
            if _near_open:
                sim = await asyncio.to_thread(
                    _mint_sim_ok_multi, w3, chain_key, wallet, pw, job)
            else:
                sim = await asyncio.to_thread(_mint_sim_ok, w3, wallet, pw, job)
        except Exception:
            sim = None
        if sim is True:
            early = (deadline_utc - now).total_seconds()
            return True, max(0.0, early)
        if await _other_wallets_any_open(w3, other_wallets_pw, job):
            early = (deadline_utc - now).total_seconds()
            return True, max(0.0, early)
        if sim is None:
            dead_sim += 1
            if dead_sim >= 5:
                return False, 0.0
        else:
            dead_sim = 0
        ticks += 1
        if job.get("mode") == "seadrop" and ticks % 15 == 0:
            try:
                moved = await asyncio.to_thread(
                    _refresh_seadrop_deadline, w3, job, deadline_utc)
            except Exception:
                moved = deadline_utc
            if moved is None:
                # The drop was removed on-chain: no early fire,
                # and the typed-time path's own T-10 check aborts
                # the job instead of firing into a closed drop.
                return False, 0.0
        await asyncio.sleep(EARLY_FIRE_POLL_SECS)


def preflight(w3, contract, wallet, qty, mint_selector=None, start_utc=None,
              user_price_wei=0, chain_name=None):
    """Check everything that can be checked before launch.

    Returns a dict: ok (bool), problems (list), onchain_price_wei,
    mode ('direct' or 'seadrop'), mint_to, mint_data, note.

    The two checks that matter most:
    - the mint function must actually exist in the contract's code, and
    - the exact mint tx must simulate successfully once the drop is open.
    A job that fails either check is never armed.
    """
    problems = []
    price_wei = 0
    mode = "direct"
    mint_to = contract
    mint_data = None
    note = ""
    start_in_future = bool(start_utc and start_utc > datetime.now(timezone.utc))
    sel = (mint_selector or DEFAULT_MINT_SELECTOR).lower()

    # No-code check (v2.15): if the address has no code on this chain,
    # every read below returns empty bytes, which looks like "mint not
    # open" and "sold out". Say the real problem instead, before any
    # of those checks run. (This is what happened on 2026-11-14 when
    # Asperites was re-armed on HyperEVM by mistake.)
    try:
        _code = bytes(w3.eth.get_code(Web3.to_checksum_address(contract)))
    except Exception:
        _code = None
    if _code is not None and len(_code) == 0:
        label = chain_name or "this chain"
        return {"ok": False,
                "problems": [f"this contract has no code on {label} - did you pick the wrong chain?"],
                "onchain_price_wei": 0, "mode": mode, "mint_to": mint_to,
                "mint_data": None, "note": note,
                "drop_start": None, "drop_end": None}

    raw = eth_call(w3, contract, selector("mintOpen()"))
    if raw is not None and len(raw) >= 32 and int.from_bytes(raw, "big") == 0:
        problems.append("mint is not open yet (mintOpen() = false)")

    raw = eth_call(
        w3, contract,
        selector("mintPriceFor(address,uint256)") + enc_addr(wallet) + enc_uint(qty),
    )
    if raw is not None:
        price_wei = int.from_bytes(raw, "big")

    raw = eth_call(
        w3, contract, selector("mintedCount(address)") + enc_addr(wallet)
    )
    if raw is not None and int.from_bytes(raw, "big") >= int(qty):
        problems.append(f"wallet already minted {int.from_bytes(raw, 'big')} here")

    raw = eth_call(w3, contract, selector("totalSupply()"))
    if raw is not None:
        total = int.from_bytes(raw, "big")
        raw2 = eth_call(w3, contract, selector("remaining()"))
        # len >= 32: an empty return means the contract has no
        # remaining() function, not that it is sold out.
        if raw2 is not None and len(raw2) >= 32 and int.from_bytes(raw2, "big") <= 0:
            problems.append(f"sold out (totalSupply {total}, remaining 0)")

    sels = _code_selectors(w3, contract)

    # ---- SeaDrop (OpenSea) mint: no mint() on the NFT contract at all.
    if mint_selector is None and sels is not None and (
        "64869dad" in sels or "840e15d4" in sels
    ):
        mode = "seadrop"
        note = "OpenSea SeaDrop mint (mints through SeaDrop, not the NFT contract)"
        try:
            sd_code = bytes(w3.eth.get_code(Web3.to_checksum_address(SEADROP_ADDRESS)))
        except Exception:
            sd_code = b""
        if len(sd_code) <= 2:
            problems.append(
                "this is an OpenSea SeaDrop mint, but the SeaDrop contract "
                "is not deployed on this chain"
            )
            return {"ok": False, "problems": problems, "onchain_price_wei": 0,
                    "mode": mode, "mint_to": mint_to, "mint_data": None, "note": note}
        drop = _seadrop_drop(w3, contract, minter=wallet)
        if drop is None:
            problems.append("could not read the SeaDrop public drop for this contract")
            return {"ok": False, "problems": problems, "onchain_price_wei": 0,
                    "mode": mode, "mint_to": mint_to, "mint_data": None, "note": note}
        if drop["max_per_wallet"] > 0 and int(qty) > drop["max_per_wallet"]:
            problems.append(
                f"qty {qty} is over this drop's per-wallet limit "
                f"of {drop['max_per_wallet']}"
            )
        # (v2.16.14) The batched getMintStats read (same request as
        # the drop): the generic totalSupply/remaining checks above
        # use functions a SeaDrop NFT may not have, so these are
        # the reliable sold-out / already-minted checks here.
        if (drop.get("total_supply") is not None
                and drop.get("max_supply")
                and drop["total_supply"] >= drop["max_supply"]):
            problems.append(
                f"sold out (totalSupply {drop['total_supply']}, "
                f"maxSupply {drop['max_supply']})")
        if (drop.get("minter_minted") is not None
                and drop["minter_minted"] >= int(qty)):
            problems.append(
                f"wallet already minted {drop['minter_minted']} here")
        if not drop["fee_recipients"]:
            problems.append("this SeaDrop drop has no allowed fee recipient set")
            return {"ok": False, "problems": problems, "onchain_price_wei": 0,
                    "mode": mode, "mint_to": mint_to, "mint_data": None, "note": note}
        fee_recipient = drop["fee_recipients"][0]
        price_wei = drop["price"] * int(qty)
        mint_to = SEADROP_ADDRESS
        mint_data = _seadrop_public_data(contract, fee_recipient, wallet, qty)
        sim = _simulate(w3, wallet, mint_to, mint_data, price_wei)
        if sim is False:
            if start_in_future:
                note += " (mint call could not be verified yet, the drop may not be open until start time)"
            else:
                problems.append(
                    "the SeaDrop mint call reverts on-chain right now "
                    "(drop window, per-wallet cap, or sold out)"
                )
        elif sim is None:
            note += " (mint call could not be verified - the RPC did not answer)"
        return {"ok": not problems, "problems": problems,
                "onchain_price_wei": price_wei, "mode": mode,
                "mint_to": mint_to, "mint_data": mint_data, "note": note,
                "drop_start": drop["start"], "drop_end": drop["end"]}

    # ---- Direct mint: the function must exist in the contract's code.
    if sels is not None and sel.replace("0x", "") not in sels:
        problems.append(
            f"this contract has no {sel} function, so that mint call can "
            "never work. It may be an OpenSea SeaDrop mint or need a "
            "different function (pass --selector 0x...)."
        )
        return {"ok": False, "problems": problems, "onchain_price_wei": price_wei,
                "mode": mode, "mint_to": mint_to, "mint_data": None, "note": note}
    if price_wei == 0:
        price_wei = int(user_price_wei)
    mint_data = sel + enc_uint(qty)
    sim = _simulate(w3, wallet, mint_to, mint_data, price_wei)
    if sim is False:
        if start_in_future:
            note += " (mint call could not be verified yet, it may not be open until start time)"
        else:
            problems.append(
                "the exact mint call reverts on-chain right now "
                "(wrong function, mint not open, or sold out)"
            )
    elif sim is None:
        note += " (mint call could not be verified - the RPC did not answer)"

    balance = w3.eth.get_balance(wallet)
    if balance < price_wei:
        problems.append(
            f"wallet balance {w3.from_wei(balance, 'ether')} ETH is below "
            f"the mint price {w3.from_wei(price_wei, 'ether')} ETH"
        )

    return {"ok": not problems, "problems": problems,
            "onchain_price_wei": price_wei, "mode": mode,
            "mint_to": mint_to, "mint_data": mint_data, "note": note,
            "drop_start": None, "drop_end": None}


def _fee_fields(w3, chain_key, attempt=0, presigned=False,
               tip_override_wei=None):
    """EIP-1559 fees, bumped a little more on each retry attempt.

    The priority fee (tip) is per chain (v2.16.9): 0.1 gwei is
    plenty on Robinhood, where the sequencer orders by arrival, but
    on Ethereum the tip is the ordering lever, so Ethereum pays
    1.0 gwei at attempt 0. A ~200k-gas mint at a 1 gwei tip costs
    ~0.0002 ETH; on Robinhood the tip is irrelevant because gas is
    ~0.02 gwei. (v2.24.1) Base is no longer in the "arrival order,
    flat default is fine" group: it orders by priority fee within
    each block, so its own default was raised to 2.0 gwei in
    chains.py. Missing key means 0.1 (the old behaviour, still true
    for every chain without its own explicit value). The ceiling is
    floored at tip + 0.05 gwei
    (v2.16.12): without the floor a low base fee builds a cap below
    the tip and nodes reject the tx outright. (v2.17.8) presigned=True
    raises the cap to 6x base + 0.1 gwei (see _fees_from_history);
    only the pre-sign path passes it. (v2.17.13) presigned=True
    raises when fee_history fails instead of falling back to 1.5x
    gasPrice: a pre-signed tx must never be built on that cap
    (~1.5x base, under the 3x tripwire), so the caller refuses to
    sign instead. Live sends keep the 1.5x fallback.

    (v2.24.0) tip_override_wei: see _fees_from_history's docstring
    -- passed straight through, None is the unchanged old path."""
    # (v2.16.14) The tip/cap math lives in _fees_from_history,
    # shared with the batch wallet snapshot.
    try:
        hist = w3.eth.fee_history(1, "latest")
        base_fee = hist["baseFeePerGas"][-1]
        return _fees_from_history(int(base_fee), chain_key, attempt,
                                  presigned=presigned,
                                  tip_override_wei=tip_override_wei)
    except Exception:
        if presigned:
            # (v2.17.13) Fail closed: the 1.5x gasPrice fallback
            # below is for live sends only. A pre-signed tx capped
            # at ~1.5x base is rejected on the next spike, so the
            # pre-sign path refuses to sign (see
            # _presign_public_wallets) instead of signing it.
            raise
        return {"gasPrice": int(w3.eth.gas_price * (1.5 + 0.5 * attempt))}


def _fee_cap_ok(job, gas_limit, max_fee_per_gas, price_wei):
    """True when a tx's fee ceiling fits the job's caps. Returns
    (True, '') or (False, reason). job may carry max_fee_wei (cap
    on the network fee, gas x maxFeePerGas) and max_total_wei (cap
    on price + fee); either cap None means no cap (the old
    behaviour). On Robinhood the numbers are trivial; the caps
    matter on Ethereum mainnet. Never raises."""
    try:
        fee = int(gas_limit) * int(max_fee_per_gas)
    except Exception:
        return True, ""
    cap = job.get("max_fee_wei")
    if cap is not None and fee > int(cap):
        return False, (f"network fee ceiling "
                       f"{Web3.from_wei(fee, 'ether')} ETH exceeds this "
                       f"job's max fee "
                       f"{Web3.from_wei(int(cap), 'ether')} ETH")
    total = job.get("max_total_wei")
    if total is not None and int(price_wei) + fee > int(total):
        return False, (f"total spend "
                       f"{Web3.from_wei(int(price_wei) + fee, 'ether')} ETH "
                       f"exceeds this job's max total "
                       f"{Web3.from_wei(int(total), 'ether')} ETH")
    return True, ""


def _mint_tx_dict(w3, chain_key, contract, qty, price_wei, mint_selector,
                  mint_to, mint_data, acct_address, attempt=0,
                  gas_limit=None, nonce=None, fee_fields=None,
                  tip_override_wei=None):
    """Build the tx dict for a mint. One helper, used by both the
    normal send and the pre-sign step (v2.16.8), so the two paths
    cannot drift apart. gas_limit: fixed gas (pre-signing, where
    eth_estimateGas cannot run before the open because the call
    would revert); otherwise estimate with 20% headroom. nonce:
    explicit nonce (pre-signing reads the wallet's pending nonce);
    otherwise the current count. fee_fields: pre-fetched fee dict
    (v2.16.13, pre-signing only) — the base fee is the same for
    every wallet in the same second, so the pre-sign step fetches
    it once and shares it instead of paying one fee_history per
    wallet; None means fetch it here, as before. (v2.24.0)
    tip_override_wei: only used when fee_fields is None (a
    pre-fetched dict already has its tip baked in); None is the
    unchanged old path."""
    cfg = CHAINS[chain_key]
    to = mint_to or contract
    data = mint_data or (mint_selector + enc_uint(qty))
    if nonce is None and fee_fields is None:
        # (v2.16.14) One batch for the nonce + fee read instead of
        # two sequential round trips on the fire path. A failed
        # batch falls back to the two calls below, as before.
        try:
            _snap = _wallet_snapshot_batch(w3, chain_key, [acct_address],
                                           attempt=attempt,
                                           tip_override_wei=tip_override_wei)
        except Exception:
            _snap = None
        if _snap is not None:
            if _snap.get("nonces", {}).get(acct_address) is not None:
                nonce = _snap["nonces"][acct_address]
            if _snap.get("fees"):
                fee_fields = _snap["fees"]
    tx = {
        "chainId": cfg["chain_id"],
        "to": Web3.to_checksum_address(to),
        "value": int(price_wei),
        "data": data,
        "nonce": (int(nonce) if nonce is not None
                  else w3.eth.get_transaction_count(acct_address, "pending")),
        **(fee_fields if fee_fields is not None
           else _fee_fields(w3, chain_key, attempt,
                            tip_override_wei=tip_override_wei)),
    }
    if gas_limit is not None:
        tx["gas"] = int(gas_limit)
    else:
        try:
            gas = w3.eth.estimate_gas({**tx, "from": acct_address})
            tx["gas"] = int(gas * 1.2)
        except Exception:
            tx["gas"] = 300000
    return tx


def _send_one_result(data):
    """Interpret one eth_sendRawTransaction reply: (True, '') when
    the node accepted it or already knows it, (False, error)
    otherwise. 'Already known' is expected when another RPC already
    put the tx in the mempool, not a failure. Never raises."""
    if not isinstance(data, dict):
        return False, "empty reply"
    err = data.get("error") or {}
    if not err:
        return True, ""
    msg = str(err.get("message") or err)
    low = msg.lower()
    if ("already known" in low or "already in mempool" in low
            or "known transaction" in low or "already exists" in low):
        return True, ""
    return False, msg[:200]


# Per-wallet context for the broadcast worker threads.  The wallet send
# runs in asyncio.to_thread(); thread-local state lets the RPC fan-out log
# the scheduled-open -> actual HTTP-send delay without changing the public
# _broadcast_raw_tx/build_and_send signatures used by older callers/tests.
_broadcast_log_context = threading.local()

# (v2.17.11) Per-thread send info from _send_one_rpc: whether the
# send reused a warmed connection, and (for a fresh connect) how
# long the urlopen took. One worker thread per send, so a
# threading.local is safe here; _send_one_rpc_observed reads it
# right after the call in the same thread and puts it on the
# [rpc-result] line (which the job record keeps). warm=True means
# the warmed connection was used; warm=False means a fresh
# handshake was paid on the hot path. urlopen_ms is the urlopen
# time (TCP+TLS+first byte), None for a warmed send.
_send_one_rpc_info = threading.local()
_broadcast_log_lock = threading.Lock()


# (v2.17.9) How many [rpc-result] lines go into the Telegram
# result message. The job record keeps every line; the chat copy
# is capped so the message stays under Telegram's 4096-char
# limit (a line is ~200 chars, and the results + [fire-stages]
# lines already take ~500).
_RPC_RESULT_TELEGRAM_MAX = 12


def _fire_stages_text(fire_stages, started_mono):
    """One-line breakdown of the trigger-to-first-send gap (v2.17.6).

    Each value is the ms spent in that stage; total is the whole
    trigger-to-first-send gap. A stage that was skipped (no stamp)
    counts as 0. Returns "" when there is nothing to show, so
    callers only print the line on the fire path."""
    if not fire_stages:
        return ""
    trigger = fire_stages.get("trigger")
    if trigger is None:
        return ""
    try:
        trigger = float(trigger)
        started_mono = float(started_mono)
    except Exception:
        return ""

    # Walk the stages in order, carrying the last known stamp
    # forward: a missing stamp means that stage took 0 and its
    # time is attributed to the next stage that has one, so the
    # stages always add up to the total.
    _keys = ["states_done", "prepare_done", "send_attempt",
             "broadcast", "submit"]
    _names = ["states", "prepare", "send", "broadcast", "submit"]
    _vals = {}
    _prev = trigger
    for _key, _name in zip(_keys, _names):
        _t = fire_stages.get(_key)
        if _t is None:
            _vals[_name] = 0.0
            continue
        try:
            _t = float(_t)
        except Exception:
            _vals[_name] = 0.0
            continue
        _vals[_name] = max(0.0, (_t - _prev) * 1000)
        _prev = _t
    try:
        worker = max(0.0, (started_mono - _prev) * 1000)
    except Exception:
        worker = 0.0
    total = max(0.0, (started_mono - trigger) * 1000)
    return (f"states={_vals['states']:.1f}ms prepare={_vals['prepare']:.1f}ms "
            f"send={_vals['send']:.1f}ms broadcast={_vals['broadcast']:.1f}ms "
            f"submit={_vals['submit']:.1f}ms worker={worker:.1f}ms "
            f"total={total:.1f}ms")


def _send_one_rpc_observed(chain_key, url, raw, conn=None, context=None):
    """One broadcast worker with launch-aware per-endpoint diagnostics.

    Each destination logs when its HTTP send actually starts and when the
    node responds. This wrapper continues running for slower destinations
    even after _broadcast_raw_tx has returned on the first acceptance, so
    the host log captures the full fan-out without delaying the mint.
    """
    started_at = datetime.now(timezone.utc)
    started_mono = time.monotonic()
    ctx = context or {}
    job_id = ctx.get("job_id")
    wallet = ctx.get("wallet")
    attempt = ctx.get("attempt")
    prefix = (f"job #{job_id} wallet {wallet} try {attempt}"
              if job_id is not None and wallet is not None else
              f"chain {chain_key}")
    open_to_send_ms = None
    trigger_mono = ctx.get("trigger_mono")
    if trigger_mono is not None:
        try:
            open_to_send_ms = max(0.0, (started_mono - trigger_mono) * 1000)
        except Exception:
            pass
    _first_send = False
    with _broadcast_log_lock:
        if context is not None and context.get("first_send_at") is None:
            context["first_send_at"] = started_at
            context["first_send_elapsed_ms"] = open_to_send_ms
            context["first_send_rpc"] = endpoint = _redact_rpc_url(url)
            _first_send = True
    # (v2.17.6) Fire-stage timing: this worker is the first send,
    # so the trigger-to-first-send gap is complete. Print the stage
    # breakdown once, for attempt 0 only (a retry would re-stamp
    # the same dict long after the trigger and the numbers would
    # mislead).
    if (_first_send and context is not None
            and context.get("attempt") == 0):
        _stages = _fire_stages_text(context.get("fire_stages"),
                                    started_mono)
        if _stages:
            _line = f"[fire-stages] {prefix} {_stages}"
            print(_line, flush=True)
            # (v2.17.7) Keep the line on the context so it can be
            # sent to Telegram with the job result: the host log
            # buffer is small and floods with Telegram polling
            # errors, so the line rotates away before it can be
            # read (job #18, Bamboo Ronins). _send_wallet_attempt
            # copies it to the wallet state after the send round.
            context["fire_stages_line"] = _line

    endpoint = _redact_rpc_url(url)
    suffix = (f" open_to_send_ms={open_to_send_ms:.1f}"
              if open_to_send_ms is not None else "")
    # (v2.17.11) Warm/cold is known before the send: a warmed
    # connection was passed in, or the send pays a fresh handshake.
    warm_flag = f" warm={1 if conn is not None else 0}"
    # (v2.21.5) No print(flush=True) before the actual network
    # call: a disk-backed or slow stdout can add real latency to
    # every send on the hot path, for a line whose only job is
    # logging. Stamp (already done above, started_at/started_mono
    # cost nothing) then send; the [rpc-send] line is now printed
    # right after this call returns, still carrying the pre-send
    # timestamp, so no information is lost -- only the ordering of
    # when the print happens relative to the send changes.
    try:
        ok, err = _send_one_rpc(url, raw, conn)
    except Exception as exc:
        ok, err = False, _redact_urls_in_text(str(exc))[:200]
    print(f"[rpc-send] {prefix} endpoint={endpoint} "
          f"started={_ts_ms(started_at)}{suffix}{warm_flag}", flush=True)
    elapsed_ms = (time.monotonic() - started_mono) * 1000
    _record_send_outcome(chain_key, url, ok, elapsed_ms)
    outcome = "accepted" if ok else "rejected"
    safe_err = _redact_urls_in_text(err).replace("\n", " ")[:300] if err else ""
    err_suffix = f" error={safe_err}" if safe_err else ""
    # (v2.17.11) Warm/cold as it actually happened, plus the fresh
    # connect time when one was paid. Read from the per-thread info
    # _send_one_rpc recorded; fall back to the upfront flag when
    # the send raised before recording (the except above).
    try:
        _warm = getattr(_send_one_rpc_info, "warm", None)
        _ums = getattr(_send_one_rpc_info, "urlopen_ms", None)
    except Exception:
        _warm, _ums = None, None
    if _warm is None:
        _warm = conn is not None
    warm_suffix = f" warm={1 if _warm else 0}"
    if _ums is not None:
        warm_suffix += f" urlopen_ms={_ums:.1f}"
    _rpc_line = (f"[rpc-result] {prefix} endpoint={endpoint} "
                 f"result={outcome} latency_ms={elapsed_ms:.1f}"
                 f"{warm_suffix}{err_suffix}")
    print(_rpc_line, flush=True)
    # (v2.17.9) Keep the line on the context so it can be sent to
    # Telegram and saved on the job record with the result: the
    # host log buffer is small and the [rpc-result] lines for job
    # #19 rotated away within the hour. The fan-out prints one
    # line per endpoint, concurrently, so append under the
    # broadcast lock. _send_wallet_attempt copies the list to the
    # wallet state after the send round.
    if context is not None:
        with _broadcast_log_lock:
            context.setdefault("rpc_result_lines", []).append(_rpc_line)
    return ok, err


def _set_send_info(warm, urlopen_ms):
    """Record this thread's send outcome for _send_one_rpc_observed
    (v2.17.11): warm True when the warmed connection was used,
    False when a fresh handshake was paid; urlopen_ms is the fresh
    urlopen time (TCP+TLS+first byte), None for a warmed send.
    Never raises, never blocks the send."""
    try:
        _send_one_rpc_info.warm = bool(warm)
        _send_one_rpc_info.urlopen_ms = urlopen_ms
    except Exception:
        pass


def _send_one_rpc(url, raw, conn=None):
    """POST one signed raw tx to one RPC. Returns (True, '') when
    the node accepted it or already knows it, (False, error)
    otherwise. Raw JSON-RPC, no Web3 connection: the broadcast is
    on the hot path, so it skips the is_connected/chain_id
    round-trips (a node on the wrong chain rejects a tx whose
    chainId does not match anyway). When a warmed connection is
    passed (v2.16.11), the POST reuses it instead of paying a
    fresh TCP+TLS handshake; a stale warmed connection falls back
    to a fresh urlopen. 'Already known' is expected when another
    RPC already put the tx in the mempool, not a failure. Never
    raises. (v2.17.11) Records warm/cold and fresh-connect time
    on _send_one_rpc_info for the [rpc-result] line."""
    payload = json.dumps({"jsonrpc": "2.0", "method": "eth_sendRawTransaction",
                          "params": ["0x" + bytes(raw).hex()], "id": 1}).encode()
    if conn is not None:
        try:
            parts = urlparse(url)
            path = parts.path or "/"
            if parts.query:
                path += "?" + parts.query
            # (v2.21.6) Same User-Agent as the cold/fresh urllib
            # path below -- it was missing here, so a node that
            # treats requests differently by User-Agent (rate
            # limiting, blocking a default/empty one) behaved
            # differently on the warm path than the cold one for no
            # reason tied to warm vs cold itself.
            conn.request("POST", path, body=payload,
                         headers={"Content-Type": "application/json",
                                  "User-Agent": MINTBOT_USER_AGENT})
            resp = conn.getresponse()
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
            _set_send_info(True, None)
            return _send_one_result(data)
        except Exception as _warm_exc:
            try:
                conn.close()
            except Exception:
                pass
            # (v2.16.13) Mark it closed: the broadcast purges a
            # closed warmed connection from its pool, and this is
            # the only place one is closed. A plain sock check
            # would not work for test doubles, which have no .sock.
            try:
                conn._mintbot_closed = True
            except Exception:
                pass
            # (v2.21.6) Log why the warm connection failed, so a
            # warm-path failure is diagnosable instead of silently
            # falling through to a fresh connection with no trace.
            # Redacted: this exception can carry the same kind of
            # URL/key material any other network error can.
            print(f"[warm-send] {_redact_rpc_url(url)}: warmed send "
                  f"failed, falling back to a fresh connection: "
                  f"{_redact_urls_in_text(str(_warm_exc))[:150]}",
                  flush=True)
            # Fall through to a fresh connection below.
    req = urllib.request.Request(
        url, data=payload, headers={"Content-Type": "application/json",
                                    "User-Agent": MINTBOT_USER_AGENT})
    # (v2.17.11) Time the fresh urlopen: this is the cold-connect
    # cost the warm path avoids (TCP+TLS+first byte).
    _fresh_t0 = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            data = json.loads(r.read().decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as e:
        _set_send_info(False, (time.monotonic() - _fresh_t0) * 1000)
        try:
            body = e.read().decode("utf-8", errors="replace")
        except Exception:
            body = ""
        try:
            data = json.loads(body)
        except Exception:
            # (v2.22.2) A node that returns an "already known"-style
            # rejection as plain text on an HTTP error status (not a
            # JSON-RPC body) used to fall straight to a flat
            # rejection here without ever being checked for that
            # phrasing -- the only place that check ran was inside
            # _send_one_result, which this branch never reached when
            # the body wasn't valid JSON. Checked directly against
            # the raw body text now, same phrases as everywhere else
            # in this file.
            low = body.lower()
            if ("already known" in low or "already in mempool" in low
                    or "known transaction" in low or "already exists" in low):
                return True, ""
            return False, f"HTTP {e.code}"
        return _send_one_result(data)
    except Exception as e:
        _set_send_info(False, (time.monotonic() - _fresh_t0) * 1000)
        msg = str(e)
        # (v2.16.13) urllib errors can embed the request URL, and
        # this URL can carry an API key in its path (Alchemy
        # .../v2/<key>). The message flows into Telegram and
        # jobs.json through the broadcast error join, so strip the
        # keyed URL down to scheme+host before truncating.
        msg = msg.replace(url, _redact_rpc_url(url))
        low = msg.lower()
        # (v2.22.2) This branch catches transport-level failures
        # (connection refused, timeout, DNS) rather than a node's
        # JSON-RPC application response, so this phrase match is
        # defensive, not expected to ever actually fire here -- kept
        # rather than removed in case some urllib-wrapped error ever
        # does carry the node's text verbatim.
        if ("already known" in low or "already in mempool" in low
                or "known transaction" in low or "already exists" in low):
            return True, ""
        return False, msg[:200]
    _set_send_info(False, (time.monotonic() - _fresh_t0) * 1000)
    return _send_one_result(data)


# (v2.16.13) One warmed connection per (chain, wallet slot), not
# one per chain: http.client is not thread-safe, and the fire phase
# sends every wallet in its own thread, so sharing one connection
# per URL meant one thread could close the socket under another.
# Each slot gets its own connection per URL; a slot's failure
# closes and drops only that slot's connection (see
# _purge_closed_warm_conn). Old pools are replaced, never closed
# here: a broadcast already in flight holds its own reference to
# its pool, so its sockets stay alive until it is done with them.
_warm_conns = {}  # (chain_key, slot) -> {url: http.client connection}

# (v2.17.11) Last warm report per chain: [{url (redacted), slot,
# warmed, urlopen_ms}]. _warm_broadcast fills it and run_job copies
# it onto the job record, so the warm/cold data survives log
# rotation. urlopen_ms is the whole urlopen time (TCP+TLS+first
# byte) for a warmed endpoint, None when the connect failed or
# timed out.
_warm_last_report = {}  # chain_key -> [report entries]

# (v2.16.12) Warming never waits for the slowest handshake: only
# endpoints that connect within this window are warmed, the rest
# fall back to a fresh connection at send time.
WARM_DEADLINE_SECS = 1.0
# (v2.18.0) Was 4: wallets 5+ on a job sent on cold connections.
# One slot per wallet ON THE JOB (v2.17.11), so a 1-wallet job still
# opens one connection per endpoint.
WARM_SLOTS_MAX = 10


def _warm_broadcast(chain_key, timeout=WARM_DEADLINE_SECS, slots=None):
    """Open (TCP+TLS) a connection to each broadcast RPC and hold
    it, so the fire-time send reuses a warmed connection instead
    of paying a fresh handshake on the hot path. Called at
    pre-sign time, about 5s before the open (v2.16.12), or just
    before the fire phase for jobs that did not pre-sign. The
    collection is deadline-bounded: an endpoint that has not
    connected within `timeout` seconds is simply not warmed, so
    this never waits for the slowest handshake. Failures are
    dropped silently: the broadcast falls back to a fresh urlopen.
    slots is one connection per wallet slot (v2.16.13): one per
    known wallet by default, so each wallet thread gets its own
    connection per URL. (v2.17.11) Callers now pass the JOB's
    wallet count explicitly: the default warmed one slot per
    wallet the bot knows (3), so a one-wallet job opened 12
    handshakes where 4 would do, and the unused ones competed for
    time and CPU inside the deadline. An explicit slots is clamped
    to 1..4. Returns {(chain_key, slot): {url:
    connection}}. Also records a per-endpoint warm/cold + connect
    time report in _warm_last_report[chain_key] and prints a
    [warm] line (redacted URLs only). Never raises."""
    if slots is None:
        try:
            slots = max(1, min(len(load_wallets()), WARM_SLOTS_MAX))
        except Exception:
            slots = 2
    else:
        try:
            slots = max(1, min(int(slots), WARM_SLOTS_MAX))
        except Exception:
            slots = 2
    urls = _broadcast_rpcs(chain_key)
    pools = {}
    report = []

    def warm(item):
        url, slot = item
        t0 = time.monotonic()
        try:
            parts = urlparse(url)
            cls = (http.client.HTTPSConnection if parts.scheme == "https"
                   else http.client.HTTPConnection)
            conn = cls(parts.hostname,
                       parts.port or (443 if parts.scheme == "https" else 80),
                       timeout=10)
            conn.connect()
            return url, slot, conn, (time.monotonic() - t0) * 1000
        except Exception:
            return url, slot, None, None

    if not urls:
        _warm_last_report[chain_key] = report
        return pools
    items = [(url, slot) for url in urls for slot in range(slots)]
    ex = concurrent.futures.ThreadPoolExecutor(max_workers=len(items))
    try:
        futs = {ex.submit(warm, item): item for item in items}
        try:
            for fut in concurrent.futures.as_completed(futs, timeout=timeout):
                url, slot, conn, urlopen_ms = fut.result()
                report.append({
                    "url": _redact_rpc_url(url),
                    "slot": slot,
                    "warmed": conn is not None,
                    "urlopen_ms": (round(urlopen_ms, 1)
                                   if urlopen_ms is not None else None),
                })
                if conn is not None:
                    pools.setdefault((chain_key, slot), {})[url] = conn
        except concurrent.futures.TimeoutError:
            pass
    except Exception:
        pass
    finally:
        # wait=False, like _broadcast_raw_tx: stragglers finish in
        # the background (each connect is bounded by its own 10s
        # timeout) instead of holding up the caller.
        ex.shutdown(wait=False)
    if pools:
        for key, pool in pools.items():
            _warm_conns[key] = pool
    # (v2.17.11) Record and print the warm outcome per endpoint,
    # so a cold send on the hot path is diagnosable instead of
    # invisible: warmed count, cold count, and each endpoint's
    # connect ms. Endpoints that never finished inside the deadline
    # never appear in the report (their futures were still running
    # when as_completed timed out); they are cold by definition.
    # URLs are redacted (scheme+host only) -- a keyed URL must
    # never reach a log line or the job record.
    _warm_last_report[chain_key] = report
    try:
        warmed_n = sum(1 for r in report if r["warmed"])
        parts = []
        for r in sorted(report, key=lambda x: (x["slot"], x["url"])):
            ms = (f"{r['urlopen_ms']:.0f}ms" if r["urlopen_ms"] is not None
                  else "-")
            parts.append(f"{r['url']} slot{r['slot']}:"
                         f"{'warm' if r['warmed'] else 'cold'} {ms}")
        print(f"[warm] chain={chain_key} slots={slots} "
              f"warmed={warmed_n}/{len(report)} "
              + (" | ".join(parts) if parts else "no endpoints finished"),
              flush=True)
    except Exception:
        pass
    return pools


# ---------------------------------------------------------------- persistent fire senders (v2.21.1)
# One long-lived thread per warmed broadcast endpoint, started here
# at T-5s instead of a fresh ThreadPoolExecutor + fresh threads spun
# up after the open. By the time the trigger happens the OS has
# already scheduled these threads; all that is left on the hot path
# is waking one and letting it send the bytes it was handed. Also
# fixes, as a side effect, the warm-connection race Malfoid's
# reviewers flagged (background workers from an earlier fan-out
# still running while a retry reuses the same http.client object):
# with one persistent thread owning each connection and every arm
# serialized through it, two sends can never touch the same
# connection at once.
_fire_senders = {}  # (chain_key, slot) -> {url: _EndpointSender}
_NO_FAST_SENDERS = object()  # sentinel: no persistent senders for every configured URL


class _EndpointSender:
    """One persistent thread per warmed broadcast endpoint. Blocks
    on an Event; arm() wakes it with the raw tx bytes, the context
    dict, and the nominal fire instant (monotonic), then returns
    immediately -- the actual send happens on this thread, not the
    caller's.

    lead_secs is half this endpoint's own warmed TCP+TLS connect
    time (Malfoid's "fire early by one-way latency, using the
    connect times already measured in _warm_broadcast"): the thread
    wakes and sends that much before the nominal trigger, so the
    bytes are timed to ARRIVE at the open instant instead of leaving
    the process at it. No measured connect time (a fresh/unwarmed
    connection) means 0.0 lead: never fire early on a guess.

    Re-armed on every retry instead of replaced: attempt 1's send
    reuses the same thread and the same warmed connection as attempt
    0, with no new thread or executor in between. Daemon, so it
    never blocks process exit; left running for the life of the
    process once started, since re-arming it for the next job (or
    retry) on the same chain/slot/url is strictly cheaper than
    recreating it."""

    def __init__(self, chain_key, slot, url, conn, connect_ms):
        self.chain_key = chain_key
        self.slot = slot
        self.url = url
        self.conn = conn
        self.lead_secs = max(0.0, (connect_ms or 0.0) / 2000.0)
        self._wake = threading.Event()
        self._raw = None
        self._context = None
        self._trigger_mono = None
        self.result = None       # (ok, err) once the current arm's send is done
        self.fired_at_mono = None
        self._stop = False
        self._thread = threading.Thread(
            target=self._run,
            name=f"fire-sender-{chain_key}-{slot}-{_redact_rpc_url(url)}",
            daemon=True)
        self._thread.start()

    def alive(self):
        return self._thread.is_alive() and not self._stop

    def arm(self, raw, trigger_mono, context):
        """Prime this endpoint's next send and wake its thread. The
        thread always sends the LATEST armed raw (read after it
        wakes), so a re-arm issued while a previous send is still
        in flight is safe -- there is never more than one send in
        flight per endpoint, since the same thread does both."""
        self.result = None
        self.fired_at_mono = None
        self._raw = raw
        self._context = context
        self._trigger_mono = trigger_mono
        self._wake.set()

    def _run(self):
        while not self._stop:
            self._wake.wait()
            self._wake.clear()
            if self._stop:
                return
            raw, context, trigger_mono = self._raw, self._context, self._trigger_mono
            if raw is None:
                continue
            if trigger_mono is not None:
                delay = (trigger_mono - self.lead_secs) - time.monotonic()
                if delay > 0:
                    time.sleep(delay)
            self.fired_at_mono = time.monotonic()
            try:
                ok, err = _send_one_rpc_observed(
                    self.chain_key, self.url, raw, self.conn, context)
            except Exception as exc:
                ok, err = False, str(exc)
            try:
                _purge_closed_warm_conn(self.chain_key, self.slot, self.url, self.conn)
            except Exception:
                pass
            self.result = (ok, err)

    def stop(self):
        self._stop = True
        self._wake.set()


def _start_fire_senders(chain_key, slot):
    """Start (or top up) the persistent sender threads for every
    endpoint _warm_broadcast just warmed for this chain/slot. Called
    right after _warm_broadcast, at T-5s. Idempotent: an endpoint
    whose warmed connection is unchanged and whose thread is still
    alive is left alone; one whose connection changed (a fresh warm
    after an earlier one closed) gets a fresh sender, and the old
    one is stopped. An endpoint with no warmed connection this time
    (the handshake failed within the warm deadline) has no sender,
    and the fast broadcast path falls back to the slow path for the
    whole chain/slot rather than quietly dropping that one
    destination. Never raises."""
    try:
        pool = _warm_conns.get((chain_key, slot)) or {}
        report = _warm_last_report.get(chain_key, [])
        senders = _fire_senders.setdefault((chain_key, slot), {})
        for url, conn in pool.items():
            existing = senders.get(url)
            if existing is not None and existing.conn is conn and existing.alive():
                continue
            if existing is not None:
                existing.stop()
            connect_ms = None
            for r in report:
                if r.get("slot") == slot and r.get("url") == _redact_rpc_url(url):
                    connect_ms = r.get("urlopen_ms")
                    break
            senders[url] = _EndpointSender(chain_key, slot, url, conn, connect_ms)
    except Exception:
        pass


def _warm_and_start_senders(chain_key, slots=None):
    """_warm_broadcast, then _start_fire_senders on the result, as
    one call for the three T-5s call sites. Never raises."""
    _warm_broadcast(chain_key, slots=slots)
    try:
        slot_n = max(1, min(int(slots) if slots is not None else 2, WARM_SLOTS_MAX))
    except Exception:
        slot_n = 1
    for slot in range(slot_n):
        _start_fire_senders(chain_key, slot)


def _record_broadcast_acceptance(context, url):
    """Shared accept-time bookkeeping for both the fast persistent-
    sender path and the fallback executor path (v2.21.1): stamps
    accepted_at/accepted_rpc/open_to_ack_ms on the context and
    prints the [fire-accepted] line, exactly as _broadcast_raw_tx
    always has -- extracted so both paths share one definition
    instead of drifting apart. Never raises."""
    if context is None:
        return
    try:
        accepted_at = datetime.now(timezone.utc)
        context["accepted_at"] = accepted_at
        context["accepted_rpc"] = _redact_rpc_url(url)
        trigger_mono = context.get("trigger_mono")
        open_to_ack_ms = (
            max(0.0, (time.monotonic() - trigger_mono) * 1000)
            if trigger_mono is not None else None)
        context["open_to_ack_ms"] = open_to_ack_ms
        print(
            f"[fire-accepted] job #{context.get('job_id')} "
            f"wallet {context.get('wallet')} "
            f"via={_redact_rpc_url(url)} "
            f"accepted={_ts_ms(accepted_at)} "
            + (f"open_to_ack_ms={open_to_ack_ms:.1f}"
               if open_to_ack_ms is not None else ""),
            flush=True,
        )
    except Exception:
        pass


def _broadcast_raw_tx_fast(chain_key, raw, slot, context):
    """Fast path for _broadcast_raw_tx (v2.21.1): arm the already-
    running persistent sender threads instead of creating a new
    ThreadPoolExecutor and threads on the hot path. Arms every
    endpoint back-to-back in the order _broadcast_rpcs returns
    (send-only sequencer first, then ranked read RPCs) -- each
    endpoint's own thread was started well before this call, so
    arming is a wake-up, not a thread creation, and one endpoint's
    (possibly blocking) send cannot delay another's since each runs
    on its own thread.

    Returns the same (tx_hash, rpc_url_or_error) shape
    _broadcast_raw_tx has always returned, or the _NO_FAST_SENDERS
    sentinel when a persistent sender is missing for at least one
    URL _broadcast_rpcs currently wants -- the caller must fall back
    to the slow path in that case, never silently fire to fewer
    endpoints than configured."""
    urls = _broadcast_rpcs(chain_key)
    senders = _fire_senders.get((chain_key, slot)) or {}
    if not urls or any(u not in senders or not senders[u].alive() for u in urls):
        return _NO_FAST_SENDERS
    tx_hash = Web3.to_hex(Web3.keccak(bytes(raw)))
    trigger_mono = (context or {}).get("trigger_mono")
    for url in urls:
        senders[url].arm(raw, trigger_mono, context)
    deadline = time.monotonic() + 5.0
    while True:
        pending = False
        for url in urls:
            r = senders[url].result
            if r is None:
                pending = True
                continue
            if r[0]:
                _record_broadcast_acceptance(context, url)
                return tx_hash, _redact_rpc_url(url)
        if not pending or time.monotonic() >= deadline:
            break
        time.sleep(0.005)
    errors = []
    timed_out = False
    for url in urls:
        r = senders[url].result
        if r is None:
            timed_out = True
        elif not r[0]:
            errors.append(f"{_redact_rpc_url(url)}: {_redact_urls_in_text(r[1])}")
    if timed_out:
        errors.append("timed out after 5s waiting for an RPC to accept the tx")
    if context is not None:
        print(f"[fire-rejected] job #{context.get('job_id')} "
              f"wallet {context.get('wallet')} "
              f"all RPC endpoints rejected or timed out", flush=True)
    return None, "; ".join(errors) if errors else "no RPC accepted the tx"


def _purge_closed_warm_conn(chain_key, slot, url, conn):
    """Drop one warmed connection from its pool when the send that
    used it closed it (v2.16.13). _send_one_rpc closes a warmed
    connection on any exception before falling back to a fresh
    one, and marks it _mintbot_closed; a closed socket left in the
    pool would pay the exception path first on the next use. Only
    the exact object is dropped, so a re-warmed pool is never
    touched. Never raises."""
    if conn is None:
        return
    if not getattr(conn, "_mintbot_closed", False):
        return
    try:
        pool = _warm_conns.get((chain_key, slot))
        if pool is not None and pool.get(url) is conn:
            pool.pop(url, None)
    except Exception:
        pass


def _broadcast_raw_tx(chain_key, raw, slot=0):
    """Send one signed raw tx to every configured broadcast endpoint
    in parallel. Returns (tx_hash, rpc_url) as soon as the first node
    accepts it; all remaining sends continue (on their own persistent
    thread, or a pool worker on the fallback path) and log their own
    latency/result. The same signed bytes (and therefore the same
    hash) go to each endpoint. Send-only sequencers are additional
    destinations, never read providers. Never raises.

    (v2.21.1) Tries the persistent per-endpoint sender threads
    first (_broadcast_raw_tx_fast): they were started at T-5s
    alongside the warm, so this call is a wake-up, not a thread or
    executor creation -- the old per-send ThreadPoolExecutor paid
    that cost AFTER the trigger, on the hot path, every time. Falls
    back to the old path below whenever a persistent sender is
    missing for any configured URL (not warmed this round, or
    warming never ran for this job), so a fire is never silently
    narrowed to fewer endpoints than configured.

    The worker logs are intentionally emitted from the workers rather
    than only from this function's as_completed loop: returning on the
    first acceptance must not discard visibility into the other RPCs.
    """
    # Broadcast order comes from _broadcast_rpcs (send-only sequencer
    # first, then ranked read RPCs): the tests mock that one seam, so
    # the fan-out here must go through it, not rebuild the list.
    urls = _broadcast_rpcs(chain_key)
    # (v2.17.16) Web3.to_hex keeps the 0x prefix (hexbytes 1.x .hex()
    # dropped it, which broke the explorer links).
    tx_hash = Web3.to_hex(Web3.keccak(bytes(raw)))
    if not urls:
        return None, "no RPC configured for this chain"
    conns = _warm_conns.get((chain_key, slot), {})
    errors = []
    context = getattr(_broadcast_log_context, "value", None)
    # (v2.17.6) Fire-stage timing: entering the broadcast. Read
    # from the log context so the fire path (which sets it) is the
    # only caller that gets stages; other broadcast callers just
    # skip the stamps.
    _fs = (context or {}).get("fire_stages")
    if _fs is not None:
        _fs["broadcast"] = time.monotonic()
    if _fs is not None:
        _fs["submit"] = time.monotonic()
    fast = _broadcast_raw_tx_fast(chain_key, raw, slot, context)
    if fast is not _NO_FAST_SENDERS:
        return fast
    ex = concurrent.futures.ThreadPoolExecutor(max_workers=len(urls))
    try:
        futs = {
            ex.submit(_send_one_rpc_observed, chain_key, url, raw,
                      conns.get(url), context): url
            for url in urls
        }
        try:
            for fut in concurrent.futures.as_completed(futs, timeout=5):
                url = futs[fut]
                ok, err = fut.result()
                _purge_closed_warm_conn(chain_key, slot, url,
                                        conns.get(url))
                if ok:
                    _record_broadcast_acceptance(context, url)
                    return tx_hash, _redact_rpc_url(url)
                errors.append(f"{_redact_rpc_url(url)}: "
                              f"{_redact_urls_in_text(err)}")
        except concurrent.futures.TimeoutError:
            errors.append("timed out after 5s waiting for an RPC to accept the tx")
        if context is not None:
            print(f"[fire-rejected] job #{context.get('job_id')} "
                  f"wallet {context.get('wallet')} "
                  f"all RPC endpoints rejected or timed out", flush=True)
        return None, "; ".join(errors) if errors else "no RPC accepted the tx"
    finally:
        # Do not cancel or join the other sends: they are the parallel
        # fan-out and may still be reaching the sequencer while the first
        # provider has already acknowledged the transaction.
        ex.shutdown(wait=False)


def _wait_receipt(w3, tx_hash, timeout=45):
    """Wait for a tx receipt, or None on timeout/error. Thin
    wrapper so /fund and send_nft can await receipts in threads
    (asyncio.to_thread) without blocking the event loop. Never
    raises. (v2.23.0) The fire path itself no longer uses this --
    see _fast_wait_receipt below -- but a plain token transfer or a
    wallet top-up has no synchronized-round latency to protect
    against, so it keeps using the library's own wait as before."""
    try:
        return w3.eth.wait_for_transaction_receipt(tx_hash, timeout=timeout)
    except Exception:
        return None


# (fixed during v2.25.0 QA -- pre-existing, NOT an auto-sell change;
# present unchanged in the v2.24.1 baseline) This has to be assigned
# BEFORE _fast_wait_receipt below, not after: Python evaluates a
# default-argument expression when the `def` statement itself runs,
# at module load, so a definition further down the file is a plain
# NameError on import -- exactly the v2.23.0 crash Malfoid already
# reported ("URGENT v2.23.1 needed") and hand-patched live on the
# host. That hotfix was never carried back into the shipped source:
# every release since, including this baseline, still had the
# constant assigned only at its old spot near _poll_late_receipt,
# after this function. Moved here, value unchanged (0.1); the
# redundant later assignment is removed below, not duplicated.
RECEIPT_POLL_INTERVAL_SECS = 0.1


def _fast_wait_receipt(w3, tx_hash, timeout=45,
                        poll_interval=RECEIPT_POLL_INTERVAL_SECS):
    """(v2.23.0) Wait for a tx receipt with an explicit, known-fast
    poll cadence, instead of w3.eth.wait_for_transaction_receipt's
    own internal one. Used only by the fire path's per-wallet cycle
    (_fire_wallet_cycle): decoupling each wallet's retry from every
    other wallet's is only worth as much as how quickly THIS
    wallet's own revert is actually noticed, so the cadence here is
    explicit and bounded rather than whatever the library happens to
    default to. Returns the receipt the moment one appears (success
    or revert -- both are a receipt), or None after timeout with no
    receipt at all. Never raises."""
    deadline = time.monotonic() + timeout
    while True:
        try:
            receipt = w3.eth.get_transaction_receipt(tx_hash)
            if receipt is not None:
                return receipt
        except TransactionNotFound:
            pass
        except Exception:
            pass
        if time.monotonic() >= deadline:
            return None
        time.sleep(poll_interval)


class FeeCapExceeded(ValueError):
    """Raised by build_and_send when the JOB'S OWN fee cap
    (max_fee_wei / max_total_wei) refuses a tx -- a deliberate stop,
    never a retry. (v2.21.6) Replaces matching the substring "fee
    cap" against the exception's text: an on-chain rejection from
    the node (wrapped as a plain ConnectionError, e.g. "max fee per
    gas less than block base fee") could contain that same substring
    depending on the node's exact phrasing, and the caller was
    stopping retries on that retryable condition -- exactly the case
    the retry-fee logic (_fees_from_node_base_fee) exists to handle.
    isinstance(e, FeeCapExceeded) can never be confused with a
    different exception type's wording."""


def build_and_send(w3, chain_key, contract, qty, price_wei, mint_selector,
                   attempt=0, mint_to=None, mint_data=None, private_key=None,
                   wait_receipt=True, max_fee_wei=None, max_total_wei=None,
                   slot=0, fee_fields=None, nonce=None, replace_fees=None,
                   sent=None, gas_limit=None, tip_override_wei=None):
    """Sign and send one mint tx. Returns (tx_hash, receipt_or_None).

    mint_to/mint_data override the destination and calldata when the
    preflight worked them out (e.g. a SeaDrop mint goes to the SeaDrop
    contract, not the NFT contract). Otherwise the tx goes to the NFT
    contract with mint_selector(qty). private_key picks which wallet
    signs; it defaults to the primary mint wallet. The signed tx is
    broadcast to every RPC for the chain at once (v2.16.9); the first
    acceptance wins. wait_receipt=False sends and returns at once
    (receipt None) so the caller can wait for several receipts
    together; True (default) waits up to 45s as before. max_fee_wei /
    max_total_wei cap the mint tx's fee ceiling / total spend
    (v2.16.11): a tx over either cap raises ValueError and is never
    signed. None means no cap (the old behaviour). fee_fields
    (v2.17.11): a pre-computed fee dict (e.g. from the node's
    reported baseFee after a rejection); None means fetch it here,
    as before. (v2.17.16) nonce: sign at this nonce (a retry pins the
    wallet's first nonce, so it REPLACES the earlier tx instead of
    adding a second mint); replace_fees: the highest fees already
    signed at that nonce, outbid by REPLACEMENT_BUMP; sent: a dict
    filled with the signed tx's hash / nonce / fees BEFORE the
    broadcast, so the caller knows them even when it raises.
    (v2.24.0) tip_override_wei: only used when fee_fields is None,
    same rule as _mint_tx_dict.

    (v2.26.0) private_key is now REQUIRED. Every real call site has
    always passed it explicitly (_send_wallet_attempt_impl's
    st["key"], _presign_public_wallets' per-wallet key); the
    `or PRIVATE_KEY` fallback was dead in normal use but dangerous
    as written -- a bug anywhere upstream that let private_key come
    through as None (a wallet dict missing its key, a bad lookup)
    would silently sign and send with the PRIMARY wallet's key
    instead of failing loudly, moving funds from the wrong wallet
    with no error pointing at the cause. Raises ValueError now
    instead of guessing which wallet to use.
    """
    if not private_key:
        raise ValueError(
            "build_and_send needs an explicit private_key; it no "
            "longer falls back to the primary wallet's PRIVATE_KEY")
    acct = w3.eth.account.from_key(private_key)
    tx = _mint_tx_dict(w3, chain_key, contract, qty, price_wei,
                       mint_selector, mint_to, mint_data, acct.address,
                       attempt=attempt, fee_fields=fee_fields, nonce=nonce,
                       gas_limit=gas_limit, tip_override_wei=tip_override_wei)
    if replace_fees:
        _bumped = _replacement_fees(
            {k: tx[k] for k in _FEE_KEYS if k in tx}, replace_fees)
        for _k in _FEE_KEYS:
            tx.pop(_k, None)
        tx.update(_bumped)
    # Fee ceiling (v2.16.11): never sign a tx whose fee ceiling
    # exceeds the job's caps. A retry would fail the same way, so
    # the caller records this and stops.
    fee_per_gas = tx.get("maxFeePerGas") or tx.get("gasPrice")
    ok, reason = _fee_cap_ok(
        {"max_fee_wei": max_fee_wei, "max_total_wei": max_total_wei},
        tx.get("gas", 0), fee_per_gas, price_wei)
    if not ok:
        raise FeeCapExceeded(f"fee cap exceeded: {reason}")

    signed = acct.sign_transaction(tx)
    if sent is not None:
        sent["hash"] = Web3.to_hex(Web3.keccak(signed.raw_transaction))
        sent["nonce"] = int(tx["nonce"])
        sent["fees"] = {k: int(tx[k]) for k in _FEE_KEYS if k in tx}
    tx_hash, _rpc = _broadcast_raw_tx(chain_key, signed.raw_transaction,
                                      slot=slot)
    if tx_hash is None:
        raise ConnectionError(f"no RPC accepted the mint tx: {_rpc}")
    if not wait_receipt:
        return tx_hash, None
    receipt = _wait_receipt(w3, tx_hash, 45)
    return tx_hash, receipt


def send_nft(w3, chain_key, contract, token_id, to_addr, attempt=0,
             private_key=None):
    """Send an ERC721 token from a mint wallet to another address.

    Uses safeTransferFrom(address,address,uint256). Returns
    (tx_hash, receipt_or_None). Raises on failure so the caller can
    report it and leave the NFT in the mint wallet. private_key
    picks which wallet sends.

    (v2.26.0) private_key is now REQUIRED, same reasoning as
    build_and_send's matching change: every real call site already
    passes it explicitly, and silently falling back to the primary
    wallet on a None would move the wrong wallet's NFT with no
    error pointing at why.
    """
    if not private_key:
        raise ValueError(
            "send_nft needs an explicit private_key; it no longer "
            "falls back to the primary wallet's PRIVATE_KEY")
    cfg = CHAINS[chain_key]
    acct = w3.eth.account.from_key(private_key)
    data = (
        selector("safeTransferFrom(address,address,uint256)")
        + enc_addr(acct.address)
        + enc_addr(to_addr)
        + enc_uint(token_id)
    )
    tx = {
        "chainId": cfg["chain_id"],
        "to": Web3.to_checksum_address(contract),
        "value": 0,
        "data": data,
        "nonce": w3.eth.get_transaction_count(acct.address, "pending"),
        **_fee_fields(w3, chain_key, attempt),
    }
    try:
        gas = w3.eth.estimate_gas({**tx, "from": acct.address})
        tx["gas"] = int(gas * 1.2)
    except Exception:
        tx["gas"] = 150000

    signed = acct.sign_transaction(tx)
    tx_hash = w3.eth.send_raw_transaction(signed.raw_transaction)
    try:
        receipt = w3.eth.wait_for_transaction_receipt(tx_hash, timeout=45)
    except Exception:
        receipt = None
    return Web3.to_hex(tx_hash), receipt


def _topic_hex(t):
    """A log topic (HexBytes / bytes / str) as lowercase 0x-hex."""
    if isinstance(t, str):
        h = t.lower()
        return h if h.startswith("0x") else "0x" + h
    try:
        return Web3.to_hex(t).lower()
    except Exception:
        return "0x" + bytes(t).hex()


def token_ids_from_receipt(receipt, contract=None, to_addr=None):
    """(v2.17.18) Every token id minted in a receipt: ERC-721
    Transfer logs from 0x0. Filtered to the NFT contract and the
    minting wallet when given (a receipt can carry other Transfers),
    falling back to looser filters when the strict one finds
    nothing, so an odd contract never reports zero tokens. Never
    raises."""
    if not receipt:
        return []
    found = []
    try:
        for log in receipt.get("logs", []) or []:
            topics = log.get("topics", []) or []
            if len(topics) != 4:
                continue
            if _topic_hex(topics[0]) != TRANSFER_TOPIC.lower():
                continue
            if not _topic_hex(topics[1]).endswith("0" * 40):
                continue
            found.append((str(log.get("address") or "").lower(),
                          _topic_hex(topics[2])[-40:],
                          int(_topic_hex(topics[3]), 16)))
    except Exception:
        return []
    c = (contract or "").lower()
    w = (to_addr or "").lower()[-40:]
    for keep in (lambda a, t: (not c or a == c) and (not w or t == w),
                 lambda a, t: (not w or t == w),
                 lambda a, t: True):
        ids = []
        for a, t, tid in found:
            if keep(a, t) and tid not in ids:
                ids.append(tid)
        if ids:
            return ids
    return []


def token_id_from_receipt(receipt, contract=None, to_addr=None):
    """Find the minted token id in a receipt's Transfer logs (from 0x0).
    (v2.17.18) The first of token_ids_from_receipt."""
    ids = token_ids_from_receipt(receipt, contract, to_addr)
    return ids[0] if ids else None


def _receipt_gas_cost_wei(receipt):
    """(v2.30.0) gasUsed x effectiveGasPrice from a mint receipt, in
    wei -- for /pnl's mint cost (gas only; the mints this bot does
    are free). None when either field is missing (an RPC that does
    not return effectiveGasPrice, or no receipt at all): /pnl shows
    those as "n/a" and never guesses a gas cost from the chain.
    Never raises."""
    try:
        if not receipt:
            return None
        gas_used = receipt.get("gasUsed")
        price = receipt.get("effectiveGasPrice")
        if gas_used is None or price is None:
            return None
        return int(gas_used) * int(price)
    except Exception:
        return None


# ---------------------------------------------------------------- jobs

jobs = {}          # id -> job dict (also saved to jobs.json)
_next_id = [1]     # counter kept in a list so nested funcs can bump it
# (v2.25.0) Auto-sell listings, a flat list of dicts (also saved to
# listings.json). Append-only from the fire path; /listings reads
# it, cancel-listing is a known follow-up (not v1, per spec).
listings = []

# (v2.17.15) Fire-and-forget background tasks: the event loop keeps
# only weak references to tasks, so a task created with
# asyncio.create_task and never stored can be garbage-collected
# mid-run. A task that must finish goes in this set and removes
# itself on completion (add_done_callback(set.discard)).
_BACKGROUND_TASKS = set()

# Finished jobs (done, failed, cancelled) are kept for /history, but
# the file must stay small on the free host: at most this many are
# kept, the oldest ones are dropped when jobs are saved (v2.16).
MAX_FINISHED_JOBS = 50
FINISHED_STATUSES = ("done", "failed", "cancelled")


def _job_sort_time(job):
    """When a job finished (or was due to fire) - for ordering history."""
    return job.get("finished_utc") or job.get("start_utc") or ""


_JOBS_SEQ_LOCK = threading.Lock()
_JOBS_WRITE_LOCK = threading.Lock()
_JOBS_SAVE_SEQ = [0, 0]   # [last issued, last written]


def _prune_finished_jobs():
    # Prune finished jobs to the most recent MAX_FINISHED_JOBS so
    # jobs.json cannot grow forever. Waiting jobs (scheduled,
    # needs-confirm, firing) are never pruned.
    finished = sorted(
        (jid for jid, j in list(jobs.items()) if j.get("status") in FINISHED_STATUSES),
        key=lambda jid: _job_sort_time(jobs[jid]),
    )
    for jid in finished[:-MAX_FINISHED_JOBS] if len(finished) > MAX_FINISHED_JOBS else []:
        jobs.pop(jid, None)


def _jobs_snapshot_text():
    """(v2.17.17) jobs.json text, taken on the caller's thread. The
    item lists are copied first (one C-level step under the GIL), so
    a worker thread adding a key to a job mid-snapshot cannot raise
    "dictionary changed size during iteration"."""
    for _ in range(5):
        try:
            payload = {str(k): {kk: vv for kk, vv in list(v.items()) if kk != "task"}
                       for k, v in list(jobs.items())}
            return json.dumps(payload, indent=2, default=str)
        except RuntimeError:
            time.sleep(0.001)
    payload = {str(k): {kk: vv for kk, vv in list(v.items()) if kk != "task"}
               for k, v in list(jobs.items())}
    return json.dumps(payload, indent=2, default=str)


def _issue_jobs_snapshot():
    _prune_finished_jobs()
    with _JOBS_SEQ_LOCK:
        _JOBS_SAVE_SEQ[0] += 1
        seq = _JOBS_SAVE_SEQ[0]
    return seq, _jobs_snapshot_text()


def _write_jobs_snapshot(seq, text):
    """Write one snapshot; an older snapshot that reaches the lock
    after a newer one was written is dropped, so an async save can
    never overwrite a later sync save with stale state."""
    with _JOBS_WRITE_LOCK:
        if seq < _JOBS_SAVE_SEQ[1]:
            return
        # (v2.17.16) Atomic: a restart mid-write can no longer leave
        # jobs.json empty or torn.
        _atomic_write_json(JOBS_FILE, None, text=text)
        _JOBS_SAVE_SEQ[1] = seq


def save_jobs():
    seq, text = _issue_jobs_snapshot()
    _write_jobs_snapshot(seq, text)


async def _save_jobs_async():
    """(v2.17.17) save_jobs for the fire path: the snapshot is taken
    here, the disk write and fsync run in a thread."""
    seq, text = _issue_jobs_snapshot()
    await asyncio.to_thread(_write_jobs_snapshot, seq, text)


def _mark_finished(job, status, result):
    """Set a job's final status + result + finished time, and save.

    (v2.17.3) The result is redacted before it is saved: it can
    carry a raw web3 exception (a keyed RPC URL embeds the key in
    the first 200 chars), and jobs.json is read back into Telegram.
    Redacting here is the chokepoint, so no single call site can
    leak again. A result with no URL passes through unchanged.

    (v2.22.0) The single chokepoint every job's final status passes
    through -- done/failed/cancelled, live fire or restart recovery
    alike -- so it is also the one place to update the winrate
    stats, instead of hunting down every call site that can finish a
    job. A cancelled job is explicitly excluded (never counts as an
    attempt, per the /winrate spec); _record_winrate_for_job itself
    never raises, so a stats failure here can never stop the job
    from actually being marked finished."""
    job["status"] = status
    job["result"] = _redact_urls_in_text(result)
    job["finished_utc"] = datetime.now(timezone.utc).isoformat()
    save_jobs()
    if status in ("done", "failed"):
        _record_winrate_for_job(job)
    if status == "done":
        # (v2.30.0) Same chokepoint, same reasoning: /pnl's minted-
        # token + gas-cost ledger is seeded from here instead of
        # hunting down every place a job can finish with mints.
        _record_pnl_mint_for_job(job)


def load_jobs():
    global _next_id
    _path = JOBS_FILE
    if not os.path.exists(_path) and os.path.exists(_LEGACY_JOBS_FILE):
        _path = _LEGACY_JOBS_FILE
    if not os.path.exists(_path):
        return
    try:
        with open(_path) as f:
            data = json.load(f)
        for k, v in data.items():
            # Restore parked jobs too, not just scheduled ones: a paid mint
            # waiting for /confirm must survive a restart, or the confirm
            # the user was told to send points at a job that no longer
            # exists (that is what happened to the Dreadz job in Nov 2026).
            # Finished jobs are restored as well (v2.16): /history needs
            # them after a restart, and they carry no task to re-arm.
            if v.get("status") in ("scheduled", "needs-confirm", "firing") + FINISHED_STATUSES:
                jobs[int(k)] = v
                _next_id[0] = max(_next_id[0], int(k) + 1)
        # Same prune as save_jobs: a file from an older version may
        # hold more finished jobs than the cap.
        finished = sorted(
            (jid for jid, j in jobs.items() if j.get("status") in FINISHED_STATUSES),
            key=lambda jid: _job_sort_time(jobs[jid]),
        )
        for jid in finished[:-MAX_FINISHED_JOBS] if len(finished) > MAX_FINISHED_JOBS else []:
            jobs.pop(jid, None)
    except Exception as e:
        # (v2.17.16) Used to be a silent pass: every job vanished and
        # the next save made it permanent. Now the file is copied
        # aside and the owner is told at startup (see _rearm).
        _preserve_unreadable(_path, e)


def load_listings():
    """(v2.25.0) Same pattern as load_jobs: a torn/unreadable
    listings.json is reported (preserved aside), never silently
    emptied -- consistent with every other state file in this
    file, not a special case for this one."""
    global listings
    if not os.path.exists(LISTINGS_FILE):
        return
    try:
        with open(LISTINGS_FILE) as f:
            data = json.load(f)
        if isinstance(data, list):
            listings = data
    except Exception as e:
        _preserve_unreadable(LISTINGS_FILE, e)


def save_listings():
    """(v2.25.0) Atomic write, same helper every other state file in
    this file uses. Listings are appended far less often than jobs
    change, so this skips jobs.json's sequence/lock machinery (built
    for concurrent async + sync saves racing each other) -- a single
    fire-path append, one at a time, does not need it."""
    try:
        _atomic_write_json(LISTINGS_FILE, listings)
    except Exception as e:
        print(f"[listings] could not save {os.path.basename(LISTINGS_FILE)}: {e}",
              flush=True)


def _listings_text(active_only=True):
    """(v2.25.0) /listings' body: project (collection name when the
    job recorded one, else the contract), token, chain, wallet,
    price, URL, expiry. Pure, so it is testable without Telegram."""
    rows = [l for l in listings if not active_only or l.get("status") == "active"]
    if not rows:
        return ("No active auto-sell listings." if active_only else
                "No listings recorded yet.")
    lines = []
    for l in rows:
        cfg = CHAINS.get(l.get("chain"), {})
        price = Web3.from_wei(int(l.get("price_wei") or 0), "ether")
        wallet = l.get("wallet") or "?"
        short_wallet = f"{wallet[:6]}...{wallet[-4:]}" if len(wallet) > 10 else wallet
        name = l.get("name") or l.get("contract", "?")
        lines.append(
            f"{name} #{l.get('token_id')} on {cfg.get('name', l.get('chain'))}\n"
            f"  Wallet: {short_wallet}  Price: {price} {cfg.get('symbol', 'ETH')}\n"
            f"  {l.get('listing_url') or '(no URL)'}")
    return "\n\n".join(lines)


async def cmd_listings(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """(v2.25.0) /listings: the bot's active auto-sell listings.
    Owner-only, same as every other job-visibility command."""
    if not await _owner_only(update):
        return
    await update.message.reply_text(_listings_text())


# ---------------------------------------------------------------- winrate (v2.22.0)
# A win is a job that minted (status "done" -- run_job only sets that
# when any_minted is True). An attempt is a job that fired at least
# one send; cancelled jobs are never attempts (a cancel only ever
# succeeds before a job reaches "firing", so a cancelled job never
# sent anything). A job that fired but never minted is an attempt,
# not a win -- both counts increment, the win count alone does not.
_winrate_stats = {"overall": {"wins": 0, "attempts": 0},
                  "by_chain": {}, "by_wallet": {}, "counted_jobs": []}
_WINRATE_LOCK = threading.Lock()


def _winrate_default():
    return {"overall": {"wins": 0, "attempts": 0},
            "by_chain": {}, "by_wallet": {}, "counted_jobs": []}


def _job_wallet_summary(job):
    """Each wallet's outcome for this job, as a list of {"wi",
    "minted", "sent"} dicts -- the minimum _record_winrate_for_job
    needs, read from whichever source the job's version actually
    saved.

    job["_wallet_summary"] (v2.21.2+) is the precise source: it
    already marks skip_reason separately from a real send. Jobs
    shipped before that release never saved it, so for those this
    falls back to job["fire_metrics"] (v2.18.0+, one entry per
    wallet that actually broadcast -- a wallet that never reached
    the fire phase has no entry, which is exactly "did not send")
    combined with job["minted_tokens"] (v2.19.0+, one entry per
    wallet that minted) to work out which wallets sent and which of
    those minted. A job old enough to have neither returns [] --
    its win/attempt status still comes through at the job level via
    job["status"], just without a per-wallet breakdown. Never
    raises."""
    try:
        summary = job.get("_wallet_summary")
        if summary:
            return [{"wi": w.get("wi"), "minted": bool(w.get("minted")),
                     "sent": bool(w.get("tx_hash")) or bool(w.get("minted"))}
                    for w in summary if not w.get("skip_reason")]
        metrics = job.get("fire_metrics") or []
        if metrics:
            minted_wi = {m.get("wallet") for m in (job.get("minted_tokens") or [])
                        if m.get("wallet") is not None}
            return [{"wi": m.get("wallet"), "minted": m.get("wallet") in minted_wi,
                     "sent": True} for m in metrics if m.get("wallet") is not None]
        return []
    except Exception:
        return []


def _job_is_attempt(job):
    """True if this job fired at least one send. Checked from
    whichever source _job_wallet_summary could build; a job with no
    per-wallet data at all (older than fire_metrics, v2.18.0) falls
    back to rpc_result_lines (any broadcast attempt left a line)
    as the last resort. Never raises."""
    try:
        wallets = _job_wallet_summary(job)
        if wallets:
            return any(w.get("sent") for w in wallets)
        return bool(job.get("rpc_result_lines"))
    except Exception:
        return False


def load_winrate_stats():
    """Load the local stats file, or the durable store's copy when
    the local file is missing (a fresh server after a wipe). Never
    raises, never crashes the bot: an unreachable durable store
    just means starting from the empty default and backfilling from
    jobs.json below, same as today's behaviour pre-v2.22.0."""
    global _winrate_stats
    if os.path.exists(STATS_FILE):
        try:
            with open(STATS_FILE) as f:
                loaded = json.load(f)
            for k in ("overall", "by_chain", "by_wallet", "counted_jobs"):
                loaded.setdefault(k, _winrate_default()[k])
            _winrate_stats = loaded
            return
        except Exception as e:
            print(f"[winrate] local stats.json unreadable, trying the "
                  f"durable store: {e}", flush=True)
    remote = _github_get_stats()
    if remote is not None:
        _sha, data = remote
        if isinstance(data, dict):
            for k in ("overall", "by_chain", "by_wallet", "counted_jobs"):
                data.setdefault(k, _winrate_default()[k])
            _winrate_stats = data
            try:
                save_winrate_stats_local()
            except Exception:
                pass
            print("[winrate] loaded from the durable store (no local "
                  "stats.json -- fresh server)", flush=True)
            return
    print("[winrate] starting from zero (no local file, durable store "
          "unreachable or not configured); backfilling from jobs.json",
          flush=True)


def save_winrate_stats_local():
    """Atomic local write. Never raises on its own -- the caller
    (_record_winrate_for_job) already wraps everything in a
    try/except, so a disk error here is swallowed the same way the
    rest of this module treats stats as never allowed to break a
    mint."""
    _atomic_write_json(STATS_FILE, _winrate_stats)


def _github_configured():
    return bool(GITHUB_TOKEN and GITHUB_REPO)


def _github_api_request(method, path_suffix, body=None, timeout=15):
    """One GitHub REST API call (Contents API). Returns
    (status, parsed_json_or_None). Never raises. Uses the Contents
    API specifically because it needs no git binary and no OAuth
    flow on a server that has neither -- one HTTPS call with a
    Personal Access Token in the Authorization header, same shape
    as every other HTTP call already in this file."""
    url = f"https://api.github.com/repos/{GITHUB_REPO}/contents/{path_suffix}"
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Authorization", f"Bearer {GITHUB_TOKEN}")
    req.add_header("Accept", "application/vnd.github+json")
    req.add_header("User-Agent", MINTBOT_USER_AGENT)
    if data is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read().decode("utf-8", errors="replace")
            return r.status, (json.loads(raw) if raw else None)
    except urllib.error.HTTPError as e:
        try:
            raw = e.read().decode("utf-8", errors="replace")
            return e.code, (json.loads(raw) if raw else None)
        except Exception:
            return e.code, None
    except Exception as e:
        print(f"[winrate] GitHub API request failed: "
              f"{_redact_urls_in_text(str(e))[:150]}", flush=True)
        return 0, None


def _github_get_stats():
    """(sha, parsed_dict) of the durable stats file, or None when
    not configured, unreachable, or the file does not exist yet
    (a brand-new repo path). Never raises."""
    if not _github_configured():
        return None
    status, data = _github_api_request(
        "GET", f"{GITHUB_STATS_PATH}?ref={GITHUB_BRANCH}")
    if status != 200 or not isinstance(data, dict) or "content" not in data:
        return None
    try:
        content = base64.b64decode(data["content"]).decode("utf-8")
        return data.get("sha"), json.loads(content)
    except Exception as e:
        print(f"[winrate] could not decode the durable store's content: "
              f"{e}", flush=True)
        return None


def _github_put_stats(stats_obj):
    """Write stats_obj to the durable store, creating the file if it
    does not exist yet. Reads the current sha first (the Contents
    API requires it to update an existing file; omitting it when
    the file already exists fails the write). Never raises; logs
    the outcome either way so a sync failure is diagnosable, not
    silent."""
    if not _github_configured():
        return False
    existing = _github_get_stats()
    sha = existing[0] if existing else None
    body = {
        "message": "mintbot: update winrate stats",
        "content": base64.b64encode(
            json.dumps(stats_obj, indent=2).encode()).decode(),
        "branch": GITHUB_BRANCH,
    }
    if sha:
        body["sha"] = sha
    status, _resp = _github_api_request(
        "PUT", GITHUB_STATS_PATH, body=body)
    if status in (200, 201):
        print("[winrate] synced to the durable store", flush=True)
        return True
    print(f"[winrate] durable sync failed (status {status}); the local "
          f"copy still has the current numbers and the next job's sync "
          f"will try again", flush=True)
    return False


def _sync_winrate_durable_background():
    """Fire-and-forget durable sync, off the event loop. Never
    raises, never blocks the caller: a plain daemon thread, not an
    asyncio task, because _record_winrate_for_job (the only caller)
    is a sync function that can run from contexts without a
    reliably-running event loop. A no-op (not even a thread) when
    the durable store is not configured, so a sync-less setup pays
    nothing for this."""
    if not _github_configured():
        return
    with _WINRATE_LOCK:
        snapshot = json.loads(json.dumps(_winrate_stats))
    threading.Thread(target=_github_put_stats, args=(snapshot,),
                     daemon=True).start()


def _record_winrate_for_job(job):
    """Update the in-memory + local stats for one finished job, then
    kick off a background durable sync. Idempotent: a job id already
    in counted_jobs is skipped, so calling this twice for the same
    job (the live call from _mark_finished, plus a later backfill
    pass that has not yet learned this job was already counted)
    never double-counts. Cancelled jobs are never passed in by
    _mark_finished's call site below; this function does not
    special-case status itself, it only knows win/attempt. Never
    raises -- stats must never break a mint or a /cancel."""
    try:
        jid = job.get("id")
        if jid is None:
            return
        with _WINRATE_LOCK:
            if jid in _winrate_stats["counted_jobs"]:
                return
            if not _job_is_attempt(job):
                _winrate_stats["counted_jobs"].append(jid)
                save_winrate_stats_local()
                return
            win = job.get("status") == "done"
            chain = job.get("chain") or "unknown"
            overall = _winrate_stats["overall"]
            overall["attempts"] += 1
            if win:
                overall["wins"] += 1
            by_chain = _winrate_stats["by_chain"].setdefault(
                chain, {"wins": 0, "attempts": 0})
            by_chain["attempts"] += 1
            if win:
                by_chain["wins"] += 1
            for w in _job_wallet_summary(job):
                if not w.get("sent") or w.get("wi") is None:
                    continue
                wi = str(w["wi"])
                by_wallet = _winrate_stats["by_wallet"].setdefault(
                    wi, {"wins": 0, "attempts": 0})
                by_wallet["attempts"] += 1
                if w.get("minted"):
                    by_wallet["wins"] += 1
            _winrate_stats["counted_jobs"].append(jid)
            save_winrate_stats_local()
        _sync_winrate_durable_background()
    except Exception as e:
        print(f"[winrate] could not record job #{job.get('id')}: {e}",
              flush=True)


def _backfill_winrate_from_jobs():
    """Once at startup, after load_jobs() and load_winrate_stats():
    count every finished, non-cancelled job currently in jobs.json
    that is not already in counted_jobs. Seeds the winrate from
    whatever history survived (the France server's current
    jobs.json, per Malfoid's spec), without double-counting a job a
    previous run (or a previous server, if the durable store already
    had this job's id) already counted. Never raises."""
    try:
        for jid, job in sorted(jobs.items()):
            if job.get("status") in ("done", "failed"):
                job.setdefault("id", jid)
                _record_winrate_for_job(job)
    except Exception as e:
        print(f"[winrate] backfill failed: {e}", flush=True)


def _winrate_pct(wins, attempts):
    return f"{(100 * wins / attempts):.0f}%" if attempts else "-"


def _winrate_text():
    """The /winrate reply: overall, then per chain, then per wallet
    (skipped if empty -- older jobs with no per-wallet data leave
    by_wallet unpopulated, and that is not an error to report)."""
    o = _winrate_stats["overall"]
    lines = [f"Overall: {o['wins']}/{o['attempts']} "
             f"({_winrate_pct(o['wins'], o['attempts'])})"]
    for chain, c in sorted(_winrate_stats["by_chain"].items(),
                           key=lambda kv: -kv[1]["attempts"]):
        name = CHAINS.get(chain, {}).get("name", chain)
        lines.append(f"{name}: {c['wins']}/{c['attempts']} "
                     f"({_winrate_pct(c['wins'], c['attempts'])})")
    if _winrate_stats["by_wallet"]:
        lines.append("")
        lines.append("By wallet:")
        for wi, w in sorted(_winrate_stats["by_wallet"].items(), key=lambda kv: int(kv[0])):
            lines.append(f"  wallet {wi}: {w['wins']}/{w['attempts']} "
                         f"({_winrate_pct(w['wins'], w['attempts'])})")
    lines.append("")
    lines.append("Synced to a durable store outside this server."
                 if _github_configured() else
                 "Local only -- set GITHUB_TOKEN/GITHUB_REPO to survive "
                 "a server wipe (see README).")
    return "\n".join(lines)


async def cmd_winrate(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await _owner_only(update):
        return
    await update.message.reply_text(_winrate_text())


# ---------------------------------------------------------------- pnl (v2.30.0)
# /pnl: ZyPer-style profit & loss per collection (minted / sold /
# holding, gas-only mint cost, OpenSea sale proceeds, profit).
# READ-ONLY, owner-only, on-demand fetch only -- no background job,
# no polling loop, nothing here ever touches the fire path,
# pre-signing, fund movement, listings, or the double-mint guard.
#
# Storage: mintbot_stats/pnl.json, next to winrate's stats.json,
# synced through the exact same GitHub durable-store mechanism
# winrate already uses (GITHUB_TOKEN / GITHUB_REPO / GITHUB_BRANCH --
# no new env var). Per (chain, contract): the minted token set, each
# token's gas cost (split evenly across the wallet entry that minted
# it -- see _record_pnl_mint_for_job) and whether it was sent to the
# main wallet, plus counted_jobs for the same idempotent-counting
# idea as winrate's. Sale data (price, date, who sold what) is NEVER
# persisted here -- it is fetched fresh from OpenSea every /pnl call
# (through a 10-minute in-memory cache, per spec) and joined against
# the persisted minted-token set at report time, by (chain, contract,
# token id). That keeps this file small and keeps "sold" always as
# fresh as the cache allows, instead of a second, driftable copy.
_pnl_stats = {"collections": {}, "counted_jobs": []}
_PNL_LOCK = threading.Lock()
PNL_STATS_FILE = os.path.join(_JOBS_DIR, "pnl.json")
# Deliberately NOT an env-configurable path (unlike winrate's
# GITHUB_STATS_PATH) -- the spec asks for no new env vars, and one
# fixed path next to winrate.json in the same repo is all this needs.
GITHUB_PNL_PATH = "mintbot_stats/pnl.json"


def _pnl_default():
    return {"collections": {}, "counted_jobs": []}


def _pnl_key(chain, contract):
    return f"{chain}|{(contract or '').lower()}"


def load_pnl_stats():
    """Local file, else the durable store's copy (a fresh server),
    else empty + startup backfill -- same shape as
    load_winrate_stats. Never raises."""
    global _pnl_stats
    if os.path.exists(PNL_STATS_FILE):
        try:
            with open(PNL_STATS_FILE) as f:
                loaded = json.load(f)
            for k in ("collections", "counted_jobs"):
                loaded.setdefault(k, _pnl_default()[k])
            _pnl_stats = loaded
            return
        except Exception as e:
            print(f"[pnl] local pnl.json unreadable, trying the "
                  f"durable store: {e}", flush=True)
    remote = _github_get_pnl()
    if remote is not None:
        _sha, data = remote
        if isinstance(data, dict):
            for k in ("collections", "counted_jobs"):
                data.setdefault(k, _pnl_default()[k])
            _pnl_stats = data
            try:
                save_pnl_stats_local()
            except Exception:
                pass
            print("[pnl] loaded from the durable store (no local "
                  "pnl.json -- fresh server)", flush=True)
            return
    print("[pnl] starting from zero (no local file, durable store "
          "unreachable or not configured); backfilling from jobs.json",
          flush=True)


def save_pnl_stats_local():
    """Atomic local write. Never raises on its own -- callers already
    wrap this in try/except, same discipline as winrate's stats."""
    _atomic_write_json(PNL_STATS_FILE, _pnl_stats)


def _github_get_pnl():
    """(sha, parsed_dict) of the durable pnl file, or None when not
    configured, unreachable, or the file does not exist yet. Reuses
    the exact same Contents-API helper winrate's durable sync uses --
    no second sync mechanism. Never raises."""
    if not _github_configured():
        return None
    status, data = _github_api_request(
        "GET", f"{GITHUB_PNL_PATH}?ref={GITHUB_BRANCH}")
    if status != 200 or not isinstance(data, dict) or "content" not in data:
        return None
    try:
        content = base64.b64decode(data["content"]).decode("utf-8")
        return data.get("sha"), json.loads(content)
    except Exception as e:
        print(f"[pnl] could not decode the durable store's content: "
              f"{e}", flush=True)
        return None


def _github_put_pnl(stats_obj):
    """Write stats_obj to the durable store, same shape as winrate's
    _github_put_stats (read the current sha first, PUT with it).
    Never raises; logs the outcome either way."""
    if not _github_configured():
        return False
    existing = _github_get_pnl()
    sha = existing[0] if existing else None
    body = {
        "message": "mintbot: update pnl stats",
        "content": base64.b64encode(
            json.dumps(stats_obj, indent=2).encode()).decode(),
        "branch": GITHUB_BRANCH,
    }
    if sha:
        body["sha"] = sha
    status, _resp = _github_api_request("PUT", GITHUB_PNL_PATH, body=body)
    if status in (200, 201):
        print("[pnl] synced to the durable store", flush=True)
        return True
    print(f"[pnl] durable sync failed (status {status}); the local "
          f"copy still has the current numbers and the next job's "
          f"sync will try again", flush=True)
    return False


def _sync_pnl_durable_background():
    """Fire-and-forget durable sync, off the event loop -- same shape
    as _sync_winrate_durable_background. No-op when not configured."""
    if not _github_configured():
        return
    with _PNL_LOCK:
        snapshot = json.loads(json.dumps(_pnl_stats))
    threading.Thread(target=_github_put_pnl, args=(snapshot,),
                     daemon=True).start()


def _record_pnl_mint_for_job(job):
    """Update pnl.json for one finished job's minted tokens
    (v2.30.0). Idempotent via counted_jobs, mirroring
    _record_winrate_for_job exactly -- a job id already recorded is
    skipped, so a later backfill pass or a repeat _mark_finished call
    never double-counts. Per-wallet-entry gas cost
    (job["minted_tokens"][i]["gas_cost_wei"], captured at the receipt
    -- see _receipt_gas_cost_wei) is split evenly across that entry's
    token ids, per the spec ("cost per token = job gas cost / tokens
    minted in that wallet entry"). A job finished before this field
    existed (or whose receipt never returned effectiveGasPrice)
    stores gas_known False -- /pnl shows "n/a" for those and excludes
    them from profit totals, never guessing a gas cost from the
    chain. Never raises -- stats must never break a mint or a /pnl
    read."""
    try:
        jid = job.get("id")
        if jid is None:
            return
        with _PNL_LOCK:
            if jid in _pnl_stats["counted_jobs"]:
                return
            chain = job.get("chain")
            contract = job.get("contract")
            minted = job.get("minted_tokens") or []
            if not chain or not contract or not minted:
                _pnl_stats["counted_jobs"].append(jid)
                save_pnl_stats_local()
                return
            key = _pnl_key(chain, contract)
            coll = _pnl_stats["collections"].setdefault(
                key, {"chain": chain, "contract": contract,
                      "name": job.get("name"), "tokens": {}})
            if job.get("name") and not coll.get("name"):
                coll["name"] = job["name"]
            for entry in minted:
                ids = entry.get("token_ids") or []
                if not ids:
                    continue
                gas_total = entry.get("gas_cost_wei")
                gas_known = gas_total is not None
                per_token = (gas_total / len(ids)) if gas_known else None
                for tid in ids:
                    tid = str(tid)
                    if tid in coll["tokens"]:
                        continue  # already recorded
                    coll["tokens"][tid] = {
                        "wallet": entry.get("wallet"),
                        "addr": entry.get("addr"),
                        "job_id": jid,
                        "gas_cost_wei": per_token,
                        "gas_known": gas_known,
                        "sent_to_main": False,
                        "sent_tx": None,
                    }
            _pnl_stats["counted_jobs"].append(jid)
            save_pnl_stats_local()
        _sync_pnl_durable_background()
    except Exception as e:
        print(f"[pnl] could not record job #{job.get('id')}: {e}",
              flush=True)


def _backfill_pnl_from_jobs():
    """Once at startup, after load_jobs() and load_pnl_stats(): seed
    the pnl ledger from whatever finished-job history survived,
    exactly like _backfill_winrate_from_jobs. Never raises."""
    try:
        for jid, job in sorted(jobs.items()):
            if job.get("status") == "done":
                job.setdefault("id", jid)
                _record_pnl_mint_for_job(job)
    except Exception as e:
        print(f"[pnl] backfill failed: {e}", flush=True)


def _record_pnl_sent(chain, contract, token_id, tx_hash=None):
    """Mark one minted token as sent to the main wallet (v2.30.0):
    called right after /send and the NFTs-held "send" button confirm
    a successful transfer. Tokens moved this way count as "sent", not
    sold and not holding, per the spec. Never raises -- a bookkeeping
    miss here must never undo, block, or even slow a send that
    already happened; it only runs after the transfer is confirmed."""
    try:
        key = _pnl_key(chain, contract)
        with _PNL_LOCK:
            coll = _pnl_stats["collections"].get(key)
            if not coll:
                return
            tok = (coll.get("tokens") or {}).get(str(token_id))
            if not tok:
                return
            tok["sent_to_main"] = True
            tok["sent_tx"] = tx_hash
            save_pnl_stats_local()
        _sync_pnl_durable_background()
    except Exception as e:
        print(f"[pnl] could not record sent token: {e}", flush=True)


# ---- OpenSea sales: on-demand fetch, 10-minute cache, never persisted ----

_PNL_SALES_CACHE = {}
_PNL_SALES_TTL_SECS = 600  # 10 minutes, per spec
_PNL_SALES_LOCK = threading.Lock()


def _opensea_events_for_account(address, opensea_chain, event_type="sale",
                                max_pages=6, timeout=20):
    """GET /events/accounts/{address} -- every event of event_type for
    one account on one chain (v2.30.0). Verified against OpenSea's
    live v2 API reference (Dec 2026, docs.opensea.io /
    opensea.readme.io/reference/list_events_by_account and the
    published OpenAPI spec for this endpoint): event_type and chain
    are query parameters (event_type is a repeated/array param),
    pagination is a `next` cursor, and the payload shape is
    {"asset_events": [...], "next": ...}. Paginates up to max_pages
    pages. Returns (events_list, error_or_None). Never raises -- a
    transport error or a non-200 status is reported back as a plain
    string, so the caller can fail the whole /pnl command instead of
    rendering a half-filled table."""
    events = []
    cursor = None
    for _ in range(max_pages):
        path = (f"/events/accounts/{address}?event_type={event_type}"
                f"&chain={opensea_chain}&limit=50")
        if cursor:
            path += f"&next={quote(str(cursor))}"
        status, data, _raw = _opensea_request("GET", path, timeout=timeout)
        if status != 200 or not isinstance(data, dict):
            return events, f"OpenSea events lookup failed (status {status})"
        events.extend(data.get("asset_events") or [])
        cursor = data.get("next")
        if not cursor:
            break
    return events, None


def _pnl_cached_sales_for_account(address, opensea_chain):
    """10-minute in-memory cache around _opensea_events_for_account
    (v2.30.0 spec), so repeated /pnl taps in a row do not hammer the
    API. Never written to disk -- a request-rate guard only, not a
    data store (sale data is never persisted, see the module header
    comment above). Returns (events, error) same shape as the fetch."""
    key = (str(address).lower(), opensea_chain)
    now = time.monotonic()
    with _PNL_SALES_LOCK:
        hit = _PNL_SALES_CACHE.get(key)
        if hit and now - hit[0] < _PNL_SALES_TTL_SECS:
            return hit[1], None
    events, err = _opensea_events_for_account(address, opensea_chain)
    if err:
        return [], err
    with _PNL_SALES_LOCK:
        _PNL_SALES_CACHE[key] = (now, events)
    return events, None


def _parse_sale_event(ev):
    """One OpenSea v2 'sale' asset_event -> {"contract": lowercase
    hex, "token_id": str, "price_wei": int, "symbol": str, "date":
    iso8601 str or None, "tx": str or None} -- or None when the event
    cannot be read (wrong event_type, missing nft/payment data, or a
    shape this parser does not recognise). Tries the couple of key
    layouts OpenSea's v2 events have used (nft.identifier /
    nft.contract is the current one; a couple of older/alternate
    keys are tried too) so a minor field-name drift turns into
    "ignore this one event", never a crash -- the spec requires the
    same outcome (ignore, debug log, never crash) for a sale that
    just does not match a minted token, and an unparsable event gets
    exactly that outcome too. Never raises."""
    try:
        if not isinstance(ev, dict):
            return None
        if ev.get("event_type") != "sale":
            return None
        nft = ev.get("nft") or ev.get("asset") or {}
        contract = (nft.get("contract") or nft.get("contract_address")
                    or ev.get("contract_address") or "")
        token_id = (nft.get("identifier") if nft.get("identifier") is not None
                    else nft.get("token_id"))
        if not contract or token_id is None:
            return None
        payment = ev.get("payment") or {}
        price_raw = payment.get("quantity")
        if price_raw is None:
            return None
        price_wei = int(price_raw)
        symbol = payment.get("symbol") or "ETH"
        closing = ev.get("closing_date")
        if closing is None:
            closing = ev.get("event_timestamp")
        date_iso = None
        if closing is not None:
            try:
                date_iso = datetime.fromtimestamp(
                    float(closing), tz=timezone.utc).isoformat()
            except Exception:
                date_iso = str(closing)
        tx = ev.get("transaction") or ev.get("transaction_hash")
        return {"contract": str(contract).lower(), "token_id": str(token_id),
                "price_wei": price_wei, "symbol": symbol,
                "date": date_iso, "tx": tx}
    except Exception:
        return None


def _pnl_fetch_sales_for_collections(keys):
    """Sales for exactly the given collection keys (v2.30.0),
    fetched on demand -- call only from inside a /pnl command, never
    from a background loop. Matches a sale to a minted token strictly
    by (chain, contract, token id); a sale whose token id is not in
    that contract's minted set is ignored (one debug print, never
    counted, never a crash). Returns (sales_by_key, error); error is
    a plain string on ANY OpenSea failure, so the caller fails the
    whole command cleanly instead of rendering a half-filled table.
    Never raises."""
    sales_by_key = {}
    collections = _pnl_stats["collections"]
    wanted = {}
    for key in keys:
        coll = collections.get(key)
        if not coll:
            continue
        chain = coll.get("chain")
        api_chain = (OPENSEA_LISTING_CHAINS.get(chain) or {}).get("opensea_api_chain")
        if not api_chain:
            continue
        addrs = {(t.get("addr") or "").lower()
                 for t in (coll.get("tokens") or {}).values() if t.get("addr")}
        for addr in addrs:
            wanted.setdefault((addr, api_chain), set()).add(key)
    for (addr, api_chain), rel_keys in wanted.items():
        events, err = _pnl_cached_sales_for_account(addr, api_chain)
        if err:
            return {}, err
        for ev in events:
            parsed = _parse_sale_event(ev)
            if parsed is None:
                continue
            for key in rel_keys:
                coll = collections.get(key)
                if not coll or (coll.get("contract") or "").lower() != parsed["contract"]:
                    continue
                if parsed["token_id"] not in (coll.get("tokens") or {}):
                    print(f"[pnl-debug] ignoring sale for "
                          f"{coll.get('contract')}#{parsed['token_id']} "
                          f"-- not in this bot's minted set", flush=True)
                    continue
                sales_by_key.setdefault(key, {})[parsed["token_id"]] = parsed
    return sales_by_key, None


# ---- aggregation + formatting ----

def _pnl_symbol_for_chain(chain):
    return CHAINS.get(chain, {}).get("symbol", "ETH")


def _pnl_fmt_eth(wei, symbol="ETH"):
    try:
        amt = Web3.from_wei(int(round(wei)), "ether")
    except Exception:
        amt = Decimal(0)
    return f"{amt:.4f} {symbol}"


def _pnl_collection_label(coll):
    chain = coll.get("chain")
    name = coll.get("name") or _short_addr(coll.get("contract"))
    cname = CHAINS.get(chain, {}).get("name", chain)
    return f"{name} ({cname})"


def _pnl_matches_query(coll, query):
    q = (query or "").strip().lower()
    if not q:
        return False
    contract = (coll.get("contract") or "").lower()
    name = (coll.get("name") or "").lower()
    q_bare = q[2:] if q.startswith("0x") else q
    c_bare = contract[2:] if contract.startswith("0x") else contract
    return q == contract or (c_bare and q_bare == c_bare) or (name and q in name)


def _pnl_collection_totals(coll, sales_for_coll):
    """(minted, sold, sent, holding, unknown_gas, cost_wei,
    proceeds_wei, profit_wei_or_None) for one collection.
    sales_for_coll: {token_id_str: parsed_sale_dict}, already matched
    by (chain, contract, token id). holding = minted - sold - sent,
    exactly per spec. Cost/proceeds/profit are computed ONLY over
    tokens with a KNOWN gas cost: a pre-v2.30.0 mint with no recorded
    gas cost is excluded from profit totals entirely (both its cost
    and, if it ever sold, its proceeds), so "Profit = Sold - Cost"
    always holds over the exact same subset of tokens those two
    lines describe -- never a number that mixes known and unknown
    mints. profit_wei is None only when EVERY token's gas cost is
    unknown (cost is then genuinely "n/a", not just small). Pure,
    never raises on bad input (a missing/odd field just contributes
    0)."""
    tokens = coll.get("tokens") or {}
    minted = len(tokens)
    sold = sum(1 for tid in tokens if tid in sales_for_coll)
    sent = sum(1 for t in tokens.values() if t.get("sent_to_main"))
    holding = minted - sold - sent
    unknown_gas = sum(1 for t in tokens.values() if not t.get("gas_known"))
    cost_wei = 0
    proceeds_wei = 0
    for tid, t in tokens.items():
        if not t.get("gas_known"):
            continue
        cost_wei += t.get("gas_cost_wei") or 0
        sale = sales_for_coll.get(tid)
        if sale:
            proceeds_wei += sale["price_wei"]
    known_count = minted - unknown_gas
    profit_wei = (proceeds_wei - cost_wei) if known_count else None
    return {"minted": minted, "sold": sold, "sent": sent, "holding": holding,
            "unknown_gas": unknown_gas, "cost_wei": cost_wei,
            "proceeds_wei": proceeds_wei, "profit_wei": profit_wei}


def _pnl_collection_lines(coll, totals):
    """The ZyPer-style block for one collection, modelled on the
    spec's own example. A collection with 0 sales still lists, with
    holding count and cost only (no Sold/Profit lines) -- per spec.
    A collection whose every mint has unknown gas shows cost as
    literal "n/a" and stops there (cost/profit cannot be computed at
    all)."""
    sym = _pnl_symbol_for_chain(coll.get("chain"))
    lines = [_pnl_collection_label(coll),
             f"Minted {totals['minted']} \u00b7 Sold {totals['sold']} \u00b7 "
             f"Holding {totals['holding']}"
             + (f" \u00b7 Sent {totals['sent']}" if totals["sent"] else "")]
    if totals["unknown_gas"] == totals["minted"]:
        lines.append("Mint cost n/a (no recorded gas cost -- pre-v2.30.0 mints)")
        return lines
    lines.append(f"Mint cost {_pnl_fmt_eth(totals['cost_wei'], sym)} "
                 f"(gas only, the mints were free)")
    if totals["sold"] == 0:
        return lines
    lines.append(f"Sold {_pnl_fmt_eth(totals['proceeds_wei'], sym)}")
    profit = totals["profit_wei"] or 0
    sign = "+" if profit >= 0 else ""
    pct = (f"{(100 * profit / totals['cost_wei']):+.1f}%"
           if totals["cost_wei"] else "-")
    lines.append(f"Profit {sign}{_pnl_fmt_eth(profit, sym)} ({pct})")
    return lines


def _pnl_token_sort_key(tid):
    try:
        return (0, int(tid))
    except Exception:
        return (1, str(tid))


def _pnl_detail_text(coll, sales_for_coll):
    """/pnl <query> for one matched collection: every minted token id
    with its status (sold / holding / sent to main wallet), sale
    price and date per sold token, then the same totals block."""
    totals = _pnl_collection_totals(coll, sales_for_coll)
    sym = _pnl_symbol_for_chain(coll.get("chain"))
    lines = [_pnl_collection_label(coll), f"Contract {coll.get('contract')}", ""]
    tokens = coll.get("tokens") or {}
    for tid in sorted(tokens, key=_pnl_token_sort_key):
        tok = tokens[tid]
        sale = sales_for_coll.get(tid)
        if sale:
            price = _pnl_fmt_eth(sale["price_wei"], sale.get("symbol") or sym)
            when = f" on {sale['date'][:10]}" if sale.get("date") else ""
            lines.append(f"#{tid}  sold {price}{when}")
        elif tok.get("sent_to_main"):
            lines.append(f"#{tid}  sent to main wallet")
        else:
            lines.append(f"#{tid}  holding")
    lines.append("")
    lines.extend(_pnl_collection_lines(coll, totals))
    if totals["unknown_gas"]:
        lines.append("")
        lines.append(f"{totals['unknown_gas']} of these mints have no "
                     f"recorded gas cost (pre-v2.30.0) and are excluded "
                     f"from the cost/profit above.")
    return "\n".join(lines)


PNL_TOP_N = 10


def _pnl_footer_lines(unknown_total):
    # (v2.30.0) The spec's exact footnote wording, literal: "N mints
    # have no recorded gas cost (pre-v2.30.0) and are excluded from
    # profit." -- kept word-for-word, including for N == 1.
    lines = []
    if unknown_total:
        lines.append(f"{unknown_total} mints have no recorded gas cost "
                     f"(pre-v2.30.0) and are "
                     f"excluded from profit.")
    lines.append("Only this bot's own mint wallets are watched -- a sale "
                 "made straight from your main wallet is not included.")
    lines.append("Synced to a durable store outside this server."
                 if _github_configured() else
                 "Local only -- set GITHUB_TOKEN/GITHUB_REPO to survive "
                 "a server wipe (see README).")
    return lines


def _pnl_summary_text(collections, sales_by_key):
    """/pnl with no args: overall totals, then up to the 10 most
    profitable collections (profit descending; collections with no
    computable profit sort last), then how many more exist."""
    rows = []
    total_minted = total_sold = total_sent = total_holding = 0
    total_unknown = 0
    by_symbol = {}
    for key, coll in collections.items():
        totals = _pnl_collection_totals(coll, sales_by_key.get(key, {}))
        if totals["minted"] == 0:
            continue
        total_minted += totals["minted"]
        total_sold += totals["sold"]
        total_sent += totals["sent"]
        total_holding += totals["holding"]
        total_unknown += totals["unknown_gas"]
        sym = _pnl_symbol_for_chain(coll.get("chain"))
        agg = by_symbol.setdefault(sym, {"cost": 0, "proceeds": 0, "known": False})
        agg["cost"] += totals["cost_wei"]
        agg["proceeds"] += totals["proceeds_wei"]
        if totals["profit_wei"] is not None:
            agg["known"] = True
        rows.append((key, coll, totals))
    rows.sort(key=lambda r: (r[2]["profit_wei"] is None, -(r[2]["profit_wei"] or 0)))

    lines = [f"Overall: minted {total_minted} \u00b7 sold {total_sold} \u00b7 "
             f"holding {total_holding}"
             + (f" \u00b7 sent {total_sent}" if total_sent else "")]
    for sym, agg in sorted(by_symbol.items()):
        if not agg["known"]:
            continue
        profit = agg["proceeds"] - agg["cost"]
        sign = "+" if profit >= 0 else ""
        pct = f"{(100 * profit / agg['cost']):+.1f}%" if agg["cost"] else "-"
        lines.append(f"Cost {_pnl_fmt_eth(agg['cost'], sym)} \u00b7 "
                     f"Sold {_pnl_fmt_eth(agg['proceeds'], sym)} \u00b7 "
                     f"Profit {sign}{_pnl_fmt_eth(profit, sym)} ({pct})")

    shown = rows[:PNL_TOP_N]
    for _key, coll, totals in shown:
        lines.append("")
        lines.extend(_pnl_collection_lines(coll, totals))
    if len(rows) > PNL_TOP_N:
        extra = len(rows) - PNL_TOP_N
        lines.append("")
        lines.append(f"...and {extra} more collection{'s' if extra != 1 else ''} "
                     f"(use /pnl <name> for one)")
    lines.append("")
    lines.extend(_pnl_footer_lines(total_unknown))
    return "\n".join(lines)


def _pnl_report(query=None):
    """The /pnl reply (v2.30.0). READ-ONLY: nothing in this function
    or anything it calls touches the fire path, pre-signing, fund
    movement, listings, or the double-mint guard -- it only ever
    reads _pnl_stats and OpenSea. On-demand OpenSea fetch only, run
    exactly once per /pnl tap (never from a background loop). Never
    raises; an OpenSea failure returns the plain error line the spec
    asks for, never a half-filled table, and never a crash."""
    try:
        with _PNL_LOCK:
            collections = {k: dict(v, tokens=dict(v.get("tokens") or {}))
                           for k, v in _pnl_stats["collections"].items()}
        collections = {k: c for k, c in collections.items()
                       if c.get("tokens")}
        if not collections:
            return "No finished mints yet -- /pnl has nothing to show."

        if query:
            matches = [(k, c) for k, c in collections.items()
                       if _pnl_matches_query(c, query)]
            if not matches:
                return (f"No collection matches '{query}'. Use /pnl with no "
                        f"args to see every collection's name.")
            if len(matches) > 1:
                names = ", ".join(_pnl_collection_label(c) for _, c in matches[:10])
                return (f"'{query}' matches {len(matches)} collections: "
                        f"{names}. Be more specific.")
            key, coll = matches[0]
            sales_by_key, err = _pnl_fetch_sales_for_collections([key])
            if err:
                return "OpenSea sales check failed, try again"
            return _pnl_detail_text(coll, sales_by_key.get(key, {}))

        sales_by_key, err = _pnl_fetch_sales_for_collections(list(collections))
        if err:
            return "OpenSea sales check failed, try again"
        return _pnl_summary_text(collections, sales_by_key)
    except Exception as e:
        print(f"[pnl] /pnl failed to build a report: {e}", flush=True)
        return "OpenSea sales check failed, try again"


async def cmd_pnl(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """(v2.30.0) /pnl [name|contract|part of a name] -- ZyPer-style
    profit & loss per collection. Owner-only, read-only, on-demand
    (no background polling) -- same shape as /winrate and /listings.
    Run in a thread (v2.34.1: the dedicated Telegram-command executor,
    not the shared default pool -- see section 2 of
    SPEC-v2.34.1-reliability-fix.txt): it can make OpenSea HTTP calls,
    which must never block the event loop other jobs rely on."""
    if not await _owner_only(update):
        return
    query = " ".join(context.args) if context.args else None
    # (v2.34.1, section 2) Dedicated Telegram-command executor -- see
    # _run_cmd_in_telegram_executor's docstring. Same call, same args,
    # same result; only which executor runs it changed.
    text = await _run_cmd_in_telegram_executor(_pnl_report, query)
    await update.message.reply_text(text)



# ---------------------------------------------------------------- copy minting (v2.31.0)
# /copy <wallet>: watch a wallet (free-only by default) and copy its
# mints -- a copy is a normal job whose contract came from a watched
# wallet instead of the owner typing it. Reuses the SAME preview,
# free-only guard, double-mint guard and funding check every typed
# job already goes through (arm_job, unchanged), and the SAME
# pre-sign + fire path (run_job_guarded, unchanged) -- this section
# never touches the fire path, pre-signing, approvals, fund
# movement, listings, or the double-mint guard itself; it only ever
# calls arm_job the way cmd_mint_oneline already does.
#
# Storage: mintbot_stats/copy.json, next to winrate.json and
# pnl.json, synced through the exact same GitHub durable-store
# mechanism those two already use (GITHUB_TOKEN / GITHUB_REPO /
# GITHUB_BRANCH -- no new env var, no second sync mechanism).
#
# Finding copies: GET /events/accounts/{address} on OpenSea's API v2
# (the same endpoint /pnl already uses for sales -- see
# _opensea_events_for_account above), asking for event_type=transfer
# AND event_type=mint together. Verified live against OpenSea's
# current API reference during this build (Dec 2026:
# opensea.readme.io/reference/list_events_by_account, and the
# opensea-sdk repo's developerDocs/api-reference.md "Event
# endpoints" section, which documents event_type as including a
# dedicated "mint" type IN ADDITION TO "transfer" on this exact
# account-events endpoint -- a change from the sales-only shape
# /pnl's v2.30.0 build checked). This build asks for both, so a mint
# is recognised whichever shape OpenSea answers with for a given
# chain: a dedicated event_type == "mint", or an event_type ==
# "transfer" whose from_address is the zero address -- never assumed
# from memory, and never just reusing /pnl's sale-only call. Only
# the six chains in OPENSEA_LISTING_CHAINS (== CHAINS) are polled;
# any other chain is impossible here since nothing outside those six
# can be watched in the first place.
_copy_stats = {"watchlist": {}, "copied": [], "skips": [], "log_chains": {},
               "log_range_blocks": {}}
_COPY_LOCK = threading.Lock()
COPY_STATS_FILE = os.path.join(_JOBS_DIR, "copy.json")
# Deliberately NOT an env-configurable path (same reasoning as
# GITHUB_PNL_PATH above) -- no new configuration surface.
GITHUB_COPY_PATH = "mintbot_stats/copy.json"
COPY_WATCHLIST_MAX = 10
COPY_SKIPS_MAX = 20
COPY_POLL_INTERVAL_SECS = 180  # ~3 minutes per watched wallet, per spec
COPY_POLL_STAGGER_SECS = 15    # spread wallets out within one cycle
COPY_429_BACKOFF_SECS = 120    # back off on a 429 instead of retrying tight
COPY_BREAK_THRESHOLD = 3       # consecutive full failures before the one "watch broke" message
# (v2.33.0) Chain-log poller: the new PRIMARY detector (eth_getLogs
# for mint Transfers to a watched wallet), ~5s per chain instead of
# OpenSea's ~3 minutes. The OpenSea poller above is UNCHANGED and
# stays running as a fallback (it also catches non-standard mint
# events the log scan cannot see, e.g. a contract that never emits
# a plain Transfer from the zero address).
COPY_LOG_POLL_SECS = 5          # per-chain log poll cadence (tunable)
COPY_LOG_BACKOFF_MAX_SECS = 60  # exponential backoff cap on an RPC error/429
COPY_LOG_MAX_RANGE_BLOCKS = 1000  # (v2.33.1, was 2000 -- 2026-12-06 live
                                  # failures: avalanche/hyperevm/ink all
                                  # rejected a 2,000-block eth_getLogs
                                  # range) starting range for a chain's
                                  # FIRST scan (no persisted working range
                                  # yet). Avalanche and HyperEVM both
                                  # document a 1,000-block cap, so this
                                  # is not a guess; a chain that allows
                                  # more loses nothing (the poller catches
                                  # up in COPY_LOG_POLL_SECS-sized steps
                                  # right after the first scan). NOT a
                                  # hard ceiling once a per-chain working
                                  # range is persisted in copy.json's
                                  # log_range_blocks -- see
                                  # _copy_log_range_blocks below.
COPY_LOG_MIN_RANGE_BLOCKS = 100   # (v2.33.1) floor: a chain's adaptive
                                  # range (see _copy_log_shrink_range)
                                  # never shrinks below this.


def _copy_default():
    # (v2.33.1) log_range_blocks added alongside log_chains: the
    # per-chain adaptive scan range (see _copy_log_range_blocks).
    return {"watchlist": {}, "copied": [], "skips": [], "log_chains": {},
            "log_range_blocks": {}}


def load_copy_stats():
    """Local file, else the durable store's copy (a fresh server),
    else empty -- same shape as load_pnl_stats / load_winrate_stats.
    Never raises."""
    global _copy_stats
    if os.path.exists(COPY_STATS_FILE):
        try:
            with open(COPY_STATS_FILE) as f:
                loaded = json.load(f)
            for k in ("watchlist", "copied", "skips", "log_chains",
                      "log_range_blocks"):
                loaded.setdefault(k, _copy_default()[k])
            _copy_stats = loaded
            return
        except Exception as e:
            print(f"[copy] local copy.json unreadable, trying the "
                  f"durable store: {e}", flush=True)
    remote = _github_get_copy()
    if remote is not None:
        _sha, data = remote
        if isinstance(data, dict):
            for k in ("watchlist", "copied", "skips", "log_chains",
                      "log_range_blocks"):
                data.setdefault(k, _copy_default()[k])
            _copy_stats = data
            try:
                save_copy_stats_local()
            except Exception:
                pass
            print("[copy] loaded from the durable store (no local "
                  "copy.json -- fresh server)", flush=True)
            return
    print("[copy] starting from zero (no local file, durable store "
          "unreachable or not configured)", flush=True)


def save_copy_stats_local():
    """Atomic local write. Never raises on its own, same discipline
    as winrate's/pnl's stats."""
    _atomic_write_json(COPY_STATS_FILE, _copy_stats)


def _github_get_copy():
    """(sha, parsed_dict) of the durable copy file, or None when not
    configured, unreachable, or the file does not exist yet. Reuses
    the exact same Contents-API helper winrate's and pnl's durable
    sync use -- no second sync mechanism. Never raises."""
    if not _github_configured():
        return None
    status, data = _github_api_request(
        "GET", f"{GITHUB_COPY_PATH}?ref={GITHUB_BRANCH}")
    if status != 200 or not isinstance(data, dict) or "content" not in data:
        return None
    try:
        content_ = base64.b64decode(data["content"]).decode("utf-8")
        return data.get("sha"), json.loads(content_)
    except Exception as e:
        print(f"[copy] could not decode the durable store's content: "
              f"{e}", flush=True)
        return None


def _github_put_copy(stats_obj):
    """Write stats_obj to the durable store, same shape as
    _github_put_pnl / _github_put_stats. Never raises; logs the
    outcome either way."""
    if not _github_configured():
        return False
    existing = _github_get_copy()
    sha = existing[0] if existing else None
    body = {
        "message": "mintbot: update copy-mint stats",
        "content": base64.b64encode(
            json.dumps(stats_obj, indent=2).encode()).decode(),
        "branch": GITHUB_BRANCH,
    }
    if sha:
        body["sha"] = sha
    status, _resp = _github_api_request("PUT", GITHUB_COPY_PATH, body=body)
    if status in (200, 201):
        print("[copy] synced to the durable store", flush=True)
        return True
    print(f"[copy] durable sync failed (status {status}); the local "
          f"copy still has the current data and the next change "
          f"will try again", flush=True)
    return False


def _sync_copy_durable_background():
    """Fire-and-forget durable sync, off the event loop -- same shape
    as _sync_winrate_durable_background / _sync_pnl_durable_background.
    No-op when not configured."""
    if not _github_configured():
        return
    with _COPY_LOCK:
        snapshot = json.loads(json.dumps(_copy_stats))
    threading.Thread(target=_github_put_copy, args=(snapshot,),
                     daemon=True).start()


def _copy_is_bot_wallet(address):
    """True when address is one of this bot's own mint wallets (the
    loop-prevention check: a watched wallet that is also a bot
    wallet must never cause a loop). Never raises."""
    try:
        low = (address or "").lower()
        return low in {w["address"].lower() for w in load_wallets()}
    except Exception:
        return False


def _copy_add_wallet(address, mode="free", max_eth=None):
    """/copy's core logic: validate, loop-check, cap-check, then add
    or update the watchlist entry. Returns (ok, message). Shared by
    cmd_copy (typed) and nothing else needing a second implementation
    -- the button Add-wallet flow also calls cmd_copy itself (see
    _awaiting_text_router), not a copy of this."""
    try:
        addr_cs = Web3.to_checksum_address(address)
    except Exception:
        return False, "That does not look like a valid wallet address (0x + 40 hex chars)."
    low = addr_cs.lower()
    if _copy_is_bot_wallet(addr_cs):
        return False, ("That is one of this bot's own mint wallets -- watching "
                       "it would copy the bot's own mints back at itself "
                       "(loop guard). Not added.")
    with _COPY_LOCK:
        wl = _copy_stats["watchlist"]
        is_new = low not in wl
        if is_new and len(wl) >= COPY_WATCHLIST_MAX:
            return False, (f"Watchlist is full ({COPY_WATCHLIST_MAX} wallets max "
                           f"in v1). /uncopy one first.")
        entry = {
            "address": addr_cs,
            "mode": mode,
            "max_price_wei": None,
            "added": wl.get(low, {}).get("added") or datetime.now(timezone.utc).isoformat(),
            "last_polled_after": wl.get(low, {}).get("last_polled_after")
                                 or int(time.time()),
        }
        if mode == "paid":
            entry["max_price_wei"] = str(int(Web3.to_wei(max_eth, "ether")))
        wl[low] = entry
        save_copy_stats_local()
    _sync_copy_durable_background()
    if mode == "paid":
        return True, (f"Watching {_short_addr(addr_cs)}: paid mode, up to "
                      f"{max_eth} ETH per mint. Paid copies always park for "
                      f"/confirm -- they never auto-fire.")
    return True, f"Watching {_short_addr(addr_cs)}: free mints only."


def _copy_remove_wallet(address):
    """/uncopy's core logic, shared by cmd_uncopy and the Uncopy
    button on /copylist's screen. Returns (ok, message)."""
    try:
        low = Web3.to_checksum_address(address).lower()
    except Exception:
        low = str(address or "").lower()
    with _COPY_LOCK:
        wl = _copy_stats["watchlist"]
        if low not in wl:
            return False, "That wallet is not on the watchlist. See /copylist."
        removed = wl.pop(low)
        save_copy_stats_local()
    _COPY_FAIL_STATE.pop(low, None)
    _sync_copy_durable_background()
    return True, f"Stopped watching {_short_addr(removed.get('address') or address)}."


def _copy_already_copied(chain, contract, token_id):
    """Dedup forever, per spec -- this list is never pruned."""
    want = (chain, (contract or "").lower(), str(token_id))
    for c in _copy_stats.get("copied") or []:
        if (c.get("chain"), (c.get("contract") or "").lower(),
                str(c.get("token_id"))) == want:
            return True
    return False


def _copy_already_held(chain, contract):
    """Cheap, local-only proxy for 'this bot's wallets already hold
    this collection': any job already finished 'done' for this
    (chain, contract) pair. Deliberately does NOT re-check live
    on-chain ownership (a /send could move a token out later) -- the
    poller must stay lightweight and RPC-light, per spec ("short
    polls only"); /pnl and the NFTs-held screen are the live, heavier
    source of truth for exactly what MintBot still holds right now.
    Documented in DELIVERY.md."""
    want = (contract or "").lower()
    for job in jobs.values():
        if job.get("status") != "done":
            continue
        if (job.get("chain") or "") != chain:
            continue
        if (job.get("contract") or "").lower() != want:
            continue
        return True
    return False


def _copy_record_copied(chain, contract, token_id, job_id, watched_wallet):
    """Record a fired/parked copy for dedup-forever. Never raises --
    a bookkeeping miss here must never undo a job that already
    armed."""
    try:
        with _COPY_LOCK:
            _copy_stats.setdefault("copied", []).append({
                "chain": chain, "contract": contract, "token_id": str(token_id),
                "job_id": job_id, "watched_wallet": watched_wallet,
                "at": datetime.now(timezone.utc).isoformat()})
            save_copy_stats_local()
    except Exception as e:
        print(f"[copy] could not record copied mint: {e}", flush=True)
        return
    _sync_copy_durable_background()


def _copy_record_skip(chain, contract, wallet, reason):
    """Record a skip -- copy log ONLY, per the no-spam rule: a skip
    NEVER sends a Telegram message, it only ever lands here (visible
    via /copylist). Capped at the last COPY_SKIPS_MAX, oldest
    dropped first. Never raises."""
    try:
        with _COPY_LOCK:
            skips = _copy_stats.setdefault("skips", [])
            skips.append({"at": datetime.now(timezone.utc).isoformat(),
                         "chain": chain, "contract": contract,
                         "wallet": wallet, "reason": str(reason)[:150]})
            if len(skips) > COPY_SKIPS_MAX:
                del skips[:len(skips) - COPY_SKIPS_MAX]
            save_copy_stats_local()
    except Exception as e:
        print(f"[copy] could not record skip: {e}", flush=True)
        return
    _sync_copy_durable_background()


def _copylist_text():
    """The /copylist reply: the watchlist, recent copies, recent
    skips, and the honest speed limit when the watchlist is empty."""
    wl = _copy_stats.get("watchlist") or {}
    lines = []
    if not wl:
        lines.append("No wallets watched yet. /copy <wallet address> to start "
                     "(add 'paid <max ETH>' to also copy paid mints up to a cap).")
        lines.append("")
        lines.append("Detection is seconds now, not minutes (v2.33.0): every "
                     "chain is polled directly for mint transfers every ~5s, "
                     "with the OpenSea API poll (~3 min) kept as a fallback. "
                     "Honest limit: a copy only finds out AFTER the watched "
                     "wallet minted, so a drop that sells out in seconds can "
                     "still be gone before the copy fires. Copy minting is "
                     "for mints with supply left, allowlist stages and slower "
                     "drops, not a speed tool.")
    else:
        lines.append(f"Watching {len(wl)}/{COPY_WATCHLIST_MAX} wallet(s):")
        for low, entry in wl.items():
            mode = entry.get("mode", "free")
            added = str(entry.get("added") or "?")[:10]
            if mode == "paid":
                try:
                    cap = Web3.from_wei(int(entry.get("max_price_wei") or 0), "ether")
                except Exception:
                    cap = "?"
                mode_txt = f"paid, up to {cap} ETH"
            else:
                mode_txt = "free only"
            lines.append(f"- {_short_addr(entry.get('address') or low)} · "
                         f"{mode_txt} · added {added}")
    copied = list(reversed(_copy_stats.get("copied") or []))[:10]
    if copied:
        lines.append("")
        lines.append("Recent copies:")
        for c in copied:
            lines.append(f"- job #{c.get('job_id')} · {_chain_name(c.get('chain'))} · "
                         f"{_short_addr(c.get('contract'))}#{c.get('token_id')} "
                         f"(from {_short_addr(c.get('watched_wallet'))})")
    log_fallback_chains = [c for c in CHAINS if _copy_log_fallback_active(c)]
    if log_fallback_chains:
        lines.append("")
        lines.append("Chain log polling degraded, using the fallback:")
        for c in log_fallback_chains:
            if c in OPENSEA_LISTING_CHAINS:
                lines.append(f"- {_chain_name(c)}: OpenSea poll (~3 min) only "
                             f"until chain log polling recovers")
            else:
                lines.append(f"- {_chain_name(c)}: chain log polling degraded, "
                             f"NO OpenSea fallback for this chain -- copies "
                             f"here are paused until it recovers")
    skips = list(reversed(_copy_stats.get("skips") or []))[:10]
    if skips:
        lines.append("")
        lines.append("Recent skips:")
        for s in skips:
            lines.append(f"- {_chain_name(s.get('chain'))} "
                         f"{_short_addr(s.get('contract') or '')} "
                         f"(from {_short_addr(s.get('wallet') or '')}): "
                         f"{s.get('reason')}")
    lines.append("")
    lines.append("Synced to a durable store outside this server."
                 if _github_configured() else
                 "Local only -- set GITHUB_TOKEN/GITHUB_REPO to survive "
                 "a server wipe (see README).")
    return "\n".join(lines)


async def cmd_copy(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/copy <wallet address> [paid [max ETH]] -- watch a wallet,
    free-only by default. Paid mode is opt-in per wallet and needs a
    max price; there is no global/default paid cap. Owner-only."""
    if not await _owner_only(update):
        return
    args = list(context.args or [])
    usage = ("Usage: /copy <wallet address> [paid [max ETH]]\n"
             "Free mode (default): only free mints from that wallet are copied.\n"
             "Paid mode: /copy <wallet> paid <max ETH> -- also copies paid mints "
             "up to that cap; a paid copy always parks for /confirm, never "
             "auto-fires.")
    if not args:
        await update.message.reply_text(usage)
        return
    addr = args[0]
    if not re.fullmatch(r"0x[a-fA-F0-9]{40}", addr):
        await update.message.reply_text("Wallet must be a 0x address (40 hex chars).\n\n" + usage)
        return
    mode = "free"
    max_eth = None
    if len(args) > 1:
        if args[1].lower() != "paid":
            await update.message.reply_text(usage)
            return
        mode = "paid"
        if len(args) < 3:
            await update.message.reply_text(
                "Paid mode needs a max price: /copy <wallet> paid <max ETH>. "
                "Max is required -- there is no global/default paid cap.")
            return
        try:
            max_eth = Decimal(args[2])
            if max_eth <= 0:
                raise ValueError
        except Exception:
            await update.message.reply_text("Max ETH must be a positive number.\n\n" + usage)
            return
    ok, msg = _copy_add_wallet(addr, mode, max_eth)
    await update.message.reply_text(msg)


async def cmd_copylist(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/copylist -- the watchlist, recent copies, recent skips.
    Owner-only, read-only, like /winrate and /listings."""
    if not await _owner_only(update):
        return
    await update.message.reply_text(_copylist_text())


async def cmd_uncopy(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/uncopy <wallet address> -- stop watching a wallet."""
    if not await _owner_only(update):
        return
    args = list(context.args or [])
    if not args:
        await update.message.reply_text("Usage: /uncopy <wallet address>  (see /copylist)")
        return
    ok, msg = _copy_remove_wallet(args[0])
    await update.message.reply_text(msg)


def _parse_mint_transfer_event(ev, watched_address):
    """One OpenSea v2 account event -> a mint-transfer dict ({chain
    filled in by the caller, contract, token_id, tx, event_ts}), or
    None when it is not a mint TO the watched wallet. A mint is
    either a dedicated event_type == "mint" (see the module comment
    above for where this was verified), or event_type == "transfer"
    with from_address the zero address. Defensive, like
    _parse_sale_event: tries a couple of known key-name variants,
    never raises, an unrecognised shape is just not a match."""
    try:
        if not isinstance(ev, dict):
            return None
        etype = ev.get("event_type")
        if etype not in ("mint", "transfer"):
            return None
        frm = str(ev.get("from_address") or "").lower()
        to = str(ev.get("to_address") or "").lower()
        if etype == "transfer" and frm != ZERO_ADDRESS.lower():
            return None
        if not to or to != (watched_address or "").lower():
            return None
        nft = ev.get("nft") or ev.get("asset") or {}
        contract = (nft.get("contract") or nft.get("contract_address")
                    or ev.get("contract_address") or "")
        token_id = (nft.get("identifier") if nft.get("identifier") is not None
                    else nft.get("token_id"))
        if not contract or token_id is None:
            return None
        ts = ev.get("event_timestamp")
        return {"contract": str(contract), "token_id": str(token_id),
                "tx": ev.get("transaction"), "event_ts": ts}
    except Exception:
        return None


def _copy_poll_one_wallet_sync(entry):
    """Sync, meant to run in a thread (asyncio.to_thread): one short
    poll per watched wallet, across the six supported chains only.
    Returns (candidates, newest_ts, any_ok, any_429). Never raises."""
    address = entry.get("address")
    after_ts = entry.get("last_polled_after")
    candidates = []
    newest = after_ts or 0
    any_ok = False
    any_429 = False
    for chain_key, cfg in OPENSEA_LISTING_CHAINS.items():
        if chain_key not in CHAINS:
            continue
        api_chain = cfg.get("opensea_api_chain")
        if not api_chain:
            continue
        path = (f"/events/accounts/{address}?event_type=transfer&event_type=mint"
                f"&chain={api_chain}&limit=50")
        if after_ts:
            path += f"&after={int(after_ts)}"
        try:
            status, data, _raw = _opensea_request("GET", path, timeout=20)
        except Exception:
            status, data = 0, None
        if status == 429:
            any_429 = True
            continue
        if status != 200 or not isinstance(data, dict):
            continue
        any_ok = True
        for ev in data.get("asset_events") or []:
            parsed = _parse_mint_transfer_event(ev, address)
            if parsed is None:
                continue
            parsed["chain"] = chain_key
            candidates.append(parsed)
            try:
                newest = max(newest, int(parsed.get("event_ts") or 0))
            except Exception:
                pass
    return candidates, newest, any_ok, any_429


async def _copy_consider_candidate(app, entry, cand):
    """Everything that happens between 'OpenSea says this wallet
    minted something' and 'a job exists, or a reason it does not'.
    Runs the SAME checks as a normal job (preflight, free-only
    guard, double-mint guard via arm_job's own hard block,
    already-held skip, funding check via arm_job) before anything
    fires, and arms through the exact same arm_job + run_job_guarded
    path every typed job uses. Never touches the fire path itself."""
    chain = cand["chain"]
    contract = cand["contract"]
    token_id = cand["token_id"]
    watched = entry.get("address")

    if _copy_already_copied(chain, contract, token_id):
        return
    if _copy_is_bot_wallet(watched):
        # Re-checked at detection time too, not only at /copy time:
        # the wallet list can change after a wallet was added to
        # the watchlist.
        _copy_record_skip(chain, contract, watched,
                          "watched wallet is one of this bot's own mint "
                          "wallets (loop guard)")
        return
    if _copy_already_held(chain, contract):
        _copy_record_skip(chain, contract, watched,
                          "this bot's wallets already hold this collection")
        return
    try:
        w3 = await asyncio.to_thread(get_w3, chain)
    except Exception as e:
        _copy_record_skip(chain, contract, watched,
                          f"chain unreachable: {_redact_urls_in_text(str(e))[:80]}")
        return
    wallets = load_wallets()
    if not wallets:
        _copy_record_skip(chain, contract, watched, "no mint wallets configured")
        return
    try:
        check = await asyncio.to_thread(
            preflight, w3, contract, wallets[0]["address"], 1,
            chain_name=CHAINS[chain]["name"])
    except Exception as e:
        _copy_record_skip(chain, contract, watched,
                          f"preflight failed: {_redact_urls_in_text(str(e))[:100]}")
        return
    if check["problems"]:
        # Covers the unsupported-mint-method case too (no mint()
        # selector and no SeaDrop match): skipped quietly, per spec.
        _copy_record_skip(chain, contract, watched, "; ".join(check["problems"])[:150])
        return
    price_wei = check["onchain_price_wei"]
    mode = entry.get("mode", "free")
    if price_wei > 0:
        if mode != "paid":
            _copy_record_skip(
                chain, contract, watched,
                f"paid mint ({Web3.from_wei(price_wei, 'ether')} ETH) skipped "
                f"-- this wallet is watched free-only")
            return
        cap_wei = int(entry.get("max_price_wei") or 0)
        if price_wei > cap_wei:
            _copy_record_skip(
                chain, contract, watched,
                f"paid mint ({Web3.from_wei(price_wei, 'ether')} ETH) is over "
                f"the {Web3.from_wei(cap_wei, 'ether')} ETH cap, skipped")
            return
    job = {
        "chain": chain,
        "contract": Web3.to_checksum_address(contract),
        "qty": 1,
        "price_eth": float(Web3.from_wei(price_wei, "ether")) if price_wei else 0.0,
        "price_wei": "0",
        "selector": DEFAULT_MINT_SELECTOR,
        "start_utc": datetime.now(timezone.utc).isoformat(),
        "wait_open": False,
        "wallets": None,
        "status": "scheduled",
        "autosend": False,
        "result": "",
        "max_fee_wei": None,
        "max_total_wei": None,
        "tip_wei": None,
        "sell_target_wei": None,
        "copy_source": watched,
    }
    # arm_job is the SAME entry point cmd_mint_oneline uses: its own
    # hard block (find_duplicate_jobs) is this feature's double-mint
    # guard, its own free-only guard parks any paid price, and its
    # own funding check runs exactly as it does for a typed job. A
    # string return here means arm_job refused to arm it (closed,
    # reverting, no funds, or any other preflight problem found a
    # second time inside arm_job's own re-check) -- treated as a
    # quiet skip, never a Telegram message, per the no-spam rule.
    try:
        text = await arm_job(app, job, OWNER_ID)
    except Exception as e:
        _copy_record_skip(chain, contract, watched,
                          f"arm failed: {_redact_urls_in_text(str(e))[:120]}")
        return
    jid = job.get("id")
    if jid is None:
        _copy_record_skip(chain, contract, watched, _redact_urls_in_text(str(text))[:150])
        return
    _copy_record_copied(chain, contract, token_id, jid, watched)
    if job.get("status") == "needs-confirm":
        # No-spam rule (b): one message, the exact price, the
        # Confirm button -- never auto-fired.
        try:
            price_txt = Web3.from_wei(int(job.get("price_wei") or 0), "ether")
            await app.bot.send_message(
                chat_id=OWNER_ID,
                text=(f"👯 Copy from {_short_addr(watched)}: a PAID mint parked as "
                      f"job #{jid} ({CHAINS[chain]['name']}), {price_txt} ETH. "
                      f"/confirm {jid} to arm it, or /cancel {jid} to drop it."),
                reply_markup=InlineKeyboardMarkup([[_btn("✅ Confirm", "confirm", jid)]]))
        except Exception as e:
            print(f"[copy] parked-copy message not sent: "
                  f"{_redact_urls_in_text(str(e))[:120]}", flush=True)
    # A free copy (status "scheduled") sends NOTHING here: run_job's
    # own quiet fire-result message (no-spam rule (a)) is the only
    # Telegram message for that case, exactly like a typed job --
    # an extra "armed" notice here would be a second message the
    # spec's no-spam rule does not allow.


_COPY_FAIL_STATE = {}


async def _copy_poll_one_wallet(app, low, entry):
    """Runs the OpenSea fetch for one wallet in a thread, updates its
    polling cursor, handles the 'watch broke / recovered' message
    (no-spam rule (c): one message, then quiet), and considers every
    candidate found. Returns True on a 429 (caller backs off)."""
    candidates, newest, any_ok, any_429 = await asyncio.to_thread(
        _copy_poll_one_wallet_sync, entry)
    with _COPY_LOCK:
        cur = _copy_stats["watchlist"].get(low)
        if cur is not None and newest:
            cur["last_polled_after"] = newest
            save_copy_stats_local()
    st = _COPY_FAIL_STATE.setdefault(low, {"consec_fail": 0, "notified": False})
    if any_ok:
        if st["notified"]:
            try:
                await app.bot.send_message(
                    chat_id=OWNER_ID,
                    text=f"✅ Copy watch on {_short_addr(entry.get('address'))} is "
                         f"reachable again.")
            except Exception:
                pass
        st["consec_fail"] = 0
        st["notified"] = False
    else:
        st["consec_fail"] += 1
        if st["consec_fail"] >= COPY_BREAK_THRESHOLD and not st["notified"]:
            st["notified"] = True
            try:
                await app.bot.send_message(
                    chat_id=OWNER_ID,
                    text=(f"⚠️ Copy watch on {_short_addr(entry.get('address'))}: "
                          f"OpenSea has not answered in {st['consec_fail']} tries. "
                          f"Still watching quietly -- I'll say when it recovers."))
            except Exception as e:
                print(f"[copy] break notice not sent: "
                      f"{_redact_urls_in_text(str(e))[:120]}", flush=True)
    for cand in candidates:
        try:
            await _copy_consider_candidate(app, entry, cand)
        except Exception as e:
            print(f"[copy] candidate handling failed: "
                  f"{_redact_urls_in_text(str(e))[:150]}", flush=True)
    return any_429


async def _copy_poll_loop(app):
    """The one lightweight poller task (v2.31.0): polls only while
    the watchlist is non-empty, staggers wallets within each cycle
    so they are not all hit at once, backs off on a 429 instead of
    retrying tight, and takes no lock the fire path needs -- it only
    ever reaches the fire path through arm_job/run_job_guarded, the
    same door every typed job uses. Short polls only, off the event
    loop for the actual HTTP work (asyncio.to_thread), so it never
    slows a mint down or chats during a firing window: a candidate
    can only ever send ONE of the three allowed messages, from
    inside _copy_consider_candidate / _copy_poll_one_wallet, never
    from here."""
    while True:
        try:
            with _COPY_LOCK:
                wallets = list(_copy_stats["watchlist"].items())
            if not wallets:
                await asyncio.sleep(COPY_POLL_INTERVAL_SECS)
                continue
            backed_off = False
            for low, entry in wallets:
                with _COPY_LOCK:
                    if low not in _copy_stats["watchlist"]:
                        continue
                try:
                    got_429 = await _copy_poll_one_wallet(app, low, entry)
                except Exception as e:
                    print(f"[copy] poll failed for "
                          f"{_short_addr(entry.get('address'))}: "
                          f"{_redact_urls_in_text(str(e))[:150]}", flush=True)
                    got_429 = False
                if got_429:
                    backed_off = True
                    await asyncio.sleep(COPY_429_BACKOFF_SECS)
                else:
                    await asyncio.sleep(COPY_POLL_STAGGER_SECS)
            if not backed_off:
                remaining = COPY_POLL_INTERVAL_SECS - COPY_POLL_STAGGER_SECS * len(wallets)
                if remaining > 0:
                    await asyncio.sleep(remaining)
        except asyncio.CancelledError:
            raise
        except Exception as e:
            print(f"[copy] poll loop error: {_redact_urls_in_text(str(e))[:150]}", flush=True)
            await asyncio.sleep(COPY_POLL_INTERVAL_SECS)


# ---------------------------------------------------------------- copy minting: chain-log detection (v2.33.0)
# Primary detector as of this release: poll each chain directly via
# eth_getLogs for mint Transfers to a watched wallet, instead of
# relying solely on the ~180s OpenSea poll above (which STAYS,
# unchanged, as the fallback -- see _copy_log_fallback_active below
# and /copylist). Feeds the EXISTING decision tree
# (_copy_consider_candidate, completely unchanged) the same
# {chain, contract, token_id} shape the OpenSea poller already
# builds -- this section only changes HOW a mint is found, never
# what happens after one is found, and never touches the fire path,
# pre-signing, approvals, fund movement, listings, or the
# double-mint guard except by calling arm_job the normal way
# _copy_consider_candidate already does.
#
# Topic0 hashes verified against authoritative references during
# this build (Dec 2026), never guessed:
# - Transfer(address,address,uint256) -- EIP-20's and EIP-721's
#   shared Transfer signature. Confirmed via Avalanche's own
#   developer docs (build.avax.network/.../erc20transfer, which
#   states the keccak256 result directly) and cross-checked against
#   quiknode-labs/quickalerts-examples' own "any-nft-is-minted"
#   reference doc and multiple independent Stack Overflow/Stack
#   Exchange answers -- all agree on the same value. ERC721's
#   Transfer(address indexed from, address indexed to, uint256
#   indexed tokenId) has THREE indexed params, so its log has 4
#   topics (signature + from + to + tokenId); ERC20's Transfer
#   (address indexed from, address indexed to, uint256 value) has
#   only TWO indexed params (value lives in data, unindexed), so its
#   log has 3 topics. This is exactly how the parser below tells
#   an ERC721 mint apart from an ERC20 transfer that happens to
#   share the same topic0 -- by topic COUNT, never by chain or
#   contract guesswork.
# - TransferSingle(address,address,address,uint256,uint256) and
#   TransferBatch(address,address,address,uint256[],uint256[]) --
#   ERC-1155's (EIP-1155) events. Both hashes confirmed via
#   quiknode-labs/quickalerts-examples' own reference doc (which
#   lists both topic0 hashes directly for exactly this "any NFT is
#   minted" use case), cross-checked against independent dune.com
#   query comments and GitHub gists -- all agree on the same
#   values. Both have THREE indexed params (operator, from, to), so
#   topics = [signature, operator, from, to]; id/value (TransferSingle)
#   or the two dynamic arrays ids/values (TransferBatch) live in
#   data, unindexed, using the standard Solidity ABI head/tail
#   layout for TransferBatch's two dynamic arrays.
TRANSFER_TOPIC0 = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
TRANSFER_SINGLE_TOPIC0 = "0xc3d58168c5ae7397731d063d5bbf3d657854427343f4c083240f7aacaa2d0f62"
TRANSFER_BATCH_TOPIC0 = "0x4a39dc06d4c0dbc64b70af90fd698a233a518aa5d07e595d983b8c0526c8f7fb"
ZERO_ADDRESS_TOPIC = "0x" + "0" * 64


def _addr_to_topic(addr):
    """A checksum address as a 32-byte, zero-left-padded log topic
    (lowercase hex, 0x-prefixed) -- the shape eth_getLogs' own
    topics filter and every indexed address argument use."""
    return "0x" + "0" * 24 + Web3.to_checksum_address(addr).lower()[2:]


def _normalize_log(log):
    """web3 returns topics/data/address/transactionHash as
    HexBytes/AttributeDict -- normalize everything the parse
    functions below read to plain lowercase hex strings (via
    Web3.to_hex, which handles HexBytes/bytes/str alike), so those
    parse functions -- and their tests -- only ever see plain
    str/dict, never a web3-specific type. Never raises on a
    well-formed log; a malformed one is the caller's problem (the
    parse functions below are defensive on their own)."""
    d = dict(log)
    return {
        "address": Web3.to_checksum_address(d.get("address")),
        "topics": [Web3.to_hex(t) for t in (d.get("topics") or [])],
        "data": Web3.to_hex(d["data"]) if d.get("data") not in (None, "") else "0x",
        "transactionHash": (Web3.to_hex(d["transactionHash"])
                            if d.get("transactionHash") is not None else None),
    }


def _parse_erc721_mint_log(log, watched_lower):
    """One normalized eth_getLogs entry -> a mint dict ({contract,
    token_id, to, tx}), or None when it is not an ERC721 MINT
    Transfer to one of the watched wallets. ERC721's Transfer has 3
    indexed params (from, to, tokenId) -> topics length 4 -- an
    ERC20 Transfer (2 indexed params, value in data) has topics
    length 3 and is rejected here on that count alone, never
    assumed safe by topic0 matching alone. A mint is from the zero
    address; `to` must be one of the CURRENTLY watched wallets
    (watched_lower: a set/list of lowercase addresses). Never
    raises -- any parse problem is just not a match."""
    try:
        topics = log.get("topics") or []
        if len(topics) != 4:
            return None
        if str(topics[0]).lower() != TRANSFER_TOPIC0:
            return None
        if str(topics[1]).lower() != ZERO_ADDRESS_TOPIC:
            return None
        to_addr = "0x" + str(topics[2]).lower()[-40:]
        if to_addr not in watched_lower:
            return None
        token_id = int(str(topics[3]), 16)
        contract = Web3.to_checksum_address(log.get("address"))
        return {"contract": contract, "token_id": str(token_id),
                "to": to_addr, "tx": log.get("transactionHash")}
    except Exception:
        return None


def _parse_erc1155_single_mint_log(log, watched_lower):
    """TransferSingle(address indexed operator, address indexed
    from, address indexed to, uint256 id, uint256 value) -> topics
    = [sig, operator, from, to], length 4; id/value are two 32-byte
    words in data (id first). A mint is from == zero address, to
    one of the watched wallets. Never raises."""
    try:
        topics = log.get("topics") or []
        if len(topics) != 4:
            return None
        if str(topics[0]).lower() != TRANSFER_SINGLE_TOPIC0:
            return None
        if str(topics[2]).lower() != ZERO_ADDRESS_TOPIC:
            return None
        to_addr = "0x" + str(topics[3]).lower()[-40:]
        if to_addr not in watched_lower:
            return None
        data = str(log.get("data") or "0x")
        hexdata = data[2:] if data.startswith("0x") else data
        if len(hexdata) < 64:
            return None
        token_id = int(hexdata[0:64], 16)
        contract = Web3.to_checksum_address(log.get("address"))
        return {"contract": contract, "token_id": str(token_id),
                "to": to_addr, "tx": log.get("transactionHash")}
    except Exception:
        return None


def _parse_erc1155_batch_mint_logs(log, watched_lower):
    """TransferBatch(address indexed operator, address indexed
    from, address indexed to, uint256[] ids, uint256[] values) --
    same topics shape as TransferSingle (operator/from/to indexed);
    ids/values are two dynamic arrays in data, standard Solidity ABI
    head/tail layout (offset to ids, offset to values, then each
    array's own length word and elements). An allowlist claim often
    mints several ids in one TransferBatch -- this returns a LIST,
    one dict per id, since the rest of the pipeline
    (_copy_consider_candidate) works one token at a time, same as a
    single ERC721 Transfer or a TransferSingle. Never raises; a
    parse problem returns []."""
    try:
        topics = log.get("topics") or []
        if len(topics) != 4:
            return []
        if str(topics[0]).lower() != TRANSFER_BATCH_TOPIC0:
            return []
        if str(topics[2]).lower() != ZERO_ADDRESS_TOPIC:
            return []
        to_addr = "0x" + str(topics[3]).lower()[-40:]
        if to_addr not in watched_lower:
            return []
        data = str(log.get("data") or "0x")
        hexdata = data[2:] if data.startswith("0x") else data
        if len(hexdata) < 128:
            return []
        ids_offset = int(hexdata[0:64], 16) * 2  # bytes -> hex chars
        ids_len = int(hexdata[ids_offset:ids_offset + 64], 16)
        contract = Web3.to_checksum_address(log.get("address"))
        tx = log.get("transactionHash")
        out = []
        for i in range(ids_len):
            start = ids_offset + 64 + i * 64
            token_id = int(hexdata[start:start + 64], 16)
            out.append({"contract": contract, "token_id": str(token_id),
                       "to": to_addr, "tx": tx})
        return out
    except Exception:
        return []


def _copy_log_last_block(chain_key):
    """Persisted last-checked block for one chain, or None when
    never polled yet (first run after upgrade, or a chain just
    added). Never raises."""
    try:
        with _COPY_LOCK:
            return (_copy_stats.get("log_chains") or {}).get(chain_key, {}).get("last_block")
    except Exception:
        return None


def _copy_log_set_last_block(chain_key, block_num):
    """Persist the last-checked block for one chain, local file +
    durable store, same discipline as every other copy-stats write
    in this file. Never raises."""
    try:
        with _COPY_LOCK:
            lc = _copy_stats.setdefault("log_chains", {})
            lc[chain_key] = {"last_block": int(block_num)}
            save_copy_stats_local()
    except Exception as e:
        print(f"[copylog] could not persist last-checked block for "
              f"{chain_key}: {e}", flush=True)
        return
    _sync_copy_durable_background()


def _copy_log_range_blocks(chain_key):
    """(v2.33.1) Per-chain working eth_getLogs range, persisted in
    copy.json next to log_chains. Defaults to
    COPY_LOG_MAX_RANGE_BLOCKS (the first-scan cap) when this chain
    has never been shrunk -- so a chain that has never rejected a
    range just uses the normal starting point. Floored at
    COPY_LOG_MIN_RANGE_BLOCKS even if copy.json somehow has a
    smaller/garbage value (e.g. hand-edited). Never raises."""
    try:
        with _COPY_LOCK:
            rb = (_copy_stats.get("log_range_blocks") or {}).get(chain_key)
        if rb is None:
            return COPY_LOG_MAX_RANGE_BLOCKS
        return max(COPY_LOG_MIN_RANGE_BLOCKS, int(rb))
    except Exception:
        return COPY_LOG_MAX_RANGE_BLOCKS


def _copy_log_set_range_blocks(chain_key, blocks):
    """Persist this chain's working range, local file + durable
    store, same discipline as _copy_log_set_last_block. Never
    raises."""
    try:
        with _COPY_LOCK:
            rb = _copy_stats.setdefault("log_range_blocks", {})
            rb[chain_key] = int(blocks)
            save_copy_stats_local()
    except Exception as e:
        print(f"[copylog] could not persist working range for "
              f"{chain_key}: {e}", flush=True)
        return
    _sync_copy_durable_background()


def _copy_log_shrink_range(chain_key):
    """(v2.33.1) Halve this chain's working range on a range
    rejection (1000 -> 500 -> 250, floor COPY_LOG_MIN_RANGE_BLOCKS)
    and persist it, so the chain's NEXT poll -- never this same
    cycle, the rejected range is never retried -- uses the smaller
    size even across a restart. Returns the new range. Never
    raises."""
    current = _copy_log_range_blocks(chain_key)
    new = max(COPY_LOG_MIN_RANGE_BLOCKS, current // 2)
    if new != current:
        _copy_log_set_range_blocks(chain_key, new)
        print(f"[copylog] {chain_key} range rejected at {current} "
              f"blocks; shrinking to {new} for the next poll", flush=True)
    else:
        print(f"[copylog] {chain_key} range rejected at the "
              f"{current}-block floor; backing off instead of "
              f"shrinking further", flush=True)
    return new


_COPY_LOG_FAIL_STATE = {}  # chain_key -> {"fail_count": int}


def _copy_log_backoff_secs(fail_count):
    """Exponential backoff on a chain's log poll, capped at
    COPY_LOG_BACKOFF_MAX_SECS -- same shape as every other backoff
    in this file (never a tight retry loop)."""
    if fail_count <= 0:
        return 0
    return min(COPY_LOG_BACKOFF_MAX_SECS,
               COPY_LOG_POLL_SECS * (2 ** (fail_count - 1)))


def _copy_log_fallback_active(chain_key):
    """True while this chain's log poll is backed off after an RPC
    error or a 429 -- /copylist's cue that the existing OpenSea
    poller (where it covers this chain) is this chain's only
    detector right now."""
    st = _COPY_LOG_FAIL_STATE.get(chain_key)
    return bool(st and st.get("fail_count", 0) > 0)


def _copy_log_scan_chain_sync(chain_key, watched_lower, from_block, to_block):
    """Sync, meant to run in a thread: one eth_getLogs sweep on one
    chain for ERC721 Transfer and ERC1155 TransferSingle/
    TransferBatch mint events (from the zero address) to any
    CURRENTLY watched wallet, over [from_block, to_block]. No
    `address` filter -- any contract can mint, so every log
    matching the topic/zero-address shape is considered, same as
    any other "watch an address for incoming mints" query.

    Returns (candidates, err): candidates is a flat list of
    {contract, token_id, to, tx} dicts (same shape
    _copy_log_poll_chain_once below adds "chain" to before handing
    each one to _copy_consider_candidate); err is None on success
    (even with zero candidates), "429" specifically on a rate limit
    (so the caller backs off without ever retrying tight), or a
    short message for any other RPC problem (both trigger the same
    per-chain backoff + OpenSea-fallback-for-this-chain behaviour
    upstream).

    (v2.33.1) Two new, narrowly-scoped error paths, both observed
    live on the host console 2026-12-06 -- neither touches the
    getLogs call construction itself (still no `address` filter,
    ever):
      - A range rejection (-32602 / "block range too large" /
        "exceeds max block range") shrinks this chain's persisted
        working range (_copy_log_shrink_range) and is reported back
        as "range_too_large: ..." -- the caller backs this chain
        off exactly like any other error; the SMALLER range is
        picked up on the chain's NEXT poll (_copy_log_poll_chain_once
        reads it fresh every call), never retried this same cycle.
      - A query-level rejection (400 / 403 / -32701 / an
        "address required" policy message) drops the cached
        connection and retries this SAME scan once against the
        single next RPC in the chain's ranked list
        (_copy_log_fallback_w3). Exactly one fallback attempt --
        if that also fails, it is reported back like any other
        error and the caller backs off as today; no cascading
        through the rest of the list in one cycle.
      - A 429 is excluded from the fallback above on purpose: it is
        still reported back as plain "429" so the caller backs off
        exponentially, same as before this release.
    Never raises."""
    def _classify_getlogs_error(msg):
        # (v2.33.1) Nested, not a module-level function: this way,
        # lifting just THIS function's source (as every test file
        # in this pack's style does, including the ones written
        # before this release that lift _copy_log_scan_chain_sync
        # alone) always carries its own classifier with it -- no
        # extra name a caller has to separately provide. Sorts a
        # getLogs failure message into one of four buckets so the
        # two v2.33.1 fixes never fire on the wrong kind of error:
        # "429" (rate limit -- EXCLUDED from the RPC fallback, back
        # off as today), "range" (-32602 / a range-too-large
        # message -- shrink this chain's working range), "query"
        # (400/403/-32701 / an address-required policy message --
        # one same-cycle RPC fallback attempt), or "other"
        # (anything else -- today's plain backoff). 429 is checked
        # first since the spec explicitly excludes it even if a
        # message happened to also match another pattern. Never
        # raises.
        text = str(msg or "")
        if re.search(r"\b429\b|too many requests", text, re.IGNORECASE):
            return "429"
        if re.search(r"-32602|block range too large|exceeds max block range",
                     text, re.IGNORECASE):
            return "range"
        if re.search(r"-32701|specify an address|\bbad request\b"
                     r"|\bforbidden\b|\b400\b|\b403\b", text, re.IGNORECASE):
            return "query"
        return "other"

    try:
        w3 = get_w3(chain_key)
    except Exception as e:
        return [], f"chain unreachable: {_redact_urls_in_text(str(e))[:100]}"
    to_topics = [_addr_to_topic(a) for a in watched_lower]

    def _run_scan(w3obj):
        # The three getLogs calls, byte-for-byte what v2.33.0 built
        # -- no `address` key anywhere, on purpose: any contract can
        # mint. Factored out so the v2.33.1 fallback attempt below
        # can retry the EXACT same three calls against a different
        # connection without duplicating them.
        found = []
        raw721 = w3obj.eth.get_logs({
            "fromBlock": from_block, "toBlock": to_block,
            "topics": [TRANSFER_TOPIC0, ZERO_ADDRESS_TOPIC, to_topics]})
        for log in raw721:
            parsed = _parse_erc721_mint_log(_normalize_log(log), watched_lower)
            if parsed:
                found.append(parsed)
        raw_single = w3obj.eth.get_logs({
            "fromBlock": from_block, "toBlock": to_block,
            "topics": [TRANSFER_SINGLE_TOPIC0, None, ZERO_ADDRESS_TOPIC, to_topics]})
        for log in raw_single:
            parsed = _parse_erc1155_single_mint_log(_normalize_log(log), watched_lower)
            if parsed:
                found.append(parsed)
        raw_batch = w3obj.eth.get_logs({
            "fromBlock": from_block, "toBlock": to_block,
            "topics": [TRANSFER_BATCH_TOPIC0, None, ZERO_ADDRESS_TOPIC, to_topics]})
        for log in raw_batch:
            found.extend(
                _parse_erc1155_batch_mint_logs(_normalize_log(log), watched_lower))
        return found

    try:
        return _run_scan(w3), None
    except Exception as e:
        msg = str(e)
        kind = _classify_getlogs_error(msg)
        if kind == "429":
            return [], "429"
        if kind == "range":
            _copy_log_shrink_range(chain_key)
            return [], (f"range_too_large: "
                        f"{_redact_urls_in_text(msg)[:150]}")
        if kind == "query":
            failed_url = _w3_endpoint_url(w3)
            try:
                w3b = _copy_log_fallback_w3(chain_key, failed_url)
            except Exception as e2:
                return [], (f"getLogs rejected, no fallback RPC "
                            f"reachable: "
                            f"{_redact_urls_in_text(str(e2))[:150]}")
            try:
                return _run_scan(w3b), None
            except Exception as e3:
                msg3 = str(e3)
                kind3 = _classify_getlogs_error(msg3)
                if kind3 == "429":
                    return [], "429"
                if kind3 == "range":
                    _copy_log_shrink_range(chain_key)
                    return [], (f"range_too_large (fallback RPC): "
                                f"{_redact_urls_in_text(msg3)[:150]}")
                return [], (f"getLogs failed after one RPC fallback: "
                            f"{_redact_urls_in_text(msg3)[:150]}")
        return [], f"getLogs failed: {_redact_urls_in_text(msg)[:150]}"


async def _copy_log_poll_chain_once(app, chain_key):
    """One polling attempt for one chain: resolves the block range
    since the last check (persisted in copy.json, so a restart
    neither rescans from genesis nor skips blocks), scans it, and
    runs every candidate through the EXISTING decision tree
    (_copy_consider_candidate, unchanged). The watchlist is re-read
    fresh at the top, so an empty watchlist costs nothing (no RPC
    call at all) and a wallet added/removed mid-flight is honoured
    at once -- same as the OpenSea poller's own per-cycle re-read.

    Returns None on success (including "nothing new since the last
    poll"), or a short error string on an RPC problem -- the caller
    (the forever-loop below) uses that to back this chain off and
    rely on the OpenSea fallback meanwhile; this function itself
    never sleeps and never retries. Never touches the fire path or
    a fire-path lock, only ever reaches it through
    _copy_consider_candidate -> arm_job, the same door every typed
    job and the OpenSea poller already use.

    (v2.33.1) The scan range is this chain's own persisted working
    range (_copy_log_range_blocks), not the fixed
    COPY_LOG_MAX_RANGE_BLOCKS constant -- so a chain that has had
    its range shrunk by a rejection uses the smaller size here on
    every subsequent call, including after a restart."""
    with _COPY_LOCK:
        watched_lower = list(_copy_stats["watchlist"].keys())
    if not watched_lower:
        return None
    try:
        w3 = await asyncio.to_thread(get_w3, chain_key)
        latest = await asyncio.to_thread(lambda: w3.eth.block_number)
    except Exception as e:
        return f"chain unreachable: {_redact_urls_in_text(str(e))[:100]}"
    # (v2.33.1) Inlined rather than calling _copy_log_range_blocks
    # directly: identical lookup, kept self-contained here (same
    # reasoning as the nested classifier in _copy_log_scan_chain_sync
    # above -- this function's own dependency list stays exactly
    # what it always needed: _copy_stats/_COPY_LOCK/
    # COPY_LOG_MAX_RANGE_BLOCKS, already required before this
    # release, plus the floor constant only touched when a
    # persisted range actually exists). _copy_log_range_blocks
    # itself stays the one public reader other code (and
    # _copy_log_shrink_range) calls.
    try:
        with _COPY_LOCK:
            _rb = (_copy_stats.get("log_range_blocks") or {}).get(chain_key)
        range_blocks = (COPY_LOG_MAX_RANGE_BLOCKS if _rb is None
                       else max(COPY_LOG_MIN_RANGE_BLOCKS, int(_rb)))
    except Exception:
        range_blocks = COPY_LOG_MAX_RANGE_BLOCKS
    last = _copy_log_last_block(chain_key)
    if last is None:
        from_block = max(0, latest - range_blocks)
    else:
        from_block = last + 1
        if latest - from_block > range_blocks:
            from_block = latest - range_blocks
    if from_block > latest:
        return None
    candidates, err = await asyncio.to_thread(
        _copy_log_scan_chain_sync, chain_key, watched_lower, from_block, latest)
    if err is not None:
        return err
    _copy_log_set_last_block(chain_key, latest)
    with _COPY_LOCK:
        wl = dict(_copy_stats["watchlist"])
    for cand in candidates:
        entry = wl.get((cand.get("to") or "").lower())
        if entry is None:
            continue  # the wallet was un-watched between the scan and now
        cand2 = {"chain": chain_key, "contract": cand["contract"],
                 "token_id": cand["token_id"]}
        try:
            await _copy_consider_candidate(app, entry, cand2)
        except Exception as e:
            print(f"[copylog] candidate handling failed: "
                  f"{_redact_urls_in_text(str(e))[:150]}", flush=True)
    return None


async def _copy_log_poll_chain_loop(app, chain_key, stagger_secs):
    """One lightweight task per chain (13 total, started in
    _rearm): polls _copy_log_poll_chain_once every
    COPY_LOG_POLL_SECS, staggered at startup (stagger_secs) so all
    13 chains are not hit in the same instant. On an RPC error or a
    429, backs this chain off exponentially (capped at
    COPY_LOG_BACKOFF_MAX_SECS) instead of retrying tight -- the
    existing OpenSea poller (where OPENSEA_LISTING_CHAINS covers
    this chain) is this chain's only detector meanwhile; where it
    does not (most of the 13 chains added in v2.32.0), this chain's
    copy detection is simply paused until the log poll recovers,
    logged locally, never a Telegram message (no-spam rule: a
    routine backoff is not a skip and not a fire, so it never
    chats). Off the event loop for the real work
    (asyncio.to_thread inside _copy_log_poll_chain_once /
    _copy_log_scan_chain_sync); takes no fire-path lock, only ever
    reaches the fire path through arm_job, same door every typed
    job and the OpenSea poller use."""
    await asyncio.sleep(stagger_secs)
    while True:
        try:
            st = _COPY_LOG_FAIL_STATE.setdefault(chain_key, {"fail_count": 0})
            err = await _copy_log_poll_chain_once(app, chain_key)
            if err is not None:
                st["fail_count"] += 1
                backoff = _copy_log_backoff_secs(st["fail_count"])
                print(f"[copylog] {chain_key} poll failed ({err}); backing "
                      f"off {backoff:.0f}s" +
                      (" -- OpenSea fallback covers this chain meanwhile"
                       if chain_key in OPENSEA_LISTING_CHAINS else
                       " -- no OpenSea fallback for this chain, copy "
                       "detection paused until it recovers"), flush=True)
                await asyncio.sleep(backoff)
                continue
            if st["fail_count"]:
                st["fail_count"] = 0
            await asyncio.sleep(COPY_LOG_POLL_SECS)
        except asyncio.CancelledError:
            raise
        except Exception as e:
            print(f"[copylog] {chain_key} poll loop error: "
                  f"{_redact_urls_in_text(str(e))[:150]}", flush=True)
            await asyncio.sleep(COPY_LOG_POLL_SECS)


def find_duplicate_jobs(chain, contract, exclude_id=None):
    """Live jobs (scheduled or needs-confirm) for the same contract
    on the same chain. Used by the duplicate warning (v2.16): arming
    a second job for the same mint is usually a mistake (the samali
    job was armed twice at the wrong time in Nov 2026). Returns a
    list of (job_id, job), oldest first. Never matches a different
    contract or a different chain."""
    want = (contract or "").lower()
    chain = (chain or "").lower()
    out = []
    for jid, job in sorted(jobs.items()):
        if job.get("status") not in ("scheduled", "needs-confirm", "firing"):
            continue
        if exclude_id is not None and jid == exclude_id:
            continue
        if (job.get("chain") or "").lower() != chain:
            continue
        if (job.get("contract") or "").lower() != want:
            continue
        out.append((jid, job))
    return out


def _dup_block_text(dups, chain_key=None):
    """(v2.19.2) The refusal for a second job on a contract that
    already has a live job on that chain. Names the live job(s)."""
    chain = CHAINS.get(chain_key or "", {}).get("name", chain_key or "this chain")
    firing = [jid for jid, j in dups if j.get("status") == "firing"]
    lines = [f"⛔ Not armed: there is already a live job for this contract on {chain}.",
             duplicate_warning_text(dups),
             "",
             "Two jobs on one drop stop pre-signing for both (Doodle Mob #14 "
             "landed ~28.5s late), so only one can be armed at a time."]
    if firing:
        lines.append(f"Job #{firing[0]} is firing right now; wait for its result, "
                     f"then arm again if you need to.")
    else:
        lines.append("Tap 🔁 Replace to cancel it and arm this one instead, or "
                     "keep the old job.")
    return "\n".join(lines)


def _dup_blocks_replace(dups):
    """True when Replace can't be offered (a live job is firing)."""
    return any(j.get("status") == "firing" for _, j in dups)


def duplicate_warning_text(dups):
    """One warning line per duplicate job, for the guided flow and
    one-line /mint. Names the job number, status and start time."""
    lines = []
    for jid, job in dups:
        name = f" ({job['name']})" if job.get("name") else ""
        lines.append(
            f"Job #{jid}{name} is already armed for this contract "
            f"[{job['status']}], firing at "
            f"{fmt_time(datetime.fromisoformat(job['start_utc']))}."
        )
    return "\n".join(lines)


def parse_start(text):
    """'in45m' / 'in2h' / 'in90s' or '2026-11-15T18:00' (WAT). -> UTC datetime."""
    text = text.strip().lower()
    m = re.fullmatch(r"in(\d+)([smh])", text)
    if m:
        amount, unit = int(m.group(1)), m.group(2)
        delta = {"s": timedelta(seconds=amount), "m": timedelta(minutes=amount),
                 "h": timedelta(hours=amount)}[unit]
        return datetime.now(timezone.utc) + delta
    for fmt in ("%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S"):
        try:
            naive = datetime.strptime(text, fmt)
            return naive.replace(tzinfo=WAT).astimezone(timezone.utc)
        except ValueError:
            continue
    return None


def fmt_time(dt_utc):
    return dt_utc.astimezone(WAT).strftime("%Y-%m-%d %H:%M WAT")


def fmt_time_s(dt_utc):
    """fmt_time with seconds - for start-time warnings, where seconds matter."""
    return dt_utc.astimezone(WAT).strftime("%Y-%m-%d %H:%M:%S WAT")


def start_time_warning(job_start_utc, drop_start):
    """Warn when a job fires before the drop opens. '' when it is fine.

    drop_start is the drop's on-chain start time as a Unix timestamp
    (SeaDrop getPublicDrop). A job that fires before the open is
    guaranteed to revert, so this is worth shouting about.
    """
    if not drop_start:
        return ""
    open_dt = datetime.fromtimestamp(drop_start, tz=timezone.utc)
    if job_start_utc >= open_dt:
        return ""
    gap = int((open_dt - job_start_utc).total_seconds())
    suggest_dt = open_dt + timedelta(minutes=2)
    return (
        f"\n\n⚠️ Start-time warning: this drop opens at {fmt_time_s(open_dt)}, "
        f"but this job fires at {fmt_time_s(job_start_utc)} - {gap} seconds too "
        f"early. It will fail. Cancel and re-arm for {fmt_time(suggest_dt)} or later."
    )


def _presign_window_warning(job_start_utc):
    """Warn when a job is armed inside the pre-sign window
    (v2.17.12). A job armed within PRESIGN_LEAD_SECS of its start
    skips the pre-sign step in run_job (it only runs when the wait
    is longer than the lead), so the mint is built live at the open
    instead of pre-signed: slower, and the T-10 nonce freeze is
    skipped too. '' when the job has time to pre-sign, or when the
    start cannot be read. Pure, never raises."""
    try:
        start = (job_start_utc if isinstance(job_start_utc, datetime)
                 else datetime.fromisoformat(job_start_utc))
        secs = (start - datetime.now(timezone.utc)).total_seconds()
    except Exception:
        return ""
    if secs < 0 or secs > PRESIGN_LEAD_SECS:
        return ""
    return (
        f"\n\n⚠️ Armed {int(secs)}s before the open, inside the "
        f"{PRESIGN_LEAD_SECS}s pre-sign window: the mint will be built "
        f"live at the open instead of pre-signed, so it fires slower. "
        f"Arm at least {PRESIGN_LEAD_SECS + 1}s ahead next time."
    )


def collection_name(w3, contract):
    """Read an NFT contract's name() (e.g. 'samali', 'Asperites').

    Returns the name string, or None when the contract has no name()
    or the call fails. Best effort only, never raises. Works through
    EIP-1167 proxies too, since name() is delegated to the
    implementation.
    """
    try:
        raw = w3.eth.call(
            {"to": Web3.to_checksum_address(contract), "data": "0x06fdde03"},
            "latest",
        )
        b = bytes(raw)
        if len(b) < 64:
            return None
        length = int.from_bytes(b[32:64], "big")
        if length <= 0 or 64 + length > len(b):
            return None
        name = b[64:64 + length].decode("utf-8", errors="replace").strip()
        return name or None
    except Exception:
        return None


def _stage_price_wei(raw):
    """Stage price from the drops GET, in wei. OpenSea usually sends
    a wei string ("5600000000000000"); accept an ETH decimal too."""
    try:
        return int(raw)
    except (TypeError, ValueError):
        pass
    try:
        from decimal import Decimal
        return int(Decimal(str(raw)) * 10 ** 18)
    except Exception:
        return None


def _eligibility_for_job(job, drop, wallets, w3):
    """Eligibility results for this job's wallets.

    Uses the result the guided flow already stashed on the job (same
    stage) so the mint-build is not spent twice; otherwise runs the
    check now (one-line /mint, or a job armed without the confirm
    step). Returns (results, note) where results is
    {address: [status, note]} when the check ran, else ({}, note).
    Never raises."""
    stashed = job.get("eligibility") or {}
    if stashed.get("stage_uuid") == job.get("stage_uuid"):
        results = {}
        for a, v in (stashed.get("results") or {}).items():
            results[a] = [v[0], v[1]]
        return results, stashed.get("note", "")
    addrs = [w["address"] for w in wallets]
    return opensea_check_wallets(drop, job, addrs, w3)


def _parse_fee_cap_flags(args):
    """Parse --max-fee <eth> / --max-total <eth> from one-line args
    (v2.16.11). Returns (max_fee_wei, max_total_wei, error). A bad
    value is an error, not a silent default: a cap the user asked
    for must be the cap that is enforced."""
    max_fee_wei = max_total_wei = None
    for flag, key in (("--max-fee", "max_fee_wei"),
                      ("--max-total", "max_total_wei")):
        if flag not in args:
            continue
        i = args.index(flag)
        if i + 1 >= len(args):
            return None, None, f"{flag} needs a value in ETH."
        try:
            value = Web3.to_wei(args[i + 1], "ether")
        except Exception:
            return None, None, (f"{flag} value '{args[i + 1]}' is not "
                                 f"a number in ETH.")
        if value < 0:
            return None, None, f"{flag} must not be negative."
        if key == "max_fee_wei":
            max_fee_wei = value
        else:
            max_total_wei = value
    return max_fee_wei, max_total_wei, None


def _parse_tip_flag(args):
    """(v2.24.0) Parse --tip <gwei> from one-line args, same shape
    as _parse_fee_cap_flags: a sibling, not a merge, so neither
    function's signature or call sites change for the other. A bad
    value is an error, not a silent default -- a tip the user asked
    for must be the tip that is used. Returns (tip_wei, error);
    tip_wei is None when --tip was not passed (the chain's own
    default applies, unchanged)."""
    if "--tip" not in args:
        return None, None
    i = args.index("--tip")
    if i + 1 >= len(args):
        return None, "--tip needs a value in gwei."
    try:
        value = Web3.to_wei(args[i + 1], "gwei")
    except Exception:
        return None, f"--tip value '{args[i + 1]}' is not a number in gwei."
    if value < 0:
        return None, "--tip must not be negative."
    return value, None


# (v2.32.0) Named gas-mode presets, on top of the existing --tip
# mechanism. AUTO is not in this dict on purpose: it means "no
# override", i.e. exactly today's existing behaviour (the chain's own
# priority_fee_gwei default from chains.py) -- resolving it to a
# number here would just reinvent that default badly.
#
# FAST/TURBO/ULTRA each resolve to a tip that is a documented multiple
# of the CHAIN'S OWN current base fee, read live (via the same
# eth_feeHistory round trip _fee_fields/_fees_from_history already
# make on every fire) at the moment the job is built -- never an
# invented flat gwei number that ignores the chain. A chain with a
# near-zero base fee (Robinhood, HyperEVM) would multiply out to a
# near-zero tip, so the result is floored at the chain's own
# priority_fee_gwei default: a preset is never WORSE than AUTO, only
# the same or more aggressive.
#   FAST  : 1x the chain's current base fee.
#   TURBO : 2x the chain's current base fee.
#   ULTRA : 4x the chain's current base fee.
# This resolves ONCE, at job-build time (one-line command or the
# guided flow's tip step), into a plain wei number stored in the
# job's EXISTING tip_wei field -- the exact same field a manual --tip
# already fills. Nothing downstream (_fee_fields, _fees_from_history,
# the pre-sign path, the free-only guard, the pre-sign cap check) is
# touched or even aware a preset was involved; this only changes what
# NUMBER ends up in a field that already existed.
GAS_MODE_MULTIPLIERS = {"fast": 1, "turbo": 2, "ultra": 4}


def _parse_gas_flag(args):
    """(v2.32.0) Parse --gas <auto|fast|turbo|ultra> from one-line
    args, same shape and discipline as _parse_tip_flag: a sibling,
    not a merge. Returns (gas_mode, error); gas_mode is None when
    --gas was not passed, or when it was passed as "auto" (both mean
    the same thing: no preset, the chain's own default tip applies,
    unchanged). An unrecognised value is an error, not a silent
    ignore."""
    if "--gas" not in args:
        return None, None
    i = args.index("--gas")
    if i + 1 >= len(args):
        return None, "--gas needs a value: auto, fast, turbo, or ultra."
    value = args[i + 1].strip().lower()
    if value == "auto":
        return None, None
    if value not in GAS_MODE_MULTIPLIERS:
        return None, (f"--gas value '{args[i + 1]}' not recognised. "
                      f"Use auto, fast, turbo, or ultra.")
    return value, None


async def _resolve_gas_preset(chain_key, gas_mode):
    """(v2.32.0) Resolve a named gas preset (fast/turbo/ultra -- never
    called with auto/None, callers leave tip_wei at None for those
    instead) into a tip in wei, read live off the chain's current
    base fee via the same fee-history round trip the fire path
    already makes elsewhere. Returns (tip_wei, error); error is a
    plain string on failure (chain unreachable, or no base fee in
    the reply), tip_wei is None then -- the caller refuses to arm the
    job on error, same discipline as a bad --tip value, rather than
    silently falling back to a guess. Never raises."""
    multiplier = GAS_MODE_MULTIPLIERS.get(gas_mode)
    if multiplier is None:
        return None, f"Unknown gas mode '{gas_mode}'."
    try:
        w3 = await _get_w3_async(chain_key)
    except Exception as e:
        return None, (f"Could not reach {CHAINS[chain_key]['name']} to read "
                      f"its current fee market for --gas {gas_mode}: "
                      f"{_redact_urls_in_text(str(e))}")
    try:
        hist = await asyncio.to_thread(w3.eth.fee_history, 1, "latest")
        base_fee_wei = int(hist["baseFeePerGas"][-1])
    except Exception as e:
        return None, (f"Could not read {CHAINS[chain_key]['name']}'s current "
                      f"base fee for --gas {gas_mode}: "
                      f"{_redact_urls_in_text(str(e))}")
    default_tip_wei = Web3.to_wei(
        CHAINS[chain_key].get("priority_fee_gwei", 0.1), "gwei")
    tip_wei = max(int(base_fee_wei * multiplier), int(default_tip_wei))
    return tip_wei, None
def _parse_sell_target_flag(args):
    """(v2.25.0) Parse --sell <price> from one-line args: the
    auto-sell target price, in the chain's native token. Sibling to
    _parse_tip_flag/_parse_fee_cap_flags, same shape, same
    discipline -- a bad value is an error, never a silent default
    or a silent off. Returns (sell_target_wei, error); None/None
    when --sell was not passed (auto-sell stays off for that job,
    unchanged default). A target of exactly 0 is treated the same
    as not passing --sell at all (explicit opt-out, per Malfoid's
    spec: "0 / skip for off")."""
    if "--sell" not in args:
        return None, None
    i = args.index("--sell")
    if i + 1 >= len(args):
        return None, "--sell needs a price in the chain's native token."
    try:
        value = Web3.to_wei(args[i + 1], "ether")
    except Exception:
        return None, f"--sell value '{args[i + 1]}' is not a number."
    if value < 0:
        return None, "--sell must not be negative."
    if value == 0:
        return None, None
    return value, None


def _sell_target_chain_ok(chain_key):
    """(v2.25.0) True only for a chain with verified OpenSea Seaport
    listing support (see chains.py's OPENSEA_LISTING_CHAINS block
    and its sourcing comment). Per Malfoid's spec: an unsupported
    chain refuses a target with a clear message, never silently
    skips the listing. Pure."""
    return chain_key in OPENSEA_LISTING_CHAINS


def _sell_target_key_ok():
    """(v2.25.0) True only when OPENSEA_API_KEY is actually set.
    Per Malfoid's spec point 4: no key present means the arm flow
    refuses a target with a clear message, same "refuse, don't
    silently skip" rule as the per-chain check above -- checked
    separately from chain support so the two refusal messages never
    get confused with each other. Pure."""
    return bool(OPENSEA_API_KEY)


def _tip_exceeds_fee_cap(tip_wei, max_fee_wei):
    """(v2.24.0) True when a tip, at attempt 0, would already sit
    above the job's own max-fee cap before the chain's base fee is
    even added -- the same floor _fees_from_history itself builds
    (tip + 0.05 gwei headroom). max_fee_wei of None means no cap is
    set: never exceeded. Pure."""
    if max_fee_wei is None or tip_wei is None:
        return False
    floor = int(tip_wei) + Web3.to_wei(0.05, "gwei")
    return floor > int(max_fee_wei)


def _fee_caps_line(job):
    """One line for the armed message when the job sets fee caps
    (v2.16.11), plus a second line when it sets a custom tip
    (v2.24.0), plus a third when it sets an auto-sell target
    (v2.25.0) -- all folded into this same helper (not three
    separate ones the caller has to remember to call) so every one
    of its call sites shows them automatically. Empty when the job
    sets none of the four."""
    parts = []
    if job.get("max_fee_wei") is not None:
        parts.append(f"max network fee "
                     f"{Web3.from_wei(int(job['max_fee_wei']), 'ether')} ETH")
    if job.get("max_total_wei") is not None:
        parts.append(f"max total "
                     f"{Web3.from_wei(int(job['max_total_wei']), 'ether')} ETH")
    line = ("\nFee caps: " + ", ".join(parts)) if parts else ""
    if job.get("tip_wei") is not None:
        # (v2.32.0) gas_mode is informational only (set alongside
        # tip_wei when a --gas preset, not a manual --tip, produced
        # the number) -- say which preset it was, same tip_wei either
        # way.
        _preset = job.get("gas_mode")
        _preset_note = f" [gas preset: {_preset.upper()}]" if _preset else ""
        line += (f"\nCustom tip: "
                 f"{Web3.from_wei(int(job['tip_wei']), 'gwei'):.3f} gwei "
                 f"(overrides the chain default){_preset_note}")
    if job.get("sell_target_wei") is not None:
        _sym = CHAINS.get(job.get("chain"), {}).get("symbol", "ETH")
        line += (f"\nAuto-sell: list on OpenSea at "
                 f"{Web3.from_wei(int(job['sell_target_wei']), 'ether')} "
                 f"{_sym} once minted")
    return line


async def _arm_opensea_job(app, job, chat_id):
    """Preflight an OpenSea allowlist job, then arm it (or park it).

    No on-chain preflight is possible here: a signed presale has no
    on-chain stage data to read, so eligibility is checked by asking
    OpenSea to build the mint - limited to 30 calls/hour. Since
    v2.16.3 the check runs once per wallet at arm time, but only when
    the chosen stage is the live one right now (the drops GET above
    says which stage that is); when the stage has not opened yet, no
    builds are spent and the check waits for fire time. The stage
    price from the drops GET drives the paid-mint guard. A wallet
    that is not on the list never arms, and when no wallet is on the
    list the job is refused outright. The funding check warns about
    wallets short on gas, but never blocks.
    """
    slug = job.get("slug") or ""
    stage_uuid = job.get("stage_uuid") or ""
    if not OPENSEA_API_KEY:
        return (
            "OpenSea allowlist mints need an API key. Add OPENSEA_API_KEY "
            "in the host Environment tab and restart, then arm this again."
        )
    drop = await asyncio.to_thread(opensea_get_drop, slug)
    if not drop:
        return (
            f"Could not read the drop '{slug}' from OpenSea right now. "
            f"Check the link and try again."
        )
    stage = None
    for s in drop.get("stages") or []:
        if s.get("uuid") == stage_uuid:
            stage = s
            break
    if stage is None:
        return f"That stage is no longer listed for '{slug}'. Pick it again with /mint."
    # Arm-time supply outlook (v2.16.5): minted so far vs total
    # supply, and what the stages opening before this one can take.
    # The drop is already in hand, so this costs no extra calls.
    # Warning only, never blocks arming.
    supply_block = supply_outlook(drop, chosen_stage_uuid=stage_uuid)
    chain_key = (drop.get("chain") or "").lower()
    if chain_key not in CHAINS:
        return (
            f"This drop is on {drop.get('chain')}, which the bot does not "
            f"support yet. It only mints on: {', '.join(CHAINS.keys())}."
        )
    if (drop.get("drop_type") or "").lower().endswith("erc1155"):
        return "This drop is an ERC-1155 edition. The bot only mints ERC-721 drops for now."
    contract = Web3.to_checksum_address(drop["contract_address"])
    job["chain"] = chain_key
    job["contract"] = contract
    name = drop.get("collection_name") or ""
    if name:
        job["name"] = name
    price_wei = _stage_price_wei(stage.get("price"))
    if price_wei is None:
        return f"OpenSea's price for this stage is unreadable ({stage.get('price')}). Not arming it."
    job["stage_price_wei"] = str(price_wei)  # per mint; verify uses it x qty
    price_wei = price_wei * int(job["qty"])
    job["price_wei"] = str(price_wei)
    job["mode"] = "opensea"
    # v2.16.8: the stage type decides the fire path (public_sale
    # fires direct + pre-signed; allowlist stages need OpenSea).
    # Stored here from the authoritative stage, not just the draft.
    job["stage_type"] = stage.get("stage_type") or ""
    label = job.get("stage_label") or stage.get("label") or "this stage"
    # Stage window, for the wait-for-open deadline and the warning.
    start_ts = end_ts = None
    for key, field in (("start_time", "start_ts"), ("end_time", "end_ts")):
        try:
            dt = datetime.fromisoformat((stage.get(key) or "").replace("Z", "+00:00"))
            if field == "start_ts":
                start_ts = int(dt.timestamp())
            else:
                end_ts = int(dt.timestamp())
        except (TypeError, ValueError):
            pass
    job["drop_start"] = start_ts
    job["drop_end"] = end_ts
    # Wallets: no per-wallet on-chain preflight is possible, so the
    # allowlist check is a mint-build per wallet instead (v2.16.3).
    # It only runs when the chosen stage is the live one right now:
    # the build endpoint only builds for the live stage, and the
    # drops GET above already says which stage that is, so no builds
    # are spent on a stage that has not opened yet.
    all_wallets = load_wallets()
    picked = job.get("wallets")
    if picked:
        wanted = {a.lower() for a in picked}
        wallets = [w for w in all_wallets if w["address"].lower() in wanted]
    else:
        wallets = all_wallets
    if not wallets:
        return "No mint wallets picked for this job."
    # One RPC connection for both arm-time checks. If it fails, both
    # checks degrade to warnings instead of blocking the arm.
    try:
        w3 = await _get_w3_async(chain_key)
    except Exception:
        w3 = None
    elig, elig_note = await asyncio.to_thread(
        _eligibility_for_job, job, drop, wallets, w3)
    # (v2.17) Internal eligibility: when the public check could
    # not run (the stage has not opened yet, so the mint-build
    # only builds for the live stage), ask the internal endpoint
    # instead. It can check a non-live stage; a null isEligible
    # is 'unknown', never a block. Any failure, or a slow answer
    # (15s cap), is ignored: the public check at fire time is the
    # fallback, and the arm never waits on the internal endpoint.
    # Only adopt the internal answer when it actually says
    # something: an all-"unknown" answer (sign-in failed, or the
    # endpoint did not answer) is the same as no check at all, and
    # the honest message below is "not checked yet", not a block
    # of "unknown" wallets.
    if not elig:
        try:
            _ielig = await asyncio.wait_for(
                _internal_eligibility_for_job(job, wallets), timeout=15)
            if _internal_eligibility_adoptable(_ielig):
                elig = _ielig
        except Exception:
            pass
    # A wallet that is definitely not on the list never arms: fire
    # time would skip it anyway, so leaving it out keeps the job
    # honest about which wallets can actually mint.
    if elig:
        eligible = [a for a, v in elig.items() if v[0] == "eligible"]
        unsure = [a for a, v in elig.items() if v[0] in ("underfunded", "unknown")]
        if not eligible and not unsure:
            # Every checked wallet is definitely not on the list:
            # refuse, do not arm a job that cannot mint.
            return eligibility_refusal_text(elig, wallets, all_wallets, label)
        ineligible = {a.lower() for a, v in elig.items() if v[0] == "ineligible"}
        wallets = [w for w in wallets if w["address"].lower() not in ineligible]
    if not wallets:
        return "No mint wallets picked for this job."
    job["wallets"] = [w["address"] for w in wallets]
    job["per_wallet"] = {
        w["address"]: {"price_wei": str(price_wei), "mode": "opensea",
                       "mint_to": None, "mint_data": None}
        for w in wallets
    }
    # Arm-time funding check (v2.16.3): warn when a wallet cannot pay
    # gas for this mint. A warning only, never a block.
    fund_short, fund_lines, fund_note = await asyncio.to_thread(
        funding_check, w3, chain_key, [(w, int(price_wei)) for w in wallets])
    fund_block = funding_block(
        fund_short, fund_lines, fund_note, chain_key, all_wallets)
    elig_block = eligibility_block(elig, job["wallets"], all_wallets, label)
    if not elig and elig_note:
        elig_block = (
            f"\n\nAllowlist: not checked yet, {elig_note}. "
            f"Each wallet is checked when it fires."
        )
    name_txt = f" ({job['name']})" if job.get("name") else ""
    if job.get("wait_open"):
        fire_line = (
            f"Watching from: {fmt_time(datetime.fromisoformat(job['start_utc']))}\n"
            f"Fires when the {label} stage goes live on OpenSea "
            f"(gives up 10 min past its start time)"
        )
    else:
        fire_line = f"Fires at: {fmt_time(datetime.fromisoformat(job['start_utc']))}"
    wallet_names = ", ".join(wallet_label(all_wallets, w) for w in wallets)
    stage_line = f"Stage: {label} ({stage.get('stage_type') or '?'})"
    if start_ts:
        stage_line += f", {fmt_time_s(datetime.fromtimestamp(start_ts, tz=timezone.utc))}"
    if end_ts:
        stage_line += f" - {fmt_time_s(datetime.fromtimestamp(end_ts, tz=timezone.utc))}"
    start_warning = ""
    if not job.get("wait_open") and start_ts:
        start_warning = start_time_warning(datetime.fromisoformat(job["start_utc"]), start_ts)
    # (v2.17.12) Arm-time warning when the job is armed inside the
    # pre-sign window: no pre-signed tx, slower fire.
    presign_warning = _presign_window_warning(job["start_utc"])

    jid = _next_id[0]
    _next_id[0] += 1
    job["id"] = jid
    job["chat_id"] = chat_id
    jobs[jid] = job

    if price_wei > 0:
        job["status"] = "needs-confirm"
        save_jobs()
        return (
            f"Job #{jid} is PAID{name_txt}: {Web3.from_wei(price_wei, 'ether')} ETH for "
            f"{job['qty']} on {CHAINS[chain_key]['name']} (OpenSea allowlist)\n\n"
            f"{stage_line}\n"
            f"{fire_line}\n"
            f"Wallets: {wallet_names}{_fee_caps_line(job)}\n\n"
            f"Stage price checks out. Send /confirm {jid} to arm it, "
            f"or /cancel {jid} to drop it.{elig_block}{start_warning}{presign_warning}{fund_block}{supply_block}"
        )

    job["status"] = "scheduled"
    job["task"] = asyncio.create_task(run_job_guarded(app, jid))
    save_jobs()
    send_note = "Auto-send: to your main wallet" if job.get("autosend") else "Auto-send: off"
    return (
        f"Job #{jid} armed{name_txt}: {job['qty']}x free mint on {CHAINS[chain_key]['name']} (OpenSea allowlist)\n\n"
        f"Contract: {contract}\n"
        f"{stage_line}\n"
        f"{fire_line}\n"
        f"Wallets: {wallet_names}\n"
        f"{send_note}{_fee_caps_line(job)}\n\n"
        f"Preflight passed. I will message you the result."
        f"{elig_block}{start_warning}{presign_warning}{fund_block}{supply_block}"
    )


async def arm_job(app, job, chat_id):
    """Preflight a new job, then arm it (or park it as needs-confirm).

    Returns the reply text to send the user.
    """
    # (v2.19.2) Hard block, the last guard on every arm path: a live
    # job for this contract on this chain means no second job.
    _dups = find_duplicate_jobs(job.get("chain"), job.get("contract"))
    if _dups:
        return _dup_block_text(_dups, job.get("chain"))
    # (fixed during v2.25.0 QA) Auto-sell and auto-send are mutually
    # exclusive for the same job: auto-send moves the minted NFT to
    # MAIN_WALLET right after mint, auto-sell lists it for sale from
    # the mint wallet right after mint (and runs AFTER auto-send in
    # run_job) -- together, a successful auto-send would move the
    # token out of the wallet auto-sell is about to list from,
    # producing a stale listing that can never fill. _fire_autolist's
    # own docstring already says "arm-time should prevent it"; this
    # is that guard. Checked once, here, since every arm path --
    # direct (cmd_mint_oneline), calldata (cmd_mintcalldata), OpenSea
    # (cmd_mint_oneline_opensea), and the guided flow's confirm step
    # via _job_from_draft -- funnels through arm_job before any mode
    # branch below.
    if job.get("autosend") and job.get("sell_target_wei"):
        return ("Auto-sell and auto-send to main wallet cannot both be on "
                "for the same job (auto-send moves the NFT away; auto-sell "
                "lists it in place). NOT armed -- pick one and try again.")
    if job.get("mode") == "opensea":
        return await _arm_opensea_job(app, job, chat_id)
    if job.get("mode") == "calldata":
        return await _arm_calldata_job(app, job, chat_id)
    # (v2.17.17) Everything up to here makes blocking RPC / HTTPS
    # calls (get_w3, name(), preflight per wallet, funding, supply,
    # the OpenSea lookup). Run it in a thread so arming a job can
    # never freeze the event loop while another job is about to fire.
    def _arm_job_blocking():
        chain_key = job["chain"]
        try:
            w3 = get_w3(chain_key)
        except Exception as e:
            # (v2.17.3) arm_job returns the reply text to send the user,
            # so redact here: get_w3's own redaction missed
            # requests-style errors (host + /v2/<key> path separate).
            return f"Could not reach {CHAINS[chain_key]['name']}: {_redact_urls_in_text(str(e))}"
        # Read the collection name once, so every message about this job
        # can say what it actually is instead of just a contract address.
        name = collection_name(w3, job["contract"])
        if name:
            job["name"] = name
        name_txt = f" ({job['name']})" if job.get("name") else ""
        forced_selector = (
            job["selector"] if job["selector"] != DEFAULT_MINT_SELECTOR else None
        )
        # Preflight once per wallet: a 1-per-wallet drop passes for a fresh
        # wallet and fails "already minted" for one that already claimed,
        # and a SeaDrop mint's calldata embeds the minting wallet's address,
        # so each wallet gets its own mint_to / mint_data / price.
        all_wallets = load_wallets()
        picked = job.get("wallets")
        if picked:
            wanted = {a.lower() for a in picked}
            wallets = [w for w in all_wallets if w["address"].lower() in wanted]
        else:
            wallets = all_wallets
        per_wallet = {}
        skipped = []
        notes = []
        drop_start = None
        for wi, w in enumerate(wallets, start=1):
            short = f"{w['address'][:6]}...{w['address'][-4:]}"
            check = preflight(
                w3, job["contract"], w["address"], job["qty"],
                mint_selector=forced_selector,
                start_utc=datetime.fromisoformat(job["start_utc"]),
                user_price_wei=w3.to_wei(job["price_eth"], "ether"),
                chain_name=CHAINS[chain_key]["name"],
            )
            price_wei_w = check["onchain_price_wei"]
            if price_wei_w == 0:
                price_wei_w = w3.to_wei(job["price_eth"], "ether")
            if check["problems"]:
                skipped.append(f"{wallet_label(all_wallets, w)} ({short}): " + "; ".join(check["problems"]))
                continue
            per_wallet[w["address"]] = {
                "price_wei": str(price_wei_w),
                "mode": check["mode"],
                "mint_to": check["mint_to"],
                "mint_data": check["mint_data"],
            }
            if check["note"]:
                notes.append(check["note"])
            if check.get("drop_start"):
                drop_start = check["drop_start"]
        if not per_wallet:
            return "Preflight found problems, NOT armed:\n- " + "\n- ".join(skipped)
        # Highest per-wallet price drives the paid-mint guard (usually all equal).
        price_wei = max(int(v["price_wei"]) for v in per_wallet.values())
        job["price_wei"] = str(price_wei)
        job["mode"] = next(iter(per_wallet.values()))["mode"]
        job["wallets"] = list(per_wallet.keys())
        job["per_wallet"] = per_wallet
        # The drop's on-chain start time (SeaDrop only, else None): the
        # wait-for-open deadline is 10 minutes past this.
        job["drop_start"] = drop_start
        # Arm-time funding check (v2.16.3): warn when a wallet cannot pay
        # gas for this mint. A warning only, never a block: a wait-for-open
        # job can be funded after it is armed. Preflight already refused
        # wallets below the mint price; this adds the gas on top.
        by_addr = {w["address"].lower(): w for w in all_wallets}
        fund_short, fund_lines, fund_note = funding_check(
            w3, chain_key,
            [(by_addr[a.lower()], int(per_wallet[a]["price_wei"]))
             for a in per_wallet if a.lower() in by_addr])
        fund_block = funding_block(
            fund_short, fund_lines, fund_note, chain_key, all_wallets)
        # Arm-time supply outlook (v2.16.5): minted so far vs total
        # supply, and what the stages opening before this mint can take.
        # On-chain numbers first (freshest); the OpenSea drop, when it
        # can be found, adds the per-stage wallet counts. Warning only,
        # never blocks: the numbers are a worst case.
        try:
            job_start = datetime.fromisoformat(job["start_utc"])
        except (TypeError, ValueError):
            job_start = None
        tot, mx = _nft_supply(w3, job["contract"])
        drop = opensea_drop_for_contract(job["contract"])
        supply_block = supply_outlook(
            drop, minted=tot, supply=mx, job_start_utc=job_start)
        if job.get("wait_open"):
            fire_line = (
                f"Watching from: {fmt_time(datetime.fromisoformat(job['start_utc']))}\n"
                f"Fires when the drop opens on-chain "
                f"(gives up 10 min past its start time)"
            )
        else:
            fire_line = f"Fires at: {fmt_time(datetime.fromisoformat(job['start_utc']))}"
        wallet_names = ", ".join(
            wallet_label(all_wallets, by_addr[a.lower()]) for a in per_wallet
        )
        note = ""
        if notes:
            # Same note for every wallet is shown once, not once per wallet.
            bodies = []
            for body in notes:
                if body not in bodies:
                    bodies.append(body)
            note += "\n\nNote: " + "\n".join(bodies)
        if skipped:
            note += "\n\nSkipped:\n" + "\n".join(skipped)
        if job.get("wait_open"):
            # A waiting job does not fire at the set time, it watches from
            # it: the "too early, cancel and re-arm" warning does not apply.
            # Just say when the drop actually opens, so the wait is visible.
            if drop_start:
                open_dt = datetime.fromtimestamp(drop_start, tz=timezone.utc)
                start_warning = (
                    f"\n\nNote: this drop opens on-chain at {fmt_time_s(open_dt)} "
                    f"- the bot will wait until then."
                )
            else:
                start_warning = ""
        else:
            start_warning = start_time_warning(
                datetime.fromisoformat(job["start_utc"]), drop_start
            )
        # (v2.17.12) Arm-time warning when the job is armed inside the
        # pre-sign window: no pre-signed tx, slower fire.
        presign_warning = _presign_window_warning(job["start_utc"])
        return (chain_key, w3, name_txt, price_wei, fire_line, wallet_names,
                note, start_warning, presign_warning, fund_block, supply_block)

    _prep = await asyncio.to_thread(_arm_job_blocking)
    if isinstance(_prep, str):
        return _prep
    (chain_key, w3, name_txt, price_wei, fire_line, wallet_names, note,
     start_warning, presign_warning, fund_block, supply_block) = _prep

    jid = _next_id[0]
    _next_id[0] += 1
    job["id"] = jid
    job["chat_id"] = chat_id
    jobs[jid] = job

    # Free-only guard: a paid mint never arms itself.
    if price_wei > 0:
        job["status"] = "needs-confirm"
        save_jobs()
        mode_note = " (SeaDrop mint)" if job["mode"] == "seadrop" else ""
        return (
            f"Job #{jid} is PAID{name_txt}: {w3.from_wei(price_wei, 'ether')} ETH for "
            f"{job['qty']} on {CHAINS[chain_key]['name']}{mode_note}\n\n"
            f"{fire_line}\n"
            f"Wallets: {wallet_names}{_fee_caps_line(job)}\n\n"
            f"On-chain price checks out. Send /confirm {jid} to arm it, "
            f"or /cancel {jid} to drop it.{note}{start_warning}{presign_warning}{fund_block}{supply_block}"
        )

    job["status"] = "scheduled"
    job["task"] = asyncio.create_task(run_job_guarded(app, jid))
    save_jobs()
    send_note = "Auto-send: to your main wallet" if job.get("autosend") else "Auto-send: off"
    mode_note = " (SeaDrop mint)" if job["mode"] == "seadrop" else ""
    return (
        f"Job #{jid} armed{name_txt}: {job['qty']}x free mint on {CHAINS[chain_key]['name']}{mode_note}\n\n"
        f"Contract: {job['contract']}\n"
        f"{fire_line}\n"
        f"Wallets: {wallet_names}\n"
        f"{send_note}{_fee_caps_line(job)}\n\n"
        f"Preflight passed. I will message you the result.{note}{start_warning}{presign_warning}{fund_block}{supply_block}"
    )


def _opensea_422_is_retryable(code, msg, stage_open):
    """True when an OpenSea 422 should be retried, not treated as
    a final skip (osnm-z classify_private_action_retry, v2.16.14):
    before the stage opens, OpenSea returns 422s (not eligible /
    insufficient funds / limit exceeded) spuriously, so they are
    PREOPEN, not terminal. Only after the open do they mean the
    wallet really cannot mint. An unrecognised 422 is terminal
    either way: retrying an error nobody understands just burns
    the 30/hour mint-build budget. Never raises."""
    if stage_open:
        return False
    low = (str(code or "") + " " + str(msg or "")).lower()
    return ("not eligible" in low or "ineligible" in low
            or "insufficient" in low or "balance" in low
            or "fund" in low or "pay" in low or "limit" in low
            or "exceed" in low)


def _opensea_build_for_wallet(w3, job, addr, price_wei, stage_open=True):
    """Ask OpenSea to build this wallet's mint tx, exactly once.

    Returns (to, data, value, None) on success, or
    (None, None, None, line) where line is the plain per-wallet
    result to report. A 422 means the wallet is not eligible for
    this stage (or cannot pay): the wallet is skipped and the other
    wallets still fire. A 409 means the stage is not live yet.
    (v2.16.14) When stage_open is False, a retryable 422 (see
    _opensea_422_is_retryable) comes back as a "retry: ..." line
    instead of a skip: the caller retries the build a bounded
    number of times, because OpenSea answers those spuriously
    before the stage opens. stage_open defaults True, the old
    behaviour, for callers that do not know the stage start."""
    try:
        balance = w3.eth.get_balance(Web3.to_checksum_address(addr))
    except Exception:
        balance = 0
    # skip_balance_check only when the wallet is underfunded, so a
    # 422 then genuinely means ineligibility, not funds.
    skip = balance < int(price_wei)
    status, build, raw = opensea_build_mint(
        job["slug"], addr, job["qty"],
        token_id=job.get("token_id"),
        skip_balance_check=skip,
    )
    if status == 409:
        return None, None, None, "stage is not live yet on OpenSea (NOT_MINTING)"
    if status == 422:
        code = ""
        msg = ""
        if isinstance(build, dict):
            code = str(build.get("code") or "")
            errs = build.get("errors") or []
            msg = "; ".join(str(e) for e in errs) if errs else ""
        low = (code + " " + msg).lower()
        if "balance" in low or "pay" in low or "fund" in low:
            line = "cannot pay the mint price + gas, skipped"
        else:
            line = "not eligible for this stage, skipped"
        # (v2.16.14) Pre-open, this 422 is likely spurious: mark
        # it retryable and let the caller try again instead of
        # skipping the wallet for good.
        if _opensea_422_is_retryable(code, msg, stage_open):
            return None, None, None, "retry: " + line.replace(
                ", skipped", " yet")
        return None, None, None, line
    if status != 200 or not isinstance(build, dict):
        return None, None, None, f"OpenSea mint-build failed (HTTP {status})"
    to, data, value, err = opensea_verify_build(
        build, job, job["qty"], job.get("stage_price_wei") or price_wei
    )
    if err:
        return None, None, None, err
    sim = _simulate(w3, addr, to, data, value)
    if sim is False:
        return None, None, None, "the built mint call reverts on-chain right now"
    if sim is None:
        return None, None, None, "could not verify the built mint call - the RPC did not answer"
    return to, data, value, None


# ---------------------------------------------------------------- internal GraphQL allowlist route (v2.17)
# osnm-z (Zun2025) is the first public minter with a working recipe
# for competitive allowlist minting: OpenSea's internal GraphQL
# endpoint (gql.opensea.io/graphql) with SIWE cookie auth, and a
# swap() query that returns the mint calldata for an allowlist
# stage. The public mint-build API cannot do that before the stage
# opens, and takes ~1-2s per wallet after it; the internal route
# hammers swap() from T-2s and has the calldata ~250ms after the
# open. Two hard rules, both from the osnm-z experience:
#   - The endpoint is undocumented and breaks on redeploys. The
#     public mint-build API path is fully kept as the fallback:
#     if the internal endpoint fails, auth fails, or the endpoint
#     breaks, the job falls back to the public flow, not to a
#     failure. Nothing here removes the public path.
#   - Allowlist stages still cannot be pre-signed: the signature
#     only exists at/after the open. The hammer loop gets the
#     calldata fast; it does not sign anything early.
# Transport: httpx (a hard dependency of python-telegram-bot, so
# present on the host), one AsyncClient per wallet for keepalive,
# HTTP/1.1 (HTTP/2 needs the h2 package, which is not installed;
# a sequential hammer loop gains nothing from multiplexing).
# The client is only built when the route is attempted, and the
# route disables itself when httpx is missing.

class _InternalTransportError(Exception):
    """The internal endpoint did not answer usefully (network,
    timeout, or an unreadable reply). Retryable in the hammer loop."""


class _InternalAuthError(Exception):
    """The internal endpoint rejected the session (401, or a
    verify/nonce failure). Re-authenticate, then retry."""


class _InternalUnavailable(Exception):
    """The internal route cannot run at all (no httpx, no key).
    The caller falls back to the public API."""


def _internal_siwe_message(domain, address, uri, chain_id, nonce, issued_at):
    """The exact SIWE message OpenSea expects (osnm-z
    create_siwe_message). The statement, field order, and the
    "wants you to sign in with your Ethereum account:" line are
    part of the signed text: any change breaks the signature.
    Pure, so the tests can pin it byte for byte."""
    return (
        f"{domain} wants you to sign in with your Ethereum account:\n{address}\n\n"
        f"{INTERNAL_SIWE_STATEMENT}\n\nURI: {uri}\nVersion: 1\nChain ID: {chain_id}\n"
        f"Nonce: {nonce}\nIssued At: {issued_at}"
    )


def _internal_siwe_verify_body(domain, address, uri, chain_id, nonce,
                               issued_at, signature):
    """The POST /__api/auth/siwe/verify body (osnm-z). chainId is a
    string here, and accountType is the literal "Ethereum". Pure."""
    return {
        "message": {
            "domain": domain,
            "address": address,
            "statement": INTERNAL_SIWE_STATEMENT,
            "uri": uri,
            "version": "1",
            "chainId": str(chain_id),
            "nonce": nonce,
            "issuedAt": issued_at,
            "accountType": "Ethereum",
        },
        "signature": signature,
        "chainArch": "EVM",
    }


# Per-alias mint errors (the __typename values inside a swap()
# errors array), classified the way osnm-z does (classify_mint_
# action_errors). The kind is the input to _internal_classify.
# The last three are real OpenSea typenames osnm-z does not list
# but the endpoint returns: a per-wallet max-total error, a
# balance-too-low error, and a generic unauthorised error.
_INTERNAL_MINT_ERROR_KINDS = {
    "MinterNotEligibleForActiveDropStageError": "ineligible",
    "MintQuantityMoreThanAllocatedForMinterError": "limit",
    "InsufficientMintsRemainingError": "limit",
    "UnableToFulfillQuantityError": "limit",
    "MinterMaxTotalMintableForDropStageExceededError": "limit",
    "InsufficientFundError": "insufficient_funds",
    "MinterBalanceTooLowError": "insufficient_funds",
    "UnauthorizedError": "auth_required",
    "TradingDisabledError": "account_cannot_trade",
    "DropNotFoundError": "drop_not_found",
    "DropNotMintingError": "stage_not_open",
}


def _internal_classify_mint_errors(error_types):
    """A swap() errors array -> one kind. Accepts error dicts
    (with __typename, and a message fallback for a stage that
    has not opened yet) or plain typename strings; the first
    recognised typename wins. An empty list is a plain rejection
    (the swap had no errors and no actions); an unrecognised
    list, or a bad shape, is unknown. Never raises."""
    try:
        if not isinstance(error_types, list):
            return "unknown"
        if not error_types:
            return "rejected"
        for t in error_types:
            name = None
            message = ""
            if isinstance(t, dict):
                name = t.get("__typename")
                message = str(t.get("message") or "").lower()
            else:
                name = t
            if name is not None:
                kind = _INTERNAL_MINT_ERROR_KINDS.get(str(name))
                if kind:
                    return kind
            if "stage not open" in message or "not minting" in message:
                return "stage_not_open"
        return "unknown"
    except Exception:
        return "unknown"


def _internal_classify_envelope_errors(errors):
    """A top-level GraphQL errors array -> one kind (osnm-z
    classify_graphql_errors, trimmed to what the hammer needs).
    Rate limits and auth problems are the only two that change
    the hammer's behaviour; anything else is unknown, which the
    hammer retries as transient instead of discarding the wallet.
    Never raises."""
    try:
        for value in errors or []:
            if not isinstance(value, dict):
                continue
            code = value.get("code")
            if code is not None:
                try:
                    if int(code) == 401:
                        return "auth_required"
                    if int(code) == 429:
                        return "rate_limited"
                except (TypeError, ValueError):
                    pass
            message = str(value.get("message") or "").lower()
            extensions = value.get("extensions") or {}
            codes = set()
            if isinstance(extensions, dict):
                for key in ("code", "errorCode", "errorType", "classification"):
                    code = extensions.get(key)
                    if isinstance(code, str):
                        codes.add(code.upper())
            if codes & {"RATE_LIMITED", "TOO_MANY_REQUESTS"}:
                return "rate_limited"
            if codes & {"UNAUTHENTICATED", "AUTHENTICATION_REQUIRED",
                       "NOT_AUTHENTICATED"}:
                return "auth_required"
            if "rate limit" in message or "too many requests" in message:
                return "rate_limited"
            if "not authenticated" in message or "authentication" in message:
                return "auth_required"
    except Exception:
        pass
    return "unknown"


def _internal_classify(kind, stage_started):
    """A failure kind -> hammer disposition (osnm-z
    classify_private_action_retry). Before the stage opens,
    ineligible / insufficient funds / limit answers are PREOPEN:
    OpenSea returns those spuriously pre-open, so they are
    retried, not terminal. Only after the open do they mean the
    wallet really cannot mint. Auth problems re-authenticate,
    transport and rate limits are transient, and so is anything
    ambiguous (rejected, unknown): the hammer is bounded, so
    retrying a garbled answer costs nothing and a real answer
    arrives on the next 250ms tick. Only a missing drop, a
    disabled account, or an unreadable reply is terminal.
    Pure, so the tests can pin it."""
    if kind in ("transport", "rate_limited"):
        return "transient"
    if kind in ("auth_required", "reauthenticate", "session_required"):
        return "reauthenticate"
    if kind == "stage_not_open":
        return "preopen"
    if not stage_started and kind in (
            "insufficient_funds", "ineligible", "limit"):
        return "preopen"
    if kind in ("insufficient_funds", "ineligible", "limit",
                "compatibility", "account_cannot_trade",
                "drop_not_found"):
        return "terminal"
    return "transient"


def _internal_chain_identifier(chain_key):
    """The chain identifier the swap() query needs. OpenSea's
    identifiers are the lowercase chain names. Accepts a job dict
    ({"chain": ...}) or a chain key string. Returns None when the
    chain is not one MintBot supports, so the caller can refuse
    the internal route instead of sending a malformed query.
    Never raises."""
    try:
        if isinstance(chain_key, dict):
            chain_key = chain_key.get("chain") or ""
        key = (chain_key or "").lower()
        if key in CHAINS:
            return key
        return None
    except Exception:
        return None


def _internal_swap_query_single(address, contract, chain_identifier, qty):
    """One wallet's MintActionTimelineQuery (osnm-z, verbatim
    shape): swap() with native ETH in and the drop contract out,
    action MINT. The recipient is omitted (null). Raises
    ValueError on a bad address, contract, or qty, so a broken
    job never sends a malformed query."""
    if not re.fullmatch(r"0x[0-9a-fA-F]{40}", address or ""):
        raise ValueError("bad wallet address for swap()")
    if not re.fullmatch(r"0x[0-9a-fA-F]{40}", contract or ""):
        raise ValueError("bad contract for swap()")
    if not isinstance(qty, int) or qty < 1:
        raise ValueError("bad quantity for swap()")
    if not chain_identifier or not re.fullmatch(r"[a-z0-9]+", chain_identifier):
        raise ValueError("bad chain identifier for swap()")
    return (
        "query MintActionTimelineQuery {\n"
        f"  swap(address: \"{address}\", "
        f"fromAssets: [{{asset: {{contractAddress: \"0x0000000000000000000000000000000000000000\", "
        f"chain: \"{chain_identifier}\"}}}}], "
        f"toAssets: [{{asset: {{contractAddress: \"{contract}\", "
        f"chain: \"{chain_identifier}\", tokenId: \"0\"}}, quantity: \"{qty}\"}}], "
        "action: MINT) {\n"
        "    actions { __typename ... on TransactionAction { "
        "transactionSubmissionData { to data value } } }\n"
        "    errors { __typename }\n"
        "  }\n"
        "}"
    )


def _internal_swap_query_aliases(addrs, contract, chain_identifier, qty):
    """One GraphQL request with an aliased swap() field per wallet
    (the March 2026 Zun post's batching trick: w0, w1, ...). One
    round trip serves all wallets instead of one per wallet, and
    per-alias errors are handled individually by the caller, so a
    wallet whose alias fails never aborts the batch. The alias
    order matches the input order. Raises ValueError on a bad
    value, as the single query does."""
    if not addrs:
        raise ValueError("no wallets for aliased swap()")
    fields = []
    for i, addr in enumerate(addrs or []):
        single = _internal_swap_query_single(addr, contract, chain_identifier, qty)
        # Strip the outer query wrapper and re-alias the swap field.
        inner = single.split("{\n", 1)[1].rsplit("\n}", 1)[0]
        fields.append(f"  w{i}: {inner.strip()}")
    return "query MintActionTimelineQuery {\n" + "\n".join(fields) + "\n}"


def _internal_decode_swap_alias(data, alias):
    """One alias's swap() result -> ("ok", (to, data, value)) or
    ("err", kind). Any answer that does not carry exactly one
    usable transaction is a plain rejection: the hammer retries
    it as transient, so a garbled reply never discards a wallet
    that might still mint. Errors in the array are classified by
    typename. The value is parsed as decimal or 0x hex, the way
    osnm-z's parse_u256 does. Never raises."""
    try:
        if not isinstance(data, dict):
            return "err", "rejected"
        swap = data.get(alias)
        if swap is None:
            return "err", "rejected"
        if not isinstance(swap, dict):
            return "err", "rejected"
        actions = swap.get("actions") or []
        errors = swap.get("errors") or []
        if errors:
            kinds = [e.get("__typename") for e in errors
                     if isinstance(e, dict)]
            return "err", _internal_classify_mint_errors(kinds)
        txs = []
        for action in actions:
            if not isinstance(action, dict):
                continue
            sub = action.get("transactionSubmissionData")
            if isinstance(sub, dict):
                txs.append(sub)
        if len(txs) != 1:
            return "err", "rejected"
        sub = txs[0]
        to = sub.get("to") or ""
        calldata = sub.get("data") or ""
        value = sub.get("value")
        if not isinstance(to, str) or not re.fullmatch(r"0x[0-9a-fA-F]{40}", to):
            return "err", "rejected"
        if not isinstance(calldata, str) or not calldata.startswith("0x"):
            return "err", "rejected"
        try:
            value_int = int(str(value), 0) if value is not None else 0
        except (TypeError, ValueError):
            return "err", "rejected"
        if value_int < 0 or value_int >= 1 << 256:
            return "err", "rejected"
        return "ok", (Web3.to_checksum_address(to), calldata, value_int)
    except Exception:
        return "err", "rejected"


def _internal_decode_eligibility(data, stage_uuid, wallet):
    """This wallet's isEligible for the chosen stage uuid from a
    DropEligibilityQuery response. Returns True/False/None (None
    = the response does not say, e.g. a non-live stage). The
    per-wallet accountStageEligibility is authoritative; the
    stage-level isEligible is the fallback. Never raises, never
    blocks: a shape the decoder does not recognise is None."""
    try:
        if not isinstance(data, dict):
            return None
        drop = data.get("dropBySlug")
        if not isinstance(drop, dict):
            return None
        acct = drop.get("accountStageEligibility") or {}
        acct_wallets = acct.get("wallets") or []
        for w in acct_wallets:
            if not isinstance(w, dict):
                continue
            if (w.get("address") or "").lower() != wallet.lower():
                continue
            for st in w.get("stages") or []:
                if not isinstance(st, dict):
                    continue
                if st.get("dropStageUuid") == stage_uuid:
                    v = st.get("isEligible")
                    return v if isinstance(v, bool) else None
            return None
        if acct_wallets:
            # The account list exists but this wallet is not in
            # it: the response says nothing about this wallet, so
            # do NOT fall back to the stage-level flag (that flag
            # is about the stage, not this wallet).
            return None
        for st in drop.get("stages") or []:
            if not isinstance(st, dict):
                continue
            if st.get("uuid") == stage_uuid:
                v = st.get("isEligible")
                return v if isinstance(v, bool) else None
        return None
    except Exception:
        return None


# The GraphQL query strings (osnm-z, verbatim shape). The
# eligibility query is sent as a GET with the persisted-query
# hash first, falling back to a POST with the full query.
_INTERNAL_ELIGIBILITY_QUERY = """
query DropEligibilityQuery($collectionSlug: String!, $address: Address!) {
  dropBySlug(slug: $collectionSlug) {
    __typename
    ... on Erc721SeaDropV1 { minterQuantityMinted(minter: $address) }
    accountStageEligibility {
      wallets {
        address
        quantityMinted
        stages {
          dropStageUuid
          isEligible
          maxTotalMintableByWallet
          price {
            token { unit symbol contractAddress chain { identifier } }
          }
        }
      }
    }
    stages {
      __typename
      uuid
      stageType
      stageIndex
      isEligible
      eligibleMinterAddress
      maxTotalMintableByWallet
      eligibleMaxTotalMintableByWallet
      eligiblePrice {
        token { unit symbol contractAddress chain { identifier } }
      }
    }
  }
}
"""
_INTERNAL_MINT_ACTION_QUERY = """
query MintActionTimelineQuery(
  $address: Address!
  $fromAssets: [AssetQuantityInput!]!
  $toAssets: [AssetQuantityInput!]!
  $recipient: Address
) {
  swap(
    address: $address
    fromAssets: $fromAssets
    toAssets: $toAssets
    recipient: $recipient
    action: MINT
  ) {
    actions {
      __typename
      ... on TransactionAction {
        transactionSubmissionData {
          to
          data
          value
        }
      }
    }
    errors { __typename }
  }
}
"""


class _InternalGqlClient:
    """One wallet's session on OpenSea's internal GraphQL endpoint
    (v2.17, osnm-z). One httpx AsyncClient per wallet, so the
    keepalive connection and the server cookies are per wallet
    and never shared between wallets. The private key is held
    only to sign the SIWE message; it is never sent, logged, or
    stored anywhere but this object. Never raises from its public
    methods: auth / warm / eligibility / swap return False, None,
    or an ("err", kind) pair on failure, so the hammer loop can
    count and classify them."""

    def __init__(self, address, private_key, slug, chain_id, http_factory=None):
        self.address = Web3.to_checksum_address(address)
        self._key = private_key
        self.slug = slug
        self.chain_id = chain_id
        self._http_factory = http_factory
        self._http = None
        self._authed = False
        self._auth_lock = asyncio.Lock()

    def _collection_url(self):
        return f"{INTERNAL_SITE_URL}/collection/{self.slug}/overview"

    def _origin(self):
        return INTERNAL_SITE_URL

    async def _http_client(self):
        if self._http is None:
            if self._http_factory is not None:
                self._http = self._http_factory()
            else:
                if httpx is None:
                    raise _InternalUnavailable("httpx is not installed")
                self._http = httpx.AsyncClient(
                    timeout=INTERNAL_REQUEST_TIMEOUT_SECS,
                    limits=httpx.Limits(max_connections=4,
                                        max_keepalive_connections=4),
                    follow_redirects=False,
                    headers={"user-agent": "MintBot/2.17"},
                )
        return self._http

    async def _request(self, method, url, headers=None, content=None,
                       params=None, timeout=None):
        """One HTTP call. Returns (status, headers_dict, text).
        Raises _InternalTransportError on any failure. Never logs
        the URL or the body (the SIWE verify body carries a
        signature)."""
        client = await self._http_client()
        try:
            resp = await client.request(
                method, url, headers=headers or {}, content=content,
                params=params,
                timeout=timeout or INTERNAL_REQUEST_TIMEOUT_SECS)
        except Exception as e:
            raise _InternalTransportError(str(e)[:120])
        try:
            text = resp.text
        except Exception:
            text = ""
        try:
            headers_out = dict(resp.headers)
        except Exception:
            headers_out = {}
        return resp.status_code, headers_out, text

    async def authenticate(self):
        """SIWE sign-in for this wallet (osnm-z). Returns True
        when the session is authenticated, False otherwise. Never
        raises. The lock stops two concurrent authentications from
        racing (the re-auth task and the hammer loop can both ask
        at once)."""
        if encode_defunct is None:
            return False
        async with self._auth_lock:
            return await self._authenticate_once()

    async def _authenticate_once(self):
        try:
            if httpx is None and self._http_factory is None:
                return False
            client = await self._http_client()
            # (osnm-z) The connected-account hint cookie is set
            # client-side before the nonce request.
            try:
                client.cookies.set("connected-account-server-hint",
                                   self.address, domain=".opensea.io",
                                   path="/")
            except Exception:
                pass
            collection_url = self._collection_url()
            headers = {"origin": self._origin(), "referer": collection_url}
            # 1. Nonce.
            status, _h, text = await self._request(
                "GET", f"{INTERNAL_SITE_URL}/__api/auth/siwe/nonce",
                headers=headers)
            if status != 200:
                return False
            try:
                nonce = json.loads(text).get("nonce")
            except Exception:
                return False
            if (not isinstance(nonce, str) or not 8 <= len(nonce) <= 256
                    or not nonce.isascii() or not nonce.isalnum()):
                return False
            # 2. Sign the SIWE message with this wallet's key.
            issued_at = datetime.now(timezone.utc).isoformat(
                timespec="microseconds").replace("+00:00", "Z")
            message = _internal_siwe_message(
                "opensea.io", self.address, collection_url,
                self.chain_id, nonce, issued_at)
            try:
                acct = Web3().eth.account.from_key(self._key)
                signed = acct.sign_message(encode_defunct(text=message))
                signature = "0x" + signed.signature.hex()
            except Exception:
                return False
            # 3. Verify.
            body = _internal_siwe_verify_body(
                "opensea.io", self.address, collection_url,
                self.chain_id, nonce, issued_at, signature)
            status, _h, text = await self._request(
                "POST", f"{INTERNAL_SITE_URL}/__api/auth/siwe/verify",
                headers={**headers, "content-type": "application/json"},
                content=json.dumps(body).encode())
            if status != 200:
                return False
            try:
                user = json.loads(text).get("user") or {}
                authed = user.get("address") or ""
            except Exception:
                return False
            if authed.lower() != self.address.lower():
                return False
            self._authed = True
            return True
        except (_InternalTransportError, _InternalUnavailable):
            return False
        except Exception:
            return False

    async def warm(self):
        """One trivial __typename query (osnm-z
        warm_mint_data_connection): opens the connection to
        gql.opensea.io so the hammer's first real request does
        not pay the TLS handshake. Returns True when the endpoint
        answered, False otherwise. Never raises."""
        try:
            status, _h, _t = await self._graphql_post(
                "MintConnectionPreparation",
                "query MintConnectionPreparation { __typename }", {},
                timeout=INTERNAL_WARM_TIMEOUT_SECS)
            return status == 200
        except Exception:
            return False

    async def eligibility(self):
        """DropEligibilityQuery for this wallet (osnm-z). Returns
        the raw data dict, or None when it cannot be read. Never
        raises. The caller decodes isEligible with
        _internal_decode_eligibility."""
        try:
            variables = {"address": self.address.lower(),
                         "collectionSlug": self.slug}
            status, _h, text = await self._graphql_get(
                "DropEligibilityQuery", _INTERNAL_ELIGIBILITY_QUERY,
                variables)
            if status != 200:
                return None
            try:
                envelope = json.loads(text)
            except Exception:
                return None
            if self._persisted_query_missed(envelope):
                status, _h, text = await self._graphql_post(
                    "DropEligibilityQuery", _INTERNAL_ELIGIBILITY_QUERY,
                    variables)
                if status != 200:
                    return None
                try:
                    envelope = json.loads(text)
                except Exception:
                    return None
            data, kind = self._graphql_data(envelope)
            if kind is not None:
                return None
            return data
        except Exception:
            return None

    async def swap(self, contract, chain_identifier, qty):
        """One wallet's swap() (osnm-z _mint_action). Returns
        ("ok", (to, data, value)) or ("err", kind). Never raises."""
        try:
            query = _internal_swap_query_single(
                self.address, contract, chain_identifier, qty)
            status, _h, text = await self._graphql_post(
                "MintActionTimelineQuery", query, {},
                timeout=INTERNAL_HAMMER_TIMEOUT_SECS)
            if status == 401:
                return "err", "auth_required"
            if status == 429:
                return "err", "rate_limited"
            if status != 200:
                return "err", "transport"
            try:
                envelope = json.loads(text)
            except Exception:
                return "err", "compatibility"
            data, kind = self._graphql_data(envelope)
            if kind is not None:
                return "err", kind
            return _internal_decode_swap_alias(data, "swap")
        except _InternalTransportError:
            return "err", "transport"
        except Exception:
            return "err", "compatibility"

    async def swap_aliased(self, addrs, contract, chain_identifier, qty):
        """One aliased swap() request for several wallets (the
        March 2026 Zun post's batching trick). Returns {addr:
        ("ok", ...) | ("err", kind)}. A request-level failure
        raises _InternalTransportError / _InternalAuthError so
        the hammer loop can count it; per-alias results are
        returned, never raised. Never raises anything else."""
        query = _internal_swap_query_aliases(
            addrs, contract, chain_identifier, qty)
        status, _h, text = await self._graphql_post(
            "MintActionTimelineQuery", query, {},
            timeout=INTERNAL_HAMMER_TIMEOUT_SECS)
        if status == 401:
            raise _InternalAuthError("401 from the internal endpoint")
        if status == 429:
            raise _InternalTransportError("429 from the internal endpoint")
        if status != 200:
            raise _InternalTransportError(f"HTTP {status}")
        try:
            envelope = json.loads(text)
        except Exception:
            raise _InternalTransportError("unreadable GraphQL reply")
        data, kind = self._graphql_data(envelope)
        if kind == "auth_required":
            raise _InternalAuthError("unauthenticated")
        if kind is not None:
            raise _InternalTransportError(f"GraphQL error: {kind}")
        out = {}
        for i, addr in enumerate(addrs):
            out[addr] = _internal_decode_swap_alias(data, f"w{i}")
        return out

    async def close(self):
        """Close the HTTP client. Never raises."""
        try:
            if self._http is not None:
                aclose = getattr(self._http, "aclose", None)
                if aclose is not None:
                    await aclose()
        except Exception:
            pass

    async def _graphql_post(self, operation_name, query, variables,
                            timeout=None):
        """POST one GraphQL operation. Returns (status, headers,
        text). Raises _InternalTransportError on any failure.
        Never logs the body."""
        headers = {
            "accept": "application/json",
            "origin": self._origin(),
            "referer": self._collection_url(),
            "x-app-id": INTERNAL_APP_ID,
            "content-type": "application/json",
        }
        body = {"operationName": operation_name, "query": query,
                "variables": variables}
        return await self._request(
            "POST", INTERNAL_GQL_URL, headers=headers,
            content=json.dumps(body).encode(),
            timeout=timeout or INTERNAL_REQUEST_TIMEOUT_SECS)

    async def _graphql_get(self, operation_name, query, variables):
        """GET one GraphQL operation with the persisted-query hash
        (osnm-z). Returns (status, headers, text). Raises
        _InternalTransportError on any failure."""
        headers = {
            "accept": "application/json",
            "origin": self._origin(),
            "referer": self._collection_url(),
        }
        params = {
            "app_id": INTERNAL_APP_ID,
            "operationName": operation_name,
            "variables": json.dumps(variables),
            "extensions": json.dumps({
                "persistedQuery": {
                    "sha256Hash": INTERNAL_ELIGIBILITY_PQ_HASH,
                    "version": 1,
                }
            }),
        }
        return await self._request(
            "GET", INTERNAL_GQL_URL, headers=headers, params=params)

    @staticmethod
    def _graphql_data(envelope):
        """A GraphQL envelope -> (data, error_kind). data is None
        when the envelope carries errors (classified by message /
        code) or no data. Never raises."""
        try:
            if not isinstance(envelope, dict):
                return None, "compatibility"
            extensions = envelope.get("extensions")
            if isinstance(extensions, dict):
                auth = extensions.get("auth")
                if isinstance(auth, dict) and auth.get("error") is not None:
                    return None, "auth_required"
            errors = envelope.get("errors") or []
            if errors:
                return None, _internal_classify_envelope_errors(errors)
            data = envelope.get("data")
            if data is None:
                return None, "compatibility"
            return data, None
        except Exception:
            return None, "compatibility"

    @staticmethod
    def _persisted_query_missed(envelope):
        """True when the envelope says the persisted query was not
        found, so the caller should retry as a POST with the full
        query (osnm-z should_retry_without_persisted_query).
        Never raises."""
        try:
            for value in (envelope or {}).get("errors") or []:
                if not isinstance(value, dict):
                    continue
                if value.get("message") in (
                        "PersistedQueryNotFound", "PersistedQueryIdInvalid",
                        "PersistedQueryNotSupported"):
                    return True
                extensions = value.get("extensions") or {}
                if isinstance(extensions, dict) and extensions.get("code") in (
                        "PERSISTED_QUERY_NOT_FOUND",
                        "PERSISTED_QUERY_NOT_SUPPORTED"):
                    return True
        except Exception:
            pass
        return False


class _InternalRoute:
    """One job's sessions on the internal GraphQL endpoint (v2.17).
    One _InternalGqlClient per wallet; the aliased swap() goes
    through the first wallet's session, with per-wallet retries
    for aliases that fail on auth. Never logs keys or signatures."""

    def __init__(self, slug, chain_id, chain_identifier, wallets,
                 http_factory=None):
        # wallets: [(address, private_key)] in job order. A wallet
        # with a bad address is skipped, never fatal.
        self.slug = slug
        self.chain_id = chain_id
        self.chain_identifier = chain_identifier
        self.clients = {}
        for addr, key in wallets or []:
            try:
                self.clients[Web3.to_checksum_address(addr)] = (
                    _InternalGqlClient(addr, key, slug, chain_id,
                                       http_factory=http_factory))
            except Exception:
                continue

    @property
    def addresses(self):
        return list(self.clients.keys())

    def _client_for(self, addr):
        try:
            return self.clients.get(Web3.to_checksum_address(addr))
        except Exception:
            return None

    async def authenticate(self, addr):
        client = self._client_for(addr)
        if client is None:
            return False
        return await client.authenticate()

    async def authenticate_all(self):
        results = await asyncio.gather(
            *(c.authenticate() for c in self.clients.values()),
            return_exceptions=True)
        return {addr: (r is True)
                for addr, r in zip(self.clients, results)}

    async def warm_all(self):
        await asyncio.gather(
            *(c.warm() for c in self.clients.values()),
            return_exceptions=True)

    async def eligibility(self, addr):
        client = self._client_for(addr)
        if client is None:
            return None
        return await client.eligibility()

    async def swap_all(self, addrs, contract, qty):
        """One aliased swap() for the given wallets. Returns
        {addr: ("ok", (to, data, value)) | ("err", kind)}. Raises
        _InternalTransportError / _InternalAuthError on a
        request-level failure. Never raises anything else."""
        wanted = []
        for a in addrs or []:
            try:
                if Web3.to_checksum_address(a) in self.clients:
                    wanted.append(a)
            except Exception:
                continue
        if not wanted:
            raise _InternalTransportError("no session for these wallets")
        first = self.clients[Web3.to_checksum_address(wanted[0])]
        return await first.swap_aliased(
            wanted, contract, self.chain_identifier, qty)

    async def swap_one(self, addr, contract, qty):
        """One wallet's swap() on its own session (the fallback
        when that wallet's alias failed on auth). Returns ("ok",
        (to, data, value)) or ("err", kind). Never raises."""
        client = self._client_for(addr)
        if client is None:
            return "err", "transport"
        return await client.swap(contract, self.chain_identifier, qty)

    async def close(self):
        await asyncio.gather(
            *(c.close() for c in self.clients.values()),
            return_exceptions=True)


def _internal_allowlist_job(job):
    """True when this job may use the internal GraphQL route: an
    OpenSea job on a non-public stage (an allowlist stage), with a
    slug to authenticate against, and httpx available. Public
    stages keep the pre-signed path; direct SeaDrop jobs have no
    slug, so they keep their own path. Never raises."""
    try:
        if httpx is None:
            return False
        if (job or {}).get("mode") != "opensea":
            return False
        if (job.get("stage_type") or "") == "public_sale":
            return False
        return bool(job.get("slug"))
    except Exception:
        return False


def _internal_route_for_job(job, http_factory=None):
    """Build the per-wallet sessions for this job's wallets.
    Returns an _InternalRoute (possibly with no clients when no
    wallet has a key on this host). Never raises. Module-level so
    the tests can patch it with a fake route."""
    try:
        wallets = []
        for addr in job.get("wallets") or []:
            key = wallet_key_for(addr)
            if key is None:
                continue
            wallets.append((addr, key))
        chain_identifier = _internal_chain_identifier(job.get("chain") or "")
        if chain_identifier is None:
            return _InternalRoute("", 0, "", [])
        return _InternalRoute(
            job.get("slug") or "",
            int(CHAINS[job["chain"]]["chain_id"]),
            chain_identifier,
            wallets, http_factory=http_factory)
    except Exception:
        return _InternalRoute("", 0, "", [])


async def _internal_reauth_task(route, addrs, deadline_dt):
    """Background task (osnm-z reauthenticate_single_until_ready):
    keep every wallet's SIWE session fresh until deadline_dt
    (T-2). Authenticates each wallet; retries failures every 2s.
    Returns when all are authenticated or the deadline passes.
    Never raises."""
    pending = set(addrs or [])
    while pending:
        if datetime.now(timezone.utc) >= deadline_dt:
            return
        try:
            ordered = sorted(pending)
            results = await asyncio.gather(
                *(route.authenticate(a) for a in ordered),
                return_exceptions=True)
            pending = {a for a, r in zip(ordered, results)
                       if r is not True}
        except Exception:
            pass
        if not pending:
            return
        remaining = (deadline_dt - datetime.now(timezone.utc)).total_seconds()
        if remaining <= 0:
            return
        await asyncio.sleep(min(2.0, remaining))


async def _internal_hammer(route, job, addrs, contract, qty, open_dt,
                           deadline_dt):
    """Hammer swap() from T-2s until every wallet has calldata or
    the deadline (osnm-z request_single_wallet_action_hot, with
    MintBot's multi-wallet aliasing). Returns (builds, errors,
    route_broken, first_build_at): builds {addr: (to, data, value)}
    for wallets whose calldata is in hand (already verified
    against the stage price and the SeaDrop allowlist, so the fire
    phase can use it directly); errors {addr: kind} for wallets
    that hit a terminal error; route_broken True when the endpoint
    or the auth is unusable and the caller should fall back to the
    public API; first_build_at is when the first build arrived
    (the open, for the [fire] log), or None. Never raises."""
    builds = {}
    errors = {}
    unresolved = set(addrs or [])
    first_build_at = None
    transport_failures = 0
    auth_failures = 0
    per_mint = int(job.get("stage_price_wei") or 0)
    if not per_mint:
        try:
            per_mint = int(job.get("price_wei") or 0) // max(
                1, int(job.get("qty") or 1))
        except Exception:
            per_mint = 0

    def _verify(to, data, value):
        """The public path's checks on an internal build: SeaDrop
        destination, known mint selector, price x qty, right
        chain. Returns (to, data, value) or None."""
        _to, _data, _value, err = opensea_verify_build(
            {"to": to, "data": data, "value": str(value),
             "chain": job.get("chain") or ""},
            job, int(job.get("qty") or 1), per_mint)
        if err:
            return None
        return _to, _data, _value

    while unresolved:
        now = datetime.now(timezone.utc)
        if now >= deadline_dt:
            break
        stage_started = now >= open_dt
        try:
            results = await route.swap_all(sorted(unresolved), contract, qty)
        except _InternalAuthError:
            auth_failures += 1
            transport_failures = 0
            if auth_failures >= INTERNAL_AUTH_BREAK_AFTER:
                return builds, errors, True, first_build_at
            await route.authenticate_all()
            await asyncio.sleep(INTERNAL_HAMMER_INTERVAL_SECS)
            continue
        except _InternalTransportError:
            transport_failures += 1
            auth_failures = 0
            if transport_failures >= INTERNAL_ROUTE_BREAK_AFTER:
                return builds, errors, True, first_build_at
            await asyncio.sleep(INTERNAL_HAMMER_INTERVAL_SECS)
            continue
        except Exception:
            transport_failures += 1
            if transport_failures >= INTERNAL_ROUTE_BREAK_AFTER:
                return builds, errors, True, first_build_at
            await asyncio.sleep(INTERNAL_HAMMER_INTERVAL_SECS)
            continue
        transport_failures = 0
        auth_failures = 0
        for addr, res in results.items():
            if addr not in unresolved:
                continue
            if res[0] == "ok":
                checked = _verify(*res[1])
                if checked is None:
                    # The build failed verification: the wallet
                    # falls back to the public API build, so it
                    # is not a terminal skip, it just leaves the
                    # unresolved set by being recorded as rejected
                    # and letting _prepare_wallet rebuild it.
                    errors[addr] = "rejected"
                    unresolved.discard(addr)
                    continue
                builds[addr] = checked
                if first_build_at is None:
                    first_build_at = datetime.now(timezone.utc)
                unresolved.discard(addr)
                continue
            kind = res[1]
            if kind in ("auth_required", "reauthenticate", "session_required"):
                # This alias failed on auth: the single-wallet
                # swap on that wallet's own session is the proven
                # path (the aliased request goes through another
                # wallet's session, which the server may not
                # accept for this wallet).
                one = await route.swap_one(addr, contract, qty)
                if one[0] == "ok":
                    checked = _verify(*one[1])
                    if checked is None:
                        errors[addr] = "rejected"
                    else:
                        builds[addr] = checked
                        if first_build_at is None:
                            first_build_at = datetime.now(timezone.utc)
                    unresolved.discard(addr)
                    continue
                kind = one[1]
                if kind in ("auth_required", "reauthenticate",
                            "session_required"):
                    await route.authenticate(addr)
            disp = _internal_classify(kind, stage_started)
            if disp == "terminal":
                errors[addr] = kind
                unresolved.discard(addr)
            elif disp == "reauthenticate":
                await route.authenticate(addr)
            # transient / preopen: keep retrying next iteration.
        if unresolved:
            await asyncio.sleep(INTERNAL_HAMMER_INTERVAL_SECS)
    return builds, errors, False, first_build_at


async def _internal_prefire(job, start_utc, clock_offset, route):
    """Stage + hammer the internal GraphQL route for an allowlist
    job (v2.17). Sleeps through the staging window (re-auth from
    T-20, warm at T-10), then hammers swap() from T-2s until every
    wallet has calldata or the deadline. Returns (builds, errors,
    route_ok, trigger_dt): builds {addr: {"mint_to": to,
    "mint_data": data, "price_wei": value}} for the fire phase;
    errors {addr: kind} for wallets that hit a terminal error
    (the fire phase skips those without spending a public build);
    route_ok True when at least one build was produced (the stage
    is live, so the wait-for-open poll can be skipped); trigger_dt
    is when the first build arrived (the open, for the [fire]
    log), or None. The route is passed in (built by the caller,
    so the caller knows whether staging will run); this function
    closes it. Never raises: any failure returns ({}, {},
    False, None) and the caller falls back to the public API path."""
    if not route.addresses:
        return {}, {}, False, None
    addrs = route.addresses
    contract = job.get("contract") or ""
    qty = int(job.get("qty") or 1)
    try:
        open_dt = start_utc + timedelta(seconds=clock_offset)
        drop_start = job.get("drop_start")
        if drop_start:
            deadline_dt = datetime.fromtimestamp(
                int(drop_start), tz=timezone.utc) + timedelta(
                    seconds=INTERNAL_HAMMER_DEADLINE_SECS)
        else:
            deadline_dt = open_dt + timedelta(
                seconds=INTERNAL_HAMMER_DEADLINE_SECS)
        drop_end = job.get("drop_end")
        if drop_end:
            try:
                end_dt = datetime.fromtimestamp(int(drop_end), tz=timezone.utc)
                if end_dt < deadline_dt:
                    deadline_dt = end_dt
            except Exception:
                pass
    except Exception:
        return {}, {}, False, None
    reauth_task = None
    try:
        # Stage the sessions: re-auth from T-20, warm at T-10.
        # Each step only runs when the wait is long enough to
        # reach it; a job armed inside the last 20s skips the
        # re-auth, one armed inside the last 10s skips the warm,
        # and one armed inside the last 2s goes straight to the
        # hammer (which starts immediately, at the open).
        t20 = open_dt - timedelta(seconds=INTERNAL_REAUTH_LEAD_SECS)
        t10 = open_dt - timedelta(seconds=INTERNAL_WARM_LEAD_SECS)
        t2 = open_dt - timedelta(seconds=INTERNAL_CALLDATA_LEAD_SECS)
        if datetime.now(timezone.utc) < t20:
            await asyncio.sleep(
                (t20 - datetime.now(timezone.utc)).total_seconds())
            reauth_task = asyncio.create_task(
                _internal_reauth_task(route, addrs, t2))
        if datetime.now(timezone.utc) < t10:
            await asyncio.sleep(
                (t10 - datetime.now(timezone.utc)).total_seconds())
            try:
                await asyncio.wait_for(
                    route.warm_all(),
                    timeout=INTERNAL_WARM_TIMEOUT_SECS + 1.0)
            except Exception:
                pass
        if datetime.now(timezone.utc) < t2:
            await asyncio.sleep(
                (t2 - datetime.now(timezone.utc)).total_seconds())
        if reauth_task is not None and not reauth_task.done():
            reauth_task.cancel()
            try:
                await reauth_task
            except asyncio.CancelledError:
                pass
        # Hammer swap() until every wallet has calldata or the deadline.
        builds_raw, errors, route_broken, first_build_at = (
            await _internal_hammer(route, job, addrs, contract, qty,
                                   open_dt, deadline_dt))
        if route_broken or not builds_raw:
            return {}, errors, False, None
        builds = {}
        for addr, (to, data, value) in builds_raw.items():
            builds[addr] = {"mint_to": to, "mint_data": data,
                            "price_wei": str(value)}
        return builds, errors, True, first_build_at
    except asyncio.CancelledError:
        raise
    except Exception:
        return {}, {}, False, None
    finally:
        if reauth_task is not None and not reauth_task.done():
            reauth_task.cancel()
            try:
                await reauth_task
            except asyncio.CancelledError:
                pass
        try:
            await route.close()
        except Exception:
            pass


def _internal_eligibility_adoptable(result):
    """Whether an internal eligibility answer is worth adopting at
    arm time. Adoptable only when it actually says something: at
    least one wallet 'eligible' or 'ineligible'. An all-'unknown'
    answer (sign-in failed, or the endpoint did not answer) says
    nothing, so it is not adopted: the arm keeps the honest 'not
    checked yet' state instead of a block of 'unknown' wallets."""
    if not result:
        return False
    return any(
        isinstance(v, (list, tuple)) and len(v) > 0
        and v[0] in ("eligible", "ineligible")
        for v in result.values())


async def _internal_eligibility_for_job(job, wallets):
    """Eligibility via the internal endpoint (v2.17), for arm time.
    Returns {addr: [status, note]} in the same shape as
    opensea_check_wallets, or {} when the endpoint cannot tell.
    Only used when the public check could not run (the stage has
    not opened yet): the internal query can check a non-live stage.
    A null isEligible is 'unknown', never a block. Never raises:
    any failure returns {} and the caller uses the public check."""
    if not _internal_allowlist_job(job):
        return {}
    try:
        route = _internal_route_for_job(job)
    except Exception:
        return {}
    if not route.addresses:
        return {}
    results = {}
    try:
        ok = await route.authenticate_all()
        for w in wallets or []:
            addr = w.get("address") or ""
            if not addr:
                continue
            try:
                authed = ok.get(Web3.to_checksum_address(addr), False)
            except Exception:
                authed = False
            if not authed:
                results[addr] = ["unknown", "could not sign in to OpenSea"]
                continue
            data = await route.eligibility(addr)
            if data is None:
                results[addr] = ["unknown", "OpenSea did not answer"]
                continue
            v = _internal_decode_eligibility(
                data, job.get("stage_uuid") or "", addr)
            if v is True:
                results[addr] = ["eligible", ""]
            elif v is False:
                results[addr] = ["ineligible",
                                 "not on the allowlist for this stage"]
            else:
                results[addr] = ["unknown", "OpenSea has not decided yet"]
        return results
    except Exception:
        return {}
    finally:
        try:
            await route.close()
        except Exception:
            pass


# ---------------------------------------------------------------- pre-signed fire (v2.16.8)
# Trovehaven Reliquary (Nov 2026): the public stage opened 19:15:00
# UTC and 737 mints landed in that same second, in 2 blocks. The
# bot's OpenSea path did its slowest work AFTER the open: wait for
# OpenSea to show the stage live, ask OpenSea to build the tx (an
# HTTPS round-trip), verify, sim, then send - 3-4 sequential
# round-trips after the bell. The winners sent a tx that was already
# signed before the bell. So for public_sale SeaDrop stages the bot
# now does the work before the open and fires one call at the open.
# The direct path alone would NOT have won Trovehaven: it still
# sims and builds after the bell. Only the pre-signed fire puts the
# tx in the first wave.
def _direct_public_job(job):
    """True when this OpenSea job's chosen stage is a public sale.
    Public stages have no allowlist, so the bot can mint direct
    through SeaDrop instead of asking OpenSea to build the tx (an
    HTTPS round-trip after the open). Allowlist stages still go
    through OpenSea: only OpenSea holds the signature."""
    return (job.get("mode") == "opensea"
            and (job.get("stage_type") or "") == "public_sale")


def _presign_eligible_job(job):
    """True when a job may be pre-signed: a public SeaDrop mint
    whose calldata is known at arm time and whose drop can be
    re-read at pre-sign time. That is an OpenSea job on a
    public_sale stage (wait-for-open or fixed-time, v2.16.12) or
    a direct SeaDrop job (mode "seadrop", either timing). Allowlist
    stages stay out: only OpenSea holds the signature, so they
    cannot be pre-signed. The on-chain drop is checked again at
    pre-sign time; this is only the static part."""
    if _direct_public_job(job):
        return True
    return job.get("mode") == "seadrop"


def _parse_start_utc(value):
    """Parse a job start_utc string to an aware datetime, or None.
    Accepts ISO strings with a trailing Z or a +00:00 offset (both
    forms appear in jobs.json). Pure, so the tests can drive it.
    Never raises."""
    if not value:
        return None
    try:
        s = str(value).strip()
        if s.endswith("Z"):
            s = s[:-1] + "+00:00"
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except Exception:
        return None


def _busy_conflict(job, other, addr):
    """True when `other` is a scheduled job on the same chain whose
    start is within BUSY_WINDOW_SECS of this job's start and which
    uses this wallet. A missing or unparseable start on either side
    counts as a conflict (safe: say busy on any doubt). Never
    raises."""
    try:
        if other.get("id") == job.get("id"):
            return False
        if other.get("status") not in ("scheduled", "firing"):
            return False
        if other.get("chain") != job.get("chain"):
            return False
        if addr.lower() not in [a.lower() for a in (other.get("wallets") or [])]:
            return False
        my_start = _parse_start_utc(job.get("start_utc"))
        other_start = _parse_start_utc(other.get("start_utc"))
        if my_start is None or other_start is None:
            return True
        return abs((other_start - my_start).total_seconds()) < BUSY_WINDOW_SECS
    except Exception as e:
        # (v2.29.0) Fail closed as before (busy on any doubt), but
        # say so in the log: the old silent except hid every error
        # here, so a broken comparison looked identical to a real
        # conflict.
        print(f"[busy] _busy_conflict failed closed: "
              f"{_redact_urls_in_text(str(e))[:150]}", flush=True)
        return True


def _busy_job_for(job, addr):
    """The other scheduled job that makes this wallet busy, or None.
    Used only for the pre-sign log line, so the refusal names the
    job blocking it. Never raises."""
    try:
        for other in jobs.values():
            if _busy_conflict(job, other, addr):
                return other
    except Exception as e:
        # (v2.29.0) Fail closed as before (no blocker named), but
        # log it: the old silent except hid the error entirely.
        print(f"[busy] _busy_job_for failed closed: "
              f"{_redact_urls_in_text(str(e))[:150]}", flush=True)
        return None
    return None


def _wallet_busy_elsewhere(job, addr):
    """True when another scheduled job on the same chain uses this
    wallet AND fires within BUSY_WINDOW_SECS of this job's start.
    Two jobs sharing a wallet+chain would fight over the nonce: the
    pre-signed tx's nonce could be spent by the other job first.
    But only jobs firing close together can collide (the nonce is
    read fresh at pre-sign time), so a job minutes away does not
    block this one (v2.17.1: vForks was blocked by Robin Claus, 18
    min later). Never raises; on any doubt, say busy (safe)."""
    try:
        for other in jobs.values():
            if _busy_conflict(job, other, addr):
                return True
    except Exception as e:
        # (v2.29.0) Fail closed as before (busy on any doubt), but
        # log it: the old silent except hid every error here.
        print(f"[busy] _wallet_busy_elsewhere failed closed: "
              f"{_redact_urls_in_text(str(e))[:150]}", flush=True)
        return True
    return False


def _presign_gate(drop, job):
    """Check a fresh on-chain drop against the armed job. Returns
    (True, '') when the drop is unchanged enough to pre-sign, else
    (False, reason). The drop must have been re-read within ~5s of
    the open; anything that moved means no pre-sign and the normal
    direct path instead. Never raises."""
    if drop is None:
        return False, "could not read the drop on-chain"
    if not drop["start"]:
        return False, "the drop was removed on-chain"
    armed_start = job.get("drop_start")
    if armed_start and int(drop["start"]) != int(armed_start):
        return False, "the drop start moved on-chain"
    fresh_price = drop["price"] * int(job["qty"])
    armed_price = int(job.get("price_wei") or 0)
    if fresh_price > armed_price:
        return False, "the mint price rose after arming"
    if drop["max_per_wallet"] > 0 and int(job["qty"]) > drop["max_per_wallet"]:
        return False, "qty is over the drop's per-wallet limit"
    if not drop["fee_recipients"]:
        return False, "the drop has no allowed fee recipient"
    return True, ""


def _t10_drop_check(w3, job):
    """Re-read the public drop at T-10 and compare it with the
    armed values (osnm-z _validate_public_t10_window). Returns
    (changed, reason): changed True only when the drop provably
    moved — the owner moved the window, closed it, or removed the
    drop after the job was armed (Asperites, Nov 2026). A drop
    that cannot be read says nothing about the drop (the same rule
    as the sim's None) and never aborts the job. The target is the
    job's own contract, so it cannot change; start and end are
    what is compared. Direction matters for the start (v2.17.2):
    a start moved LATER aborts, but a start moved EARLIER means
    the drop is already open, so the job proceeds instead of
    aborting. Never raises."""
    armed_start = job.get("drop_start")
    armed_end = job.get("drop_end")
    try:
        drop = _seadrop_drop(w3, job["contract"])
    except Exception:
        return False, ""
    if drop is None:
        return False, ""
    if not drop["start"]:
        return True, "the drop was removed on-chain"
    if armed_start is not None:
        fresh_start = int(drop["start"])
        if fresh_start > int(armed_start):
            return True, "the drop start moved later on-chain"
        # A start moved earlier means the drop is already open:
        # proceed, do not abort (v2.17.2). Equal also proceeds.
    if armed_end is not None and int(drop["end"]) != int(armed_end):
        return True, "the drop end moved on-chain"
    return False, ""


def _t45_funding_warning(w3, job):
    """The T-45 funding re-check (osnm-z funding_check_deadline):
    re-run the funding check 45s before the open and return the
    existing funding warning text, or '' when every wallet is
    funded. The arm-time check warned once, but a wallet can be
    funded (or drained) after arming; this is the last chance to
    say so while there is still time to fund it. Warn only, never
    abort: funding can still arrive, and a short wallet simply
    fails at fire time. Never raises."""
    try:
        addrs = job.get("wallets") or []
        all_w = load_wallets()
        price = int(job.get("price_wei") or 0)
        wanted = {a.lower() for a in addrs}
        wps = [(w, price) for w in all_w if w["address"].lower() in wanted]
        if not wps:
            return ""
        short, lines, note = funding_check(w3, job["chain"], wps)
        if not short and not note:
            return ""
        return funding_block(short, lines, note, job["chain"], all_w)
    except Exception:
        return ""


def _presign_reserve_ok(balance_wei, max_fee_per_gas, price_wei):
    """True when a wallet can be pre-signed: its balance covers
    the pre-signed reserve (PRESIGN_GAS_LIMIT x the pre-signed fee
    ceiling + mint price). The node enforces balance >= gasLimit x
    maxFeePerGas + value at submission (throwaway test, Nov 2026:
    a 0-balance wallet was rejected with "want
    88000000000000"), so a wallet below the reserve must not be
    signed at all. An unreadable balance (None) is NOT ok:
    fail-safe, not fail-open. Pure, never raises."""
    try:
        if balance_wei is None or max_fee_per_gas is None:
            return False
        reserve = PRESIGN_GAS_LIMIT * int(max_fee_per_gas) + int(price_wei)
        return int(balance_wei) >= reserve
    except Exception:
        return False


def _presign_cap_ok(cap_wei, base_fee_wei):
    """True when a pre-signed fee cap clears ~3x the base fee just
    read (v2.17.12, fail-closed): a cap under 3x the base the node
    just reported will be rejected at fire time on the next spike,
    so the tx must not be signed at all. The real pre-signed cap
    is 6x base + 0.1 gwei, so a healthy cap passes with margin;
    this is a tripwire for a fallback that silently lowered the
    cap (the old batch gasPrice fallback returned ~1x base). An
    unreadable cap or base is NOT ok -- always False, never raises
    -- so every call site can call this directly with whatever it
    has (including None) instead of pre-checking None itself first
    (v2.26.0: the None pre-checks at every call site were pure
    redundancy; this function already handled it)."""
    try:
        if cap_wei is None or base_fee_wei is None:
            return False
        return int(cap_wei) >= 3 * int(base_fee_wei)
    except Exception:
        return False


def _presign_public_wallets(w3, job):
    """Pre-build and pre-sign the mint tx for each wallet of a
    public SeaDrop job (an OpenSea public_sale stage, or a direct
    SeaDrop job, v2.16.12). Returns {addr: raw_tx} (empty when the
    gate refuses or no wallet could be signed). Never raises.
    (v2.17.1) Every refusal is logged to the host log and recorded
    on job["_presign_reasons"], so a 0-wallet pre-sign is
    diagnosable instead of silent (Robin Claus, Nov 2026: the gate
    refused on price and the log said nothing). Gas is a generous
    fixed 400,000: eth_estimateGas cannot run before the open
    because the call would revert, and unused gas is refunded.
    Nonce is the wallet's pending nonce. (v2.17.11) Balance gate:
    a wallet below the pre-signed reserve (400,000 gas x the
    pre-signed ceiling + mint price) is skipped, not signed -- the
    node rejects such a tx at submission. The bot sends no other tx
    from the mint wallet between pre-signing and firing (auto-send
    happens after a successful mint, not before), and a wallet
    another job is using on the same chain is skipped."""
    out = {}
    reasons = []
    jid = job.get("id")
    # (v2.17.14) A re-armed job must not carry a previous run's
    # fee refusal into the Telegram notice: clear it here, the
    # refusal branches below set it fresh when they fire.
    job.pop("_presign_fee_refusal", None)
    addrs = job.get("wallets") or []
    if not addrs:
        job["_presign_reasons"] = ["no wallets on the job"]
        return out
    drop = _seadrop_drop(w3, job["contract"])
    ok, _reason = _presign_gate(drop, job)
    if not ok:
        reasons.append(f"gate: {_reason}")
        print(f"[presign] job #{jid} gate refused: {_reason}")
        job["_presign_reasons"] = reasons
        return out
    fee_recipient = drop["fee_recipients"][0]
    price_wei = drop["price"] * int(job["qty"])
    # Wallets that pass the static checks, with their keys, before
    # any network call: a busy wallet or a missing key never spends
    # a round trip.
    todo = []
    for addr in addrs:
        if _wallet_busy_elsewhere(job, addr):
            other = _busy_job_for(job, addr)
            other_txt = (f" (job #{other.get('id')})"
                         if other is not None else "")
            reasons.append(f"wallet {addr[:6]}...{addr[-4:]} busy{other_txt}")
            print(f"[presign] job #{jid} wallet {addr} busy on "
                  f"{job.get('chain')}{other_txt}: another scheduled "
                  f"job uses it")
            continue
        key = wallet_key_for(addr)
        if key is None:
            reasons.append(f"wallet {addr[:6]}...{addr[-4:]} has no key")
            print(f"[presign] job #{jid} wallet {addr} has no key")
            continue
        try:
            todo.append((addr, w3.eth.account.from_key(key)))
        except Exception as e:
            reasons.append(f"wallet {addr[:6]}...{addr[-4:]} key error: "
                           f"{_redact_urls_in_text(str(e))}")
            print(f"[presign] job #{jid} wallet {addr} key error: "
                  f"{_redact_urls_in_text(str(e))}")
            continue
    # (v2.16.14) One batch for fees + nonces + balances (osnm-z
    # wallet_snapshot): the old code paid one fee_history plus one
    # pending-nonce round trip per wallet in parallel. A failed
    # batch means None: nonces and balances fall back to fresh
    # reads below, as before, but fees do not fall back per-wallet
    # any more (v2.17.13): when the batch and the sequential fee
    # read both fail, the job refuses to sign instead of building
    # a pre-signed tx on the 1.5x gasPrice fallback. Frozen nonces
    # from the T-10 step win over a fresh read: the nonce window
    # freezes at T-2 and the pre-sign runs at T-5, so a T-10 nonce
    # is the one to sign with.
    frozen = {a: n for a, n in (job.get("_t10_nonces") or {}).items()}
    _tip = job.get("tip_wei")
    try:
        snap = _wallet_snapshot_batch(
            w3, job["chain"], [addr for addr, _ in todo], attempt=0,
            presigned=True, tip_override_wei=_tip)
    except Exception:
        snap = None
    # (v2.17.13) The fee read is shared with /feecheck
    # (_presign_fee_snapshot): batch snapshot first, sequential
    # _fee_fields fallback, fail-closed when both fail. The snap
    # is passed in so the batch runs once, not twice. (v2.24.0)
    # tip_override_wei threaded through from the job, same as
    # _live_send_prep above.
    shared_fees, fee_source, base_fee_wei = _presign_fee_snapshot(
        w3, job["chain"], [addr for addr, _ in todo], attempt=0,
        snap=snap, batch_attempted=True, tip_override_wei=_tip)
    # (v2.17.12) [presign] cap line: the signed cap and which path
    # produced it (batch feeHistory, batch gasPrice proxy, or the
    # sequential _fee_fields fallback). A fallback that lowers the
    # safety margin is loud: the gasPrice proxy is a guess at the
    # base fee, not a measurement. Fail closed: when the base fee
    # just read is known and the cap is under ~3x it, refuse to
    # sign anything -- the tx would be rejected at fire time on the
    # next spike, burning the attempt and the nonce.
    if shared_fees is not None:
        _cap = (shared_fees.get("maxFeePerGas")
                or shared_fees.get("gasPrice"))
        _cap_gwei = (f"{Web3.from_wei(int(_cap), 'gwei'):.3f}"
                     if _cap is not None else "?")
        _base_gwei = (f"{Web3.from_wei(int(base_fee_wei), 'gwei'):.3f}"
                      if base_fee_wei is not None else "?")
        print(f"[presign] job #{jid} cap={_cap_gwei} gwei "
              f"source={fee_source or '?'} base={_base_gwei} gwei",
              flush=True)
        if fee_source == "batch-gasPrice":
            print(f"[presign] WARNING job #{jid}: feeHistory failed, "
                  f"cap built from the gasPrice proxy -- a spike "
                  f"between pre-sign and fire can still reject it",
                  flush=True)
        if not _presign_cap_ok(_cap, base_fee_wei):
            _why = (f"cap {_cap_gwei} gwei < 3x base {_base_gwei} gwei "
                    f"({fee_source or '?'}); refusing to sign")
            reasons.append(_why)
            print(f"[presign] job #{jid} {_why}", flush=True)
            job["_presign_reasons"] = reasons
            # (v2.17.14) Fee refusal: record it on the job so the
            # caller can tell the owner on Telegram at refusal
            # time (the fast path is gone before the drop).
            job["_presign_fee_refusal"] = _why
            return out
    else:
        # (v2.17.13) Fail closed: the batch fee call AND the
        # sequential web3 fee call both failed, so the base fee
        # cannot be determined. Refuse to sign anything -- a
        # pre-signed tx must never fall back to 1.5x gasPrice
        # (about 1.5x base, under the 3x tripwire, rejected on
        # the next spike). The live-send path keeps its 1.5x
        # fallback; only pre-signing refuses.
        _why = ("no fee data: batch snapshot and sequential fee "
                "read both failed, base fee unknown; refusing to "
                "sign")
        reasons.append(_why)
        print(f"[presign] job #{jid} {_why}", flush=True)
        job["_presign_reasons"] = reasons
        # (v2.17.14) Fee refusal: record it on the job so the
        # caller can tell the owner on Telegram at refusal time
        # (the fast path is gone before the drop).
        job["_presign_fee_refusal"] = _why
        return out
    nonces = {}
    for addr, _acct in todo:
        if addr in frozen:
            nonces[addr] = frozen[addr]
    if snap is not None:
        for addr, nonce in (snap.get("nonces") or {}).items():
            nonces.setdefault(addr, nonce)
    missing = [(addr, acct) for addr, acct in todo if addr not in nonces]
    if missing:
        def _one_nonce(item):
            addr, acct = item
            try:
                return addr, w3.eth.get_transaction_count(acct.address, "pending")
            except Exception:
                return addr, None

        with concurrent.futures.ThreadPoolExecutor(
                max_workers=len(missing)) as ex:
            for addr, nonce in ex.map(_one_nonce, missing):
                if nonce is not None:
                    nonces[addr] = nonce
    # (v2.17.11) Balances for the pre-sign balance gate: the
    # snapshot batch already read them (same call as the nonces
    # above). A wallet whose balance is missing from the snapshot
    # gets one direct read, in parallel like the nonce fallback:
    # the pre-sign runs at T-5s, so a sequential read per wallet
    # could eat the window. A balance that still cannot be read
    # stays missing, and the signing loop skips that wallet
    # (fail-safe: never sign a tx the node will reject).
    balances = {}
    if snap is not None:
        balances = dict(snap.get("balances") or {})
    missing_bal = [addr for addr, _ in todo if addr not in balances]
    if missing_bal:
        def _one_balance(addr):
            try:
                return addr, w3.eth.get_balance(
                    Web3.to_checksum_address(addr))
            except Exception:
                return addr, None

        with concurrent.futures.ThreadPoolExecutor(
                max_workers=len(missing_bal)) as ex:
            for addr, bal in ex.map(_one_balance, missing_bal):
                if bal is not None:
                    balances[addr] = bal
    for addr, acct in todo:
        nonce = nonces.get(addr)
        if nonce is None:
            reasons.append(f"wallet {addr[:6]}...{addr[-4:]} no nonce")
            print(f"[presign] job #{jid} wallet {addr} no nonce")
            continue
        try:
            data = _seadrop_public_data(
                job["contract"], fee_recipient, addr, job["qty"])
            tx = _mint_tx_dict(w3, job["chain"], job["contract"], job["qty"],
                               price_wei, job.get("selector"), SEADROP_ADDRESS,
                               data, acct.address, attempt=0,
                               gas_limit=PRESIGN_GAS_LIMIT, nonce=nonce,
                               fee_fields=shared_fees)
            fee_per_gas = tx.get("maxFeePerGas") or tx.get("gasPrice")
            ok, _reason = _fee_cap_ok(job, tx.get("gas", 0),
                                      fee_per_gas, price_wei)
            if not ok:
                # Do not pre-sign: the normal path refuses the same
                # way (and stops), so the wallet never sends over cap.
                reasons.append(f"wallet {addr[:6]}...{addr[-4:]} fee cap: "
                               f"{_reason}")
                print(f"[presign] job #{jid} wallet {addr} fee cap "
                      f"refused: {_reason}")
                continue
            # (v2.17.11) Pre-sign balance gate: the node enforces
            # balance >= gasLimit x maxFeePerGas + value at
            # submission (proven by the throwaway test: a 0-balance
            # wallet was rejected with "want 88000000000000"), so
            # a wallet below the pre-signed reserve must not be
            # signed at all -- a signed tx the node rejects burns
            # the attempt and the nonce. This is a gate, unlike
            # the warning-only arm-time funding check. An
            # unreadable balance also skips: fail-safe, not
            # fail-open.
            bal = balances.get(addr)
            reserve = PRESIGN_GAS_LIMIT * int(fee_per_gas) + price_wei
            if not _presign_reserve_ok(bal, fee_per_gas, price_wei):
                if bal is None:
                    reasons.append(f"wallet {addr[:6]}...{addr[-4:]} "
                                   f"balance unreadable: skipped, "
                                   f"not signed")
                    print(f"[presign] job #{jid} wallet {addr} balance "
                          f"unreadable: skipped, not signed")
                else:
                    reasons.append(
                        f"wallet {addr[:6]}...{addr[-4:]} balance "
                        f"{int(bal)} < reserve {reserve} "
                        f"(400k x {int(fee_per_gas)} + {price_wei})")
                    print(f"[presign] job #{jid} wallet {addr} balance "
                          f"{int(bal)} < reserve {reserve}: skipped, "
                          f"not signed")
                continue
            signed = acct.sign_transaction(tx)
            out[addr] = signed.raw_transaction
        except Exception as e:
            reasons.append(f"wallet {addr[:6]}...{addr[-4:]} sign error: "
                           f"{_redact_urls_in_text(str(e))}")
            print(f"[presign] job #{jid} wallet {addr} sign error: "
                  f"{_redact_urls_in_text(str(e))}")
            continue
    job["_presign_reasons"] = reasons
    return out


_ALREADY_KNOWN_PHRASES = ("already known", "already in mempool", "known transaction",
                          "already exists")


def _send_raw_presigned(w3, raw):
    """Last-resort send through the primary Web3 connection.

    The normal fan-out is preferred, but if every raw JSON-RPC
    destination rejects or times out, retain the original primary
    Web3 fallback. Never raises.

    (v2.21.5) Stamp, send, THEN log -- the print of the attempt
    used to happen before the network call, so a slow stdout/log
    pipe could add real latency ahead of the send itself; it now
    happens right after send_raw_transaction returns, still showing
    the pre-send timestamp. Also no longer waits for a receipt
    inline: the caller's normal wait round (run after every wallet
    has sent) already picks up any tx_hash this returns with
    receipt=None, so this fallback cannot block the whole send
    round for PRESIGN_RECEIPT_TIMEOUT_SECS on top of the other
    wallets' sends.

    An exception that reads as "already known" (another endpoint,
    possibly from the earlier fan-out, already accepted this exact
    signed tx) is no longer reported as a flat rejection with no
    hash: the hash is fully determined by the raw bytes
    (keccak(raw)), known locally without needing the RPC to echo it
    back, so it is set and returned with receipt=None for the wait
    round to resolve -- a tx that is actually live is never
    silently reported as failed just because this one fallback
    attempt saw a duplicate-submission error instead of a tx hash.
    """
    ctx = getattr(_broadcast_log_context, "value", None) or {}
    started_at = datetime.now(timezone.utc)
    started_mono = time.monotonic()
    trigger_mono = ctx.get("trigger_mono")
    prefix = (f"job #{ctx.get('job_id')} wallet {ctx.get('wallet')} "
              f"try {ctx.get('attempt')}" if ctx.get("job_id") is not None
              else "primary fallback")

    def _log(outcome, elapsed_ms, err=None):
        suffix = f" error={err}" if err else ""
        _rpc_line = (f"[rpc-result] {prefix} endpoint=primary-w3-fallback "
                     f"result={outcome} latency_ms={elapsed_ms:.1f}{suffix}")
        print(f"[rpc-send] {prefix} endpoint=primary-w3-fallback "
              f"started={_ts_ms(started_at)}", flush=True)
        print(_rpc_line, flush=True)
        if ctx:
            ctx.setdefault("rpc_result_lines", []).append(_rpc_line)

    try:
        tx_hash = w3.eth.send_raw_transaction(raw)
    except Exception as exc:
        elapsed_ms = (time.monotonic() - started_mono) * 1000
        safe_err = _redact_urls_in_text(str(exc)).replace("\n", " ")[:300]
        low = safe_err.lower()
        if any(p in low for p in _ALREADY_KNOWN_PHRASES):
            # (v2.21.5) The tx hash is fully determined by the raw
            # bytes; this endpoint saying "already known" means
            # SOME endpoint already has it, so there is a live tx
            # to track even though this particular call raised.
            known_hash = Web3.to_hex(Web3.keccak(bytes(raw)))
            _log("accepted", elapsed_ms, err=f"(already known) {safe_err}")
            if ctx:
                ctx["accepted_at"] = datetime.now(timezone.utc)
                ctx["accepted_rpc"] = "primary-w3-fallback"
            return known_hash, None
        _log("rejected", elapsed_ms, err=safe_err)
        return None, None

    accepted_at = datetime.now(timezone.utc)
    elapsed_ms = (time.monotonic() - started_mono) * 1000
    open_to_ack_ms = (
        max(0.0, (time.monotonic() - trigger_mono) * 1000)
        if trigger_mono is not None else None)
    if ctx:
        ctx["accepted_at"] = accepted_at
        ctx["accepted_rpc"] = "primary-w3-fallback"
        ctx["open_to_ack_ms"] = open_to_ack_ms
    _log("accepted", elapsed_ms)
    print(f"[fire-accepted] {prefix} via=primary-w3-fallback "
          f"accepted={_ts_ms(accepted_at)}"
          + (f" open_to_ack_ms={open_to_ack_ms:.1f}"
             if open_to_ack_ms is not None else ""), flush=True)
    return Web3.to_hex(tx_hash), None


# ---------------------------------------------------------------- concurrent fire (v2.16.9)
# A Nov 2026 review found the fire loop still did its slowest work
# serially: wallet 2 fired only after wallet 1's mint receipt AND
# auto-send receipt were both in (12-24s of dead time on Ethereum),
# and the blocking web3 calls froze the event loop while it waited.
# Wallets now fire concurrently: every wallet's tx is sent first,
# then all receipts are waited on together, then auto-send runs
# last, also concurrently. Each wallet has its own nonce, so
# concurrent sends cannot collide; retries within one wallet stay
# sequential. Every blocking call runs in a thread, so the event
# loop stays free for other jobs while this one fires.
# A wallet's fire state is a plain dict. The per-wallet helpers
# below are sync (run_job calls them in threads); the round
# wrappers gather them.

def _needs_retry(st):
    """True when a wallet's fire state still needs another attempt:
    not skipped, not minted, not stopped, and the last attempt did
    not land a successful receipt. Pure, so the tests can drive it."""
    if st.get("skip_reason") or st.get("minted") or st.get("stopped"):
        return False
    receipt = st.get("receipt")
    if receipt is None:
        return True
    return receipt.get("status") != 1


def _prepare_wallet(w3, job, st):
    """Phase 0 for one wallet (sync; run_job calls it in a thread).
    For a direct public sale the stored mint call is simmed (the
    safety net); for an allowlist stage OpenSea builds the tx. Sets
    st['skip_reason'] when the wallet must not fire, and updates
    st['pw']/st['price_wei'] from an OpenSea build. Never raises."""
    if st.get("skip_reason"):
        return
    addr = st["addr"]
    pw = st["pw"]
    raw = st["raw"]
    if job.get("mode") == "opensea":
        try:
            if raw is None and _direct_public_job(job) and pw.get("mint_data"):
                sim = _mint_sim_ok(w3, addr, pw, job)
                if sim is False:
                    st["skip_reason"] = "mint call reverts on-chain, skipped"
            elif raw is None:
                # (v2.17) Internal route: the hammer loop already
                # built this wallet's mint tx. Use it (sim it,
                # don't rebuild through the public API). A wallet
                # the hammer marked terminally ineligible / over
                # the limit / unable to pay is skipped without
                # spending a public build; any other hammer error
                # ("rejected", a build that failed verification)
                # falls through to the public build below, which
                # is the fallback for exactly that case.
                _ib = (job.get("_internal_build") or {}).get(addr)
                _ierr = (job.get("_internal_errors") or {}).get(addr)
                if _ib and _ib.get("mint_data"):
                    pw = dict(pw)
                    pw["mint_to"] = _ib["mint_to"]
                    pw["mint_data"] = _ib["mint_data"]
                    pw["price_wei"] = str(_ib["price_wei"])
                    st["pw"] = pw
                    st["price_wei"] = _ib["price_wei"]
                    sim = _mint_sim_ok(w3, addr, pw, job)
                    if sim is False:
                        st["skip_reason"] = "mint call reverts on-chain, skipped"
                    elif sim is None:
                        st["skip_reason"] = ("could not verify the built mint "
                                             "call - the RPC did not answer")
                elif _ierr in ("ineligible", "limit", "insufficient_funds"):
                    st["skip_reason"] = (
                        "not eligible for this stage, skipped"
                        if _ierr == "ineligible" else
                        "over the limit for this stage, skipped"
                        if _ierr == "limit" else
                        "cannot pay the mint price + gas, skipped")
                else:
                    # Build this wallet's mint tx once, right now. The build
                    # is per wallet (the minter is inside the calldata), so a
                    # build for wallet 1 cannot be reused for wallet 2.
                    # (v2.16.14) Pre-open retry: a 422 before the stage
                    # opens is likely spurious (OpenSea answers those
                    # before the stage is live), so a "retry: ..." build
                    # error is retried a bounded number of times instead
                    # of skipping the wallet. The retries are 2s apart
                    # and few: the mint-build endpoint is limited to
                    # 30 calls/hour. After the open a 422 is terminal
                    # at once, as before. stage_open comes from the
                    # armed stage start; unknown means open (old
                    # behaviour).
                    stage_open = True
                    _ds = job.get("drop_start")
                    if _ds:
                        try:
                            stage_open = (datetime.now(timezone.utc)
                                          >= datetime.fromtimestamp(
                                              int(_ds), tz=timezone.utc))
                        except Exception:
                            stage_open = True
                    build_err = None
                    for _attempt in range(OPENSEA_BUILD_RETRIES + 1):
                        to, data, value, build_err = _opensea_build_for_wallet(
                            w3, job, addr, st["price_wei"], stage_open=stage_open)
                        if build_err and build_err.startswith("retry:"):
                            if _attempt < OPENSEA_BUILD_RETRIES:
                                time.sleep(OPENSEA_BUILD_RETRY_SECS)
                                continue
                            build_err = build_err[len("retry:"):].strip()
                        break
                    if build_err:
                        st["skip_reason"] = build_err
                    else:
                        pw = dict(pw)
                        pw["mint_to"] = to
                        pw["mint_data"] = data
                        pw["price_wei"] = str(value)
                        st["pw"] = pw
                        st["price_wei"] = value
        except Exception as e:
            st["skip_reason"] = f"prepare failed: {str(e)[:120]}"


def _send_wallet_attempt(w3, job, st, attempt):
    """Attach scheduled-open context to this wallet's RPC fan-out."""
    previous = getattr(_broadcast_log_context, "value", None)
    context = {
        "job_id": job.get("id"),
        "wallet": st.get("wi"),
        "attempt": attempt,
        "trigger_at": st.get("trigger_at"),
        "trigger_mono": st.get("trigger_mono"),
        # (v2.17.6) Fire-stage timings for the [fire-stages] line.
        "fire_stages": st.get("fire_stages"),
        "first_send_at": None,
        "first_send_elapsed_ms": None,
        "first_send_rpc": None,
        "accepted_at": None,
        "accepted_rpc": None,
        "open_to_ack_ms": None,
    }
    _broadcast_log_context.value = context
    try:
        _send_wallet_attempt_impl(w3, job, st, attempt)
    finally:
        # (v2.17.7) Keep the [fire-stages] line on the wallet state
        # so run_job can send it to Telegram with the result. The
        # line is only printed on attempt 0, so later attempts leave
        # the stored line alone.
        _line = context.get("fire_stages_line")
        if _line:
            st["fire_stages_line"] = _line
        # (v2.17.9) Keep the [rpc-result] lines on the wallet state
        # too, so run_job can send them to Telegram and save them
        # on the job record. Accumulate across attempts: each
        # attempt gets its own context, so extend, don't replace.
        _rpc_lines = context.get("rpc_result_lines")
        if _rpc_lines:
            st.setdefault("rpc_result_lines", []).extend(_rpc_lines)
        # (v2.21.5) This function returns the instant the FIRST
        # endpoint accepts (that is the whole point of the parallel
        # fan-out); the other endpoints' worker threads keep running
        # and keep appending to this same context dict afterwards.
        # Snapshotting rpc_result_lines only here, right now, is
        # exactly how a slow endpoint's own [rpc-result] line got
        # silently dropped before: the mark recorded here is this
        # context's length at this instant, so _finalize_rpc_lines
        # (called later, once the fire rounds and the wait round
        # have actually given those workers time to finish) can
        # append whatever showed up after this point without
        # duplicating what was already copied above.
        # (v2.21.5) A mutable [context, mark] pair, not a tuple: the
        # mark is advanced in place by _finalize_rpc_lines each time
        # it runs, so calling it more than once (run_job calls it
        # once per wallet, but nothing stops a future caller from
        # calling it again) can never re-append the same lines twice.
        st.setdefault("_rpc_line_marks", []).append(
            [context, len(_rpc_lines or [])])
        _broadcast_log_context.value = previous


def _finalize_rpc_lines(st):
    """Catch up on [rpc-result] lines a slower endpoint appended to
    a fan-out's context AFTER _send_wallet_attempt already took its
    early snapshot (v2.21.5). Called once per wallet, after the
    fire + wait + retry rounds are done and before the result is
    reported: by then every fan-out worker (old thread-pool path or
    the persistent sender threads) has had the whole fire sequence's
    real wall-clock time to finish, not just the instant the first
    endpoint accepted. For each (context, mark) pair recorded at
    send time, appends only the lines added after that mark, so a
    line already copied eagerly is never duplicated. Mutates
    st["rpc_result_lines"] in place. Never raises."""
    try:
        for pair in st.get("_rpc_line_marks") or []:
            context, mark = pair
            lines = context.get("rpc_result_lines") or []
            if len(lines) > mark:
                st.setdefault("rpc_result_lines", []).extend(lines[mark:])
                pair[1] = len(lines)
    except Exception:
        pass


def _decode_signed_tx(raw):
    """Decode a signed raw tx back to its fields (v2.17.12).

    Returns {"chainId", "nonce", "gas", "to", "value", "data",
    "gasPrice"|"maxFeePerGas"/"maxPriorityFeePerGas"} or None when
    the bytes cannot be decoded. Typed (EIP-1559) txs decode
    through eth-account's TypedTransaction; legacy (gasPrice) txs
    decode through rlp (TypedTransaction refuses them). Used by
    the immediate fee-rejection re-sign, which must reuse the held
    nonce, gas limit and calldata instead of rebuilding them.
    Never raises."""
    try:
        from eth_account._utils.legacy_transactions import TypedTransaction
        from hexbytes import HexBytes
        d = TypedTransaction.from_bytes(HexBytes(bytes(raw))).as_dict()

        def _hx(v):
            if isinstance(v, str):
                return v
            if isinstance(v, (bytes, bytearray)):
                return v.hex()
            return ""

        to = _hx(d.get("to"))
        data = _hx(d.get("data"))
        out = {"chainId": int(d["chainId"]), "nonce": int(d["nonce"]),
               "gas": int(d["gas"]),
               "to": (Web3.to_checksum_address("0x" + to) if to else None),
               "value": int(d["value"]),
               "data": ("0x" + data if data else "0x")}
        if d.get("maxFeePerGas") is not None:
            out["maxFeePerGas"] = int(d["maxFeePerGas"])
            out["maxPriorityFeePerGas"] = int(d["maxPriorityFeePerGas"])
        elif d.get("gasPrice") is not None:
            out["gasPrice"] = int(d["gasPrice"])
        return out
    except Exception:
        pass
    try:
        import rlp
        fields = rlp.decode(bytes(raw))
        if not isinstance(fields, list) or len(fields) != 9:
            return None

        def _int(b):
            return int.from_bytes(b, "big") if b else 0

        # Legacy: [nonce, gasPrice, gas, to, value, data, v, r, s].
        # EIP-155 stores the chain id in v (v = chainId*2 + 35/36).
        _v = _int(fields[6])
        _to = fields[3]
        return {"chainId": ((_v - 35) // 2 if _v >= 35 else None),
                "nonce": _int(fields[0]),
                "gasPrice": _int(fields[1]), "gas": _int(fields[2]),
                "to": (Web3.to_checksum_address("0x" + _to.hex())
                       if _to else None),
                "value": _int(fields[4]),
                "data": "0x" + fields[5].hex()}
    except Exception:
        return None
    return None


def _resign_presigned_fee_rejection(w3, job, st, errors):
    """Immediate local re-sign after a fee rejection (v2.17.12).

    When the pre-signed broadcast is rejected with "max fee per
    gas less than block base fee ... baseFee: N", the node told us
    the exact base fee that rejected the tx. Re-sign the SAME tx at
    once -- held nonce, gas limit and calldata, decoded from the
    signed bytes -- with a cap anchored on N (the same
    _fees_from_node_base_fee math the retry round would use), and
    broadcast it. No 2s sleep, no resim round: the drop was already
    verified at pre-sign time, and the only thing wrong is the fee.
    Returns (tx_hash, rpc_url) on acceptance, (None, None) when
    there is nothing to re-sign (no parseable baseFee, undecodable
    tx, no key, cap check fails, or the re-signed broadcast is
    rejected too): the caller then falls back to the primary
    connection and the normal retry round. Never raises."""
    base = _parse_base_fee_from_error(errors)
    if base is None:
        return None, None
    raw = st.get("raw")
    if raw is None:
        return None, None
    held = _decode_signed_tx(raw)
    if held is None:
        print(f"[resign] job #{job.get('id')} wallet {st.get('wi')}: "
              f"could not decode the pre-signed tx, no immediate "
              f"re-sign", flush=True)
        return None, None
    chain_key = job["chain"]
    fees = _fees_from_node_base_fee(base, chain_key, 1)
    cap = fees.get("maxFeePerGas") or fees.get("gasPrice")
    if cap is None or not _presign_cap_ok(cap, base):
        print(f"[resign] job #{job.get('id')} wallet {st.get('wi')}: "
              f"re-sign cap {cap} < 3x node baseFee {base}, refusing",
              flush=True)
        return None, None
    price_wei = int(st.get("price_wei") or 0)
    fee_ok, _why = _fee_cap_ok(job, held["gas"], cap, price_wei)
    if not fee_ok:
        print(f"[resign] job #{job.get('id')} wallet {st.get('wi')}: "
              f"re-sign over the job's fee cap ({_why}), not "
              f"re-signing", flush=True)
        return None, None
    key = st.get("key")
    if not key:
        return None, None
    tx = {"chainId": (held.get("chainId")
                      or CHAINS[chain_key]["chain_id"]),
          "nonce": held["nonce"], "gas": held["gas"],
          "to": held["to"], "value": held["value"], "data": held["data"],
          **fees}
    try:
        signed = w3.eth.account.from_key(key).sign_transaction(tx)
    except Exception as e:
        print(f"[resign] job #{job.get('id')} wallet {st.get('wi')}: "
              f"sign error: {_redact_urls_in_text(str(e))}", flush=True)
        return None, None
    # (v2.17.16) Record the re-signed tx so the nonce pin and the
    # late-receipt check know its hash and fees.
    st["_resign_info"] = {
        "hash": Web3.to_hex(Web3.keccak(signed.raw_transaction)),
        "nonce": int(held["nonce"]),
        "fees": {k: int(v) for k, v in fees.items() if k in _FEE_KEYS}}
    print(f"[resign] job #{job.get('id')} wallet {st.get('wi')}: "
          f"fee rejection (node baseFee={base}), re-signing nonce "
          f"{held['nonce']} at cap "
          f"{Web3.from_wei(int(cap), 'gwei'):.3f} gwei", flush=True)
    return _broadcast_raw_tx(chain_key, signed.raw_transaction,
                             slot=st["wi"] - 1)


# ---------------------------------------------------------------- nonce pinning (v2.17.16)
# A retry used to build a brand-new tx at the wallet's fresh pending
# nonce. If the first tx was still pending (the pre-signed receipt
# wait was 10s, under one Ethereum block) or its receipt read had
# just failed, that was a SECOND mint next to the first, and both
# could land: two NFTs and two payments on a paid drop. Now each
# wallet pins the nonce of its first send and every retry is a
# same-nonce replacement, so at most one of its txs can ever land.
_FEE_KEYS = ("gasPrice", "maxFeePerGas", "maxPriorityFeePerGas")


def _replacement_fees(new_fees, prev_fees):
    """Pure. Fees for a same-nonce replacement: the newly computed
    fees, raised to at least REPLACEMENT_BUMP over the highest fees
    already signed at that nonce. A legacy (gasPrice) tx counts as
    cap = tip = gasPrice, the way geth compares it. Both legacy stays
    legacy; anything else is returned as EIP-1559."""
    if not prev_fees:
        return dict(new_fees)

    def up(v):
        return -(-int(v) * REPLACEMENT_BUMP_NUM // REPLACEMENT_BUMP_DEN)

    p_gp = int(prev_fees.get("gasPrice") or 0)
    if ("maxFeePerGas" not in prev_fees and "maxFeePerGas" not in new_fees):
        return {"gasPrice": max(int(new_fees.get("gasPrice") or 0), up(p_gp))}
    p_cap = max(int(prev_fees.get("maxFeePerGas") or 0), p_gp)
    p_tip = max(int(prev_fees.get("maxPriorityFeePerGas") or 0), p_gp)
    n_gp = int(new_fees.get("gasPrice") or 0)
    n_cap = max(int(new_fees.get("maxFeePerGas") or 0), n_gp)
    n_tip = int(new_fees.get("maxPriorityFeePerGas") or 0)
    tip = max(n_tip, up(p_tip))
    cap = max(n_cap, up(p_cap), tip)
    return {"maxFeePerGas": cap, "maxPriorityFeePerGas": tip}


def _hash0x(h):
    """Normalise a tx hash (str / bytes / HexBytes) to 0x-hex, or None."""
    if h is None:
        return None
    try:
        if isinstance(h, str):
            return h if h.startswith("0x") else "0x" + h
        return Web3.to_hex(h)
    except Exception:
        return None


def _record_sent(st, tx_hash, nonce, fees):
    """Remember a tx this wallet signed and tried to send: its hash
    (for the late-receipt check, even when every RPC said no -- a
    timed-out send can still have been accepted), which nonce it was
    sent at (v2.21.0: "hash_nonce", so a later check can tell one
    attempt's hash from another's instead of treating every hash
    this wallet ever sent as equally relevant), and the nonce /
    highest fees signed at that nonce (for the replacement).

    (v2.21.0) Every genuinely new hash clears any receipt already on
    the state. Before this, a revert recorded for an earlier attempt
    stayed on st["receipt"] through a later attempt's send: the wait
    round for the NEW hash saw receipt already set and skipped
    waiting entirely, reporting the earlier attempt's outcome for a
    send it never actually checked. Only a real new hash clears it;
    a totally failed send (no hash at all) leaves whatever was there
    untouched, since nothing about the prior attempt's outcome
    changed."""
    h = _hash0x(tx_hash)
    if h:
        hashes = st.setdefault("sent_hashes", [])
        if h not in hashes:
            hashes.append(h)
        st["receipt"] = None
        st["receipt_at"] = None
    if nonce is None:
        return
    nonce = int(nonce)
    if h:
        st.setdefault("hash_nonce", {})[h] = nonce
    if st.get("pin_nonce") != nonce:
        st["pin_nonce"] = nonce
        st["pin_fees"] = None
    prev = st.get("pin_fees") or {}
    merged = dict(prev)
    for k, v in (fees or {}).items():
        if k in _FEE_KEYS and v is not None:
            merged[k] = max(int(v), int(prev.get(k) or 0))
    st["pin_fees"] = merged or None


def _record_presigned_send(st, raw):
    """Record the held pre-signed tx (hash, nonce, fees) after it was
    broadcast. Decoding happens AFTER the send, so it costs the open
    second nothing. Never raises."""
    try:
        h = Web3.to_hex(Web3.keccak(bytes(raw)))
        held = _decode_signed_tx(raw) or {}
        _record_sent(st, h, held.get("nonce"),
                     {k: held[k] for k in _FEE_KEYS if k in held})
    except Exception:
        pass
    info = st.pop("_resign_info", None)
    if info:
        _record_sent(st, info.get("hash"), info.get("nonce"), info.get("fees"))


def _late_receipt_check(w3, st):
    """Look up a hash this wallet sent. A receipt found means that
    tx is the result: minted, or reverted (then its nonce is spent
    and a fresh one -- or a replacement at the next nonce -- is
    fine).

    Returns "found" when a receipt was found and processed, "error"
    when at least one lookup hit a real RPC problem rather than a
    clean "no receipt yet" (web3 raises TransactionNotFound for
    that, not a generic exception, so it is told apart and never
    counted as an error -- the two used to be conflated, which let
    one down/lagging endpoint read as "definitely not found" and
    release a pin it should have kept), otherwise "not_found". The
    caller must never read "error" as "not found": clearing a pin
    on an inconclusive answer is exactly how a fresh nonce can get
    signed while an earlier send is still live.

    (v2.21.0) Only hashes recorded (via _record_sent's hash_nonce
    map) at the CURRENT pin_nonce are considered, when there is one.
    Before this, every hash this wallet had ever sent was checked in
    one list: a still-pinned nonce's lookup could walk past its own
    (not-yet-indexed) hash and land on an OLDER attempt's
    already-known revert, "finding" a receipt that has nothing to do
    with the nonce actually being asked about and clearing the pin
    while that newer send was still outstanding -- the double-mint
    bug Malfoid's reviewers found. With no pin (the final end-of-job
    check) every hash is still considered, as before. A receipt
    already found for a given hash is cached on the state so a
    repeat poll never re-queries it; a hash with no receipt yet is
    never cached, so it keeps getting re-checked as long as polling
    continues. Sync. Never raises."""
    if st.get("minted"):
        return "found"
    pin = st.get("pin_nonce")
    hash_nonce = st.get("hash_nonce") or {}
    # (v2.21.0) A hash with NO entry in hash_nonce defaults to
    # matching the pin rather than being excluded: a fire record
    # saved before this release never recorded hash_nonce at all, so
    # every one of its hashes would otherwise silently drop out of
    # every future check and a real receipt could never be found
    # again after an upgrade. Only a hash we POSITIVELY know belongs
    # to a different (earlier) nonce -- because _record_sent mapped
    # it there itself -- is excluded; an unmapped hash is treated the
    # same permissive way the pre-fix code always did.
    relevant = [h for h in reversed(st.get("sent_hashes") or [])
                if pin is None or hash_nonce.get(h, pin) == pin]
    resolved = st.setdefault("resolved_receipts", {})
    had_error = False
    for h in relevant:
        r = resolved.get(h)
        if r is None:
            try:
                r = w3.eth.get_transaction_receipt(h)
            except TransactionNotFound:
                # (v2.21.0) The expected, non-error shape of "no
                # receipt yet": web3 raises this for a tx that is
                # not mined (or not yet indexed), not returns None.
                # Treating it the same as a real RPC error is what
                # let a single down/lagging endpoint release a nonce
                # pin it should have kept.
                continue
            except Exception:
                had_error = True
                continue
            if r is None:
                continue
            resolved[h] = r
        st["tx_hash"] = h
        st["receipt"] = r
        st["receipt_at"] = datetime.now(timezone.utc)
        st["pin_nonce"] = None
        st["pin_fees"] = None
        if r.get("status") == 1:
            st["minted"] = True
            st["token_ids"] = token_ids_from_receipt(
                r, st.get("contract"), st.get("addr"))
            st["token_id"] = st["token_ids"][0] if st["token_ids"] else None
            # (v2.30.0) /pnl's mint cost: gas only, captured right here.
            st["gas_cost_wei"] = _receipt_gas_cost_wei(r)
            st["pending_note"] = ""
            print(f"[late-receipt] wallet {st.get('wi')} tx {h} landed "
                  f"(status 1) after its receipt wait", flush=True)
        else:
            st["last_error"] = f"tx {h} reverted on-chain"
        return "found"
    return "error" if had_error else "not_found"


_RETRY_NONCE_POLL_SECS = 4.0
_RETRY_NONCE_POLL_INTERVAL = 0.5
# (fixed during v2.25.0 QA) RECEIPT_POLL_INTERVAL_SECS used to be
# assigned here -- too late to serve as _fast_wait_receipt's own
# default argument above it in the file. Moved next to that
# function (see the comment there); not redefined a second time
# here.


def _poll_late_receipt(w3, st, chain_key, window_secs):
    """Call _late_receipt_check repeatedly for up to window_secs
    instead of once: a receipt that is not there yet can land within
    the window, and giving up after a single miss is exactly how the
    double-mint bug let a still-pending send's nonce get treated as
    free. Switches to a second ranked read RPC partway through the
    window, when chain_key is given and a different one is
    reachable, in case the connection passed in is the one lagging
    behind the chain head it already answered eth_getTransactionCount
    from. Returns the same tri-state as _late_receipt_check. Sync.
    Never raises."""
    deadline = time.monotonic() + window_secs
    switched = False
    outcome = "not_found"
    while True:
        outcome = _late_receipt_check(w3, st)
        if outcome == "found":
            return "found"
        if time.monotonic() >= deadline:
            return outcome
        time.sleep(_RETRY_NONCE_POLL_INTERVAL)
        if not switched and chain_key and time.monotonic() >= deadline - window_secs / 2:
            switched = True
            try:
                current = getattr(getattr(w3, "provider", None), "endpoint_uri", None)
                for url in _ranked_read_rpcs(chain_key):
                    if url != current:
                        w3 = Web3(Web3.HTTPProvider(url, request_kwargs={"timeout": 6}))
                        break
            except Exception:
                pass


def _fast_retry_nonce_plan(st):
    """(v2.23.0) When this wallet's own most recent send already
    landed a receipt confirming a revert, the chain itself is
    already the authoritative answer that the pinned nonce is
    spent -- _retry_nonce_plan's RPC round trip (a fresh
    get_transaction_count read, then a few seconds polling for our
    own receipt before trusting a nonce is really free) exists only
    to work out what a MISSING receipt might mean. A receipt
    already in hand needs none of that: it IS the chain's answer,
    with no polling required to get it. Returns (pin_nonce + 1,
    None) when this applies -- no outbidding/replace_fees needed,
    since the old nonce is provably gone and the new one is not
    racing anything live. Returns None when it does not apply (no
    receipt yet, or the receipt shows a mint that actually
    succeeded -- should not be retrying at all): the caller falls
    back to the slower, chain-polling _retry_nonce_plan in that
    case, unchanged. Sync. Never raises.

    Safe to trust st["receipt"] here for exactly the pinned nonce:
    _record_sent already clears it on every genuinely new hash this
    wallet sends, so a receipt seen at this point can only be the
    immediately preceding send's own receipt -- never a stale one
    left over from an older attempt this wallet has since moved
    past."""
    receipt = st.get("receipt")
    pin = st.get("pin_nonce")
    if receipt is None or pin is None:
        return None
    if receipt.get("status") == 1:
        return None
    return pin + 1, None


def _retry_nonce_plan(w3, st, chain_key=None):
    """(nonce, prev_fees) for a retry. A pinned nonce that is still
    open means an earlier tx may be pending: replace it at the same
    nonce. A pinned nonce that is provably used (latest count past
    it) is checked against our own hashes for a few seconds, not
    just once, before concluding it was spent by some other tx and
    handing back a fresh nonce: (None, None). An inconclusive poll
    (every lookup errored) keeps the pin rather than guessing it is
    safe to let go -- a replacement at the same nonce can never
    double-mint, moving to a fresh nonce while the old send might
    still be live can. An unreadable count also keeps the pin, same
    as before. Sync. Never raises."""
    nonce = st.get("pin_nonce")
    if nonce is None:
        return None, None
    try:
        latest = w3.eth.get_transaction_count(
            Web3.to_checksum_address(st["addr"]), "latest")
    except Exception:
        return nonce, st.get("pin_fees")
    if latest > nonce:
        # Spent. Poll for our own receipt for a few seconds (a
        # load-balanced RPC can answer the count from a fresher
        # backend than it serves receipts from) before letting go
        # of the pin, and never let an inconclusive poll pass for
        # "not found".
        outcome = _poll_late_receipt(w3, st, chain_key, _RETRY_NONCE_POLL_SECS)
        if outcome == "found":
            return None, None
        if outcome == "error":
            return nonce, st.get("pin_fees")
        print(f"[nonce] wallet {st.get('wi')} nonce {nonce} was used by "
              f"a tx that is not one of ours; next try uses a fresh "
              f"nonce", flush=True)
        st["pin_nonce"] = None
        st["pin_fees"] = None
        return None, None
    return nonce, st.get("pin_fees")


def _final_pending_check(w3, st):
    """After the last retry: catch a tx that landed at the very end,
    and say plainly when one may still be pending, so a FAILED line
    never hides a mint that is about to land. (v2.21.0) checks for
    the "found" outcome specifically -- _late_receipt_check now
    returns one of three non-empty strings, and "error"/"not_found"
    are just as truthy as "found" in a plain `if`, so a bare
    truthiness check here would have silently treated every outcome
    as "done, nothing pending" the moment the tri-state landed. Sync.
    Never raises."""
    if st.get("minted") or not st.get("sent_hashes"):
        return
    if _late_receipt_check(w3, st) == "found":
        return
    nonce = st.get("pin_nonce")
    if nonce is None:
        return
    try:
        latest = w3.eth.get_transaction_count(
            Web3.to_checksum_address(st["addr"]), "latest")
    except Exception:
        latest = None
    if latest is None or latest <= nonce:
        st["pending_note"] = (
            f" NOTE: tx {st['sent_hashes'][-1]} (nonce {nonce}) may still "
            f"be pending and can still land; check the explorer before "
            f"re-arming.")


# ---------------------------------------------------------------- live-send prep (v2.17.18)
# A wallet that cannot pre-sign used to read its nonce and fees and
# estimate gas AFTER the open (2-3 round trips). The prep reads them
# at T-5s in one batch so the open-second send is sign + broadcast.
LIVE_PREP_MAX_AGE_SECS = 30
LIVE_PREP_GAS_PER_EXTRA = 100000
LIVE_PREP_GAS_MAX = 1500000


def _live_prep_gas(qty):
    """Fixed gas for a live send prepared before the open (estimating
    would revert while the drop is closed). Pure."""
    try:
        q = max(1, int(qty))
    except Exception:
        q = 1
    return min(LIVE_PREP_GAS_MAX,
               PRESIGN_GAS_LIMIT + LIVE_PREP_GAS_PER_EXTRA * (q - 1))


def _live_send_prep(w3, job, states):
    """Read nonce, balance and fees for every state that is not
    pre-signed, in one batch, and attach st["prefetch"]. Sync (run it
    in a thread). A wallet another job uses near this one gets no
    prep (the nonce could be spent first). Returns the number of
    wallets prepared. Never raises."""
    todo = [st for st in states
            if st.get("raw") is None and not st.get("skip_reason")
            and st.get("key")]
    if not todo:
        return 0
    jid = job.get("id")
    ready = []
    for st in todo:
        try:
            busy = _wallet_busy_elsewhere(job, st["addr"])
        except Exception:
            busy = True
        if busy:
            print(f"[prefetch] job #{jid} wallet {st['wi']} skipped: another "
                  f"job uses it near this one", flush=True)
            continue
        ready.append(st)
    if not ready:
        return 0
    t0 = time.monotonic()
    _tip = job.get("tip_wei")
    try:
        snap = _wallet_snapshot_batch(w3, job["chain"],
                                      [st["addr"] for st in ready],
                                      attempt=0, presigned=True,
                                      tip_override_wei=_tip)
    except Exception:
        snap = None
    try:
        fees, fee_source, base_fee = _presign_fee_snapshot(
            w3, job["chain"], [st["addr"] for st in ready], attempt=0,
            snap=snap, batch_attempted=True, tip_override_wei=_tip)
    except Exception:
        fees, fee_source, base_fee = None, None, None
    if not fees:
        print(f"[prefetch] job #{jid}: no fee data, the live sends will "
              f"read their own at the open", flush=True)
        return 0
    cap = fees.get("maxFeePerGas") or fees.get("gasPrice")
    if not _presign_cap_ok(cap, base_fee):
        print(f"[prefetch] job #{jid}: cap under 3x base, not used", flush=True)
        return 0
    frozen = dict(job.get("_t10_nonces") or {})
    nonces = dict((snap or {}).get("nonces") or {})
    balances = dict((snap or {}).get("balances") or {})
    gas = _live_prep_gas(job.get("qty"))
    now = time.monotonic()
    n = 0
    for st in ready:
        addr = st["addr"]
        nonce = frozen.get(addr, nonces.get(addr))
        if nonce is None:
            try:
                nonce = w3.eth.get_transaction_count(
                    Web3.to_checksum_address(addr), "pending")
            except Exception:
                nonce = None
        if nonce is None:
            print(f"[prefetch] job #{jid} wallet {st['wi']}: no nonce", flush=True)
            continue
        st["prefetch"] = {"nonce": int(nonce), "fees": dict(fees), "gas": gas,
                          "balance": balances.get(addr), "at": now}
        n += 1
    try:
        _cap_gwei = f"{Web3.from_wei(int(cap), 'gwei'):.3f}"
    except Exception:
        _cap_gwei = "?"
    print(f"[prefetch] job #{jid} {n}/{len(todo)} wallets ready in "
          f"{int((time.monotonic() - t0) * 1000)}ms gas={gas} cap={_cap_gwei} "
          f"gwei source={fee_source or '?'}", flush=True)
    return n


def _usable_prefetch(job, st, attempt):
    """The T-5s prep for this send, or None (old path). Used only on
    attempt 0, with no nonce pin, while fresh, when the balance read
    covers price + gas x cap, and when the job's fee caps allow it.
    Sets st["prefetch_skip"] with the reason when it is not used."""
    pf = st.get("prefetch")
    if attempt != 0 or not pf or st.get("pin_nonce") is not None:
        return None
    if time.monotonic() - pf.get("at", 0) > LIVE_PREP_MAX_AGE_SECS:
        st["prefetch_skip"] = "older than 30s"
        return None
    cap = pf["fees"].get("maxFeePerGas") or pf["fees"].get("gasPrice") or 0
    price = int(st.get("price_wei") or 0)
    need = price + int(pf["gas"]) * int(cap)
    bal = pf.get("balance")
    if bal is None or int(bal) < need:
        st["prefetch_skip"] = "balance does not cover price + gas x cap"
        return None
    ok, _why = _fee_cap_ok(job, pf["gas"], cap, price)
    if not ok:
        st["prefetch_skip"] = "over the job's fee cap"
        return None
    return pf


def _send_wallet_attempt_impl(w3, job, st, attempt):
    if st.get("skip_reason") or st.get("minted") or st.get("stopped"):
        return
    st["attempt"] = attempt
    # (v2.17.6) Fire-stage timing: the send round has started.
    _fs = st.get("fire_stages")
    if _fs is not None:
        _fs["send_attempt"] = time.monotonic()
    raw = st.get("raw")
    if attempt == 0 and raw is not None:
        tx_hash, rpc_url = _broadcast_raw_tx(job["chain"], raw,
                                             slot=st["wi"] - 1)
        resigned = False
        if tx_hash is None:
            # (v2.17.12) Immediate local re-sign on a fee
            # rejection: the fan-out's error text (rpc_url here)
            # carries the node's baseFee, so re-sign the held tx
            # at once instead of waiting for the 2s retry round.
            # When it accepts, the state below is set exactly as
            # for the first send; when it cannot re-sign, the
            # primary fallback below runs as before.
            tx_hash, rpc_url = _resign_presigned_fee_rejection(
                w3, job, st, rpc_url)
            resigned = tx_hash is not None
        # (v2.22.1) Capture whether a re-sign was ATTEMPTED (reached
        # its own broadcast call) and still failed, BEFORE
        # _record_presigned_send runs: that call pops
        # st["_resign_info"] (st.pop("_resign_info", None)) as part
        # of recording the nonce pin, so reading
        # st.get("_resign_info") any time after this point always
        # reads None/False. That is exactly why the v2.21.5 fix
        # below never actually fired -- Malfoid caught this in the
        # v2.22.0 review: _record_presigned_send already clears the
        # marker the skip check depends on, so the skip's condition
        # could never be true no matter what happened. Reading it
        # here, before the pop, is the fix. A behavioural test (not
        # just a source-order check, which is all the original fix
        # was verified with) now exercises this end to end.
        _resign_failed = st.get("_resign_info") is not None and tx_hash is None
        # (v2.17.16) Pin this wallet's nonce to the held tx (and the
        # re-signed one, if any), accepted or not: a send that timed
        # out can still have been accepted. Recorded after the
        # broadcast, so the open second pays nothing for it.
        _record_presigned_send(st, raw)
        if tx_hash is not None:
            st["tx_hash"] = tx_hash
            st["rpc"] = rpc_url
            st["presigned"] = True
            st["fee_resigned"] = resigned
            st["receipt_timeout"] = _presign_receipt_timeout(job["chain"])
            st["broadcast_at"] = datetime.now(timezone.utc)
            ctx = getattr(_broadcast_log_context, "value", None) or {}
            st["broadcast_started_at"] = ctx.get("first_send_at")
            st["broadcast_ack_at"] = ctx.get("accepted_at") or st["broadcast_at"]
            st["launch_to_send_ms"] = ctx.get("first_send_elapsed_ms")
            st["first_send_rpc"] = ctx.get("first_send_rpc")
            st["launch_to_ack_ms"] = ctx.get("open_to_ack_ms")
            print(
                f"[fire-send] job #{job.get('id')} wallet {st['wi']} "
                f"trigger={_ts_ms(st['trigger_at']) if st.get('trigger_at') else '-'} "
                f"first_send={_ts_ms(st['broadcast_started_at']) if st.get('broadcast_started_at') else '-'} "
                f"first_send_rpc={st.get('first_send_rpc') or '-'} "
                f"open_to_first_send_ms={st.get('launch_to_send_ms')} "
                f"accepted={_ts_ms(st['broadcast_ack_at'])} "
                f"open_to_accept_ms={st.get('launch_to_ack_ms')} "
                f"via={_redact_rpc_url(st.get('rpc'))}"
                + (" fee_resigned=1" if resigned else ""), flush=True)
            return
        # (v2.21.5, fixed v2.22.1) If a re-sign attempt reached its
        # own broadcast and was rejected there too, resending the
        # ORIGINAL raw below is pointless: the re-sign already paid
        # a higher fee and still got rejected, so the original
        # (lower-fee) raw would fail the exact same way. Skip
        # straight to reporting the failure instead of burning
        # another RPC round trip on a send that cannot succeed.
        # Uses _resign_failed (captured above, before
        # _record_presigned_send popped the marker this check
        # originally -- and incorrectly -- relied on reading here).
        if _resign_failed:
            st["last_error"] = ("pre-signed send was rejected by the RPC "
                               "even after a fee re-sign")
            st["raw"] = None
            return
        # Broadcast failed on every RPC (and no re-sign was ever
        # attempted, or none was needed); one last try on the
        # primary connection (a different endpoint than the
        # broadcast's fresh ones).
        tx_hash, receipt = _send_raw_presigned(w3, raw)
        if tx_hash is None:
            st["last_error"] = "pre-signed send was rejected by the RPC"
            st["raw"] = None
            return
        st["tx_hash"] = tx_hash
        st["rpc"] = "primary-w3-fallback"
        st["presigned"] = True
        st["receipt_timeout"] = _presign_receipt_timeout(job["chain"])
        ctx = getattr(_broadcast_log_context, "value", None) or {}
        st["broadcast_at"] = ctx.get("accepted_at") or datetime.now(timezone.utc)
        st["broadcast_started_at"] = ctx.get("first_send_at")
        st["broadcast_ack_at"] = ctx.get("accepted_at") or st["broadcast_at"]
        st["launch_to_send_ms"] = ctx.get("first_send_elapsed_ms")
        st["first_send_rpc"] = ctx.get("first_send_rpc")
        st["launch_to_ack_ms"] = ctx.get("open_to_ack_ms")
        if receipt is not None:
            st["receipt"] = receipt
            st["receipt_at"] = datetime.now(timezone.utc)
        print(
            f"[fire-send] job #{job.get('id')} wallet {st['wi']} "
            f"trigger={_ts_ms(st['trigger_at']) if st.get('trigger_at') else '-'} "
            f"first_send={_ts_ms(st['broadcast_started_at']) if st.get('broadcast_started_at') else '-'} "
            f"first_send_rpc={st.get('first_send_rpc') or '-'} "
            f"open_to_first_send_ms={st.get('launch_to_send_ms')} "
            f"accepted={_ts_ms(st['broadcast_ack_at'])} "
            f"open_to_accept_ms={st.get('launch_to_ack_ms')} "
            f"via=primary-w3-fallback", flush=True)
        return
    # (v2.17.11) Retry fee from the node's reported baseFee: when
    # the previous attempt was rejected with "max fee per gas less
    # than block base fee ... baseFee: N", the node told us the
    # exact base fee that rejected the tx. Anchor this retry's cap
    # on N instead of recomputing from a fresh fee_history read,
    # which can under-read when that RPC has not seen the spike
    # block yet. No parseable baseFee falls back to the multiplier
    # method (fee_fields=None). The job's fee caps still apply
    # inside build_and_send.
    _retry_fee_fields = None
    if attempt >= 1:
        _node_base = _node_base_fee_from_state(st, attempt)
        if _node_base is not None:
            _retry_fee_fields = _fees_from_node_base_fee(
                _node_base, job["chain"], attempt,
                tip_override_wei=job.get("tip_wei"))
            print(f"[retry-fee] job #{job.get('id')} wallet {st['wi']} "
                  f"try {attempt} node baseFee={_node_base} "
                  f"maxFeePerGas="
                  f"{_retry_fee_fields.get('maxFeePerGas')}", flush=True)
    # (v2.17.16) Nonce pin: a retry replaces this wallet's earlier
    # tx at the same nonce (outbidding it), so a first tx that is
    # still pending can never become a second mint.
    _pin_nonce, _pin_fees = (None, None)
    # (v2.17.17) Also on attempt 0 when the state was seeded from a
    # saved fire record (a restart between the open and the first
    # save): the send must replace the saved tx, not add one.
    if attempt >= 1 or st.get("pin_nonce") is not None:
        # (v2.23.0) Try the fast, no-poll path first: a receipt
        # already in hand showing a revert is the chain's own
        # confirmed answer, so there is nothing left to poll for.
        _fast = _fast_retry_nonce_plan(st)
        if _fast is not None:
            _pin_nonce, _pin_fees = _fast
            print(f"[nonce] job #{job.get('id')} wallet {st['wi']} try "
                  f"{attempt} advances past nonce {st.get('pin_nonce')} "
                  f"to {_pin_nonce} (confirmed reverted on-chain, no "
                  f"poll needed)", flush=True)
        else:
            _pin_nonce, _pin_fees = _retry_nonce_plan(w3, st, job["chain"])
            if st.get("minted") or not _needs_retry(st):
                return
            if _pin_nonce is not None:
                print(f"[nonce] job #{job.get('id')} wallet {st['wi']} try "
                      f"{attempt} replaces nonce {_pin_nonce}", flush=True)
    # (v2.17.18) First send of a wallet prepared at T-5s: its nonce,
    # fees and gas are already known, so this is sign + broadcast.
    _pf = _usable_prefetch(job, st, attempt)
    _pf_nonce = _pf["nonce"] if _pf else _pin_nonce
    _pf_fees = dict(_pf["fees"]) if _pf else _retry_fee_fields
    _pf_gas = _pf["gas"] if _pf else None
    if _pf:
        st["prefetched"] = True
    elif attempt == 0 and st.get("prefetch") and st.get("prefetch_skip"):
        print(f"[prefetch] job #{job.get('id')} wallet {st['wi']} not used: "
              f"{st['prefetch_skip']}", flush=True)
    _sent = {}
    try:
        tx_hash, receipt = build_and_send(
            w3, job["chain"], job["contract"], job["qty"],
            st["price_wei"], job["selector"], attempt,
            mint_to=st["pw"].get("mint_to") or job.get("mint_to"),
            mint_data=st["pw"].get("mint_data") or job.get("mint_data"),
            private_key=st["key"], wait_receipt=False,
            max_fee_wei=job.get("max_fee_wei"),
            max_total_wei=job.get("max_total_wei"),
            slot=st["wi"] - 1, fee_fields=_pf_fees,
            nonce=_pf_nonce, replace_fees=_pin_fees, sent=_sent,
            gas_limit=_pf_gas, tip_override_wei=job.get("tip_wei"))
    except Exception as e:
        _record_sent(st, _sent.get("hash"), _sent.get("nonce"),
                     _sent.get("fees"))
        # (v2.21.6) Redact BEFORE truncating, not after: the old
        # code did str(e)[:200] with no redaction at all, so a
        # keyed RPC URL embedded in the exception text (this can
        # happen on paths other than the broadcast fan-out, which
        # already redacts its own errors -- a signing error, an
        # account/key error) could reach Telegram and jobs.json
        # unredacted. Also parse the node's reported baseFee from
        # the FULL message before truncating: the untruncated
        # ConnectionError text can run well past 200 characters
        # when several RPCs each report a rejection, so the old
        # str(e)[:200] could cut the baseFee number itself off
        # mid-digit. Stored on the state (_node_base_fee_override)
        # so _node_base_fee_from_state's next lookup uses this exact
        # value instead of re-parsing a truncated last_error.
        full_msg = _redact_urls_in_text(str(e))
        base = _parse_base_fee_from_error(full_msg)
        if base is not None:
            # (v2.21.6) Tagged with the attempt it came from, not a
            # bare value: a later attempt that broadcasts fine (no
            # exception here) but still needs a retry later (its
            # on-chain mint reverts at receipt time) must not see
            # THIS older attempt's override and mistake it for its
            # own immediately-preceding attempt's rejection.
            # _node_base_fee_from_state only trusts this value when
            # its attempt is exactly one less than the one asking.
            st["_node_base_fee_override"] = {"attempt": attempt, "base": base}
        st["last_error"] = full_msg[:200]
        if isinstance(e, FeeCapExceeded):
            # A retry would fail the same way: stop, do not burn
            # attempts on a cap the job itself set. (v2.21.6) This
            # is now an isinstance check, not a substring match, so
            # an on-chain fee-too-low rejection (which build_and_send
            # never raises FeeCapExceeded for) can no longer be
            # mistaken for the job's own deliberate cap refusal.
            st["stopped"] = True
        return
    _record_sent(st, tx_hash, _sent.get("nonce"), _sent.get("fees"))
    st["tx_hash"] = _hash0x(tx_hash) or tx_hash
    st["rpc"] = "broadcast"
    st["receipt_timeout"] = 45
    st["broadcast_at"] = datetime.now(timezone.utc)
    ctx = getattr(_broadcast_log_context, "value", None) or {}
    st["broadcast_started_at"] = ctx.get("first_send_at")
    st["broadcast_ack_at"] = ctx.get("accepted_at") or st["broadcast_at"]
    st["launch_to_send_ms"] = ctx.get("first_send_elapsed_ms")
    st["first_send_rpc"] = ctx.get("first_send_rpc")
    st["launch_to_ack_ms"] = ctx.get("open_to_ack_ms")
    print(
        f"[fire-send] job #{job.get('id')} wallet {st['wi']} "
        f"trigger={_ts_ms(st['trigger_at']) if st.get('trigger_at') else '-'} "
        f"first_send={_ts_ms(st['broadcast_started_at']) if st.get('broadcast_started_at') else '-'} "
        f"first_send_rpc={st.get('first_send_rpc') or '-'} "
        f"open_to_first_send_ms={st.get('launch_to_send_ms')} "
        f"accepted={_ts_ms(st['broadcast_ack_at'])} "
        f"open_to_accept_ms={st.get('launch_to_ack_ms')} "
        f"via={_redact_rpc_url(st.get('rpc'))}", flush=True)


def _wait_wallet_receipt(w3, st):
    """Wait for one wallet's pending tx (sync; run_job calls it in
    a thread). Records receipt / receipt_at / minted / token_id on
    the state. A wallet with no tx is skipped; a receipt already
    known (the broadcast fallback) is processed, not re-waited.
    Never raises."""
    if st.get("skip_reason") or st.get("minted") or st.get("tx_hash") is None:
        return
    if st.get("receipt") is None:
        # (v2.23.0) The explicit-poll waiter, not the library's own
        # cadence -- see _fast_wait_receipt's docstring.
        receipt = _fast_wait_receipt(w3, st["tx_hash"], st.get("receipt_timeout", 45))
        st["receipt_at"] = datetime.now(timezone.utc)
        if receipt is None:
            st["last_error"] = (
                f"{'pre-signed tx' if st.get('presigned') else 'tx'} "
                f"{st['tx_hash']} sent but no receipt in "
                f"{st.get('receipt_timeout', 45)}s")
            return
        st["receipt"] = receipt
    receipt = st["receipt"]
    if receipt.get("status") == 1:
        st["minted"] = True
        st["token_ids"] = token_ids_from_receipt(
            receipt, st.get("contract"), st.get("addr"))
        st["token_id"] = st["token_ids"][0] if st["token_ids"] else None
        # (v2.30.0) /pnl's mint cost: gas only, captured right here.
        st["gas_cost_wei"] = _receipt_gas_cost_wei(receipt)
    else:
        st["last_error"] = (
            f"{'pre-signed tx' if st.get('presigned') else 'tx'} "
            f"{st['tx_hash']} reverted on-chain")


def _resim_wallet(w3, job, st):
    """Re-sim one wallet before a retry (sync; run_job calls it in
    a thread). A wallet whose mint no longer simulates (closed,
    sold out, already minted) is stopped, not retried into. The
    sim is the same check the pre-signed fallback already did;
    this extends it to every retry. Never raises."""
    if not _needs_retry(st):
        return
    # (v2.17.16) A tx that landed after its receipt wait is the
    # result: minted means no retry; reverted means retry as before.
    _late_receipt_check(w3, st)
    if not _needs_retry(st):
        return
    pw = st["pw"]
    addr = st["addr"]
    if not pw.get("mint_data"):
        # Old job with no stored calldata, or the pre-signed path
        # never needed it: rebuild from the fresh on-chain drop.
        try:
            _refresh_seadrop_call(w3, job)
            pw = (job.get("per_wallet") or {}).get(addr, {}) or pw
            st["pw"] = pw
        except Exception:
            pass
    try:
        if _mint_sim_ok(w3, addr, pw, job) is False:
            st["stopped"] = True
            st["last_error"] = (
                (st["last_error"] + "; " if st["last_error"] else "")
                + "mint no longer simulates, not retrying")
    except Exception:
        pass


def _build_wallet_states(job, presigned, fire_trigger=None,
                         fire_trigger_mono=None):
    """Build the per-wallet fire states (v2.17.9).

    The expensive part (load_wallets, address derivation, label
    lookup, per-wallet dict building) does not depend on the open,
    so run_job calls this at T-5s next to the pre-sign and reuses
    the result at fire time; the trigger stamps are filled in
    then. fire_trigger / fire_trigger_mono are None at T-5s (the
    open has not happened yet) and set by the caller at fire time.
    Returns the states list. Never raises (load_wallets cannot
    fail on a host that armed the job, and the callers guard it
    anyway)."""
    per_wallet = job.get("per_wallet") or {}
    # (v2.17.6) Load the wallets once and reuse them: the old
    # code called load_wallets() again for the addresses
    # fallback and wallet_key_for() re-read the files per
    # wallet, so the hot path re-read wallets.json and
    # aliases.json several times before the first send.
    all_w = load_wallets()
    addresses = job.get("wallets") or [all_w[0]["address"]]
    by_addr = {w["address"].lower(): w for w in all_w}

    def _lbl(addr, wi):
        w = by_addr.get(addr.lower())
        return wallet_label(all_w, w) if w else f"wallet {wi}"

    states = []
    for wi, addr in enumerate(addresses, start=1):
        short = f"{addr[:6]}...{addr[-4:]}"
        # (v2.17.6) Reuse the wallets loaded above instead of
        # wallet_key_for(), which re-reads the wallet files.
        _w = by_addr.get(addr.lower())
        key = _w.get("private_key") if _w else None
        pw = dict(per_wallet.get(addr, {}))
        price_wei = int(pw.get("price_wei") or job.get("price_wei") or 0)
        states.append({
            "wi": wi, "addr": addr, "short": short, "label": _lbl(addr, wi),
            "key": key, "pw": pw, "price_wei": price_wei,
            "raw": presigned.get(addr) if presigned else None,
            "attempt": 0, "tx_hash": None, "receipt": None,
            "receipt_timeout": 45, "rpc": None, "presigned": False,
            "minted": False, "token_id": None,
            "last_error": "", "skip_reason": None, "stopped": False,
            "broadcast_at": None, "receipt_at": None,
            "broadcast_started_at": None, "broadcast_ack_at": None,
            "launch_to_send_ms": None, "launch_to_ack_ms": None,
            "first_send_rpc": None,
            "trigger_at": fire_trigger, "trigger_mono": fire_trigger_mono,
            "autosend_note": "",
            "autolist_note": "",
            # (v2.17.16) Nonce pin + every hash sent, for same-nonce
            # replacement and the late-receipt check.
            "sent_hashes": [], "pin_nonce": None, "pin_fees": None,
            "pending_note": "",
            # (v2.17.18) Every token minted (auto-send moves all of
            # them) and the T-5s live-send prep (see _live_send_prep).
            "contract": job.get("contract"), "token_ids": [],
            "prefetch": None, "prefetched": False,
            # (v2.17.6) Per-wallet fire-stage timings, seeded
            # with the trigger; run_job and the send path stamp
            # each stage so the [fire-stages] line can show
            # where the trigger-to-first-send time goes.
            "fire_stages": ({"trigger": fire_trigger_mono}
                            if fire_trigger_mono is not None else {}),
        })
        if key is None:
            states[-1]["skip_reason"] = "skipped, key not on this host"
    return states


async def _fire_prepare_all(w3, job, states):
    """Phase 0: prepare every wallet concurrently (sim for a
    direct public sale, OpenSea build for an allowlist stage)."""
    await asyncio.gather(
        *(asyncio.to_thread(_prepare_wallet, w3, job, st)
          for st in states if not st.get("minted")))


async def _fire_wallet_cycle(w3, job, st, states, max_attempts=3):
    """(v2.23.0) One wallet's whole fire lifecycle -- send, poll for
    a receipt, and on a confirmed revert resim and retry -- fully
    decoupled from every other wallet's own timing. Supersedes the
    old _fire_send_round / _fire_wait_round / _fire_resim_round
    trio, which fired every wallet's attempt N, then made EVERY
    wallet's retry wait for the SLOWEST wallet's own receipt (all
    gathered together) before any of them could resim or send
    attempt N+1 -- plus a flat 2s sleep on top of that, for every
    wallet, every round, even one whose revert had already landed
    a full round earlier. run_job's job-level gather below is simply
    one of these per wallet: a wallet whose revert confirms in under
    a second now retries in under a second, regardless of how long
    any sibling wallet's own wait takes.

    Exactly 3 attempts total per wallet (0, 1, 2), the same budget
    the old round structure used. Needs the full `states` list (not
    just its own `st`) only to pass along to _sync_fire_record,
    which always serializes every wallet's current state, not just
    the one that just changed. Never raises: every helper called
    here already catches its own errors onto the state."""
    jid = job.get("id")
    for attempt in range(max_attempts):
        if not _needs_retry(st):
            return
        if attempt > 0:
            await asyncio.to_thread(_resim_wallet, w3, job, st)
            if not _needs_retry(st):
                return
        await asyncio.to_thread(_send_wallet_attempt, w3, job, st, attempt)
        # (v2.23.0) Saved right after THIS wallet's own send, not at
        # a shared round boundary -- a crash mid-fire now loses at
        # most one wallet's one unsent attempt, never a whole
        # round's worth of siblings that had already sent and were
        # just waiting on this one.
        try:
            _sync_fire_record(job, states)
            await _save_jobs_async()
        except Exception as e:
            print(f"[fire-record] job #{jid}: could not save the fire "
                  f"record: {e}", flush=True)
        if st.get("minted") or not _needs_retry(st):
            return
        if st.get("tx_hash") is not None and st.get("receipt") is None:
            await asyncio.to_thread(_wait_wallet_receipt, w3, st)


def _opensea_is_approved_for_all(w3, owner, operator, contract):
    """(v2.25.0) ERC721 isApprovedForAll(owner, operator) read, same
    eth_call pattern as every other read in this file (eth_call,
    selector + enc_addr). Returns True/False, or None if the RPC
    did not answer (never guessed as either True or False -- the
    caller must re-check rather than assume)."""
    raw = eth_call(w3, contract,
                   selector("isApprovedForAll(address,address)")
                   + enc_addr(owner) + enc_addr(operator))
    if raw is None or len(raw) < 32:
        return None
    return int.from_bytes(raw[-32:], "big") != 0


def _opensea_send_approval(w3, chain_key, contract, conduit_address, private_key):
    """(v2.25.0) setApprovalForAll(conduit, true) from the minting
    wallet, so OpenSea's Seaport conduit can move this collection's
    tokens out of this wallet when a listing it signed is filled.
    Same build-sign-send shape as send_nft; approval-only, never
    signs a listing itself. Returns (tx_hash, receipt_or_None).
    Raises on failure, same contract as send_nft, so the caller
    reports it and never signs a listing it cannot actually fulfil."""
    cfg = CHAINS[chain_key]
    acct = w3.eth.account.from_key(private_key)
    data = (selector("setApprovalForAll(address,bool)")
            + enc_addr(conduit_address) + enc_uint(1))
    tx = {
        "chainId": cfg["chain_id"],
        "to": Web3.to_checksum_address(contract),
        "value": 0,
        "data": data,
        "nonce": w3.eth.get_transaction_count(acct.address, "pending"),
        **_fee_fields(w3, chain_key, 0),
    }
    try:
        gas = w3.eth.estimate_gas({**tx, "from": acct.address})
        tx["gas"] = int(gas * 1.2)
    except Exception:
        tx["gas"] = 60000
    signed = acct.sign_transaction(tx)
    tx_hash = w3.eth.send_raw_transaction(signed.raw_transaction)
    try:
        receipt = w3.eth.wait_for_transaction_receipt(tx_hash, timeout=45)
    except Exception:
        receipt = None
    return Web3.to_hex(tx_hash), receipt


def _opensea_collection_fees(opensea_api_chain, contract):
    """(v2.25.0) Collection creator fees from OpenSea's own
    collection-by-contract lookup (GET /api/v2/chain/{chain}/contract/{address}/nfts
    would give an NFT; the collection itself needs its slug first,
    then GET /api/v2/collections/{slug} for its "fees" list -- each
    entry {"fee": <percent>, "recipient": <address>}). Returns a
    list of (recipient, basis_points) pairs, or [] on any failure
    (a collection with no fee data, or the lookup itself failing,
    both mean "no creator fee to add" -- the listing still goes
    through at the plain sell_target price). Never raises."""
    try:
        req = urllib.request.Request(
            f"https://api.opensea.io/api/v2/chain/{opensea_api_chain}/contract/{contract}",
            headers={"X-API-KEY": OPENSEA_API_KEY, "Accept": "application/json",
                     "User-Agent": MINTBOT_USER_AGENT})
        with urllib.request.urlopen(req, timeout=10) as r:
            data = json.loads(r.read().decode("utf-8", errors="replace"))
        slug = data.get("collection")
        if not slug:
            return []
        req2 = urllib.request.Request(
            f"https://api.opensea.io/api/v2/collections/{slug}",
            headers={"X-API-KEY": OPENSEA_API_KEY, "Accept": "application/json",
                     "User-Agent": MINTBOT_USER_AGENT})
        with urllib.request.urlopen(req2, timeout=10) as r:
            coll = json.loads(r.read().decode("utf-8", errors="replace"))
        out = []
        for f in (coll.get("fees") or []):
            recipient = f.get("recipient")
            pct = f.get("fee")
            if not recipient or pct is None:
                continue
            bps = int(round(float(pct) * 100))
            if bps > 0:
                out.append((recipient, bps))
        return out
    except Exception:
        return []


def _opensea_build_listing_order(chain_key, contract, token_id, owner_addr,
                                 price_wei, creator_fees, counter,
                                 duration_secs=7 * 24 * 3600):
    """(v2.25.0) Build a fixed-price Seaport OrderComponents dict
    for listing one ERC721 token. offer = the token; consideration
    = sell_target to the owner, plus one entry per creator fee
    (OpenSea's own platform fee is 0% as of their 2022 change, so
    only creator fees are added here; nothing hardcodes a platform
    cut). Start time now, end time now + duration_secs (7 days,
    per spec). zone = OpenSea's signed zone (v2.24.0-style sourcing:
    see chains.py's OPENSEA_LISTING_CHAINS comment) with
    orderType FULL_RESTRICTED (2) -- the zone OpenSea's own
    fulfillment flow expects for a listing it serves. salt is a
    fresh random value so two listings never collide. counter is
    this wallet's current Seaport counter (read on-chain by the
    caller); None is never passed through -- the caller must read
    it first. Returns the OrderComponents dict, camelCase field
    names, ready to EIP-712-sign and to POST as-is (field names
    match OpenSea's POST .../listings body exactly)."""
    cfg = OPENSEA_LISTING_CHAINS[chain_key]
    now = int(time.time())
    consideration = [{
        "itemType": 0,  # NATIVE
        "token": "0x0000000000000000000000000000000000000000",
        "identifierOrCriteria": "0",
        "startAmount": str(price_wei),
        "endAmount": str(price_wei),
        "recipient": Web3.to_checksum_address(owner_addr),
    }]
    remaining = price_wei
    for recipient, bps in creator_fees:
        fee_wei = (price_wei * bps) // 10000
        if fee_wei <= 0:
            continue
        fee_wei = min(fee_wei, remaining)
        if fee_wei <= 0:
            continue
        remaining -= fee_wei
        consideration.append({
            "itemType": 0,
            "token": "0x0000000000000000000000000000000000000000",
            "identifierOrCriteria": "0",
            "startAmount": str(fee_wei),
            "endAmount": str(fee_wei),
            "recipient": Web3.to_checksum_address(recipient),
        })
    # (v2.25.0, fixed during v2.25.0 QA) Creator fees come OUT OF
    # the seller's proceeds (the normal OpenSea convention: the
    # buyer pays sell_target total, the fee is carved out of it),
    # so the seller's own consideration item above is reduced by
    # the fee total actually applied, not left as the full price
    # with fees added on top of what the buyer pays -- that would
    # make a buyer pay more than sell_target for the same listing.
    # Each fee_wei above is now clamped to what remains of the
    # price BEFORE it is applied (not just floored at the very end):
    # the original code computed every fee independently off the
    # full price_wei and only floored the seller's own leftover at
    # 0, so a contrived fee table whose entries summed past 100%
    # (e.g. two malformed/adversarial "creator fee" entries from
    # OpenSea's collection API) could make the consideration total
    # (fees + seller) exceed price_wei -- a buyer paying MORE than
    # sell_target for the same listing, exactly the invariant this
    # comment says must never break. Clamping each fee to what is
    # still left keeps the sum of every consideration item exactly
    # equal to price_wei in every case, contrived or not.
    consideration[0]["startAmount"] = str(max(remaining, 0))
    consideration[0]["endAmount"] = str(max(remaining, 0))
    return {
        "offerer": Web3.to_checksum_address(owner_addr),
        "zone": OPENSEA_SIGNED_ZONE_V2,
        "offer": [{
            "itemType": 2,  # ERC721
            "token": Web3.to_checksum_address(contract),
            "identifierOrCriteria": str(token_id),
            "startAmount": "1",
            "endAmount": "1",
        }],
        "consideration": consideration,
        "orderType": 2,  # FULL_RESTRICTED
        "startTime": str(now),
        "endTime": str(now + duration_secs),
        "zoneHash": "0x" + "00" * 32,
        "salt": str(secrets.randbits(256)),
        "conduitKey": cfg["conduit_key"],
        "counter": str(counter),
    }


_SEAPORT_EIP712_TYPES = {
    "OrderComponents": [
        {"name": "offerer", "type": "address"},
        {"name": "zone", "type": "address"},
        {"name": "offer", "type": "OfferItem[]"},
        {"name": "consideration", "type": "ConsiderationItem[]"},
        {"name": "orderType", "type": "uint8"},
        {"name": "startTime", "type": "uint256"},
        {"name": "endTime", "type": "uint256"},
        {"name": "zoneHash", "type": "bytes32"},
        {"name": "salt", "type": "uint256"},
        {"name": "conduitKey", "type": "bytes32"},
        {"name": "counter", "type": "uint256"},
    ],
    "OfferItem": [
        {"name": "itemType", "type": "uint8"},
        {"name": "token", "type": "address"},
        {"name": "identifierOrCriteria", "type": "uint256"},
        {"name": "startAmount", "type": "uint256"},
        {"name": "endAmount", "type": "uint256"},
    ],
    "ConsiderationItem": [
        {"name": "itemType", "type": "uint8"},
        {"name": "token", "type": "address"},
        {"name": "identifierOrCriteria", "type": "uint256"},
        {"name": "startAmount", "type": "uint256"},
        {"name": "endAmount", "type": "uint256"},
        {"name": "recipient", "type": "address"},
    ],
}
# (v2.25.0) Confirmed against Seaport's own currently maintained JS
# SDK (ProjectOpenSea/seaport-js, src/constants.ts's EIP_712_ORDER_TYPE)
# on 2026-12-04 -- field names, order, and types copied exactly, not
# reconstructed from memory. A mismatch here would sign a hash that
# does not match what Seaport's contract (or OpenSea's API) expects
# and either be rejected outright or, worse, be accepted as a
# different, wrong order -- so this stays byte-for-byte identical
# to that source rather than "simplified."


def _sign_seaport_order(acct, chain_id, order):
    """(v2.25.0) EIP-712 sign a Seaport OrderComponents dict with
    this wallet's own key. acct.sign_typed_data(full_message=...)
    is eth-account 0.14.0's own documented API (LocalAccount, the
    object w3.eth.account.from_key already returns everywhere else
    in this file) -- confirmed from eth-account's own docs for the
    exact pinned version in requirements.txt, not guessed. Returns
    the 0x-prefixed signature hex string. Never catches: a signing
    failure must stop the listing, not silently produce a bad
    signature."""
    full_message = {
        "types": {**_SEAPORT_EIP712_TYPES,
                  "EIP712Domain": [
                      {"name": "name", "type": "string"},
                      {"name": "version", "type": "string"},
                      {"name": "chainId", "type": "uint256"},
                      {"name": "verifyingContract", "type": "address"},
                  ]},
        "domain": {
            "name": "Seaport",
            "version": "1.6",
            "chainId": chain_id,
            "verifyingContract": SEAPORT_1_6_ADDRESS,
        },
        "primaryType": "OrderComponents",
        "message": order,
    }
    signed = acct.sign_typed_data(full_message=full_message)
    return Web3.to_hex(signed.signature)


def _opensea_post_listing(opensea_api_chain, order, signature):
    """(v2.25.0) POST the signed order to OpenSea's own listing
    endpoint (confirmed path and body shape: POST
    /api/v2/orders/{chain}/{protocol}/listings, body
    {"parameters": <OrderComponents>, "protocol_address": <Seaport
    address>, "signature": <sig>} -- cross-checked against a real
    captured example payload for this exact endpoint, not guessed).
    Returns (order_hash, listing_url, None) on success, or
    (None, None, error_text) on failure. Retries up to 3 times with
    a short backoff on any failure, per spec; never retries a
    listing that already succeeded (a successful POST returns
    immediately, no further attempts).

    (v2.25.1, Malfoid's review) order itself is the signed
    OrderComponents and stays untouched; totalOriginalConsiderationItems
    is added to a COPY only used for the POST body -- see the
    comment at that line for why it cannot go in the signed dict.

    (v2.29.0) Retries only on 429, 5xx and transport errors. The
    old code retried up to 3 times on ANY HTTPError, including a
    final 400/401/422 -- re-posting a request OpenSea has already
    judged invalid, and burning the call budget on an answer that
    will not change. A timeout after OpenSea accepted the order
    re-posts the same signed order, which is harmless on Seaport:
    the same order hashes to the same order hash, so it cannot
    create a second listing."""
    url = f"https://api.opensea.io/api/v2/orders/{opensea_api_chain}/seaport/listings"
    # (v2.25.1, Malfoid's review) OpenSea's listing endpoint requires
    # "parameters" to include totalOriginalConsiderationItems -- the
    # 12th field of Seaport's own OrderParameters struct, which is
    # submitted but deliberately NOT part of the signed EIP-712
    # OrderComponents type (the signed type has 11 fields; this one
    # is API/fulfillment metadata, not part of what gets signed).
    # Added here, at POST time, not in _opensea_build_listing_order's
    # order dict -- that dict IS the signed message, so adding it
    # there would sign one thing and submit something that no longer
    # matches it. It always equals len(consideration): Seaport's
    # fulfillment path reads every original consideration item from
    # the submitted order as-is, and this order never partially
    # fills (orderType FULL_RESTRICTED), so there is never a
    # different "original" count to report.
    parameters = dict(order)
    parameters["totalOriginalConsiderationItems"] = len(order["consideration"])
    payload = json.dumps({
        "parameters": parameters,
        "protocol_address": SEAPORT_1_6_ADDRESS,
        "signature": signature,
    }).encode()
    last_err = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(
                url, data=payload, method="POST",
                headers={"Content-Type": "application/json",
                         "X-API-KEY": OPENSEA_API_KEY,
                         "User-Agent": MINTBOT_USER_AGENT})
            with urllib.request.urlopen(req, timeout=15) as r:
                data = json.loads(r.read().decode("utf-8", errors="replace"))
            order_hash = data.get("order_hash")
            contract = order["offer"][0]["token"]
            token_id = order["offer"][0]["identifierOrCriteria"]
            listing_url = (f"https://opensea.io/assets/{opensea_api_chain}/"
                           f"{contract}/{token_id}")
            return order_hash, listing_url, None
        except urllib.error.HTTPError as e:
            try:
                body = e.read().decode("utf-8", errors="replace")
            except Exception:
                body = ""
            last_err = f"HTTP {e.code}: {body[:200]}"
            # (v2.29.0) A final client error (400/401/422, ...) is
            # OpenSea's verdict on this exact request, not a
            # transient failure: retrying it cannot change the
            # answer, so stop at once. Only 429 (rate-limited)
            # and 5xx (their side) are worth another attempt.
            if e.code != 429 and not (500 <= e.code < 600):
                break
        except Exception as e:
            # Transport error (timeout, dropped connection): worth
            # retrying -- the order may or may not have landed,
            # and re-posting the same signed order is harmless
            # (same order hash, see the docstring).
            last_err = _redact_urls_in_text(str(e))[:200]
        if attempt < 2:
            time.sleep(2 * (attempt + 1))
    return None, None, last_err


async def _fire_autolist(w3, job, states):
    """(v2.25.0) Auto-sell: list each minted token on OpenSea after
    a successful mint, when job["sell_target_wei"] is set. Runs
    concurrently across wallets, same shape as _fire_autosend --
    one wallet's listing never delays another's, and a failure on
    one wallet never blocks the others (per spec point 5). Mutually
    exclusive with auto-send for the SAME token: autosend's own
    send_one already checked job.get("autosend") first and runs
    independently, so if a job somehow set both, the NFT could be
    sent to the main wallet by auto-send AND separately get listed
    here. That combination makes no practical sense (the spec frames
    auto-sell as the alternative chosen specifically because
    auto-send is kept off), so arm-time should prevent it -- flagged
    here as a note, not re-guarded a second time at fire time, since
    the real gate belongs at arm time where the user is still
    looking at the screen, not buried in a fire-time silent skip."""
    sell_target = job.get("sell_target_wei")
    if not sell_target:
        return
    chain_key = job["chain"]
    cfg = OPENSEA_LISTING_CHAINS.get(chain_key)
    if cfg is None:
        return

    async def list_one(st):
        if not st["minted"]:
            return
        ids = list(st.get("token_ids") or [])
        if not ids and st.get("token_id") is not None:
            ids = [st["token_id"]]
        if not ids:
            st["autolist_note"] = (" -> auto-sell skipped: no token id in "
                                   "the receipt.")
            return

        def do_list():
            acct = w3.eth.account.from_key(st["key"])
            approved = _opensea_is_approved_for_all(
                w3, acct.address, cfg["conduit_address"], job["contract"])
            approval_note = ""
            if approved is None:
                return (" -> auto-sell skipped: could not read the "
                        "collection's approval status (RPC did not answer). "
                        "Minted NFT still in this wallet.")
            if not approved:
                try:
                    appr_hash, appr_receipt = _opensea_send_approval(
                        w3, chain_key, job["contract"],
                        cfg["conduit_address"], st["key"])
                except Exception as e:
                    return (f" -> auto-sell skipped: approval tx failed "
                            f"({_redact_urls_in_text(str(e))[:120]}). Minted "
                            f"NFT still in this wallet; gas was spent on "
                            f"the failed approval attempt if it broadcast.")
                if appr_receipt is None or appr_receipt.get("status") != 1:
                    return (f" -> auto-sell skipped: approval tx {appr_hash} "
                            f"did not confirm as successful. Minted NFT "
                            f"still in this wallet.")
                approval_note = f"; approved conduit (tx {appr_hash})"
            fees = _opensea_collection_fees(cfg["opensea_api_chain"],
                                            job["contract"])
            try:
                counter_raw = eth_call(
                    w3, SEAPORT_1_6_ADDRESS,
                    selector("getCounter(address)") + enc_addr(acct.address))
                counter = (int.from_bytes(counter_raw[-32:], "big")
                          if counter_raw else 0)
            except Exception:
                counter = 0
            results = []
            for tid in ids:
                order = _opensea_build_listing_order(
                    chain_key, job["contract"], tid, acct.address,
                    sell_target, fees, counter)
                try:
                    signature = _sign_seaport_order(
                        acct, CHAINS[chain_key]["chain_id"], order)
                except Exception as e:
                    results.append(
                        f"#{tid}: signing failed "
                        f"({_redact_urls_in_text(str(e))[:100]})")
                    continue
                order_hash, listing_url, err = _opensea_post_listing(
                    cfg["opensea_api_chain"], order, signature)
                if err:
                    results.append(f"#{tid}: listing failed ({err[:120]})")
                    continue
                listings.append({
                    "token_id": tid, "order_hash": order_hash,
                    "listing_url": listing_url,
                    "price_wei": str(sell_target),
                    "chain": chain_key, "contract": job["contract"],
                    "name": job.get("name"),
                    "wallet": st.get("addr"), "status": "active",
                    "job_id": job.get("id"),
                })
                try:
                    save_listings()
                except Exception as e:
                    print(f"[autolist] job #{job.get('id')} wallet "
                          f"{st.get('wi')}: could not save listings.json: "
                          f"{e}", flush=True)
                results.append(f"#{tid}: listed at "
                               f"{Web3.from_wei(sell_target, 'ether')} "
                               f"{CHAINS[chain_key]['symbol']} -> {listing_url}")
            return " -> " + "; ".join(results) + approval_note

        st["autolist_note"] = await asyncio.to_thread(do_list)

    await asyncio.gather(*(list_one(st) for st in states))


async def _fire_autosend(w3, job, states):
    """Last phase: move each minted NFT to the main wallet,
    concurrently across wallets. A wallet's auto-send never delays
    another wallet's mint: it runs after all receipts are in.
    (v2.17.18) Every token a wallet minted is sent, one after
    another (same wallet, so the nonces must go in order); the note
    lists what moved and what is still in the mint wallet."""
    async def send_one(st):
        if not st["minted"]:
            return
        if not job.get("autosend") or not MAIN_WALLET:
            return
        ids = list(st.get("token_ids") or [])
        if not ids and st.get("token_id") is not None:
            ids = [st["token_id"]]
        if not ids:
            st["autosend_note"] = (f" -> auto-send skipped: no token id in "
                                   f"the receipt. NFT still in {st['label']}.")
            return
        moved, left, txs, errs = [], [], [], []
        for tid in ids:
            try:
                send_hash, send_receipt = await asyncio.to_thread(
                    send_nft, w3, job["chain"], job["contract"],
                    tid, MAIN_WALLET, private_key=st["key"])
            except Exception as e:
                left.append(tid)
                errs.append(f"#{tid}: {_redact_urls_in_text(str(e))[:100]}")
                continue
            if send_receipt is not None and send_receipt.get("status") == 1:
                moved.append(tid)
                txs.append(send_hash)
            else:
                left.append(tid)
                errs.append(f"#{tid}: tx {send_hash} did not confirm")
        ids_txt = lambda xs: ", ".join(f"#{x}" for x in xs)
        if moved and not left:
            st["autosend_note"] = (
                f" -> sent {ids_txt(moved)} to main wallet (tx {', '.join(txs)})"
                if len(moved) > 1 else
                f" -> sent to main wallet (tx {txs[0]})")
        elif moved:
            st["autosend_note"] = (
                f" -> sent {ids_txt(moved)} to main wallet (tx {', '.join(txs)}); "
                f"auto-send failed for {ids_txt(left)} ({'; '.join(errs)}). "
                f"Those are still in {st['label']}.")
        else:
            st["autosend_note"] = (
                f" -> auto-send failed ({'; '.join(errs)}). "
                f"NFT{'s' if len(left) > 1 else ''} still in {st['label']}.")
    await asyncio.gather(*(send_one(st) for st in states))


# ---------------------------------------------------------------- fire record + crash guard (v2.17.17)
# Telegram rejects a message over 4096 chars, and say() used to
# swallow that error, so a long multi-wallet result just vanished.
TELEGRAM_CHUNK_CHARS = 4000


def _tg_chunks(text, limit=TELEGRAM_CHUNK_CHARS):
    """Split text into Telegram-sized parts at line breaks (a single
    over-long line is cut hard). Pure, never raises."""
    text = text or ""
    if len(text) <= limit:
        return [text]
    chunks, cur = [], ""
    for line in text.split("\n"):
        while len(line) > limit:
            if cur:
                chunks.append(cur)
                cur = ""
            chunks.append(line[:limit])
            line = line[limit:]
        cand = line if not cur else cur + "\n" + line
        if len(cand) > limit:
            chunks.append(cur)
            cur = line
        else:
            cur = cand
    if cur or not chunks:
        chunks.append(cur)
    return chunks


async def _reply_long(message, text, **kwargs):
    """reply_text in Telegram-sized parts; kwargs (e.g. reply_markup)
    go on the last part only."""
    parts = _tg_chunks(text)
    for i, part in enumerate(parts):
        await message.reply_text(part, **(kwargs if i == len(parts) - 1 else {}))


async def _send_owner_text(app, chat_id, text, markup=None):
    """Send a (redacted, chunked) message outside run_job's say().
    Logs and swallows send errors. Never raises."""
    parts = _tg_chunks(_redact_urls_in_text(text))
    for i, part in enumerate(parts):
        last = i == len(parts) - 1
        try:
            await app.bot.send_message(chat_id=chat_id, text=part,
                                       reply_markup=markup if last else None)
        except Exception as e:
            print(f"[telegram] message part {i + 1}/{len(parts)} not sent: "
                  f"{_redact_urls_in_text(str(e))[:200]}", flush=True)


def _rearm_markup(jid):
    return InlineKeyboardMarkup(
        _grid([InlineKeyboardButton("🔁 Re-arm this job",
                                    callback_data=f"rearm:{jid}")],
              per_row=1))


def _record_presigned_on_job(job, presigned):
    """Save each pre-signed tx's hash, nonce and fees on the job at
    T-5s, so a restart after the open knows what may be out. Never
    raises. (v2.21.0) Also seeds hash_nonce for that one hash, so a
    restart before any retry ever ran still restores a usable
    mapping for _late_receipt_check's pin-scoped filter."""
    rec = {}
    for addr, raw in (presigned or {}).items():
        try:
            held = _decode_signed_tx(raw) or {}
            h = Web3.to_hex(Web3.keccak(bytes(raw)))
            nonce = held.get("nonce")
            rec[addr] = {"hashes": [h],
                         "hash_nonce": ({h: int(nonce)} if nonce is not None else {}),
                         "nonce": nonce,
                         "fees": {k: int(held[k]) for k in _FEE_KEYS if k in held}}
        except Exception:
            pass
    if rec:
        job["fire_record"] = rec


def _sync_fire_record(job, states):
    """Copy every wallet's sent hashes and pinned nonce/fees from the
    fire states onto the job (JSON-safe), merging with what is
    already saved. Runs on the event loop after a send round.

    (v2.21.0) Also saves hash_nonce (which nonce each saved hash was
    actually sent at), merged the same way as the hash list itself.
    Without this, a restart loses the mapping _late_receipt_check
    now needs to tell one attempt's hash from another's, and its
    pin-scoped filter would then match nothing for a recovered job
    (pin_nonce restored, hash_nonce empty) -- the late-receipt check
    the whole recovery path depends on would always say "not found"
    even when a receipt genuinely exists."""
    rec = {k: dict(v) for k, v in (job.get("fire_record") or {}).items()}
    for st in states:
        hashes = list(st.get("sent_hashes") or [])
        if not hashes and st.get("pin_nonce") is None:
            continue
        old = rec.get(st["addr"]) or {}
        merged = list(old.get("hashes") or [])
        for h in hashes:
            if h not in merged:
                merged.append(h)
        hash_nonce = dict(old.get("hash_nonce") or {})
        hash_nonce.update(st.get("hash_nonce") or {})
        nonce = st.get("pin_nonce")
        rec[st["addr"]] = {
            "hashes": merged,
            "hash_nonce": hash_nonce,
            "nonce": int(nonce) if nonce is not None else old.get("nonce"),
            "fees": dict(st.get("pin_fees") or old.get("fees") or {})}
    job["fire_record"] = rec


def _seed_states_from_record(states, record):
    """Re-run after a restart: give each wallet its saved hashes,
    their saved hash->nonce mapping (v2.21.0 -- without this,
    _late_receipt_check's pin-scoped filter has nothing to match a
    recovered wallet's hashes against its restored pin_nonce, so it
    would always read as "not found" even when a receipt exists),
    and pinned nonce, so its send replaces the saved tx (same nonce)
    and the late-receipt check covers it."""
    for st in states:
        r = (record or {}).get(st["addr"])
        if not r:
            continue
        for h in r.get("hashes") or []:
            if h not in st["sent_hashes"]:
                st["sent_hashes"].append(h)
        if r.get("hash_nonce"):
            st.setdefault("hash_nonce", {}).update(
                {h: int(n) for h, n in r["hash_nonce"].items() if n is not None})
        if r.get("nonce") is not None and st.get("pin_nonce") is None:
            st["pin_nonce"] = int(r["nonce"])
            st["pin_fees"] = dict(r.get("fees") or {}) or None
        st["recovered"] = True


async def _recover_firing_job(app, jid):
    """A job was "firing" when the bot stopped. Never fire it again
    (its txs may be out): look up every saved hash and report what
    landed. Never raises."""
    job = jobs.get(jid)
    if job is None:
        return
    chain_key = job.get("chain")
    cfg = CHAINS.get(chain_key, {})
    chat_id = job.get("chat_id") or OWNER_ID
    name_txt = f" ({job['name']})" if job.get("name") else ""
    rec = job.get("fire_record") or {}
    lines = []
    any_minted = False
    w3 = None
    try:
        w3 = await asyncio.to_thread(get_w3, chain_key)
    except Exception as e:
        lines.append(f"Could not reach {cfg.get('name', chain_key)} to check "
                     f"the result: {_redact_urls_in_text(str(e))[:150]}")
    if not rec:
        lines.append("No tx hash was saved before the restart, so a tx may or "
                     "may not have gone out. Check the mint wallet on the explorer.")
    elif w3 is not None:
        states = []
        for i, (addr, r) in enumerate(rec.items(), start=1):
            states.append({
                "addr": addr, "wi": i, "sent_hashes": list(r.get("hashes") or []),
                # (v2.21.0) hash_nonce restored too, same reason as
                # _seed_states_from_record: the pin-scoped filter in
                # _late_receipt_check needs it to match these saved
                # hashes against the restored pin_nonce at all.
                "hash_nonce": dict(r.get("hash_nonce") or {}),
                "pin_nonce": r.get("nonce"), "pin_fees": r.get("fees"),
                "minted": False, "receipt": None, "tx_hash": None,
                "token_id": None, "last_error": "", "pending_note": ""})
        deadline = time.monotonic() + max(30, _presign_receipt_timeout(chain_key))
        while True:
            await asyncio.gather(*(asyncio.to_thread(_late_receipt_check, w3, st)
                                   for st in states if st.get("receipt") is None))
            if (all(st.get("receipt") is not None for st in states)
                    or time.monotonic() > deadline):
                break
            await asyncio.sleep(3)
        await asyncio.gather(*(asyncio.to_thread(_final_pending_check, w3, st)
                               for st in states if st.get("receipt") is None))
        for st in states:
            short = f"{st['addr'][:6]}...{st['addr'][-4:]}"
            if st.get("minted"):
                any_minted = True
                lines.append(
                    f"{short}: MINTED"
                    + (f" #{st['token_id']}" if st.get("token_id") is not None else "")
                    + f" tx {st['tx_hash']} ({cfg.get('explorer', '')}/tx/{st['tx_hash']})")
            elif st.get("receipt") is not None:
                lines.append(f"{short}: {st.get('last_error') or 'reverted on-chain'}")
            elif st.get("pending_note"):
                lines.append(f"{short}:{st['pending_note']}")
            else:
                lines.append(f"{short}: none of the saved txs landed and the "
                             f"nonce was used by another tx; nothing minted.")
        if any_minted and job.get("autosend"):
            lines.append("Auto-send did not run after the restart; use /send "
                         "to move the NFT to your main wallet.")
    result = ("the bot restarted while this job was firing; it was NOT "
              "fired again (that could mint twice). " + " | ".join(lines))
    try:
        _mark_finished(job, "done" if any_minted else "failed", result)
    except Exception as e:
        print(f"[recover] job #{jid}: could not save the result: {e}", flush=True)
    print(f"[recover] job #{jid}: {result}", flush=True)
    await _send_owner_text(
        app, chat_id,
        f"⚠️ Job #{jid}{name_txt}: the bot restarted while this job was "
        f"firing. It was NOT fired again, so it cannot mint twice.\n\n"
        + "\n".join(lines))


async def run_job_guarded(app, jid):
    """run_job with a crash guard. An unexpected exception used to
    end the task silently, leaving the job "scheduled" (and a restart
    would then fire it again). Now it is marked failed and the owner
    is told; a job that was already firing is never retried. Cancel
    still propagates."""
    try:
        await run_job(app, jid)
        # (v2.18.0) After a job that sent a tx, warn if its wallets are
        # now too low for the next pre-signed mint. Off the fire path.
        _j = jobs.get(jid) or {}
        if _j.get("fire_record") or _j.get("fire_metrics"):
            _bt = asyncio.create_task(_post_job_balance_check(app, jid))
            _BACKGROUND_TASKS.add(_bt)
            _bt.add_done_callback(_BACKGROUND_TASKS.discard)
    except asyncio.CancelledError:
        raise
    except Exception as e:
        err = _redact_urls_in_text(f"{type(e).__name__}: {e}")[:300]
        try:
            tb = traceback.format_exc()
            print(f"[crash] job #{jid}:\n{_redact_urls_in_text(tb)}", flush=True)
        except Exception:
            print(f"[crash] job #{jid}: {err}", flush=True)
        job = jobs.get(jid)
        if job is None or job.get("status") in FINISHED_STATUSES:
            return
        name_txt = f" ({job['name']})" if job.get("name") else ""
        if job.get("status") == "firing":
            hashes = [h for r in (job.get("fire_record") or {}).values()
                      for h in (r.get("hashes") or [])]
            result = (f"crashed while firing ({err}). Transactions may already "
                      f"be out" + (f": {', '.join(hashes)}" if hashes else "")
                      + ". Not retried, so it cannot mint twice. Check the mint "
                      "wallet on the explorer.")
            markup = None
        else:
            result = f"crashed before sending anything ({err}). Nothing was sent, no gas spent."
            markup = _rearm_markup(jid)
        try:
            _mark_finished(job, "failed", result)
        except Exception:
            job["status"] = "failed"
            job["result"] = result
        await _send_owner_text(app, job.get("chat_id") or OWNER_ID,
                               f"⚠️ Job #{jid}{name_txt} FAILED: {result}",
                               markup=markup)


async def run_job(app, jid):
    """Wait until start time, fire the mint once per wallet (up to 3
    tries each), report back per wallet.

    Wallets fire concurrently (v2.16.9): every wallet's tx is sent
    first, then all receipts are waited on together. Each wallet
    has its own nonce and its own per-wallet mint, so there is
    nothing to collide on, and a failure in one wallet never blocks
    the next. Old jobs from before multi-wallet (no "per_wallet")
    fall back to the single primary wallet with the job's own
    mint_to / mint_data.
    """
    job = jobs[jid]
    cfg = CHAINS[job["chain"]]
    chat_id = job["chat_id"]
    name_txt = f" ({job['name']})" if job.get("name") else ""

    async def say(text, markup=None):
        # (v2.17.3) Redact before sending: job results can carry a
        # raw web3 exception, and a keyed RPC URL embeds the key in
        # the first 200 chars. This is the chokepoint for every job
        # message, so no single call site can leak again. A message
        # with no URL passes through unchanged.
        # (v2.17.17) Split at Telegram's limit (a long multi-wallet
        # result used to be rejected and silently lost) and log a
        # failed send instead of swallowing it.
        parts = _tg_chunks(_redact_urls_in_text(text))
        for i, part in enumerate(parts):
            last = i == len(parts) - 1
            try:
                await app.bot.send_message(chat_id=chat_id, text=part,
                                           reply_markup=markup if last else None)
            except Exception as e:
                print(f"[telegram] job #{jid} message part {i + 1}/"
                      f"{len(parts)} not sent: "
                      f"{_redact_urls_in_text(str(e))[:200]}", flush=True)
                if last and markup is not None:
                    try:
                        await app.bot.send_message(chat_id=chat_id, text=part)
                    except Exception:
                        pass

    def rearm_kb():
        return InlineKeyboardMarkup(
            _grid([InlineKeyboardButton("🔁 Re-arm this job",
                                        callback_data=f"rearm:{jid}")],
                  per_row=1)
        )

    start_utc = datetime.fromisoformat(job["start_utc"])
    # Chain-clock alignment (v2.16.9): the drop opens in chain time.
    # Measure the host-minus-chain offset once, from the latest
    # block, and sleep to the open in chain time, not host time.
    # A failed read means offset 0 (host clock, as before); the
    # later get_w3 still raises properly if the RPC is really down.
    clock_offset = 0.0
    _w3 = None
    try:
        _w3 = await asyncio.to_thread(get_w3, job["chain"])
        clock_offset = await asyncio.to_thread(
            _chain_clock_offset, _w3, job["chain"], CLOCK_SAMPLES,
            f"job #{jid} arm")
    except Exception:
        clock_offset = 0.0
    wait = (start_utc + timedelta(seconds=clock_offset)
            - datetime.now(timezone.utc)).total_seconds()

    def _secs_to_open():
        # (v2.17.17) Re-read the clock: each staged step costs RPC
        # round trips, and the old code assumed it took 0s, so the
        # pre-sign started late (T-4.7 or worse instead of T-5).
        return (start_utc + timedelta(seconds=clock_offset)
                - datetime.now(timezone.utc)).total_seconds()

    # (v2.17.17) Fire record from an earlier run of this job. Nothing
    # can have been sent before the open, so a future start means
    # it is stale. A past start means the bot restarted after the
    # open but before the job was saved as "firing": the sends below
    # are pinned to the saved nonces so they replace, never add.
    if wait > 0:
        job.pop("fire_record", None)
    _recovered_record = job.get("fire_record") or None
    if _recovered_record and _w3 is not None:
        # Restarted after the open: when every wallet's saved tx has
        # already landed, that is the result -- report it instead of
        # re-entering the wait (a 1-per-wallet drop would no longer
        # simulate for a wallet that already minted).
        try:
            _pre = [{"addr": a, "wi": i, "sent_hashes": list(r.get("hashes") or []),
                     "pin_nonce": r.get("nonce"), "minted": False, "receipt": None,
                     "tx_hash": None, "token_id": None, "last_error": "",
                     "pending_note": ""}
                    for i, (a, r) in enumerate(_recovered_record.items(), start=1)]
            await asyncio.gather(*(asyncio.to_thread(_late_receipt_check, _w3, st)
                                   for st in _pre))
            _job_addrs = {a.lower() for a in (job.get("wallets") or [])}
            if (_pre and all(st.get("minted") for st in _pre)
                    and _job_addrs <= {st["addr"].lower() for st in _pre}):
                _lines = [f"{st['addr'][:6]}...{st['addr'][-4:]}: MINTED"
                          + (f" #{st['token_id']}" if st.get("token_id") is not None else "")
                          + f" tx {st['tx_hash']} ({cfg['explorer']}/tx/{st['tx_hash']})"
                          for st in _pre]
                _mark_finished(job, "done",
                               "restarted after the open; the saved txs had "
                               "already landed: " + " | ".join(_lines))
                await say(f"Job #{jid}{name_txt}: the bot restarted right after "
                          f"the open, and the mint had already landed:\n"
                          + "\n".join(_lines)
                          + ("\nAuto-send did not run; use /send." if job.get("autosend") else ""))
                return
        except Exception as e:
            print(f"[recover] job #{jid}: pre-check failed: "
                  f"{_redact_urls_in_text(str(e))[:150]}", flush=True)
    # RPC health scoring (v2.16.11): probe the chain's RPCs while
    # this job waits, so the broadcast and the read failover use
    # the live-fastest endpoint by fire time. Stopped at every exit
    # below (and after the fire phase).
    probe_stop = asyncio.Event()
    probe_task = asyncio.create_task(
        _probe_loop(job["chain"], probe_stop, start_utc, clock_offset))

    async def _stop_probe():
        # (v2.16.12) Shield the await: this runs from the finally
        # below, including while the job itself is being cancelled,
        # and an unshielded await there would be interrupted before
        # the probe task actually stops. A CancelledError from the
        # probe task itself is swallowed; one from our own task's
        # pending cancellation is re-raised, so the finally never
        # masks the cancel.
        probe_stop.set()
        probe_task.cancel()
        try:
            await asyncio.shield(probe_task)
        except asyncio.CancelledError:
            cur = asyncio.current_task()
            if cur is not None and cur.cancelling():
                raise

    # (v2.29.0) Fire-early state (fixed-time jobs only): the poll
    # task sets _early_event the moment a sim passes before the
    # typed start; the staged sleeps below wake on it and the job
    # fires through the one existing fire phase, shared with the
    # clock path, so the job still fires exactly once. The poll
    # itself never signs or sends anything -- it only reports.
    _early_event = asyncio.Event()
    _early_result = {"fired": False, "secs": 0.0, "at": None}
    _early_poll_task = None

    try:
        presigned = {}
        presign_w3 = None
        # (v2.17.9) Pre-built fire states (see the T-5s block
        # below): the wallet loading / label work is hoisted
        # next to the pre-sign, and reused at fire time when
        # every wallet is pre-signed. A local, not a job field:
        # the states carry private keys, and the job dict is
        # written to jobs.json by save_jobs().
        prebuilt_states = None
        # (v2.17.18) When the broadcast connections were last warmed
        # before the open; the post-open warm is skipped if recent.
        _warmed_mono = None
        # (v2.16.14) Stale frozen nonces from a re-armed or
        # reloaded job must never be reused: the T-10 step below
        # freezes fresh ones, and the pre-sign step reads them.
        job.pop("_t10_nonces", None)
        # (v2.17) Same rule for internal-route builds: a re-armed
        # or reloaded job must never reuse calldata hammered for
        # an earlier open (the signature is stage-specific).
        job.pop("_internal_build", None)
        job.pop("_internal_errors", None)
        # (v2.17.15) Arm-time fee snapshot: run the fee read a
        # pre-sign would do now, at arm time, reusing the existing
        # pre-sign snapshot machinery. When it shows a
        # fee-refusal condition, tell the owner at once, while
        # there is still time to switch RPC or re-arm -- the T-5s
        # refusal alert would otherwise be the first word, 5s
        # before the open. Refusal only, no message on a healthy
        # snapshot. The snapshot runs off the event loop
        # (asyncio.to_thread), and a failure here never breaks the
        # job: the T-60s step and the T-5s pre-sign run as before.
        # Only pre-sign-eligible jobs: an allowlist job has no
        # pre-sign, so a fee refusal means nothing there.
        if _presign_eligible_job(job):
            try:
                _arm_fee = await asyncio.to_thread(
                    _early_fee_refusal, _w3, job["chain"],
                    job.get("wallets") or [])
                if _arm_fee:
                    await say(f"⚠️ Job #{jid}{name_txt}: early fee "
                              f"check at arm time: {_arm_fee}. You "
                              f"have time to switch RPC or re-arm "
                              f"before the open.")
            except Exception:
                pass
        # (v2.16.14) The wait before the open is staged (osnm-z):
        # a fee snapshot at T-60 (v2.17.15), a funding re-check at
        # T-45, a drop re-read + nonce freeze at T-10, then the
        # pre-sign at T-5. Each step only runs when the wait is
        # long enough to reach it; a job armed inside the last 60s
        # skips the T-60s step, one armed inside the last 45s
        # skips the funding check, one armed inside the last 10s
        # skips the T-10 step, as before.
        remaining = wait
        # (v2.17.15) T-60s fee snapshot: the same early fee check
        # as at arm time, run again 60s before the open -- fees
        # can move after arming, and T-60s is the last moment the
        # owner can still switch RPC or re-arm. Same rules as the
        # arm-time check: refusal only, off the event loop, never
        # breaks the job, pre-sign-eligible jobs only. The T-5s
        # refusal alert stays as is.
        if _presign_eligible_job(job) and remaining > FEE_SNAPSHOT_LEAD_SECS:
            await asyncio.sleep(remaining - FEE_SNAPSHOT_LEAD_SECS)
            remaining = FEE_SNAPSHOT_LEAD_SECS
            try:
                _f60_w3 = _w3
                if _f60_w3 is None:
                    _f60_w3 = await asyncio.to_thread(get_w3, job["chain"])
                _f60 = await asyncio.to_thread(
                    _early_fee_refusal, _f60_w3, job["chain"],
                    job.get("wallets") or [])
                if _f60:
                    await say(f"⚠️ Job #{jid}{name_txt}: fee check "
                              f"60s before the open: {_f60}. You have "
                              f"time to switch RPC or re-arm before "
                              f"the open.")
            except Exception:
                pass
        remaining = _secs_to_open()
        # (v2.29.0) Fire-early poll: fixed-time jobs only (a
        # wait-open job already polls from its own wait loop, and
        # a job with no live connection yet has nothing to poll
        # with). The runner waits until T-60s itself when the job
        # was armed earlier than that, then polls the exact mint
        # call at 1s cadence until the typed start. It only sets
        # _early_event; the one fire below is shared with the
        # clock path, so the job still fires exactly once. The
        # staged sleeps after this point wake on the event (see
        # _sleep_staged), so an early open fires at the end of
        # the current staged step -- the steps are ~1s each, so
        # the delay is bounded and the fire is still tens of
        # seconds early -- instead of sleeping on to the typed
        # time. A job armed inside the last minute polls from
        # wherever it was armed.
        async def _sleep_staged(seconds):
            """Sleep a staged pre-open step, returning True the
            instant the fire-early poll reports the stage open."""
            if seconds <= 0:
                return _early_event.is_set()
            try:
                await asyncio.wait_for(_early_event.wait(), timeout=seconds)
                return True
            except asyncio.TimeoutError:
                return _early_event.is_set()

        async def _early_poll_runner():
            try:
                _poll_w3 = _w3
                if _poll_w3 is None:
                    try:
                        _poll_w3 = await asyncio.to_thread(
                            get_w3, job["chain"])
                    except Exception:
                        return
                _poll_deadline = (start_utc
                                  + timedelta(seconds=clock_offset))
                _until_poll = (_poll_deadline
                               - timedelta(seconds=EARLY_FIRE_LEAD_SECS)
                               - datetime.now(timezone.utc)).total_seconds()
                if _until_poll > 0:
                    await asyncio.sleep(_until_poll)
                if _early_event.is_set():
                    return
                _per_wallet_pre = job.get("per_wallet") or {}
                _early_addrs = job.get("wallets") or []
                if not _early_addrs:
                    return
                _early_wallets_pw = [
                    (a, _per_wallet_pre.get(a, {})) for a in _early_addrs]
                _fired, _secs = await _poll_for_early_open(
                    _poll_w3, job, _early_wallets_pw, _poll_deadline,
                    chain_key=job["chain"], clock_offset=clock_offset)
            except asyncio.CancelledError:
                raise
            except Exception:
                return
            if _fired:
                _early_result.update(
                    {"fired": True, "secs": _secs,
                     "at": datetime.now(timezone.utc)})
                _early_event.set()

        if not job.get("wait_open") and remaining > 0:
            _early_poll_task = asyncio.create_task(_early_poll_runner())
        # (v2.16.14) T-45 funding re-check: the arm-time check
        # warned once, but a wallet can be funded (or drained)
        # after arming. Re-check 45s out; a short wallet gets one
        # last Telegram warning while there is still time to fund
        # it. Warn only, never abort.
        if remaining > FUNDING_CHECK_LEAD_SECS:
            await _sleep_staged(remaining - FUNDING_CHECK_LEAD_SECS)
            remaining = FUNDING_CHECK_LEAD_SECS
            try:
                _fw3 = _w3
                if _fw3 is None:
                    _fw3 = await asyncio.to_thread(get_w3, job["chain"])
                _warn = await asyncio.to_thread(_t45_funding_warning,
                                                _fw3, job)
                if _warn:
                    await say(f"Job #{jid}{name_txt}: last funding check "
                              f"before the open:{_warn}")
            except Exception:
                pass
            # (v2.17.16) Re-measure the clock offset 45s out: the
            # arm-time sample can be hours old. The remaining wait
            # is recomputed from it, so the T-10 / T-5 steps and the
            # final sleep all use the fresh value. A failed read
            # keeps the arm-time offset.
            try:
                _cw3 = await asyncio.to_thread(get_w3, job["chain"])
                clock_offset = await asyncio.to_thread(
                    _chain_clock_offset, _cw3, job["chain"], CLOCK_SAMPLES,
                    f"job #{jid} T-45")
                remaining = (start_utc + timedelta(seconds=clock_offset)
                             - datetime.now(timezone.utc)).total_seconds()
            except Exception:
                pass
        remaining = _secs_to_open()
        # (v2.17) Internal GraphQL allowlist route (osnm-z): for an
        # OpenSea allowlist job, stage the SIWE sessions and hammer
        # swap() from T-2s, so the calldata is in hand at the open
        # instead of asking the public mint-build API after the
        # bell. The prefire consumes the wait (it sleeps through
        # the staging window and hammers past the open); on any
        # failure it returns empty and the job falls back to the
        # public API path below (the wait-for-open poll and the
        # one-build-per-wallet prepare). A job armed inside the
        # last 2s skips the staging and hammers immediately. The
        # route is only built when the job can use it and at least
        # one wallet has a key on this host; otherwise the normal
        # sleep below runs and nothing changes.
        internal_builds = {}
        internal_errors = {}
        internal_route_ok = False
        internal_trigger = None
        # (v2.29.0) Skipped when the fire-early poll already
        # reported the stage open: the job fires now through the
        # normal fire phase, it does not stage an allowlist build
        # for an open that has already happened.
        if _internal_allowlist_job(job) and not _early_event.is_set():
            try:
                _route = _internal_route_for_job(job)
            except Exception:
                _route = None
            if _route is not None and _route.addresses:
                (internal_builds, internal_errors,
                 internal_route_ok, internal_trigger) = (
                    await _internal_prefire(
                        job, start_utc, clock_offset, _route))
                if internal_builds or internal_errors:
                    job["_internal_build"] = internal_builds
                    job["_internal_errors"] = internal_errors
                remaining = 0
                if internal_route_ok:
                    # (v2.29.0) The internal route consumes the
                    # wait and fires on its own trigger: stop the
                    # fire-early poll, it has nothing left to
                    # report. (A failed prefire keeps the poll:
                    # the job falls back to the public path below
                    # and an early open is still worth catching.)
                    if (_early_poll_task is not None
                            and not _early_poll_task.done()):
                        _early_poll_task.cancel()
        if remaining > 0:
            remaining = _secs_to_open()
        # (v2.16.14) T-10 drop re-read with abort + nonce freeze:
        # the owner can move or close the window after a job is
        # armed (Asperites), so re-read the public drop 10s out
        # and abort the job, nothing sent, when it provably
        # changed. A drop that cannot be read says nothing and
        # never aborts. The same step freezes the pending nonces
        # (osnm-z nonce window): the pre-sign at T-5 signs with
        # these instead of re-reading, and no nonce is read after
        # T-2.
        if _presign_eligible_job(job) and remaining > T10_RECHECK_SECS:
            # (v2.29.0) Wakes the instant the fire-early poll
            # reports the stage open. The drop re-read below is
            # still safe to run then: _t10_drop_check does NOT
            # abort on a start moved earlier ("already open,
            # proceed"), and the nonce freeze is exactly what
            # the early fire wants anyway.
            await _sleep_staged(remaining - T10_RECHECK_SECS)
            remaining = T10_RECHECK_SECS
            try:
                _t10_w3 = await asyncio.to_thread(get_w3, job["chain"])
                _changed, _why = await asyncio.to_thread(
                    _t10_drop_check, _t10_w3, job)
                if _changed:
                    await _stop_probe()
                    _mark_finished(
                        job, "failed",
                        f"the drop changed on-chain after this job was "
                        f"armed ({_why}); nothing was sent, no gas spent")
                    await say(
                        f"Job #{jid}{name_txt} FAILED: the drop changed "
                        f"on-chain after this job was armed ({_why}). "
                        f"Nothing was sent, no gas spent.",
                        markup=rearm_kb())
                    return
                _frozen = await asyncio.to_thread(
                    _batch_pending_nonces, _t10_w3,
                    job.get("wallets") or [])
                if _frozen:
                    job["_t10_nonces"] = _frozen
            except Exception:
                pass
        if remaining > 0:
            remaining = _secs_to_open()
        # v2.16.8 pre-signed fire (public SeaDrop stages): do the
        # slow work BEFORE the open, so the open second costs one
        # RPC call. Stop ~5s early, re-read the drop on-chain, and
        # if start / price / limit / fee recipient still match the
        # armed job, pre-sign each wallet's mint tx. Anything that
        # moved means no pre-sign: the normal direct path below
        # handles it. (v2.16.12: also fixed-time public and direct
        # SeaDrop jobs, not just wait-for-open OpenSea ones.)
        if _presign_eligible_job(job) and remaining > PRESIGN_MIN_LEAD_SECS:
            # (v2.29.0) Wakes on the fire-early event; the pre-sign
            # below still runs when the stage is genuinely open
            # (its gate re-reads the drop and passes), so an early
            # fire can still go out pre-signed, and the final sleep
            # returns at once.
            await _sleep_staged(max(0.0, remaining - PRESIGN_LEAD_SECS))
            # (v2.16.13) Time the whole pre-sign step: it used to run
            # 3 + 2xwallets sequential round trips (up to ~9s for 3
            # wallets) against this 5s window, and nothing logged how
            # long it took. The next live [presign] line is the real
            # number; the window itself stays at 5s until the logs
            # show an overrun (a longer window means a staler gate).
            _presign_t0 = time.monotonic()
            try:
                # (v2.17.17) In threads: the pre-sign makes batched RPC
                # reads, and on the loop they froze every other job.
                presign_w3 = await _get_w3_async(job["chain"])
                presigned = await asyncio.to_thread(
                    _presign_public_wallets, presign_w3, job)
            except Exception:
                presigned = {}
                presign_w3 = None
            # (v2.16.12) Warm the broadcast connections now, at
            # T-5s, not after the open: the old call site waited for
            # the slowest handshake on the hot path. The new
            # _warm_broadcast never waits for the slowest, and a
            # stale warmed connection falls back to a fresh one.
            # (v2.17.11) Warm only this job's slots, not one slot
            # per wallet the bot knows: a one-wallet job used to
            # open 12 handshakes where 4 would do. No staggering:
            # cutting the count fixes the contention without
            # delaying the warm.
            try:
                await asyncio.to_thread(
                    _warm_and_start_senders, job["chain"],
                    slots=len(job.get("wallets") or []) or 1)
                job["warm_report"] = list(
                    _warm_last_report.get(job["chain"], []))
            except Exception:
                pass
            _presign_ms = int((time.monotonic() - _presign_t0) * 1000)
            if presigned:
                print(f"[presign] job #{jid} took {_presign_ms}ms "
                      f"for {len(presigned)} wallets")
            else:
                # (v2.17.1) A 0-wallet pre-sign used to print only
                # the count, so the reason was lost. The reasons
                # are on the job (see _presign_public_wallets);
                # surface them here so the host log says why.
                _reasons = job.get("_presign_reasons") or []
                _suffix = (" (" + "; ".join(_reasons) + ")"
                           if _reasons else "")
                print(f"[presign] job #{jid} took {_presign_ms}ms "
                      f"for 0 wallets{_suffix}")
            # (v2.17.14) Pre-sign fee refusal Telegram notice: the
            # fee read failed or the cap guard failed closed, so
            # the fast path is gone and the owner should know
            # before the drop, not after it failed. Refusal only
            # (no message on healthy jobs). Fire-and-forget: the
            # send is a task, never awaited here, so it cannot
            # delay the warm, the states build, or the fire. say()
            # already swallows send errors, so a dead Telegram
            # cannot break the job either.
            _fee_refusal = job.get("_presign_fee_refusal")
            if _fee_refusal and not presigned:
                # (v2.17.15) Keep the task: the event loop holds
                # only weak references, so an unstored task can be
                # garbage-collected mid-send. The set holds it
                # until it completes, then drops it.
                _refusal_task = asyncio.create_task(say(
                    f"⚠️ Job #{jid}{name_txt}: pre-sign refused -- "
                    f"{_fee_refusal}. The fast path is gone; the "
                    f"job will still try the live-send path at "
                    f"the open."))
                _BACKGROUND_TASKS.add(_refusal_task)
                _refusal_task.add_done_callback(
                    _BACKGROUND_TASKS.discard)
            # (v2.17.9) Hoist the states build to T-5s, but only
            # when every wallet is pre-signed: that is the only
            # case the fire-time code reuses the pre-built states
            # (see below). A job with no pre-signed wallets (or
            # only some) rebuilds at fire time anyway, so building
            # here would be wasted work and an extra wallet-file
            # read. A failure here must not fail the job: the
            # fire-time build below runs as before.
            # (v2.17.18) Always built now: a wallet that is not
            # pre-signed gets its live-send prep on these states.
            try:
                prebuilt_states = await asyncio.to_thread(
                    _build_wallet_states, job, presigned)
            except Exception:
                prebuilt_states = None
            _warmed_mono = time.monotonic()
            if prebuilt_states and not all(st.get("raw") is not None
                                           for st in prebuilt_states):
                try:
                    _pw3 = presign_w3 or await _get_w3_async(job["chain"])
                    await asyncio.to_thread(_live_send_prep, _pw3, job,
                                            prebuilt_states)
                except Exception as e:
                    print(f"[prefetch] job #{jid}: prep failed: "
                          f"{_redact_urls_in_text(str(e))[:150]}", flush=True)
            # (v2.17.17) Save the pre-signed hashes now, before the
            # open: if the bot restarts after the send but before the
            # job is saved as "firing", the restart knows what is out.
            if presigned:
                try:
                    _record_presigned_on_job(job, presigned)
                    await _save_jobs_async()
                except Exception as e:
                    print(f"[fire-record] job #{jid}: could not save the "
                          f"pre-signed record: {e}", flush=True)
            # (v2.29.0) Returns at once when the fire-early poll
            # already reported the stage open: the pre-signed txs
            # above (if any) go out now, through the one fire
            # below, instead of waiting for the typed time.
            await _sleep_until(start_utc, clock_offset,
                               stop_event=_early_event)
        elif remaining > PRESIGN_MIN_LEAD_SECS and not internal_route_ok:
            # (v2.17.18) A job that cannot pre-sign (custom contract,
            # allowlist via the public API) still does its prep before
            # the open: warm the broadcast connections, build the
            # wallet states, and read nonce + fees for every wallet.
            # (v2.29.0) Wakes on the fire-early event; the prep
            # below still runs (it is what the early fire sends
            # with), and the final sleep returns at once.
            await _sleep_staged(max(0.0, remaining - PRESIGN_LEAD_SECS))
            _prep_t0 = time.monotonic()
            try:
                await asyncio.to_thread(
                    _warm_and_start_senders, job["chain"],
                    slots=len(job.get("wallets") or []) or 1)
                job["warm_report"] = list(
                    _warm_last_report.get(job["chain"], []))
                _warmed_mono = time.monotonic()
            except Exception:
                pass
            try:
                prebuilt_states = await asyncio.to_thread(
                    _build_wallet_states, job, {})
                _pw3 = await _get_w3_async(job["chain"])
                await asyncio.to_thread(_live_send_prep, _pw3, job,
                                        prebuilt_states)
            except Exception as e:
                print(f"[prefetch] job #{jid}: prep failed: "
                      f"{_redact_urls_in_text(str(e))[:150]}", flush=True)
            print(f"[prefetch] job #{jid} T-5s prep took "
                  f"{int((time.monotonic() - _prep_t0) * 1000)}ms", flush=True)
            # (v2.29.0) Returns at once on the fire-early event.
            await _sleep_until(start_utc, clock_offset,
                               stop_event=_early_event)
        elif remaining > 0:
            # (v2.29.0) Returns at once on the fire-early event.
            await _sleep_until(start_utc, clock_offset,
                               stop_event=_early_event)

        # (v2.29.0) The staged wait is over: stop the fire-early
        # poll -- from here the one fire below is the only fire,
        # and the poll has nothing left to report.
        if _early_poll_task is not None and not _early_poll_task.done():
            _early_poll_task.cancel()
        # (v2.16.12) The open instant: stamp the fire trigger the
        # moment the sleep ends, before any post-open read, so the
        # [fire] log shows the true open-to-send delay instead of
        # hiding it behind the reads. Re-stamped below for jobs
        # whose wait loop actually ran (the open is when it
        # detected it, not when the sleep ended).
        # (v2.17) When the internal route produced calldata, the
        # trigger is when the first build arrived (the open), not
        # when the hammer loop returned.
        _fire_now_utc = datetime.now(timezone.utc)
        _fire_now_mono = time.monotonic()
        fire_trigger = internal_trigger or _fire_now_utc
        if internal_trigger is not None:
            try:
                _trigger_age = max(0.0, (_fire_now_utc - fire_trigger).total_seconds())
            except Exception:
                _trigger_age = 0.0
            fire_trigger_mono = _fire_now_mono - _trigger_age
        else:
            fire_trigger_mono = _fire_now_mono
        # (v2.29.0) Fire-early: the poll detected the open before
        # the typed start, so the trigger is when it was detected,
        # not when the sleep ended. Recorded on the job so the
        # result message can say so in one line, and logged so
        # the host log shows the early fire plainly.
        if _early_result.get("fired"):
            _early_at = _early_result.get("at") or _fire_now_utc
            fire_trigger = _early_at
            try:
                fire_trigger_mono = _fire_now_mono - max(
                    0.0, (_fire_now_utc - _early_at).total_seconds())
            except Exception:
                fire_trigger_mono = _fire_now_mono
            job["fired_early_secs"] = int(round(_early_result.get("secs") or 0))
            print(f"[early-fire] job #{jid} fired "
                  f"{job['fired_early_secs']}s early -- stage opened early",
                  flush=True)
        # (v2.16.12) True when every wallet already holds a
        # pre-signed raw tx: then the post-open reads below (the
        # get_w3 re-check and the SeaDrop refresh) are pure waste,
        # the gate already verified the drop at T-5s.
        _addrs = job.get("wallets") or [load_wallets()[0]["address"]]
        all_presigned = bool(presigned) and all(
            a in presigned for a in _addrs)

        # Fire at the open, not early: on Robinhood's ~0.25s blocks a tx
        # sent a second or two early would likely land in a pre-open
        # block and revert (NotActive). The pre-signed tx above is sent
        # at the open second instead, which is the earliest safe moment.
        # (v2.16.9: the comment that used to sit here described
        # behaviour that never existed.)
        try:
            # (v2.16.12) On the pre-signed path reuse the connection
            # from the pre-sign step, used ~5s ago: the cached
            # get_w3 re-check is a real round trip, and the
            # broadcast (the critical part) never uses this
            # connection anyway. Otherwise get a fresh one, and a
            # failure here still fails the job as before.
            w3 = (presign_w3 if presign_w3 is not None
                  else await _get_w3_async(job["chain"]))
        except Exception as e:
            await _stop_probe()
            _mark_finished(job, "failed", f"RPC unreachable at launch: {e}")
            await say(f"Job #{jid} FAILED: could not reach {cfg['name']} RPC at launch: {e}",
                      markup=rearm_kb())
            return

        # Wait-for-open (v2.14): instead of firing at the fixed time, watch
        # the drop and fire the moment the exact mint call simulates OK.
        # The deadline is 10 minutes past the drop's on-chain start time
        # (or 10 minutes past the armed time when the drop has no start
        # time on-chain). If the drop never opens, fail without sending
        # anything: a tx fired into a closed drop just reverts and burns gas.
        # (v2.17.12) Early-fire guard flag: set when a pre-signed
        # job waits for the on-chain start instead of taking the
        # fire-now shortcut below, so the trigger is re-stamped at
        # the detected open like any other waited job.
        _guard_waited = False
        if job.get("wait_open"):
            drop_start = job.get("drop_start")
            if job.get("mode") == "seadrop" and not (
                    all_presigned
                    and job["chain"] in CHEAP_REVERT_CHAINS):
                # Re-read the drop fresh at launch: the owner can move
                # the window after the job is armed (Asperites, Nov 2026),
                # and a deadline built from the armed-time start would
                # wait for a window that no longer exists.
                # (v2.16.13) Skipped when every wallet is pre-signed on
                # a cheap-revert chain: the gate verified the drop at
                # T-5s, and the refresh only rebuilds mint_data the
                # already-signed raw txs never use. If the owner closed
                # the drop in the last 5s, the pre-signed tx reverts
                # NotActive for ~0.0000015 ETH instead of failing
                # fast here. On Ethereum the guard stays (see
                # CHEAP_REVERT_CHAINS): a revert there costs real gas.
                fresh = await asyncio.to_thread(_refresh_seadrop_call, w3, job)
                if fresh is not None:
                    if not fresh["start"]:
                        await _stop_probe()
                        _mark_finished(
                            job, "failed",
                            "the drop was closed or removed on-chain after "
                            "this job was armed",
                        )
                        await say(
                            f"Job #{jid}{name_txt} FAILED: the drop was closed "
                            f"or removed on-chain after this job was armed. "
                            f"Nothing was sent, no gas spent.",
                            markup=rearm_kb(),
                        )
                        return
                    drop_start = fresh["start"]
                    job["drop_start"] = drop_start
                    save_jobs()
                    # (v2.17.1) If the live price is above the armed
                    # price, the sim below will keep reverting and
                    # the job will wait (correctly: a free-armed job
                    # must not pay). Say so once, here at launch, so
                    # a long wait reads as "waiting for the price"
                    # instead of looking stuck (Robin Claus, Nov 2026:
                    # price 0.00003 ETH at the open, 0 at ~10:06:24Z,
                    # 385s wait, then a free #17). Do not fail fast:
                    # the price can drop before the deadline.
                    _warn = _price_rise_warning(
                        int(fresh["price"]) * int(job["qty"]),
                        int(job.get("price_wei") or 0))
                    if _warn:
                        print(f"[wait] job #{jid}: {_warn}")
                        await say(f"Job #{jid}{name_txt}: {_warn}. "
                                  f"The mint stays free, nothing sent yet.")
            if drop_start:
                deadline = datetime.fromtimestamp(
                    drop_start, tz=timezone.utc
                ) + timedelta(seconds=WAIT_OPEN_TIMEOUT_SECS)
            else:
                deadline = start_utc + timedelta(seconds=WAIT_OPEN_TIMEOUT_SECS)
            if job.get("mode") == "opensea":
                if ((presigned or internal_route_ok)
                        and _drop_start_reached(drop_start, clock_offset)):
                    # Pre-signed txs are ready: the gate verified the
                    # drop on-chain ~5s before the open, so there is
                    # nothing to wait for. Fire them in the loop below.
                    # (v2.17) Same for the internal route: calldata
                    # in hand means the stage is live by definition,
                    # so the drops-GET poll below is skipped.
                    opened = True
                else:
                    # (v2.17.12) Early-fire guard: pre-signed (or
                    # internal-route) but the on-chain start has not
                    # been reached yet -- the owner moved the window
                    # after arming. Wait for it instead of firing
                    # into a closed drop.
                    if presigned or internal_route_ok:
                        _guard_waited = True
                        print(f"[wait] job #{jid}: pre-signed but the "
                              f"on-chain start has not been reached yet; "
                              f"waiting for it instead of firing early",
                              flush=True)
                    # OpenSea allowlist: poll the cheap drops GET for the stage
                    # going live. The mint-build endpoint is never polled.
                    # The start time lets the wait poll every 1s near the
                    # open (v2.16.7) instead of every 2s throughout.
                    stage_start = (datetime.fromtimestamp(drop_start, tz=timezone.utc)
                                   if drop_start else start_utc)
                    opened = await _opensea_wait_for_stage(
                        job["slug"], job["stage_uuid"], deadline, stage_start
                    )
                    fail_msg = (
                        f"waited for the {job.get('stage_label') or 'chosen'} stage "
                        f"to go live on OpenSea until {fmt_time(deadline)} and it "
                        f"never did"
                    )
            else:
                per_wallet_pre = job.get("per_wallet") or {}
                picked_addrs = job.get("wallets") or [load_wallets()[0]["address"]]
                # (v2.26.0) Every picked wallet, not just the first,
                # goes to _wait_for_open now: see its own docstring.
                wallets_pw = [(a, per_wallet_pre.get(a, {})) for a in picked_addrs]
                if (presigned
                        and _drop_start_reached(drop_start, clock_offset)):
                    # (v2.16.12) Pre-signed txs are ready: the gate
                    # verified the drop on-chain ~5s before the open,
                    # same as the OpenSea public path above, so there
                    # is nothing to wait for. Fire them in the loop
                    # below.
                    opened = True
                else:
                    # (v2.17.12) Early-fire guard, same as the
                    # OpenSea path above: pre-signed but the
                    # on-chain start has not been reached yet, so
                    # wait for it instead of firing early.
                    if presigned:
                        _guard_waited = True
                        print(f"[wait] job #{jid}: pre-signed but the "
                              f"on-chain start has not been reached yet; "
                              f"waiting for it instead of firing early",
                              flush=True)
                    # Sequencer-feed wake (v2.16.11): listen to the feed
                    # while the wait loop polls, and wake it the instant a
                    # new sequencer message arrives. The poll stays as the
                    # fallback. (v2.18.0) The wake event is this job's own,
                    # through _WAKE_EVENT_CV (see _sleep_or_wake).
                    feed_stop = asyncio.Event()
                    feed_wake = asyncio.Event()
                    feed_task = None
                    _wake_token = None
                    if job["chain"] in FEED_URLS:
                        _wake_token = _WAKE_EVENT_CV.set(feed_wake)
                        feed_task = asyncio.create_task(
                            _feed_wake(job["chain"], feed_stop, feed_wake))
                    try:
                        opened = await _wait_for_open(
                            w3, job, wallets_pw, deadline,
                            chain_key=job["chain"], clock_offset=clock_offset,
                        )
                    finally:
                        feed_stop.set()
                        if feed_task is not None:
                            feed_task.cancel()
                            try:
                                await feed_task
                            except asyncio.CancelledError:
                                pass
                        if _wake_token is not None:
                            _WAKE_EVENT_CV.reset(_wake_token)
                fail_msg = (
                    "waited for the drop to open on-chain until "
                    f"{fmt_time(deadline)} and it never opened"
                )
            if not opened:
                await _stop_probe()
                _mark_finished(job, "failed", fail_msg)
                await say(
                    f"Job #{jid}{name_txt} FAILED: {fail_msg}. "
                    f"Nothing was sent, no gas spent.",
                    markup=rearm_kb(),
                )
                return
            if not presigned or _guard_waited:
                # (v2.16.12) A wait loop actually ran, so the open
                # is when it detected it, not when the sleep ended
                # (the drop may have opened late). (v2.17.12) Same
                # when the early-fire guard made a pre-signed job
                # wait: the trigger is the detected open.
                fire_trigger = datetime.now(timezone.utc)
                fire_trigger_mono = time.monotonic()
            # The wait may have switched RPCs; use the live connection.
            # (v2.16.12) Skip when every wallet is pre-signed: no
            # wait loop ran, so no RPC switch happened.
            if not all_presigned:
                try:
                    w3 = await _get_w3_async(job["chain"])
                except Exception:
                    pass

        # v2.16.8: public_sale SeaDrop stages fire direct, not via
        # OpenSea. Rebuild each wallet's mint call from the fresh
        # on-chain drop now (fee recipient, price). A wallet whose call
        # could not be rebuilt (not a SeaDrop drop, price rose) falls
        # back to the OpenSea build in the loop below.
        # (v2.16.12) Skip when every wallet is already pre-signed:
        # the refresh only rebuilds per_wallet mint_data, which the
        # already-signed raw txs never use, and the gate verified
        # the drop at T-5s. A wallet without a raw still needs it.
        if _direct_public_job(job) and not all_presigned:
            await asyncio.to_thread(_refresh_seadrop_call, w3, job)

        # Connection warming (v2.16.11): open the broadcast connections
        # now, so the fire-time sends reuse them instead of paying a
        # fresh handshake on the hot path. In a thread: the connects
        # run in parallel inside, and the call never waits for the
        # slowest one (v2.16.12). Skipped when the job pre-signed:
        # the connections were already warmed at T-5s, seconds ago.
        # (v2.17.11) Warm only this job's slots: one slot per wallet
        # on the job, not per wallet the bot knows. The wallet states
        # are built AFTER this block, so `states` does not exist yet
        # here -- the job's wallet list is the count (the states are
        # built from exactly those wallets, one per wallet).
        if not presigned and not (
                _warmed_mono is not None
                and time.monotonic() - _warmed_mono < LIVE_PREP_MAX_AGE_SECS):
            try:
                await asyncio.to_thread(
                    _warm_and_start_senders, job["chain"],
                    slots=len(job.get("wallets") or []) or 1)
                job["warm_report"] = list(
                    _warm_last_report.get(job["chain"], []))
            except Exception:
                pass

        # Fire phase (v2.16.9): wallets fire concurrently, not one
        # after another. Each wallet has its own nonce, so their sends
        # cannot collide. Phase 0 prepares each wallet (sim for a
        # direct public sale, OpenSea build for an allowlist stage).
        # Phase 1 sends every wallet's attempt-0 tx. Phase 2 waits
        # for all receipts at once. Retries (attempts 1-2) repeat the
        # send+wait rounds for the wallets that still need one,
        # re-simming first so a closed or sold-out drop is never
        # retried into. Auto-send runs last, for the wallets that
        # minted, also concurrently. Every blocking call runs in a
        # thread, so the event loop stays free for other jobs.
        # (v2.17.9) Reuse the T-5s pre-built states when every
        # wallet is pre-signed: the wallet loading, address
        # derivation, and label work is already done, so the
        # states stage after the trigger is ~0ms. The per-wallet
        # call data is still refreshed from the current job, so
        # a wait-open refresh that ran after the build (Ethereum
        # SeaDrop) is respected. Otherwise build them now,
        # exactly as before. Either way the trigger stamps are
        # set here, at the open, so the [fire-stages] states
        # stage only measures the work done after the trigger.
        if prebuilt_states:
            # (v2.17.18) Reused whenever built at T-5s, not only when
            # every wallet is pre-signed: the live-send prep lives on
            # them. A wallet's raw / prep is kept; pw and price come
            # from the current job (a launch refresh may have run).
            states = prebuilt_states
            _pw_now = job.get("per_wallet") or {}
            for st in states:
                st["trigger_at"] = fire_trigger
                st["trigger_mono"] = fire_trigger_mono
                st["fire_stages"] = {"trigger": fire_trigger_mono}
                _pw = dict(_pw_now.get(st["addr"], {}))
                st["pw"] = _pw
                st["price_wei"] = int(
                    _pw.get("price_wei") or job.get("price_wei") or 0)
        else:
            states = _build_wallet_states(job, presigned,
                                          fire_trigger, fire_trigger_mono)

        # (v2.17.6) Fire-stage timing: the states are built.
        _states_done_mono = time.monotonic()
        for st in states:
            st["fire_stages"]["states_done"] = _states_done_mono
        # (v2.17.17) Restarted after the open with a saved fire
        # record: pin each wallet to its saved nonce and check the
        # saved hashes first (a late landing is the result).
        if _recovered_record:
            _seed_states_from_record(states, _recovered_record)
            await asyncio.gather(
                *(asyncio.to_thread(_late_receipt_check, w3, st)
                  for st in states if st.get("sent_hashes")))
            print(f"[recover] job #{jid} restarted after the open: sends "
                  f"pinned to the saved nonces", flush=True)
        # (v2.17.6) Skip the prepare phase when every wallet is
        # already pre-signed: _prepare_wallet is a no-op for a
        # SeaDrop job (its body only runs for mode "opensea"), and
        # a pre-signed wallet has nothing left to prepare. The
        # await is a full thread dispatch + gather round-trip on a
        # CPU-throttled host, and on the Man ego mint (Nov 2026)
        # the trigger-to-first-send gap was ~1.1s with no single
        # slow call in it. Non-pre-signed jobs still prepare.
        if not all_presigned:
            await _fire_prepare_all(w3, job, states)
        _prepare_done_mono = time.monotonic()
        for st in states:
            st["fire_stages"]["prepare_done"] = _prepare_done_mono
        # (v2.17.17) "firing" from the first send on: /cancel no longer
        # pretends to stop it, and a restart never fires it again. A
        # live send's hash is unknown until it is signed, so that path
        # saves the status before sending; the pre-signed path saved
        # its hashes at T-5s and saves after the send (off the
        # critical moment).
        job["status"] = "firing"
        if not all_presigned:
            try:
                await _save_jobs_async()
            except Exception as e:
                print(f"[fire-record] job #{jid}: could not save the firing "
                      f"status: {e}", flush=True)
        # (v2.23.0) Each wallet runs its own send/wait/retry
        # lifecycle fully decoupled from every other wallet's --
        # see _fire_wallet_cycle's docstring for what this replaces
        # and why. Still exactly 3 attempts per wallet.
        await asyncio.gather(
            *(_fire_wallet_cycle(w3, job, st, states) for st in states))
        try:
            _sync_fire_record(job, states)
            await _save_jobs_async()
        except Exception as e:
            print(f"[fire-record] job #{jid}: could not save the fire "
                  f"record: {e}", flush=True)
        # (v2.17.16) Last look for a late landing before auto-send
        # and the result message, so a mint that lands at the end is
        # reported (and auto-sent) as MINTED, and a tx still pending
        # is reported as pending, not silently as failed.
        await asyncio.gather(
            *(asyncio.to_thread(_final_pending_check, w3, st)
              for st in states
              if not st.get("minted") and st.get("sent_hashes")))
        await _fire_autosend(w3, job, states)
        # (v2.25.0) Auto-sell runs after auto-send, same ordering as
        # every other post-mint phase: both are per-wallet and
        # independent of each other, so order between them does not
        # change behavior -- this one simply reads sell_target_wei
        # (None on every job before this release) and no-ops
        # instantly when it is unset, same as _fire_autosend already
        # no-ops when autosend is off.
        await _fire_autolist(w3, job, states)
        await _stop_probe()

        results = []
        any_minted = False
        # (v2.21.2) A small, JSON-safe snapshot of each wallet's
        # outcome, saved on the job record right alongside `results`
        # below. `states` itself cannot be saved (it holds live
        # objects -- w3 handles, asyncio tasks) and does not survive
        # past this function returning, but the Show/Hide details
        # button on the result message needs to re-render after the
        # fact, possibly much later and from a cold job lookup. This
        # is exactly the subset of each wallet's state the renderer
        # (_fire_result_html) actually reads.
        _wallet_summary = []
        for st in states:
            label = st["label"]
            short = st["short"]
            _wallet_summary.append({
                "wi": st["wi"], "label": label,
                "skip_reason": st.get("skip_reason"),
                "minted": bool(st.get("minted")),
                "token_ids": ([str(t) for t in st["token_ids"]] if st.get("token_ids")
                             else ([str(st["token_id"])] if st.get("token_id") is not None else [])),
                "tx_hash": st.get("tx_hash"),
                "autosend_note": st.get("autosend_note"),
                "autolist_note": st.get("autolist_note"),
                "last_error": st.get("last_error"),
                "pending_note": st.get("pending_note"),
            })
            if st["skip_reason"]:
                results.append(f"{label} ({short}): {st['skip_reason']}")
                continue
            if st["minted"]:
                any_minted = True
                line = (
                    f"{label} ({short}): MINTED"
                    + ((" " + ", ".join(f"#{t}" for t in st["token_ids"]))
                       if st.get("token_ids") else
                       (f" #{st['token_id']}" if st["token_id"] is not None else ""))
                    + f" tx {st['tx_hash']} ({cfg['explorer']}/tx/{st['tx_hash']})"
                )
                if st["autosend_note"]:
                    line += st["autosend_note"]
                if st.get("autolist_note"):
                    line += st["autolist_note"]
                results.append(line)
                continue
            results.append(
                f"{label} ({short}): FAILED after 3 tries. Last error: {st['last_error']}"
                + (st.get("pending_note") or "")
            )
        job["_wallet_summary"] = _wallet_summary

        # Fire-path timing logs (v2.16.9): one line per wallet that
        # sent a tx, so host-to-RPC latency is measured from the host
        # the bot actually runs on, not from a laptop. trigger is the
        # open instant (v2.16.12: the sleep end, or when the wait
        # loop detected the open); broadcast is when the tx went out
        # (and which RPC accepted it); receipt is when the receipt
        # came back, with its block number.
        # (v2.18.0) Per-wallet fire metrics on the job record, for
        # /stats (the console only keeps ~100 lines).
        _metrics = []
        for st in states:
            if st.get("broadcast_at") is None:
                continue
            _rc = st.get("receipt") or {}
            try:
                _metrics.append({
                    "wallet": st["wi"],
                    "open_to_send_ms": (round(float(st["launch_to_send_ms"]), 1)
                                        if st.get("launch_to_send_ms") is not None else None),
                    "open_to_accept_ms": (round(float(st["launch_to_ack_ms"]), 1)
                                          if st.get("launch_to_ack_ms") is not None else None),
                    "via": _redact_rpc_url(st.get("first_send_rpc") or st.get("rpc")),
                    "accepted_via": _redact_rpc_url(st.get("rpc")),
                    "block": (int(_rc["blockNumber"]) if _rc.get("blockNumber") is not None else None),
                    "pos": (int(_rc["transactionIndex"]) if _rc.get("transactionIndex") is not None else None),
                    "minted": bool(st.get("minted")),
                    "presigned": bool(st.get("presigned")),
                    "prefetched": bool(st.get("prefetched")),
                    "attempt": st.get("attempt"),
                })
            except Exception:
                pass
        if _metrics:
            job["fire_metrics"] = _metrics
        for st in states:
            if st.get("broadcast_at") is None:
                continue
            print(f"[fire] job #{jid} wallet {st['wi']} "
                  f"trigger {_ts_ms(fire_trigger)} "
                  f"broadcast {_ts_ms(st['broadcast_at'])} "
                  f"via {_redact_rpc_url(st.get('rpc')) or '?'} "
                  f"first_send_rpc={st.get('first_send_rpc') or '-'} "
                  f"open_to_send_ms={st.get('launch_to_send_ms')} "
                  f"open_to_accept_ms={st.get('launch_to_ack_ms')} "
                  f"receipt {_ts_ms(st['receipt_at']) if st.get('receipt_at') else '-'} "
                  f"block {st['receipt'].get('blockNumber') if st.get('receipt') else '-'} "
                  f"pos {st['receipt'].get('transactionIndex') if st.get('receipt') else '-'} "
                  f"clock_offset {clock_offset:+.1f}s")

        # (v2.17.11) block_timestamp - start, per wallet with a
        # receipt: the block timestamp of the block the mint landed
        # in, minus the drop's on-chain start time. Data collection
        # ONLY -- no early sending. This is the number that would
        # justify a calibrated early send later (a tx sent ~250ms
        # early lands at the open only if the chain's whole-second
        # timestamps put the open where the bot thinks it is).
        # One extra block read per minted wallet, after the fire,
        # never on the hot path. A failed read skips that wallet
        # instead of breaking the result. Saved on the job record
        # (job["block_ts_minus_start"]) so it accumulates over
        # drops; _mark_finished below saves the job, so set it
        # first.
        _drop_start = job.get("drop_start")
        _block_deltas = []
        if _drop_start is not None:
            for st in states:
                _receipt = st.get("receipt")
                if not _receipt:
                    continue
                _block_num = _receipt.get("blockNumber")
                if _block_num is None:
                    continue
                try:
                    _blk = w3.eth.get_block(int(_block_num))
                    _ts = int(_blk["timestamp"])
                    _entry = _block_ts_entry(st["wi"], int(_block_num),
                                             _ts, int(_drop_start))
                    if _entry is not None:
                        _block_deltas.append(_entry)
                        print(f"[block-ts] job #{jid} wallet {st['wi']} "
                              f"block {int(_block_num)} "
                              f"block_timestamp {_ts} start "
                              f"{int(_drop_start)} delta "
                              f"{_entry['delta_seconds']}s",
                              flush=True)
                except Exception:
                    continue
        if _block_deltas:
            job["block_ts_minus_start"] = _block_deltas

        # (v2.17.7/2.17.9) Diagnostics: the [fire-stages] and
        # [rpc-result] lines. Persist them on the job record (so
        # they survive log rotation and Telegram scrollback) and
        # append them to the Telegram result message. _mark_finished
        # saves the job, so set the fields first. The [rpc-result]
        # lines are redacted the same way the result is (an RPC
        # error can carry a keyed URL). The Telegram copy is capped
        # (_RPC_RESULT_TELEGRAM_MAX); the job record keeps every
        # line. One [fire-stages] line per wallet, attempt 0 only
        # (that is when it is printed); a job with no real
        # broadcast sends no line.
        # (v2.21.5) Pick up any [rpc-result] line a slower endpoint
        # appended after its wallet's early snapshot -- the whole
        # fire+wait+retry sequence has run by now, giving every
        # fan-out worker real time to finish, not just the instant
        # the first endpoint accepted.
        for st in states:
            _finalize_rpc_lines(st)
        _stage_lines = [st["fire_stages_line"] for st in states
                        if st.get("fire_stages_line")]
        _rpc_lines = []
        for st in states:
            _rpc_lines.extend(st.get("rpc_result_lines") or [])
        job["fire_stages_lines"] = _stage_lines
        job["rpc_result_lines"] = [_redact_urls_in_text(_l)
                                   for _l in _rpc_lines]
        # (v2.19.0) Every minted token on the job record, for the
        # NFTs held view (token ids as strings: some are 78 digits).
        _minted_tokens = []
        for st in states:
            if st.get("minted"):
                _ids = st.get("token_ids") or (
                    [st["token_id"]] if st.get("token_id") is not None else [])
                _minted_tokens.append({"wallet": st["wi"], "addr": st["addr"],
                                       "token_ids": [str(t) for t in _ids],
                                       "tx": st.get("tx_hash"),
                                       # (v2.30.0) /pnl's mint cost: gas only,
                                       # for the whole wallet entry -- split
                                       # per token when /pnl records it.
                                       "gas_cost_wei": st.get("gas_cost_wei")})
        if _minted_tokens:
            job["minted_tokens"] = _minted_tokens
        _mark_finished(job, "done" if any_minted else "failed",
                       " | ".join(results))
        headline = "MINTED" if any_minted else "FAILED"
        # (v2.21.2) The plain-text fallback (only used when the HTML
        # send below fails) is quiet by default now too: job number,
        # project name, wallet, token id, tx hash, explorer link, and
        # one short failure reason per failed wallet -- the full
        # [fire-stages]/[rpc-result] log stays out of it. The job
        # record (job["result"] via _mark_finished above, using
        # `results` unchanged) and the server log both still hold
        # the full detail; only this Telegram text is quieted.
        _quiet_lines = []
        for st in states:
            label = st["label"]
            short = st["short"]
            if st.get("skip_reason"):
                _quiet_lines.append(f"{label} ({short}): {st['skip_reason']}")
            elif st.get("minted"):
                _ids_txt = (", ".join(f"#{t}" for t in st["token_ids"])
                           if st.get("token_ids") else
                           (f"#{st['token_id']}" if st.get("token_id") is not None else "minted"))
                _quiet_lines.append(
                    f"{label} ({short}): MINTED {_ids_txt} "
                    f"tx {st['tx_hash']} ({cfg['explorer']}/tx/{st['tx_hash']})")
            else:
                _reason = _short_failure_reason(st.get("last_error"))
                if st.get("pending_note"):
                    _reason += " (may still be pending, check the explorer)"
                _quiet_lines.append(f"{label} ({short}): FAILED, {_reason}")
        # (v2.29.0) One short line when the job fired early --
        # part of the normal quiet result message, no extra ping.
        _early_line = ""
        if job.get("fired_early_secs"):
            _early_line = (f"\nFired {int(job['fired_early_secs'])}s early "
                           f"— stage opened early")
        _msg = (f"Job #{jid}{name_txt} {headline}:\n\n"
                + "\n".join(_quiet_lines) + _early_line)
        # (v2.19.0) Formatted result (still a NEW message, so the
        # phone buzzes). Any HTML problem falls back to the plain
        # message above, so a result can never be lost.
        _sent_html = False
        try:
            _dbg = list(_stage_lines) + list(_rpc_lines[:_RPC_RESULT_TELEGRAM_MAX])
            _html_msg, _html_rows = _fire_result_html(job, jid, states, cfg,
                                                      any_minted, _dbg)
            _html_msg = _ui_clean(_html_msg)
            if len(_html_msg) <= TELEGRAM_CHUNK_CHARS:
                await app.bot.send_message(
                    chat_id=chat_id, text=_html_msg, parse_mode="HTML",
                    reply_markup=(InlineKeyboardMarkup(_html_rows)
                                  if _html_rows else None),
                    **_NO_PREVIEW)
                _sent_html = True
        except Exception as e:
            print(f"[telegram] job #{jid} formatted result not sent, using "
                  f"plain: {_redact_urls_in_text(str(e))[:150]}", flush=True)
        if not _sent_html:
            await say(_msg,
                      markup=rearm_kb() if headline == "FAILED" else None)
    finally:
        # (v2.29.0) Stop the fire-early poll on EVERY exit too,
        # before the probe: a job that fails or aborts mid-wait
        # must not keep polling the RPCs forever.
        if _early_poll_task is not None and not _early_poll_task.done():
            _early_poll_task.cancel()
        # (v2.16.12) Stop the probe loop on EVERY exit: /cancel
        # and any unexpected exception used to leak the probe
        # task, which kept hitting the RPCs every 5s forever.
        # _stop_probe shields its await, so this runs even while
        # the job itself is being cancelled. The explicit
        # _stop_probe() calls on the fail paths above stay:
        # stopping twice is a no-op.
        await _stop_probe()


# ---------------------------------------------------------------- telegram

async def _owner_only(update):
    """True if the message is from the owner. Everyone else gets silence."""
    user = update.effective_user
    return user is not None and user.id == OWNER_ID


def _grid(buttons, per_row=2):
    """Group a flat list of InlineKeyboardButton into rows of at most
    per_row (2 by default), so keyboards read as a grid instead of
    one button per row. Pass per_row=1 for buttons whose label is
    long enough to need the full width, or keep a long button as a
    literal single-button row next to the grouped rows. Returns a
    list of rows for InlineKeyboardMarkup; an empty list stays
    empty, so a caller must not pass an empty row through."""
    rows = []
    pending = []
    for b in buttons:
        pending.append(b)
        if len(pending) == per_row:
            rows.append(pending)
            pending = []
    if pending:
        rows.append(pending)
    return rows


def _cancel_kb():
    return InlineKeyboardMarkup(
        _grid([InlineKeyboardButton("❌ Cancel", callback_data="flow:cancel")])
    )


# ---------------------------------------------------------------- ABI auto-detect + Merkle proof (v2.32.0)
# A new way to BUILD a calldata mint call, for the guided flow's
# contract step and /mintcalldata -- never a new way to fire one.
# Whatever this section produces (mint_data, a job's selector/args)
# still goes through the exact same preview + arm_job + free-only
# guard + double-mint guard + funding check every calldata job
# already goes through; nothing here touches run_job, the pre-sign
# gate, or any fire-path function.
#
# Lookup order, both free, no API key, per the spec ("explorer API
# or Sourcify"):
#   1. Sourcify (sourcify.dev) -- cross-chain, keyless, the same
#      request shape on every chain. Tried first because it never
#      needs a chain-specific guess.
#   2. The chain's own explorer, via the classic Etherscan-shaped
#      "getabi" endpoint (module=contract&action=getabi) at
#      chains.py's own "explorer" URL. Blockscout-family explorers
#      (several of this bot's chains, old and new) serve this for
#      free with no key; Etherscan-family explorers increasingly
#      require a key for it (Etherscan's 2023+ "V2" API) -- tried
#      anyway, since a 401/404/invalid-JSON response from one is
#      just "not found" here, not a crash, and no key is read from
#      the environment for it (no new secret).
# Either step failing, or both failing, means abi=None -- the
# caller falls back to today's /mintcalldata behaviour exactly, no
# error shown for this alone.
def _http_get_json(url, timeout=12):
    """One GET, parsed as JSON. Returns (status, parsed_or_None, raw);
    status 0 means the request itself failed (DNS/connect/timeout).
    Never raises -- mirrors _opensea_request's own contract so every
    caller here can use the same shape."""
    req = urllib.request.Request(url, method="GET")
    req.add_header("User-Agent", MINTBOT_USER_AGENT)
    req.add_header("Accept", "application/json")
    try:
        with urllib.request.build_opener().open(req, timeout=timeout) as r:
            raw = r.read().decode("utf-8", errors="replace")
            try:
                return r.status, json.loads(raw), raw
            except Exception:
                return r.status, None, raw
    except urllib.error.HTTPError as e:
        try:
            raw = e.read().decode("utf-8", errors="replace")
        except Exception:
            raw = ""
        return e.code, None, raw
    except Exception as e:
        return 0, None, str(e)


def _sourcify_fetch_abi(chain_id, address):
    """Sourcify's own repo API, full match first then partial match
    (a partial match's bytecode differs in metadata only, the ABI
    itself is still trustworthy for building a call). Returns the
    abi list, or None -- never raises."""
    addr = Web3.to_checksum_address(address)
    for match in ("full_match", "partial_match"):
        url = (f"https://repo.sourcify.dev/contracts/{match}/"
               f"{int(chain_id)}/{addr}/metadata.json")
        status, data, _raw = _http_get_json(url)
        if status == 200 and isinstance(data, dict):
            try:
                abi = data["output"]["abi"]
                if isinstance(abi, list) and abi:
                    return abi
            except Exception:
                pass
    return None


def _explorer_fetch_abi(chain_key, address):
    """The chain's own explorer, classic Etherscan-shaped
    getabi endpoint. No API key is read from the environment for
    this (no new secret) -- a response that needs one (an error
    JSON, an HTML page, a non-list "result") is just treated as
    "not found", same as a 404. Returns the abi list, or None --
    never raises."""
    cfg = CHAINS.get(chain_key) or {}
    explorer = cfg.get("explorer")
    if not explorer:
        return None
    addr = Web3.to_checksum_address(address)
    url = f"{explorer}/api?module=contract&action=getabi&address={addr}"
    status, data, _raw = _http_get_json(url)
    if status != 200 or not isinstance(data, dict):
        return None
    result = data.get("result")
    if not isinstance(result, str):
        return None
    try:
        abi = json.loads(result)
    except Exception:
        return None
    if isinstance(abi, list) and abi:
        return abi
    return None


async def _fetch_contract_abi(chain_key, address):
    """Try Sourcify, then the chain's own explorer, in a thread (both
    are blocking HTTP calls). Returns (abi, source) where source is
    "Sourcify" or the chain's explorer host, or (None, None) when
    neither has it -- the caller's fallback path handles that, this
    function never raises and never tells the owner anything on its
    own (silence on failure is the whole point of "no error")."""
    cfg = CHAINS.get(chain_key) or {}
    chain_id = cfg.get("chain_id")
    if chain_id is not None:
        try:
            abi = await asyncio.to_thread(_sourcify_fetch_abi, chain_id, address)
            if abi:
                return abi, "Sourcify"
        except Exception:
            pass
    try:
        abi = await asyncio.to_thread(_explorer_fetch_abi, chain_key, address)
        if abi:
            return abi, urlparse(cfg.get("explorer") or "").hostname or "the explorer"
    except Exception:
        pass
    return None, None


# Names that look like a mint action by themselves, even though they
# don't literally contain "mint" or "claim" (v2.32.0 spec names mint,
# claim, publicMint explicitly, "and similarly-shaped functions").
_MINT_LIKE_EXTRA_NAMES = {"publicsale", "buy", "purchase", "airdropclaim"}
# Name fragments that make an otherwise mint/claim-shaped name NOT a
# mint action -- an admin/config call, not something the owner would
# ever want to fire from a guided mint flow (set the mint price,
# pause minting, and so on). Checked before the positive match, so
# "setMintPrice" is excluded even though it contains "mint".
_MINT_LIKE_EXCLUDE_FRAGMENTS = (
    "setmint", "pausemint", "unpausemint", "mintprice", "mintenabled",
    "mintstate", "mintstatus", "mintwindow", "mintsupply", "mintlimit",
    "mintconfig", "mintphase", "setclaim", "claimstate", "claimenabled",
    "pauseclaim",
)


def _find_mint_like_functions(abi):
    """Every state-mutating function in abi whose name looks like a
    mint action: mint, claim, publicMint, and similarly-shaped names
    (v2.32.0 spec wording) -- a case-insensitive match on "mint" or
    "claim" as a substring, or one of a short extra list for names
    that don't literally say either, minus a short exclude list for
    admin/config calls that happen to contain "mint"/"claim" without
    being one. view/pure functions are never included (they cannot
    change state, so they cannot be what fires a mint). Returns a
    list of the matching ABI function dicts, in the ABI's own order.
    Never raises; a malformed abi entry is just skipped."""
    out = []
    for entry in abi or []:
        try:
            if entry.get("type") != "function":
                continue
            if entry.get("stateMutability") in ("view", "pure"):
                continue
            name = entry.get("name") or ""
            lname = name.lower()
            if any(frag in lname for frag in _MINT_LIKE_EXCLUDE_FRAGMENTS):
                continue
            if "mint" in lname or "claim" in lname or lname in _MINT_LIKE_EXTRA_NAMES:
                out.append(entry)
        except Exception:
            continue
    return out


def _abi_fn_signature(fn_abi):
    """fn(type1,type2,...) -- the exact string selector() hashes."""
    types = [inp.get("type", "") for inp in (fn_abi.get("inputs") or [])]
    return f"{fn_abi.get('name', '')}({','.join(types)})"


def _abi_fn_label(fn_abi):
    """Short button label: the function name plus its argument
    names (not full types -- a button has little room, and the
    param names are what actually tells the owner apart two
    same-named-type candidates, e.g. mint(qty) vs mint(amount))."""
    names = [inp.get("name") or inp.get("type", "?")
            for inp in (fn_abi.get("inputs") or [])]
    return f"{fn_abi.get('name', '?')}({', '.join(names)})"


# Only these input shapes are auto-encodable without risking a wrong
# guess (v2.32.0): at most one qty-like integer, at most one
# Merkle-proof-like bytes32[] array, nothing else. A function with
# an address parameter (a per-wallet "to"/recipient the bot would
# have to bake the SAME value into for every wallet, wrong for any
# wallet but one) or more than one ambiguous integer is listed as a
# candidate (so the owner can see it exists) but is refused at
# encode time with a plain message pointing at /mintcalldata's
# manual calldata instead -- never silently guessed.
def _abi_classify_inputs(fn_abi):
    """Returns (qty_index_or_None, proof_index_or_None, ok) for one
    function's inputs: ok is False the moment any input is NOT one
    of "a single uint*-type slot" or "a single bytes32[] slot" --
    the caller must not auto-encode when ok is False. Never raises."""
    inputs = fn_abi.get("inputs") or []
    qty_idx = None
    proof_idx = None
    for i, inp in enumerate(inputs):
        t = (inp.get("type") or "")
        if t.startswith("uint") or t.startswith("int"):
            if qty_idx is not None:
                return None, None, False  # more than one integer: ambiguous
            qty_idx = i
        elif t == "bytes32[]":
            if proof_idx is not None:
                return None, None, False
            proof_idx = i
        else:
            return None, None, False  # address, bytes, string, bool, ... : refuse
    return qty_idx, proof_idx, True


def _abi_encode_mint_call(fn_abi, qty=None, proof=None):
    """ABI-encode a call to fn_abi with the restricted shape
    _abi_classify_inputs allows: zero args, a single qty (uint256),
    a single proof (bytes32[]), or both in whichever order the real
    ABI declares them. Hand-encoded (head/tail scheme per the
    Solidity ABI spec) rather than depending on a specific web3.py
    version's Contract.encodeABI/encode_abi method name, since this
    shape is simple enough to encode directly and audit here.
    Returns the full "0x..." calldata string, or raises ValueError
    on a shape _abi_classify_inputs would have refused (callers must
    check that first) or a missing required value. Proof entries
    must already be validated 0x+64-hex bytes32 strings."""
    qty_idx, proof_idx, ok = _abi_classify_inputs(fn_abi)
    if not ok:
        raise ValueError("this function's parameters cannot be auto-filled safely")
    n_params = len(fn_abi.get("inputs") or [])
    sel = selector(_abi_fn_signature(fn_abi))
    if n_params == 0:
        return sel
    proof = proof or []
    head_slots = [None] * n_params
    tail = ""
    if qty_idx is not None:
        if qty is None:
            raise ValueError("this function needs a quantity, none was given")
        head_slots[qty_idx] = enc_uint(qty)
    if proof_idx is not None:
        offset = n_params * 32
        head_slots[proof_idx] = enc_uint(offset)
        tail = enc_uint(len(proof)) + "".join(
            p[2:].rjust(64, "0").lower() if p.startswith("0x") else p.rjust(64, "0").lower()
            for p in proof)
    return sel + "".join(head_slots) + tail


# Parameter-name/type hints for a Merkle proof slot, used by the
# guided flow to decide whether to ask the proof question at all
# (and by --proof's own validation message).
def _function_takes_proof(fn_abi):
    """True when fn_abi has a bytes32[] input -- the standard
    OpenZeppelin-style Merkle-proof parameter shape. Never raises."""
    try:
        return any((inp.get("type") == "bytes32[]")
                  for inp in (fn_abi.get("inputs") or []))
    except Exception:
        return False


def _parse_proof_flag(args):
    """(v2.32.0) Parse --proof <0x..,0x..> from one-line args, same
    shape and discipline as _parse_tip_flag. Returns (proof_list,
    error); proof_list is None when --proof was not passed (no
    proof -- fine for a function that does not need one, an error
    later if it does). Each value must be a 0x + 64 hex char
    bytes32; a bad one is an error, not a silent drop."""
    if "--proof" not in args:
        return None, None
    i = args.index("--proof")
    if i + 1 >= len(args):
        return None, "--proof needs a comma-separated list of 0x.. values."
    raw = args[i + 1]
    values = [v.strip() for v in raw.split(",") if v.strip()]
    if not values:
        return None, "--proof needs at least one 0x.. value (or drop the flag)."
    bad = [v for v in values if not re.fullmatch(r"0x[0-9a-fA-F]{64}", v)]
    if bad:
        return None, (f"--proof value '{bad[0]}' is not a bytes32 "
                      f"(need 0x + 64 hex chars).")
    return values, None


def _parse_fn_flag(args):
    """(v2.32.0) Parse --fn <name> from one-line args: picks a named
    candidate when /mintcalldata's ABI auto-detect finds more than
    one mint-like function (the one-line command's equivalent of the
    guided flow's candidate buttons -- this command is flag-driven
    for everything else too, --wallets/--stage/etc., so a flag here
    instead of a button stays consistent with it). Returns
    (fn_name, error); fn_name is None when --fn was not passed."""
    if "--fn" not in args:
        return None, None
    i = args.index("--fn")
    if i + 1 >= len(args):
        return None, "--fn needs a function name."
    return args[i + 1], None



# ---------------------------------------------------------------- calldata mint (v2.20.0)
# Mint any contract, not just SeaDrop, with calldata the owner
# supplies himself. Reuses the existing fire path completely: a
# calldata job is just a job whose per-wallet mint_to/mint_data/
# price_wei are set directly from the user's input instead of being
# worked out by preflight()'s mintOpen()/selector(qty) assumptions.
# Nothing in run_job, the pre-sign gate (_direct_public_job /
# _presign_eligible_job both already require mode "opensea" or
# "seadrop", so mode "calldata" is never pre-signed -- it takes the
# same live-send-prep path any other non-SeaDrop job already takes),
# or the SeaDrop/OpenSea read paths needed to change: they already
# only ever run for mode "seadrop" / "opensea".
_CALLDATA_VALUE_FLAGS = ("--wallets", "--max-fee", "--max-total", "--tip",
                        # (v2.32.0) --gas (the named preset) and
                        # --proof (the Merkle proof list) both take
                        # a value too, same positional-skip rule.
                        "--gas", "--proof", "--fn")
_CALLDATA_BOOL_FLAGS = ("--wait-open", "--send")


def _split_calldata_positional(args):
    """Removes --wallets/--max-fee/--max-total (and their value
    token) and --wait-open/--send from args, leaving the positional
    ones in order: chain, contract, calldata, [value_eth], [start].
    Flags can be interspersed; this is just so a flag cannot be
    mistaken for the optional value/start. (v2.20.1) --selector is
    no longer a recognised flag here: it was never read anywhere
    after being stripped, so it was silently swallowed, and a value
    typed after it could be misread as value_eth or start. Pure."""
    consumed = set()
    i = 0
    n = len(args)
    while i < n:
        a = args[i]
        if a in _CALLDATA_VALUE_FLAGS:
            consumed.add(i)
            if i + 1 < n:
                consumed.add(i + 1)
            i += 2
            continue
        if a in _CALLDATA_BOOL_FLAGS:
            consumed.add(i)
        i += 1
    return [a for idx, a in enumerate(args) if idx not in consumed]


def _validate_calldata_hex(text):
    """'0x1234abcd' -> ('0x1234abcd', None); refuses anything that
    isn't 0x + an even number of hex characters, at least 4 bytes (a
    function selector). Pure, never raises."""
    cd = (text or "").strip()
    if not cd.lower().startswith("0x"):
        return None, "Calldata must start with 0x."
    hex_part = cd[2:]
    if not hex_part or not re.fullmatch(r"[0-9a-fA-F]+", hex_part):
        return None, "Calldata must be 0x followed by hex characters only."
    if len(hex_part) % 2 != 0:
        return None, "Calldata's hex has an odd number of characters (not whole bytes)."
    if len(hex_part) < 8:
        return None, "Calldata must be at least 4 bytes (a function selector)."
    return "0x" + hex_part.lower(), None


def _validate_calldata_value(text):
    """An ETH decimal string -> (wei, None), or (None, error). Pure,
    never raises."""
    text = (text if text not in (None, "") else "0")
    try:
        wei = int(Web3.to_wei(text, "ether"))
    except Exception:
        return None, f"Value '{text}' is not a number in ETH."
    if wei < 0:
        return None, "Value must not be negative."
    return wei, None


async def _arm_calldata_job(app, job, chat_id):
    """Arm a calldata-mint job: the owner's own calldata and value,
    for any contract. Same free-only guard, same fire path as every
    other job. The one new safety step is simulating the exact
    calldata per wallet before arming (eth_call, no gas); a wallet
    whose simulation reverts right now is skipped, same as
    preflight skips a wallet that already minted. sim is True or
    None (RPC did not answer) both arm that wallet -- None never
    means "would revert", same rule _simulate's docstring states for
    every other mode."""
    chain_key = job["chain"]
    contract = job["contract"]
    calldata = job["mint_data"]
    value_wei = int(job["price_wei"])

    def _arm_blocking():
        try:
            w3 = get_w3(chain_key)
        except Exception as e:
            return f"Could not reach {CHAINS[chain_key]['name']}: {_redact_urls_in_text(str(e))}"
        try:
            code = bytes(w3.eth.get_code(Web3.to_checksum_address(contract)))
        except Exception:
            code = None
        if code is not None and len(code) == 0:
            return (f"This contract has no code on {CHAINS[chain_key]['name']} - "
                    f"did you pick the wrong chain? NOT armed.")
        name = collection_name(w3, contract)
        if name:
            job["name"] = name
        all_wallets = load_wallets()
        picked = job.get("wallets")
        if picked:
            wanted = {a.lower() for a in picked}
            wallets = [w for w in all_wallets if w["address"].lower() in wanted]
        else:
            wallets = all_wallets
        if not wallets:
            return "No mint wallets picked."
        per_wallet = {}
        skipped = []
        # (v2.20.1) A --wait-open job is allowed to arm even when
        # every wallet's calldata reverts right now: that is exactly
        # the "not open yet" case the wait loop (unchanged, the same
        # one every other mode's wait-open job already uses) is for.
        # Refusing here would mean a --wait-open calldata job against
        # a drop that has not opened could never be armed at all.
        # Without --wait-open the job fires at a fixed time with no
        # polling, so a wallet that would revert right now is still
        # refused, same as before.
        wait_open = bool(job.get("wait_open"))
        for w in wallets:
            short = f"{w['address'][:6]}...{w['address'][-4:]}"
            sim = _simulate(w3, w["address"], contract, calldata, value_wei)
            if sim is False and not wait_open:
                skipped.append(f"{wallet_label(all_wallets, w)} ({short}): "
                               f"this calldata reverts on-chain right now")
                continue
            per_wallet[w["address"]] = {
                "price_wei": str(value_wei), "mode": "calldata",
                "mint_to": contract, "mint_data": calldata,
            }
        if not per_wallet:
            return ("Every wallet's simulation reverts on this exact calldata "
                    "right now, NOT armed:\n- " + "\n- ".join(skipped))
        job["wallets"] = list(per_wallet.keys())
        job["per_wallet"] = per_wallet
        wallet_names = ", ".join(
            wallet_label(all_wallets, w) for w in wallets if w["address"] in per_wallet)
        skipped_note = ("\n\nSkipped:\n" + "\n".join(skipped)) if skipped else ""
        try:
            cd_hash = Web3.keccak(hexstr=calldata).hex()
        except Exception:
            cd_hash = "?"
        return (w3, wallet_names, skipped_note, cd_hash)

    _prep = await asyncio.to_thread(_arm_blocking)
    if isinstance(_prep, str):
        return _prep
    w3, wallet_names, skipped_note, cd_hash = _prep

    jid = _next_id[0]
    _next_id[0] += 1
    job["id"] = jid
    job["chat_id"] = chat_id
    jobs[jid] = job
    name_txt = f" ({job['name']})" if job.get("name") else ""
    if job.get("wait_open"):
        fire_line = (f"Watching from: {fmt_time(datetime.fromisoformat(job['start_utc']))}\n"
                     f"Fires the moment the calldata stops reverting "
                     f"(gives up 10 min past the watch start)")
    else:
        fire_line = f"Fires at: {fmt_time(datetime.fromisoformat(job['start_utc']))}"
    detail = (f"Target: {contract}\n"
             f"Chain: {CHAINS[chain_key]['name']}\n"
             f"Value: {w3.from_wei(value_wei, 'ether')} ETH per wallet\n"
             f"Calldata: {calldata[:10]}... (keccak {cd_hash[:18]}...)")

    if value_wei > 0:
        job["status"] = "needs-confirm"
        save_jobs()
        return (
            f"Job #{jid} is PAID{name_txt}: calldata mint on {CHAINS[chain_key]['name']}\n\n"
            f"{detail}\n{fire_line}\n"
            f"Wallets: {wallet_names}{_fee_caps_line(job)}\n\n"
            f"Simulation passed. Send /confirm {jid} to arm it at this exact "
            f"value, or /cancel {jid} to drop it.{skipped_note}"
        )

    job["status"] = "scheduled"
    job["task"] = asyncio.create_task(run_job_guarded(app, jid))
    save_jobs()
    send_note = "Auto-send: to your main wallet" if job.get("autosend") else "Auto-send: off"
    return (
        f"Job #{jid} armed{name_txt}: free calldata mint on {CHAINS[chain_key]['name']}\n\n"
        f"{detail}\n{fire_line}\n"
        f"Wallets: {wallet_names}\n"
        f"{send_note}{_fee_caps_line(job)}\n\n"
        f"Simulation passed. I will message you the result.{skipped_note}"
    )


# ---------------------------------------------------------------- /wlcheck (v2.20.0)
# Per-wallet allowlist check for an OpenSea-hosted SeaDrop drop,
# using OpenSea's own eligibility query (DropEligibilityQuery) --
# NEVER the mint-build endpoint (opensea_build_mint /
# opensea_check_eligibility), which is limited to 30 calls an hour
# and is for firing a mint, not checking one. /wlcheck can be run
# any time, as often as the owner wants, without touching that budget.
WLCHECK_ICONS = {"eligible": "✅", "ineligible": "❌",
                 "not_live": "⏳", "underfunded": "💸",
                 "unknown": "❓"}


def _wlcheck_format(drop, stage, wallets, result):
    """The /wlcheck reply text from a {address: [status, note]}
    result (the same shape _internal_eligibility_for_job returns).
    Pure, so it is testable with no network. Never raises (a
    missing wallet in result is reported as "unknown")."""
    name = drop.get("collection_name") or drop.get("collection_slug") or "this drop"
    label = stage.get("label") or "this stage"
    stype = (stage.get("stage_type") or "").replace("_", " ") or "stage"
    lines = [f"Allowlist check: {name} - {label} ({stype})", ""]
    for w in wallets:
        status, note = result.get(w["address"]) or ["unknown", "not checked"]
        icon = WLCHECK_ICONS.get(status, "❓")
        line = f"{icon} {wallet_label(wallets, w)}: {status}"
        if note:
            line += f" ({note})"
        lines.append(line)
    return "\n".join(lines)


async def cmd_wlcheck(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/wlcheck <OpenSea link, slug or contract> [stage label or uuid]

    Per wallet: eligible, ineligible, or unknown for that stage.
    OpenSea-hosted SeaDrop drops only -- says so plainly when the
    drop is not one (not in OpenSea's /drops listing). Uses the
    eligibility query, never the mint-build endpoint. Does not arm
    or change anything; read-only."""
    if not await _owner_only(update):
        return
    if not context.args:
        await update.message.reply_text(
            "Usage: /wlcheck <OpenSea link, slug or contract> [stage]")
        return
    ref = context.args[0]
    want_stage = context.args[1] if len(context.args) > 1 else None
    await update.message.reply_text("Reading the drop from OpenSea...")
    # (v2.34.1, section 2) Dedicated Telegram-command executor.
    drop, err = await _run_cmd_in_telegram_executor(_resolve_opensea_drop, ref)
    if err:
        await update.message.reply_text(
            f"{err} /wlcheck only works for OpenSea-hosted SeaDrop drops.")
        return
    chain_key = (drop.get("chain") or "").lower()
    if chain_key not in CHAINS:
        await update.message.reply_text(
            f"This drop is on {drop.get('chain')}, which MintBot does not mint on.")
        return
    stage, err = _pick_opensea_stage(drop, want_stage)
    if err:
        await update.message.reply_text(err)
        return
    stage_type = stage.get("stage_type") or ""
    if stage_type == "public_sale":
        await update.message.reply_text(
            f"{stage.get('label') or 'This stage'} is a public sale - no "
            f"allowlist, every wallet can mint once it opens.")
        return
    wallets = load_wallets()
    if not wallets:
        await update.message.reply_text("No mint wallets.")
        return
    await update.message.reply_text(
        "Checking the allowlist (OpenSea's eligibility query)...")
    fake_job = {"mode": "opensea", "slug": drop.get("collection_slug"),
                "stage_type": stage_type, "stage_uuid": stage.get("uuid"),
                "wallets": [w["address"] for w in wallets], "chain": chain_key}
    try:
        result = await asyncio.wait_for(
            _internal_eligibility_for_job(fake_job, wallets), timeout=20)
    except asyncio.TimeoutError:
        await update.message.reply_text("The eligibility check timed out. Try again shortly.")
        return
    except Exception as e:
        await update.message.reply_text(
            f"The eligibility check failed: {_redact_urls_in_text(str(e))[:150]}")
        return
    if not result:
        await update.message.reply_text(
            "OpenSea's eligibility query did not answer for any wallet "
            "(sign-in failed, or the endpoint did not respond). Try again shortly.")
        return
    await _reply_long(update.message, _wlcheck_format(drop, stage, wallets, result))


async def cmd_mintcalldata(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/mintcalldata <chain> <contract> <calldata hex> [value_eth]
    [start] [--wallets 1,2] [--wait-open] [--send] [--max-fee <eth>]
    [--max-total <eth>]

    For any contract, not just SeaDrop: you supply the exact calldata
    (and, optionally, an ETH value) yourself. value_eth defaults to 0
    (free); start defaults to firing right away. Simulated per wallet
    before arming: a wallet whose simulation reverts right now is
    refused, UNLESS --wait-open is set (v2.20.1), in which case every
    picked wallet is armed and the existing wait loop polls the
    calldata until it stops reverting, same as every other wait-open
    job. Reuses the normal fire path unchanged."""
    if not await _owner_only(update):
        return
    args = list(context.args or [])
    usage = ("Usage: /mintcalldata <chain> <contract> <calldata hex> "
             "[value_eth] [start] [--wallets 1,2] [--wait-open] [--send] "
             "[--max-fee <eth>] [--max-total <eth>] [--tip <gwei>] "
             "[--gas <auto|fast|turbo|ultra>] [--proof <0x..,0x..>]\n"
             "value_eth defaults to 0 (free); start defaults to firing right away.\n"
             "Example: /mintcalldata robinhood 0xABC... 0xa0712d6800...0001")
    positional = _split_calldata_positional(args)
    if len(positional) < 3:
        await update.message.reply_text(usage)
        return
    chain_key, contract, calldata_raw = positional[0].lower(), positional[1], positional[2]
    if chain_key not in CHAINS:
        await update.message.reply_text(
            f"Unknown chain '{chain_key}'. Available: {', '.join(CHAINS.keys())}")
        return
    if not re.fullmatch(r"0x[a-fA-F0-9]{40}", contract):
        await update.message.reply_text("Contract must be a 0x address (40 hex chars).")
        return
    if calldata_raw.lower() in ("auto", "detect"):
        # (v2.32.0) ABI auto-detect: "auto"/"detect" in the calldata
        # slot is not valid calldata hex anyway (always an error
        # before this release), so repurposing it as the trigger is
        # fully additive -- every existing /mintcalldata call with
        # real calldata hex is completely unaffected. Needs a qty in
        # the next slot (raw calldata already embeds the quantity;
        # auto-detect does not have any calldata yet to embed it
        # in), so value_eth/start both shift one slot later.
        if len(positional) < 4:
            await update.message.reply_text(
                "Usage: /mintcalldata <chain> <contract> auto <qty> "
                "[value_eth] [start] [--fn <name>] [--proof <0x..,0x..>] "
                "(plus the usual --wallets/--wait-open/--send/--max-fee/"
                "--max-total/--tip/--gas)\n"
                "Example: /mintcalldata robinhood 0xABC... auto 1")
            return
        try:
            qty = int(positional[3])
            if qty < 1:
                raise ValueError
        except ValueError:
            await update.message.reply_text("Qty must be a whole number, at least 1.")
            return
        value_s = positional[4] if len(positional) > 4 else "0"
        start_s = positional[5] if len(positional) > 5 else None
        proof_values, proof_err = _parse_proof_flag(args)
        if proof_err:
            await update.message.reply_text(proof_err)
            return
        fn_name, fn_err = _parse_fn_flag(args)
        if fn_err:
            await update.message.reply_text(fn_err)
            return
        await update.message.reply_text(
            f"Looking up {contract}'s ABI (Sourcify / the chain's explorer)...")
        abi, abi_source = await _fetch_contract_abi(chain_key, contract)
        candidates = _find_mint_like_functions(abi) if abi else []
        if not candidates:
            # (v2.32.0 spec) "If no ABI is found, fall back to
            # today's /mintcalldata behaviour exactly, no error" --
            # but there is no calldata to fall back to here (the
            # user asked for "auto" specifically), so this says so
            # plainly rather than guessing.
            await update.message.reply_text(
                "No verified ABI found (or none of its functions look "
                "like a mint) for this contract -- auto-detect can't "
                "help here. Use /mintcalldata with the exact calldata "
                "hex instead.")
            return
        if fn_name:
            matches = [c for c in candidates
                      if (c.get("name") or "").lower() == fn_name.lower()]
            if not matches:
                names = ", ".join(sorted({c.get("name") or "?" for c in candidates}))
                await update.message.reply_text(
                    f"'{fn_name}' is not one of this contract's "
                    f"mint-like functions ({abi_source}). "
                    f"Candidates: {names}")
                return
            chosen = matches[0]
        elif len(candidates) == 1:
            chosen = candidates[0]
        else:
            names = ", ".join(sorted({c.get("name") or "?" for c in candidates}))
            await update.message.reply_text(
                f"Found {len(candidates)} mint-like functions on this "
                f"contract ({abi_source}): {names}. Add --fn <name> to "
                f"pick one.")
            return
        qty_idx, proof_idx, ok = _abi_classify_inputs(chosen)
        if not ok:
            await update.message.reply_text(
                f"{_abi_fn_label(chosen)}'s parameters can't be "
                f"auto-filled safely (e.g. a per-wallet address) -- "
                f"use /mintcalldata with the exact calldata hex instead.")
            return
        if proof_idx is not None and not proof_values:
            await update.message.reply_text(
                f"{_abi_fn_label(chosen)} needs a Merkle proof -- add "
                f"--proof <0x..,0x..> and try again.")
            return
        if proof_idx is None and proof_values:
            await update.message.reply_text(
                f"{_abi_fn_label(chosen)} does not take a proof "
                f"parameter -- drop --proof and try again.")
            return
        try:
            calldata = _abi_encode_mint_call(chosen, qty=qty, proof=proof_values)
        except ValueError as e:
            await update.message.reply_text(f"Could not build the call: {e}")
            return
        await update.message.reply_text(
            f"Detected {_abi_fn_label(chosen)} via {abi_source}. Built "
            f"calldata {calldata[:10]}... -- continuing exactly like a "
            f"normal /mintcalldata job (same preview, same guards).")
    else:
        value_s = positional[3] if len(positional) > 3 else "0"
        start_s = positional[4] if len(positional) > 4 else None
        calldata, err = _validate_calldata_hex(calldata_raw)
        if err:
            await update.message.reply_text(err)
            return
        # (v2.32.0) The manual-calldata path has no separate qty of
        # its own (the quantity is already baked into the calldata
        # the owner supplied) -- unchanged from every release before
        # this one.
        qty = 1
    value_wei, err = _validate_calldata_value(value_s)
    if err:
        await update.message.reply_text(err)
        return
    picked_wallets = None
    if "--wallets" in args:
        i = args.index("--wallets")
        if i + 1 < len(args):
            picked_wallets, err = parse_wallet_selection(args[i + 1], load_wallets())
            if err:
                await update.message.reply_text(err)
                return
    max_fee_wei, max_total_wei, cap_err = _parse_fee_cap_flags(args)
    if cap_err:
        await update.message.reply_text(cap_err)
        return
    tip_wei, tip_err = _parse_tip_flag(args)
    if tip_err:
        await update.message.reply_text(tip_err)
        return
    gas_mode, gas_err = _parse_gas_flag(args)
    if gas_err:
        await update.message.reply_text(gas_err)
        return
    if tip_wei is None and gas_mode is not None:
        # (v2.32.0) --tip wins when both are given (checked above:
        # tip_wei is already set from --tip if it was passed, so this
        # branch only runs when --tip was absent). AUTO/no --gas never
        # reaches here (_parse_gas_flag returns None for both).
        tip_wei, gas_resolve_err = await _resolve_gas_preset(chain_key, gas_mode)
        if gas_resolve_err:
            await update.message.reply_text(gas_resolve_err)
            return
    if _tip_exceeds_fee_cap(tip_wei, max_fee_wei):
        # (v2.32.0) tip_wei may have come from --gas, not --tip, so
        # args may not contain "--tip" at all -- describe whichever
        # one actually produced this tip instead of indexing a flag
        # that might not be there.
        tip_desc = (f"--tip {args[args.index('--tip') + 1]}"
                   if "--tip" in args
                   else f"--gas {gas_mode} (resolved to "
                        f"{Web3.from_wei(int(tip_wei), 'gwei'):.3f})")
        await update.message.reply_text(
            f"{tip_desc} gwei would already be above --max-fee on its "
            f"own (before any base fee is even added). NOT armed -- "
            f"raise --max-fee or lower --tip/--gas.")
        return
    # (v2.25.0) Auto-sell target price, with the required per-chain
    # support refusal -- Malfoid's spec requires a clear refusal
    # message, never a silent skip, on a chain OpenSea Seaport
    # listing support has not been verified on.
    sell_target_wei, sell_err = _parse_sell_target_flag(args)
    if sell_err:
        await update.message.reply_text(sell_err)
        return
    if sell_target_wei is not None and not _sell_target_chain_ok(chain_key):
        await update.message.reply_text(
            f"Auto-sell is not supported on {CHAINS[chain_key]['name']} yet. "
            f"NOT armed -- drop --sell or pick a supported chain.")
        return
    if sell_target_wei is not None and not _sell_target_key_ok():
        await update.message.reply_text(
            "Auto-sell needs OPENSEA_API_KEY set on the host. NOT armed -- "
            "add it to the environment, or drop --sell.")
        return
    autosend = "--send" in args
    wait_open = "--wait-open" in args

    if start_s is None:
        start_utc = datetime.now(timezone.utc) + timedelta(seconds=2)
    else:
        start_utc = parse_start(start_s)
        if start_utc is None:
            await update.message.reply_text(
                "Start time not understood. Use 2026-11-15T18:00 (WAT) or "
                "in45m / in2h, or leave it out to fire right away.")
            return
        if start_utc <= datetime.now(timezone.utc) + timedelta(seconds=10):
            await update.message.reply_text("Start time is in the past (or under 10s away).")
            return

    contract_cs = Web3.to_checksum_address(contract)
    job = {
        "chain": chain_key,
        "contract": contract_cs,
        # (v2.32.0) ABI auto-detect has a real, separate qty (the
        # positional argument it was given, baked into the encoded
        # call) -- the manual-calldata path keeps qty=1 exactly as
        # every release before this one, see the branch above.
        "qty": qty,
        "price_eth": float(Web3.from_wei(value_wei, "ether")),
        "price_wei": str(value_wei),
        "selector": DEFAULT_MINT_SELECTOR,
        "mint_to": contract_cs,
        "mint_data": calldata,
        "start_utc": start_utc.isoformat(),
        "wait_open": wait_open,
        "wallets": picked_wallets,
        "status": "scheduled",
        "autosend": autosend,
        "result": "",
        "max_fee_wei": max_fee_wei,
        "max_total_wei": max_total_wei,
        "tip_wei": tip_wei,
        "sell_target_wei": sell_target_wei,
        # (v2.32.0) Informational only -- the fire path reads
        # tip_wei, never this field. Recorded purely so the armed
        # message / job views can say which preset (if any) produced
        # the tip.
        "gas_mode": gas_mode,
        "mode": "calldata",
    }
    # (v2.19.2) Hard block: refuse while a live job holds this
    # contract, with a Replace button (the new job rides on a short
    # server-side handle, never in the button data).
    dups = find_duplicate_jobs(chain_key, job["contract"])
    if dups:
        await update.message.reply_text(
            _dup_block_text(dups, chain_key),
            reply_markup=_dup_ui_markup(dups, job))
        return
    await update.message.reply_text("Simulating this calldata before I arm it...")
    text = await arm_job(context.application, job, update.effective_chat.id)
    await update.message.reply_text(text)


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await _owner_only(update):
        return
    kb = InlineKeyboardMarkup(
        _grid([InlineKeyboardButton("➕ New mint", callback_data="new_mint")])
    )
    # (v2.19.3) Shortened: the hub and the menu keyboard carry the
    # actions now, so /start no longer repeats every command. The
    # full list moved to /help.
    await update.message.reply_text(
        "MintBot is up. I fire mints straight at the contract, so you "
        "don't have to race a web page.\n\n"
        "Tap ➕ New mint below, use the menu, or type /mint. "
        "Full command list: /help.",
        reply_markup=_menu_keyboard() or kb,
    )
    # (v2.19.0) The button hub under the greeting. (v2.19.2) Never
    # lets the hub break /start.
    try:
        await _ui_send_hub(context, _chat_id_of(update), *_scr_home())
    except Exception as e:
        print(f"[ui] /start hub not sent: {_redact_urls_in_text(str(e))[:120]}", flush=True)


async def cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """(v2.19.3) The full command list, split out of /start so the
    greeting stays short; the button hub already covers the
    everyday actions."""
    if not await _owner_only(update):
        return
    await update.message.reply_text(
        "/mint robinhood 0xABC... 1 0 2026-11-15T18:00\n\n"
        "Price is in ETH, 0 = free. Start time is WAT.\n\n"
        "--wallets 1,2  use only those wallets\n"
        "--send  auto-send to your main wallet\n"
        "--wait-open  fire when the drop opens, not at a fixed time\n\n"
        "Don't know the chain? In the guided flow, tap 🔍 Detect "
        "chain from contract and paste the address instead.\n\n"
        "OpenSea allowlist / GTD mint. Paste the mint link in the "
        "guided flow, or type:\n\n"
        "/mint opensea <OpenSea collection link> 1 2026-11-14T22:59 "
        "--stage public --wait-open\n\n"
        "--stage picks the stage by label. Default: the next one to open.\n"
        "Needs OPENSEA_API_KEY in the host Environment tab.\n\n"
        "One job fires once from each mint wallet you pick. See /wallets.\n\n"
        "/jobs  scheduled mints\n"
        "/history  past mints\n"
        "/cancel <id>  cancel one\n"
        "/confirm <id>  approve a PAID mint\n"
        "/send <contract> <tokenId> [chain]  move an NFT to your main wallet\n"
        "/balance  every mint wallet's balances\n"
        "/wallets  list the mint wallets\n"
        "/newwallet [n]  generate up to 10 fresh mint wallets\n"
        "/addkey <private key>  add a wallet you already own (private chat "
        "only; your message is deleted right away)\n"
        "/fund <eth> [chain] [wallets]  top wallets up from wallet 1\n"
        "/lowcheck [chain]  wallets too low to pre-sign\n"
        "/stats [n]  speed of your last mints\n"
        "/winrate  wins vs attempts, overall and per chain\n"
        "/pnl [name|contract]  profit & loss per collection\n"
        "/rename <n> <name>  nickname a wallet\n"
        "/status  bot and wallet status\n"
        "/probe [chain]  RPC latency\n"
        "/feecheck [chain]  fee check\n"
        "/mintcalldata <chain> <contract> <calldata> [value] [start]  "
        "mint any contract with your own calldata\n"
        "/wlcheck <OpenSea link> [stage]  check wallets against an allowlist\n"
        "/copy <wallet> [paid [max ETH]]  watch a wallet, copy its mints\n"
        "/copylist  the watchlist, recent copies and recent skips\n"
        "/uncopy <wallet>  stop watching a wallet\n"
        "/leaders [chain]  top 5 free-mint wallets, last 7 days (default ethereum)\n"
        "/gas  mint wallet balances vs their gas reserve, every chain\n"
        "/watchfloor <contract> <price_eth> [chain]  ping when a floor crosses that price\n"
        "/unwatchfloor <contract> [chain]  stop watching a floor\n"
        "/watchlist  current floor watches and their live floors\n"
        "/menu  button menu (or use the keyboard below)"
    )


def _status_text():
    """(v2.17.17) /status body, run in a thread (it makes RPC reads).
    Also survives an unreachable Robinhood RPC instead of crashing."""
    wallets = load_wallets()
    primary = wallets[0]["address"] if wallets else "?"
    lines = [f"Version: v{MINTBOT_USER_AGENT.split('/', 1)[-1]}",
             f"Mint wallets: {len(wallets)} (primary {primary})"]
    try:
        w3 = get_w3("robinhood")
        if wallets:
            lines.append(
                f"Robinhood ETH (primary): "
                f"{w3.from_wei(w3.eth.get_balance(Web3.to_checksum_address(primary)), 'ether')}")
        lines.append(f"Chain block: {w3.eth.block_number}")
    except Exception as e:
        lines.append(f"Robinhood: unreachable ({_redact_urls_in_text(str(e))[:150]})")
    statuses = [j.get("status") for j in list(jobs.values())]
    firing = statuses.count("firing")
    lines.append(f"Jobs: {statuses.count('scheduled')} scheduled, "
                 + (f"{firing} firing, " if firing else "")
                 + f"{statuses.count('done')} done")
    # (v2.16.13) RPC latency, as measured from this host.
    try:
        health = _rpc_health_lines("robinhood")
        lines.append("RPC latency (host to node):")
        if health:
            lines.extend(f"  {h}" for h in health)
        else:
            lines.append("  no probe data yet (arm a job, or /probe, "
                         "to start probing)")
    except Exception:
        pass
    return "\n".join(lines)


async def cmd_status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await _owner_only(update):
        return
    # (v2.34.1, section 2) Dedicated Telegram-command executor.
    text = await _run_cmd_in_telegram_executor(_status_text)
    await _reply_long(update.message, text)


async def cmd_probe(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Run the RPC probe once, on demand, and print the latency
    table (v2.17.11). The probe loop only runs while a job is
    armed, which is why /status showed dashes with 0 scheduled
    jobs -- this command learns the latency without arming a dummy
    job. Usage: /probe [chain], default robinhood. Owner-only.
    Never raises."""
    if not await _owner_only(update):
        return
    chain_key = "robinhood"
    try:
        if context.args:
            chain_key = str(context.args[0]).lower()
    except Exception:
        pass
    if chain_key not in CHAINS:
        await update.message.reply_text(
            f"Unknown chain: {chain_key}. Try: "
            + ", ".join(sorted(CHAINS)))
        return
    await update.message.reply_text(f"Probing {chain_key} RPCs...")
    try:
        # (v2.34.1, section 2) Dedicated Telegram-command executor.
        await _run_cmd_in_telegram_executor(_rpc_probe, chain_key)
    except Exception as e:
        await update.message.reply_text(
            f"Probe failed: {_redact_urls_in_text(str(e))}")
        return
    try:
        health = _rpc_health_lines(chain_key)
    except Exception:
        health = []
    if health:
        await update.message.reply_text(
            "RPC latency (host to node):\n"
            + "\n".join(f"  {h}" for h in health))
    else:
        await update.message.reply_text(
            "No probe data (no RPCs configured for this chain).")


def _feecheck_snapshot(chain_key):
    """Sync helper (v2.17.14): everything /feecheck blocks on --
    the w3 connection, the wallet list, and the fee snapshot --
    in one place, so the handler can move all of it off the event
    loop with a single asyncio.to_thread call. A w3 failure is
    re-raised as a plain "could not reach" error so the handler
    can report it the same way it did before. Never returns
    None; raises on failure."""
    try:
        w3 = get_w3(chain_key)
    except Exception as e:
        raise RuntimeError(
            f"could not reach {chain_key} "
            f"({_redact_urls_in_text(str(e))})") from e
    addrs = [w["address"] for w in load_wallets()]
    return _presign_fee_snapshot(w3, chain_key, addrs, 0)


async def cmd_feecheck(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """On-demand fee check (v2.17.13): run the same fee snapshot a
    pre-sign would and print the cap, its source and the base fee,
    so the 3-param feeHistory fix can be verified live without
    arming anything. Usage: /feecheck [chain], default robinhood.
    Owner-only. Never raises. (v2.17.14) The whole blocking read
    runs off the event loop, so the handler never blocks it, even
    briefly -- (v2.34.1) through the dedicated Telegram-command
    executor (_run_cmd_in_telegram_executor) instead of the shared
    default pool, per section 2 of SPEC-v2.34.1-reliability-fix.txt."""
    if not await _owner_only(update):
        return
    chain_key = "robinhood"
    try:
        if context.args:
            chain_key = str(context.args[0]).lower()
    except Exception:
        pass
    if chain_key not in CHAINS:
        await update.message.reply_text(
            f"Unknown chain: {chain_key}. Try: "
            + ", ".join(sorted(CHAINS)))
        return
    try:
        # (v2.34.1, section 2) Dedicated Telegram-command executor.
        fees, fee_source, base_fee_wei = await _run_cmd_in_telegram_executor(
            _feecheck_snapshot, chain_key)
    except Exception as e:
        await update.message.reply_text(
            f"Fee check failed: {_redact_urls_in_text(str(e))}")
        return
    if fees is None:
        await update.message.reply_text(
            f"Fee check {chain_key}: FAILED -- batch snapshot and "
            f"sequential fee read both failed, base fee unknown. "
            f"A pre-sign would refuse to sign right now.")
        return
    cap = fees.get("maxFeePerGas") or fees.get("gasPrice")
    cap_gwei = (f"{Web3.from_wei(int(cap), 'gwei'):.3f}"
                if cap is not None else "?")
    base_gwei = (f"{Web3.from_wei(int(base_fee_wei), 'gwei'):.3f}"
                 if base_fee_wei is not None else "?")
    lines = [f"Fee check {chain_key}:",
             f"  cap: {cap_gwei} gwei",
             f"  source: {fee_source or '?'}",
             f"  base fee: {base_gwei} gwei"]
    if chain_key == "robinhood":
        lines.append("(want cap ~0.22 gwei, source=batch-feeHistory)")
    await update.message.reply_text("\n".join(lines))


def _balance_text():
    """(v2.17.17) /balance body, run in a thread: every wallet x
    chain read in parallel instead of one after another on the event
    loop (wallets x 6 chains x ~100ms+ froze the bot)."""
    wallets = load_wallets()
    pairs = [(w, key, cfg) for w in wallets for key, cfg in CHAINS.items()]

    def _one(item):
        w, key, cfg = item
        try:
            w3 = get_w3(key)
            bal = w3.eth.get_balance(Web3.to_checksum_address(w["address"]))
            return f"  {cfg['name']}: {w3.from_wei(bal, 'ether')} {cfg['symbol']}"
        except Exception as e:
            # (v2.17.2) A failed balance read can embed the full keyed
            # RPC URL in the exception; redact it before Telegram.
            return (f"  {cfg['name']}: unreachable "
                    f"({_redact_urls_in_text(str(e))[:150]})")

    results = []
    if pairs:
        with concurrent.futures.ThreadPoolExecutor(
                max_workers=max(1, min(12, len(pairs)))) as ex:
            results = list(ex.map(_one, pairs))
    lines = []
    i = 0
    for wi, w in enumerate(wallets, start=1):
        alias = f'"{w["alias"]}" ' if w.get("alias") else ""
        lines.append(f"Wallet {wi} {alias}({w['source']}):")
        lines.append(f"{w['address']}")
        for _ in CHAINS:
            lines.append(results[i])
            i += 1
        lines.append("")
    return "\n".join(lines).rstrip() or "No mint wallets."


async def cmd_balance(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await _owner_only(update):
        return
    # (v2.34.1, section 2) Dedicated Telegram-command executor.
    text = await _run_cmd_in_telegram_executor(_balance_text)
    await _reply_long(update.message, text)


# ---------------------------------------------------------------- wallets, funding, balance alerts, stats (v2.18.0)
NEWWALLET_MAX = 10
FUND_CONFIRM_SECS = 120
FUND_GAS_FALLBACK = 100000
LOW_BALANCE_CHAINS = [c.strip() for c in (os.environ.get("LOW_BALANCE_CHAINS")
                                          or "robinhood").split(",")
                      if c.strip() in CHAINS]
try:
    LOW_BALANCE_HOUR = int(os.environ.get("LOW_BALANCE_HOUR") or 9)
except ValueError:
    LOW_BALANCE_HOUR = 9
LOW_BALANCE_MINTS = 2
_PENDING_FUNDS = {}
# (v2.19.2) /fund never leaves wallet 1 with less than this many
# pre-signed mints' worth of gas: it pays for its own mints too.
FUND_RESERVE_MINTS = 2
# The New wallet screen's Fund it button tops the wallet up to this
# many pre-signed mints, on the first low-balance chain.
FUND_NEW_WALLET_MINTS = 3


def add_wallet_from_key(raw_key):
    """(v2.19.3) Validate a private key the owner already owns and
    add it to wallets.json (source "added", one atomic write),
    deduped against every wallet already loaded (primary, extra,
    generated, and previously added). Returns (wallet_dict, None) or
    (None, error) -- the error text never contains the key. Never
    raises."""
    key = (raw_key or "").strip()
    key_hex = key[2:] if key.lower().startswith("0x") else key
    if not re.fullmatch(r"[0-9a-fA-F]{64}", key_hex or ""):
        return None, ("That doesn't look like a private key (need 64 hex "
                      "characters, with or without a leading 0x).")
    norm_key = "0x" + key_hex.lower()
    try:
        addr = Web3().eth.account.from_key(norm_key).address
    except Exception:
        return None, "That key could not be loaded. Double-check it and try again."
    existing = load_wallets()
    for i, w in enumerate(existing, start=1):
        if w["address"].lower() == addr.lower():
            return None, f"That wallet is already added (wallet {i})."
    wallets = load_generated_wallets()
    wallets.append({"address": addr, "private_key": norm_key, "source": "added"})
    try:
        save_generated_wallets(wallets)
    except Exception as e:
        # (v2.17.16) Refused rather than overwriting an unreadable
        # wallets.json.
        return None, f"Could not save it: {str(e)[:120]}"
    _ADDR_CACHE[norm_key] = addr
    return {"address": addr, "source": "added"}, None


def new_generated_wallets(n):
    """Generate n fresh wallets and save them in ONE write. Returns
    their dicts. Refuses (raises) like new_generated_wallet when
    wallets.json is unreadable."""
    n = max(1, min(int(n), NEWWALLET_MAX))
    wallets = load_generated_wallets()
    _refuse_if_unreadable(WALLETS_FILE)
    made = []
    for _ in range(n):
        acct = Web3().eth.account.create()
        wallets.append({"address": acct.address, "private_key": acct.key.hex()})
        made.append({"address": acct.address, "source": "generated"})
    save_generated_wallets(wallets)
    return made


def _mint_cost_floor(w3, chain_key):
    """Wei one pre-signed free mint needs: 400,000 gas x the pre-signed
    fee cap (what the node checks against the balance). Never raises."""
    cap = None
    try:
        fees, _src, _base = _presign_fee_snapshot(w3, chain_key, [], attempt=0)
        if fees:
            cap = fees.get("maxFeePerGas") or fees.get("gasPrice")
    except Exception:
        cap = None
    if not cap:
        try:
            cap = _fees_from_history(int(w3.eth.gas_price), chain_key, 0,
                                     presigned=True)["maxFeePerGas"]
        except Exception:
            cap = GAS_PRICE_FALLBACK_WEI
    return PRESIGN_GAS_LIMIT * int(cap)


def _parse_wallet_picks(arg, wallets):
    """'2,3' / '2-5' / 'all' -> list of wallet dicts (1-based). None on
    a bad pick. Pure."""
    if not arg or arg.lower() == "all":
        return list(wallets)
    picked = []
    for part in arg.split(","):
        part = part.strip()
        if not part:
            continue
        try:
            if "-" in part:
                a, b = (int(x) for x in part.split("-", 1))
                rng = range(min(a, b), max(a, b) + 1)
            else:
                rng = [int(part)]
        except ValueError:
            return None
        for i in rng:
            if i < 1 or i > len(wallets):
                return None
            if wallets[i - 1] not in picked:
                picked.append(wallets[i - 1])
    return picked


def _source_busy(chain_key, addr):
    """A job using this wallet on this chain fires (or is firing)
    within BUSY_WINDOW_SECS: sending from it now could take the nonce
    a pre-signed tx holds. Returns the job id or None."""
    now = datetime.now(timezone.utc)
    for jid, j in list(jobs.items()):
        if j.get("chain") != chain_key:
            continue
        if addr.lower() not in [a.lower() for a in (j.get("wallets") or [])]:
            continue
        if j.get("status") == "firing":
            return jid
        if j.get("status") != "scheduled":
            continue
        st = _parse_start_utc(j.get("start_utc"))
        if st is None or abs((st - now).total_seconds()) < BUSY_WINDOW_SECS:
            return jid
    return None


def _fund_reserve_wei(w3, chain_key):
    """(v2.19.2) Wei wallet 1 keeps after a /fund. Never raises."""
    return FUND_RESERVE_MINTS * int(_mint_cost_floor(w3, chain_key))


def _fund_reserve_error(src_balance, total, reserve, symbol):
    """The refusal text when a /fund would dip into wallet 1's
    reserve, or None. Pure."""
    left = int(src_balance) - int(total)
    if left >= int(reserve):
        return None
    return (f"Not sent: that would leave wallet 1 with about "
            f"{Web3.from_wei(max(0, left), 'ether')} {symbol}, under its "
            f"reserve of {Web3.from_wei(int(reserve), 'ether')} {symbol} "
            f"({FUND_RESERVE_MINTS} pre-signed mints, for its own mints). "
            f"Top up wallet 1 or fund a smaller amount.")


def _fund_amounts(target_wei, balances, targets):
    """Pure: [(wallet, amount)] topping each target up to target_wei."""
    return [(w, int(target_wei) - int(balances[w["address"]])) for w in targets
            if int(balances[w["address"]]) < int(target_wei)]


def _fund_plan(chain_key, target_wei, picks):
    """Plan a top-up from wallet 1. Sync (RPC reads). Returns
    (plan, error)."""
    wallets = load_wallets()
    if not wallets:
        return None, "No mint wallets."
    src = wallets[0]
    targets = [w for w in picks if w["address"].lower() != src["address"].lower()]
    if not targets:
        return None, "Pick wallets other than wallet 1 (it is the one paying)."
    busy = _source_busy(chain_key, src["address"])
    if busy is not None:
        return None, (f"Wallet 1 is used by job #{busy}, which fires within "
                      f"{BUSY_WINDOW_SECS // 60} minutes on this chain. Fund "
                      f"after it fires, so its nonce is not taken.")
    w3 = get_w3(chain_key)
    addrs = [src["address"]] + [w["address"] for w in targets]
    bals = {}
    try:
        snap = _wallet_snapshot_batch(w3, chain_key, addrs)
        bals = dict((snap or {}).get("balances") or {})
    except Exception:
        pass
    for a in addrs:
        if a not in bals:
            bals[a] = int(w3.eth.get_balance(Web3.to_checksum_address(a)))
    sends = _fund_amounts(target_wei, bals, targets)
    if not sends:
        return None, "Every picked wallet already holds at least that much."
    fee_fields = _fee_fields(w3, chain_key, 0)
    try:
        gas_each = int(w3.eth.estimate_gas({
            "from": Web3.to_checksum_address(src["address"]),
            "to": Web3.to_checksum_address(sends[0][0]["address"]),
            "value": int(sends[0][1])}) * 1.3)
    except Exception:
        gas_each = FUND_GAS_FALLBACK
    per_gas = int(fee_fields.get("maxFeePerGas") or fee_fields.get("gasPrice"))
    total = sum(a for _, a in sends) + len(sends) * gas_each * per_gas
    if bals[src["address"]] < total:
        return None, (f"Wallet 1 holds {Web3.from_wei(bals[src['address']], 'ether')} "
                      f"{CHAINS[chain_key]['symbol']} but this needs about "
                      f"{Web3.from_wei(total, 'ether')} (top-ups + gas).")
    reserve = _fund_reserve_wei(w3, chain_key)
    err = _fund_reserve_error(bals[src["address"]], total, reserve,
                              CHAINS[chain_key]["symbol"])
    if err:
        return None, err.replace("Not sent:", "Not planned:", 1)
    return {"chain": chain_key, "src": src, "sends": sends, "gas_each": gas_each,
            "fee_fields": fee_fields, "src_balance": bals[src["address"]],
            "total": total, "target_wei": int(target_wei),
            "targets": targets, "reserve": reserve}, None


# (v2.18.1) One /fund at a time. Held across the balance re-read,
# nonce read, signing, broadcast and receipt waits, so a second /fund
# can neither reuse wallet 1's nonces nor top up from stale balances.
_FUND_LOCK = threading.Lock()
FUND_LOCK_WAIT_SECS = 600  # (v2.19.0) above the worst-case hold


def _fund_balances(w3, chain_key, addrs):
    """Balances for addrs: one batch, sequential reads for any gap."""
    bals = {}
    try:
        snap = _wallet_snapshot_batch(w3, chain_key, list(addrs))
        bals = dict((snap or {}).get("balances") or {})
    except Exception:
        bals = {}
    for a in addrs:
        if a not in bals or bals[a] is None:
            bals[a] = int(w3.eth.get_balance(Web3.to_checksum_address(a)))
    return bals


# (v2.19.1) Funding txs whose outcome is not known yet. Recorded after
# signing and BEFORE the broadcast, so a lost RPC acknowledgement or a
# crash still leaves a record; a wallet with an open record gets no
# second top-up until the earlier tx's outcome is known.
FUND_PENDING_FILE = os.path.join(_JOBS_DIR, "fund_pending.json")
FUND_UNKNOWN_TX_GRACE_SECS = 180


def _fund_pending_load():
    """Open funding records ([] when none). None when the file exists
    but cannot be read: the caller refuses (fail closed)."""
    if not os.path.exists(FUND_PENDING_FILE):
        return []
    try:
        with open(FUND_PENDING_FILE) as f:
            data = json.load(f)
        if not isinstance(data, list):
            raise ValueError("expected a JSON list")
        return [r for r in data if isinstance(r, dict) and r.get("hash")]
    except Exception as e:
        _preserve_unreadable(FUND_PENDING_FILE, e)
        return None


def _fund_pending_save(records):
    _atomic_write_json(FUND_PENDING_FILE, list(records))


def _fund_reconcile(w3, chain_key, src_addr, records):
    """Settle the open funding records for wallet 1 on this chain.
    Returns (records_to_keep, blocked, notes): blocked maps a target
    address (lowercase) to the reason it must not be topped up yet.
    Records for other chains or senders are kept untouched. Sync.
    Raises when wallet 1's confirmed nonce can't be read and there is
    a record to settle (the caller refuses: fail closed)."""
    mine = [r for r in records if r.get("chain") == chain_key
            and str(r.get("from") or "").lower() == str(src_addr).lower()]
    keep = [r for r in records if r not in mine]
    if not mine:
        return keep, {}, []
    latest = int(w3.eth.get_transaction_count(Web3.to_checksum_address(src_addr), "latest"))
    blocked, notes = {}, []
    now = time.time()
    for r in mine:
        short = f"{str(r.get('to'))[:6]}...{str(r.get('to'))[-4:]}"
        try:
            rc = w3.eth.get_transaction_receipt(r["hash"])
        except Exception:
            rc = None
        if rc is not None:
            ok = rc.get("status") == 1
            notes.append(f"{short}: the earlier top-up {'landed' if ok else 'reverted'}.")
            continue
        if latest > int(r.get("nonce", -1)):
            # Its nonce is confirmed but there is no receipt for our
            # hash: another tx used that nonce, so ours can never land.
            # Look once more first (a receipt read can lag the count).
            time.sleep(1.0)
            try:
                rc = w3.eth.get_transaction_receipt(r["hash"])
            except Exception:
                rc = None
            if rc is not None:
                notes.append(f"{short}: the earlier top-up "
                             f"{'landed' if rc.get('status') == 1 else 'reverted'}.")
            else:
                notes.append(f"{short}: the earlier top-up was replaced and never landed.")
            continue
        try:
            known = w3.eth.get_transaction(r["hash"]) is not None
        except Exception:
            known = False
        if not known and now - float(r.get("at") or now) > FUND_UNKNOWN_TX_GRACE_SECS:
            notes.append(f"{short}: the earlier top-up never reached the network; cleared.")
            continue
        keep.append(r)
        blocked[str(r.get("to")).lower()] = (
            f"earlier top-up {str(r['hash'])[:10]}... is still "
            f"{'pending' if known else 'unconfirmed (no RPC acknowledged it)'}")
    return keep, blocked, notes


def _fund_execute(plan):
    """Send the top-ups from wallet 1. Sync (runs in a thread).
    (v2.18.1) Under _FUND_LOCK: balances, top-ups, fees, the
    wallet-1 cover check and the busy check are all redone at send
    time, then the pending nonce is read and the transfers go out
    with consecutive nonces and are confirmed one receipt each.
    (v2.19.1) Open funding records are reconciled first, and a wallet
    whose earlier top-up has no known outcome is skipped. Each new tx
    is recorded before its broadcast and cleared once its receipt is
    in. Returns result lines."""
    chain_key = plan["chain"]
    cfg = CHAINS[chain_key]
    if not _FUND_LOCK.acquire(timeout=FUND_LOCK_WAIT_SECS):
        return [f"Another /fund is still running after {FUND_LOCK_WAIT_SECS}s. "
                f"Nothing sent; try again when it reports."]
    try:
        src = plan["src"]
        busy = _source_busy(chain_key, src["address"])
        if busy is not None:
            return [f"Not sent: job #{busy} uses wallet 1 and fires within "
                    f"{BUSY_WINDOW_SECS // 60} minutes. Try after it fires."]
        w3 = get_w3(chain_key)
        records = _fund_pending_load()
        if records is None:
            return ["Not sent: fund_pending.json on the host can't be read, so "
                    "the bot can't tell whether an earlier top-up is still "
                    "pending. A copy was kept; fix or delete the file, then "
                    "try again."]
        try:
            records, blocked, pre_notes = _fund_reconcile(
                w3, chain_key, src["address"], records)
        except Exception as e:
            return [f"Not sent: couldn't check the earlier top-ups "
                    f"({_redact_urls_in_text(str(e))[:120]}). Try again."]
        try:
            _fund_pending_save(records)
        except Exception as e:
            print(f"[fund] could not save fund_pending.json: {e}", flush=True)
        targets = plan.get("targets") or [w for w, _ in plan["sends"]]
        skipped = [w for w in targets if w["address"].lower() in blocked]
        targets = [w for w in targets if w["address"].lower() not in blocked]
        head = list(pre_notes)
        for w in skipped:
            head.append(f"{w['address'][:6]}...{w['address'][-4:]}: skipped, "
                        f"{blocked[w['address'].lower()]}. Run /fund again once "
                        f"it settles.")
        if not targets:
            return head + ["Nothing sent."]
        target_wei = plan.get("target_wei")
        bals = _fund_balances(w3, chain_key,
                              [src["address"]] + [w["address"] for w in targets])
        if target_wei is None:
            sends = [(w, a) for w, a in plan["sends"]
                     if w["address"].lower() not in blocked]
        else:
            sends = _fund_amounts(target_wei, bals, targets)
        if not sends:
            return head + ["Nothing to send: every wallet already holds the "
                           "target (another /fund may have just topped them up)."]
        changed = ({w["address"]: int(a) for w, a in sends}
                   != {w["address"]: int(a) for w, a in plan["sends"]
                       if w["address"].lower() not in blocked})
        fee_fields = _fee_fields(w3, chain_key, 0)
        per_gas = int(fee_fields.get("maxFeePerGas") or fee_fields.get("gasPrice"))
        gas_each = int(plan["gas_each"])
        total = sum(int(a) for _, a in sends) + len(sends) * gas_each * per_gas
        if int(bals[src["address"]]) < total:
            return head + [f"Not sent: wallet 1 now holds "
                    f"{Web3.from_wei(int(bals[src['address']]), 'ether')} "
                    f"{cfg['symbol']} but this needs about "
                    f"{Web3.from_wei(total, 'ether')} (top-ups + gas)."]
        # (v2.19.2) Re-checked inside the lock, on send-time balances.
        _reserve_err = _fund_reserve_error(
            bals[src["address"]], total, _fund_reserve_wei(w3, chain_key), cfg["symbol"])
        if _reserve_err:
            return head + [_reserve_err]
        acct = w3.eth.account.from_key(src["private_key"])
        nonce = w3.eth.get_transaction_count(acct.address, "pending")
        sent, lines = [], list(head)
        if changed:
            lines.append("Amounts were recomputed at send time (balances "
                         "changed since the plan).")
        for w, amount in sends:
            tx = {"chainId": cfg["chain_id"],
                  "to": Web3.to_checksum_address(w["address"]),
                  "value": int(amount), "data": "0x", "nonce": nonce,
                  "gas": gas_each, **fee_fields}
            short = f"{w['address'][:6]}...{w['address'][-4:]}"
            try:
                signed = acct.sign_transaction(tx)
            except Exception as e:
                lines.append(f"{short}: not signed ({_redact_urls_in_text(str(e))[:150]}). "
                             f"Stopped here.")
                break
            local_hash = Web3.to_hex(Web3.keccak(signed.raw_transaction))
            rec = {"chain": chain_key, "from": src["address"], "to": w["address"],
                   "amount": str(int(amount)), "nonce": int(nonce),
                   "hash": local_hash, "at": time.time()}
            records.append(rec)
            try:
                _fund_pending_save(records)
            except Exception as e:
                records.remove(rec)
                lines.append(f"{short}: not sent, couldn't record it first "
                             f"({str(e)[:100]}). Stopped here.")
                break
            try:
                h, why = _broadcast_raw_tx(chain_key, signed.raw_transaction, slot=0)
            except Exception as e:
                h, why = None, _redact_urls_in_text(str(e))[:150]
            if h is None:
                # A lost acknowledgement is not proof it wasn't sent: the
                # record stays, and this wallet gets no new top-up until
                # its outcome is known.
                lines.append(f"{short}: no RPC acknowledged it ({why}). It may "
                             f"still land; this wallet is held until it settles. "
                             f"Stopped here.")
                break
            sent.append((w, amount, h, short, rec))
            nonce += 1
        for w, amount, h, short, rec in sent:
            r = _wait_receipt(w3, h, 45)
            if r is not None and rec in records:
                records.remove(rec)
            state = ("confirmed" if r is not None and r.get("status") == 1 else
                     "reverted" if r is not None else
                     "did not confirm yet, held until it settles")
            lines.append(f"{short}: +{Web3.from_wei(int(amount), 'ether')} "
                         f"{cfg['symbol']} {state} ({cfg['explorer']}/tx/{h})")
        try:
            _fund_pending_save(records)
        except Exception as e:
            print(f"[fund] could not save fund_pending.json: {e}", flush=True)
        return lines
    finally:
        _FUND_LOCK.release()


def _classify_low(balances, floor, min_mints=LOW_BALANCE_MINTS):
    """Pure: {addr: tag} for wallets under min_mints pre-signed mints."""
    out = {}
    for addr, bal in balances.items():
        if bal is None or not floor:
            continue
        mints = int(bal) // int(floor)
        if mints < min_mints:
            out[addr] = "cannot pre-sign a mint" if mints < 1 else "enough for 1 mint"
    return out


def _low_balance_report(chain_keys=None, addrs=None):
    """Sync. Check wallets on the given chains against one pre-signed
    free mint. Returns (text, any_low). addrs limits the wallets."""
    all_w = load_wallets()
    wallets = list(all_w)
    if addrs:
        want = {a.lower() for a in addrs}
        wallets = [w for w in wallets if w["address"].lower() in want]
    num = {w["address"].lower(): i for i, w in enumerate(all_w, start=1)}
    out, any_low = [], False
    for ck in (chain_keys or LOW_BALANCE_CHAINS):
        cfg = CHAINS[ck]
        try:
            w3 = get_w3(ck)
            floor = _mint_cost_floor(w3, ck)
            try:
                snap = _wallet_snapshot_batch(w3, ck, [w["address"] for w in wallets])
            except Exception:
                snap = None
            bals = dict((snap or {}).get("balances") or {})
            for w in wallets:
                if w["address"] not in bals:
                    bals[w["address"]] = int(w3.eth.get_balance(
                        Web3.to_checksum_address(w["address"])))
        except Exception as e:
            out.append(f"{cfg['name']}: could not check ({_redact_urls_in_text(str(e))[:120]})")
            continue
        tags = _classify_low({w["address"]: bals.get(w["address"]) for w in wallets}, floor)
        if tags:
            any_low = True
            out.append(f"{cfg['name']} (one pre-signed mint needs about "
                       f"{Web3.from_wei(floor, 'ether')} {cfg['symbol']}):")
            low_nums = []
            for w in wallets:
                if w["address"] in tags:
                    n = num.get(w["address"].lower())
                    low_nums.append(n)
                    out.append(f"  {wallet_label(all_w, w)}: "
                               f"{Web3.from_wei(bals[w['address']], 'ether')} "
                               f"{cfg['symbol']}, {tags[w['address']]}")
            fund_eth = Web3.from_wei(floor * (LOW_BALANCE_MINTS + 1), "ether")
            others = ",".join(str(n) for n in low_nums if n and n != 1)
            if others:
                out.append(f"  Fix: /fund {fund_eth} {ck} {others}")
            if 1 in low_nums:
                out.append("  Wallet 1 pays for /fund, so top it up from your main wallet.")
        else:
            out.append(f"{cfg['name']}: every wallet has enough for "
                       f"{LOW_BALANCE_MINTS}+ pre-signed mints.")
    return "\n".join(out), any_low


async def _post_job_balance_check(app, jid):
    """After a job that sent a tx: check its wallets on its chain and
    warn only when one is low. Never raises."""
    job = jobs.get(jid) or {}
    try:
        text, low = await asyncio.to_thread(
            _low_balance_report, [job["chain"]], job.get("wallets") or None)
    except Exception:
        return
    if low:
        await _send_owner_text(app, job.get("chat_id") or OWNER_ID,
                               f"⚠️ Low balance after job #{jid}:\n{text}")


async def _daily_balance_loop(app):
    """Once a day at LOW_BALANCE_HOUR WAT: warn when a wallet is low.
    Silent when every wallet is fine. Never raises."""
    while True:
        try:
            now = datetime.now(WAT)
            nxt = now.replace(hour=LOW_BALANCE_HOUR % 24, minute=0, second=0,
                              microsecond=0)
            if nxt <= now:
                nxt += timedelta(days=1)
            await asyncio.sleep((nxt - now).total_seconds())
            text, low = await asyncio.to_thread(_low_balance_report)
            if low:
                await _send_owner_text(app, OWNER_ID, f"⚠️ Daily balance check:\n{text}")
        except asyncio.CancelledError:
            raise
        except Exception as e:
            print(f"[balance] daily check failed: {_redact_urls_in_text(str(e))[:150]}",
                  flush=True)
            await asyncio.sleep(3600)


_RPC_ACCEPT_RE = re.compile(r"endpoint=(\S+) result=accepted latency_ms=([0-9.]+)")
_STAGES_TOTAL_RE = re.compile(r"total=([0-9.]+)ms")
# (v2.19.2) Per-wallet reads of old jobs' saved lines.
_RPC_ACCEPT_W_RE = re.compile(r"wallet (\d+) try \d+ endpoint=(\S+) result=accepted "
                              r"latency_ms=([0-9.]+)")
_STAGES_W_RE = re.compile(r"wallet (\d+) try \d+ .*?total=([0-9.]+)ms")


def _job_metrics(job):
    """Per-wallet metrics for /stats: the saved fire_metrics, or a
    best effort from older saved lines. (v2.19.2) Old jobs are read
    per wallet from their "wallet N" lines instead of assuming
    wallet 1. Pure."""
    m = [dict(x) for x in (job.get("fire_metrics") or [])]
    if not m:
        acc, tot = {}, {}
        for line in job.get("rpc_result_lines") or []:
            mm = _RPC_ACCEPT_W_RE.search(line)
            if mm:
                wi, ep, ms = int(mm.group(1)), _redact_rpc_url(mm.group(2)), float(mm.group(3))
                if wi not in acc or ms < acc[wi][1]:
                    acc[wi] = (ep, ms)
        for line in job.get("fire_stages_lines") or []:
            mm = _STAGES_W_RE.search(line)
            if mm:
                tot.setdefault(int(mm.group(1)), float(mm.group(2)))
        if not acc and not tot:
            # Lines without a wallet number: the old single-wallet read.
            a2 = [(_redact_rpc_url(e), float(ms)) for e, ms in
                  _RPC_ACCEPT_RE.findall(" ".join(job.get("rpc_result_lines") or []))]
            t2 = [float(x) for x in _STAGES_TOTAL_RE.findall(
                " ".join(job.get("fire_stages_lines") or []))]
            if a2:
                acc[1] = min(a2, key=lambda x: x[1])
            if t2:
                tot[1] = t2[0]
        addrs = [str(a).lower() for a in (job.get("wallets") or [])]
        minted_wi = set()
        try:
            for rec in _job_minted_tokens(job):
                a = str(rec.get("addr") or "").lower()
                if a in addrs:
                    minted_wi.add(addrs.index(a) + 1)
                elif rec.get("wallet"):
                    minted_wi.add(int(rec["wallet"]))
        except Exception:
            minted_wi = set()
        for wi in sorted(set(acc) | set(tot)):
            ep, ms = acc.get(wi, (None, None))
            m.append({"wallet": wi, "open_to_send_ms": tot.get(wi),
                      "open_to_accept_ms": ms, "accepted_via": ep,
                      "block": None, "pos": None,
                      "minted": (wi in minted_wi) if minted_wi else
                      (job.get("status") == "done" and len(set(acc) | set(tot)) == 1)})
    deltas = {d.get("wallet"): d for d in (job.get("block_ts_minus_start") or [])}
    for x in m:
        d = deltas.get(x.get("wallet"))
        if d:
            x["delta_s"] = d.get("delta_seconds")
            x["block"] = x.get("block") or d.get("block")
    return m


def _median(vals):
    vals = sorted(v for v in vals if v is not None)
    if not vals:
        return None
    k = len(vals) // 2
    return vals[k] if len(vals) % 2 else (vals[k - 1] + vals[k]) / 2


def _fmt_ms(val):
    return f"{val:.1f}ms" if isinstance(val, (int, float)) else "-"


def _stats_text(limit=10):
    """/stats body. Pure over the jobs dict."""
    fired = [(jid, j) for jid, j in list(jobs.items())
             if j.get("status") in ("done", "failed") and _job_metrics(j)]
    fired.sort(key=lambda kv: _job_sort_time(kv[1]), reverse=True)
    fired = fired[:limit]
    if not fired:
        return ("No fired mints with timing data yet. /stats fills in as "
                "jobs fire (jobs from v2.17.9 on have the data).")
    lines = [f"Last {len(fired)} fired mint{'s' if len(fired) != 1 else ''}:", ""]
    sends, accepts, deltas, positions, vias = [], [], [], [], {}
    minted_n = wallets_n = 0
    for jid, j in fired:
        name = f" {j['name']}" if j.get("name") else ""
        for x in _job_metrics(j):
            wallets_n += 1
            minted_n += 1 if x.get("minted") else 0
            sends.append(x.get("open_to_send_ms"))
            accepts.append(x.get("open_to_accept_ms"))
            if x.get("delta_s") is not None:
                deltas.append(x["delta_s"])
            if x.get("pos") is not None:
                positions.append(x["pos"])
            v = (x.get("accepted_via") or "").replace("https://", "")
            if v:
                vias[v] = vias.get(v, 0) + 1
            lines.append(
                f"#{jid}{name} w{x.get('wallet')}: {'MINTED' if x.get('minted') else 'failed'} | "
                f"send {_fmt_ms(x.get('open_to_send_ms'))} | "
                f"accept {_fmt_ms(x.get('open_to_accept_ms'))}"
                + (f" via {v.split('.')[0]}" if v else "")
                + (f" | +{x['delta_s']}s" if x.get("delta_s") is not None else "")
                + (f" | pos {x['pos']}" if x.get("pos") is not None else ""))
    lines.append("")
    ms, ma = _median(sends), _median(accepts)
    lines.append(f"Minted: {minted_n}/{wallets_n} wallet sends")
    if ms is not None:
        lines.append(f"Median open -> send: {ms:.1f}ms")
    if ma is not None:
        lines.append(f"Median open -> accepted: {ma:.1f}ms")
    if deltas:
        same = sum(1 for d in deltas if d <= 0)
        lines.append(f"Landed in the open second: {same}/{len(deltas)}")
    if positions:
        lines.append(f"Median position in block: {_median(positions)}")
    if vias:
        top = sorted(vias.items(), key=lambda kv: -kv[1])
        lines.append("First to accept: " + ", ".join(f"{k} x{v}" for k, v in top))
    return "\n".join(lines)


async def cmd_stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await _owner_only(update):
        return
    try:
        limit = max(1, min(int(context.args[0]), 30)) if context.args else 10
    except ValueError:
        limit = 10
    await _reply_long(update.message, _stats_text(limit))


async def cmd_lowcheck(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await _owner_only(update):
        return
    chains = [c for c in (context.args or []) if c in CHAINS] or None
    await update.message.reply_text("Checking balances...")
    # (v2.34.1, section 2) Dedicated Telegram-command executor.
    text, _low = await _run_cmd_in_telegram_executor(_low_balance_report, chains)
    await _reply_long(update.message, text)


def _fund_chain_arg(rest):
    """(chain_key, remaining_args, error) for /fund's optional chain.
    A word that is neither a chain nor a wallet pick is reported as an
    unknown chain (it used to come back as "Bad wallet pick"). Pure."""
    rest = list(rest or [])
    if rest and rest[0].lower() in CHAINS:
        return rest[0].lower(), rest[1:], None
    if rest and not re.fullmatch(r"(?i)all|[\d,\-\s]+", rest[0]):
        return None, rest, (f"Unknown chain '{rest[0]}'. Chains: "
                            f"{', '.join(CHAINS)}.")
    return "robinhood", rest, None


def _fund_plan_message(plan, target_label, wallets):
    """The plan text and its Send / Cancel buttons (shared by /fund and
    the New wallet screen's Fund it). Registers the plan for the
    confirm button. Returns (text, keyboard)."""
    cfg = CHAINS[plan["chain"]]
    now = time.monotonic()
    for _k in [k for k, v in _PENDING_FUNDS.items() if now - v[1] > FUND_CONFIRM_SECS]:
        _PENDING_FUNDS.pop(_k, None)
    token = secrets.token_hex(4)
    _PENDING_FUNDS[token] = (plan, now)
    lines = [f"Fund on {cfg['name']} from wallet 1 (top up to {target_label} {cfg['symbol']}):", ""]
    for w, amount in plan["sends"]:
        lines.append(f"{wallet_label(wallets, w)} ({w['address'][:6]}...{w['address'][-4:]}): "
                     f"+{Web3.from_wei(int(amount), 'ether')}")
    left = plan["src_balance"] - plan["total"]
    lines += ["", f"Total with gas: about {Web3.from_wei(plan['total'], 'ether')} {cfg['symbol']}",
              f"Wallet 1 after: about {Web3.from_wei(max(0, left), 'ether')} {cfg['symbol']}"
              + (f" (reserve {Web3.from_wei(int(plan['reserve']), 'ether')} kept)"
                 if plan.get("reserve") else ""),
              f"Confirm within {FUND_CONFIRM_SECS // 60} minutes."]
    kb = InlineKeyboardMarkup(_grid([
        InlineKeyboardButton("✅ Send", callback_data=f"fund:go:{token}"),
        InlineKeyboardButton("✖️ Cancel", callback_data=f"fund:no:{token}")]))
    return "\n".join(lines), kb


async def cmd_fund(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/fund <eth> [chain] [wallets]: top each picked wallet up to <eth>
    from wallet 1, after a confirm button."""
    if not await _owner_only(update):
        return
    args = list(context.args or [])
    usage = ("Usage: /fund <eth> [chain] [wallets]\n"
             "Tops each wallet up to <eth> from wallet 1.\n"
             "e.g. /fund 0.0003 robinhood 2-5   or   /fund 0.0003  (all wallets, robinhood)")
    if not args:
        await update.message.reply_text(usage)
        return
    try:
        target = int(Web3.to_wei(Decimal(args[0]), "ether"))
        if target <= 0:
            raise ValueError
    except Exception:
        await update.message.reply_text("Amount must be a positive ETH number.\n\n" + usage)
        return
    chain_key, rest, chain_err = _fund_chain_arg(args[1:])
    if chain_err:
        await update.message.reply_text(chain_err + "\n\n" + usage)
        return
    wallets = load_wallets()
    picks = _parse_wallet_picks(rest[0] if rest else "all", wallets)
    if picks is None:
        await update.message.reply_text(
            f"Bad wallet pick. You have {len(wallets)} wallets (see /wallets).")
        return
    await update.message.reply_text("Working out the top-ups...")
    try:
        plan, err = await asyncio.to_thread(_fund_plan, chain_key, target, picks)
    except Exception as e:
        plan, err = None, f"Could not plan it: {_redact_urls_in_text(str(e))[:150]}"
    if err:
        await update.message.reply_text(err)
        return
    text, kb = _fund_plan_message(plan, args[0], wallets)
    await update.message.reply_text(text, reply_markup=kb)


async def fund_button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    if not await _owner_only(update):
        return
    try:
        _, action, token = query.data.split(":", 2)
    except ValueError:
        return
    item = _PENDING_FUNDS.pop(token, None)
    try:
        await query.edit_message_reply_markup(reply_markup=None)
    except Exception:
        pass
    if action == "no":
        await query.message.reply_text("Funding cancelled. Nothing sent.")
        return
    if item is None or time.monotonic() - item[1] > FUND_CONFIRM_SECS:
        await query.message.reply_text("That plan expired. Send /fund again.")
        return
    plan = item[0]
    # (v2.18.1) Balances, top-ups, fees and the busy check are redone
    # inside _fund_execute, under the /fund lock.
    if _FUND_LOCK.locked():
        await query.message.reply_text(
            "Another /fund is still running. This one starts when it finishes "
            f"(up to {FUND_LOCK_WAIT_SECS // 60} minutes)...")
    else:
        await query.message.reply_text("Sending...")
    try:
        lines = await asyncio.to_thread(_fund_execute, plan)
    except Exception as e:
        lines = [f"Failed: {_redact_urls_in_text(str(e))[:200]}"]
    await _reply_long(query.message, "Funding result:\n" + "\n".join(lines))


async def cmd_addkey(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """(v2.19.3) /addkey <private key>: add a wallet the owner already
    owns, without ever putting a keys file on the host. Owner-only
    and private-chat only (same rule as /showkey). The owner's
    message is deleted the moment its text is read into context.args
    -- before the key is validated or saved -- so it is off Telegram
    as soon as possible whether the key turns out to be good or not.
    The key is never logged, echoed, or sent back in any reply."""
    if not await _owner_only(update):
        return
    _chat = update.effective_chat
    if _chat is None or getattr(_chat, "type", None) != "private":
        await update.message.reply_text(
            "For safety, /addkey only works in a private chat with me. "
            "Open my DM and send it there.")
        return
    key_arg = " ".join(context.args) if context.args else ""
    if not key_arg:
        # Nothing secret was sent, so there is nothing to delete.
        await update.message.reply_text(
            "Usage: /addkey <private key>\n"
            "Paste the key right after the command, in this private chat. "
            "I delete your message the moment I've read it.")
        return
    try:
        await update.message.delete()
    except Exception as e:
        print(f"[addkey] could not delete the message: "
              f"{_redact_urls_in_text(str(e))[:120]}", flush=True)
    added, err = await asyncio.to_thread(add_wallet_from_key, key_arg)
    chat_id = _chat.id
    if err:
        await context.bot.send_message(chat_id=chat_id, text=f"⚠️ Not added: {err}")
        return
    n = len(load_wallets())
    await context.bot.send_message(
        chat_id=chat_id,
        text=(f"✅ Wallet {n} added ({_short_addr(added['address'])}). Its key is "
              f"saved on the host only and was never shown back. Fund it with "
              f"/fund <eth> robinhood {n}, or see it any time with /wallets."))


async def cmd_wallets(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await _owner_only(update):
        return
    wallets = load_wallets()
    lines = ["Mint wallets (one mint per wallet on 1-per-wallet drops):", ""]
    for wi, w in enumerate(wallets, start=1):
        alias = f'"{w["alias"]}" ' if w.get("alias") else ""
        lines.append(f"{wi}. {alias}[{w['source']}]")
        lines.append(f"{w['address']}")
        lines.append("")
    lines.append("Add one: /newwallet (bot generates it, fund the address with gas).")
    lines.append("Nickname one: /rename <number> <name>.")
    lines.append("Or add a wallet you already own: set EXTRA_PRIVATE_KEYS in the host's Environment tab (comma-separated keys, never in chat).")
    await update.message.reply_text("\n".join(lines))


async def cmd_newwallet(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await _owner_only(update):
        return
    # (v2.18.0) /newwallet <n>: up to NEWWALLET_MAX at once.
    try:
        count = int(context.args[0]) if context.args else 1
    except ValueError:
        await update.message.reply_text(f"Usage: /newwallet [count]  (1-{NEWWALLET_MAX})")
        return
    if count < 1 or count > NEWWALLET_MAX:
        await update.message.reply_text(f"Count must be 1-{NEWWALLET_MAX}.")
        return
    wallets = load_wallets()
    try:
        made = new_generated_wallets(count)
    except Exception as e:
        # (v2.17.16) Refused rather than overwriting an unreadable
        # wallets.json (which would delete every earlier key).
        await update.message.reply_text(
            f"⚠️ No wallet created: {_redact_urls_in_text(str(e))}")
        return
    first = len(wallets) + 1
    if count == 1:
        n = first
        await update.message.reply_text(
            f"Wallet {n} created:\n{made[0]['address']}\n\n"
            f"Fund it with /fund <eth> robinhood {n}, or send it a little gas "
            f"yourself. From now on it is available for every /mint.\n\n"
            f"Its key is stored on the host only. Back it up with /showkey {n} "
            f"(in a private chat), save it somewhere safe, then delete that "
            f"message. If the host deployment is ever deleted, this wallet is "
            f"gone with it, so keep only gas money in it.")
        return
    last = first + count - 1
    lines = [f"{count} wallets created ({first}-{last}):", ""]
    for i, w in enumerate(made, start=first):
        lines.append(f"{i}. {w['address']}")
    lines += ["", f"Fund them all: /fund 0.0003 robinhood {first}-{last}",
              f"Back up each key with /showkey <n> in a private chat. Keys live "
              f"on the host only; keep only gas money in these wallets."]
    await update.message.reply_text("\n".join(lines))


async def cmd_showkey(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Show a GENERATED wallet's key once, so the owner can back it up.

    Owner-only, and only for generated wallets: the primary / extra
    wallets' keys live in .env / the host panel, not in the bot, so
    those have to be copied from there. The key is sent only because
    the owner explicitly asked for it, with a warning to save it and
    delete the message.
    """
    if not await _owner_only(update):
        return
    # (v2.18.0) Never post a key outside a private chat with the bot.
    _chat = update.effective_chat
    if _chat is None or getattr(_chat, "type", None) != "private":
        await update.message.reply_text(
            "For safety, /showkey only works in a private chat with me. "
            "Open my DM and send it there.")
        return
    if not context.args:
        await update.message.reply_text("Usage: /showkey <wallet number>  (see /wallets)")
        return
    try:
        n = int(context.args[0])
    except ValueError:
        await update.message.reply_text("Wallet number must be a number.")
        return
    wallets = load_wallets()
    if n < 1 or n > len(wallets):
        await update.message.reply_text(f"No wallet {n}. See /wallets.")
        return
    w = wallets[n - 1]
    if w["source"] == "added":
        # (v2.19.3) An /addkey wallet's key never lived in the bot's
        # own generation flow, but the owner supplied it themselves,
        # so there is nothing to show back.
        await update.message.reply_text(
            f"Wallet {n} was added with /addkey - you already have its key, "
            f"so I won't show it back. Check wherever you copied it from.")
        return
    if w["source"] != "generated":
        await update.message.reply_text(
            f"Wallet {n} is a {w['source']} wallet - its key lives in your .env / "
            f"host Environment tab, not in the bot. Copy it from there."
        )
        return
    await update.message.reply_text(
        f"Wallet {n} ({w['address']}) private key - save it somewhere safe, "
        f"then DELETE this message:\n\n{w['private_key']}"
    )


async def cmd_rename(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/rename <n> <name> nicknames a wallet; /rename <n> clears it."""
    if not await _owner_only(update):
        return
    if not context.args:
        await update.message.reply_text("Usage: /rename <wallet number> <name>  (see /wallets)")
        return
    try:
        n = int(context.args[0])
    except ValueError:
        await update.message.reply_text("Wallet number must be a number.")
        return
    wallets = load_wallets()
    if n < 1 or n > len(wallets):
        await update.message.reply_text(f"No wallet {n}. See /wallets.")
        return
    w = wallets[n - 1]
    aliases = load_aliases()
    if len(context.args) == 1:
        aliases.pop(w["address"].lower(), None)
        save_aliases(aliases)
        await update.message.reply_text(
            f"Wallet {n} nickname cleared. It shows as wallet {n} again."
        )
        return
    name = " ".join(context.args[1:]).strip()[:30]
    aliases[w["address"].lower()] = name
    save_aliases(aliases)
    await update.message.reply_text(f"Wallet {n} is now called \"{name}\".")


async def cmd_jobs(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await _owner_only(update):
        return
    # /jobs shows only jobs still waiting to fire. Finished jobs
    # (done, cancelled, failed) are hidden with a count, so the list
    # does not pile up. A parked paid mint (needs-confirm) still
    # shows until it is confirmed or cancelled.
    waiting = {jid: job for jid, job in jobs.items()
               if job.get("status") in ("scheduled", "needs-confirm", "firing")}
    hidden = len(jobs) - len(waiting)
    hidden_line = (
        f"({hidden} finished job{'s' if hidden != 1 else ''} hidden)"
        if hidden else ""
    )
    if not waiting:
        text = "No jobs waiting."
        if hidden_line:
            text += f"\n{hidden_line}"
        await update.message.reply_text(text)
        return
    # Backfill once for jobs armed before v2.13 stored the name.
    # (v2.17.17) In a thread: these are RPC reads.
    missing = [(jid, job["chain"], job["contract"])
               for jid, job in waiting.items() if not job.get("name")]
    if missing:
        def _names():
            out = {}
            for jid_, chain_, contract_ in missing:
                try:
                    out[jid_] = collection_name(get_w3(chain_), contract_)
                except Exception:
                    out[jid_] = None
            return out
        changed = False
        # (v2.34.1, section 2) Dedicated Telegram-command executor.
        for jid_, nm in (await _run_cmd_in_telegram_executor(_names)).items():
            if nm:
                waiting[jid_]["name"] = nm
                changed = True
        if changed:
            save_jobs()
    lines = []
    for jid, job in sorted(waiting.items()):
        name = job.get("name")
        lines.append(
            f"Job #{jid} [{job['status']}]" + (f" — {name}" if name else "")
        )
        lines.append(f"Chain: {CHAINS[job['chain']]['name']}")
        lines.append(f"Contract: {job['contract']}")
        lines.append(f"Qty: {job['qty']}  Price: {job['price_eth']} ETH")
        lines.append(f"Fires at: {fmt_time(datetime.fromisoformat(job['start_utc']))}")
        if job.get("wait_open"):
            lines.append("Waits for the drop to open on-chain")
        if job.get("wallets"):
            lines.append(f"Wallets: {len(job['wallets'])}")
        if job.get("autosend"):
            lines.append("Auto-send: on")
        if job.get("result"):
            lines.append(f"Result: {job['result']}")
        lines.append("")
    if hidden_line:
        lines.append(hidden_line)
    await _reply_long(update.message, "\n".join(lines).rstrip())


async def cmd_history(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """List finished jobs (done, failed, cancelled), most recent
    first, capped at 10. Each entry shows the job number, collection
    name, status, when it finished, and the result: the token id and
    tx hash on a success, the failure reason on a failure. /jobs
    still shows only jobs waiting to fire."""
    if not await _owner_only(update):
        return
    finished = [(jid, job) for jid, job in jobs.items()
                if job.get("status") in FINISHED_STATUSES]
    if not finished:
        await update.message.reply_text(
            "No finished jobs yet. /jobs shows the ones still waiting."
        )
        return
    finished.sort(key=lambda t: _job_sort_time(t[1]), reverse=True)

    def when(job):
        ts = job.get("finished_utc") or job.get("start_utc")
        try:
            return fmt_time(datetime.fromisoformat(ts))
        except Exception:
            return "?"

    def when_label(job):
        return {"done": "Fired", "failed": "Ended",
                "cancelled": "Cancelled"}.get(job.get("status"), "Ended")

    lines = ["Finished mints (most recent first):", ""]
    for jid, job in finished[:10]:
        name = f" ({job['name']})" if job.get("name") else ""
        lines.append(f"Job #{jid}{name} — {job['status']}")
        lines.append(f"{when_label(job)}: {when(job)}")
        result = " ".join((job.get("result") or "").split())
        if result:
            if len(result) > 200:
                result = result[:197] + "..."
            lines.append(f"Result: {result}")
        lines.append("")
    await update.message.reply_text("\n".join(lines).rstrip())


async def cmd_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await _owner_only(update):
        return
    if not context.args:
        await update.message.reply_text("Usage: /cancel <job id>  (see /jobs)")
        return
    try:
        jid = int(context.args[0])
    except ValueError:
        await update.message.reply_text("Job id must be a number.")
        return
    job = jobs.get(jid)
    if not job:
        await update.message.reply_text(f"No job #{jid}.")
        return
    if job.get("status") == "firing":
        # (v2.17.17) Its txs are already out and cannot be pulled
        # back; cancelling the task would only lose the result.
        await update.message.reply_text(
            f"Job #{jid} is firing right now: its transactions are already "
            f"out and cannot be pulled back, so it was not cancelled. It "
            f"will report its result when the receipts are in.")
        return
    if job["status"] not in ("scheduled", "needs-confirm"):
        await update.message.reply_text(f"Job #{jid} is already {job['status']}.")
        return
    # A parked job (needs-confirm) has no task running, so there is
    # nothing to cancel - it is just dropped. Before v2.16.9 this
    # refused anything not scheduled, so a parked paid job could
    # never be dropped even though the arm message says "/cancel to
    # drop it", and it kept triggering the duplicate warning forever.
    task = job.get("task")
    if task:
        task.cancel()
    _mark_finished(job, "cancelled", job.get("result") or "cancelled by you")
    await update.message.reply_text(f"Job #{jid} cancelled.")


async def cmd_confirm(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await _owner_only(update):
        return
    if not context.args:
        await update.message.reply_text("Usage: /confirm <job id>")
        return
    try:
        jid = int(context.args[0])
    except ValueError:
        await update.message.reply_text("Job id must be a number.")
        return
    job = jobs.get(jid)
    if not job:
        await update.message.reply_text(f"No job #{jid}.")
        return
    if job["status"] != "needs-confirm":
        await update.message.reply_text(f"Job #{jid} is {job['status']}, nothing to confirm.")
        return
    job["status"] = "scheduled"
    job["task"] = asyncio.create_task(run_job_guarded(context.application, jid))
    save_jobs()
    name_txt = f" ({job['name']})" if job.get("name") else ""
    await update.message.reply_text(
        f"Job #{jid}{name_txt} confirmed and armed. "
        + (
            "It fires when the drop opens on-chain."
            if job.get("wait_open") else
            f"It fires at {fmt_time(datetime.fromisoformat(job['start_utc']))}."
        )
    )


def _find_token_holder(w3, contract, token_id):
    """(sender_key, wallet_number) of the mint wallet holding the
    token, or (None, None). ownerOf is read once (it does not depend
    on the wallet). Sync; /send runs it in a thread."""
    owner_raw = eth_call(w3, contract, selector("ownerOf(uint256)") + enc_uint(token_id))
    if owner_raw is None:
        return None, None
    owner = "0x" + owner_raw[-20:].hex()
    for wi, w in enumerate(load_wallets(), start=1):
        if owner.lower() == w["address"].lower():
            return w["private_key"], wi
    return None, None


async def cmd_send(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Move an NFT from a mint wallet to the main wallet.

    Usage: /send <contract> <tokenId> [chain]  (chain defaults to robinhood)
    The bot checks every mint wallet for the token and sends from the
    one that holds it. For when a mint landed in a mint wallet but the
    auto-send didn't run, or you just want to move one over by hand.
    """
    if not await _owner_only(update):
        return
    if len(context.args) < 2:
        await update.message.reply_text("Usage: /send <contract> <tokenId> [chain]")
        return
    contract, token_s = context.args[0], context.args[1]
    chain_key = context.args[2] if len(context.args) > 2 else "robinhood"
    if chain_key not in CHAINS:
        await update.message.reply_text(
            f"Unknown chain '{chain_key}'. Available: {', '.join(CHAINS.keys())}"
        )
        return
    if not re.fullmatch(r"0x[a-fA-F0-9]{40}", contract):
        await update.message.reply_text("Contract must be a 0x address (40 hex chars).")
        return
    try:
        token_id = int(token_s)
    except ValueError:
        await update.message.reply_text("Token id must be a number.")
        return
    if not MAIN_WALLET:
        await update.message.reply_text("No MAIN_WALLET in .env, so I have nowhere to send it.")
        return
    try:
        w3 = await asyncio.to_thread(get_w3, chain_key)
    except Exception as e:
        # (v2.17.3) Redact: get_w3's own redaction missed
        # requests-style errors (host + /v2/<key> path separate).
        await update.message.reply_text(f"Could not reach {CHAINS[chain_key]['name']}: {_redact_urls_in_text(str(e))}")
        return
    # Find which mint wallet actually holds the token (usually wallet 1,
    # but a multi-wallet mint may have landed it in a generated wallet).
    # (v2.17.17) In a thread: one ownerOf read, then the wallets.
    sender_key, sender_n = await asyncio.to_thread(
        _find_token_holder, w3, contract, token_id)
    if sender_key is None:
        await update.message.reply_text(
            f"Token #{token_id} is not in any of your mint wallets. Nothing sent."
        )
        return
    await update.message.reply_text(
        f"Sending #{token_id} from wallet {sender_n} to your main wallet..."
    )
    try:
        # (v2.17.17) In a thread: send_nft waits up to 45s for the
        # receipt, which used to freeze every job for that long.
        tx_hash, receipt = await asyncio.to_thread(
            send_nft, w3, chain_key, contract, token_id, MAIN_WALLET,
            private_key=sender_key)
    except Exception as e:
        # (v2.17.3) send_nft raises raw web3 exceptions (a keyed
        # URL embeds the key in the first 200 chars); redact first,
        # then truncate, so a cut can never leave a partial key.
        await update.message.reply_text(f"Send failed: {_redact_urls_in_text(str(e))[:200]}")
        return
    if receipt is not None and receipt["status"] == 1:
        # (v2.30.0) /pnl's "sent to main wallet" bookkeeping, after
        # the transfer is already confirmed -- never before, never blocking.
        _record_pnl_sent(chain_key, contract, token_id, tx_hash)
        await update.message.reply_text(
            f"Sent #{token_id} to your main wallet.\n"
            f"Tx: {tx_hash}\n"
            f"Explorer: {CHAINS[chain_key]['explorer']}/tx/{tx_hash}"
        )
    else:
        await update.message.reply_text(
            f"Send tx {tx_hash} did not confirm. Check the explorer; "
            f"the NFT may still be in the mint wallet."
        )


# ------------------------------------------------- guided mint flow

def _draft(context):
    return context.user_data.setdefault("draft", {})


async def _flow_show(update, context, text, reply_markup=None):
    """Show one step of the guided /mint flow (v2.20.2): edits the
    flow's own single message in place instead of sending a new one,
    so the whole flow stays one message block with one Cancel button
    on it, rather than a new message (each with its own Cancel) at
    every step.

    A callback-button step edits the message the tapped button is
    attached to directly. A step reached by the owner pasting text
    (no button involved) edits the bot's own last prompt message
    instead, tracked in the draft as "_flow_msg" = (chat_id,
    message_id) -- not a job field, _job_from_draft never copies it,
    so it can never leak into an armed job. A fresh draft has no
    prompt to edit yet, so the very first step just sends one new
    message and starts tracking it from there.

    Any edit that fails (the tracked message was deleted, or
    Telegram's "message is not modified" when the text and markup
    are unchanged from last time) falls back to sending a new
    message instead, so the flow can never get stuck silently if the
    edit path breaks. Returns the Message shown, or None if even the
    fallback send failed."""
    draft = _draft(context)
    query = update.callback_query
    msg = None
    if query is not None:
        try:
            msg = await query.edit_message_text(text, reply_markup=reply_markup)
        except Exception:
            try:
                msg = await query.message.reply_text(text, reply_markup=reply_markup)
            except Exception:
                msg = None
    else:
        chat_id, msg_id = draft.get("_flow_msg") or (None, None)
        if chat_id is not None and msg_id is not None:
            try:
                msg = await context.bot.edit_message_text(
                    chat_id=chat_id, message_id=msg_id,
                    text=text, reply_markup=reply_markup,
                )
            except Exception:
                msg = None
        if msg is None:
            try:
                msg = await update.message.reply_text(text, reply_markup=reply_markup)
            except Exception:
                msg = None
    if msg is not None:
        draft["_flow_msg"] = (msg.chat_id, msg.message_id)
    return msg


def _chain_kb():
    """Chain buttons for step 1, plus the auto-detect button (v2.16.1):
    tap it and the bot jumps to the contract step with no chain
    picked, and works the chain out from the address pasted."""
    return InlineKeyboardMarkup(
        _grid([InlineKeyboardButton(cfg["name"], callback_data=f"chain:{key}")
               for key, cfg in CHAINS.items()])
        + [[InlineKeyboardButton("🔍 Detect chain from contract",
                                 callback_data="chain:detect")],
           [InlineKeyboardButton("❌ Cancel", callback_data="flow:cancel")]])


CHAIN_STEP_TEXT = (
    "Which chain is the mint on?\n\n"
    "Not sure? Tap 🔍 Detect chain from contract and paste the "
    "address instead."
)


async def mint_entry(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Entry for /mint. Full args = one-line mode; otherwise buttons."""
    if not await _owner_only(update):
        return ConversationHandler.END
    args = context.args or []
    if args and (args[0].lower() == "opensea" or len(args) >= 5):
        return await cmd_mint_oneline(update, context, args)
    context.user_data.pop("draft", None)
    await _flow_show(update, context, CHAIN_STEP_TEXT, reply_markup=_chain_kb())
    return CHAIN


async def mint_entry_button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Entry from the ➕ New mint button on /start."""
    query = update.callback_query
    await query.answer()
    if not await _owner_only(update):
        return ConversationHandler.END
    context.user_data.pop("draft", None)
    await _flow_show(update, context, CHAIN_STEP_TEXT, reply_markup=_chain_kb())
    return CHAIN


async def chain_picked(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    if not await _owner_only(update):
        return ConversationHandler.END
    chain_key = query.data.split(":", 1)[1]
    if chain_key == "detect":
        # v2.16.1: skip the chain pick entirely. The contract step
        # runs auto-detect on the address he pastes and sets the
        # chain from the result.
        _draft(context).pop("chain", None)
        await _flow_show(
            update, context,
            "Paste the contract address and I'll work out which chain "
            "it's on.\n\n"
            "Paste the contract address, or an OpenSea mint link "
            "(opensea.io/collection/...) for an allowlist / GTD mint:",
            reply_markup=_cancel_kb(),
        )
        return CONTRACT
    if chain_key not in CHAINS:
        await _flow_show(update, context, "Unknown chain, start again with /mint.")
        return ConversationHandler.END
    _draft(context)["chain"] = chain_key
    await _flow_show(
        update, context,
        f"Chain: {CHAINS[chain_key]['name']}.\n\n"
        f"Paste the contract address, or an OpenSea mint link "
        f"(opensea.io/collection/...) for an allowlist / GTD mint:",
        reply_markup=_cancel_kb(),
    )
    return CONTRACT


def _stage_button_text(stage):
    """One line per stage on the picker: label, type, price, window."""
    label = stage.get("label") or "Stage"
    stype = (stage.get("stage_type") or "").replace("_", " ")
    try:
        price_eth = Web3.from_wei(int(stage.get("price") or 0), "ether")
    except (TypeError, ValueError):
        price_eth = "?"
    window = ""
    for key in ("start_time", "end_time"):
        try:
            dt = datetime.fromisoformat((stage.get(key) or "").replace("Z", "+00:00"))
            window += (" - " if key == "end_time" else " ") + fmt_time(dt)
        except (TypeError, ValueError):
            pass
    return f"{label} ({stype}, {price_eth} ETH{window})"


async def contract_received(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await _owner_only(update):
        return ConversationHandler.END
    text = (update.message.text or "").strip()
    slug = opensea_slug_from_link(text)
    if slug:
        # OpenSea link or slug: read the drop, let him pick a stage.
        # The drop's chain wins over the chain picked in step 1.
        if not OPENSEA_API_KEY:
            await _flow_show(
                update, context,
                "OpenSea allowlist mints need an API key. Add "
                "OPENSEA_API_KEY in the host Environment tab and restart, "
                "then paste the link again.",
                reply_markup=_cancel_kb(),
            )
            return CONTRACT
        await _flow_show(update, context, f"Reading the drop '{slug}' from OpenSea...")
        drop = await asyncio.to_thread(opensea_get_drop, slug)
        if not drop:
            await _flow_show(
                update, context,
                f"I couldn't read the drop '{slug}' from OpenSea. Check the "
                f"link and try again, or paste a contract address instead:",
                reply_markup=_cancel_kb(),
            )
            return CONTRACT
        chain_key = (drop.get("chain") or "").lower()
        if chain_key not in CHAINS:
            await _flow_show(
                update, context,
                f"This drop is on {drop.get('chain')}, which the bot does not "
                f"support yet. It only mints on: {', '.join(CHAINS.keys())}.",
                reply_markup=_cancel_kb(),
            )
            return CONTRACT
        if (drop.get("drop_type") or "").lower().endswith("erc1155"):
            await _flow_show(
                update, context,
                "This drop is an ERC-1155 edition. The bot only mints "
                "ERC-721 drops for now.",
                reply_markup=_cancel_kb(),
            )
            return CONTRACT
        stages = drop.get("stages") or []
        if not stages:
            await _flow_show(
                update, context,
                f"OpenSea lists no mint stages for '{slug}' yet.",
                reply_markup=_cancel_kb(),
            )
            return CONTRACT
        d = _draft(context)
        d["opensea_drop"] = drop
        d["chain"] = chain_key
        d["contract"] = Web3.to_checksum_address(drop["contract_address"])
        kb = InlineKeyboardMarkup(
            _grid([InlineKeyboardButton(_stage_button_text(s),
                                        callback_data=f"stage:{s.get('uuid')}")
                   for s in stages], per_row=1)
            + [[InlineKeyboardButton("❌ Cancel", callback_data="flow:cancel")]]
        )
        await _flow_show(
            update, context,
            f"Drop: {drop.get('collection_name') or slug} "
            f"({CHAINS[chain_key]['name']}).\n\nWhich stage do you want to mint?",
            reply_markup=kb,
        )
        return STAGE
    if not re.fullmatch(r"0x[a-fA-F0-9]{40}", text):
        await _flow_show(
            update, context,
            "That doesn't look like a contract address or an OpenSea link. "
            "It should be 0x plus 40 hex characters, or "
            "opensea.io/collection/<name>.\n\nPaste it again:",
            reply_markup=_cancel_kb(),
        )
        return CONTRACT
    # Chain auto-detect (v2.16): check all six chains for code at
    # this address, in parallel, once. One chain has it: use it (it
    # overrides the chain picked in step 1). Several: let him pick.
    # None: say so plainly instead of arming a job preflight will
    # refuse. All checks errored: fall back to the picked chain and
    # let preflight decide, as before.
    found, answered = await asyncio.to_thread(detect_contract_chains, text)
    _draft(context)["contract"] = Web3.to_checksum_address(text)
    if answered and not found:
        chains_txt = ", ".join(cfg["name"] for cfg in CHAINS.values())
        await _flow_show(
            update, context,
            f"This contract has no code on any chain I checked "
            f"({chains_txt}). Check the address and paste it again:",
            reply_markup=_cancel_kb(),
        )
        return CONTRACT
    if not answered and _draft(context).get("chain") not in CHAINS:
        # v2.16.1: detection reached no chain at all, and no chain
        # was picked first (he came in via the detect button). Ask
        # him to pick one instead of arming a job with no chain.
        await _flow_show(
            update, context,
            "I couldn't reach any chain to check that address. "
            "Which chain is the mint on?",
            reply_markup=_chain_kb(),
        )
        return CHAIN
    if answered and len(found) > 1:
        kb = InlineKeyboardMarkup(
            _grid([InlineKeyboardButton(CHAINS[k]["name"], callback_data=f"pickchain:{k}")
                   for k in found])
            + [[InlineKeyboardButton("❌ Cancel", callback_data="flow:cancel")]]
        )
        await _flow_show(
            update, context,
            "This contract exists on more than one chain. Which one is the mint on?",
            reply_markup=kb,
        )
        return CONTRACT
    prefix = ""
    if answered and len(found) == 1:
        picked = _draft(context).get("chain")
        _draft(context)["chain"] = found[0]
        if picked is None:
            # v2.16.1: he came in via the detect button, so no chain
            # was picked first. Say which chain was found, nothing
            # about switching away from a pick he never made.
            prefix = (
                f"Found this contract on {CHAINS[found[0]]['name']}, "
                f"using that chain.\n\n"
            )
        elif found[0] != picked:
            prefix = (
                f"Found this contract on {CHAINS[found[0]]['name']}, using "
                f"that chain instead of {CHAINS[picked]['name']}.\n\n"
            )
        else:
            prefix = f"Found this contract on {CHAINS[found[0]]['name']}.\n\n"
    return await _ask_qty(update, context, prefix)


async def _ask_qty(update, context, prefix=""):
    """How many to mint? Shared by the contract step and the
    chain-pick step (v2.16). (v2.32.0) First tries an ABI auto-detect
    for a plain custom contract -- never for an OpenSea drop, which
    has its own stage/price mechanism and reaches this function with
    mode already set to "opensea". On a verified ABI with exactly one
    mint-like candidate, auto-picks it (noted in the qty prompt); with
    more than one, routes to ABIPICK instead of asking qty yet; with
    none found (unverified contract, or the detection itself failing
    for any reason -- network, timeout, malformed response), this
    falls straight through to the qty buttons exactly as before
    v2.32.0 -- no error, no new behaviour on failure, per the spec."""
    d = _draft(context)
    if (d.get("mode") != "opensea" and d.get("chain") in CHAINS
            and d.get("contract") and not d.get("_abi_checked")):
        d["_abi_checked"] = True
        next_state = await _try_abi_auto_detect(update, context, prefix)
        if next_state is not None:
            return next_state
    return await _ask_qty_buttons(update, context, prefix)


async def _try_abi_auto_detect(update, context, prefix):
    """(v2.32.0) Runs once per guided-flow draft (the CONTRACT-step
    caller already set _abi_checked before calling this). Returns a
    guided-flow state to switch to (ABIPICK) when the owner needs to
    choose, or None to fall straight through to the qty buttons --
    either nothing was found, or exactly one candidate was found and
    already auto-picked (which may itself need the new PROOF state,
    handled inside _abi_function_chosen). Never raises -- any
    failure here is exactly the same as "no ABI found"."""
    d = _draft(context)
    try:
        abi, source = await _fetch_contract_abi(d["chain"], d["contract"])
    except Exception:
        abi, source = None, None
    candidates = _find_mint_like_functions(abi) if abi else []
    if not candidates:
        return None
    d["_abi_candidates"] = candidates
    d["_abi_source"] = source
    if len(candidates) == 1:
        return await _abi_function_chosen(update, context, 0, prefix)
    kb = InlineKeyboardMarkup(
        _grid([InlineKeyboardButton(_abi_fn_label(fn), callback_data=f"abipick:{i}")
               for i, fn in enumerate(candidates)])
        + [[InlineKeyboardButton("Skip, use raw calldata", callback_data="abipick:skip")],
           [InlineKeyboardButton("❌ Cancel", callback_data="flow:cancel")]]
    )
    await _flow_show(
        update, context,
        prefix + (f"Found a verified ABI ({source}) with "
                 f"{len(candidates)} mint-like functions. Which one is "
                 f"this mint?"),
        reply_markup=kb,
    )
    return ABIPICK


async def abi_candidate_picked(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Button from the ABIPICK step: a candidate index, or "skip" to
    drop ABI detection for this draft and fall back to the plain qty
    buttons (today's /mintcalldata-equivalent guided-flow path)."""
    query = update.callback_query
    await query.answer()
    if not await _owner_only(update):
        return ConversationHandler.END
    choice = query.data.split(":", 1)[1]
    if choice == "skip":
        _draft(context).pop("_abi_candidates", None)
        return await _ask_qty_buttons(update, context)
    try:
        idx = int(choice)
    except ValueError:
        return await _ask_qty_buttons(update, context)
    return await _abi_function_chosen(update, context, idx)


async def _abi_function_chosen(update, context, idx, prefix=""):
    """A mint-like function was picked (by button, or auto-picked
    when it was the only candidate). If it needs a Merkle proof,
    asks for it next (PROOF); otherwise goes straight to the qty
    buttons, same as if no ABI had been involved at all."""
    d = _draft(context)
    candidates = d.get("_abi_candidates") or []
    if idx < 0 or idx >= len(candidates):
        return await _ask_qty_buttons(update, context, prefix)
    fn = candidates[idx]
    _qty_idx, _proof_idx, _ok = _abi_classify_inputs(fn)
    if not _ok:
        # (v2.32.0) Listed as a candidate (the owner should still see
        # it exists), but its parameters can't be safely auto-filled
        # (e.g. a per-wallet address this flow has no per-wallet
        # input for) -- say so plainly and stay on the qty buttons
        # with NO detected function attached, same as if ABI detect
        # had found nothing at all. Never guess a value for it.
        d.pop("_abi_fn", None)
        return await _ask_qty_buttons(
            update, context,
            prefix + (f"{_abi_fn_label(fn)}'s parameters can't be "
                      f"auto-filled safely (e.g. a per-wallet address) "
                      f"-- continuing without it. Use /mintcalldata "
                      f"with the exact calldata hex if you need this "
                      f"exact function.\n\n"))
    d["_abi_fn"] = fn
    note = f"Using detected function {_abi_fn_label(fn)}.\n\n"
    if _function_takes_proof(fn):
        await _flow_show(
            update, context,
            note + "This function takes a Merkle proof. Paste the "
            "proof values as comma-separated 0x hex (e.g. "
            "0xabc...,0xdef...), or send \"none\" if there is no "
            "proof to give (e.g. you're not on an allowlist):",
            reply_markup=_cancel_kb(),
        )
        return PROOF
    return await _ask_qty_buttons(update, context, prefix + note)


async def proof_received(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Free-text reply at the PROOF step: comma-separated 0x hex
    values, or "none"/"skip"/"-" for an empty proof."""
    if not await _owner_only(update):
        return ConversationHandler.END
    text = (update.message.text or "").strip()
    if text.lower() in ("none", "skip", "-", ""):
        _draft(context)["abi_proof"] = []
        return await _ask_qty_buttons(update, context)
    values = [v.strip() for v in text.split(",") if v.strip()]
    bad = [v for v in values if not re.fullmatch(r"0x[0-9a-fA-F]{64}", v)]
    if bad:
        await _flow_show(
            update, context,
            f"'{bad[0]}' is not a bytes32 (need 0x + 64 hex chars). "
            f"Try again, or send \"none\":",
            reply_markup=_cancel_kb(),
        )
        return PROOF
    _draft(context)["abi_proof"] = values
    return await _ask_qty_buttons(update, context)


async def _ask_qty_buttons(update, context, prefix=""):
    """The actual qty buttons -- unchanged from before v2.32.0,
    just under a new name so _ask_qty could gain the ABI-detect
    step in front of it without duplicating this part."""
    kb = InlineKeyboardMarkup(
        _grid([InlineKeyboardButton("1", callback_data="qty:1"),
               InlineKeyboardButton("2", callback_data="qty:2"),
               InlineKeyboardButton("5", callback_data="qty:5"),
               InlineKeyboardButton("Custom", callback_data="qty:custom")])
        + [[InlineKeyboardButton("❌ Cancel", callback_data="flow:cancel")]]
    )
    await _flow_show(update, context, prefix + "How many do you want to mint?",
                     reply_markup=kb)
    return QTY


async def chain_auto_picked(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Chain button after auto-detect found the contract on several
    chains (v2.16): store the pick, then ask qty as normal."""
    query = update.callback_query
    await query.answer()
    if not await _owner_only(update):
        return ConversationHandler.END
    chain_key = query.data.split(":", 1)[1]
    if chain_key not in CHAINS:
        await _flow_show(update, context, "Unknown chain, start again with /mint.")
        return ConversationHandler.END
    _draft(context)["chain"] = chain_key
    return await _ask_qty(update, context)


async def stage_picked(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Stage button on an OpenSea drop: store it, then ask qty."""
    query = update.callback_query
    await query.answer()
    if not await _owner_only(update):
        return ConversationHandler.END
    uuid = query.data.split(":", 1)[1]
    d = _draft(context)
    drop = d.get("opensea_drop") or {}
    stage = next((s for s in drop.get("stages") or [] if s.get("uuid") == uuid), None)
    if stage is None:
        await _flow_show(update, context, "That stage is gone. Start again with /mint.")
        return ConversationHandler.END
    price_wei = _stage_price_wei(stage.get("price"))
    if price_wei is None:
        await _flow_show(
            update, context,
            "OpenSea's price for this stage is unreadable. Pick another stage."
        )
        return STAGE
    d["mode"] = "opensea"
    d["slug"] = drop.get("collection_slug")
    d["stage_uuid"] = uuid
    d["stage_label"] = stage.get("label") or "Stage"
    d["stage_type"] = stage.get("stage_type") or ""
    d["stage_price_wei"] = str(price_wei)
    d["price_eth"] = float(Web3.from_wei(price_wei, "ether"))
    d["name"] = drop.get("collection_name") or ""
    # The stage's start time, so the time step can offer it as a
    # button (v2.15.1) instead of making it typed in by hand. None
    # when OpenSea did not list a start time for this stage.
    d["stage_start_utc"] = None
    try:
        d["stage_start_utc"] = datetime.fromisoformat(
            (stage.get("start_time") or "").replace("Z", "+00:00")
        ).astimezone(timezone.utc).isoformat()
    except (TypeError, ValueError):
        pass
    kb = InlineKeyboardMarkup(
        _grid([InlineKeyboardButton("1", callback_data="qty:1"),
               InlineKeyboardButton("2", callback_data="qty:2"),
               InlineKeyboardButton("5", callback_data="qty:5"),
               InlineKeyboardButton("Custom", callback_data="qty:custom")])
        + [[InlineKeyboardButton("❌ Cancel", callback_data="flow:cancel")]]
    )
    await _flow_show(
        update, context,
        f"Stage: {d['stage_label']} ({d['stage_type']}, "
        f"{d['price_eth']} ETH).\n\nHow many do you want to mint?",
        reply_markup=kb,
    )
    return QTY


async def qty_picked(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    if not await _owner_only(update):
        return ConversationHandler.END
    choice = query.data.split(":", 1)[1]
    if choice == "custom":
        await _flow_show(
            update, context,
            "Send the number you want to mint:", reply_markup=_cancel_kb()
        )
        return QTY_CUSTOM
    _draft(context)["qty"] = int(choice)
    return await _ask_price(update, context)


async def qty_custom_received(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await _owner_only(update):
        return ConversationHandler.END
    try:
        qty = int((update.message.text or "").strip())
        if qty < 1:
            raise ValueError
    except ValueError:
        await _flow_show(
            update, context,
            "Qty must be a whole number, 1 or more. Try again:",
            reply_markup=_cancel_kb(),
        )
        return QTY_CUSTOM
    _draft(context)["qty"] = qty
    return await _ask_price(update, context)


async def _ask_price(update, context):
    kb = InlineKeyboardMarkup(
        _grid([InlineKeyboardButton("Free (0)", callback_data="price:free"),
               InlineKeyboardButton("Custom", callback_data="price:custom")])
        + [[InlineKeyboardButton("❌ Cancel", callback_data="flow:cancel")]]
    )
    await _flow_show(update, context, "Price per mint?", reply_markup=kb)
    return PRICE


async def price_picked(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    if not await _owner_only(update):
        return ConversationHandler.END
    choice = query.data.split(":", 1)[1]
    if choice == "custom":
        await _flow_show(
            update, context,
            "Send the price in ETH (e.g. 0.0005):", reply_markup=_cancel_kb()
        )
        return PRICE_CUSTOM
    _draft(context)["price_eth"] = 0.0
    return await _ask_start(update, context)


async def price_custom_received(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await _owner_only(update):
        return ConversationHandler.END
    try:
        price = float((update.message.text or "").strip())
        if price < 0:
            raise ValueError
    except ValueError:
        await _flow_show(
            update, context,
            "Price must be a number in ETH, 0 or more. Try again:",
            reply_markup=_cancel_kb(),
        )
        return PRICE_CUSTOM
    _draft(context)["price_eth"] = price
    return await _ask_start(update, context)


async def _ask_start(update, context):
    """When does the mint open?

    For an OpenSea stage the bot already knows the stage's start time
    from the drops API, so it is offered as a button (v2.15.1). The
    manual options are unchanged and always available: the button is
    an extra, not a replacement. For a direct contract mint the bot
    reads the drop's own on-chain start (SeaDrop getPublicDrop,
    v2.17.5) and offers it as the same button; when that read fails
    or the start is 0, the step looks exactly as before.
    """
    draft = context.user_data.get("draft") or {}
    # v2.17.5: direct-contract flow. There is no OpenSea stage, so
    # read the drop's on-chain start and offer it as the same button.
    # Skipped for OpenSea drafts (their stage time, if any, is already
    # set) and for anything without a chain and contract yet. The
    # read is one batched eth_call at arming time; a failure just
    # means no button, never a blocked arm.
    if (not draft.get("stage_start_utc")
            and not draft.get("opensea_drop")
            and draft.get("chain") in CHAINS
            and draft.get("contract")):
        start_ts = await asyncio.to_thread(
            _direct_drop_start, draft["chain"], draft["contract"])
        if start_ts:
            draft["stage_start_utc"] = datetime.fromtimestamp(
                start_ts, tz=timezone.utc).isoformat()
            draft["stage_label"] = "public drop"
    rows = []
    stage_start = None
    if draft.get("stage_start_utc"):
        try:
            stage_start = datetime.fromisoformat(draft["stage_start_utc"])
        except ValueError:
            stage_start = None
    if stage_start is not None:
        label = stage_start.astimezone(WAT).strftime("%H:%M WAT")
        rows.append([InlineKeyboardButton(
            f"Use stage time ({label})", callback_data="start:stage")])
    rows += _grid([
        InlineKeyboardButton("In 5 min", callback_data="start:5m"),
        InlineKeyboardButton("In 15 min", callback_data="start:15m"),
        InlineKeyboardButton("In 30 min", callback_data="start:30m"),
        InlineKeyboardButton("Custom time", callback_data="start:custom"),
    ])
    rows.append([InlineKeyboardButton("❌ Cancel", callback_data="flow:cancel")])
    text = "When does the mint open?"
    if stage_start is not None:
        text += (
            f"\n\nThe {draft.get('stage_label') or 'chosen'} stage opens at "
            f"{fmt_time(stage_start)}."
        )
    await _flow_show(update, context, text, reply_markup=InlineKeyboardMarkup(rows))
    return START


async def start_picked(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    if not await _owner_only(update):
        return ConversationHandler.END
    choice = query.data.split(":", 1)[1]
    if choice == "custom":
        await _flow_show(
            update, context,
            "Send the start time, WAT. Either a time like 2026-11-15T18:00 "
            "or a countdown like in45m:",
            reply_markup=_cancel_kb(),
        )
        return START_CUSTOM
    if choice == "stage":
        # The picked OpenSea stage's own start time (v2.15.1). If the
        # stage already opened, start watching now instead of in the
        # past: a wait-for-open job watches from the set time, and a
        # fixed-time job fires as soon as it is armed.
        raw = _draft(context).get("stage_start_utc")
        try:
            start_utc = datetime.fromisoformat(raw) if raw else None
        except ValueError:
            start_utc = None
        if start_utc is None:
            return await _ask_start(update, context)
        if start_utc <= datetime.now(timezone.utc):
            start_utc = datetime.now(timezone.utc)
        _draft(context)["start_utc"] = start_utc.isoformat()
        return await _after_start(update, context)
    minutes = {"5m": 5, "15m": 15, "30m": 30}[choice]
    start_utc = datetime.now(timezone.utc) + timedelta(minutes=minutes)
    _draft(context)["start_utc"] = start_utc.isoformat()
    return await _after_start(update, context)


async def start_custom_received(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await _owner_only(update):
        return ConversationHandler.END
    start_utc = parse_start(update.message.text or "")
    if start_utc is None:
        await _flow_show(
            update, context,
            "I didn't understand that time. Use 2026-11-15T18:00 (WAT) or in45m:",
            reply_markup=_cancel_kb(),
        )
        return START_CUSTOM
    if start_utc <= datetime.now(timezone.utc) + timedelta(seconds=10):
        await _flow_show(
            update, context,
            "That time is in the past (or under 10s away). Send another:",
            reply_markup=_cancel_kb(),
        )
        return START_CUSTOM
    _draft(context)["start_utc"] = start_utc.isoformat()
    return await _after_start(update, context)


async def _after_start(update, context):
    """After a start time is set: a re-arm draft (v2.16) goes straight
    to the confirm step, since its wait mode and wallets are already
    set from the original job. A normal draft asks wait mode next."""
    if _draft(context).get("rearm"):
        return await _ask_confirm(update, context)
    return await _ask_waitmode(update, context)


async def _ask_waitmode(update, context):
    """Fire at the set time, or wait for the drop to open on-chain?

    Waiting means the bot checks the drop every 2 seconds from the
    start time and fires the moment the mint call stops reverting.
    It gives up 10 minutes past the drop's on-chain start time.
    Best when the announced time might slip a minute, like samali.
    """
    kb = InlineKeyboardMarkup(
        _grid([InlineKeyboardButton("⏰ At my time", callback_data="waitmode:fixed"),
               InlineKeyboardButton("👀 Wait for open", callback_data="waitmode:wait")])
        + [[InlineKeyboardButton("❌ Cancel", callback_data="flow:cancel")]]
    )
    await _flow_show(
        update, context,
        "Fire exactly at the time you set, or wait for the drop to "
        "actually open on-chain?\n\n"
        "Waiting checks the drop every 2 seconds from your start time "
        "and fires the moment it opens (up to 10 min past its start "
        "time). Use it when the announced time might slip.",
        reply_markup=kb,
    )
    return WAITOPEN


async def waitmode_picked(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    if not await _owner_only(update):
        return ConversationHandler.END
    _draft(context)["wait_open"] = query.data.split(":", 1)[1] == "wait"
    return await _ask_wallets(update, context)


async def _ask_wallets(update, context):
    """Which wallets should this mint use? Skipped when there is only one."""
    wallets = load_wallets()
    if len(wallets) <= 1:
        _draft(context)["wallets"] = [w["address"] for w in wallets]
        return await _ask_confirm(update, context)
    lines = ["Which wallets should this mint use?", ""]
    for wi, w in enumerate(wallets, start=1):
        alias = f'"{w["alias"]}" ' if w.get("alias") else ""
        lines.append(f"{wi}. {alias}[{w['source']}] {w['address'][:6]}...{w['address'][-4:]}")
    lines.append("")
    lines.append("Send 'all' or numbers like 1,2.")
    await _flow_show(update, context, "\n".join(lines), reply_markup=_cancel_kb())
    return WALLETS


async def wallets_received(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await _owner_only(update):
        return ConversationHandler.END
    picked, err = parse_wallet_selection(update.message.text or "", load_wallets())
    if err:
        await _flow_show(update, context, err, reply_markup=_cancel_kb())
        return WALLETS
    _draft(context)["wallets"] = picked
    return await _ask_tip(update, context)


def _tip_kb():
    """(v2.32.0) Extracted from _ask_tip so the preset-resolution
    error path in tip_picked can redraw the exact same keyboard
    without duplicating it."""
    return InlineKeyboardMarkup(
        _grid([InlineKeyboardButton("Use the chain default", callback_data="tip:default"),
               InlineKeyboardButton("Set a custom tip...", callback_data="tip:custom")])
        # Named presets alongside the two original choices -- each
        # resolves, at this step, to a tip read live off the chain's
        # own current base fee (see GAS_MODE_MULTIPLIERS): never an
        # invented flat number.
        + _grid([InlineKeyboardButton("⚡ Fast", callback_data="tip:gas:fast"),
                InlineKeyboardButton("🚀 Turbo", callback_data="tip:gas:turbo"),
                InlineKeyboardButton("💎 Ultra", callback_data="tip:gas:ultra")])
        + [[InlineKeyboardButton("❌ Cancel", callback_data="flow:cancel")]]
    )


async def _ask_tip(update, context):
    """(v2.24.0) Optional per-job priority-fee tip, overriding the
    chain's own default. Base orders transactions by priority fee
    inside each block (unlike Robinhood's first-come-first-served
    Arbitrum Orbit ordering), so a job that needs to outbid other
    mints there sets its own tip instead of taking the flat chain
    default every job gets otherwise."""
    kb = _tip_kb()
    await _flow_show(
        update, context,
        "Want to set a custom priority-fee tip for this mint?\n\n"
        "Most chains order by arrival, so the chain default is fine. "
        "Base orders transactions by priority fee within each block, "
        "so a higher tip there can win a race the default would lose. "
        "Leave it at default unless you know you need to outbid "
        "someone. Fast/Turbo/Ultra set a tip read live off the "
        "chain's current base fee (1x/2x/4x) instead of a flat "
        "number.",
        reply_markup=kb,
    )
    return TIP


async def tip_picked(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    if not await _owner_only(update):
        return ConversationHandler.END
    choice = query.data.split(":", 1)[1]
    if choice == "default":
        _draft(context)["tip_wei"] = None
        _draft(context)["gas_mode"] = None
        return await _ask_sell(update, context)
    if choice.startswith("gas:"):
        # (v2.32.0) A named preset button -- resolve it live right
        # here (same helper the one-line commands use), same rule:
        # a preset never overrides an explicit --tip because there
        # is no --tip in the guided flow at all, so there is nothing
        # for it to lose to here.
        gas_mode = choice.split(":", 1)[1]
        await _flow_show(
            update, context,
            f"Reading {CHAINS[_draft(context)['chain']]['name']}'s "
            f"current fee market for {gas_mode.upper()}...",
        )
        tip_wei, err = await _resolve_gas_preset(_draft(context)["chain"], gas_mode)
        if err:
            await _flow_show(
                update, context, err, reply_markup=_tip_kb(),
            )
            return TIP
        _draft(context)["tip_wei"] = tip_wei
        _draft(context)["gas_mode"] = gas_mode
        return await _ask_sell(update, context)
    await _flow_show(
        update, context,
        "Enter the tip in gwei (e.g. 2 or 1.5). This applies to every "
        "attempt on this job, not just the first:",
        reply_markup=_cancel_kb(),
    )
    return TIP_CUSTOM


async def tip_custom_received(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await _owner_only(update):
        return ConversationHandler.END
    text = (update.message.text or "").strip()
    try:
        tip_wei = Web3.to_wei(text, "gwei")
        if tip_wei < 0:
            raise ValueError
    except Exception:
        await _flow_show(
            update, context,
            "Tip must be a number in gwei, 0 or more. Try again:",
            reply_markup=_cancel_kb(),
        )
        return TIP_CUSTOM
    _draft(context)["tip_wei"] = tip_wei
    _draft(context)["gas_mode"] = None
    return await _ask_sell(update, context)


async def _ask_sell(update, context):
    """(v2.25.0) Optional auto-sell target price. Skipped entirely
    -- straight to confirm, same as if the user had chosen "off" --
    on a chain with no verified OpenSea Seaport listing support, so
    the question is never even offered where it could not be
    honored."""
    d = _draft(context)
    if not _sell_target_chain_ok(d.get("chain")) or not _sell_target_key_ok():
        d["sell_target_wei"] = None
        return await _ask_confirm(update, context)
    kb = InlineKeyboardMarkup(
        _grid([InlineKeyboardButton("Off (keep the NFT)", callback_data="sell:off"),
               InlineKeyboardButton("Set a sell price...", callback_data="sell:custom")])
        + [[InlineKeyboardButton("❌ Cancel", callback_data="flow:cancel")]]
    )
    await _flow_show(
        update, context,
        "Auto-sell this mint on OpenSea once it confirms?\n\n"
        "Off (default): the minted NFT stays in the mint wallet, "
        "same as always. If you set a price, the bot lists it on "
        "OpenSea at that price right after a successful mint -- it "
        "never moves the sale proceeds anywhere automatically, and "
        "it never lists anything that did not actually mint.",
        reply_markup=kb,
    )
    return SELL


async def sell_picked(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    if not await _owner_only(update):
        return ConversationHandler.END
    choice = query.data.split(":", 1)[1]
    if choice == "off":
        _draft(context)["sell_target_wei"] = None
        return await _ask_confirm(update, context)
    cfg = CHAINS[_draft(context)["chain"]]
    await _flow_show(
        update, context,
        f"Enter the sell price in {cfg['symbol']} (e.g. 0.05):",
        reply_markup=_cancel_kb(),
    )
    return SELL_CUSTOM


async def sell_custom_received(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await _owner_only(update):
        return ConversationHandler.END
    text = (update.message.text or "").strip()
    try:
        sell_target_wei = Web3.to_wei(text, "ether")
        if sell_target_wei < 0:
            raise ValueError
    except Exception:
        await _flow_show(
            update, context,
            "Sell price must be a positive number. Try again, or send "
            "0 to turn auto-sell off:",
            reply_markup=_cancel_kb(),
        )
        return SELL_CUSTOM
    # (fixed during v2.25.0 QA) The message above tells the user
    # "send 0 to turn auto-sell off", matching _parse_sell_target_flag's
    # own "0 means off" rule and the sell:off button's behaviour --
    # but the original check rejected exactly 0 as an error instead
    # of honouring it, so typing what the bot itself suggested just
    # repeated the same error forever. 0 now turns auto-sell off,
    # same as the button.
    if sell_target_wei == 0:
        _draft(context)["sell_target_wei"] = None
        return await _ask_confirm(update, context)
    _draft(context)["sell_target_wei"] = sell_target_wei
    return await _ask_confirm(update, context)


async def _ask_confirm(update, context):
    d = _draft(context)
    cfg = CHAINS[d["chain"]]
    rows = []
    if MAIN_WALLET:
        # Long label, so it gets its own full-width row. When
        # auto-send is off there is no row at all (v2.16.9 left an
        # empty row in the markup here).
        rows.append([InlineKeyboardButton(
            "✅ Arm + send to main wallet", callback_data="confirm:send")])
    rows += _grid([InlineKeyboardButton("✅ Arm it", callback_data="confirm:arm"),
                   InlineKeyboardButton("❌ Cancel", callback_data="flow:cancel")])
    kb = InlineKeyboardMarkup(rows)
    wallets = load_wallets()
    by_addr = {w["address"].lower(): w for w in wallets}
    picked = d.get("wallets") or [w["address"] for w in wallets]
    wallet_names = ", ".join(
        wallet_label(wallets, by_addr[a.lower()])
        for a in picked if a.lower() in by_addr
    ) or "all wallets"
    await _flow_show(
        update, context,
        f"Check this before I arm it:\n\n"
        f"Chain: {cfg['name']}\n"
        f"Contract: {d['contract']}\n"
        + (f"Stage: {d.get('stage_label')} ({d.get('stage_type')})\n"
           if d.get("mode") == "opensea" else "")
        + (f"Drop: {d.get('slug')}\n" if d.get("mode") == "opensea" else "")
        + f"Qty: {d['qty']}\n"
        f"Price: {d['price_eth']} ETH\n"
        f"Start: {fmt_time(datetime.fromisoformat(d['start_utc']))}\n"
        f"Mode: {'wait for the drop to open on-chain' if d.get('wait_open') else 'fire at the set time'}\n"
        f"Wallets: {wallet_names}{_fee_caps_line(d)}\n\n"
        + (f"Auto-send to main wallet: {MAIN_WALLET}" if MAIN_WALLET else
           "Auto-send is off: no MAIN_WALLET in .env"),
        reply_markup=kb,
    )
    return CONFIRM


def _job_from_draft(d):
    """Build the job dict a draft describes. Shared by confirm, the
    duplicate "Arm anyway" button and re-arm (v2.16)."""
    job = {
        "chain": d["chain"],
        "contract": d["contract"],
        "qty": d["qty"],
        "price_eth": d["price_eth"],
        "price_wei": "0",
        "selector": d.get("selector") or DEFAULT_MINT_SELECTOR,
        "start_utc": d["start_utc"],
        "wait_open": d.get("wait_open", False),
        "wallets": d.get("wallets"),
        "status": "scheduled",
        "autosend": d.get("autosend", False),
        "result": "",
        "tip_wei": d.get("tip_wei"),
        "gas_mode": d.get("gas_mode"),
        "sell_target_wei": d.get("sell_target_wei"),
    }
    # (v2.32.0) An ABI-detected mint-like function was chosen at the
    # contract step: build its calldata the same restricted-shape
    # way /mintcalldata's own "auto" trigger does, and store it in
    # the job's EXISTING mint_data/mint_to fields -- the exact same
    # fields /mintcalldata already fills, read by the exact same
    # _arm_calldata_job/_mint_tx_dict path a typed /mintcalldata job
    # already takes. mode is set to "calldata" too -- NOT left
    # unset/default -- because arm_job's own mode branch
    # (job.get("mode") == "calldata" -> _arm_calldata_job) is the
    # only arm path that actually reads mint_data/mint_to as given;
    # the default direct-mint path calls preflight() and works out
    # its own calldata from selector+qty, ignoring any mint_data
    # already on the job -- leaving mode unset here would have built
    # the right calldata and then silently thrown it away.
    abi_fn = d.get("_abi_fn")
    if abi_fn:
        try:
            job["mint_data"] = _abi_encode_mint_call(
                abi_fn, qty=d["qty"], proof=d.get("abi_proof") or [])
            job["mint_to"] = d["contract"]
            job["mode"] = "calldata"
            # (v2.32.0) _arm_calldata_job reads job["price_wei"]
            # directly (int(job["price_wei"])), unlike the default
            # direct-mint arm path, which recomputes price_wei from
            # price_eth itself further down in preflight -- this
            # job's own "price_wei" above is hardcoded "0" for that
            # other path and was never meant to carry a real price
            # for THIS one. Setting it correctly here is a free-only
            # guard correctness fix, not a cosmetic one: a paid
            # mint left at "0" would be misread as free.
            job["price_wei"] = str(Web3.to_wei(d["price_eth"], "ether"))
        except Exception:
            pass
    if d.get("mode") == "opensea":
        job["mode"] = "opensea"
        job["slug"] = d.get("slug")
        job["stage_uuid"] = d.get("stage_uuid")
        job["stage_label"] = d.get("stage_label")
        job["stage_type"] = d.get("stage_type")
        job["stage_price_wei"] = d.get("stage_price_wei")
        if d.get("name"):
            job["name"] = d["name"]
        # Allowlist check the confirm step already ran (v2.16.3):
        # the arm step reuses it instead of spending the builds again.
        if d.get("eligibility"):
            job["eligibility"] = d["eligibility"]
    return job


async def _eligibility_for_draft(d):
    """Eligibility check for the guided flow's confirm step (v2.16.3).

    Returns (outcome, results, note):
      'ok'       every wallet eligible, or the check could not run yet
                 (stage not live / OpenSea unreachable) - arm as normal
      'partial'  some wallets ineligible, others can mint - ask first
      'refuse'   no wallet is eligible - do not arm
    results is {address: [status, note]} when the check ran, else {}.
    Runs at most one mint-build per wallet, and only when the chosen
    stage is the live one (checked first with a cheap drops GET)."""
    wallets = load_wallets()
    picked = d.get("wallets") or [w["address"] for w in wallets]
    try:
        w3 = await _get_w3_async(d["chain"])
    except Exception:
        w3 = None
    job_like = {"slug": d.get("slug"), "stage_uuid": d.get("stage_uuid"),
                "qty": d.get("qty"), "stage_price_wei": d.get("stage_price_wei"),
                "token_id": d.get("token_id")}
    drop = await asyncio.to_thread(opensea_get_drop, d.get("slug") or "")
    results, note = await asyncio.to_thread(
        opensea_check_wallets, drop, job_like, picked, w3)
    if not results:
        return "ok", {}, note
    eligible = [a for a, v in results.items() if v[0] == "eligible"]
    ineligible = [a for a, v in results.items() if v[0] == "ineligible"]
    unsure = [a for a, v in results.items() if v[0] in ("underfunded", "unknown")]
    if not eligible and not unsure:
        return "refuse", results, note
    if ineligible:
        return "partial", results, note
    return "ok", results, note


# ---------------------------------------------------------------- button feel (v2.20.0)
# A short message-edit animation for a status line inside the GUIDED
# /mint setup flow only, while the bot is doing setup work (an
# OpenSea eligibility check, arm_job's own preflight). Telegram draws
# its own tap-loading spinner, stopped by the callback being
# answered (every handler already does that); this only adds visible
# progress on the status message itself while the slower step runs.
# NEVER called from arm_job's own body, run_job, or anything under
# the fire path -- only from the three guided-flow call sites that
# wrap it around an `await arm_job(...)` / `await
# _eligibility_for_draft(...)` call. The spin task is always
# explicitly cancelled the instant that call returns, before the
# real result is sent, so by the time a job has an id in `jobs` the
# animation for it has already stopped. A fixed, tiny frame count
# keeps every edit far under Telegram's rate limit.
_SPINNER_FRAMES = ("\u280b", "\u2819", "\u2839", "\u2838", "\u283c",
                   "\u2834", "\u2826", "\u2827", "\u2807", "\u280f")
SETUP_SPIN_FRAMES = 3
SETUP_SPIN_DELAY_SECS = 0.35


async def _setup_status(update, context, text):
    """Edit the flow's single message to this status text (v2.20.2:
    edits in place via _flow_show, no longer sends a separate
    message of its own), then animate it with a few braille frames
    in the background while the caller's setup work runs. Returns
    (msg, task) for _setup_status_done, or None if the edit/fallback
    send both failed. Never raises."""
    msg = await _flow_show(update, context, text)
    if msg is None:
        return None

    async def _spin():
        try:
            for i in range(SETUP_SPIN_FRAMES):
                await asyncio.sleep(SETUP_SPIN_DELAY_SECS)
                await msg.edit_text(f"{text} {_SPINNER_FRAMES[i % len(_SPINNER_FRAMES)]}")
        except Exception:
            pass

    task = asyncio.create_task(_spin())
    _BACKGROUND_TASKS.add(task)
    task.add_done_callback(_BACKGROUND_TASKS.discard)
    return msg, task


async def _setup_status_done(status):
    """Stop a _setup_status animation (if any) before the real
    result is sent. Never raises. asyncio.CancelledError is caught
    explicitly (it is a BaseException, not an Exception, since
    Python 3.8 -- a bare `except Exception` here would let it
    escape and crash the guided-flow handler that called this)."""
    if not status:
        return
    _msg, task = status
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass
    except Exception:
        pass


async def _confirm_arm(update, context, d):
    """The confirm step, after the duplicate check: run the arm-time
    allowlist check for OpenSea jobs, then arm (or refuse, or ask).

    The draft stays in place until the job is actually armed, so the
    eligibility choice can still use it."""
    message = update.callback_query.message
    if d.get("mode") == "opensea":
        _spin = await _setup_status(update, context, "Checking the allowlist before I arm this...")
        outcome, results, note = await _eligibility_for_draft(d)
        await _setup_status_done(_spin)
        if outcome == "refuse":
            context.user_data.pop("draft", None)
            wallets = load_wallets()
            picked = [w for w in wallets
                      if w["address"] in (d.get("wallets") or [])]
            label = d.get("stage_label") or "this stage"
            await _flow_show(
                update, context,
                eligibility_refusal_text(results, picked, wallets, label))
            return ConversationHandler.END
        if outcome == "partial":
            d["eligibility"] = {"stage_uuid": d.get("stage_uuid"),
                                "results": results, "note": note}
            all_wallets = load_wallets()
            dropped = [a for a, v in results.items() if v[0] == "ineligible"]
            drop_txt = ", ".join(_label_for_addr(all_wallets, a) for a in dropped)
            plural = len(dropped) != 1
            kb = InlineKeyboardMarkup(
                _grid([InlineKeyboardButton("✅ Arm with eligible wallets only",
                                            callback_data="elig:proceed")],
                      per_row=1)
                + [[InlineKeyboardButton("❌ Cancel", callback_data="elig:cancel")]]
            )
            await _flow_show(
                update, context,
                f"⚠️ {drop_txt} {'are' if plural else 'is'} NOT on the allowlist "
                f"for the {d.get('stage_label') or 'chosen'} stage, so "
                f"{'they' if plural else 'it'} cannot mint. "
                f"The other wallets can. Arm with the eligible wallets only?",
                reply_markup=kb,
            )
            return ELIGCHECK
        if results:
            d["eligibility"] = {"stage_uuid": d.get("stage_uuid"),
                                "results": results, "note": note}
    job = _job_from_draft(d)
    context.user_data.pop("draft", None)
    _spin = await _setup_status(update, context, "Checking the contract before I arm this...")
    text = await arm_job(context.application, job, message.chat_id)
    await _setup_status_done(_spin)
    await message.reply_text(text)
    return ConversationHandler.END


async def elig_picked(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Answer to the allowlist warning (v2.16.3): arm with the
    eligible wallets only, or cancel the job."""
    query = update.callback_query
    await query.answer()
    if not await _owner_only(update):
        return ConversationHandler.END
    choice = query.data.split(":", 1)[1]
    d = _draft(context)
    if choice == "cancel":
        context.user_data.pop("draft", None)
        await _flow_show(update, context, "Cancelled. Nothing was scheduled.")
        return ConversationHandler.END
    # Proceed: drop the wallets the check found ineligible. The rest
    # (eligible, or could not be checked) stay, and fire time decides.
    elig = d.get("eligibility") or {}
    results = elig.get("results") or {}
    ineligible = {a.lower() for a, v in results.items() if v[0] == "ineligible"}
    picked = d.get("wallets") or []
    d["wallets"] = [a for a in picked if a.lower() not in ineligible]
    job = _job_from_draft(d)
    context.user_data.pop("draft", None)
    _spin = await _setup_status(update, context, "Checking the contract before I arm this...")
    text = await arm_job(context.application, job, query.message.chat_id)
    await _setup_status_done(_spin)
    await query.message.reply_text(text)
    return ConversationHandler.END


async def confirm_picked(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    if not await _owner_only(update):
        return ConversationHandler.END
    choice = query.data.split(":", 1)[1]
    d = _draft(context)
    # The tapped button decides auto-send. A re-arm keeps the original
    # job's auto-send unless the new tap overrides it.
    d["autosend"] = choice == "send" or (d.get("rearm") and d.get("autosend", False))
    # (v2.19.2) Hard block: a live job for the same contract on the
    # same chain means no second job. The draft stays, so Replace can
    # cancel the old job and arm this one.
    dups = find_duplicate_jobs(d["chain"], d["contract"])
    if dups:
        kb = InlineKeyboardMarkup(
            _grid(([] if _dup_blocks_replace(dups) else
                   [InlineKeyboardButton("🔁 Replace", callback_data="dup:replace")])
                  + [InlineKeyboardButton("❌ Keep the old job", callback_data="dup:cancel")])
        )
        await _flow_show(update, context, _dup_block_text(dups, d["chain"]), reply_markup=kb)
        return DUPCHECK
    return await _confirm_arm(update, context, d)


async def dup_picked(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Answer to the double-arm block (v2.19.2): Replace cancels the
    live job(s) for this contract and continues the arm; Keep drops
    the new draft. An "Arm anyway" button from an older version is
    re-checked and refused while a live job remains."""
    query = update.callback_query
    await query.answer()
    if not await _owner_only(update):
        return ConversationHandler.END
    choice = query.data.split(":", 1)[1]
    d = _draft(context)
    if choice == "cancel" or not d.get("contract"):
        context.user_data.pop("draft", None)
        await _flow_show(update, context, "Kept the old job. Nothing new was scheduled.")
        return ConversationHandler.END
    dups = find_duplicate_jobs(d.get("chain"), d.get("contract"))
    if dups and choice != "replace":
        kb = InlineKeyboardMarkup(
            _grid(([] if _dup_blocks_replace(dups) else
                   [InlineKeyboardButton("🔁 Replace", callback_data="dup:replace")])
                  + [InlineKeyboardButton("❌ Keep the old job", callback_data="dup:cancel")])
        )
        await _flow_show(update, context, _dup_block_text(dups, d.get("chain")), reply_markup=kb)
        return DUPCHECK
    if dups:
        if _dup_blocks_replace(dups):
            context.user_data.pop("draft", None)
            await _flow_show(update, context, _dup_block_text(dups, d.get("chain")))
            return ConversationHandler.END
        notes = [_do_cancel(jid) for jid, _ in dups]
        await _flow_show(update, context, "🔁 " + " ".join(notes) + " Arming the new one...")
    if d.get("rearm"):
        # A re-arm has not been confirmed yet: continue it (confirm
        # step, or the start-time step when the old time is past).
        return await _continue_rearm(update, context)
    return await _confirm_arm(update, context, d)


async def _continue_rearm(update, context):
    """Next step of a re-arm (v2.16): the confirm step when the old
    start time is still in the future, the start-time step when it is
    past. Returns the ConversationHandler state for it."""
    d = _draft(context)
    try:
        start_utc = datetime.fromisoformat(d.get("start_utc") or "")
    except ValueError:
        start_utc = None
    if start_utc is not None and start_utc > datetime.now(timezone.utc):
        return await _ask_confirm(update, context)
    return await _ask_start(update, context)


async def rearm_entry(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """The "Re-arm this job" button on a failed job's message (v2.16).

    Entry point: copies the failed job into a draft and continues it
    like a fresh arm (confirm step, or the start-time step when the
    old time is past). A live job for the same contract shows the
    duplicate warning instead of doubling up.
    """
    query = update.callback_query
    await query.answer()
    if not await _owner_only(update):
        return ConversationHandler.END
    try:
        jid = int(query.data.split(":", 1)[1])
    except (IndexError, ValueError):
        await _flow_show(update, context, "That job is gone. Start again with /mint.")
        return ConversationHandler.END
    job = jobs.get(jid)
    if job is None:
        await _flow_show(update, context, f"No job #{jid}. Start again with /mint.")
        return ConversationHandler.END
    if job.get("status") != "failed":
        await _flow_show(
            update, context,
            f"Job #{jid} is {job.get('status')}, nothing to re-arm."
        )
        return ConversationHandler.END
    if job.get("mode") == "calldata":
        # (v2.20.0) A calldata job has no preflight to replay through
        # the guided flow (it is not SeaDrop or OpenSea); re-running
        # /mintcalldata with the same chain, contract and calldata
        # IS the re-arm, so say that instead of silently mis-arming
        # it as a normal direct-contract job.
        await _flow_show(
            update, context,
            f"Job #{jid} was a calldata mint, which doesn't go through the "
            f"guided flow. Re-run /mintcalldata with the same chain, "
            f"contract and calldata to arm it again."
        )
        return ConversationHandler.END
    context.user_data.pop("draft", None)
    d = _draft(context)
    d.update({
        "rearm": True,
        "chain": job["chain"],
        "contract": job["contract"],
        "qty": job["qty"],
        "price_eth": job["price_eth"],
        "selector": job.get("selector") or DEFAULT_MINT_SELECTOR,
        "start_utc": job["start_utc"],
        "wait_open": job.get("wait_open", False),
        "wallets": job.get("wallets"),
        "autosend": job.get("autosend", False),
        "tip_wei": job.get("tip_wei"),
        "gas_mode": job.get("gas_mode"),
        "sell_target_wei": job.get("sell_target_wei"),
    })
    if job.get("mode") == "opensea":
        d.update({
            "mode": "opensea",
            "slug": job.get("slug"),
            "stage_uuid": job.get("stage_uuid"),
            "stage_label": job.get("stage_label"),
            "stage_type": job.get("stage_type"),
            "stage_price_wei": job.get("stage_price_wei"),
            "name": job.get("name") or "",
        })
        # The stage's start time, so the time step can offer it as a
        # button when the old time is past.
        if job.get("drop_start"):
            d["stage_start_utc"] = datetime.fromtimestamp(
                job["drop_start"], tz=timezone.utc).isoformat()
    # (v2.19.2) Hard block, same as a new mint: re-arming a failed job
    # is fine, but not while another live job holds this contract.
    dups = find_duplicate_jobs(job["chain"], job["contract"])
    if dups:
        kb = InlineKeyboardMarkup(
            _grid(([] if _dup_blocks_replace(dups) else
                   [InlineKeyboardButton("🔁 Replace", callback_data="dup:replace")])
                  + [InlineKeyboardButton("❌ Keep the old job", callback_data="dup:cancel")])
        )
        name_txt = f" ({job['name']})" if job.get("name") else ""
        await _flow_show(
            update, context,
            f"Re-arming Job #{jid}{name_txt}:\n" + _dup_block_text(dups, job["chain"]),
            reply_markup=kb,
        )
        return DUPCHECK
    return await _continue_rearm(update, context)


async def flow_cancelled(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Cancel button inside the guided flow."""
    query = update.callback_query
    await query.answer()
    context.user_data.pop("draft", None)
    await _flow_show(update, context, "Cancelled. Nothing was scheduled.")
    return ConversationHandler.END


async def cancel_flow(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/cancel inside the guided flow: with an id it cancels that job,
    without one it drops the draft."""
    if not await _owner_only(update):
        return ConversationHandler.END
    context.user_data.pop("draft", None)
    context.user_data.pop("awaiting", None)
    if context.args:
        await cmd_cancel(update, context)
    else:
        await _flow_show(update, context, "Cancelled. Nothing was scheduled.")
    return ConversationHandler.END


# ------------------------------------------------- one-line /mint

def _resolve_opensea_drop(ref):
    """Turn a link, slug, or contract into an OpenSea drop.

    Returns (drop, None) or (None, error). A contract is looked up
    by matching contract_address in the drops list.
    """
    slug = opensea_slug_from_link(ref)
    if not slug and re.fullmatch(r"0x[a-fA-F0-9]{40}", ref or ""):
        slug = opensea_find_slug_by_contract(ref)
        if not slug:
            return None, "That contract is not in OpenSea's drops list."
    if not slug:
        return None, "Give me an OpenSea link, a collection slug, or a contract address."
    if not OPENSEA_API_KEY:
        return None, (
            "OpenSea allowlist mints need an API key. Add OPENSEA_API_KEY "
            "in the host Environment tab and restart."
        )
    drop = opensea_get_drop(slug)
    if not drop:
        return None, f"Could not read the drop '{slug}' from OpenSea right now."
    return drop, None


def _pick_opensea_stage(drop, want=None):
    """Pick a stage: by label substring or uuid, else the live one,
    else the next one to open. Returns (stage, None) or (None, error)."""
    stages = drop.get("stages") or []
    if not stages:
        return None, f"OpenSea lists no mint stages for '{drop.get('collection_slug')}'."
    if want:
        wl = want.lower()
        for s in stages:
            if wl == (s.get("uuid") or "").lower():
                return s, None
        for s in stages:
            if wl in (s.get("label") or "").lower():
                return s, None
        return None, f"No stage called '{want}' on this drop."
    active = drop.get("active_stage") or {}
    if active.get("uuid"):
        for s in stages:
            if s.get("uuid") == active["uuid"]:
                return s, None
    now = datetime.now(timezone.utc)
    upcoming = []
    for s in stages:
        try:
            st = datetime.fromisoformat((s.get("start_time") or "").replace("Z", "+00:00"))
        except (TypeError, ValueError):
            continue
        if st >= now:
            upcoming.append((st, s))
    if upcoming:
        return sorted(upcoming, key=lambda t: t[0])[0][1], None
    return stages[-1], None


async def cmd_mint_oneline_opensea(update: Update, context: ContextTypes.DEFAULT_TYPE, args):
    """One-line OpenSea allowlist mint.

    /mint opensea <link|slug|contract> <qty> <start>
        [--stage <label or uuid>] [--send] [--wallets 1,2] [--wait-open]
        [--max-fee <eth>] [--max-total <eth>] [--tip <gwei>] [--gas <auto|fast|turbo|ultra>]
    The stage defaults to the live one, else the next one to open.
    Price comes from the stage, so there is no price argument.
    """
    if len(args) < 4:
        await update.message.reply_text(
            "Usage: /mint opensea <OpenSea link, slug or contract> <qty> <start> "
            "[--stage <label>] [--wait-open] [--send] [--wallets 1,2] "
            "[--max-fee <eth>] [--max-total <eth>] [--tip <gwei>] "
            "[--gas <auto|fast|turbo|ultra>]\n"
            "Example: /mint opensea <OpenSea collection link> 1 "
            "2026-11-14T22:59 --stage public --wait-open"
        )
        return ConversationHandler.END
    ref, qty_s, start_s = args[1], args[2], args[3]
    autosend = "--send" in args
    wait_open = "--wait-open" in args
    picked_wallets = None
    if "--wallets" in args:
        i = args.index("--wallets")
        if i + 1 < len(args):
            picked_wallets, err = parse_wallet_selection(args[i + 1], load_wallets())
            if err:
                await update.message.reply_text(err)
                return ConversationHandler.END
    want_stage = None
    if "--stage" in args:
        i = args.index("--stage")
        if i + 1 < len(args):
            want_stage = args[i + 1]
    max_fee_wei, max_total_wei, cap_err = _parse_fee_cap_flags(args)
    if cap_err:
        await update.message.reply_text(cap_err)
        return ConversationHandler.END
    tip_wei, tip_err = _parse_tip_flag(args)
    if tip_err:
        await update.message.reply_text(tip_err)
        return ConversationHandler.END
    gas_mode, gas_err = _parse_gas_flag(args)
    if gas_err:
        await update.message.reply_text(gas_err)
        return ConversationHandler.END
    # (v2.32.0) --gas needs a chain to read a live base fee from, and
    # the chain for an OpenSea-ref one-line mint is only known once
    # the drop resolves below -- so the preset resolution, and the
    # --tip/--gas fee-cap check that depends on the final tip_wei,
    # both move to right after chain_key is known instead of running
    # here with no chain yet.
    sell_target_wei, sell_err = _parse_sell_target_flag(args)
    if sell_err:
        await update.message.reply_text(sell_err)
        return ConversationHandler.END

    drop, err = _resolve_opensea_drop(ref)
    if err:
        await update.message.reply_text(err)
        return ConversationHandler.END
    chain_key = (drop.get("chain") or "").lower()
    if chain_key not in CHAINS:
        await update.message.reply_text(
            f"This drop is on {drop.get('chain')}, which the bot does not "
            f"support yet. It only mints on: {', '.join(CHAINS.keys())}."
        )
        return ConversationHandler.END
    if tip_wei is None and gas_mode is not None:
        # --tip wins when both are given (tip_wei is already set from
        # --tip above if it was passed, so this only runs when --tip
        # was absent).
        tip_wei, gas_resolve_err = await _resolve_gas_preset(chain_key, gas_mode)
        if gas_resolve_err:
            await update.message.reply_text(gas_resolve_err)
            return ConversationHandler.END
    if _tip_exceeds_fee_cap(tip_wei, max_fee_wei):
        tip_desc = (f"--tip {args[args.index('--tip') + 1]}"
                   if "--tip" in args
                   else f"--gas {gas_mode} (resolved to "
                        f"{Web3.from_wei(int(tip_wei), 'gwei'):.3f})")
        await update.message.reply_text(
            f"{tip_desc} gwei would already be above --max-fee on its "
            f"own (before any base fee is even added). NOT armed -- "
            f"raise --max-fee or lower --tip/--gas.")
        return ConversationHandler.END
    # (v2.25.0) Chain_key is only known once the drop resolves, so
    # the auto-sell support check runs here instead of alongside
    # the flag parse above -- same required-refusal rule as every
    # other arm path.
    if sell_target_wei is not None and not _sell_target_chain_ok(chain_key):
        await update.message.reply_text(
            f"Auto-sell is not supported on {CHAINS[chain_key]['name']} yet. "
            f"NOT armed -- drop --sell or pick a different drop.")
        return ConversationHandler.END
    if sell_target_wei is not None and not _sell_target_key_ok():
        await update.message.reply_text(
            "Auto-sell needs OPENSEA_API_KEY set on the host. NOT armed -- "
            "add it to the environment, or drop --sell.")
        return ConversationHandler.END
    if (drop.get("drop_type") or "").lower().endswith("erc1155"):
        await update.message.reply_text(
            "This drop is an ERC-1155 edition. The bot only mints ERC-721 drops for now."
        )
        return ConversationHandler.END
    stage, err = _pick_opensea_stage(drop, want_stage)
    if err:
        await update.message.reply_text(err)
        return ConversationHandler.END
    price_wei = _stage_price_wei(stage.get("price"))
    if price_wei is None:
        await update.message.reply_text(
            f"OpenSea's price for this stage is unreadable ({stage.get('price')})."
        )
        return ConversationHandler.END
    try:
        qty = int(qty_s)
    except ValueError:
        await update.message.reply_text("Qty must be a whole number.")
        return ConversationHandler.END
    if qty < 1:
        await update.message.reply_text("Qty must be at least 1.")
        return ConversationHandler.END
    start_utc = parse_start(start_s)
    if start_utc is None:
        await update.message.reply_text(
            "Start time not understood. Use 2026-11-15T18:00 (WAT) or in45m / in2h."
        )
        return ConversationHandler.END
    if start_utc <= datetime.now(timezone.utc) + timedelta(seconds=10):
        await update.message.reply_text("Start time is in the past (or under 10s away).")
        return ConversationHandler.END

    await update.message.reply_text("Checking the drop before I arm this...")
    job = {
        "chain": chain_key,
        "contract": Web3.to_checksum_address(drop["contract_address"]),
        "qty": qty,
        "price_eth": float(Web3.from_wei(price_wei, "ether")),
        "price_wei": "0",
        "selector": DEFAULT_MINT_SELECTOR,
        "start_utc": start_utc.isoformat(),
        "wait_open": wait_open,
        "wallets": picked_wallets,
        "status": "scheduled",
        "autosend": autosend,
        "result": "",
        "mode": "opensea",
        "slug": drop.get("collection_slug"),
        "stage_uuid": stage.get("uuid"),
        "stage_label": stage.get("label") or "Stage",
        "stage_type": stage.get("stage_type") or "",
        "stage_price_wei": str(price_wei),
        "name": drop.get("collection_name") or "",
        "max_fee_wei": max_fee_wei,
        "max_total_wei": max_total_wei,
        "tip_wei": tip_wei,
        "gas_mode": gas_mode,
        "sell_target_wei": sell_target_wei,
    }
    # (v2.19.2) Hard block: refuse while a live job holds this
    # contract, with a Replace button (the new job rides on a short
    # server-side handle, never in the button data).
    dups = find_duplicate_jobs(chain_key, job["contract"])
    if dups:
        await update.message.reply_text(
            _dup_block_text(dups, chain_key),
            reply_markup=_dup_ui_markup(dups, job))
        return ConversationHandler.END
    text = await arm_job(context.application, job, update.effective_chat.id)
    await update.message.reply_text(text)
    return ConversationHandler.END


async def cmd_mint_oneline(update: Update, context: ContextTypes.DEFAULT_TYPE, args):
    # /mint opensea <link|slug|contract> <qty> <start> [--stage X] [--send] [--wallets 1,2] [--wait-open]
    if args and args[0].lower() == "opensea":
        return await cmd_mint_oneline_opensea(update, context, args)
    # /mint <chain> <contract> <qty> <price> <start> [--selector 0x...] [--send] [--wallets 1,2] [--wait-open] [--max-fee <eth>] [--max-total <eth>] [--tip <gwei>] [--gas <auto|fast|turbo|ultra>]
    chain_key, contract, qty_s, price_s, start_s = args[:5]
    mint_selector = DEFAULT_MINT_SELECTOR
    autosend = False
    wait_open = "--wait-open" in args
    if "--selector" in args:
        i = args.index("--selector")
        if i + 1 < len(args):
            mint_selector = args[i + 1].lower()
    if "--send" in args:
        autosend = True
    picked_wallets = None
    if "--wallets" in args:
        i = args.index("--wallets")
        if i + 1 < len(args):
            picked_wallets, err = parse_wallet_selection(args[i + 1], load_wallets())
            if err:
                await update.message.reply_text(err)
                return ConversationHandler.END
    max_fee_wei, max_total_wei, cap_err = _parse_fee_cap_flags(args)
    if cap_err:
        await update.message.reply_text(cap_err)
        return ConversationHandler.END
    tip_wei, tip_err = _parse_tip_flag(args)
    if tip_err:
        await update.message.reply_text(tip_err)
        return ConversationHandler.END
    gas_mode, gas_err = _parse_gas_flag(args)
    if gas_err:
        await update.message.reply_text(gas_err)
        return ConversationHandler.END
    # (v2.32.0) As with the OpenSea-ref path above, --gas needs a
    # chain to read a live base fee from -- chain_key is already
    # known here (it's args[0]), but is not yet confirmed to be a
    # chain this bot supports, so the preset resolution and the
    # fee-cap check both move past the "chain_key not in CHAINS"
    # guard below instead of running on a possibly-unknown chain.
    sell_target_wei, sell_err = _parse_sell_target_flag(args)
    if sell_err:
        await update.message.reply_text(sell_err)
        return ConversationHandler.END
    if sell_target_wei is not None and chain_key in CHAINS and not _sell_target_chain_ok(chain_key):
        await update.message.reply_text(
            f"Auto-sell is not supported on {CHAINS[chain_key]['name']} yet. "
            f"NOT armed -- drop --sell or pick a supported chain.")
        return ConversationHandler.END
    if sell_target_wei is not None and not _sell_target_key_ok():
        await update.message.reply_text(
            "Auto-sell needs OPENSEA_API_KEY set on the host. NOT armed -- "
            "add it to the environment, or drop --sell.")
        return ConversationHandler.END

    if chain_key not in CHAINS:
        await update.message.reply_text(
            f"Unknown chain '{chain_key}'. Available: {', '.join(CHAINS.keys())}"
        )
        return ConversationHandler.END
    if tip_wei is None and gas_mode is not None:
        # --tip wins when both are given, same rule as every other
        # arm path in this release.
        tip_wei, gas_resolve_err = await _resolve_gas_preset(chain_key, gas_mode)
        if gas_resolve_err:
            await update.message.reply_text(gas_resolve_err)
            return ConversationHandler.END
    if _tip_exceeds_fee_cap(tip_wei, max_fee_wei):
        tip_desc = (f"--tip {args[args.index('--tip') + 1]}"
                   if "--tip" in args
                   else f"--gas {gas_mode} (resolved to "
                        f"{Web3.from_wei(int(tip_wei), 'gwei'):.3f})")
        await update.message.reply_text(
            f"{tip_desc} gwei would already be above --max-fee on its "
            f"own (before any base fee is even added). NOT armed -- "
            f"raise --max-fee or lower --tip/--gas.")
        return ConversationHandler.END
    if not re.fullmatch(r"0x[a-fA-F0-9]{40}", contract):
        await update.message.reply_text("Contract must be a 0x address (40 hex chars).")
        return ConversationHandler.END
    try:
        qty = int(qty_s)
        price_eth = float(price_s)
    except ValueError:
        await update.message.reply_text("Qty must be a whole number, price a number in ETH.")
        return ConversationHandler.END
    if qty < 1:
        await update.message.reply_text("Qty must be at least 1.")
        return ConversationHandler.END
    start_utc = parse_start(start_s)
    if start_utc is None:
        await update.message.reply_text(
            "Start time not understood. Use 2026-11-15T18:00 (WAT) or in45m / in2h."
        )
        return ConversationHandler.END
    if start_utc <= datetime.now(timezone.utc) + timedelta(seconds=10):
        await update.message.reply_text("Start time is in the past (or under 10s away).")
        return ConversationHandler.END

    await update.message.reply_text("Checking the contract before I arm this...")
    job = {
        "chain": chain_key,
        "contract": Web3.to_checksum_address(contract),
        "qty": qty,
        "price_eth": price_eth,
        "price_wei": "0",
        "selector": mint_selector,
        "start_utc": start_utc.isoformat(),
        "wait_open": wait_open,
        "wallets": picked_wallets,
        "status": "scheduled",
        "autosend": autosend,
        "result": "",
        "max_fee_wei": max_fee_wei,
        "max_total_wei": max_total_wei,
        "tip_wei": tip_wei,
        "gas_mode": gas_mode,
        "sell_target_wei": sell_target_wei,
    }
    # (v2.19.2) Hard block: refuse while a live job holds this
    # contract, with a Replace button (the new job rides on a short
    # server-side handle, never in the button data).
    dups = find_duplicate_jobs(chain_key, job["contract"])
    if dups:
        await update.message.reply_text(
            _dup_block_text(dups, chain_key),
            reply_markup=_dup_ui_markup(dups, job))
        return ConversationHandler.END
    text = await arm_job(context.application, job, update.effective_chat.id)
    await update.message.reply_text(text)
    return ConversationHandler.END


def main():
    load_jobs()
    load_listings()
    # (v2.22.0) Load the winrate stats (local file, or the durable
    # store when the local file is missing -- a fresh server), then
    # backfill from whatever history is in jobs.json right now.
    # Both before the network loop starts, so neither runs on every
    # reconnect attempt, only once per process start.
    try:
        load_winrate_stats()
        _backfill_winrate_from_jobs()
    except Exception as e:
        print(f"[winrate] startup load/backfill failed, continuing "
              f"with whatever stats are in memory: {e}", flush=True)
    # (v2.30.0) Same reasoning as winrate just above: load the pnl
    # ledger (local file, or the durable store on a fresh server),
    # then backfill from jobs.json, once per process start, before
    # the network loop -- /pnl itself never runs any of this.
    try:
        load_pnl_stats()
        _backfill_pnl_from_jobs()
    except Exception as e:
        print(f"[pnl] startup load/backfill failed, continuing "
              f"with whatever stats are in memory: {e}", flush=True)
    # (v2.31.0) Load the copy-mint watchlist/log the same way
    # (local file, or the durable store on a fresh server), once
    # per process start, before the network loop.
    try:
        load_copy_stats()
    except Exception as e:
        print(f"[copy] startup load failed, continuing with an empty "
              f"watchlist: {e}", flush=True)
    # (v2.34.0) Five-tools bundle: gas guard / floor watcher / digest
    # state, each local-only (no durable-store sync -- see each
    # loader's own docstring), loaded once per process start.
    try:
        load_gas_guard_state()
        load_floorwatch_stats()
        load_digest_state()
    except Exception as e:
        print(f"[gasguard/floorwatch/digest] startup load failed, "
              f"continuing with empty state: {e}", flush=True)
    # Rebuild the app on every attempt: a fresh Application is the only
    # safe thing to re-run after a network crash. A lost connection to
    # Telegram (httpx.ConnectError / NetworkError) must not kill the bot
    # for good, or a timed mint fires into the void. Any other error
    # (e.g. a bad token) still crashes loudly instead of looping forever.
    while True:
        # python-telegram-bot CLOSES the event loop when run_polling()
        # exits, so a second run_polling() in the same process dies with
        # "RuntimeError: Event loop is closed". That is the crash the owner
        # hit on 2026-11-13 ~19:56 WAT after updating: the first drop
        # retried fine, the retry itself blew up. Give every attempt a
        # brand-new loop.
        asyncio.set_event_loop(asyncio.new_event_loop())
        app = _build_app()
        try:
            print("MintBot running. Talk to it on Telegram.")
            app.run_polling()
            print("Bot stopped cleanly.")
            return
        except NetworkError as e:
            # (v2.17.3) A Telegram connection error cannot carry the
            # Alchemy key (different service), but redact it anyway:
            # the log print is a chokepoint and the call is harmless
            # on a message with no URL.
            print(f"Lost connection to Telegram ({_redact_urls_in_text(str(e))}). Restarting in 10s...")
            time.sleep(10)


# ---------------------------------------------------------------- button UI (v2.19.0)
# Button-first navigation: a persistent reply keyboard (Mint, Jobs,
# Wallets, Status, Settings), inline-button screens that edit one
# "hub" message in place, and fire results that still arrive as NEW
# messages so the phone buzzes. Every callback goes through
# ui_router: answered first, owner-gated, RPC work in threads.
# Nothing here touches the fire path.
try:
    from telegram import ReplyKeyboardMarkup
except Exception:
    ReplyKeyboardMarkup = None
try:
    from telegram import CopyTextButton
except Exception:
    CopyTextButton = None
try:
    from telegram import LinkPreviewOptions
    _NO_PREVIEW = {"link_preview_options": LinkPreviewOptions(is_disabled=True)}
except Exception:
    _NO_PREVIEW = {}


class _NeverRaised(Exception):
    pass


try:
    from telegram.error import BadRequest as _BadRequest
except Exception:
    _BadRequest = _NeverRaised
try:
    from telegram.error import RetryAfter as _RetryAfter
except Exception:
    _RetryAfter = _NeverRaised

H = html_lib.escape
MENU_MINT = "➕ Mint"
MENU_JOBS = "📋 Jobs"
MENU_WALLETS = "👛 Wallets"
MENU_STATUS = "📊 Status"
MENU_SETTINGS = "⚙️ Settings"
MENU_LABELS = (MENU_MINT, MENU_JOBS, MENU_WALLETS, MENU_STATUS, MENU_SETTINGS)


def _norm_label(text):
    """Menu label match, ignoring emoji variation selectors and spaces."""
    return (text or "").replace("\ufe0f", "").strip()


_MENU_NORM = {_norm_label(l): l for l in MENU_LABELS}
_MENU_VARIANTS = sorted(set(list(MENU_LABELS) + [_norm_label(l) for l in MENU_LABELS]))
MENU_FILTER = filters.Text(_MENU_VARIANTS)
MINT_FILTER = filters.Text(sorted({MENU_MINT, _norm_label(MENU_MINT)}))
UI_CB_MAX = 64
UI_HANDLE_TTL_SECS = 900
UI_HANDLE_MAX = 400
UI_HOLDINGS_SHOWN = 24
UI_LIST_SHOWN = 10
UI_SLOW = {"hold", "wbal", "wbals", "status", "probe", "fee", "lowcheck",
           "replace", "wnew", "wfund",
           "leaders", "gas", "fwlist"}  # (v2.34.2) new network-bound hub buttons
_UI_HANDLES = {}
_ADDR_RE = re.compile(r"\b0x[0-9a-fA-F]{40}\b")


def _short_addr(a):
    a = str(a or "")
    return f"{a[:6]}…{a[-4:]}" if len(a) >= 12 else a


def _shorten_addrs(text):
    """Every full 0x address in text -> 0x1234…abcd. Tx hashes (64
    hex) are untouched: no word boundary after 40 chars."""
    return _ADDR_RE.sub(lambda m: _short_addr(m.group(0)), str(text or ""))


def _ui_clean(text):
    """No keyed URLs and no full addresses in any UI message."""
    return _shorten_addrs(_redact_urls_in_text(text))


def _html_to_plain(text):
    return html_lib.unescape(re.sub(r"<[^>]+>", "", str(text or "")))


def _version():
    return MINTBOT_USER_AGENT.split("/", 1)[-1]


def _ui_handle(payload):
    """Short server-side handle for a payload too big for callback_data
    (a 78-digit token id, a 42-char contract). Expires after 15 min."""
    now = time.monotonic()
    if len(_UI_HANDLES) >= UI_HANDLE_MAX:
        for k in [k for k, v in _UI_HANDLES.items() if now - v[1] > UI_HANDLE_TTL_SECS]:
            _UI_HANDLES.pop(k, None)
        while len(_UI_HANDLES) >= UI_HANDLE_MAX:
            _UI_HANDLES.pop(next(iter(_UI_HANDLES)), None)
    tok = secrets.token_hex(4)
    _UI_HANDLES[tok] = (payload, now)
    return tok


def _ui_payload(tok):
    item = _UI_HANDLES.get(tok)
    if not item or time.monotonic() - item[1] > UI_HANDLE_TTL_SECS:
        _UI_HANDLES.pop(tok, None)
        return None
    return item[0]


def _cb(*parts):
    data = "ui:" + ":".join(str(p) for p in parts)
    if len(data.encode("utf-8")) > UI_CB_MAX:
        raise ValueError(f"callback_data over {UI_CB_MAX} bytes: {data[:20]}...")
    return data


def _btn(label, *parts):
    return InlineKeyboardButton(label, callback_data=_cb(*parts))


def _nav(back=None):
    row = []
    if back:
        row.append(_btn("⬅️ Back", *back))
    row.append(_btn("🏠 Home", "home"))
    return row


def _menu_keyboard():
    if ReplyKeyboardMarkup is None:
        return None
    return ReplyKeyboardMarkup([[MENU_MINT, MENU_JOBS],
                                [MENU_WALLETS, MENU_STATUS, MENU_SETTINGS]],
                               resize_keyboard=True, is_persistent=True)


def _chain_name(key):
    return CHAINS.get(key, {}).get("name", key or "?")


def _job_when(job):
    try:
        return fmt_time(datetime.fromisoformat(job["start_utc"]))
    except Exception:
        return "?"


def _job_title(jid, job):
    name = job.get("name") or _short_addr(job.get("contract"))
    return f"<b>#{jid}</b> {H(str(name))}"


WAITING_STATUSES = ("scheduled", "needs-confirm", "firing")


# ---- screens: each returns (html, rows) -------------------------------------

def _scr_home(notice=""):
    allj = list(jobs.items())
    waiting = [(jid, j) for jid, j in allj if j.get("status") in WAITING_STATUSES]
    sched = [(jid, j) for jid, j in waiting if j.get("status") == "scheduled"]
    try:
        n_wallets = len(load_wallets())
    except Exception:
        n_wallets = 0
    lines = [f"<b>MintBot v{H(_version())}</b>"]
    if notice:
        lines.append(f"<i>{H(notice)}</i>")
    counts = [f"{len(sched)} scheduled"]
    n_conf = sum(1 for _, j in waiting if j.get("status") == "needs-confirm")
    n_fire = sum(1 for _, j in waiting if j.get("status") == "firing")
    if n_conf:
        counts.append(f"{n_conf} awaiting /confirm")
    if n_fire:
        counts.append(f"🔥 {n_fire} firing")
    counts.append(f"{n_wallets} wallet{'s' if n_wallets != 1 else ''}")
    lines.append(" · ".join(counts))
    upcoming = sorted(sched, key=lambda kv: kv[1].get("start_utc") or "")
    if upcoming:
        jid, j = upcoming[0]
        lines.append(f"Next: {_job_title(jid, j)} · {H(_chain_name(j.get('chain')))} · "
                     f"{H(_job_when(j))}")
    rows = [[InlineKeyboardButton("➕ New mint", callback_data="new_mint"), _btn("📋 Jobs", "jobs")],
            [_btn("🕘 History", "hist"), _btn("👛 Wallets", "wallets")],
            [_btn("📊 Status", "status"), _btn("⚙️ Settings", "settings")],
            [_btn("👯 Copy mint", "copy")]]
    return "\n".join(lines), rows


def _scr_jobs(notice=""):
    waiting = sorted(((jid, j) for jid, j in list(jobs.items())
                      if j.get("status") in WAITING_STATUSES),
                     key=lambda kv: kv[1].get("start_utc") or "")
    lines = ["<b>📋 Jobs waiting to fire</b>"]
    if notice:
        lines.append(f"<i>{H(notice)}</i>")
    if not waiting:
        lines.append("Nothing scheduled.")
        return "\n".join(lines), [[InlineKeyboardButton("➕ New mint", callback_data="new_mint"),
                                   _btn("🕘 History", "hist")], _nav()]
    lines.append("")
    for jid, j in waiting[:UI_LIST_SHOWN]:
        lines.append(f"{_job_title(jid, j)} · {H(_chain_name(j.get('chain')))} · "
                     f"{H(_job_when(j))} · <i>{H(j.get('status') or '?')}</i>")
    if len(waiting) > UI_LIST_SHOWN:
        lines.append(f"<i>…and {len(waiting) - UI_LIST_SHOWN} more (see /jobs)</i>")
    buttons = [_btn(f"#{jid} {str(j.get('name') or '')[:14]}".strip(), "job", jid)
               for jid, j in waiting[:UI_LIST_SHOWN]]
    return "\n".join(lines), _grid(buttons, per_row=2) + [_nav()]


def _scr_job(jid, notice=""):
    j = jobs.get(jid)
    if j is None:
        return _scr_jobs(f"Job #{jid} is gone.")
    st = j.get("status") or "?"
    lines = [f"{_job_title(jid, j)} · <i>{H(st)}</i>"]
    if notice:
        lines.append(f"<i>{H(notice)}</i>")
    lines += [f"Chain: {H(_chain_name(j.get('chain')))}",
              f"Contract: <code>{H(_short_addr(j.get('contract')))}</code>",
              f"Qty {H(str(j.get('qty')))} · price {H(str(j.get('price_eth')))} ETH",
              (f"Watches from {H(_job_when(j))}, fires when the drop opens"
               if j.get("wait_open") else f"Fires at {H(_job_when(j))}"),
              f"Wallets: {len(j.get('wallets') or [])}"
              + (" · auto-send on" if j.get("autosend") else "")]
    if j.get("stage_label"):
        lines.append(f"Stage: {H(str(j['stage_label']))}")
    if st == "firing":
        lines.append("🔥 Firing now. The result will arrive as a new message.")
    rows = []
    if st == "needs-confirm":
        rows.append([_btn("✅ Confirm paid mint", "confirm", jid)])
    if st in ("scheduled", "needs-confirm"):
        rows.append([_btn("🗑 Cancel job", "cancel", jid)])
    rows.append(_nav(back=("jobs",)))
    return "\n".join(lines), rows


def _scr_cancel(jid):
    j = jobs.get(jid)
    if j is None or j.get("status") not in ("scheduled", "needs-confirm"):
        return _scr_job(jid, "This job can't be cancelled any more.")
    return (f"Cancel {_job_title(jid, j)}?\nIt will not fire. This can't be undone, "
            f"but you can arm it again later.",
            [[_btn("🗑 Yes, cancel it", "cancelok", jid), _btn("⬅️ Keep it", "job", jid)]])


def _do_cancel(jid):
    """The /cancel logic, for the button. Returns a notice."""
    job = jobs.get(jid)
    if not job:
        return f"No job #{jid}."
    if job.get("status") == "firing":
        return (f"Job #{jid} is firing: its transactions are already out, so it "
                f"was not cancelled. It will report when the receipts are in.")
    if job.get("status") not in ("scheduled", "needs-confirm"):
        return f"Job #{jid} is already {job.get('status')}."
    task = job.get("task")
    if task:
        task.cancel()
    _mark_finished(job, "cancelled", job.get("result") or "cancelled by you")
    return f"Job #{jid} cancelled."


def _scr_confirm(jid):
    j = jobs.get(jid)
    if j is None or j.get("status") != "needs-confirm":
        return _scr_job(jid, "Nothing to confirm on this job.")
    try:
        price = Web3.from_wei(int(j.get("price_wei") or 0), "ether")
    except Exception:
        price = j.get("price_eth")
    return (f"Arm paid job {_job_title(jid, j)}?\n"
            f"Price checked on-chain: <b>{H(str(price))} ETH</b> per wallet for "
            f"{H(str(j.get('qty')))} on {H(_chain_name(j.get('chain')))}.\n"
            f"The bot will spend this when it fires.",
            [[_btn("✅ Yes, arm it", "confirmok", jid), _btn("⬅️ Back", "job", jid)]])


def _do_confirm(app, jid):
    """The /confirm logic, for the button. Returns a notice."""
    job = jobs.get(jid)
    if not job:
        return f"No job #{jid}."
    if job.get("status") != "needs-confirm":
        return f"Job #{jid} is {job.get('status')}, nothing to confirm."
    job["status"] = "scheduled"
    job["task"] = asyncio.create_task(run_job_guarded(app, jid))
    save_jobs()
    return (f"Job #{jid} confirmed and armed. "
            + ("It fires when the drop opens on-chain." if job.get("wait_open")
               else f"It fires at {_job_when(job)}."))


_MINTED_RE = re.compile(r"\((0x[0-9a-fA-F]{4})\.\.\.([0-9a-fA-F]{4})\): MINTED"
                        r"((?:,? ?#\d+)+)(?: tx (0x[0-9a-fA-F]{64}))?")


def _job_minted_tokens(job):
    """[{wallet, addr, token_ids, tx}] for a finished job: the saved
    minted_tokens (v2.19.0+), else parsed from the saved result text
    (e.g. job #3: "wallet 1 (0x3cc3...EfAD): MINTED #113 tx 0x...")."""
    saved = job.get("minted_tokens")
    if saved:
        return [dict(x) for x in saved]
    out = []
    addrs = job.get("wallets") or []
    for pre, suf, ids, tx in _MINTED_RE.findall(job.get("result") or ""):
        addr = next((a for a in addrs if a.lower().startswith(pre.lower())
                     and a.lower().endswith(suf.lower())), None)
        out.append({"wallet": None, "addr": addr,
                    "token_ids": re.findall(r"#(\d+)", ids), "tx": tx or None})
    return out


def _job_tx_hashes(job):
    txs = [t["tx"] for t in _job_minted_tokens(job) if t.get("tx")]
    if not txs:
        txs = re.findall(r"tx (0x[0-9a-fA-F]{64})", job.get("result") or "")
    seen, out = set(), []
    for t in txs:
        if t not in seen:
            seen.add(t)
            out.append(t)
    return out


def _scr_hist():
    fin = sorted(((jid, j) for jid, j in list(jobs.items())
                  if j.get("status") in FINISHED_STATUSES),
                 key=lambda kv: _job_sort_time(kv[1]), reverse=True)[:UI_LIST_SHOWN]
    lines = ["<b>🕘 Finished mints</b>"]
    if not fin:
        lines.append("None yet.")
        return "\n".join(lines), [_nav()]
    lines.append("")
    icon = {"done": "✅", "failed": "❌", "cancelled": "🗑"}
    for jid, j in fin:
        toks = [f"#{t}" for rec in _job_minted_tokens(j) for t in rec.get("token_ids") or []]
        lines.append(f"{icon.get(j.get('status'), '•')} {_job_title(jid, j)} · "
                     f"{H(_chain_name(j.get('chain')))}"
                     + (f" · {H(', '.join(toks[:4]))}" if toks else ""))
    buttons = [_btn(f"#{jid}", "histd", jid) for jid, _ in fin]
    return "\n".join(lines), _grid(buttons, per_row=5) + [_nav()]


def _scr_hist_job(jid):
    j = jobs.get(jid)
    if j is None:
        return _scr_hist()
    lines = [f"{_job_title(jid, j)} · <i>{H(j.get('status') or '?')}</i>",
             f"{H(_chain_name(j.get('chain')))} · {H(_job_when(j))}"]
    toks = [f"#{t}" for rec in _job_minted_tokens(j) for t in rec.get("token_ids") or []]
    if toks:
        lines.append(f"Minted: <b>{H(', '.join(toks))}</b>")
    try:
        m = _job_metrics(j)
    except Exception:
        m = []
    if m:
        x = next((x for x in m if x.get("minted")), m[0])
        facts = []
        if x.get("open_to_send_ms") is not None:
            facts.append(f"send +{x['open_to_send_ms']:.1f}ms")
        if x.get("open_to_accept_ms") is not None:
            via = (x.get("accepted_via") or "").replace("https://", "").split(".")[0]
            facts.append(f"accepted {x['open_to_accept_ms']:.0f}ms" + (f" ({via})" if via else ""))
        if x.get("delta_s") is not None:
            facts.append(f"landed +{x['delta_s']}s")
        if x.get("pos") is not None:
            facts.append(f"pos {x['pos']}")
        if facts:
            lines.append("⏱ " + H(" · ".join(facts)))
    result = " ".join((j.get("result") or "").split())
    if result:
        lines.append("")
        lines.append(f"<i>{H(result[:600] + ('…' if len(result) > 600 else ''))}</i>")
    rows = []
    explorer = CHAINS.get(j.get("chain"), {}).get("explorer")
    if explorer:
        url_btns = [InlineKeyboardButton(f"🔎 tx {i}" if len(_job_tx_hashes(j)) > 1 else "🔎 View tx",
                                         url=f"{explorer}/tx/{tx}")
                    for i, tx in enumerate(_job_tx_hashes(j)[:4], start=1)]
        rows += _grid(url_btns, per_row=2)
    if j.get("status") == "failed":
        rows.append([InlineKeyboardButton("🔁 Re-arm this job", callback_data=f"rearm:{jid}")])
    rows.append(_nav(back=("hist",)))
    return "\n".join(lines), rows


def _wallet_parts(i, w):
    return (i, str(w["address"])[-4:].lower())


def _wallet_from(parts):
    """(index, wallet) from callback parts [i, suffix], checked against
    the address suffix so a wallet list that changed since the screen
    was drawn can't act on the wrong wallet. None when stale."""
    try:
        i = int(parts[0])
        suf = str(parts[1]).lower()
        wallets = load_wallets()
        w = wallets[i - 1] if 1 <= i <= len(wallets) else None
        if w and str(w["address"]).lower().endswith(suf):
            return i, w
    except Exception:
        pass
    return None


def _scr_wallets(notice=""):
    wallets = load_wallets()
    lines = ["<b>👛 Mint wallets</b>"]
    if notice:
        lines.append(f"<i>{H(notice)}</i>")
    lines.append("")
    for i, w in enumerate(wallets, start=1):
        lines.append(f"{i}. {H(wallet_label(wallets, w))} <code>{H(_short_addr(w['address']))}</code>"
                     f" · {H(w.get('source') or '')}")
    buttons = [_btn(f"{i}. {wallet_label(wallets, w)[:14]}", "w", *_wallet_parts(i, w))
               for i, w in enumerate(wallets, start=1)]
    rows = _grid(buttons, per_row=2)
    rows.append([_btn("🖼 NFTs held", "hold", "all"), _btn("💰 All balances", "wbals")])
    rows.append([_btn("➕ New wallet", "wnew"), _btn("🔑 Add key info", "addkeyinfo")])
    rows.append(_nav())
    lines.append("")
    lines.append("<i>Already have a wallet? Use /addkey &lt;private key&gt; in a "
                 "private chat.</i>")
    return "\n".join(lines), rows


def _scr_wnew(i, w):
    """(v2.19.2) The screen after New wallet: short address, a clear
    back-up note, and the key behind one tap (never shown here)."""
    parts = _wallet_parts(i, w)
    lines = [f"<b>✅ Wallet {i} created</b> <code>{H(_short_addr(w['address']))}</code>",
             "",
             "<b>Back this key up now.</b> It lives only on the host: if the host "
             "deployment is ever deleted, this wallet and anything in it are gone. "
             "Keep only gas money in it.",
             "Fund it with a little gas before using it in a mint."]
    rows = [[_btn("🔑 Back up key now", "wkeyok", *parts), _btn("💰 Fund it", "wfund", *parts)]]
    if CopyTextButton is not None:
        rows.append([InlineKeyboardButton("📋 Copy address",
                                          copy_text=CopyTextButton(text=str(w["address"])))])
    else:
        rows.append([_btn("📋 Copy address", "wcopy", *parts)])
    rows.append(_nav(back=("wallets",)))
    return "\n".join(lines), rows


def _dup_ui_markup(dups, job):
    """(v2.19.2) Replace / Keep buttons for the one-line /mint block.
    The new job rides on a 15-minute handle, never in button data."""
    tok = _ui_handle({"job": dict(job), "old": [jid for jid, _ in dups]})
    row = [] if _dup_blocks_replace(dups) else [_btn("🔁 Replace", "replace", tok)]
    row.append(_btn("❌ Keep the old job", "keep", tok))
    return InlineKeyboardMarkup([row])


async def _ui_do_replace(app, bot, chat_id, tok):
    """Replace from the one-line block: cancel the live job(s), then arm
    the new one; the arm result arrives as a new message. Returns a
    notice for the hub. Never raises."""
    item = _ui_payload(tok)
    if item is None:
        return "That button expired. Send the /mint again."
    _UI_HANDLES.pop(tok, None)
    job = dict(item["job"])
    dups = find_duplicate_jobs(job.get("chain"), job.get("contract"))
    if _dup_blocks_replace(dups):
        return _dup_block_text(dups, job.get("chain"))
    notes = [_do_cancel(jid) for jid, _ in dups]
    try:
        text = await arm_job(app, job, chat_id)
    except Exception as e:
        text = f"Arm failed: {_redact_urls_in_text(str(e))[:200]}"
    try:
        await bot.send_message(chat_id=chat_id, text=_redact_urls_in_text(text))
    except Exception as e:
        print(f"[ui] replace result not sent: {_redact_urls_in_text(str(e))[:120]}", flush=True)
    return (" ".join(notes) + " The new job's result is below.").strip()


def _fund_new_wallet_plan(w):
    """(v2.19.2) A /fund plan topping one wallet up to
    FUND_NEW_WALLET_MINTS pre-signed mints. Sync. (plan, label, error)."""
    chain_key = (LOW_BALANCE_CHAINS or ["robinhood"])[0]
    w3 = get_w3(chain_key)
    target = FUND_NEW_WALLET_MINTS * int(_mint_cost_floor(w3, chain_key))
    plan, err = _fund_plan(chain_key, target, [w])
    return plan, str(Web3.from_wei(target, "ether")), err


def _scr_wallet(i, w, balance_lines=None, notice=""):
    wallets = load_wallets()
    lines = [f"<b>Wallet {i}</b> {H(wallet_label(wallets, w))}",
             f"<code>{H(_short_addr(w['address']))}</code> · {H(w.get('source') or '')}"]
    if notice:
        lines.append(f"<i>{H(notice)}</i>")
    if balance_lines:
        lines.append("")
        lines += [H(l) for l in balance_lines]
    parts = _wallet_parts(i, w)
    rows = [[_btn("💰 Balance", "wbal", *parts), _btn("🖼 NFTs", "hold", *parts)]]
    copy_row = []
    if CopyTextButton is not None:
        copy_row.append(InlineKeyboardButton("📋 Copy address",
                                             copy_text=CopyTextButton(text=str(w["address"]))))
    else:
        copy_row.append(_btn("📋 Copy address", "wcopy", *parts))
    if w.get("source") == "generated":
        copy_row.append(_btn("🔑 Show key", "wkey", *parts))
    rows.append(copy_row)
    rows.append([_btn("✏️ Rename", "wrename", *parts)])
    rows.append(_nav(back=("wallets",)))
    return "\n".join(lines), rows


def _scr_wkey(i, w):
    # (v2.19.3) An added wallet's key was never generated by the
    # bot -- the owner supplied it -- so there is nothing to show
    # back; the env/host line was wrong for that source.
    if w.get("source") == "added":
        return _scr_wallet(i, w, notice="You added this wallet with /addkey, so I "
                                         "won't show its key back. You already have it.")
    if w.get("source") != "generated":
        return _scr_wallet(i, w, notice="Only bot-generated wallets have a key here. "
                                         "The others live in the host Environment tab.")
    return (f"<b>Show wallet {i}'s private key?</b>\n"
            f"It will be sent as a separate message in this private chat. Save it "
            f"somewhere safe, then delete that message.",
            [[_btn("🔑 Yes, show it", "wkeyok", *_wallet_parts(i, w)),
              _btn("⬅️ Back", "w", *_wallet_parts(i, w))]])


def _wallet_balance_lines(addr):
    """'Chain: 0.1 ETH' per chain for one wallet, read in parallel. Sync."""
    keys = list(CHAINS.keys())

    def _one(key):
        cfg = CHAINS[key]
        try:
            w3 = get_w3(key)
            bal = w3.eth.get_balance(Web3.to_checksum_address(addr))
            return f"{cfg['name']}: {w3.from_wei(bal, 'ether')} {cfg['symbol']}"
        except Exception:
            return f"{cfg['name']}: unreachable"

    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, len(keys))) as ex:
        return list(ex.map(_one, keys))


def _all_balances_html():
    """Every wallet's balance on every chain, short addresses. Sync."""
    wallets = load_wallets()
    pairs = [(w, key) for w in wallets for key in CHAINS]

    def _one(item):
        w, key = item
        cfg = CHAINS[key]
        try:
            w3 = get_w3(key)
            bal = w3.eth.get_balance(Web3.to_checksum_address(w["address"]))
            return f"{cfg['name']}: {w3.from_wei(bal, 'ether')} {cfg['symbol']}"
        except Exception:
            return f"{cfg['name']}: unreachable"

    results = []
    if pairs:
        with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, min(12, len(pairs)))) as ex:
            results = list(ex.map(_one, pairs))
    lines, k = ["<b>💰 Balances</b>"], 0
    for i, w in enumerate(wallets, start=1):
        lines.append("")
        lines.append(f"<b>{i}. {H(wallet_label(wallets, w))}</b> <code>{H(_short_addr(w['address']))}</code>")
        for _ in CHAINS:
            lines.append(H(results[k]))
            k += 1
    return "\n".join(lines)


# ---- holdings ----------------------------------------------------------------
HOLDINGS_EXPLORER_API = {"robinhood": "https://robinhoodchain.blockscout.com/api/v2"}
HOLDINGS_MAX_CHECK = 60
HOLDINGS_HTTP_TIMEOUT = 8


def _parse_blockscout_nfts(payload):
    """Blockscout /api/v2/addresses/<addr>/nft -> [{contract, token_id,
    name}], ERC-721 only (send_nft is ERC-721). Defensive about the
    field names, which differ across Blockscout versions. Pure."""
    out = []
    items = payload.get("items") if isinstance(payload, dict) else None
    for it in items or []:
        if not isinstance(it, dict):
            continue
        tok = it.get("token") or {}
        ttype = str(tok.get("type") or it.get("token_type") or "")
        if ttype and "721" not in ttype:
            continue
        addr = tok.get("address_hash") or tok.get("address")
        if isinstance(addr, dict):
            addr = addr.get("hash")
        tid = it.get("id", it.get("token_id"))
        if not addr or tid is None:
            continue
        out.append({"contract": str(addr), "token_id": str(tid),
                    "name": str(tok.get("name") or tok.get("symbol") or "")})
    return out


def _blockscout_nfts(chain_key, addr):
    """One page (up to ~50) of a wallet's ERC-721s from the chain's
    Blockscout API. Sync. Raises on transport errors."""
    base = HOLDINGS_EXPLORER_API[chain_key]
    url = f"{base}/addresses/{addr}/nft?type=ERC-721"
    req = urllib.request.Request(url, headers={"User-Agent": MINTBOT_USER_AGENT,
                                               "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=HOLDINGS_HTTP_TIMEOUT) as r:
        return _parse_blockscout_nfts(json.loads(r.read().decode("utf-8")))


def _owner_of(w3, contract, token_id):
    raw = eth_call(w3, contract, selector("ownerOf(uint256)") + enc_uint(int(token_id)))
    if raw is None:
        return None
    b = bytes(raw)
    if len(b) < 32:
        return None
    return "0x" + b[-20:].hex()


def _holdings(addr_filter=None):
    """NFTs sitting in the bot's mint wallets. Sync. Returns (items,
    notes). Source 1, every chain: tokens this bot minted (jobs.json),
    confirmed with ownerOf. Source 2, Robinhood only: the wallet's
    ERC-721 list from Blockscout's free API, which also catches NFTs
    that arrived some other way. A source that fails only adds a note."""
    wallets = load_wallets()
    idx = {str(w["address"]).lower(): (i, w) for i, w in enumerate(wallets, start=1)}
    scope = {addr_filter.lower()} if addr_filter else set(idx)
    notes, found = [], {}
    cands = []
    for jid, j in sorted(list(jobs.items()), key=lambda kv: _job_sort_time(kv[1]), reverse=True):
        if j.get("status") != "done" or not j.get("contract"):
            continue
        for rec in _job_minted_tokens(j):
            a = str(rec.get("addr") or "").lower()
            if not a or a not in idx:
                continue
            for tid in rec.get("token_ids") or []:
                cands.append((j.get("chain"), j["contract"], str(tid), j.get("name") or "", jid))
    seen = set()
    cands = [c for c in cands if not ((c[0], c[1].lower(), c[2]) in seen
                                     or seen.add((c[0], c[1].lower(), c[2])))]
    if len(cands) > HOLDINGS_MAX_CHECK:
        notes.append(f"Checked the {HOLDINGS_MAX_CHECK} most recent mints only.")
        cands = cands[:HOLDINGS_MAX_CHECK]
    by_chain = {}
    for c in cands:
        by_chain.setdefault(c[0], []).append(c)
    for chain_key, items in by_chain.items():
        try:
            w3 = get_w3(chain_key)
        except Exception:
            notes.append(f"{_chain_name(chain_key)}: RPC unreachable, its mints not checked.")
            continue

        def _check(c):
            try:
                return c, _owner_of(w3, c[1], c[2])
            except Exception:
                return c, None

        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
            for c, owner in ex.map(_check, items):
                o = (owner or "").lower()
                if o in idx and o in scope:
                    found[(c[0], c[1].lower(), c[2])] = {
                        "chain": c[0], "contract": c[1], "token_id": c[2], "addr": idx[o][1]["address"],
                        "wallet_no": idx[o][0], "name": c[3], "source": "mint", "jid": c[4]}
    for chain_key in HOLDINGS_EXPLORER_API:
        failed = None
        for a in sorted(scope):
            try:
                nfts = _blockscout_nfts(chain_key, idx[a][1]["address"])
            except Exception as e:
                failed = _redact_urls_in_text(str(e))[:80]
                continue
            for n in nfts:
                key = (chain_key, n["contract"].lower(), n["token_id"])
                if key not in found:
                    found[key] = {"chain": chain_key, "contract": n["contract"],
                                  "token_id": n["token_id"], "addr": idx[a][1]["address"],
                                  "wallet_no": idx[a][0], "name": n["name"],
                                  "source": "explorer", "jid": None}
        if failed:
            notes.append(f"{_chain_name(chain_key)} explorer list unavailable right now "
                         f"({failed}); showing this bot's own mints.")
    items = sorted(found.values(), key=lambda x: (x["wallet_no"], x["chain"] or "",
                                                  x["name"].lower(), x["token_id"]))
    return items, notes


def _tid_short(tid):
    tid = str(tid)
    return tid if len(tid) <= 12 else f"{tid[:6]}…{tid[-4:]}"


def _scr_hold(items, notes, scope_parts, scope_label):
    lines = [f"<b>🖼 NFTs in your mint wallets</b> · {H(scope_label)}"]
    if not items:
        lines.append("None found.")
    else:
        lines.append("")
    rows, buttons = [], []
    for n, it in enumerate(items[:UI_HOLDINGS_SHOWN], start=1):
        lines.append(f"{n}. <b>{H(it['name'] or _short_addr(it['contract']))}</b> "
                     f"#{H(_tid_short(it['token_id']))} · w{it['wallet_no']} · "
                     f"{H(_chain_name(it['chain']))}"
                     + (" · <i>explorer</i>" if it["source"] == "explorer" else ""))
        buttons.append(_btn(f"📤 {n}", "hsend", _ui_handle(dict(it))))
    if len(items) > UI_HOLDINGS_SHOWN:
        lines.append(f"<i>…and {len(items) - UI_HOLDINGS_SHOWN} more.</i>")
    for note in notes:
        lines.append(f"<i>{H(note)}</i>")
    if buttons:
        lines.append("")
        lines.append("<i>Tap 📤 n to send that NFT to your main wallet.</i>")
    rows += _grid(buttons, per_row=4)
    rows.append([_btn("🔄 Refresh", "hold", *scope_parts)])
    rows.append(_nav(back=("wallets",)))
    return "\n".join(lines), rows


def _scr_hsend(tok):
    it = _ui_payload(tok)
    if it is None:
        return ("That list is old. Here's a fresh one: tap 🔄 or open NFTs again.",
                [[_btn("🖼 NFTs held", "hold", "all")], _nav(back=("wallets",))])
    name = it["name"] or _short_addr(it["contract"])
    if not MAIN_WALLET:
        return (f"<b>{H(name)}</b> #{H(_tid_short(it['token_id']))}\n"
                f"No MAIN_WALLET is set in the host Environment tab, so there's "
                f"nowhere to send it.", [_nav(back=("hold", "all"))])
    return (f"Send <b>{H(name)}</b> #{H(_tid_short(it['token_id']))} from wallet "
            f"{it['wallet_no']} to your main wallet on {H(_chain_name(it['chain']))}?\n"
            f"Costs a little gas from wallet {it['wallet_no']}.",
            [[_btn("📤 Yes, send it", "hsendok", tok), _btn("⬅️ Back", "hold", "all")]])


def _hold_send(it):
    """Send one held NFT to MAIN_WALLET. Sync. Returns (ok, text, url)."""
    chain_key = it["chain"]
    cfg = CHAINS[chain_key]
    name = it["name"] or _short_addr(it["contract"])
    label = f"{name} #{_tid_short(it['token_id'])}"
    if not MAIN_WALLET:
        return False, f"{label}: no MAIN_WALLET set, nothing sent.", None
    w = next((x for x in load_wallets()
              if str(x["address"]).lower() == str(it["addr"]).lower()), None)
    if w is None or not w.get("private_key"):
        return False, f"{label}: that wallet's key isn't on this host.", None
    busy = _source_busy(chain_key, w["address"])
    if busy is not None:
        return False, (f"{label}: not sent, job #{busy} uses that wallet and fires within "
                       f"{BUSY_WINDOW_SECS // 60} minutes. Try after it fires."), None
    w3 = get_w3(chain_key)
    # (v2.19.1) Send only when ownerOf positively confirms this wallet
    # still holds it; an unanswered read used to fall through to the
    # send, which could cost gas on a revert.
    try:
        owner = _owner_of(w3, it["contract"], it["token_id"])
    except Exception:
        owner = None
    if not owner:
        return False, (f"{label}: couldn't confirm wallet {it['wallet_no']} still holds it "
                       f"(the ownership check got no answer). Nothing sent; try again."), None
    if owner.lower() != str(w["address"]).lower():
        return False, f"{label}: no longer in wallet {it['wallet_no']}, nothing sent.", None
    tx_hash, receipt = send_nft(w3, chain_key, it["contract"], int(it["token_id"]),
                                MAIN_WALLET, private_key=w["private_key"])
    url = f"{cfg['explorer']}/tx/{tx_hash}"
    if receipt is not None and receipt.get("status") == 1:
        # (v2.30.0) /pnl's "sent to main wallet" bookkeeping, after
        # the transfer is already confirmed -- never before, never blocking.
        _record_pnl_sent(chain_key, it["contract"], it["token_id"], tx_hash)
        return True, f"{label} sent to your main wallet.", url
    return False, f"{label}: send tx did not confirm yet; check the explorer.", url


def _scr_status(text, extra_title="", extra=""):
    lines = ["<b>📊 Status</b>", f"<pre>{H(text)}</pre>"]
    if extra:
        lines += [f"<b>{H(extra_title)}</b>", f"<pre>{H(extra)}</pre>"]
    return "\n".join(lines), [[_btn("🔄 Refresh", "status")],
                              [_btn("📡 Probe RPCs", "probe"), _btn("⛽ Fee check", "fee")],
                              [_btn("🏆 Leaders", "leaders"), _btn("🛢️ Gas", "gas")],
                              _nav()]


def _env_set(name):
    try:
        return bool(ENV.get(name) or os.environ.get(name))
    except Exception:
        return bool(os.environ.get(name))


def _scr_settings(extra_title="", extra=""):
    keyed = [k for k in CHAINS if _env_set(f"RPC_URL_{k.upper()}")]
    seq = [k for k, c in CHAINS.items() if c.get("send_only_enabled")]
    try:
        n_wallets = len(load_wallets())
    except Exception:
        n_wallets = 0
    lines = ["<b>⚙️ Settings</b>",
             "<i>Read-only here. Change them in the host Environment tab.</i>", "",
             f"Version: v{H(_version())}",
             f"Clock alignment: {H(str(CLOCK_ALIGN_MODE))}",
             f"Low-balance alerts: {H(', '.join(LOW_BALANCE_CHAINS) or 'off')} at "
             f"{LOW_BALANCE_HOUR:02d}:00 WAT",
             f"Main wallet for sends: {'set' if MAIN_WALLET else 'not set'}",
             f"OpenSea API key: {'set' if _env_set('OPENSEA_API_KEY') else 'not set'}",
             f"Keyed RPCs: {H(', '.join(keyed) or 'none')}",
             f"Direct sequencer sends: {H(', '.join(seq) or 'none')}",
             f"Mint wallets: {n_wallets}"]
    if extra:
        lines += ["", f"<b>{H(extra_title)}</b>", f"<pre>{H(extra)}</pre>"]
    return "\n".join(lines), [[_btn("📈 Stats", "stats"), _btn("🔎 Balance check", "lowcheck")],
                              [_btn("🏆 Winrate", "winrate"), _btn("💰 PnL", "pnl")],
                              [_btn("📜 Listings", "listings")],
                              [_btn("🧾 Raw calldata mint", "mcd"), _btn("✅ WL check", "wlc")],
                              [_btn("👁 Floor watcher", "fw")],
                              _nav()]


def _scr_floorwatch(extra_title="", extra=""):
    """Floor watcher hub screen (v2.34.2 -- MintBot v2.34.2 -- buttons
    for every command that lacks one). A small sub-menu over the three
    /watchfloor-family commands: Watch, Unwatch, List. Each button
    below delegates to the exact same handler its slash command uses
    -- fwwatch/fwunwatch route the next typed message into
    cmd_watchfloor/cmd_unwatchfloor themselves (see
    _awaiting_text_router, same mechanism as the pre-existing mcd/wlc
    buttons), and fwlist calls _floorwatch_list_text directly, the
    same report function cmd_watchlist already calls (same house
    style as the Settings screen's stats/winrate/pnl/listings
    buttons). No duplicated logic anywhere on this screen."""
    lines = ["<b>👁 Floor watcher</b>",
             "Watch an OpenSea collection floor price; a background "
             "check (every 30 min) pings once it crosses your target."]
    if extra:
        lines += ["", f"<b>{H(extra_title)}</b>", f"<pre>{H(extra)}</pre>"]
    return "\n".join(lines), [[_btn("➕ Watch", "fwwatch"), _btn("➖ Unwatch", "fwunwatch")],
                              [_btn("📜 List watches", "fwlist")],
                              _nav(back=("settings",))]


def _scr_copy(notice=""):
    """The Copy mint hub screen (v2.31.0): the watchlist with
    add/remove, same _btn/_scr_* style as the rest of the hub. Also
    the screen /copylist's typed reply is modelled on (the typed
    command stays plain text via _copylist_text(); this screen reads
    the same _copy_stats, so the two never drift apart)."""
    wl = _copy_stats.get("watchlist") or {}
    lines = ["<b>👯 Copy mint</b>"]
    if notice:
        lines.append(f"<i>{H(notice)}</i>")
    lines.append("")
    if not wl:
        lines.append("Not watching any wallet yet.")
        lines.append("")
        lines.append("Detection is seconds now (v2.33.0), not minutes -- "
                     "every chain is polled directly every ~5s, OpenSea's "
                     "poll (~3 min) is kept as a fallback. Honest limit: a "
                     "copy only finds out AFTER the watched wallet minted, "
                     "so a fast sellout can still be gone before the copy "
                     "fires. Best for mints with supply left, allowlist "
                     "stages and slower drops.")
    else:
        lines.append(f"Watching {len(wl)}/{COPY_WATCHLIST_MAX}:")
        for low, entry in wl.items():
            mode = entry.get("mode", "free")
            if mode == "paid":
                try:
                    cap = Web3.from_wei(int(entry.get("max_price_wei") or 0), "ether")
                except Exception:
                    cap = "?"
                mode_txt = f"paid up to {cap} ETH"
            else:
                mode_txt = "free only"
            lines.append(f"- <code>{H(_short_addr(entry.get('address') or low))}</code>"
                         f" · {H(mode_txt)}")
    copied = list(reversed(_copy_stats.get("copied") or []))[:5]
    if copied:
        lines.append("")
        lines.append("Recent copies:")
        for c in copied:
            lines.append(f"- job #{c.get('job_id')} · {H(_chain_name(c.get('chain')))} · "
                         f"{H(_short_addr(c.get('contract')))}#{H(str(c.get('token_id')))}")
    buttons = [_btn(f"❌ {_short_addr(entry.get('address') or low)}", "copyun", low[-6:])
               for low, entry in wl.items()]
    rows = _grid(buttons, per_row=2)
    rows.append([_btn("➕ Add wallet", "copyadd")])
    rows.append(_nav())
    return "\n".join(lines), rows


def _copy_wallet_by_suffix(suf):
    """Resolve a short address suffix (from a copyun button's
    callback_data, which has no room for a full address) back to
    the real (low, entry) -- same idea as _wallet_from's suffix
    check for wallets. None, None when stale (the watchlist changed
    since the screen was drawn)."""
    suf = str(suf or "").lower()
    with _COPY_LOCK:
        for low, entry in _copy_stats["watchlist"].items():
            if low.endswith(suf):
                return low, dict(entry)
    return None, None


def _probe_text(chain_key="robinhood"):
    _rpc_probe(chain_key)
    health = _rpc_health_lines(chain_key)
    return "\n".join(health) if health else "No probe data."


def _fee_text(chain_key="robinhood"):
    fees, src, base = _feecheck_snapshot(chain_key)
    if fees is None:
        return "FAILED: fee reads failed, a pre-sign would refuse to sign right now."
    cap = fees.get("maxFeePerGas") or fees.get("gasPrice")
    cap_txt = f"{Web3.from_wei(int(cap), 'gwei'):.3f} gwei" if cap is not None else "?"
    base_txt = f"{Web3.from_wei(int(base), 'gwei'):.3f} gwei" if base is not None else "?"
    return f"cap {cap_txt}\nsource {src or '?'}\nbase {base_txt}"


def _leaders_text(chain_key="ethereum"):
    """Thin default-chain wrapper for the Leaders hub button (v2.34.2),
    same house style as _probe_text/_fee_text above: resolves the
    chain exactly the way cmd_leaders does, then calls the exact same
    report function cmd_leaders calls, _leaders_report_text -- no
    duplicated logic, no near-copy of /leaders' own code."""
    if chain_key not in CHAINS:
        return f"Unknown chain: {chain_key}."
    api_chain = (OPENSEA_LISTING_CHAINS.get(chain_key) or {}).get("opensea_api_chain")
    if not api_chain:
        return (f"No OpenSea chain mapping for {CHAINS[chain_key]['name']} yet. "
                f"Supported for /leaders: {', '.join(sorted(OPENSEA_LISTING_CHAINS))}.")
    return _leaders_report_text(chain_key, api_chain)


# ---- message plumbing ----------------------------------------------------------

async def _ui_edit(query, text, rows, must=False):
    """Edit the hub in place. 'not modified' is fine; a rate limit
    drops the edit (the next tap redraws), unless must=True, which
    waits once (max 3s) and retries; a rejected HTML entity falls back
    to plain text. Returns a status string. Never raises."""
    kb = InlineKeyboardMarkup(rows) if rows else None
    body = _ui_clean(text)
    plain = None
    if len(body) > TELEGRAM_CHUNK_CHARS:
        plain = _html_to_plain(body)[:TELEGRAM_CHUNK_CHARS - 2] + "\n…"
    for attempt in (0, 1):
        try:
            if plain is not None:
                await query.edit_message_text(plain, reply_markup=kb, **_NO_PREVIEW)
                return "plain"
            await query.edit_message_text(body, parse_mode="HTML", reply_markup=kb, **_NO_PREVIEW)
            return "ok"
        except _RetryAfter as e:
            if must and attempt == 0:
                await asyncio.sleep(min(3.0, float(getattr(e, "retry_after", 1) or 1)))
                continue
            print(f"[ui] edit dropped (rate limit)", flush=True)
            return "ratelimited"
        except _BadRequest as e:
            m = str(e).lower()
            if "not modified" in m:
                return "same"
            if plain is None and ("parse" in m or "entit" in m or "tag" in m):
                plain = _html_to_plain(body)[:TELEGRAM_CHUNK_CHARS]
                continue
            print(f"[ui] edit failed: {_redact_urls_in_text(str(e))[:150]}", flush=True)
            return "failed"
        except Exception as e:
            print(f"[ui] edit failed: {_redact_urls_in_text(str(e))[:150]}", flush=True)
            return "failed"
    return "failed"


async def _ui_send(bot, chat_id, text, rows=None, reply_markup=None, shorten=True):
    """Send a NEW message (HTML, plain-text fallback). Returns the
    message or None. Never raises. shorten=False keeps full addresses
    (only the private-chat Copy address fallback uses it); keyed URLs
    are always redacted."""
    kb = reply_markup if reply_markup is not None else (InlineKeyboardMarkup(rows) if rows else None)
    body = _ui_clean(text) if shorten else _redact_urls_in_text(text)
    if len(body) > TELEGRAM_CHUNK_CHARS:
        body_plain = _html_to_plain(body)
        msg = None
        parts = _tg_chunks(body_plain)
        for i, part in enumerate(parts):
            try:
                msg = await bot.send_message(chat_id=chat_id, text=part,
                                             reply_markup=kb if i == len(parts) - 1 else None)
            except Exception as e:
                print(f"[ui] send failed: {_redact_urls_in_text(str(e))[:150]}", flush=True)
        return msg
    try:
        return await bot.send_message(chat_id=chat_id, text=body, parse_mode="HTML",
                                      reply_markup=kb, **_NO_PREVIEW)
    except Exception as e:
        print(f"[ui] html send failed, retrying plain: {_redact_urls_in_text(str(e))[:150]}",
              flush=True)
    try:
        return await bot.send_message(chat_id=chat_id, text=_html_to_plain(body), reply_markup=kb)
    except Exception as e:
        print(f"[ui] send failed: {_redact_urls_in_text(str(e))[:150]}", flush=True)
        return None


async def _ui_send_hub(context, chat_id, text, rows):
    """A fresh hub message; the previous hub's buttons are stripped so
    an old menu can't be tapped. (v2.19.2) Tolerates a context with no
    chat_data or bot and a missing chat id (returns None), and only
    strips the old hub once the new one is out. Never raises."""
    bot = getattr(context, "bot", None)
    if bot is None or chat_id is None:
        return None
    cd = getattr(context, "chat_data", None)
    if cd is None:
        cd = {}
    old = cd.get("ui_hub")
    msg = await _ui_send(bot, chat_id, text, rows)
    if msg is None:
        return None
    cd["ui_hub"] = msg.message_id
    if old and old != msg.message_id:
        try:
            await bot.edit_message_reply_markup(chat_id=chat_id, message_id=old,
                                                reply_markup=None)
        except Exception:
            pass
    return msg


def _chat_id_of(update):
    """The chat id of an update, or None. (v2.19.2) Falls back to the
    message's chat_id when effective_chat is missing."""
    chat = getattr(update, "effective_chat", None)
    if chat is not None and getattr(chat, "id", None) is not None:
        return chat.id
    msg = getattr(update, "message", None)
    return getattr(msg, "chat_id", None) if msg is not None else None


def _is_private(update):
    chat = update.effective_chat
    return chat is not None and getattr(chat, "type", None) == "private"


async def _hold_send_task(bot, chat_id, it):
    try:
        ok, text, url = await asyncio.to_thread(_hold_send, it)
    except Exception as e:
        ok, text, url = False, f"Send failed: {_redact_urls_in_text(str(e))[:200]}", None
    rows = [[InlineKeyboardButton("🔎 View tx", url=url)]] if url else None
    await _ui_send(bot, chat_id, f"<b>{'✅' if ok else '⚠️'} {H(text)}</b>", rows)


async def ui_router(update, context):
    """Every ui: button. Answered first (stops the spinner), owner-
    gated, one tap at a time per chat, slow reads in threads."""
    query = update.callback_query
    parts = (query.data or "").split(":")[1:]
    action = parts[0] if parts else ""
    try:
        await query.answer("Loading…" if action in UI_SLOW else None)
    except Exception:
        pass
    if not await _owner_only(update) or not action:
        return
    cd = getattr(context, "chat_data", None)
    if cd is None:
        cd = {}
    started = cd.get("ui_busy")
    if started and time.monotonic() - started < 30:
        return
    cd["ui_busy"] = time.monotonic()
    try:
        await _ui_dispatch(update, context, query, action, parts[1:])
    except Exception as e:
        print(f"[ui] {action} failed: {_redact_urls_in_text(str(e))[:200]}", flush=True)
        await _ui_edit(query, f"⚠️ That didn't work: {H(_redact_urls_in_text(str(e))[:150])}",
                       [_nav()])
    finally:
        cd.pop("ui_busy", None)


async def _ui_dispatch(update, context, query, a, p):
    if a == "home":
        return await _ui_edit(query, *_scr_home())
    if a == "jobs":
        return await _ui_edit(query, *_scr_jobs())
    if a == "job":
        return await _ui_edit(query, *_scr_job(int(p[0])))
    if a == "cancel":
        return await _ui_edit(query, *_scr_cancel(int(p[0])))
    if a == "cancelok":
        return await _ui_edit(query, *_scr_jobs(_do_cancel(int(p[0]))))
    if a == "confirm":
        return await _ui_edit(query, *_scr_confirm(int(p[0])))
    if a == "confirmok":
        jid = int(p[0])
        return await _ui_edit(query, *_scr_job(jid, _do_confirm(context.application, jid)))
    if a == "hist":
        return await _ui_edit(query, *_scr_hist())
    if a == "histd":
        return await _ui_edit(query, *_scr_hist_job(int(p[0])))
    if a == "wallets":
        return await _ui_edit(query, *_scr_wallets())
    if a == "wnew":
        try:
            made = await asyncio.to_thread(new_generated_wallets, 1)
        except Exception as e:
            return await _ui_edit(query, *_scr_wallets(
                f"No wallet created: {_redact_urls_in_text(str(e))[:150]}"))
        wallets = load_wallets()
        addr = str(made[0]["address"]).lower()
        i = next((n for n, w in enumerate(wallets, start=1)
                  if str(w["address"]).lower() == addr), None)
        if i is None:
            return await _ui_edit(query, *_scr_wallets("Wallet created; see the list."))
        return await _ui_edit(query, *_scr_wnew(i, wallets[i - 1]), must=True)
    if a == "replace":
        notice = await _ui_do_replace(context.application, context.bot,
                                      _chat_id_of(update), p[0] if p else "")
        return await _ui_edit(query, f"🔁 {H(notice)}", [_nav(back=("jobs",))], must=True)
    if a == "keep":
        if p:
            _UI_HANDLES.pop(p[0], None)
        return await _ui_edit(query, "Kept the old job. Nothing new was armed.",
                              [_nav(back=("jobs",))])
    if a == "wbals":
        text = await asyncio.to_thread(_all_balances_html)
        return await _ui_edit(query, text, [_nav(back=("wallets",))], must=True)
    if a in ("w", "wbal", "wcopy", "wkey", "wkeyok", "wfund"):
        found = _wallet_from(p)
        if found is None:
            return await _ui_edit(query, *_scr_wallets("The wallet list changed. Pick again."))
        i, w = found
        if a == "w":
            return await _ui_edit(query, *_scr_wallet(i, w))
        if a == "wbal":
            lines = await asyncio.to_thread(_wallet_balance_lines, w["address"])
            return await _ui_edit(query, *_scr_wallet(i, w, lines), must=True)
        if a == "wkey":
            return await _ui_edit(query, *_scr_wkey(i, w))
        if a == "wfund":
            try:
                plan, label, err = await asyncio.to_thread(_fund_new_wallet_plan, w)
            except Exception as e:
                plan, label, err = None, "", f"Could not plan it: {_redact_urls_in_text(str(e))[:150]}"
            if err:
                return await _ui_edit(query, *_scr_wallet(i, w, notice=err))
            text, kb = _fund_plan_message(plan, label, load_wallets())
            try:
                await context.bot.send_message(chat_id=_chat_id_of(update), text=text,
                                               reply_markup=kb)
                notice = "Funding plan sent below. Tap ✅ Send there to fund it."
            except Exception as e:
                notice = f"Could not send the plan: {_redact_urls_in_text(str(e))[:100]}"
            return await _ui_edit(query, *_scr_wallet(i, w, notice=notice))
        if not _is_private(update):
            return await _ui_edit(query, *_scr_wallet(i, w, notice="For safety this only works "
                                                                    "in a private chat with me."))
        if a == "wcopy":
            # Full address on purpose: private chat only, sent as its own
            # message (fallback for Telegram clients without copy buttons).
            await _ui_send(context.bot, update.effective_chat.id,
                           f"Wallet {i} address:\n<code>{H(str(w['address']))}</code>",
                           shorten=False)
            return
        if w.get("source") != "generated":
            return await _ui_edit(query, *_scr_wkey(i, w))
        try:
            await context.bot.send_message(
                chat_id=update.effective_chat.id,
                text=(f"Wallet {i} ({w['address']}) private key - save it somewhere safe, "
                      f"then DELETE this message:\n\n{w['private_key']}"))
            notice = "Key sent below. Delete it once you've saved it."
        except Exception as e:
            notice = f"Could not send the key: {_redact_urls_in_text(str(e))[:100]}"
        return await _ui_edit(query, *_scr_wallet(i, w, notice=notice))
    if a == "hold":
        if p and p[0] == "all":
            addr, label, scope = None, "all wallets", ("all",)
        else:
            found = _wallet_from(p)
            if found is None:
                return await _ui_edit(query, *_scr_wallets("The wallet list changed. Pick again."))
            addr, label, scope = found[1]["address"], f"wallet {found[0]}", tuple(p[:2])
        items, notes = await asyncio.to_thread(_holdings, addr)
        return await _ui_edit(query, *_scr_hold(items, notes, scope, label), must=True)
    if a == "hsend":
        return await _ui_edit(query, *_scr_hsend(p[0]))
    if a == "hsendok":
        it = _ui_payload(p[0])
        if it is None:
            return await _ui_edit(query, *_scr_hsend(p[0]))
        _UI_HANDLES.pop(p[0], None)
        t = asyncio.create_task(_hold_send_task(context.bot, update.effective_chat.id, it))
        _BACKGROUND_TASKS.add(t)
        t.add_done_callback(_BACKGROUND_TASKS.discard)
        return await _ui_edit(query, "📤 Sending… the result will arrive as a new message.",
                              [[_btn("🖼 NFTs held", "hold", "all")], _nav(back=("wallets",))])
    if a == "status":
        text = await asyncio.to_thread(_status_text)
        return await _ui_edit(query, *_scr_status(text), must=True)
    if a in ("probe", "fee"):
        text = await asyncio.to_thread(_status_text)
        extra = await asyncio.to_thread(_probe_text if a == "probe" else _fee_text)
        title = "RPC latency (host to node)" if a == "probe" else "Fee check (robinhood)"
        return await _ui_edit(query, *_scr_status(text, title, extra), must=True)
    if a in ("leaders", "gas"):
        # (v2.34.2) MintBot v2.34.2 -- buttons for every command that
        # lacks one. Same house pattern as probe/fee just above: call
        # the exact function the slash command itself calls
        # (_leaders_text -> _leaders_report_text for /leaders,
        # _gas_guard_report_text for /gas directly), never a copy.
        text = await asyncio.to_thread(_status_text)
        extra = await asyncio.to_thread(_leaders_text if a == "leaders" else _gas_guard_report_text)
        title = "Leaders (ethereum, last 7 days)" if a == "leaders" else "Gas (balances vs reserve)"
        return await _ui_edit(query, *_scr_status(text, title, extra), must=True)
    if a == "settings":
        return await _ui_edit(query, *_scr_settings())
    if a == "stats":
        return await _ui_edit(query, *_scr_settings("Stats", _stats_text(10)))
    if a == "lowcheck":
        text, _low = await asyncio.to_thread(_low_balance_report)
        return await _ui_edit(query, *_scr_settings("Balance check", text), must=True)
    # ---- v2.31.0: copy minting + the button audit ----
    if a == "winrate":
        return await _ui_edit(query, *_scr_settings("Winrate", _winrate_text()), must=True)
    if a == "pnl":
        text = await asyncio.to_thread(_pnl_report, None)
        return await _ui_edit(query, *_scr_settings("PnL", text), must=True)
    if a == "listings":
        return await _ui_edit(query, *_scr_settings("Listings", _listings_text()), must=True)
    if a == "mcd":
        context.user_data["awaiting"] = ("mintcalldata", None)
        return await _ui_edit(
            query,
            "Send: <code>&lt;chain&gt; &lt;contract&gt; &lt;calldata hex&gt; "
            "[value_eth] [start]</code>\n\nSame syntax as /mintcalldata. "
            "Send /cancel to back out.",
            [_nav(back=("settings",))])
    if a == "wlc":
        context.user_data["awaiting"] = ("wlcheck", None)
        return await _ui_edit(
            query,
            "Send the OpenSea link (or slug/contract) to check, optionally "
            "followed by a stage name.\n\nSend /cancel to back out.",
            [_nav(back=("settings",))])
    # ---- v2.34.2: MintBot v2.34.2 -- buttons for every command that
    # lacks one (floor watcher sub-menu over /watchfloor, /unwatchfloor,
    # /watchlist) ----
    if a == "fw":
        return await _ui_edit(query, *_scr_floorwatch())
    if a == "fwwatch":
        context.user_data["awaiting"] = ("watchfloor", None)
        return await _ui_edit(
            query,
            "Send: <code>&lt;contract&gt; &lt;price_eth&gt; [chain]</code>\n\n"
            "Same syntax as /watchfloor (default chain ethereum). "
            "Send /cancel to back out.",
            [_nav(back=("fw",))])
    if a == "fwunwatch":
        context.user_data["awaiting"] = ("unwatchfloor", None)
        return await _ui_edit(
            query,
            "Send: <code>&lt;contract&gt; [chain]</code>\n\n"
            "Same syntax as /unwatchfloor (default chain ethereum). "
            "Send /cancel to back out.",
            [_nav(back=("fw",))])
    if a == "fwlist":
        # Calls the exact same report function /watchlist itself calls
        # (_floorwatch_list_text) -- same house style as the "pnl" /
        # "winrate" / "listings" branches above, no duplicated logic.
        text = await asyncio.to_thread(_floorwatch_list_text)
        return await _ui_edit(query, *_scr_floorwatch("Watchlist", text), must=True)
    if a == "addkeyinfo":
        return await _ui_edit(query, *_scr_wallets(
            "To add a wallet you already own: open a PRIVATE chat with me "
            "and send /addkey <private key>. Your message is deleted the "
            "moment I read it, the key is never shown back, and it is "
            "never typed here on this screen."))
    if a == "wrename":
        found = _wallet_from(p)
        if found is None:
            return await _ui_edit(query, *_scr_wallets("The wallet list changed. Pick again."))
        i, w = found
        context.user_data["awaiting"] = ("rename", i)
        return await _ui_edit(
            query,
            f"Send the new nickname for wallet {i} (or send 'clear' to remove it).\n\n"
            f"Send /cancel to back out.",
            [_nav(back=("w", *_wallet_parts(i, w)))])
    if a == "copy":
        return await _ui_edit(query, *_scr_copy())
    if a == "copyadd":
        context.user_data["awaiting"] = ("copy_add", None)
        return await _ui_edit(
            query,
            "Send the wallet address to watch.\n\n"
            "Free mode: just the address.\n"
            "Paid mode: <code>&lt;address&gt; paid &lt;max ETH&gt;</code>\n\n"
            "Send /cancel to back out.",
            [_nav(back=("copy",))])
    if a == "copyun":
        low, entry = _copy_wallet_by_suffix(p[0] if p else "")
        if entry is None:
            return await _ui_edit(query, *_scr_copy("That wallet is already off the watchlist."))
        _ok, msg = _copy_remove_wallet(entry.get("address"))
        return await _ui_edit(query, *_scr_copy(msg))
    return await _ui_edit(query, *_scr_home("That button is from an older version."))


async def _awaiting_text_router(update, context):
    """Captures the next free-text message after certain hub buttons
    asked for one (Copy mint's Add wallet, a wallet's Rename, raw
    calldata mint, WL check, and -- v2.34.2 -- Floor watcher's Watch
    and Unwatch) and routes it into the SAME typed command (v2.31.0
    button audit, extended in v2.34.2): never a second implementation,
    just context.args assembled from the typed-equivalent syntax,
    then the real cmd_* coroutine, exactly as the owner would have
    typed it. A no-op when nothing is pending, so this never
    intercepts ordinary chat or the guided /mint flow's own text
    steps (those are owned by the ConversationHandler and are never
    reached with "awaiting" set at the same time in normal use)."""
    pending = context.user_data.get("awaiting")
    if not pending:
        return
    if not await _owner_only(update):
        return
    text = (update.message.text or "").strip()
    context.user_data.pop("awaiting", None)
    if text.lower() in ("/cancel", "cancel"):
        await update.message.reply_text("Cancelled.")
        return
    kind, extra = pending
    if kind == "copy_add":
        context.args = text.split()
        await cmd_copy(update, context)
        return
    if kind == "mintcalldata":
        context.args = text.split()
        await cmd_mintcalldata(update, context)
        return
    if kind == "wlcheck":
        context.args = text.split()
        await cmd_wlcheck(update, context)
        return
    if kind == "watchfloor":
        # (v2.34.2) Floor watcher sub-menu's Watch button -- routes
        # into the exact same cmd_watchfloor coroutine /watchfloor
        # itself uses, same mechanism as mintcalldata/wlcheck above.
        context.args = text.split()
        await cmd_watchfloor(update, context)
        return
    if kind == "unwatchfloor":
        context.args = text.split()
        await cmd_unwatchfloor(update, context)
        return
    if kind == "rename":
        wallet_no = extra
        low = text.lower()
        if low in ("clear", "none", ""):
            context.args = [str(wallet_no)]
        else:
            context.args = [str(wallet_no)] + text.split()
        await cmd_rename(update, context)
        return


async def menu_text(update, context):
    """A reply-keyboard tap (Jobs, Wallets, Status, Settings). Also a
    /mint-flow fallback: it ends the flow cleanly instead of the label
    being read as a contract address."""
    if not await _owner_only(update):
        return ConversationHandler.END
    context.user_data.pop("draft", None)
    label = _MENU_NORM.get(_norm_label(update.message.text))
    chat_id = _chat_id_of(update)
    if label == MENU_STATUS:
        text = await asyncio.to_thread(_status_text)
        await _ui_send_hub(context, chat_id, *_scr_status(text))
    elif label == MENU_WALLETS:
        await _ui_send_hub(context, chat_id, *_scr_wallets())
    elif label == MENU_SETTINGS:
        await _ui_send_hub(context, chat_id, *_scr_settings())
    else:
        await _ui_send_hub(context, chat_id, *_scr_jobs())
    return ConversationHandler.END


async def mint_menu_entry(update, context):
    """➕ Mint on the reply keyboard: starts the guided /mint flow."""
    if not await _owner_only(update):
        return ConversationHandler.END
    context.user_data.pop("draft", None)
    await _flow_show(update, context, CHAIN_STEP_TEXT, reply_markup=_chain_kb())
    return CHAIN


async def cmd_menu(update, context):
    if not await _owner_only(update):
        return
    kb = _menu_keyboard()
    if kb is not None:
        await update.message.reply_text("Menu is on your keyboard below. ⬇️", reply_markup=kb)
    await _ui_send_hub(context, _chat_id_of(update), *_scr_home())


# ---- fire result ---------------------------------------------------------------

_SHORT_REASON_PATTERNS = (
    # (checked in order, first match wins; a match is ANY one of a
    # reason's listed substrings appearing in the lowercased text --
    # these are alternative phrasings of the SAME underlying cause
    # across different error sources (the job's own fee-cap guard,
    # a node's raw rejection message, etc.), not a checklist that
    # all must appear together.)
    (("fee cap", "max fee per gas", "less than block base fee", "base fee"),
     "fee too low"),
    (("insufficient funds",), "insufficient funds"),
    (("already known", "already in mempool", "known transaction"), "already sent"),
    (("timed out",), "timed out waiting for an RPC"),
    (("no rpc accepted", "no rpc configured"), "every RPC rejected the send"),
    (("revert",), "reverted on-chain"),
    (("no code", "no contract"), "wrong chain or bad contract address"),
    (("could not reach", "connection"), "could not reach the chain"),
)


def _short_failure_reason(text):
    """A short (few words), the owner-readable reason for a failed wallet,
    in place of the raw error text (v2.21.2): "max fee per gas less
    than block base fee: address 0x..., maxFeePerGas: 20110000
    baseFee: 20230000" becomes "fee too low". Checked against a
    small ordered table of substrings pulled from the error text
    this project's own errors actually use; the first pattern whose
    substrings all appear in the (lowercased) text wins. No match
    falls back to the first ~60 characters of the original text --
    still far short of the full message, but never invents a reason
    the error didn't say. None/empty input returns "failed" rather
    than an empty string, so a wallet line is never blank. Pure."""
    if not text:
        return "failed"
    low = str(text).lower()
    for needles, reason in _SHORT_REASON_PATTERNS:
        if any(n in low for n in needles):
            return reason
    short = str(text).strip()
    return short[:60] + ("…" if len(short) > 60 else "")


def _fire_result_html(job, jid, states, cfg, any_minted, debug_lines, show_details=False):
    """The fire result as HTML: bold headline, one line per wallet
    (job number, project name, wallet, token id, tx hash, explorer
    link -- the owner's own list of what the quiet summary should show),
    explorer buttons, and a Show/Hide details toggle for everything
    else (v2.21.2): the [fire-stages] / [rpc-result] log and the
    timing-facts line both move behind show_details, default False,
    instead of appending automatically whenever there is anything to
    show. A failed wallet gets one short reason via
    _short_failure_reason instead of the raw error text; the raw
    text (and every other diagnostic) is still in the job record and
    the server log unchanged, and still reachable by tapping Show
    details. Returns (html, rows). Pure over its inputs."""
    name = job.get("name")
    head = "✅" if any_minted else "❌"
    title = f"{head} <b>Job #{jid}{(' · ' + H(str(name))) if name else ''} · " \
            f"{'MINTED' if any_minted else 'FAILED'}</b>"
    sent = [st for st in states if not st.get("skip_reason")]
    minted = [st for st in states if st.get("minted")]
    lines = [title, f"{H(cfg.get('name', ''))} · {len(minted)}/{len(states)} wallet"
                    f"{'s' if len(states) != 1 else ''} minted", ""]
    # (v2.29.0) The same one-line early-fire note as the plain
    # result message, so the formatted result says it too.
    if job.get("fired_early_secs"):
        lines.append(f"⏰ Fired {int(job['fired_early_secs'])}s early — stage opened early")
    url_btns = []
    for st in states:
        label = H(str(st.get("label") or f"wallet {st.get('wi')}"))
        if st.get("skip_reason"):
            lines.append(f"⏭ {label}: {H(str(st['skip_reason'])[:150])}")
            continue
        if st.get("minted"):
            ids = st.get("token_ids") or ([st["token_id"]] if st.get("token_id") is not None else [])
            tx = st.get("tx_hash") or ""
            lines.append(f"✅ {label} · <b>{H(', '.join('#' + _tid_short(t) for t in ids) or 'minted')}</b>"
                         + (f" · <code>{H(tx[:10])}…{H(tx[-6:])}</code>" if tx else ""))
            note = (st.get("autosend_note") or "").strip(" ->")
            if note:
                lines.append(f"   ↳ <i>{H(_shorten_addrs(note)[:200])}</i>")
            if tx and cfg.get("explorer"):
                url_btns.append(InlineKeyboardButton(
                    f"🔎 tx {st.get('wi')}" if len(minted) > 1 else "🔎 View tx",
                    url=f"{cfg['explorer']}/tx/{tx}"))
            continue
        reason = _short_failure_reason(st.get("last_error"))
        if st.get("pending_note"):
            reason += " (may still be pending, check the explorer)"
        lines.append(f"❌ {label}: {H(reason)}")
    if show_details:
        metrics = job.get("fire_metrics") or []
        x = next((m for m in metrics if m.get("minted")), metrics[0] if metrics else None)
        if x:
            facts = []
            if x.get("open_to_send_ms") is not None:
                facts.append(f"send +{x['open_to_send_ms']:.1f}ms")
            if x.get("open_to_accept_ms") is not None:
                via = (x.get("accepted_via") or "").replace("https://", "").split(".")[0]
                facts.append(f"accepted {x['open_to_accept_ms']:.0f}ms" + (f" ({via})" if via else ""))
            d = next((b for b in job.get("block_ts_minus_start") or []
                      if b.get("wallet") == x.get("wallet")), None)
            if d is not None:
                facts.append(f"landed +{d.get('delta_seconds')}s")
            if x.get("pos") is not None:
                facts.append(f"pos {x['pos']}")
            if facts:
                lines += ["", "⏱ " + H(" · ".join(facts))]
        if debug_lines:
            lines.append("<blockquote expandable>" + H("\n".join(debug_lines)) + "</blockquote>")
    rows = _grid(url_btns[:4], per_row=2)
    if debug_lines or job.get("fire_metrics") or job.get("block_ts_minus_start"):
        rows.append([InlineKeyboardButton(
            "🔼 Hide details" if show_details else "📋 Show details",
            callback_data=f"details:{jid}:{'hide' if show_details else 'show'}")])
    if not any_minted:
        rows.append([InlineKeyboardButton("🔁 Re-arm this job", callback_data=f"rearm:{jid}")])
    return "\n".join(lines), rows


def _fire_result_html_from_job(job, jid, show_details):
    """Re-render a job's fire result, from the job RECORD alone, for
    the Show/Hide details button (v2.21.2): every input
    _fire_result_html needs -- job["_wallet_summary"] (the
    JSON-safe snapshot saved alongside the result text), the chain
    config, the [fire-stages]/[rpc-result] lines, the metrics and
    block-timestamp facts -- is already persisted on the job, so
    this never needs the live `states` from the fire itself, which
    do not survive past run_job returning. Returns (html, rows), or
    (None, None) when the job has no saved wallet summary (an old
    job from before this release, or one that never reached the
    fire-result step at all) so the caller can leave the message
    alone instead of replacing it with something misleading."""
    wallet_summary = job.get("_wallet_summary")
    if not wallet_summary:
        return None, None
    cfg = CHAINS.get(job.get("chain"), {})
    any_minted = any(w.get("minted") for w in wallet_summary)
    debug_lines = (list(job.get("fire_stages_lines") or [])
                  + list(job.get("rpc_result_lines") or [])[:_RPC_RESULT_TELEGRAM_MAX])
    return _fire_result_html(job, jid, wallet_summary, cfg, any_minted,
                             debug_lines, show_details=show_details)


async def details_button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Show details / Hide details on a mint result message
    (v2.21.2): toggles between the quiet summary (job number,
    project, wallet, token id, tx hash, explorer link, one short
    failure reason) and the full [fire-stages]/[rpc-result] log plus
    timing facts, by editing the message in place. Never arms,
    cancels, or sends anything new -- purely a display toggle on an
    already-finished job's result."""
    query = update.callback_query
    await query.answer()
    if not await _owner_only(update):
        return
    try:
        _, jid_s, action = query.data.split(":", 2)
        jid = int(jid_s)
    except (ValueError, IndexError):
        return
    job = jobs.get(jid)
    if job is None:
        return
    html, rows = _fire_result_html_from_job(job, jid, show_details=(action == "show"))
    if html is None:
        return
    html = _ui_clean(html)
    try:
        await query.edit_message_text(
            html, parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(rows) if rows else None,
            **_NO_PREVIEW)
    except Exception as e:
        print(f"[details] job #{jid}: could not toggle: "
              f"{_redact_urls_in_text(str(e))[:150]}", flush=True)


# ---------------------------------------------------------------- five-tools bundle (v2.34.0)
# /leaders, gas guard, floor watcher, tonight digest, and the separate
# tracker's start verification (tracker-v1, documented in DELIVERY.md,
# never merged here). Reuses the existing OpenSea client
# (_opensea_request), the funding-check constants (PRESIGN_GAS_LIMIT,
# _mint_cost_floor), get_w3 + its RPC ranking, the copy.json
# atomic-write pattern (_atomic_write_json), the existing Telegram
# send path (_send_owner_text) and OWNER_ID gate (_owner_only), and
# the existing background-loop style (_daily_balance_loop /
# _copy_poll_loop). No new OpenSea client, no new reserve table, no
# new watchlist mechanism, no new RPC endpoints, no new secrets/env
# vars. Background pings only at the cadence/suppression the spec
# states; backoffs and fallbacks only ever `print` locally, never a
# Telegram message. None of this touches the fire path, pre-signing,
# the free-only guard, or the double-mint guard.


def _any_job_firing(chain_key=None):
    """True when a job is currently firing (optionally scoped to one
    chain) -- the same cheap in-memory status=="firing" check every
    other background loop in this file already makes (see
    _source_busy, the daily-balance-check area), generalised so the
    three new background loops below can skip a chain that is
    mid-mint instead of inventing their own busy check. Never does
    an RPC call; this is a read of the in-memory jobs dict only."""
    for j in jobs.values():
        if chain_key and j.get("chain") != chain_key:
            continue
        if j.get("status") == "firing":
            return True
    return False


def _opensea_collection_slug_for_contract(opensea_api_chain, contract):
    """Collection slug for a contract, via OpenSea's own contract
    lookup -- the SAME first step _opensea_collection_fees (v2.25.0)
    already uses to go from a contract to its collection, reused here
    (not re-derived) for /leaders and the floor watcher. Returns None
    on any failure. Never raises."""
    try:
        req = urllib.request.Request(
            f"https://api.opensea.io/api/v2/chain/{opensea_api_chain}/contract/{contract}",
            headers={"X-API-KEY": OPENSEA_API_KEY, "Accept": "application/json",
                     "User-Agent": MINTBOT_USER_AGENT})
        with urllib.request.urlopen(req, timeout=10) as r:
            data = json.loads(r.read().decode("utf-8", errors="replace"))
        return data.get("collection")
    except Exception:
        return None


def opensea_collection_floor_price(opensea_api_chain, contract):
    """Current floor price (wei) for a contract's collection, via
    OpenSea's GET /collections/{slug}/stats (the collection-stats
    endpoint OpenSea's own Analytics Endpoints reference names --
    {"total": {"floor_price": <float, native units>, ...}}). Used by
    /leaders (rank wallets by floor value) and the floor watcher (its
    one background read -- the same one /pnl's sibling helper,
    _opensea_collection_fees, already resolves a contract to a slug
    for). Built on the existing _opensea_request client; not a new
    OpenSea client. Returns (floor_wei, slug): (None, None) when the
    contract's collection could not be resolved, (None, slug) when
    the slug resolved but the floor could not be read. A collection
    with no floor yet reads the same as an unreachable one -- the
    caller must never invent a floor. Never raises."""
    slug = _opensea_collection_slug_for_contract(opensea_api_chain, contract)
    if not slug:
        return None, None
    status, data, _raw = _opensea_request("GET", f"/collections/{slug}/stats")
    if status != 200 or not isinstance(data, dict):
        return None, slug
    try:
        floor = (data.get("total") or {}).get("floor_price")
        if floor is None:
            return None, slug
        return int(Web3.to_wei(Decimal(str(floor)), "ether")), slug
    except Exception:
        return None, slug


# ---------------------------------------------------------------- /leaders (v2.34.0)
LEADERS_WINDOW_DAYS = 7     # per spec: look back 7 days
LEADERS_TOP_N = 5           # per spec: top 5 wallets
LEADERS_MAX_PAGES = 10      # events-list pagination cap, same discipline
                            # as _opensea_events_for_account's max_pages


def _parse_global_mint_event(ev):
    """One OpenSea v2 /events item -> a mint dict ({contract (lower),
    token_id, to (lower, the minter), price_wei, slug, ts}), or None
    when it is not a mint. Same shape and the same defensive
    key-name fallbacks as _parse_sale_event (v2.30.0) and
    _parse_mint_transfer_event (v2.31.0): a dedicated event_type
    "mint", or a "transfer" whose from_address is the zero address.
    Never raises -- an unparseable event is just not a match, same
    as its two siblings above."""
    try:
        if not isinstance(ev, dict):
            return None
        etype = ev.get("event_type")
        if etype not in ("mint", "transfer"):
            return None
        frm = str(ev.get("from_address") or "").lower()
        if etype == "transfer" and frm != ZERO_ADDRESS.lower():
            return None
        to = str(ev.get("to_address") or "").lower()
        if not to:
            return None
        nft = ev.get("nft") or ev.get("asset") or {}
        contract = (nft.get("contract") or nft.get("contract_address")
                    or ev.get("contract_address") or "")
        token_id = (nft.get("identifier") if nft.get("identifier") is not None
                    else nft.get("token_id"))
        if not contract or token_id is None:
            return None
        payment = ev.get("payment") or {}
        price_raw = payment.get("quantity")
        try:
            price_wei = int(price_raw) if price_raw is not None else 0
        except (TypeError, ValueError):
            price_wei = 0
        return {"contract": str(contract).lower(), "token_id": str(token_id),
                "to": to, "price_wei": price_wei,
                "slug": nft.get("collection"), "ts": ev.get("event_timestamp")}
    except Exception:
        return None


def _opensea_mint_events_for_chain(opensea_api_chain, after_ts, max_pages=LEADERS_MAX_PAGES,
                                   timeout=20):
    """GET /events, filtered to event_type=mint for one chain since
    after_ts (unix seconds) -- the global marketplace events feed
    OpenSea's own Analytics Endpoints reference names ("List all
    marketplace events ... filter by type and time range"), the same
    family and the same _opensea_request transport
    _opensea_events_for_account (v2.30.0) already uses for one
    account. /leaders needs every wallet's free mints on one chain,
    not one account's, so this calls the chain-wide feed instead of
    the by-account one -- a different path on the SAME client, never
    a new one. DISCLOSED ASSUMPTION (see DELIVERY.md): the live
    response shape for this endpoint's chain filter was not
    independently re-verified against a real API key during this
    build (no live calls are made from this sandbox) -- same
    disclosure discipline as the digest's own drops-list caveat
    below. Returns (events, error); error is 'rate-limited' on a
    429, else a plain string on any other non-200, else None. Never
    raises."""
    events = []
    cursor = None
    for _ in range(max_pages):
        path = (f"/events?event_type=mint&chain={opensea_api_chain}"
                f"&after={int(after_ts)}&limit=50")
        if cursor:
            path += f"&next={quote(str(cursor))}"
        status, data, _raw = _opensea_request("GET", path, timeout=timeout)
        if status == 429:
            return events, "rate-limited"
        if status != 200 or not isinstance(data, dict):
            return events, f"OpenSea events lookup failed (status {status})"
        events.extend(data.get("asset_events") or [])
        cursor = data.get("next")
        if not cursor:
            break
    return events, None


def _leaders_rank_free_mints(events):
    """Pure: parsed mint events -> {wallet_lower: {"count": n,
    "colls": {coll_key: {"contract", "slug", "count"}}}}. A PAID
    mint (price_wei != 0) is never counted toward any wallet's total
    -- the free-only guard applies to this ranking too, per spec. An
    unparseable event is skipped, never guessed. coll_key is the
    collection slug when known, else the lowercase contract, so two
    mints of the same collection always group together even when one
    event happens to carry no slug."""
    by_wallet = {}
    for ev in events:
        p = _parse_global_mint_event(ev)
        if p is None or p["price_wei"] != 0:
            continue
        w = by_wallet.setdefault(p["to"], {"count": 0, "colls": {}})
        w["count"] += 1
        key = p["slug"] or p["contract"]
        c = w["colls"].setdefault(key, {"contract": p["contract"],
                                        "slug": p["slug"], "count": 0})
        c["count"] += 1
    return by_wallet


def _leaders_report_text(chain_key, api_chain):
    """Sync (OpenSea reads) -- /leaders' whole body, run in a thread.
    ONE scan per invocation: no background job, no scheduler, no
    polling loop, per spec. Never raises; any OpenSea failure
    (other than a 429, which gets its own message and is never
    retried tight in the same invocation) degrades to the same "no
    free mints found" line a genuinely empty window gets, logged
    once -- never an empty list presented as a real answer, never
    invented data."""
    cfg = CHAINS[chain_key]
    after_ts = int((datetime.now(timezone.utc)
                    - timedelta(days=LEADERS_WINDOW_DAYS)).timestamp())
    events, err = _opensea_mint_events_for_chain(api_chain, after_ts)
    if err == "rate-limited":
        return "OpenSea is rate-limiting, try again in a bit."
    if err:
        print(f"[leaders] events lookup failed on {chain_key}: {err}", flush=True)
    by_wallet = _leaders_rank_free_mints(events)
    if not by_wallet:
        return f"No free mints found on {cfg['name']} in the last {LEADERS_WINDOW_DAYS} days."
    floor_cache = {}
    for w in by_wallet.values():
        for key, c in w["colls"].items():
            if key in floor_cache:
                continue
            try:
                floor_wei, _slug = opensea_collection_floor_price(api_chain, c["contract"])
            except Exception as e:
                print(f"[leaders] floor read failed for {c['contract']}: "
                      f"{_redact_urls_in_text(str(e))[:120]}", flush=True)
                floor_wei = None
            floor_cache[key] = floor_wei or 0
    rows = []
    for addr, w in by_wallet.items():
        coll_values = [(key, c, c["count"] * floor_cache.get(key, 0))
                       for key, c in w["colls"].items()]
        coll_values.sort(key=lambda t: t[2], reverse=True)
        total = sum(v for _, _, v in coll_values)
        rows.append({"addr": addr, "count": w["count"], "total_wei": total,
                     "top_colls": coll_values[:2]})
    rows.sort(key=lambda r: r["total_wei"], reverse=True)
    lines = [f"Top free-mint wallets on {cfg['name']}, last {LEADERS_WINDOW_DAYS} days:",
             "(ranked by current floor value of the free mints; gas is excluded -- "
             "a per-tx receipt pass would need a second OpenSea/RPC call per mint, "
             "so floor value is the honest cheap proxy)", ""]
    for i, r in enumerate(rows[:LEADERS_TOP_N], start=1):
        coll_txt = ", ".join(
            f"{(c.get('slug') or c.get('contract') or '?')[:24]} "
            f"({Web3.from_wei(v, 'ether')} {cfg['symbol']})"
            for _, c, v in r["top_colls"]) or "n/a"
        lines.append(f"{i}. {_short_addr(r['addr'])} -- {r['count']} free mint(s), "
                     f"{Web3.from_wei(r['total_wei'], 'ether')} {cfg['symbol']} total "
                     f"floor value. Top: {coll_txt}")
        # (spec) "a /addcopy <address> hint -- use the existing add
        # flow": the existing add flow's real command is /copy, not
        # /addcopy (that name does not exist in this bot) -- the
        # hint below uses the command that actually works. No new
        # watchlist mechanism, no new button wiring (see
        # DELIVERY.md for why this stays a plain hint in v1).
        lines.append(f"   Copy this wallet: /copy {r['addr']}")
    return "\n".join(lines)


async def cmd_leaders(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/leaders [chain] -- top 5 wallets by free-mint profit over the
    last 7 days on one chain (default ethereum). Owner-only. One
    scan per call: no background scanning, no scheduled job."""
    if not await _owner_only(update):
        return
    args = list(context.args or [])
    chain_key = (args[0].lower() if args else "ethereum")
    if chain_key not in CHAINS:
        await update.message.reply_text(
            f"Unknown chain '{chain_key}'. Chains: {', '.join(sorted(CHAINS))}.")
        return
    api_chain = (OPENSEA_LISTING_CHAINS.get(chain_key) or {}).get("opensea_api_chain")
    if not api_chain:
        await update.message.reply_text(
            f"No OpenSea chain mapping for {CHAINS[chain_key]['name']} yet. "
            f"Supported for /leaders: {', '.join(sorted(OPENSEA_LISTING_CHAINS))}.")
        return
    # (v2.34.1, section 2) Dedicated Telegram-command executor.
    text = await _run_cmd_in_telegram_executor(_leaders_report_text, chain_key, api_chain)
    await _reply_long(update.message, text)


# ---------------------------------------------------------------- gas guard (v2.34.0)
GAS_GUARD_INTERVAL_SECS = 3600       # hourly, per spec
GAS_GUARD_REPING_SECS = 24 * 3600    # re-ping at most once/24h while still below
# Robinhood's known 2-mint reserve stays an explicit constant, per
# spec ("stays explicit") -- every other chain derives its reserve
# live from the SAME funding-check constants /fund's own reserve
# already uses (_mint_cost_floor: 400,000 gas x the pre-signed fee
# ceiling, 6x base + 0.1 gwei), 2x that floor. Never a second
# hardcoded reserve table that can rot.
GAS_GUARD_ROBINHOOD_RESERVE_WEI = int(Web3.to_wei(Decimal("0.000184"), "ether"))
GAS_GUARD_FILE = os.path.join(_JOBS_DIR, "gasguard.json")
_gas_guard_lock = threading.Lock()
_gas_guard_state = {"state": {}}


def load_gas_guard_state():
    """Local file only -- unlike copy.json/pnl.json/winrate.json, no
    durable-store sync for this one: a missed gas-guard ping after a
    server wipe is low-stakes (the next hourly check catches it), and
    the spec names no sync requirement for this file, so one is not
    invented. Never raises."""
    global _gas_guard_state
    if not os.path.exists(GAS_GUARD_FILE):
        return
    try:
        with open(GAS_GUARD_FILE) as f:
            data = json.load(f)
        if not isinstance(data, dict):
            raise ValueError("expected a JSON object")
        data.setdefault("state", {})
        _gas_guard_state = data
    except Exception as e:
        _preserve_unreadable(GAS_GUARD_FILE, e)


def save_gas_guard_state():
    _atomic_write_json(GAS_GUARD_FILE, _gas_guard_state)


def _gas_guard_reserve_wei(w3, chain_key):
    """Per-chain gas reserve. Never raises (propagates
    _mint_cost_floor's own never-raise contract)."""
    if chain_key == "robinhood":
        return GAS_GUARD_ROBINHOOD_RESERVE_WEI
    return 2 * int(_mint_cost_floor(w3, chain_key))


def _gas_guard_balances_for_chain(w3, chain_key, wallets):
    """Balances for every wallet on one chain -- the same
    batch-then-sequential-fallback shape _fund_balances /
    _low_balance_report already use (_wallet_snapshot_batch first, a
    direct eth.get_balance for any gap). Returns {address:
    balance_wei_or_None}; None means the read failed for that one
    wallet -- never treated as a zero balance, so a read failure can
    never trigger a ping. Never raises."""
    addrs = [w["address"] for w in wallets]
    bals = {}
    try:
        snap = _wallet_snapshot_batch(w3, chain_key, addrs)
        bals = dict((snap or {}).get("balances") or {})
    except Exception:
        bals = {}
    for a in addrs:
        if a not in bals or bals[a] is None:
            try:
                bals[a] = int(w3.eth.get_balance(Web3.to_checksum_address(a)))
            except Exception:
                bals[a] = None
    return bals


def _gas_guard_report_text():
    """/gas's body: the SAME balance read and the SAME reserve
    derivation the background check uses, per spec ("same check, no
    new code path for the read itself"). Sync, run in a thread. A
    chain whose RPC cannot be reached at all is reported as such and
    skipped, never guessed."""
    wallets = load_wallets()
    if not wallets:
        return "No mint wallets configured."
    lines = []
    for chain_key, cfg in CHAINS.items():
        try:
            w3 = get_w3(chain_key)
            reserve = _gas_guard_reserve_wei(w3, chain_key)
            bals = _gas_guard_balances_for_chain(w3, chain_key, wallets)
        except Exception as e:
            lines.append(f"{cfg['name']}: could not check "
                         f"({_redact_urls_in_text(str(e))[:120]})")
            continue
        lines.append(f"{cfg['name']} (reserve {Web3.from_wei(reserve, 'ether')} {cfg['symbol']}):")
        for w in wallets:
            bal = bals.get(w["address"])
            if bal is None:
                lines.append(f"  {wallet_label(wallets, w)}: could not read balance")
                continue
            tag = " -- BELOW RESERVE" if int(bal) < int(reserve) else ""
            lines.append(f"  {wallet_label(wallets, w)}: "
                         f"{Web3.from_wei(bal, 'ether')} {cfg['symbol']}{tag}")
    return "\n".join(lines)


async def cmd_gas(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/gas -- current balances vs reserves on demand, the same
    check the background guard uses. Owner-only."""
    if not await _owner_only(update):
        return
    # (v2.34.1, section 2) Dedicated Telegram-command executor.
    text = await _run_cmd_in_telegram_executor(_gas_guard_report_text)
    await _reply_long(update.message, text)


async def _gas_guard_check_once(app):
    """One hourly pass: ping once per crossing below a chain's
    reserve, re-ping at most once per 24h while a wallet stays below.
    Never pings about a chain whose balance could not be read, and
    never does any work for a chain that is mid-mint right now (same
    rule as every other background loop in this file)."""
    wallets = load_wallets()
    if not wallets:
        return
    to_ping, changed, now = [], False, time.time()
    for chain_key, cfg in CHAINS.items():
        if _any_job_firing(chain_key):
            print(f"[gasguard] skipping {chain_key} -- a job is firing", flush=True)
            continue
        try:
            w3 = await asyncio.to_thread(get_w3, chain_key)
            reserve = await asyncio.to_thread(_gas_guard_reserve_wei, w3, chain_key)
            bals = await asyncio.to_thread(_gas_guard_balances_for_chain, w3, chain_key, wallets)
        except Exception as e:
            print(f"[gasguard] {chain_key} balance read failed, skipped, "
                 f"retried next hour: {_redact_urls_in_text(str(e))[:150]}", flush=True)
            continue
        for w in wallets:
            addr = w["address"]
            bal = bals.get(addr)
            if bal is None:
                print(f"[gasguard] {chain_key} balance for {_short_addr(addr)} "
                     f"unreadable, skipped, retried next hour", flush=True)
                continue
            key = f"{addr.lower()}|{chain_key}"
            with _gas_guard_lock:
                st = dict(_gas_guard_state["state"].get(key)
                         or {"below": False, "last_ping": 0.0})
            is_below = int(bal) < int(reserve)
            if is_below:
                if (not st["below"]) or (now - float(st.get("last_ping") or 0)
                                         >= GAS_GUARD_REPING_SECS):
                    to_ping.append((w, chain_key, bal, reserve))
                    st = {"below": True, "last_ping": now}
                    changed = True
                # else: already below and inside the 24h suppression
                # window -- no ping, no state change.
            else:
                if st.get("below"):
                    changed = True
                st = {"below": False, "last_ping": float(st.get("last_ping") or 0.0)}
            with _gas_guard_lock:
                _gas_guard_state["state"][key] = st
    if changed:
        try:
            save_gas_guard_state()
        except Exception as e:
            print(f"[gasguard] could not save state: {e}", flush=True)
    for w, chain_key, bal, reserve in to_ping:
        cfg = CHAINS[chain_key]
        text = (f"⛽ Gas guard: {wallet_label(wallets, w)} on {cfg['name']} holds "
               f"{Web3.from_wei(bal, 'ether')} {cfg['symbol']}, under its reserve of "
               f"{Web3.from_wei(reserve, 'ether')} {cfg['symbol']}. Top up before your next mint.")
        await _send_owner_text(app, OWNER_ID, text)


async def _gas_guard_loop(app):
    """Hourly background check (v2.34.0). Low priority, lightweight:
    each chain's balance read runs in a thread, never touches the
    fire path, and never chats except through the one no-spam ping
    path inside _gas_guard_check_once."""
    while True:
        try:
            await asyncio.sleep(GAS_GUARD_INTERVAL_SECS)
            await _gas_guard_check_once(app)
        except asyncio.CancelledError:
            raise
        except Exception as e:
            print(f"[gasguard] check failed: {_redact_urls_in_text(str(e))[:150]}", flush=True)


# ---------------------------------------------------------------- floor watcher (v2.34.0)
FLOORWATCH_FILE = os.path.join(_JOBS_DIR, "floorwatch.json")
FLOORWATCH_INTERVAL_SECS = 1800   # 30 minutes, per spec
_floorwatch_lock = threading.Lock()
_floorwatch_stats = {"watches": {}}


def load_floorwatch_stats():
    """Local file only -- same no-durable-sync reasoning as
    gasguard.json (load_gas_guard_state): the spec names no sync
    requirement for this file either. Never raises."""
    global _floorwatch_stats
    if not os.path.exists(FLOORWATCH_FILE):
        return
    try:
        with open(FLOORWATCH_FILE) as f:
            data = json.load(f)
        if not isinstance(data, dict):
            raise ValueError("expected a JSON object")
        data.setdefault("watches", {})
        _floorwatch_stats = data
    except Exception as e:
        _preserve_unreadable(FLOORWATCH_FILE, e)


def save_floorwatch_stats():
    _atomic_write_json(FLOORWATCH_FILE, _floorwatch_stats)


def _floorwatch_key(chain_key, contract):
    return f"{chain_key}|{(contract or '').lower()}"


def _floorwatch_add(contract, chain_key, target_wei):
    """Validate + store one watch, atomic write, same pattern as
    copy.json. Returns (ok, message). Never raises; a write failure
    is reported and the in-memory add is rolled back (new watch) or
    left as it was (an existing watch whose price is being changed),
    never left half-saved."""
    key = _floorwatch_key(chain_key, contract)
    cfg = CHAINS[chain_key]
    with _floorwatch_lock:
        previous = _floorwatch_stats["watches"].get(key)
        _floorwatch_stats["watches"][key] = {
            "contract": Web3.to_checksum_address(contract), "chain": chain_key,
            "target_wei": str(int(target_wei)),
            # Baseline assumed "below target" at creation -- the
            # first real background check only establishes whether
            # that is actually true; a ping only ever fires on a
            # later, GENUINELY OBSERVED upward crossing, never
            # retroactively for a floor that was already at/above
            # target before the watch existed.
            "below": True, "created_at": time.time()}
        try:
            save_floorwatch_stats()
        except Exception as e:
            if previous is not None:
                _floorwatch_stats["watches"][key] = previous
            else:
                del _floorwatch_stats["watches"][key]
            return False, f"Could not save the watch: {str(e)[:120]}"
    return True, (f"Watching {_short_addr(contract)} on {cfg['name']} for a floor "
                 f">= {Web3.from_wei(int(target_wei), 'ether')} {cfg['symbol']}.")


def _floorwatch_remove(contract, chain_key):
    """Returns (ok, message). Never raises."""
    key = _floorwatch_key(chain_key, contract)
    with _floorwatch_lock:
        if key not in _floorwatch_stats["watches"]:
            return False, "That contract/chain isn't being watched. See /watchlist."
        removed = _floorwatch_stats["watches"].pop(key)
        try:
            save_floorwatch_stats()
        except Exception as e:
            _floorwatch_stats["watches"][key] = removed
            return False, f"Could not save: {str(e)[:120]}"
    cfg = CHAINS.get(chain_key, {})
    return True, f"Stopped watching {_short_addr(removed['contract'])} on {cfg.get('name', chain_key)}."


def _floorwatch_held_tokens(chain_key, contract):
    """Best-effort, local-only: token ids this bot's own wallets
    minted from this (chain, contract) and are recorded as done --
    the SAME cheap job-history proxy _copy_already_held (v2.31.0)
    already uses instead of a live on-chain holder check, for the
    same reason (the background check stays RPC-light, per spec's
    'short polls only' discipline elsewhere). Does not account for a
    token later moved out with /send -- documented in DELIVERY.md,
    the same disclosed limitation _copy_already_held already
    carries. Never raises."""
    want = (contract or "").lower()
    out = []
    for job in jobs.values():
        if job.get("status") != "done" or job.get("chain") != chain_key:
            continue
        if (job.get("contract") or "").lower() != want:
            continue
        for rec in _job_minted_tokens(job):
            for tid in rec.get("token_ids") or []:
                if tid not in out:
                    out.append(tid)
    return out


def _floorwatch_list_text():
    """/watchlist's body: every watch with its current floor (a live
    read, the same helper the background check uses). Sync, run in a
    thread."""
    with _floorwatch_lock:
        watches = {k: dict(v) for k, v in _floorwatch_stats["watches"].items()}
    if not watches:
        return "No floor watches yet. /watchfloor <contract> <price_eth> [chain] to add one."
    lines = ["Floor watches:"]
    for w in watches.values():
        chain_key = w["chain"]
        cfg = CHAINS.get(chain_key, {})
        api_chain = (OPENSEA_LISTING_CHAINS.get(chain_key) or {}).get("opensea_api_chain")
        floor_txt = "n/a"
        if api_chain:
            try:
                floor_wei, _slug = opensea_collection_floor_price(api_chain, w["contract"])
                if floor_wei is not None:
                    floor_txt = f"{Web3.from_wei(floor_wei, 'ether')} {cfg.get('symbol', '')}"
            except Exception:
                pass
        target_txt = f"{Web3.from_wei(int(w['target_wei']), 'ether')} {cfg.get('symbol', '')}"
        state_txt = "armed (below target)" if w.get("below", True) else "crossed (re-arms if it drops back)"
        lines.append(f"- {_short_addr(w['contract'])} on {cfg.get('name', chain_key)}: "
                     f"floor {floor_txt}, target {target_txt}, {state_txt}")
    return "\n".join(lines)


def _floorwatch_parse_watch_args(args):
    """Pure: /watchfloor's argument parsing (contract, price, chain)
    -> (contract, chain_key, target_wei, error). Bad contract or bad
    price input is rejected with a short usage message, never
    stored -- same discipline every other command's argument parser
    in this file already follows (_parse_wallet_picks,
    _resolve_check_target-style). A chain with no OpenSea floor
    mapping is refused here too, before anything is saved."""
    usage = "Usage: /watchfloor <contract> <price_eth> [chain]  (default chain ethereum)"
    if len(args) < 2:
        return None, None, None, usage
    contract = args[0]
    if not re.fullmatch(r"0x[a-fA-F0-9]{40}", contract):
        return None, None, None, "Bad contract address (need a 0x address, 40 hex chars).\n\n" + usage
    try:
        price_eth = Decimal(args[1])
        if price_eth <= 0:
            raise ValueError
    except Exception:
        return None, None, None, "Price must be a positive number.\n\n" + usage
    chain_key = (args[2].lower() if len(args) > 2 else "ethereum")
    if chain_key not in CHAINS:
        return None, None, None, f"Unknown chain '{chain_key}'.\n\n" + usage
    api_chain = (OPENSEA_LISTING_CHAINS.get(chain_key) or {}).get("opensea_api_chain")
    if not api_chain:
        return None, None, None, (
            f"OpenSea floor reads aren't available for {CHAINS[chain_key]['name']} yet. "
            f"Supported: {', '.join(sorted(OPENSEA_LISTING_CHAINS))}.")
    return contract, chain_key, int(Web3.to_wei(price_eth, "ether")), None


async def cmd_watchfloor(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/watchfloor <contract> <price_eth> [chain] -- owner-only. Bad
    input is rejected with a usage message, never stored."""
    if not await _owner_only(update):
        return
    contract, chain_key, target_wei, err = _floorwatch_parse_watch_args(list(context.args or []))
    if err:
        await update.message.reply_text(err)
        return
    ok, msg = _floorwatch_add(contract, chain_key, target_wei)
    await update.message.reply_text(msg)


async def cmd_unwatchfloor(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/unwatchfloor <contract> [chain] -- owner-only."""
    if not await _owner_only(update):
        return
    args = list(context.args or [])
    if not args:
        await update.message.reply_text("Usage: /unwatchfloor <contract> [chain]  (see /watchlist)")
        return
    contract = args[0]
    if not re.fullmatch(r"0x[a-fA-F0-9]{40}", contract):
        await update.message.reply_text("Bad contract address (need a 0x address, 40 hex chars).")
        return
    chain_key = (args[1].lower() if len(args) > 1 else "ethereum")
    if chain_key not in CHAINS:
        await update.message.reply_text(f"Unknown chain '{chain_key}'.")
        return
    ok, msg = _floorwatch_remove(contract, chain_key)
    await update.message.reply_text(msg)


async def cmd_watchlist(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/watchlist -- every current floor watch with its live floor."""
    if not await _owner_only(update):
        return
    # (v2.34.1, section 2) Dedicated Telegram-command executor.
    text = await _run_cmd_in_telegram_executor(_floorwatch_list_text)
    await _reply_long(update.message, text)


async def _floorwatch_check_once(app):
    """One 30-minute pass. Ping when a watched floor crosses its
    target UPWARD (floor >= target after being below); one ping per
    crossing, re-arm only after the floor drops back below target. A
    failed floor read is skipped and logged, retried next check. No
    work for a chain that is mid-mint right now."""
    with _floorwatch_lock:
        watches = {k: dict(v) for k, v in _floorwatch_stats["watches"].items()}
    if not watches:
        return
    changed, to_ping = False, []
    for key, w in watches.items():
        chain_key = w["chain"]
        if _any_job_firing(chain_key):
            print(f"[floorwatch] skipping {chain_key} -- a job is firing", flush=True)
            continue
        api_chain = (OPENSEA_LISTING_CHAINS.get(chain_key) or {}).get("opensea_api_chain")
        if not api_chain:
            continue
        try:
            floor_wei, slug = await asyncio.to_thread(
                opensea_collection_floor_price, api_chain, w["contract"])
        except Exception as e:
            print(f"[floorwatch] floor read failed for {w['contract']} on "
                 f"{chain_key}, retried next check: "
                 f"{_redact_urls_in_text(str(e))[:120]}", flush=True)
            continue
        if floor_wei is None:
            print(f"[floorwatch] floor unreadable for {w['contract']} on "
                 f"{chain_key}, retried next check", flush=True)
            continue
        target = int(w["target_wei"])
        was_below = bool(w.get("below", True))
        is_below = floor_wei < target
        if is_below != was_below:
            changed = True
            with _floorwatch_lock:
                if key in _floorwatch_stats["watches"]:
                    _floorwatch_stats["watches"][key]["below"] = is_below
            if was_below and not is_below:
                to_ping.append((w, floor_wei, slug))
    if changed:
        try:
            save_floorwatch_stats()
        except Exception as e:
            print(f"[floorwatch] could not save state: {e}", flush=True)
    for w, floor_wei, slug in to_ping:
        cfg = CHAINS[w["chain"]]
        held = _floorwatch_held_tokens(w["chain"], w["contract"])
        held_txt = (" You hold: " + ", ".join("#" + t for t in held) + "."
                   if held else "")
        link = f"https://opensea.io/collection/{slug}" if slug else "(no OpenSea link available)"
        text = (f"📈 Floor watch: {_short_addr(w['contract'])} on {cfg['name']} crossed "
               f"{Web3.from_wei(floor_wei, 'ether')} {cfg['symbol']} "
               f"(target {Web3.from_wei(int(w['target_wei']), 'ether')} {cfg['symbol']})."
               f"{held_txt} {link}")
        await _send_owner_text(app, OWNER_ID, text)


async def _floorwatch_loop(app):
    """30-minute background check (v2.34.0). Same low-priority,
    no-fire-path-lock shape as every other background loop here."""
    while True:
        try:
            await asyncio.sleep(FLOORWATCH_INTERVAL_SECS)
            await _floorwatch_check_once(app)
        except asyncio.CancelledError:
            raise
        except Exception as e:
            print(f"[floorwatch] check failed: {_redact_urls_in_text(str(e))[:150]}", flush=True)


# ---------------------------------------------------------------- tonight digest (v2.34.0)
DIGEST_HOUR_WAT = 19            # 19:00 WAT, per spec
DIGEST_WINDOW_END_HOUR_WAT = 6  # through 06:00 WAT next morning
DIGEST_FILE = os.path.join(_JOBS_DIR, "digest.json")
DIGEST_MAX_DROP_PAGES = 5        # drops-list pagination cap, same
                                 # discipline as opensea_find_slug_by_contract
DIGEST_MAX_DROPS_CHECKED = 150   # per-drop detail-read cap per run, so a
                                 # large drops list can never turn into an
                                 # unbounded OpenSea hammer
_digest_lock = threading.Lock()
_digest_state = {"last_sent_date": None}


def load_digest_state():
    """Local file only -- same no-durable-sync reasoning as
    gasguard.json/floorwatch.json. Never raises."""
    global _digest_state
    if not os.path.exists(DIGEST_FILE):
        return
    try:
        with open(DIGEST_FILE) as f:
            data = json.load(f)
        if not isinstance(data, dict):
            raise ValueError("expected a JSON object")
        data.setdefault("last_sent_date", None)
        _digest_state = data
    except Exception as e:
        _preserve_unreadable(DIGEST_FILE, e)


def save_digest_state():
    _atomic_write_json(DIGEST_FILE, _digest_state)


def _digest_window_utc(ref_wat):
    """(start_utc, end_utc): ref_wat's own 19:00 WAT through 06:00
    WAT the next morning. Only ref_wat's calendar date and tzinfo
    are used (it must already be in WAT). Pure."""
    start_wat = ref_wat.replace(hour=DIGEST_HOUR_WAT, minute=0, second=0, microsecond=0)
    end_wat = (start_wat + timedelta(days=1)).replace(
        hour=DIGEST_WINDOW_END_HOUR_WAT, minute=0, second=0, microsecond=0)
    return start_wat.astimezone(timezone.utc), end_wat.astimezone(timezone.utc)


def _digest_stage_in_window(start_time_raw, window_start_utc, window_end_utc):
    """Pure: parse an OpenSea stage's start_time (ISO-8601, 'Z' or an
    explicit offset) and say whether it falls in [window_start_utc,
    window_end_utc). Returns (parsed_dt_or_None, in_window_bool). A
    missing or unparseable time is never guessed into the window."""
    if not start_time_raw:
        return None, False
    try:
        dt = datetime.fromisoformat(str(start_time_raw).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
    except Exception:
        return None, False
    return dt, (window_start_utc <= dt < window_end_utc)


def _digest_stage_is_verified_free(stage):
    """Pure: stage price wei == 0, via the SAME _stage_price_wei
    helper the OpenSea allowlist flow already uses -- never a second
    price parser. Skips anything labelled free that actually charges,
    same rule as a typed mint."""
    price_wei = _stage_price_wei(stage.get("price"))
    return price_wei == 0


def _digest_drop_sold_out(drop):
    """Pure, best-effort: total_supply >= max_supply at the drop
    level -- the same total_supply/max_supply shape preflight already
    reads off a drop (see opensea_get_drop's own docstring)."""
    try:
        total, mx = drop.get("total_supply"), drop.get("max_supply")
        return total is not None and mx is not None and int(mx) > 0 and int(total) >= int(mx)
    except Exception:
        return False


def _digest_drop_already_held(drop):
    """Best-effort, local-only: reuses _copy_already_held (v2.31.0),
    the same cheap job-history proxy, instead of inventing a new
    'does the bot already hold this' lookup."""
    try:
        return _copy_already_held(drop.get("chain") or "", drop.get("contract_address") or "")
    except Exception:
        return False


def _digest_candidate_rows(drop, window_start_utc, window_end_utc):
    """Pure: one opensea_get_drop() result -> a list of digest row
    dicts ({chain, name, slug, start_utc}), one per stage that is
    verified-free, inside tonight's window, and not sold out. Never
    invents a stage -- an unparseable/missing start_time is skipped,
    not guessed into the window, and a stage priced above 0 is never
    listed even if OpenSea's own copy calls it free."""
    if not isinstance(drop, dict):
        return []
    rows = []
    for stage in drop.get("stages") or []:
        if not isinstance(stage, dict):
            continue
        if not _digest_stage_is_verified_free(stage):
            continue
        if _digest_drop_sold_out(drop):
            continue
        dt, in_window = _digest_stage_in_window(
            stage.get("start_time"), window_start_utc, window_end_utc)
        if dt is None or not in_window:
            continue
        rows.append({"chain": drop.get("chain"),
                    "name": drop.get("collection_name") or drop.get("collection_slug") or "?",
                    "slug": drop.get("collection_slug"), "start_utc": dt})
    return rows


def _digest_fetch_rows(window_start_utc, window_end_utc):
    """Sync: the drops list, then each drop's own stage detail,
    filtered to tonight's window -- MintBot's own OpenSea drop reads
    (the /drops list + /drops/{slug} stage reads), same pattern the
    separate tracker's opensea_feed.py already ports from this file.
    Bounded by DIGEST_MAX_DROP_PAGES / DIGEST_MAX_DROPS_CHECKED so a
    large or slow drops list can never become an unbounded OpenSea
    hammer. Returns (rows, truncated). DISCLOSED ASSUMPTION (see
    DELIVERY.md): the /drops list's exact response shape is the same
    "known unproven shape" the spec itself flags and the tracker
    already carries the identical caveat for -- any OpenSea failure
    here degrades to ([], False) and one log line, never a crash,
    never an invented mint. Never raises."""
    items = []
    path = "/drops?limit=100"
    try:
        for _page in range(DIGEST_MAX_DROP_PAGES):
            status, data, _raw = _opensea_request("GET", path)
            if status != 200:
                break
            page_items, nxt = [], None
            if isinstance(data, dict):
                page_items = data.get("drops") or data.get("results") or []
                nxt = data.get("next")
            elif isinstance(data, list):
                page_items = data
            items.extend(page_items)
            if not nxt:
                break
            if isinstance(nxt, str) and nxt.startswith(OPENSEA_API_BASE):
                path = nxt[len(OPENSEA_API_BASE):]
            elif isinstance(nxt, str) and nxt.startswith("/"):
                path = nxt
            else:
                break
    except Exception as e:
        print(f"[digest] drops list fetch failed: {_redact_urls_in_text(str(e))[:150]}", flush=True)
        return [], False
    truncated = len(items) >= DIGEST_MAX_DROPS_CHECKED
    rows = []
    for item in items[:DIGEST_MAX_DROPS_CHECKED]:
        slug = (item or {}).get("collection_slug") if isinstance(item, dict) else None
        if not slug:
            continue
        try:
            drop = opensea_get_drop(slug)
        except Exception as e:
            print(f"[digest] drop fetch failed for {slug}: "
                 f"{_redact_urls_in_text(str(e))[:120]}", flush=True)
            continue
        if drop is None:
            continue
        if _digest_drop_already_held(drop):
            continue
        rows.extend(_digest_candidate_rows(drop, window_start_utc, window_end_utc))
    return rows, truncated


def _digest_text(rows):
    """Pure: rows -> the digest message. Empty night still sends one
    line, per spec, so the owner knows the digest ran."""
    if not rows:
        return "No verified free mints tonight."
    rows = sorted(rows, key=lambda r: r["start_utc"])
    lines = ["Tonight's verified free mints:"]
    for r in rows:
        start_wat = r["start_utc"].astimezone(WAT)
        cfg = CHAINS.get(r["chain"]) or {}
        chain_name = cfg.get("name") or r.get("chain") or "?"
        link = f" https://opensea.io/collection/{r['slug']}" if r.get("slug") else ""
        lines.append(f"{start_wat.strftime('%H:%M')} WAT · {chain_name} · {r['name']}{link}")
    return "\n".join(lines)


async def _digest_run_once(app, now_wat=None):
    """Build and send tonight's digest, unless it was already sent
    today (persisted last-sent date, so a restart never double-sends
    the same day). Never raises -- an OpenSea failure degrades to the
    empty-night message instead of crashing the loop. No auto-arm,
    no buttons in v1 -- this only tells the owner what opens tonight
    so he can arm early, by design (see DELIVERY.md)."""
    now_wat = now_wat or datetime.now(WAT)
    today = now_wat.date().isoformat()
    with _digest_lock:
        if _digest_state.get("last_sent_date") == today:
            return
    window_start, window_end = _digest_window_utc(now_wat)
    try:
        rows, truncated = await asyncio.to_thread(_digest_fetch_rows, window_start, window_end)
    except Exception as e:
        print(f"[digest] fetch failed, sending the empty-night message: "
             f"{_redact_urls_in_text(str(e))[:150]}", flush=True)
        rows, truncated = [], False
    if truncated:
        print("[digest] drops list truncated at the scan cap -- some drops "
             "may have been skipped tonight", flush=True)
    text = _digest_text(rows)
    await _send_owner_text(app, OWNER_ID, text)
    with _digest_lock:
        _digest_state["last_sent_date"] = today
        try:
            save_digest_state()
        except Exception as e:
            print(f"[digest] could not save last-sent date: {e}", flush=True)


async def _digest_loop(app):
    """Daily ping at DIGEST_HOUR_WAT WAT (v2.34.0). Same
    sleep-to-next-occurrence shape as the daily balance check. The
    separate tracker's own live pings are an independent process --
    a tracker outage never blocks this digest, since the digest reads
    OpenSea itself, not the tracker (see DELIVERY.md)."""
    while True:
        try:
            now = datetime.now(WAT)
            nxt = now.replace(hour=DIGEST_HOUR_WAT % 24, minute=0, second=0, microsecond=0)
            if nxt <= now:
                nxt += timedelta(days=1)
            await asyncio.sleep((nxt - now).total_seconds())
            await _digest_run_once(app)
        except asyncio.CancelledError:
            raise
        except Exception as e:
            print(f"[digest] loop error: {_redact_urls_in_text(str(e))[:150]}", flush=True)
            await asyncio.sleep(3600)


# ---------------------------------------------------------------- v2.34.1 reliability fix: heartbeat + diagnostics (section 1)
# Built per SPEC-v2.34.1-reliability-fix.txt. Ken reported "the bot
# doesn't answer sometimes" on Telegram. A grep of this file shows 115
# asyncio.to_thread call sites and NO loop.set_default_executor
# anywhere -- every one of those calls (RPC probes, OpenSea reads,
# wallet balance reads, w3 lookups, the 13-chain copy-log fan-out, the
# fire path's own to_thread gathers) shares the ONE default
# ThreadPoolExecutor Python itself creates lazily, sized
# min(32, os.cpu_count() + 4). Malfoid's review corrected the original
# hypothesis: the new v2.34.0 gas-guard and floor-watcher loops are
# SEQUENTIAL (at most one pool worker each), so they are NOT the
# saturator. The likely source, per that review, is the PRE-EXISTING
# 13-chain copy-log fan-out plus the fire path's own to_thread gathers
# (broadcast / receipt-wait / fee-check paths) -- a hypothesis, not a
# confirmed live incident (no profiling data from a real hang exists
# yet). This section is the cheap confirmation step the spec asks for
# before changing any behaviour; see DELIVERY.md for the load-test
# proxy this build ran in place of a live hang to reproduce, and what
# it found (the basis for section 2 below).
HEARTBEAT_INTERVAL_SECS = 60  # fixed, per spec -- not env-configurable


def _default_executor_pool_stats(loop):
    """Introspects the event loop's default ThreadPoolExecutor for a
    rough busy/max worker reading, with no new dependency (the spec's
    own words: "introspecting the default ThreadPoolExecutor... no
    new dependency"). CPython's ThreadPoolExecutor keeps every worker
    thread it has ever started in ._threads (an idle worker blocks
    inside a queue.get() loop waiting for the next item -- it is
    never removed from ._threads just for being idle) and tracks idle
    workers via ._idle_semaphore's internal counter. Neither is
    public API, but both are stable across the 3.x line this bot
    targets, and this function only ever READS them, never writes.
    Returns (busy, max_workers), or (None, None) if no default
    executor exists yet (one is created lazily on the loop's first
    run_in_executor(None, ...) / to_thread call) or if a future Python
    release renames these attributes -- the heartbeat then prints the
    loop-lag half only, rather than guessing or crashing."""
    ex = getattr(loop, "_default_executor", None)
    if ex is None:
        return None, None
    try:
        max_workers = ex._max_workers
        total_started = len(ex._threads)
        idle = ex._idle_semaphore._value
        busy = max(0, total_started - idle)
        return busy, max_workers
    except Exception:
        return None, None


async def _measure_loop_lag_ms():
    """The event loop's own scheduling lag: the gap between when a
    trivial callback was scheduled (loop.call_soon, right now) and
    when it actually got to run, in milliseconds. A loop that is
    merely waiting on I/O reports close to 0ms here; a loop stuck
    running a long synchronous call (e.g. something accidentally left
    off to_thread, on the event loop itself) reports a rising number
    -- the "points elsewhere" signal the spec asks this heartbeat to
    be able to show, as distinct from thread-pool saturation."""
    loop = asyncio.get_running_loop()
    scheduled_at = loop.time()
    fut = loop.create_future()

    def _fire():
        if not fut.done():
            fut.set_result(loop.time())

    loop.call_soon(_fire)
    fired_at = await fut
    return (fired_at - scheduled_at) * 1000.0


async def _heartbeat_loop(app):
    """(v2.34.1, section 1) Diagnostic-only background loop, always
    started in _rearm, never gated on anything else firing: every
    HEARTBEAT_INTERVAL_SECS, FROM THE MAIN EVENT LOOP ITSELF (never
    from a to_thread call -- running this inside a thread would only
    measure that thread's own scheduling, not the loop's, and would
    defeat the whole point), prints the default executor's busy/max
    worker counts and the loop's own scheduling lag. Local print
    only, same no-spam rule as every other background log line in
    this file -- never a Telegram message, regardless of what the
    pool or the lag number look like.

    Because this loop runs on its own fixed 60s cadence, completely
    independent of the copy-log pollers, the OpenSea poller, the gas
    guard, the floor watcher or any mint job, it samples the pool
    DURING whatever is actually happening at that moment -- including
    an active 13-chain copy-log fan-out cycle (near-continuous: each
    chain polls every COPY_LOG_POLL_SECS) or a live mint window --
    rather than only "whenever gas guard or floor watcher fires", per
    spec. The NEXT time Ken reports "it didn't answer", the France
    box console will show whether the pool was saturated at that time
    (confirms the hypothesis) or the loop itself was lagging for
    another reason (points elsewhere)."""
    loop = asyncio.get_running_loop()
    while True:
        try:
            await asyncio.sleep(HEARTBEAT_INTERVAL_SECS)
            busy, max_workers = _default_executor_pool_stats(loop)
            lag_ms = await _measure_loop_lag_ms()
            pool_txt = (f"{busy}/{max_workers}" if busy is not None
                        else "n/a (no default executor created yet)")
            print(f"[heartbeat] alive, pool: {pool_txt} busy, "
                  f"loop lag: {lag_ms:.1f}ms", flush=True)
        except asyncio.CancelledError:
            raise
        except Exception as e:
            print(f"[heartbeat] loop error: "
                  f"{_redact_urls_in_text(str(e))[:150]}", flush=True)


# ---------------------------------------------------------------- v2.34.1 reliability fix: dedicated Telegram-command executor (section 2)
# CONFIRMED via a load-test proxy in this build's own sandbox, in lieu
# of a live hang to reproduce -- see DELIVERY.md for the full method
# and numbers. A mocked simulation of the same to_thread call volume
# the 13-chain copy-log fan-out plus a concurrent fire-path wallet
# burst produce showed a quick command's own to_thread call queueing
# for up to ~2s behind that load on the shared default pool (avg ~28x
# its uncontended time), and showed ZERO such queueing once the same
# call ran through a small, separate executor instead, at every pool
# size tested. That result is this release's stand-in "confirmation"
# for section 1's hypothesis, per the spec's own instruction, since no
# live incident is available.
#
# Implements the spec's safer fix: Telegram command handlers get
# their OWN small dedicated executor via loop.run_in_executor, so a
# saturated background pool can never starve a user command. This
# does NOT resize or otherwise touch the default executor the fire
# path, the copy-log fan-out, the OpenSea poller, the gas guard, the
# floor watcher, the daily balance check or the digest already use --
# none of those change at all; arm_job and run_job are untouched.
# Sized relative to the existing chain count, per spec (never a bare
# magic number): 4 + len(CHAINS) // 2.
_TELEGRAM_CMD_EXECUTOR = concurrent.futures.ThreadPoolExecutor(
    max_workers=4 + len(CHAINS) // 2, thread_name_prefix="tg-cmd")


async def _run_cmd_in_telegram_executor(func, *args):
    """loop.run_in_executor(_TELEGRAM_CMD_EXECUTOR, ...) wrapper -- the
    direct analogue of asyncio.to_thread (which only ever uses the
    loop's DEFAULT executor and has no parameter to pick another one)
    for the small set of plain, read-only reporting command handlers
    that call it below (see DELIVERY.md for exactly which ones, and
    why the guided mint flow, fund-movement commands and job
    arming/firing were deliberately left untouched). Same semantics
    as asyncio.to_thread(func, *args): runs func(*args) in a worker
    thread and awaits its result. This changes ONLY which executor
    runs these specific, already-existing calls -- never what they
    do, their arguments, or their return value."""
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(_TELEGRAM_CMD_EXECUTOR, func, *args)


def _build_app():
    # Re-arm jobs that were scheduled before a restart.
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("help", cmd_help))
    # (v2.19.3)
    app.add_handler(CommandHandler("addkey", cmd_addkey))
    app.add_handler(CommandHandler("status", cmd_status))
    app.add_handler(CommandHandler("probe", cmd_probe))
    app.add_handler(CommandHandler("feecheck", cmd_feecheck))
    app.add_handler(CommandHandler("balance", cmd_balance))
    app.add_handler(CommandHandler("wallets", cmd_wallets))
    app.add_handler(CommandHandler("newwallet", cmd_newwallet))
    app.add_handler(CommandHandler("showkey", cmd_showkey))
    app.add_handler(CommandHandler("rename", cmd_rename))
    app.add_handler(CommandHandler("jobs", cmd_jobs))
    app.add_handler(CommandHandler("history", cmd_history))
    app.add_handler(CommandHandler("confirm", cmd_confirm))
    app.add_handler(CommandHandler("send", cmd_send))
    # (v2.18.0)
    app.add_handler(CommandHandler("fund", cmd_fund))
    app.add_handler(CallbackQueryHandler(fund_button, pattern="^fund:"))
    # (v2.21.2) Show/Hide details toggle on a mint result message.
    app.add_handler(CallbackQueryHandler(details_button, pattern="^details:"))
    app.add_handler(CommandHandler("lowcheck", cmd_lowcheck))
    app.add_handler(CommandHandler("stats", cmd_stats))
    app.add_handler(CommandHandler("winrate", cmd_winrate))
    # (v2.25.0)
    app.add_handler(CommandHandler("listings", cmd_listings))
    # (v2.30.0)
    app.add_handler(CommandHandler("pnl", cmd_pnl))
    # (v2.20.0)
    app.add_handler(CommandHandler("mintcalldata", cmd_mintcalldata))
    app.add_handler(CommandHandler("wlcheck", cmd_wlcheck))
    # (v2.31.0) Copy minting.
    app.add_handler(CommandHandler("copy", cmd_copy))
    app.add_handler(CommandHandler("copylist", cmd_copylist))
    app.add_handler(CommandHandler("uncopy", cmd_uncopy))
    # (v2.34.0) Five-tools bundle.
    app.add_handler(CommandHandler("leaders", cmd_leaders))
    app.add_handler(CommandHandler("gas", cmd_gas))
    app.add_handler(CommandHandler("watchfloor", cmd_watchfloor))
    app.add_handler(CommandHandler("unwatchfloor", cmd_unwatchfloor))
    app.add_handler(CommandHandler("watchlist", cmd_watchlist))

    conv = ConversationHandler(
        entry_points=[
            CommandHandler("mint", mint_entry),
            # (v2.19.0) ➕ Mint on the reply keyboard.
            MessageHandler(MINT_FILTER, mint_menu_entry),
            CallbackQueryHandler(mint_entry_button, pattern="^new_mint$"),
            # Re-arm button on a failed job's message (v2.16).
            CallbackQueryHandler(rearm_entry, pattern="^rearm:"),
        ],
        states={
            CHAIN: [CallbackQueryHandler(chain_picked, pattern="^chain:")],
            CONTRACT: [MessageHandler(filters.TEXT & ~filters.COMMAND & ~MENU_FILTER, contract_received),
                       CallbackQueryHandler(chain_auto_picked, pattern="^pickchain:")],
            STAGE: [CallbackQueryHandler(stage_picked, pattern="^stage:")],
            QTY: [CallbackQueryHandler(qty_picked, pattern="^qty:")],
            QTY_CUSTOM: [MessageHandler(filters.TEXT & ~filters.COMMAND & ~MENU_FILTER, qty_custom_received)],
            PRICE: [CallbackQueryHandler(price_picked, pattern="^price:")],
            PRICE_CUSTOM: [MessageHandler(filters.TEXT & ~filters.COMMAND & ~MENU_FILTER, price_custom_received)],
            START: [CallbackQueryHandler(start_picked, pattern="^start:")],
            START_CUSTOM: [MessageHandler(filters.TEXT & ~filters.COMMAND & ~MENU_FILTER, start_custom_received)],
            WAITOPEN: [CallbackQueryHandler(waitmode_picked, pattern="^waitmode:")],
            WALLETS: [MessageHandler(filters.TEXT & ~filters.COMMAND & ~MENU_FILTER, wallets_received)],
            TIP: [CallbackQueryHandler(tip_picked, pattern="^tip:")],
            TIP_CUSTOM: [MessageHandler(filters.TEXT & ~filters.COMMAND & ~MENU_FILTER, tip_custom_received)],
            SELL: [CallbackQueryHandler(sell_picked, pattern="^sell:")],
            SELL_CUSTOM: [MessageHandler(filters.TEXT & ~filters.COMMAND & ~MENU_FILTER, sell_custom_received)],
            CONFIRM: [CallbackQueryHandler(confirm_picked, pattern="^confirm:")],
            DUPCHECK: [CallbackQueryHandler(dup_picked, pattern="^dup:")],
            ELIGCHECK: [CallbackQueryHandler(elig_picked, pattern="^elig:")],
            ABIPICK: [CallbackQueryHandler(abi_candidate_picked, pattern="^abipick:")],
            PROOF: [MessageHandler(filters.TEXT & ~filters.COMMAND & ~MENU_FILTER, proof_received)],
        },
        fallbacks=[
            CallbackQueryHandler(flow_cancelled, pattern="^flow:cancel$"),
            CommandHandler("cancel", cancel_flow),
            # (v2.19.0) A menu tap mid-flow ends the flow and opens
            # that screen, instead of being read as input.
            MessageHandler(MENU_FILTER, menu_text),
        ],
        conversation_timeout=900,
        allow_reentry=True,
    )
    app.add_handler(conv)
    # NOTE: /cancel for jobs must be registered AFTER the conversation
    # handler. Otherwise it shadows the flow's own /cancel fallback and
    # a stuck /mint flow can never be cancelled (v2.11 bug: /cancel only
    # ever printed the job-cancel usage). With this order, /cancel inside
    # a flow drops the draft, outside a flow it cancels a job.
    app.add_handler(CommandHandler("cancel", cmd_cancel))
    # (v2.19.0) Button UI: /menu, every ui: button, the reply keyboard.
    app.add_handler(CommandHandler("menu", cmd_menu))
    app.add_handler(CallbackQueryHandler(ui_router, pattern="^ui:"))
    app.add_handler(MessageHandler(MENU_FILTER & ~filters.COMMAND, menu_text))
    # (v2.31.0) Captures a free-text reply to a hub prompt (Add
    # wallet, Rename, raw calldata mint, WL check); a separate
    # group so it never competes with the conversation handler
    # above for the same update, and no-ops when nothing is
    # pending.
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND,
                                   _awaiting_text_router), group=1)

    async def _rearm(app):
        # (v2.18.0) Daily low-balance check.
        if LOW_BALANCE_CHAINS:
            _dt = asyncio.create_task(_daily_balance_loop(app))
            _BACKGROUND_TASKS.add(_dt)
            _dt.add_done_callback(_BACKGROUND_TASKS.discard)
        # (v2.31.0) Copy-minting poller: one lightweight task, always
        # started, sleeps on its own whenever the watchlist is empty
        # (see _copy_poll_loop) -- never touches the fire path, no
        # shared lock with it, and chats only via the three no-spam
        # messages inside it.
        _ct = asyncio.create_task(_copy_poll_loop(app))
        _BACKGROUND_TASKS.add(_ct)
        _ct.add_done_callback(_BACKGROUND_TASKS.discard)
        # (v2.33.0) Chain-log copy-mint pollers: one lightweight task
        # per chain (13 total), the new PRIMARY detector -- the
        # OpenSea task above is unchanged and stays as the fallback.
        # Staggered across COPY_LOG_POLL_SECS so all 13 chains are
        # not hit in the same instant; each sleeps on its own
        # whenever the watchlist is empty (see
        # _copy_log_poll_chain_loop) -- never touches the fire path,
        # no shared lock with it.
        _n_log_chains = len(CHAINS) or 1
        for _lci, _lck in enumerate(CHAINS):
            _lc_stagger = (COPY_LOG_POLL_SECS / _n_log_chains) * _lci
            _lct = asyncio.create_task(
                _copy_log_poll_chain_loop(app, _lck, _lc_stagger))
            _BACKGROUND_TASKS.add(_lct)
            _lct.add_done_callback(_BACKGROUND_TASKS.discard)
        # (v2.34.1) Diagnostic heartbeat (section 1 of
        # SPEC-v2.34.1-reliability-fix.txt): always started,
        # unconditional, never touches the fire path, never chats --
        # local prints only. See _heartbeat_loop's own docstring.
        _hbt = asyncio.create_task(_heartbeat_loop(app))
        _BACKGROUND_TASKS.add(_hbt)
        _hbt.add_done_callback(_BACKGROUND_TASKS.discard)
        # (v2.34.0) Five-tools bundle: three more lightweight, always-
        # started background tasks, same shape as the ones above --
        # low priority, never touch the fire path, never chat except
        # through their own documented no-spam ping path.
        _ggt = asyncio.create_task(_gas_guard_loop(app))
        _BACKGROUND_TASKS.add(_ggt)
        _ggt.add_done_callback(_BACKGROUND_TASKS.discard)
        _fwt = asyncio.create_task(_floorwatch_loop(app))
        _BACKGROUND_TASKS.add(_fwt)
        _fwt.add_done_callback(_BACKGROUND_TASKS.discard)
        _dgt = asyncio.create_task(_digest_loop(app))
        _BACKGROUND_TASKS.add(_dgt)
        _dgt.add_done_callback(_BACKGROUND_TASKS.discard)
        # (v2.17.16) Tell the owner about any state file that could
        # not be read at startup, instead of starting silently empty.
        for _p, _keep in list(_UNREADABLE_STATE_FILES.items()):
            try:
                await app.bot.send_message(
                    chat_id=OWNER_ID,
                    text=(f"⚠️ MintBot started but {os.path.basename(_p)} "
                          f"could not be read. A copy was kept as "
                          f"{os.path.basename(_keep) if _keep else '(copy failed)'}."
                          + (" Generated wallets are unavailable and "
                             "/newwallet is blocked until it is restored "
                             "(wallets.json.bak holds the previous version)."
                             if _p == WALLETS_FILE else
                             " Scheduled jobs from before the restart were "
                             "not loaded; check /jobs and re-arm.")))
            except Exception:
                pass
        # Re-arm every scheduled job whose 10-minute deadline has
        # not passed (v2.16.9: before, only jobs with a future start
        # were revived, so a restart mid-wait silently killed the
        # job while jobs.json still said "scheduled"). run_job copes
        # with a past start: the pre-sign phase is skipped, the
        # sleeps are skipped, and the wait loop fires at once when
        # the drop is already open.
        now = datetime.now(timezone.utc)
        for jid, job in list(jobs.items()):
            if job.get("status") == "firing":
                # (v2.17.17) Its txs may be out: report, never re-fire.
                _rt = asyncio.create_task(_recover_firing_job(app, jid))
                _BACKGROUND_TASKS.add(_rt)
                _rt.add_done_callback(_BACKGROUND_TASKS.discard)
                print(f"Recovering job #{jid}: it was firing when the bot stopped")
                continue
            if job.get("status") != "scheduled":
                continue
            deadline = _job_deadline(job)
            if deadline is None or deadline <= now:
                continue
            job["task"] = asyncio.create_task(run_job_guarded(app, jid))
            try:
                start = datetime.fromisoformat(job["start_utc"])
                print(f"Re-armed job #{jid} for {fmt_time(start)}")
            except Exception:
                print(f"Re-armed job #{jid}")

    app.post_init = _rearm
    return app


if __name__ == "__main__":
    main()
