# Bots folder (PAPER ONLY)
One folder per bot. Each folder needs `bot.json`:
  {"name","title","start_equity","state","trades","equity"}  (paths relative to the bot folder; equity may be null)
- state  : JSON with `cash` and `positions` {SYMBOL: {qty, entry, ...}}  (same format as paper_state.json)
- trades : CSV with columns time_sast,action,symbol,qty,price,fee_usd,pnl_usd,cash_after,reason
           actions BUY / SELL / SELL_HALF; pnl_usd on SELL rows is net of fees
- equity : optional CSV time_sast,equity,... (used for max drawdown; otherwise leaderboard.csv history is used)
Add a bot = make a folder + bot.json, then run:  python3 /workspace/trading-bot/leaderboard.py
`bots/trend` is just a manifest pointing at bot 1's original files (untouched).
- `bots/pumpdesk` (bot 5): pump.fun launches with a memory of losses, paper only. See bots/pumpdesk/README.md.
