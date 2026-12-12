# Chain configs for MintBot.
#
# Adding a new chain later = one entry here. Nothing else in the bot
# needs to change. Each entry needs:
#   chain_id : the number the chain uses (MetaMask shows it too)
#   rpcs     : public RPC URLs for the chain, in order. The bot tries
#              : each one until one answers (v2.10 fallbacks). Verified
#              : live 2026-11-14: Base has 2 working, Arbitrum and
#              : HyperEVM 2 each. Robinhood has 2 since v2.16.7: the
#              : official endpoint plus PublicNode (verified live
#              : 2026-11-16, chain ID 4663, ~0.4-0.9s per call, same
#              : speed as the official one; its value is failover,
#              : not speed). Blockmachine's free endpoint was tried
#              : and rejected the same day: it answered but took
#              : 13s and 152s for a chainId call.
#   send_only_rpcs : endpoints that take transactions but answer no
#              : reads (sequencer endpoints). Used for broadcasting
#              : only, never for chainId / balance / sim / clock reads.
#              : send_only_enabled controls whether they join the
#              : parallel transaction fan-out. Robinhood is enabled
#              : from v2.17.4 alongside its normal RPC fallbacks; Base
#              : remains disabled until a funded-wallet send is tested.
#   private RPC: set RPC_URL_<CHAIN> in the environment (e.g.
#              : RPC_URL_ROBINHOOD, a free Alchemy key) and it is
#              : tried first for reads and broadcasts. Unset means
#              : the public list only. Nothing else needs to change.
#   symbol   : the gas token (ETH on most L2s, HYPE on HyperEVM)
#   explorer : block explorer, used in the bot's result messages
#   name     : short name you type in /mint
#   priority_fee_gwei : the EIP-1559 tip at attempt 0 (v2.16.9).
#              : 0.1 gwei is plenty on Robinhood/Base, where the
#              : sequencer orders by arrival, but on Ethereum the
#              : tip is the ordering lever, so Ethereum pays 1.0.
#              : A ~200k-gas mint at a 1 gwei tip costs ~0.0002 ETH.
#              : Missing key means 0.1 (the old behaviour).
#   block_time_secs : typical block interval (v2.17.16). Sets the
#              : pre-signed receipt wait (3x, floor 10s) and the
#              : block-age allowance in the clock-offset bounds.
#              : Missing key means 1.0 for the clock, 10s receipt wait.
#   cheap_revert_ok : (v2.21.4) when True, the wait-for-open loop's
#              : very first attempt fires at the on-chain start time
#              : WITHOUT waiting for a passing simulation first --
#              : trading a possible wasted-gas revert (the drop
#              : turns out to not actually be open yet) for never
#              : missing the open by being up to one block late
#              : (eth_call simulates against the latest already-
#              : mined block, so it can lag the true chain head).
#              : Only every wallet's FIRST send on a job takes this
#              : risk; every retry after it still re-simulates first
#              : (_resim_wallet, unchanged), so a genuinely-not-open
#              : drop costs at most one attempt's gas per wallet, not
#              : a burned retry budget. Missing key (or False) means
#              : the old behaviour: always wait for a passing sim
#              : before firing, same as every release through
#              : v2.21.3. (v2.29.0) Enabled on Robinhood ONLY: a
#              : NotActive revert there costs ~0.0000015 ETH, while
#              : waiting for a passing sim costs a 0.4-0.9s round
#              : trip right at the open. Every other chain stays
#              : unset -- whether a chain's gas is cheap enough to
#              : accept that tradeoff is the owner's call, not a judgment
#              : this bot makes on its own; see the v2.21.4 Ai-Ai
#              : post for the open question.

