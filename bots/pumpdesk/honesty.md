# Desk honesty check (paper)

Rebuilt 2026-12-29T01:10:16+02:00 SAST. Outcome = what the coin did in the 60 min after the desk judged it (dumped = down 50%+ at any point; up2x = up 100%+ at any point).
A block (SKIP) is only worth something if the coin really went bad.

| Desk decision | dumped | flat | up2x | total | % up2x |
|---|---|---|---|---|---|
| KILL | 3420 | 45535 | 156 | 49111 | 0% |
| SKIP | 17 | 6 | 4 | 27 | 15% |
| CLEAR | 3 | 7 | 1 | 11 | 9% |
| BOUGHT | 2 | 2 | 0 | 4 | 0% |

Memory: 218 loss records (virtual losses from watched coins + real paper losses). Per pattern: serial_dev 111, chased_pump 58, top10_concentrated 19, dev_holds_big 19, no_clear_pattern 5, thin_holders 3, sellers_in_control 3
Open watch list: 422 coins. Memory needs 30 records before the desk may buy anything.

Not in this free version: GMGN bundle-in-block-0 and sniper % (needs a GMGN API key), known-rugger wallet clusters (only 'same dev wallet as a recorded loss' and 'dev launched 5+ coins').
