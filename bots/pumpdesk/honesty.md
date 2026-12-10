# Desk honesty check (paper)

Rebuilt 2026-12-10T22:01:00+02:00 SAST. Outcome = what the coin did in the 60 min after the desk judged it (dumped = down 50%+ at any point; up2x = up 100%+ at any point).
A block (SKIP) is only worth something if the coin really went bad.

| Desk decision | dumped | flat | up2x | total | % up2x |
|---|---|---|---|---|---|
| KILL | 573 | 3760 | 16 | 4349 | 0% |
| SKIP | 4 | 1 | 0 | 5 | 0% |
| CLEAR | 0 | 0 | 0 | 0 | 0% |
| BOUGHT | 0 | 0 | 0 | 0 | 0% |

Memory: 24 loss records (virtual losses from watched coins + real paper losses). Per pattern: serial_dev 11, chased_pump 6, top10_concentrated 4, no_clear_pattern 2, dev_holds_big 1
Open watch list: 425 coins. Memory needs 30 records before the desk may buy anything.

Not in this free version: GMGN bundle-in-block-0 and sniper % (needs a GMGN API key), known-rugger wallet clusters (only 'same dev wallet as a recorded loss' and 'dev launched 5+ coins').