CHAINS = {
    "robinhood": {
        "name": "Robinhood Chain",
        "chain_id": 4663,
        "rpcs": [
            "https://rpc.mainnet.chain.robinhood.com",
            "https://robinhood-rpc.publicnode.com",
        ],
        # (v2.17.12) Read-lag-prone RPCs: the official endpoint lags
        # ~6-10 blocks behind Alchemy (measured Nov 2026, still ~10
        # behind on the Nov 20 probe), so until the probe proves it
        # fresh it must not win the read ranking over PublicNode:
        # nonces and fees read from a stale block are the wrong
        # numbers for a race. Still a broadcast destination and a
        # read fallback when nothing fresher answers.
        "lag_prone_rpcs": [
            "https://rpc.mainnet.chain.robinhood.com",
        ],
        # Sequencer endpoint, blast-only: it answers transaction
        # submissions but not eth_chainId / reads. Enabled in v2.17.4
        # as an ADDITIONAL parallel broadcast destination. Existing
        # read RPCs remain in the fan-out as independent fallbacks;
        # the bot uses the same signed raw transaction/hash everywhere.
        # If the sequencer rejects or is unavailable, the other RPCs
        # continue racing. Disable this flag only if live logs show it
        # is consistently harmful or the endpoint changes.
        "send_only_rpcs": [
            "https://sequencer.mainnet.chain.robinhood.com",
        ],
        "send_only_enabled": True,
        # (v2.29.0) cheap_revert_ok: the wait-for-open loop's very
        # first attempt at the known start fires on the clock
        # without waiting for a passing sim (see the header
        # comment). A NotActive revert on Robinhood costs
        # ~0.0000015 ETH; waiting for the sim costs a 0.4-0.9s
        # round trip at the open. Robinhood is the ONLY chain
        # with this set.
        "cheap_revert_ok": True,
        "symbol": "ETH",
        "explorer": "https://robinhoodchain.blockscout.com",
        # (v2.21.6) Was missing, so this fell back to the 1.0s
        # default. Robinhood Chain is an Arbitrum Orbit chain (see
        # the ordering comment on Base's priority_fee note
        # elsewhere) and typically runs sub-second blocks; 0.25s
        # matches the same estimate used for Arbitrum One above but
        # is likewise NOT independently verified live against this
        # specific chain -- flag for a live check.
        "block_time_secs": 0.25,
    },
    "base": {
        "name": "Base",
        "chain_id": 8453,
        # (v2.21.6) base.publicnode.com and base-rpc.publicnode.com
        # are the same provider (PublicNode) under two hostnames --
        # keeping both used 2 of 3 fallback slots on one provider's
        # health, so a PublicNode-wide outage took out 2/3 of the
        # read fallback instead of 1/3. Down to one PublicNode entry
        # plus the official RPC: 2 distinct providers instead of 1
        # distinct + 1 duplicate.
        "rpcs": [
            "https://mainnet.base.org",
            "https://base.publicnode.com",
        ],
        # Sequencer endpoint, blast-only (see Robinhood above).
        # Defined but DISABLED and unverified: it closed the
        # connection without a response when probed from this VM
        # on 2026-11-16, and wallet 1 holds 0 gas on Base, so no
        # send test is possible until a Base wallet is funded.
        # (v2.29.0) Phase A re-probe: run base_sequencer_probe.py
        # FROM THE FRANCE BOX (plugged.host), not from this VM --
        # the 2026-11-16 failure was a probe from this VM and
        # proves nothing about the France box. See
        # BASE_SEQUENCER_REPROBE.md for the procedure. Phase B
        # (send test, then flip this flag True) stays BLOCKED
        # until a Base wallet is funded. Do NOT enable blindly.
        "send_only_rpcs": [
            "https://mainnet-sequencer.base.org",
        ],
        "send_only_enabled": False,
        "symbol": "ETH",
        "explorer": "https://basescan.org",
        "block_time_secs": 2,
        # (v2.24.1) Base orders transactions by priority fee within
        # each ~200ms block (confirmed from Base's own docs,
        # flagged in Malfoid's review and built as a per-job --tip
        # override in v2.24.0) -- the old 0.1 gwei default, shared
        # with every other chain here, was tuned for chains that
        # order by arrival instead and simply lost races on Base.
        # 2 gwei is the owner's chosen default (not independently
        # verified against live Base mempool data -- a ~200k-gas
        # mint at 2 gwei tip costs ~0.0004 ETH, negligible either
        # way): --tip on a specific job still overrides this, same
        # as it overrides any other chain's default.
        "priority_fee_gwei": 2.0,
    },
    "arbitrum": {
        "name": "Arbitrum One",
        "chain_id": 42161,
        "rpcs": [
            "https://arb1.arbitrum.io/rpc",
            "https://arbitrum.publicnode.com",
        ],
        "symbol": "ETH",
        "explorer": "https://arbiscan.io",
        # (v2.21.6) Was missing, so this fell back to the 1.0s
        # default (4 blocks of slop on a chain this fast). Arbitrum
        # One's block time is commonly cited around 0.25-0.3s, but
        # this value is NOT independently verified live against this
        # chain the way Robinhood/Base/Ethereum's figures were --
        # flag for a live check before fully trusting the receipt-
        # wait timing it drives.
        "block_time_secs": 0.25,
    },
    "hyperevm": {
        "name": "HyperEVM",
        "chain_id": 999,
        "rpcs": [
            "https://rpc.hyperliquid.xyz/evm",
            "https://hyperliquid.drpc.org",
        ],
        "symbol": "HYPE",
        "explorer": "https://hyperevmscan.io",
        # (v2.21.6) Was missing, so this fell back to the 1.0s
        # default. 1.0s is a placeholder, not a verified figure for
        # HyperEVM specifically -- flag for a live check; using the
        # same fallback the code already used when the key was
        # absent is deliberately a no-worse-than-before change, not
        # a claim this number is correct.
        "block_time_secs": 1,
    },
    "ethereum": {
        "name": "Ethereum",
        "chain_id": 1,
        # (v2.35.3) Ethereum RPC fallbacks: copy job #6 (2026-12-09)
        # showed eth.drpc.org rate-limiting the shared host IP while
        # ethereum.publicnode.com worked. PublicNode stays first;
        # BlastAPI is the independent fallback. rpc.mevblocker.io
        # sits ahead of drpc, but its sends go through a private
        # relay, so treat it as a read fallback first and foremost.
        # drpc is kept, demoted to last (health ranking demotes it
        # further once it fails). All three new endpoints answered
        # eth_chainId/eth_blockNumber live 2026-12-09; Flashbots was
        # NOT added (13s answers, wrong semantics for an FCFS race).
        # The free dRPC API key (RPC_URL_ETHEREUM) needs no code
        # change: _private_rpc_url already puts it first.
        "rpcs": [
            "https://ethereum.publicnode.com",
            "https://ethereum-rpc.publicnode.com",
            "https://eth-mainnet.public.blastapi.io",
            "https://rpc.mevblocker.io",
            "https://eth.drpc.org",
        ],
        "symbol": "ETH",
        "explorer": "https://etherscan.io",
        "priority_fee_gwei": 1.0,
        "block_time_secs": 12,
    },
    "ink": {
        "name": "Ink",
        "chain_id": 57073,
        "rpcs": [
            "https://rpc-gel.inkonchain.com",
            "https://ink.drpc.org",
        ],
        "symbol": "ETH",
        "explorer": "https://explorer.inkonchain.com",
        # (v2.21.6) Was missing, so this fell back to the 1.0s
        # default. Ink is an OP Stack chain and commonly runs a ~1s
        # block time, closer to a real figure than HyperEVM's entry
        # above, but still not independently verified live against
        # this chain -- flag for a live check.
        "block_time_secs": 1,
    },
    # (v2.32.0) Nice-to-haves: seven more EVM chains requested by the
    # owner. Chain IDs confirmed against each chain's own official
    # docs before coding (not guessed) -- see DELIVERY_v2.32.0.md for
    # the exact sources. Each entry's 2 RPCs were confirmed live
    # during this build's research pass (chainlist.org's own
    # continuously-probed height table, and/or the RPC provider's own
    # live status page showing a current block height and the same
    # chain ID) -- this sandbox has no outbound network access for
    # run_python itself to fire a literal eth_blockNumber call, so
    # that live check ran via url_fetch against chainlist.org and the
    # provider pages, not via a JSON-RPC client here; see
    # DELIVERY_v2.32.0.md section 2 for exactly what was observed per
    # chain. No sequencer-only endpoint is enabled for any of these
    # seven (v2.29.0's Base re-probe is the only sequencer work in
    # flight); one is flagged with a one-line note below where an
    # obvious one looks likely but was not confirmed from public
    # docs during this pass -- not enabled blindly either way.
    "optimism": {
        "name": "Optimism",
        "chain_id": 10,
        "rpcs": [
            "https://mainnet.optimism.io",
            "https://optimism.publicnode.com",
        ],
        "symbol": "ETH",
        "explorer": "https://optimistic.etherscan.io",
        # Live 2026-12-06: optimism.publicnode.com's own gateway page
        # reports "Avg block time 2.00 s" for the network it is
        # serving right now -- used directly instead of a guess.
        "block_time_secs": 2,
        # OP Stack chain, same family as Base: Base's own tip note
        # above (priority_fee_gwei 2.0) exists because Base orders by
        # priority fee within a block. Optimism's own docs were not
        # checked for the same ordering claim during this pass, so no
        # priority_fee_gwei override is set here -- it gets the
        # 0.1 gwei default like every other unflagged chain. Revisit
        # if a real race is lost on Optimism.
    },
    "polygon": {
        "name": "Polygon",
        "chain_id": 137,
        # polygon-rpc.com (the long-time "the" public Polygon RPC) now
        # says on its own live page (checked 2026-12-06) that keyless
        # public access is deprecated in favour of a free Ankr account
        # -- so it is deliberately NOT used here; these two are free
        # and keyless, confirmed live the same day.
        "rpcs": [
            "https://polygon-bor-rpc.publicnode.com",
            "https://polygon.drpc.org",
        ],
        # Polygon's native gas token migrated from MATIC to POL in
        # 2024; chainlist.org's live chain table (checked 2026-12-06)
        # lists the current currency as POL.
        "symbol": "POL",
        "explorer": "https://polygonscan.com",
        # Live 2026-12-06: polygon-bor-rpc.publicnode.com's own
        # gateway page reports "Avg block time 1.49 s".
        "block_time_secs": 1.5,
    },
    "blast": {
        "name": "Blast",
        "chain_id": 81457,
        "rpcs": [
            "https://rpc.blast.io",
            "https://blast.drpc.org",
        ],
        "symbol": "ETH",
        "explorer": "https://blastscan.io",
        # OP Stack chain (confirmed via dRPC's own Blast chain page);
        # no live-measured block time was available during this pass
        # the way Optimism/Polygon/Avalanche's were -- 2s matches the
        # OP Stack family default used for Base elsewhere in this
        # file, not an independently verified Blast-specific figure.
        # Flag for a live check, same caveat style as Arbitrum/Ink's
        # existing entries above.
        "block_time_secs": 2,
        # Base-style dedicated sequencer-only broadcast endpoint
        # (mainnet-sequencer.base.org's equivalent) was NOT confirmed
        # from public docs for Blast during this research pass -- an
        # OP Stack chain like this plausibly has one, but guessing
        # its hostname and wiring it in unverified is exactly what
        # the spec says not to do. None added.
    },
    "zora": {
        "name": "Zora",
        "chain_id": 7777777,
        "rpcs": [
            "https://rpc.zora.energy",
            "https://zora.drpc.org",
        ],
        "symbol": "ETH",
        "explorer": "https://explorer.zora.energy",
        # OP Stack chain (confirmed via dRPC's own Zora chain page,
        # "secured by Ethereum and Powered by the OP Stack"); no
        # Zora-specific live block time measurement was available
        # during this pass, same caveat as Blast above -- 2s is the
        # OP Stack family default, not independently verified here.
        "block_time_secs": 2,
    },
    "avalanche": {
        "name": "Avalanche C-Chain",
        "chain_id": 43114,
        "rpcs": [
            "https://api.avax.network/ext/bc/C/rpc",
            "https://avalanche-c-chain-rpc.publicnode.com",
        ],
        "symbol": "AVAX",
        "explorer": "https://snowtrace.io",
        # Live 2026-12-06: avalanche-c-chain-rpc.publicnode.com's own
        # gateway page reports "Avg block time 0.92 s" for the network
        # it is serving right now -- used directly instead of a guess.
        "block_time_secs": 0.92,
    },
    # Circle's Arc: an EVM L1 for stablecoin finance, gas paid in USDC
    # (18-decimal "wei" unit like every other EVM chain's native gas
    # token -- Web3.to_wei's gwei/ether math is unaffected by what the
    # token is actually called). Chain ID 5042 confirmed against
    # Arc's own docs (docs.arc.io / dune.com's Arc overview / the
    # easylist issue naming Arc's launch) and independently against
    # dRPC's own live Arc chain page (hex 0x13b2 = 5042), all checked
    # 2026-12-06 -- launched 2026-09-16, so genuinely new, not a typo
    # of an older chain.
    "arc": {
        "name": "Arc",
        "chain_id": 5042,
        "rpcs": [
            "https://rpc.mainnet.arc.io",
            "https://arc.drpc.org",
        ],
        "symbol": "USDC",
        "explorer": "https://explorer.arc.io",
        # Arc's own docs describe "sub-second deterministic finality"
        # via its Malachite consensus engine, not a fixed block
        # interval the way an OP Stack chain has one -- no exact
        # figure was published to independently verify, so this is a
        # conservative placeholder, flagged the same way HyperEVM's
        # 1.0 placeholder already is in this file, not a measured
        # number.
        "block_time_secs": 0.5,
    },
    # Elysium (Kinetiq): an Arbitrum Orbit L2 for the Hyperliquid
    # ecosystem that SETTLES TO HyperEVM -- genuinely a separate chain
    # from MintBot's existing "hyperevm" entry (chain_id 999) above,
    # not the same network under another name. Confirmed multiple
    # independent ways before adding, per the spec's explicit
    # instruction to check this first: (1) Elysium has its own chain
    # ID, 99901, distinct from HyperEVM's 999 (confirmed via
    # elysium.kinetiq.xyz's own "Connecting to Elysium" docs page,
    # Chainstack's "What Is Elysium?" explainer, and independently via
    # dRPC's own live Elysium chain page, hex 0x1863d = 99901 -- three
    # independent sources, checked 2026-12-06); (2) it has its own
    # sequencer (Kinetiq built it, Conduit operates the chain
    # infrastructure, per conduit.xyz's own "Infrastructure Powering
    # Elysium" post) and its own ~100ms block cadence, not HyperEVM's;
    # (3) "settles to HyperEVM" is the same kind of relationship Base
    # or Arbitrum One have to Ethereum in this same file -- an L2
    # anchored to a different chain, not a rename of it.
    "elysium": {
        "name": "Elysium",
        "chain_id": 99901,
        "rpcs": [
            "https://rpc.elysium.kinetiq.xyz",
            "https://elysium.drpc.org",
        ],
        "symbol": "HYPE",
        "explorer": "https://elysium.kinetiq.xyz/explorer",
        # Kinetiq's own docs target 100ms (0.1s) blocks; Chainstack's
        # live-measured sample (2026-11-18, 100k-block window) found
        # it running slower under real load: 181ms average, 751ms
        # over the most recent 1,000 blocks. 0.15s splits the
        # difference between the vendor target and the slower
        # recently-measured figure -- flagged as not independently
        # re-measured during THIS build's pass, same disclosure style
        # as every other placeholder block_time_secs in this file.
        "block_time_secs": 0.15,
    },
    # (v2.36.0) BNB Chain (BSC), added the day OpenSea launched BNB
    # Chain support (2026-12-11) so the bot is ready for BSC drops
    # instead of after them. Plain EVM chain, no sequencer. SeaDrop
    # verified deployed at its canonical address
    # 0x00005EA00Ac477B1030CE78506496e8C2dE24bf5 on 2026-12-11
    # (eth_getCode: 21,081 bytes, mintPublic selector present, same
    # bytecode from two independent RPCs), so OpenSea allowlist and
    # SeaDrop mints work the same as on the other chains.
    # RPCs verified live from the build VM 2026-12-11 with the bot's
    # own User-Agent (bsc.publicnode.com 403s Python urllib's
    # default UA, same as 1rpc.io; the bot's MintBot/<version> UA is
    # accepted): publicnode answered eth_blockNumber in ~0.6s,
    # dataseed/dataseed1 in ~0.7-0.9s, all three reporting chain ID
    # 56. 1rpc.io/bnb is demoted to LAST, not first: it answered
    # every call with "You've reached the usage limit for your
    # current plan" from the build VM's IP (free quota burned), so
    # it could not be verified live; it was historically the fastest
    # BSC endpoint (~0.36s, Nov 2026 latency test), so it stays in
    # the list where the health ranking can promote it if it answers
    # from the host, and it costs nothing if it stays limited there.
    # publicnode also rate-limited under repeated calls during
    # verification -- the usual free-tier behaviour the health
    # ranking + fallbacks already handle. dataseed and dataseed1 are
    # both BNB Chain's official endpoints (same provider, two
    # hostnames -- the Base entry above warns about that pattern;
    # kept because the official endpoints are the reliable fallback
    # and publicnode + 1rpc are independent providers either side).
    # Gas: BSC's baseFeePerGas is 0 (verified in block headers and
    # eth_feeHistory 2026-12-11) and eth_gasPrice read 0.05 gwei, so
    # the existing fee math needs no BSC branch: attempt 0 builds
    # tip 0.1 gwei / cap 0.15 gwei (the tip + 0.05 floor), an
    # effective 0.1 gwei -- twice the network gas price, which is
    # the ordering lever on a gas-price-ordered chain, and still
    # ~0.00002 BNB for a 200k-gas mint. No priority_fee_gwei
    # override: the default tip already outbids the network price,
    # and per-attempt bumps (+0.1 gwei) still apply on retries.
    # cheap_revert_ok deliberately NOT set, same as every chain
    # added since v2.32.0 -- whether a chain's revert is cheap
    # enough to skip the sim is the owner's call.
    "bsc": {
        "name": "BNB Chain",
        "chain_id": 56,
        "rpcs": [
            "https://bsc.publicnode.com",
            "https://bsc-dataseed.bnbchain.org",
            "https://bsc-dataseed1.bnbchain.org",
            "https://1rpc.io/bnb",
        ],
        "symbol": "BNB",
        "explorer": "https://bscscan.com",
        # Measured live 2026-12-11: 346 blocks in 156s = 0.451s per
        # block (eth_getBlockByNumber timestamps), not a guess.
        "block_time_secs": 0.45,
    },
    # --- add more chains here later, same shape. ---
}

