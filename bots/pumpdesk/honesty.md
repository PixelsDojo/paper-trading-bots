# Desk honesty check (paper)

Rebuilt 2026-12-24T13:49:57+02:00 SAST. Outcome = what the coin did in the 60 min after the desk judged it (dumped = down 50%+ at any point; up2x = up 100%+ at any point).
A block (SKIP) is only worth something if the coin really went bad.

| Desk decision | dumped | flat | up2x | total | % up2x |
|---|---|---|---|---|---|
| KILL | 3064 | 25451 | 103 | 28618 | 0% |
| SKIP | 6 | 5 | 1 | 12 | 8% |
| CLEAR | 2 | 6 | 0 | 8 | 0% |
| BOUGHT | 2 | 2 | 0 | 4 | 0% |

Memory: 137 loss records (virtual losses from watched coins + real paper losses). Per pattern: serial_dev 78, chased_pump 33, top10_concentrated 14, dev_holds_big 7, no_clear_pattern 3, thin_holders 1, sellers_in_control 1
Open watch list: 445 coins. Memory needs 30 records before the desk may buy anything.

Not in this free version: GMGN bundle-in-block-0 and sniper % (needs a GMGN API key), known-rugger wallet clusters (only 'same dev wallet as a recorded loss' and 'dev launched 5+ coins').
