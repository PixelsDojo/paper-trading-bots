# Degen (bot 4, Solana meme coins) - PAPER ONLY
$11 paper start. Max $1 per trade, max 3 open positions, halt for the day at -$1.50, KILL file blocks entries.
Universe filters, momentum rules, cost model and exits: see the docstring at the top of `degen_bot.py`.
Runs every 15 min via `.github/workflows/degen.yml`. Equity = cash + open positions at the executable Jupiter sell quote (stored in `state.json`).

## Going live later (only with Lizzy's okay)
1. Fund the wallet with SOL (fees) and USDC.  2. Add repo secret `SOLANA_PRIVATE_KEY` (only exposed to the job when LIVE=true).
3. Set `LIVE: "true"` in the workflow and implement `live_swap()` (Jupiter /swap + sign). Today it is a disabled stub and the bot refuses to run with LIVE=true.
Meme coins can rug or freeze; keep trade size tiny and never raise limits without Lizzy's say-so.