# (v2.25.0) Per-chain OpenSea Seaport listing constants, for the
# auto-sell feature (/mint's optional sell_target, listing a minted
# NFT on OpenSea after a successful free mint).
#
# Verified against primary sources on 2026-12-04, not guessed:
# - Seaport 1.6's address and the ConduitController's address are
#   confirmed identical on EVERY chain they are deployed to, listed
#   by chain ID in Seaport's own repo (docs/Deployments.md,
#   ProjectOpenSea/seaport) -- a table checked onchain Nov 9-10,
#   2026 via cast codesize/chain-id against public RPCs, and it
#   lists all six of this bot's chains by their exact chain_id
#   (Robinhood 4663, Base 8453, Arbitrum 42161, Ethereum 1,
#   Ink 57073, HyperEVM 999).
# - The CONDUIT address -- the one address a minting wallet's
#   setApprovalForAll call actually has to target -- is NOT the
#   same on every chain. Confirmed from OpenSea's own currently
#   maintained SDK source (ProjectOpenSea/opensea-js,
#   src/utils/chain.ts's getDefaultConduit, cross-checked against
#   two independent mirrors of the same file, byte-identical):
#   Robinhood and HyperEVM use a SECOND, different OpenSea conduit
#   (OPENSEA_CONDUIT_ADDRESS_2 in that file) than Base, Arbitrum,
#   Ethereum and Ink (the original OPENSEA_CONDUIT_ADDRESS). Treating
#   these as interchangeable would have approved the wrong spender
#   on two of our six chains -- this is exactly why every value
#   below is sourced, not assumed uniform.
# - None of this bot's six chains use OpenSea's separate "alternate
#   protocol" deployment (that set is Gunzilla/Somnia/MegaETH only,
#   usesAlternateProtocol in the same file) -- so Seaport's own
#   address is uniform here, only the conduit differs.
# - opensea_api_chain: the exact ChainIdentifier slug OpenSea's REST
#   API (and opensea.io URLs) use for each chain -- confirmed live
#   via real opensea.io token/collection URLs for Robinhood ("robinhood"),
#   Ink ("ink") and HyperEVM ("hyperevm") specifically, since those
#   three are newer and NOT safe to assume follow the chain's own
#   common name.
SEAPORT_1_6_ADDRESS = "0x0000000000000068F116a894984e2DB1123eB395"
SEAPORT_CONDUIT_CONTROLLER_ADDRESS = "0x00000000F9490004C11Cef243f5400493c00Ad63"
# Same on all six of our chains (none of them use OpenSea's separate
# signed-zone-v2 "alternate protocol" set).
OPENSEA_SIGNED_ZONE_V2 = "0x000056f7000000ece9003ca63978907a00ffd100"
OPENSEA_FEE_RECIPIENT = "0x0000a26b00c1f0df003000390027140000faa719"

