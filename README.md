# paper-trading-bots

**A practice-money experiment. No real money. No API keys. Paper trading only.**

Two rule-based bots trade *pretend* money on Bitrue spot **public** market data and race each other. Nothing here can place a real order: there is no trading code, no login and no secret in this repo.

| Bot | Strategy | Runs |
|---|---|---|
| **Tortoise** (`bots/trend`) | Trend following: 1H EMA20 vs EMA50 on ETH, SOL, XRP, $1 trades | every 30 min (`.github/workflows/tortoise.yml`) |
| **Hare** (`bots/scalper`) | Breakout momentum scalper on ~25 liquid USDT pairs, $2 trades, TP +0.8% / SL -0.5% / 20 min time stop | every 5 min (`.github/workflows/hare.yml`) |

Both started with $39.52 of practice money on 8 Dec 2026. Live results: [`leaderboard.md`](leaderboard.md) (history in `leaderboard.csv`).

## How it runs
Each workflow is a **single pass**: check out the repo, load the bot's state files, run once, commit the updated state/CSV files back (as `paper-bot`), then regenerate the leaderboard. `concurrency` groups stop two passes of the same bot overlapping, and trade logging is idempotent (an identical trade row is never written twice).

## Hare on 5-minute passes (changed from the 40-second box loop)
GitHub cron's minimum is 5 minutes (and runs are often delayed), so Hare no longer watches the market continuously:
- **Entries:** each pass looks at the last **5 closed 1m candles** (not just the latest) for a breakout and enters at the *current* ask if price hasn't run more than 0.3% past the signal close, spread is OK and risk limits allow.
- **Exits:** each pass **replays the closed 1m candles since entry** to see if take-profit, stop or the +0.5% lock-stop was touched in between. Order inside a candle is pessimistic (stop, then lock-stop, then take-profit). Take-profit fills at the +0.8% level; stops fill at the level minus 0.05% extra slippage. The 20-minute time stop and live-bid checks still apply each pass.
- Universe, fees (0.098% per side, XRP 0.196%), position limits, daily loss halt are unchanged. Expect somewhat different (probably worse) results than the continuous version, because fills are less precise and entries are later.

## Notes
- Public repo = unlimited free Actions minutes.
- GitHub disables scheduled workflows after 60 days with no repository activity. The bots commit every pass, which counts as activity, so this should not trigger. If a bot is ever disabled, re-enable it in the Actions tab.
- Kill switch: add a file called `KILL` inside a bot's folder to block new entries.
- Originally ran on a sandbox box (Tortoise from 8 Dec 08:02 SAST, Hare from 8 Dec 16:43 SAST); state and history were carried over on 9 Dec 2026. 2 duplicate Hare SELL rows (19:57:35 on 8 Dec, caused by overlapping passes on the box) were removed.
