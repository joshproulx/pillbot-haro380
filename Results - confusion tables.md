# Results: which pill ended up where (confusion tables)

One table per scored round. Rows are the true kind of pill (counted by eye by the operator). Columns are where each pill ended up. A perfect round has numbers only on the diagonal (bold) and zeros everywhere else.

The same numbers are kept in `runs/by_eye_counts.csv` for making charts.

## Round 1 (10 December 2026)

Board of 16 pills, 4 of each kind. Worked in five batches as the rules were improved (n1-rules, n1b, n1c, n1d-retries, n1e-cnn-retries; see Bench log day 3, sections 38 to 41). Naming by the size-and-colour rules. Counted from the photo `runs/2026-12-10/bench_photo_before_r2.jpg`.

| True kind | Softgel compartment | Red compartment | Tan compartment | Round compartment | Left on board | Knocked off board | Total |
|---|---|---|---|---|---|---|---|
| softgel | **2** | 0 | 0 | 0 | 0 | 2 | 4 |
| red | 0 | **4** | 0 | 0 | 0 | 0 | 4 |
| tan | 0 | 0 | **4** | 0 | 0 | 0 | 4 |
| round | 0 | 0 | 0 | **3** | 1 | 0 | 4 |
| Total | 2 | 4 | 4 | 3 | 1 | 2 | 16 |

- Delivered: 13 of 16 (81%).
- In the correct compartment, of those delivered: 13 of 13 (100%). No pill went into a wrong compartment.
- Not delivered: 1 round tablet lay nearer the arm's base than the arm can reach; 2 softgels were knocked off the board (found on the tower side, partly under the tower) during missed grips.
- The by-eye count agrees with the program's own record of what it delivered (4 red, 4 tan, 3 round, 2 softgel).
- The fifth compartment (nearest the arm's base) was not used: only four kinds of pill.

## Round 2 (10 December 2026)

Fresh board of 16 pills, 4 of each kind, one batch (r2-cnn). Naming by the learned namer; each pill retried up to 5 closes; nudging on. Took 14.5 minutes. Counted from the photos `runs/2026-12-10/bench_photo_after_r2_trays.jpg` and `runs/2026-12-10/bench_photo_after_r2_softgels.jpg`. (The compartments are handed out in the order kinds are first delivered, so they differ from round 1.)

| True kind | Softgel compartment | Red compartment | Tan compartment | Round compartment | Left on board | Knocked off board | Total |
|---|---|---|---|---|---|---|---|
| softgel | **1** | 0 | 0 | 0 | 1 | 2 | 4 |
| red | 0 | **4** | 0 | 0 | 0 | 0 | 4 |
| tan | 0 | 0 | **4** | 0 | 0 | 0 | 4 |
| round | 0 | 0 | 0 | **4** | 0 | 0 | 4 |
| Total | 1 | 4 | 4 | 4 | 1 | 2 | 16 |

- Delivered: 13 of 16 (81%).
- In the correct compartment, of those delivered: 13 of 13 (100%). No pill went into a wrong compartment.
- Reds, tans and rounds: 12 of 12 delivered.
- Softgels: 1 of 4 delivered in 11 closes. One is still on the board, pushed nearer the base than the arm can reach by its own five missed grips. One went off the plate on the tower side; one fell into the gap between the plate and the tray.
- The by-eye count agrees with the program's own record (4 red, 4 tan, 4 round, 1 softgel).

## Round 3 (10 December 2026)

Fresh board of 16 pills, 4 of each kind, one batch (r3-cnn-softgel-grips). As round 2 (learned namer, up to 5 closes per pill, nudging on) except that softgels were gripped in trial styles (quick lift, 3 mm deeper, lengthwise). Took 13.5 minutes. Counted from the photo `runs/2026-12-10/bench_photo_after_r3.jpg`.

| True kind | Softgel compartment | Red compartment | Tan compartment | Round compartment | Left on board | Knocked off board | Total |
|---|---|---|---|---|---|---|---|
| softgel | **0** | 0 | 0 | 0 | 1 | 3 | 4 |
| red | 0 | **4** | 0 | 0 | 0 | 0 | 4 |
| tan | 0 | 0 | **4** | 0 | 0 | 0 | 4 |
| round | 0 | 0 | 0 | **4** | 0 | 0 | 4 |
| Total | 0 | 4 | 4 | 4 | 1 | 3 | 16 |

- Delivered: 12 of 16 (75%).
- In the correct compartment, of those delivered: 12 of 12 (100%). No pill went into a wrong compartment.
- Reds, tans and rounds: 12 of 12 delivered, every one on the first close.
- Softgels: 0 of 4 in 5 closes. One is still on the board, lying on a printed dashed line (the close-up look could not separate it from the line, so it was looked at five more times without a close). Three were knocked off the plate: one onto the far edge rail, one into the gap by the tray's far corner, one onto the aluminium bed on the base side.
- The by-eye count agrees with the program's own record (4 red, 4 tan, 4 round, 0 softgel).

## All three rounds together

| True kind | Correct compartment | Wrong compartment | Left on board | Knocked off board | Total |
|---|---|---|---|---|---|
| softgel | 3 | 0 | 2 | 7 | 12 |
| red | 12 | 0 | 0 | 0 | 12 |
| tan | 12 | 0 | 0 | 0 | 12 |
| round | 11 | 0 | 1 | 0 | 12 |
| Total | 38 | 0 | 3 | 7 | 48 |