# (v2.34.1, SPEC-v2.34.1-reliability-fix.txt section 3) avalanche, blast
# and polygon were investigated for addition here -- they have no
# OpenSea fallback for copy detection today and fail every poll cycle
# when their RPC rejects a query. Malfoid confirmed OpenSea API v2
# supports all three (polygon as "matic"), so a fallback is possible in
# principle, but their Seaport CONDUIT addresses could not be
# confidently verified against an authoritative source in this
# sandbox (no reachable copy of OpenSea's own opensea-js chain.ts, no
# live RPC check against a deployed conduit). Per the correctness-
# over-completeness rule this spec is explicit about, NO entry was
# added for any of the three on a guessed/assumed conduit address --
# see DELIVERY.md for exactly what was and was not checked. Do not add
# avalanche/blast/polygon here without independently verifying their
# conduit address first, the same way every entry below already is.
OPENSEA_LISTING_CHAINS = {
    "ethereum": {
        "opensea_api_chain": "ethereum",
        "conduit_key": "0x0000007b02230091a7ed01230072f7006a004d60a8d4e71d599b8104250f0000",
        "conduit_address": "0x1e0049783f008a0085193e00003d00cd54003c71",
    },
    "base": {
        "opensea_api_chain": "base",
        "conduit_key": "0x0000007b02230091a7ed01230072f7006a004d60a8d4e71d599b8104250f0000",
        "conduit_address": "0x1e0049783f008a0085193e00003d00cd54003c71",
    },
    "arbitrum": {
        "opensea_api_chain": "arbitrum",
        "conduit_key": "0x0000007b02230091a7ed01230072f7006a004d60a8d4e71d599b8104250f0000",
        "conduit_address": "0x1e0049783f008a0085193e00003d00cd54003c71",
    },
    "ink": {
        "opensea_api_chain": "ink",
        "conduit_key": "0x0000007b02230091a7ed01230072f7006a004d60a8d4e71d599b8104250f0000",
        "conduit_address": "0x1e0049783f008a0085193e00003d00cd54003c71",
    },
    # (v2.25.0) These two use OpenSea's SECOND conduit -- see the
    # block comment above. Do not "simplify" these to match the
    # four above; that would approve the wrong address.
    "robinhood": {
        "opensea_api_chain": "robinhood",
        "conduit_key": "0x61159fefdfada89302ed55f8b9e89e2d67d8258712b3a3f89aa88525877f1d5e",
        "conduit_address": "0x963f00d3ff000064ffcba824b800c0000000c300",
    },
    "hyperevm": {
        "opensea_api_chain": "hyperevm",
        "conduit_key": "0x61159fefdfada89302ed55f8b9e89e2d67d8258712b3a3f89aa88525877f1d5e",
        "conduit_address": "0x963f00d3ff000064ffcba824b800c0000000c300",
    },
}

