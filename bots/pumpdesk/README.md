# Desk (bot 5): pump.fun launches + a memory of losses (PAPER ONLY)
Our free, no-key version of the desk in @0xGull's X article "How to Connect Grok Bot to All Your Trading Platforms"
(seats SCOUT -> FILTER -> MEMORY -> EXECUTOR, with RISK and LOGGER watching). Nothing here touches money, keys or a wallet.

| Seat | What it does here |
|---|---|
| SCOUT | new pump.fun launches from Jupiter `tokens/v2/recent` (the article uses GMGN; GMGN needs an API key, so not used) |
| FILTER | one fail = dead: mint/freeze authority on, dev holds >20%, top holders >=40%, dev launched 5+ coins, already +140% in the first hour, <30 holders, <$3k liquidity |
| MEMORY | `memory.json` loss records. Match 0-100 vs every record. >=80 SKIP, 60-79 WATCH (recheck 10 min, second watch = SKIP), <60 CLEAR. Same dev wallet as a recorded loss = 100. Memory only ever says no; it never changes size. Under 30 records = SKIP ("no memory is not a yes") |
| EXECUTOR | $1 per trade, stop -6% set before entry, real Jupiter quotes both ways (cost <=5%, impact <=3%) |
| RISK | trail 5% below peak after +12%, never average down, no re-entry in a coin for 30 min after a stop, desk pauses 30 min after 3 losses in a row, daily halt at -$1.50, KILL file, max 3 open, max hold 90 min |
| LOGGER | `skips.csv` (every skip/watch/buy/sell + reason), `kills.csv` (kill counts per pass) |
| HEAD | writes a memory record after every real losing trade; also writes a "virtual loss" record for every watched coin that passed FILTER and then dumped 50%+ within 60 min. Missing field = null |
| Honesty check | `honesty.md` (rebuilt each pass, read it on Sundays): for every skip, did the coin dump / go flat / go up 2x+ in the next 60 min |

Files: `state.json` `trades.csv` `equity.csv` (leaderboard feed), `watch.json`, `memory.json`, `skips.csv`, `kills.csv`, `honesty.md`.
Each pass polls for ~4.5 min (every 30 s), the ticker starts one every 10 min. Thresholds are the article author's idea tuned to a free data feed, NOT proven numbers: judge them by `honesty.md`.
LIVE is a disabled stub (refuses to run). Going live = Lizzy's okay + funded wallet + secret + real swap code.
