# Chain configs for MintBot.
#
# Adding a new chain later = one entry here. Nothing else in the bot
# needs to change. Each entry needs:
#   chain_id : the number the chain uses (MetaMask shows it too)
#   rpcs     : public RPC URLs for the chain, in order. The bot tries
#              : each one until one answers (v2.10 fallbacks). Each
#              : chain has 2-3 working public RPCs. Robinhood has 2
#              : since v2.16.7: the official endpoint plus PublicNode
#              : (chain ID 4663, ~0.4-0.9s per call, same speed as
#              : the official one; its value is failover, not speed).
#              : Blockmachine's free endpoint was tried and rejected:
#              : it answered but took 13s and 152s for a chainId call.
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
#              : v2.21.3. Deliberately False (unset) for every chain
#              : below -- whether a chain's gas is cheap enough to
#              : accept that tradeoff is the operator's call, not a
#              : judgment this bot makes on its own.

CHAINS = {
    "robinhood": {
        "name": "Robinhood Chain",
        "chain_id": 4663,
        "rpcs": [
            "https://rpc.mainnet.chain.robinhood.com",
            "https://robinhood-rpc.publicnode.com",
        ],
        # (v2.17.12) Read-lag-prone RPCs: the official endpoint lags
        # ~6-10 blocks behind Alchemy, so until the probe proves it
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
        "symbol": "ETH",
        "explorer": "https://robinhoodchain.blockscout.com",
    },
    "base": {
        "name": "Base",
        "chain_id": 8453,
        "rpcs": [
            "https://mainnet.base.org",
            "https://base.publicnode.com",
            "https://base-rpc.publicnode.com",
        ],
        # Sequencer endpoint, blast-only (see Robinhood above).
        # Defined but DISABLED and unverified: it closed the
        # connection without a response when probed, and no Base
        # wallet holds gas yet, so no send test is possible until
        # a Base wallet is funded.
        "send_only_rpcs": [
            "https://mainnet-sequencer.base.org",
        ],
        "send_only_enabled": False,
        "symbol": "ETH",
        "explorer": "https://basescan.org",
        "block_time_secs": 2,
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
    },
    "ethereum": {
        "name": "Ethereum",
        "chain_id": 1,
        "rpcs": [
            "https://ethereum.publicnode.com",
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
    },
    # --- add more chains here later, same shape. Examples: ---
    # "bsc": {
    #     "name": "BNB Chain",
    #     "chain_id": 56,
    #     "rpcs": ["https://bsc-dataseed.bnbchain.org"],
    #     "symbol": "BNB",
    #     "explorer": "https://bscscan.com",
    # },
}

# Default mint function selector: mint(uint256) -> 0xa0712d68.
# Most free mints use this shape. If a mint uses a
# different function, pass --selector 0x........ to /mint.
DEFAULT_MINT_SELECTOR = "0xa0712d68"

# Solana is NOT here on purpose: it is not an EVM chain, so web3.py
# cannot sign for it at all. A Solana minter would be a separate bot
# (different wallet format, different mint programs). The six chains
# above all speak the same EVM language, so one bot covers them.
