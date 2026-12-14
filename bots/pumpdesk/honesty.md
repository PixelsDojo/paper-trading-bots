# Desk honesty check (paper)

Rebuilt 2026-12-14T06:47:38+02:00 SAST. Outcome = what the coin did in the 60 min after the desk judged it (dumped = down 50%+ at any point; up2x = up 100%+ at any point).
A block (SKIP) is only worth something if the coin really went bad.

| Desk decision | dumped | flat | up2x | total | % up2x |
|---|---|---|---|---|---|
| KILL | 1233 | 8973 | 37 | 10243 | 0% |
| SKIP | 5 | 2 | 0 | 7 | 0% |
| CLEAR | 1 | 2 | 0 | 3 | 0% |
| BOUGHT | 1 | 1 | 0 | 2 | 0% |

Memory: 50 loss records (virtual losses from watched coins + real paper losses). Per pattern: serial_dev 28, chased_pump 10, top10_concentrated 5, no_clear_pattern 3, dev_holds_big 2, thin_holders 1, sellers_in_control 1
Open watch list: 450 coins. Memory needs 30 records before the desk may buy anything.

Not in this free version: GMGN bundle-in-block-0 and sniper % (needs a GMGN API key), known-rugger wallet clusters (only 'same dev wallet as a recorded loss' and 'dev launched 5+ coins').
