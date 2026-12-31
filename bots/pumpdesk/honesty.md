# Desk honesty check (paper)

Rebuilt 2026-12-31T07:28:52+02:00 SAST. Outcome = what the coin did in the 60 min after the desk judged it (dumped = down 50%+ at any point; up2x = up 100%+ at any point).
A block (SKIP) is only worth something if the coin really went bad.

| Desk decision | dumped | flat | up2x | total | % up2x |
|---|---|---|---|---|---|
| KILL | 3783 | 55466 | 195 | 59444 | 0% |
| SKIP | 26 | 8 | 5 | 39 | 13% |
| CLEAR | 3 | 7 | 2 | 12 | 17% |
| BOUGHT | 3 | 2 | 0 | 5 | 0% |

Memory: 279 loss records (virtual losses from watched coins + real paper losses). Per pattern: serial_dev 139, chased_pump 73, dev_holds_big 25, top10_concentrated 24, no_clear_pattern 12, thin_holders 3, sellers_in_control 3
Open watch list: 447 coins. Memory needs 30 records before the desk may buy anything.

Not in this free version: GMGN bundle-in-block-0 and sniper % (needs a GMGN API key), known-rugger wallet clusters (only 'same dev wallet as a recorded loss' and 'dev launched 5+ coins').