# (v2.35.0) Read-only OpenSea API chain slugs -- SPLIT from
# OPENSEA_LISTING_CHAINS above on purpose. The listing dict above is
# for Seaport auto-sell: every entry there carries a VERIFIED
# conduit_key + conduit_address, and the v2.34.1 rule still holds
# (never add a conduit address without verification). The read-only
# uses -- copy fallback polling, /leaders, /pnl sales, floor-watch
# reads -- need no conduit at all, only the API's chain slug, so
# they use this map instead. Slugs verified Dec 2026 against
# OpenSea's own opensea-sdk Chain enum (ProjectOpenSea/opensea-sdk
# src/types.ts) and the API reference: polygon is "matic", optimism
# "optimism", avalanche "avalanche", blast "blast", zora "zora".
# arc (5042) and elysium (99901) have NO OpenSea slug -- they are
# not on OpenSea -- so they stay absent here; those chains simply
# have no OpenSea fallback, same as before this release. Do NOT add
# entries from this map into OPENSEA_LISTING_CHAINS: that dict is
# the conduit-gated one, and a read slug is not a verified conduit.
OPENSEA_API_CHAINS = {
    "ethereum": {"opensea_api_chain": "ethereum"},
    "base": {"opensea_api_chain": "base"},
    "arbitrum": {"opensea_api_chain": "arbitrum"},
    "ink": {"opensea_api_chain": "ink"},
    "robinhood": {"opensea_api_chain": "robinhood"},
    "hyperevm": {"opensea_api_chain": "hyperevm"},
    "optimism": {"opensea_api_chain": "optimism"},
    "polygon": {"opensea_api_chain": "matic"},
    "blast": {"opensea_api_chain": "blast"},
    "zora": {"opensea_api_chain": "zora"},
    "avalanche": {"opensea_api_chain": "avalanche"},
    # (v2.36.0) BNB Chain: OpenSea launched BNB Chain support
    # 2026-12-11; the API's chain identifier is "bsc" (confirmed
    # 2026-12-11 against OpenSea REST v2 chain enum references --
    # contracts[0].chain values include "bsc" for BNB Chain, same
    # style as polygon's "matic" above). Read-only slug only: BSC
    # is deliberately NOT in OPENSEA_LISTING_CHAINS, its Seaport
    # conduit address has not been verified, so auto-sell stays
    # unsupported on BSC until it is.
    "bsc": {"opensea_api_chain": "bsc"},
}

# Default mint function selector: mint(uint256) -> 0xa0712d68.
# Most of the free mints the owner chases use this shape. If a mint uses a
# different function, pass --selector 0x........ to /mint.
DEFAULT_MINT_SELECTOR = "0xa0712d68"

# Solana is NOT here on purpose: it is not an EVM chain, so web3.py
# cannot sign for it at all. A Solana minter would be a separate bot
# (different wallet format, different mint programs). The six chains
# above all speak the same EVM language, so one bot covers them.
