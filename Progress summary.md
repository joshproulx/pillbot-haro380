# Haro380 pill sorter: progress summary

**Last updated:** 10 December 2026, after round 4 (round 4's by-eye count still to come; its figures are the program's record). This is the one file to read first; it points to everything else. It is kept up to date after each scored round.

## 1. Where to find things

| What | File |
|---|---|
| **Results tables for the report (confusion tables, by round and combined)** | `Results - confusion tables.md` |
| Same numbers as data, one line per kind per round | `runs/by_eye_counts.csv` |
| One line per batch: times, closes, delivered, left, by kind, plus the setup description | `runs/batches.csv` |
| One line per pick attempt (pill number, try number, grip reading, times per step) | `runs/pills.csv` |
| One line per pill per batch: how many tries it took | `runs/pill_tries.csv` |
| Clock time of every arm movement | `runs/moves.csv` |
| Position checks on the printed cross (detects a slipped zero) | `runs/position_checks.csv` |
| Nudges (pushing crowded pills apart) | `runs/nudges.csv` |
| Top camera compared with hand camera, per survey | `runs/tower_checks.csv` |
| Pictures of every step of every attempt | `runs/2026-12-10/sort/` |
| The exact program and settings each batch ran with | `runs/2026-12-10/sort/<batch>_as_run/` |
| Bench photos by the operator (used for the by-eye counts) | `runs/2026-12-10/bench_photo_*.jpg` |
| Full step-by-step diary, with every measurement and mistake | `Bench log.md` (days 1 and 2), `Bench log day 3.md` (10 December, sections 34 to 42 are the latest) |
| How the bench is set up and how to run it | `README.md` |

Batches whose setup text starts with "VOID" in `runs/batches.csv` (b14, b15, b16) must be left out of all tables: the arm's zero had slipped (b14, b15) or a cat moved the pills and camera (b16).

## 2. The setup in one paragraph

A WLKATA Haro380 arm picks pills off a white board and drops them into a black tray with five compartments. A small camera on the arm's hand finds and names the pills; a second camera on a tower looks down on the board. Four kinds of pill, four of each (16 per board): long tan tablets, red oblong tablets, round pale tablets and yellow softgels. The program is `wsort.py`, run from the Mac; the arm is driven through a small server on a Jetson Nano. Compartments are handed out in the order kinds are first delivered, so they differ between rounds.

## 3. Scored results so far

Scoring is by the operator's by-eye count of the tray after each round (from his photos), compared with the program's own record.

