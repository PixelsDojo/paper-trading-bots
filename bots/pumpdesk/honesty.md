# Desk honesty check (paper)

Rebuilt 2026-12-30T21:50:12+02:00 SAST. Outcome = what the coin did in the 60 min after the desk judged it (dumped = down 50%+ at any point; up2x = up 100%+ at any point).
A block (SKIP) is only worth something if the coin really went bad.

| Desk decision | dumped | flat | up2x | total | % up2x |
|---|---|---|---|---|---|
| KILL | 3696 | 53718 | 187 | 57601 | 0% |
| SKIP | 24 | 7 | 5 | 36 | 14% |
| CLEAR | 3 | 7 | 2 | 12 | 17% |
| BOUGHT | 3 | 2 | 0 | 5 | 0% |

Memory: 268 loss records (virtual losses from watched coins + real paper losses). Per pattern: serial_dev 135, chased_pump 71, dev_holds_big 24, top10_concentrated 21, no_clear_pattern 11, thin_holders 3, sellers_in_control 3
Open watch list: 429 coins. Memory needs 30 records before the desk may buy anything.

Not in this free version: GMGN bundle-in-block-0 and sniper % (needs a GMGN API key), known-rugger wallet clusters (only 'same dev wallet as a recorded loss' and 'dev launched 5+ coins').
