# Desk honesty check (paper)

Rebuilt 2026-12-26T04:54:42+02:00 SAST. Outcome = what the coin did in the 60 min after the desk judged it (dumped = down 50%+ at any point; up2x = up 100%+ at any point).
A block (SKIP) is only worth something if the coin really went bad.

| Desk decision | dumped | flat | up2x | total | % up2x |
|---|---|---|---|---|---|
| KILL | 3179 | 32740 | 122 | 36041 | 0% |
| SKIP | 10 | 5 | 3 | 18 | 17% |
| CLEAR | 2 | 7 | 1 | 10 | 10% |
| BOUGHT | 2 | 2 | 0 | 4 | 0% |

Memory: 167 loss records (virtual losses from watched coins + real paper losses). Per pattern: serial_dev 90, chased_pump 46, top10_concentrated 14, dev_holds_big 10, no_clear_pattern 4, thin_holders 2, sellers_in_control 1
Open watch list: 449 coins. Memory needs 30 records before the desk may buy anything.

Not in this free version: GMGN bundle-in-block-0 and sniper % (needs a GMGN API key), known-rugger wallet clusters (only 'same dev wallet as a recorded loss' and 'dev launched 5+ coins').