| Round | Naming | Delivered | In the right compartment | Wrong compartment | Left on board | Knocked off board | Time |
|---|---|---|---|---|---|---|---|
| 1 | size-and-colour rules | 13 of 16 | 13 of 13 | 0 | 1 round (out of reach) | 2 softgels | five batches, rules changed in between |
| 2 | learned namer | 13 of 16 | 13 of 13 | 0 | 1 softgel (pushed out of reach) | 2 softgels | 14.5 min, one batch |
| 3 | learned namer; softgel grip styles taken in turn | 12 of 16 | 12 of 12 | 0 | 1 softgel (on a printed line) | 3 softgels | 13.5 min, one batch |
| 4 | learned namer; softgel direction measured on the board, three pick heights | 11 of 16 (program's record) | by-eye count pending | pending | 1 red (board edge), 1 softgel | 3 softgels not seen again (pending) | 12 min, one batch |

By kind, all three rounds together (48 pills): red 12 of 12, tan 12 of 12, round 11 of 12, softgel 3 of 12; 38 delivered, all 38 in the right compartment, none in a wrong one. In all three rounds the by-eye count agreed exactly with the program's record.

Round 3: all 12 tablets delivered on the first close; softgels 0 of 4 in 5 closes (quick lift 0 of 3, 3 mm deeper 0 of 1, lengthwise 0 of 1). Details in `Bench log day 3.md` section 43.

Round 4: tan 4 of 4, round 4 of 4 (one needed three closes), red 3 of 4 (one at the board edge refused), softgel 0 of 4 in 5 closes (usual height 0 of 2, 1.5 mm higher 0 of 2, 0.5 mm lower 0 of 1, all with the corrected direction). Details in `Bench log day 3.md` section 45.

Round 2 attempts per delivered pill: tan 1.0, red 1.25, round 1.25, softgel 11 closes for 1 delivery.

Caution for the report: round 1 was worked in five batches while the rules were still being changed, so its time is not comparable with round 2. Round 2 is the first clean single-batch round.

## 4. What was built and learned on 10 December (day 3)

1. **Turned-hand geometry measured.** The jaws are not on the hand's turning centre (4.3 mm and 3.4 mm off). Measured by hovering over the printed cross at several hand angles (`turncal.py`); before this, turned-hand picks were up to 13 to 15 mm off.
2. **Arm zero slipped 28 mm (my rule was wrong).** A safety rule had the hand camera on the wrong side of the hand; a pick near the tower pole swung the camera into it. Rule corrected, arm re-homed, batches b14 and b15 void. The position check now stops the batch if the printed cross is more than 6 mm from where it should be (before, a failed check was silently passed).
3. **Cat.** Moved pills and the hand camera mid-batch (b16 void). The camera was re-aimed by hand and re-measured in software (`camcal.py`: a 35-stop grid, fit good to 1.4 mm).
4. **Pills near the base and edges.** The operator doubted that four near pills were unreachable; the near limit was relaxed from 175 to 172.5 mm and long tablets may be gripped up to 6 mm off their middle. Three of the four were then delivered; the fourth truly was inside the arm's reach limit.
5. **Nudge.** When two pills are too close for the fingers, the closed gripper pushes one 16 mm away (about 15 s), instead of leaving both.
6. **Retries.** Each pill is numbered and followed from look to look; up to 5 closes per pill, and the number of tries is recorded.
7. **Learned namer on the arm** (`--namer cnn`, trained in the other session, files in `ml/`). In round 2 it named all 16 pills including every softgel. The rules had been missing softgels and once called a tan a round.
8. **Printed lines.** The size-and-colour rules flag the board's printed lines, the cross and board edges as "unknown" things (7 to 9 per survey). The learned namer calls every one of them "no pill" at full confidence. Example for the report: batch n1e, nine out of nine.
9. **Top camera.** With the arm parked toward the tray the tower camera sees the whole board in 4 to 7 s, against about 31 s for the hand camera's ten-stop survey. For now it only runs alongside ("shadow") and its agreement is recorded. Round 2: 1 to 3 mm agreement on later looks, but on the first full-board look it paired only 10 of 16 pills, so it does not replace the hand camera yet.
10. **Record keeping.** Every batch saves its exact program and settings; a one-line setup description goes in `runs/batches.csv`.

## 5. Challenges still open

- **Softgels are the one failing kind (3 of 8).** The gripper's flat pads squeeze the smooth oval capsule out sideways. A miss often flicks it: 4 of 8 ended up off the board, and one was pushed inside the arm's near limit by five misses in a row. Retrying alone does not fix it. Round 3 tried a quicker lift, a deeper seat and a lengthwise grip: none held. Over all rounds about 3 softgels delivered in 30 closes. The evidence points to the gripper's flat hard pads, not the program; the likely fix is physical (soft or grooved pad covers).
- **Softgel conclusion after round 4:** aim, depth, direction, lift timing, lengthwise grip and pick height have each been varied over about 35 closes; 3 delivered. None of them fixes it. What remains is the gripper: flat hard pads and one closing force on a smooth oval. Suggested next step is physical (soft or grooved pad covers), then repeat a round.
- **Empty-hand grip reading has drifted** (about -0.5 to -0.9 mm during 10 December), which caused two empty trips to the tray in round 4 (not counted as deliveries). Needs a wider margin.
- **A pill lying on a printed line** cannot be separated from the line in the close-up look (round 3's last softgel: five looks, no close).
- **Softgel review before round 4 (all 48 softgel closes on record, 5 held).** The hand camera looks at a slant, which stretches every pill sideways in its picture (a round tablet reads about 1.17 wide to 1 tall). For a short oval like a softgel that gives the wrong lying direction, so the pads often closed corner to corner. Where the turn used was more than 20 degrees off the direction re-measured on the board: 0 held of 8. The 3 held since the hand geometry was measured were all within 18 degrees. Not the whole story (about 7 well-lined-up closes also missed). Round 4 measures softgel direction and middle on the board, from the capsule's own colour without its shadow, and compares three pick heights (usual, 1.5 mm higher, 0.5 mm lower). Days 1 and 2 (old program, top camera, hand straight down at Z95) held 3 softgels in a handful of tries: too few to call a rate, but the pick height was the same as now.
- **The arm cannot reach the strip of board nearest its base** (closer than about 172 mm), so a pill that lands there stays.
- **Top camera** not yet trusted to replace re-surveys (see point 9).
- **No camera count of the tray yet**; the scoring relies on the by-eye count.
- **Comparisons still to run for the "with and without" tables:** rules namer on a clean single-batch round (to pair with round 2), nudge off, tower lamp on and off, number of pictures taken before a grab.

## 6. Ideas the report should mention (from the operator)

- Confusion-table view of which kind went to which compartment (done, see results file).
- Printed lines flagged as possible pills by the rules but correctly called "no pill" by the learned namer.
- Attempts needed per pill, by kind.
- Using the top camera with the arm parked aside to re-check the board quickly.
