# Desk honesty check (paper)

Rebuilt 2027-01-02T23:28:17+02:00 SAST. Outcome = what the coin did in the 60 min after the desk judged it (dumped = down 50%+ at any point; up2x = up 100%+ at any point).
A block (SKIP) is only worth something if the coin really went bad.

| Desk decision | dumped | flat | up2x | total | % up2x |
|---|---|---|---|---|---|
| KILL | 4246 | 66966 | 256 | 71468 | 0% |
| SKIP | 35 | 11 | 6 | 52 | 12% |
| CLEAR | 3 | 7 | 2 | 12 | 17% |
| BOUGHT | 3 | 3 | 0 | 6 | 0% |

Memory: 340 loss records (virtual losses from watched coins + real paper losses). Per pattern: serial_dev 169, chased_pump 93, top10_concentrated 27, dev_holds_big 27, no_clear_pattern 17, thin_holders 4, sellers_in_control 3
Open watch list: 448 coins. Memory needs 30 records before the desk may buy anything.

Not in this free version: GMGN bundle-in-block-0 and sniper % (needs a GMGN API key), known-rugger wallet clusters (only 'same dev wallet as a recorded loss' and 'dev launched 5+ coins').
