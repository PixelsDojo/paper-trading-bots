# Phantom (bot 3, Solana) - PAPER ONLY
SOL/USDC only. $11 paper start (about $4 Phantom + $7 MetaMask). Max $1 per trade, 1 position, halt for the day at -$1.50, KILL file blocks entries.
Strategy and cost model: see the docstring at the top of `phantom_bot.py` (15m trend breakout; fills from real Jupiter quotes + network/priority fees).
Runs every 15 min via `.github/workflows/phantom.yml`. Equity is marked at the executable sell quote and stored in `state.json` (`equity`).

## Going live later (only with Lizzy's okay)
1. Fund the wallet with SOL (for fees) and USDC.
2. Add repo secret `SOLANA_PRIVATE_KEY` (the workflow only exposes it when LIVE=true).
3. Set `LIVE: "true"` in the workflow env and implement `live_swap()` (Jupiter /swap + sign). Today it is a disabled stub and the bot refuses to run with LIVE=true.
