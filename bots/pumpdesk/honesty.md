# Desk honesty check (paper)

Rebuilt 2027-01-01T20:36:24+02:00 SAST. Outcome = what the coin did in the 60 min after the desk judged it (dumped = down 50%+ at any point; up2x = up 100%+ at any point).
A block (SKIP) is only worth something if the coin really went bad.

| Desk decision | dumped | flat | up2x | total | % up2x |
|---|---|---|---|---|---|
| KILL | 4130 | 62086 | 218 | 66434 | 0% |
| SKIP | 30 | 10 | 5 | 45 | 11% |
| CLEAR | 3 | 7 | 2 | 12 | 17% |
| BOUGHT | 3 | 3 | 0 | 6 | 0% |

Memory: 314 loss records (virtual losses from watched coins + real paper losses). Per pattern: serial_dev 154, chased_pump 87, top10_concentrated 26, dev_holds_big 26, no_clear_pattern 15, thin_holders 3, sellers_in_control 3
Open watch list: 450 coins. Memory needs 30 records before the desk may buy anything.

Not in this free version: GMGN bundle-in-block-0 and sniper % (needs a GMGN API key), known-rugger wallet clusters (only 'same dev wallet as a recorded loss' and 'dev launched 5+ coins').
