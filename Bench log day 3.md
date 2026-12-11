# Bench log, day 3: 9 December 2026

Continues `Bench log.md`. Kept for the report and presentation. Times are Jetson clock (CET).
Everything here was observed unless marked "guess" or "untested".
Pictures and data files for today are in `runs/2026-12-09/`.

**People:** The operator is at the bench with the red stop. The operator is away and has the iPad.
**Agent:** Claude Code, running on the Mac, reaching the Jetson by ssh and the bench page over the home network.
**Rule for the day:** no arm movement without a description of what moves and an explicit "yes".

## 1. Starting state

- The arm had not moved since 7 December 21:31 (last line of `commands.log`). It stood Idle in the park pose, base joint 40 degrees, X134.7 Y113 Z202, movement locked.
- The bench program would not start: `OSError: [Errno 98] Address already in use` on port 8443.

## 2. The stale server (22:19 to 22:25)

- **Cause:** one copy of `bench_server.py` was still running from 7 December 21:30 (process 298156, started from `~/bench`). It held ports 8380 and 8443 and both cameras for two days.
- **Fix:** stopped it, started one fresh copy from `~/bench`. Both ports answered, tower and wrist cameras gave fresh frames, the server log was empty. The arm did not move.
- **Fault found in the documented start command.** `cd ~/bench && nohup python3 bench_server.py ... & echo $! > server.pid` records the process number of a wrapper shell, not of the program. `kill $(cat server.pid)` would then miss the program. Corrected the file by hand to the real process number (977960). The README still has the faulty command.
- **A stray `~/server.pid`** from a failed start at 22:04 was removed. It pointed at a process that had already exited.
- **Disk:** 1000 MB free of 26 GB (96% full). The time lapse stops itself below 1 GB, so it is off.
- `curl` is not installed on the Jetson. Web commands are sent from the Mac.

## 3. Re-homing (22:35 and 22:44)

- Tower lifted off its mount first.
- **First home, 22:35:28**, from the park pose. Status readings every 2 seconds caught the base joint at minus 84.9 degrees mid-sweep. Idle at home within about 6 seconds: X257.5 Y0 Z200, all joints 0.
- **Second home, 22:44:36**, after the wrist camera was adjusted by hand (section 4), to clear any shift from handling the pincher. The 2-second status readings did not catch the motion; they read "Home" and then Idle at the same pose. The operator saw the arm swing round and the wrist twist, so the sweep did run. **Lesson: the status readings alone cannot prove a home sweep happened when it starts and ends at home.**
- The home command runs even while movement is locked.

## 4. Wrist camera re-aim (22:38 to 22:42)

Three pictures, arm Idle at home throughout. The program's own grip check (`vision.grip_gap`) was run on each.

| Picture | What it shows | Orange stripes found | Gap read |
|---|---|---|---|
| `wrist 1 after first home - jaws not in view.jpg` | Board and pills only. No pads. | 0 | 0 |
| `wrist 2 camera tipped too far down.jpg` | Pads fill three quarters of the picture. | 2 | 0 |
| `wrist 3 final aim - pads along bottom.jpg` | Pads in a band along the bottom, board above. | 4 | 489 px (jaws open) |

- The grip check reads only rows 600 to 715 of the 720. With the first two aims it would have called every pick a miss.
- **The pads look about 1.4 times larger than in the operator's reference picture** (`views/t_grip.jpg`: stripes 92 to 119 px wide; today 125 to 156 px). The gap ranges per kind of pill in `vision.grip_matches` were set for the old aim and may be off. Untested.
- All earlier wrist-camera numbers (pixels per mm, where the jaws sit) no longer apply.

## 5. Change of plan: work without the tower (about 22:50)

Asked for by the operator. The tower stays off. The wrist camera does all the seeing.

**The task as he put it:**
1. Sweep the black tray and see which kind of pill is already in which compartment.
2. Sweep the white board in a grid and find every pill.
3. Carry each pill to the compartment that already holds its kind.
4. Remember which compartment is which, so later runs skip the tray sweep.
5. A kind with no match goes into an empty compartment, if there is one.

**Reasons it suits the bench:** no pole to hit, homing is safe at any time, and aiming from a camera on the hand does not depend on the arm's zero the way the tower map does.

**Costs:** the wrist camera has to be measured from scratch; finding pills takes several stops, not one picture; the naming rules need re-tuning for the wrist view and for a black tray floor; pills closer than 175 mm to the base are skipped at first.

**Stages, each with its check:**
1. Wrist picture scale and direction, no contact (`wristcal1.py`).
2. Board height by touch, watched by the wrist camera.
3. Where the jaws land in the wrist picture.
4. Tray sweep, saved to a file.
5. Board sweep, listing every pill.
6. One pick and delivery, then more.

## 6. The bench as seen today

- A Ring camera stands roughly where the iPad stood. The agent views it through a Chrome tab. It is good for watching moves, too coarse and too delayed for aiming.
- Ring view at about 22:55: arm at home, tower off, about 13 pills scattered on the board, black tray with five compartments on the plus-Y side, four bottles along the front edge.
- The tray is the same one, in the same place, as on 7 December (confirmed by the operator). He counts four kinds of pill and five compartments.

## 7. Arm commands today

| Time | Command | Why | Result |
|---|---|---|---|
| 22:35:28 | home (`o105=8`) | Re-home after the 7 December slip | Idle at home in about 6 s |
| 22:44:36 | home (`o105=8`) | Clear any shift from handling the wrist camera | Sweep seen by eye; Idle at home |

## 8. Things that went wrong today

- A two-day-old server held the ports and cameras.
- The documented start command writes the wrong process number.
- The first camera adjustment overshot; it took two tries.
- A long picture comparison on the Mac was started and abandoned as not needed.
- The Ring live view would not start in a second tab while the first was open.

## 9. Metrics agreed for the report (about 23:10)

Asked for by the operator. To be built into the wrist-camera sorter from the start. Three spreadsheet files (CSV) in `runs/`.

- **Per batch:** number, start and end clock time, total run time, pills on the board at the start by kind, pills delivered, left or skipped with the reason, settings in use.
- **Per pill:** kind, position on the board, pick attempts, drops in transit, compartment released into, right or wrong, time from first approach to release.
- **Per movement:** step name (sweep stop, approach, aim, lower, close, lift, grip check, carry, release, return), clock time at start and end.

**Decisions:**
- **Accuracy is judged two ways.** The arm photographs each compartment after a batch and counts by kind; the operator counts by eye. Both are recorded and compared.
- **Reset between batches is by hand as the default:** pills tipped back onto the board and scattered, at least one of each kind left in the tray. Having the arm do the reset itself is a possible later addition, because he cannot always get to the bench easily. Not built.

## 10. Wrist picture scale and direction (`wristcal1.py`, about 23:20)

Run from the Mac through the bench page. Hand straight down, jaws untouched, nothing touched the board. One red tablet tracked in the wrist picture. Pictures `wristcal1_0.jpg` to `wristcal1_6.jpg`, numbers in `wristcal1.json`.

| Hand X | Hand Y | Hand Z | Red tablet pixel (across, down) | Area px |
|---|---|---|---|---|
| 257.5 | 0 | 200 | 595.5, 237.7 | 9850 |
| 272.5 | 0 | 200 | 596.8, 338.2 | 8956 |
| 242.5 | 0 | 200 | 592.2, 127.2 | 10949 |
| 257.5 | 15 | 200 | 717.9, 238.2 | 9696 |
| 257.5 | -15 | 200 | 486.8, 236.0 | 9955 |
| 257.5 | 0 | 170 | 589.4, 403.9 | 13484 |
| 257.5 | 0 | 200 | 601.2, 237.4 | 9826 |

**Results at Z200:**
- **Along X:** 30 mm of hand travel moved the tablet 211 px down the picture: 7.03 px per mm. The top of the picture is away from the base.
- **Along Y:** 30 mm moved it 231 px across: 7.70 px per mm. The right of the picture is toward minus Y (away from the tray).
- **Squareness:** the cross terms are 4.6 px and 2.2 px over 30 mm, so the picture is square to the arm's axes within about 1 degree.
- **Height:** lowering 30 mm enlarged the tablet by 1.17 times (from the areas). That puts the camera about 206 mm from the board at Z200 (guess from one pair).
- **Repeatability:** back at the centre the tablet read 5.7 px (0.7 mm) to one side of where it started, and 0.3 px in the other direction.
- **The camera held still:** the pad stripes sit at the same columns (within 4 px) in every picture, including the one taken before the second home.

**Unexplained, to follow up:** between the picture taken before the second home and the first picture of this run, both at reported X257.5 Y0 Z200, the whole board scene moved up the picture by about 92 px and sideways by about 20 px. The pads did not move, so the camera did not. The hand therefore stood about 13 mm nearer the base and 2 to 3 mm sideways after the second home. Either handling the pincher had pushed the arm 13 mm and the second home cleared it, or homing does not repeat to better than about a centimetre. Untested. A second home followed by one picture would tell which.

| Time | Command | Why | Result |
|---|---|---|---|
| about 23:20 | 7 straight moves around home, lowest Z170 | `wristcal1.py` | All arrived; locked at home afterwards |

## 11. Does homing repeat? (third home, about 23:30)

Homed again from the home pose, tower off, then one wrist picture (`home3_wrist.jpg`). Same red tablet, untouched in between.

| Picture | Red tablet pixel (across, down) |
|---|---|
| `wristcal1_0.jpg`, after the second home | 595.5, 237.7 |
| `wristcal1_6.jpg`, end of the scale run | 601.2, 237.4 |
| `home3_wrist.jpg`, after the third home | 595.1, 241.2 |

- **Homing repeats to about 0.5 mm** (0.4 px across, 3.5 px down, at 7.0 to 7.7 px per mm). One pair only.
- So the 13 mm scene shift in section 10 came from handling the pincher while the camera was adjusted, and the second home cleared it. **Handling the pincher by hand moves the arm's zero by about a centimetre.**
- **Timing of the home sweep, read once a second:** state `Home` with all joints reported as 0 for about 5 seconds, then `Run` with the base joint coming back from minus 103 degrees, Idle at about 10 seconds. The controller reports zeros during the outward part of the sweep, which is why the 2-second readings in section 3 showed nothing.

| Time | Command | Why | Result |
|---|---|---|---|
| about 23:30 | home (`o105=8`) | Test whether homing repeats | Idle at home in about 10 s; scene within 0.5 mm |

## 12. Standing instruction (about 23:35)

The operator: keep going on best judgement unless something critical needs his answer. The agent still says what will move before each run, and stops to ask before the first contact with the board or a pill.

## 13. The wrist pixel under the hand's axis (`wristcal2.py`, `wristcal3.py`, about 23:35 to 23:45)

Method: hold the hand over one spot and turn it 20 degrees each way about its vertical axis. The camera rides on the pincher, so the scene turns around the pixel under the axis. No contact. Red tablet tracked. Data in `wristcal2.json`, `wristcal3.json`; pictures `wristcal2_*.jpg`, `wristcal3_*.jpg`.

| Hand Z | Axis pixel from +20 | Axis pixel from -20 | Used |
|---|---|---|---|
| 200 | 601, -167 | 617, -159 | 609, -163 |
| 170 | 584, -67 | 617, -56 | 600, -62 |
| 150 | 584, 72 | 555, 167 | not used: tablet cut off by the top edge |
| 125 | 552, 216 | 544, 213 | 548, 215 |
| 110 | 530, 394 | 520, 390 | 525, 392 |

- **At Z200 the spot under the jaws is not in the picture.** It lies above the top edge. The camera looks at board 23 to 100 mm nearer the base than the hand, and about 83 mm to each side. This agrees with the 7 December note that the wrist camera "looks back under the hand".
- **The spot comes into view as the hand lowers**, and reaches the pads at the bottom of the picture when the tips touch.
- **Fit, good to 1.2 px:** down = -583 + 66764 / (Z - 41.5), across = 678 - 10607 / (Z - 41.5). At Z94 (tips on the board) this gives pixel (476, 688).
- **Scale grows as the hand lowers**, as 1 / (Z - 41.5): 7.7 px per mm across at Z200, about 14.6 at Z125. The 7 December figure at Z125 was 14.8.
- **The red tablet** lies 57.6 mm base-ward of the axis at home, so near X200 Y0.

## 14. Where the jaws are (jaws closed and opened in mid-air at home, about 23:55)

Pictures `jaws_open_before.jpg`, `jaws_closed.jpg`, `jaws_open_after.jpg`.

- Open: inner pad edges at columns 345 and 828, gap 483 to 493 px. Closed: the two inner pads merge into one stripe, columns 444 to 729.
- **Jaw centre is at column 586**, open or closed.
- The hand's axis at tip height is at column 476. So **the jaws sit about 110 px, roughly 6 mm, to the minus-Y side of the turning axis**. On 7 December this was put at roughly 8 mm.
- Each pad travels 241 px. If the opening is 27 mm (a guess from 7 December), the scale at the pads is about 18 px per mm.

## 15. Photo sweep of the board and the tray (`wristsurvey1.py`, about 23:50)

Fourteen stops at Z200, no contact, 2.6 to 3.9 seconds per stop including a 1 second settle, about 45 seconds in all. Pictures `survey1_*.jpg`, contact sheets `survey1_board_sheet.jpg` and `survey1_tray_sheet.jpg`, timings in `survey1.json`.

**Board (nine stops, hand X 180, 250, 320 by Y -75, 0, 75):**
- The nine patches cover the white board from its near edge to the far dashed line and both side edges. The four black screw heads at the board's corners are in view.
- By eye, about 14 pills: red 4, long tan 4 or 5, round pale 3 or 4, softgel 3. Several sit in two patches at once, so a count needs the positions merged. Not yet done by program.
- Two pills lie near the board's near edge, inside the 175 mm inner reach.

**Tray (five stops):**
- **Looking toward the base (hand unturned) is a poor view.** The compartment walls are tall and hide most of each floor.
- **Looking across the tray from the board side (hand turned minus 90 degrees, at Y98) is a good view.** One picture shows two full compartment floors and part of a third.
- **The tray has no floor of its own.** The pills lie on the grey slotted aluminium of the platform, so the finder has to work on grey with dark slots, not on black.
- **Contents, by eye:** compartment 1 (nearest the base) empty; 2 long tan, two tablets; 3 red, one; 4 round pale, one; 5 softgel, one. This matches the assignment used on 7 December.
- **The dividers are not where the 7 December numbers put them.** In the turned picture at X247 the dividers appear near X205 and X251. The old centres (202 and 247) would put them at 224.5 and 269.5. A difference of about 20 mm, not yet explained: the old numbers were measured after several zero slips, or the tray has moved. **The compartment positions have to be measured again today.**
- Compartment 1 cannot be viewed the good way: the hand position for it is inside the inner reach.

| Time | Command | Why | Result |
|---|---|---|---|
| about 23:35 | 10 moves at home XY, turns of 20 degrees, Z200 and Z170 | `wristcal2.py` | All arrived |
| about 23:42 | 12 moves at X200 Y0, turns of 20 degrees, Z150 to Z110 | `wristcal3.py` | All arrived; lowest tips 16 mm above the board |
| about 23:50 | 14 stops at Z200 over the board and tray | `wristsurvey1.py` | All arrived |
| about 23:55 | jaws closed, opened, in mid-air at home | find the jaw centre | Done |

## 16. Correction to the times in sections 5 to 15

The "about" times in those sections were guesses and run up to 40 minutes late. The Jetson's own record (`runs/2026-12-09/commands_2026-12-09.log`, copied from `~/bench/commands.log`) gives the true start of each block:

| Jetson clock | Block |
|---|---|
| 22:35:28 | first home |
| 22:44:36 | second home |
| 23:03:54 | `wristcal1.py`, scale |
| 23:05:16 | third home, repeatability |
| 23:08:13 | `wristcal2.py`, turns at Z200 and Z170 |
| 23:09:39 | `wristcal3.py`, turns at Z150 to Z110 |
| 23:11:55 | `wristsurvey1.py`, board and tray pictures |
| 23:14:05 | jaws closed and opened in mid-air |
| 23:17:00 | pick test 1 |
| 23:19:09 | pick test 2 |
| 23:21:06 | pick test 3 |
| 23:22:38 to 23:27:10 | board height by touch, five runs |

## 17. First picks with the wrist camera alone (23:17 to 23:22)

The operator now watches from several feet away and can still reach the red stop. He asked the agent to assume hands are clear.

Method (`picktest1.py` to `picktest3.py`, run from the Mac): look from Z200, work out where the pill is, go over it at Z125, correct the aim from the wrist picture, correct again at Z110, lower to Z95, close, lift to Z150, read the grip. Timings in `pick1.json` to `pick3.json`, pictures `pick1_*.jpg` to `pick3_*.jpg`.

| Test | Pill | Hand turned | Aim corrections (mm) | Result | Look to lifted |
|---|---|---|---|---|---|
| 1 | long tan near X212 Y90, lying along X | no | 2.6 and 1.3, then 0.8 | **Held.** Misread as a miss; jaws opened at Z150 and the tablet fell into the channel between board and tray | 18.2 s |
| 2 | red near X201 Y-4, lying across the jaws | no | 3.9 and 2.9, then 0.1 | **Miss.** A pad caught one end and shoved the tablet about 25 mm | 18.5 s |
| 3 | long tan near X188 Y-113, lying at 39 degrees | yes, to -39 | 4.0; after the turn 2.3 and 2.4; then 0.3 | **Held**, set back down 4 mm from where it lay. Misread as a miss | 18.2 s |

**Mistakes, and what was changed:**
- **Test 1 dropped a held tablet from 55 mm.** The grip check measured a 98 px gap between the inner pad edges; the cut-off for "held" was 100, copied from the 7 December program without checking it against today's camera aim. The operator saw the tablet land outside the tray. Changes: the hand now always lowers to Z96 before opening, held or not.
- **Test 2 closed across the long way of a tablet.** An 18 mm tablet in a 27 mm opening leaves 4 mm each side. Change: the hand turns so the pads close across the pill's narrow width. The pill's angle is read from the wrist picture at Z125. Because the camera turns with the hand, the aiming pixel stays the same after the turn.
- **Test 3 was read as a miss although the tablet was held.** A held pill hides the inner edges of the pads. Change: read the outer orange stripes, which a held pill cannot hide (`grip_width` in `benchmac.py`).

**Grip reading from the outer stripes (rows 600 to 715):**

| Picture | Outer span px | Pads held apart by |
|---|---|---|
| Jaws closed on nothing (3 pictures) | 579 to 611 | about 0 mm |
| Holding a long tan tablet (tests 1 and 3) | 816 and 831 | 6.2 and 6.6 mm |
| Jaws open | 1107 | 14.3 mm |

Scale 35.7 px per mm of opening, from the 27 mm opening guessed on 7 December.

## 18. Board height by touch, and two false alarms (23:22 to 23:27)

Method (`zcal_wrist.py`): jaws shut, hand straight down, sweep 18 mm sideways at a long tan tablet at lower and lower heights, look from Z200 after each sweep.

**Three runs gave false "moved" readings before the method was right:**
1. **Runs 1 and 2 (start Z103, then Z113):** "moved 3.5 mm" on the first sweep each time. The tablet had not moved; the whole picture had. First guess, that closing the jaws shifts the camera, was wrong: a direct comparison showed the same pill pixels with jaws open and shut.
2. **Run 3:** same again, 2.4 mm. Cause found: **the same commanded position lands about 2.5 mm apart depending on the direction the arm arrives from.** At 281 mm from the base that is about half a degree of slack in the base joint.
3. **Run 4**, arriving from the same side each time: the scene still shifted 1.4 mm.
4. **Run 5** measured the tablet against a neighbouring pill in the same picture, which cancels any shift of the hand. Noise fell to 0.3 to 0.5 mm.

Also noticed in these pictures: the tower's empty mounting socket stands near X187 Y-168, close to where the first two runs started their sweep. The sweep was moved to the other side of the tablet.

**Run 5 result (`zcal5.json`):**

| Sweep height | Tablet moved |
|---|---|
| Z107.0 | 0.4 mm |
| Z105.5 | 0.3 mm |
| Z104.0 | 0.3 mm |
| Z102.5 | 0.4 mm |
| Z101.0 | 0.5 mm |
| Z99.5 | 11.0 mm |

- **The jaw tips reach the top of a long tan tablet between Z99.5 and Z101.** With the tablet about 7 mm thick (guess, not measured) the tips touch the board near Z93 to Z94. On 7 December, before the slips, it was Z94. **The re-home restored the height.** Z95 stays as the pick height.

**For the report:** slack in the base joint of about half a degree means a remembered position is only good to 2 to 3 mm. Aiming from the wrist camera just before going straight down is not affected, because the base joint does not turn during the descent.

## 19. Tray compartments measured again (23:29)

Three pictures from the board side, hand turned minus 90 degrees at Y98, Z200, at X160, 205 and 250 (`tray2_*.jpg`, `tray2.json`). No contact.

- A divider directly under the camera shows edge-on, as a thin dark line about 20 px wide at column 605. At each of the three stops, 45 mm apart, a divider sat exactly there. Dividers to either side show their side faces and look wide.
- **Dividers at X 70, 115, 160, 205, 250, 295** (plus or minus about 2 mm). Pitch 45 mm, as on 7 December.
- **Compartment centres: 92.5 (empty), 137.5 (long tan), 182.5 (red), 227.5 (round pale), 272.5 (softgel).**
- **The 7 December centres (67, 112, 157, 202, 247) are 25.5 mm nearer the base.** That day's log records the zero slipping by 9, 8 and 8 mm before the tray was measured: 25 mm in all. The old numbers had the slips built in. A release at the old numbers today would have come down on a divider.
- Floor visible from about Y143 to Y199. Release point chosen at Y168, tips at Z122 (the 7 December release height).
- Saved as `tray_map.json`, the file the sorter reads, so later runs skip this step.

## 20. First delivery, and a second dropped-from-height mistake (23:31)

`wsort.py one 257 -115 tan`: the first version of the wrist-camera sorter, one pill. Steps and times in `runs/2026-12-09/sort/20261209-153126.json` (file named by the Mac's clock, 8 hours behind the Jetson; later files use the Jetson clock), rows in `runs/pills.csv` and `runs/moves.csv`.

| Step | Finished at | Note |
|---|---|---|
| look | 5.2 s | long tan tablet at X190 Y-122 |
| aim at Z125 | 8.2 s | correction 3.2 mm forward, 0.5 sideways |
| turn and re-aim | 10.0 s | correction 0.7 and 0.9 mm |
| aim at Z110 | 12.9 s | 0.5 mm |
| lower | 14.1 s | |
| close | 15.5 s | |
| lift and check grip | 17.6 s | pads 6.9 mm apart: held |
| rise | 19.2 s | still 6.9 mm |
| carry to the tan compartment | 27.3 s | 8.1 s for the carry, in three arcs around the base |
| grip check over the tray | 27.3 s | **read minus 1.9 mm: "lost". Wrong.** |

- **What went wrong:** over the dark tray the camera brightens its picture and the orange pads wash out pale. The reading needs colour saturation above 140; the pads fell below it. The tablet was still held (picture `..._g_over_tray.jpg`).
- **The mistake:** on "lost during the carry" the program opened the jaws where it stood, at Z200, about 100 mm above the tray floor. The rule "never open high" had been put into the pick step after test 1 and not into these two branches.
- **Outcome:** the tablet fell into the tan compartment, which now holds three (picture `tray3_after_drop_X160.jpg`; it held two before). Right compartment, by a fall the program did not intend.
- **Changes:** saturation limit lowered to 70; checked against ten saved pictures (closed minus 0.8 to 0.4 mm, holding a tan tablet 5.6 to 6.9 mm, open 14.0 to 14.3 mm, over the board and over the tray). The delivery now always lowers into the compartment before opening, whatever the reading says. A pill read as lost while rising is taken back down to Z96 over the board before the jaws open.

**Count so far today:** 4 pick attempts, 3 held (all long tan), 1 miss (red, gripped crosswise before the hand-turning existed). 1 tablet in the tray, 1 in the channel beside the tray.

## 21. Second single delivery: right mechanics, wrong pill (23:34)

`wsort.py one 247 12 red`. The agent meant the red tablet that test 2 had shoved, and gave its kind by hand. The pill at that spot was a long tan tablet (168 px long, redness 5). The run itself was clean: aim, turn, grip 5.0 mm, carry, grip 5.5 mm over the tray, lower to Z122, release. **25.3 seconds, look to clear of the tray.**

- **Result: a long tan tablet in the red compartment.** A mis-sort caused by the agent naming the pill by hand, not by the program.
- The corrected grip reading worked over the tray (5.5 mm), and the jaws opened only after lowering into the compartment.

## 22. The sorter learns to find and name pills itself (23:35 to 23:39)

Added to `wsort.py`: `look` (survey only) and `batch`.

- **Survey:** ten stops at Z200, rows 42 mm apart so that a tablet cut off by the pads in one picture is whole in the next. Each sighting is turned into a board position; sightings within 14 mm of each other are one pill.
- **Naming from the survey picture (about 7.4 px per mm):** redness above 30 is red; 140 px or longer is long tan; up to 105 px long and yellowness 12 or more is softgel; 70 to 105 px and nearly round is round pale.
- **Pale tablets** have almost no colour against the white board. They are found as spots lighter than the board around them. That also picks up the printed dashed line near X281 and the board's plus-Y edge; both are excluded by position.
- **Which pills it will try:** named, between 181 and 322 mm from the base, and no other pill within 17 mm.
- A first attempt at a finder based on local board colour gave dozens of false sightings and was dropped.

**Survey of the board at 23:38 (`b0b_look`):** red X102 Y-66; round X151 Y-3; softgel X155 Y-18; softgel X150 Y59; round X161 Y-86; tan X149 Y-110; round X243 Y-113; two unnamed blobs in the cluster near X241 Y-92 and X264 Y-96. **Five of these lie closer than 181 mm to the base and cannot be picked with the hand straight down.**

## 23. Batch b1: first automatic run (23:39:41 to 23:44:12)

`wsort.py batch --batch b1`. Files: `runs/batches.csv`, `runs/pills.csv`, `runs/moves.csv`, pictures and per-pill step times in `runs/2026-12-09/sort/`.

| # | Named from the survey | What it was (by eye, from the pictures) | Hand turned | Grip | Result | Seconds |
|---|---|---|---|---|---|---|
| 1 | round, X161 Y-85 | round | 0 | 8.3 mm | delivered to round | 27.7 |
| 2 | tan, X149 Y-110 | long tan | 82 degrees | 5.4 mm | delivered to tan | 38.2 |
| 3 | round, X243 Y-113 | round | 0 | closed on nothing | miss; pill stayed | 22.3 |
| 4 | "round", X262 Y-100 | **red tablet** | 67 degrees | 4.7 mm | **delivered to round: wrong** | 29.6 |
| 5 | round, X244 Y-113 | round (second try at #3) | 0 | 8.2 mm | delivered to round | 25.9 |

**Totals:** 271.1 s clock time. Three surveys took 94.4 s of it (31 s each). 5 attempts, 4 held, 4 delivered, 3 in the right compartment. Per delivered pill, from leaving the previous spot to clear of the tray: 25.9 to 38.2 s.

**Where the time goes (pill 1, 27.7 s):** go to pill 5.2, aim at Z125 2.7, aim at Z110 2.6, lower 1.3, close 1.3, lift and check 2.1, rise 1.6, carry 6.5, lower into compartment 1.8, release 0.9, rise 1.7.

**The mis-sort (#4):** after pill 3's miss the second survey saw the red tablet of a three-pill cluster only in part and named it round. The close picture at Z125 shows a red tablet under the jaws, redness 57. The program did not look at the close picture for naming. **Change:** the pill is named again from the close picture (`name_close`), and that name decides the compartment. Both names are recorded. Measured in the close pictures: red redness 55 to 65; long tan 370 to 436 px; round 215 to 232 px.

**Grip widths so far, a possible third check on the kind:** round 8.2 to 8.4 mm; long tan 5.0 to 6.9; red 4.7.

**Tray after b1, by eye from `b1_tray_X160.jpg` and `b1_tray_X250.jpg`:**

| Compartment | Holds | Right |
|---|---|---|
| spare | not photographed | |
| long tan | 4 long tan | 4 of 4 |
| red | 1 red, 1 long tan | 1 of 2 |
| round | 3 round, 1 red | 3 of 4 |
| softgel | 1 softgel | 1 of 1 |

Of the pills the arm has put in the tray today (6): 4 right, 2 wrong. One wrong by the agent's hand-labelling, one by the survey naming, now changed.

**Left on the board:** red X102 Y-66; three small pills near X150 to 155 at Y-18, -3 and 59; one long tan and one more in the far cluster; one long tan in the channel beside the tray. All but the cluster are out of reach with the hand straight down.

## 24. State at this point (23:45)

Arm Idle at home, movement locked, jaws open. Tower off. One copy of `bench_server.py` running on the Jetson (process 977960).

**Counts for the day:** 10 pick attempts, 8 held, 2 misses (one crosswise grip before hand-turning existed, one round tablet in a cluster, picked on the second try). 3 homes. No collisions, no stuck arm, no red-stop presses.

**Not yet done:** picking pills closer than 181 mm to the base; a camera count of the tray; softgel picks (none tried); telling the pale round tablets from softgels in the close picture (no softgel sample yet); putting right the two mis-sorted pills.

## 25. 10 December, about 01:45 to 02:10 (Jetson clock): tower back on, 32 pills, and a bump

**Bench as changed by the operator.** Camera tower and its lamp back on, room light on. Tray emptied. 8 pills of each of the 4 kinds on the outer two thirds of the board, close together. Standing rule: no homing and nothing above Z200 while the tower is on.

**Program changes (all on the Mac, `wsort.py` and `benchmac.py`; the version that ran batch b1 is saved as `runs/2026-12-09/wsort_as_run_b1.py`).**
- New detector `find_pills` for the brighter light. Compares each spot with the board around it, cuts apart pills that touch (along the line joining the two deepest dents in the outline), names by size and colour. Softgel against round tablet: yellowness minus lightness is 17 to 38 for softgels, -2 to 7 for round tablets.
- Compartments are no longer fixed. The first pill of a kind takes the next free compartment (middle ones first) and the choice is saved in `tray_map.json`. Old map kept as `runs/2026-12-09/tray_map_before_empty.json`.
- A pill is only attempted if both open fingers have room to come down beside it (other pills modelled as rods with round ends). Round pills try hand turns of 0, 30, -30, 60, -60, 90 degrees.
- Tower rule: hand no further toward the pole than Y -95, and no turn that swings the wrist camera past Y -110.
- CSV files widen themselves when a new column appears. New columns: setup, slot, closed, note.

**Survey under the tower (01:50).** Ten stops at Z200, no contact, 31 s. Saw 8 red, 7 tan, 7 round, 6 softgel of the true 8 each. Only 5 had room for the fingers.

**Shakedown b2-test (01:55): 5 picks, 1 held (a tan, delivered to compartment 3).** Two causes found from the saved pictures:
1. Under the tower lamp the hand throws a hard shadow on the pill at the close-up aim (Z125, Z110). Both the new and the old detector misread those pictures.
2. The wrist camera had moved on its mount since the 9th: the printed dashed line and cross, photographed from the same stops on both days, sit 26 to 28 px lower (3.8 mm at the board). The jaw pads moved in the picture too, so it was the camera, not the arm.

**Changes after that.** Close-up aim replaced by a second look from Z200 with the pill mid-picture (no shadow there), then straight to the pill. Camera shift applied to every picture reading. Self-check added at the operator's suggestion: before each round, put the printed cross (board X189.1 Y-17.7) where the picture centre should be and measure where it shows; results go to `runs/camera_checks.csv`.

**Shakedown b2-test2 (02:04): a bump.** First pick was a tan at X296 Y-10, 10 mm from the far edge of the board, with the hand turned 73 degrees and lowered to Z95. It closed on nothing. The operator, watching the Ring camera, saw the wrist camera touch an edge. The next five second looks all failed ("not where the survey saw it"). At rest afterwards the cross shows 81 px higher in the picture than before the run (11.5 mm at the board) while the jaw pads are in the same rows as before. So the camera still sits the same on the hand; it is the arm's zero that slipped. Same size of slip as handling the pincher caused on the 9th, which homing cleared.

**Mistake.** I allowed a turned hand at pick height right beside the raised edge of the board. The finger-room check looked only at pills, not at the board's edges.

**State.** Arm Idle at the rest position, locked. Zero is off by about 11 mm. Tray: 1 tan in compartment 3. Not yet done: re-home (needs the tower lifted off), edge rule for turned picks.

## 26. 10 December, 02:10 to 02:25: carrying on without a re-home (the operator's decision)

**Decision.** Tower stays on, no re-home. Calibrate instead. His three ideas, all taken up: check against the printed cross each round; find the pick height again; rely on the compartments being wide for the tray.

**Fixed-focus camera.** He noticed the wrist pictures are sharp from far and blurred close up. Confirmed. The camera ("Integrated Camera", /dev/video1) offers sharpness and exposure controls but no focus control, so focus is fixed (unless the lens itself turns by hand).

**Position check (`poscheck` in `wsort.py`, results in `runs/position_checks.csv`).** At the rest position, three pictures, no contact. Where the cross shows gives the arm's offset; the gap between the cross and the dashed line (269.3 px before the bump) gives the true height, because the gap grows as the camera nears the board. Readings after the bump, three runs: arm reports 11.5 to 11.6 mm more X and 0.6 to 0.8 mm less Y than true; gap 274.3 px, so the hand is 2.9 mm lower than reported.
- The X and Y offset is applied to tray positions only. Picks are aimed from the hand's own pictures, so they do not need it: in two picks the tablet sat under the jaw mark at Z125.
- The height offset is added to every low move.

**Pick height.** With 2.9 mm added, two round tablets at a true 95 (commanded 97.9) closed on nothing although the aim was right. One at a true 93.5 (commanded 96.4) was held and delivered in 22.7 s. Pick height is now 93.5. The height reading from the picture is therefore good to about 1.5 mm, not better.

**Other changes.** No turned hand (more than 15 degrees) within 50 mm of the far edge or the tray-side edge of the board. Red tablets get one close picture at Z125 to check the aim (red stays readable in shadow); not yet exercised, because no red has had room. A picture is saved after the jaws close.

**Batch b2 (02:21:38 to 02:24:35, 177 s).** 33 things seen, only 3 with room for the fingers. 3 closes, 1 held and delivered (round, 71 degree turn, compartment 4). 4 pills looked at and left alone for lack of room. 2 misses: a round at 0 degrees and a softgel (first softgel attempt ever). Stopped itself when a round of picks delivered nothing.

**What limits it now.** Crowding. 30 pills lie in a patch about 90 by 180 mm; the rule that both fingers must have clear board leaves 3 or 4 candidates. 13 are blocked by neighbours, 4 are too near the tower pole, the rest too near an edge to turn the hand.

**Tray by program record.** Compartment 3: 1 tan. Compartment 4: 2 round. Others empty.

**Experiment proposed by the operator.** Vary the number of pictures taken before a grab and chart success rate and seconds per pill. Data so far: two close pictures (9 December, no lamp): 4 of 5 held, 26 to 38 s. One far picture (10 December, lamp on): 2 of 5 closes held, 23 s. Not yet a fair comparison: light, crowding and pick height all differed.

## 27. 10 December, 02:30 to 02:55: lens check, thinned board, batch b3

**Lens.** At the operator's request the hand was tilted outward (b = -55; the bench program refuses more than 56) and the arm turned 58 degrees toward the tray so he could reach the wrist camera. The lens ring does not turn: fixed focus. Returned the same way. The cross showed in the same place afterwards, so the excursion did not move the zero.

**Board.** Thinned by hand to 14 pills (4 tan, 4 red, 4 round, 2 or 3 softgel), tray emptied. A round tablet lies on the printed cross and a softgel on the dashed line, so the position check could not read them and kept the last values (11.6 mm, 2.9 mm).

**Batch b3 (02:45:24 to 02:49:21, 236 s, 66 s of it two surveys).**

| Kind | Closes | Held and delivered | Seconds each | Note |
|---|---|---|---|---|
| red | 2 | 2 (compartment 3) | 23.3, 23.9 | close aim check corrected 1.7 and 1.9 mm |
| tan | 1 | 1 (compartment 4) | 23.2 | |
| round | 2 | 0 | 17.8, 16.1 | closed on nothing |
| softgel | 0 | 0 | | 3 second looks rejected it: size limit too tight (read 37 to 43 px wide, limit was 45) |

Six pills were looked at and left alone (4 to 7 s each). Left on the board: 3 tan (edge or pole rule), 2 red (out of reach), 4 round, the softgels.

**After b3.** Softgel width limit lowered to 33 px, round length limit raised to 125 (a round on the cross reads 122). A straight hand is now tried first for pills with no long side.

**Round tablets: not solved.** Today 2 round picks held (hand turned 30 and 71 degrees) and 6 closed on nothing (hand at 0, 0, 0, 0, 68, 72 degrees). I guessed the jaws were landing 3 mm short and added 3 mm forward; the retry (02:50:53) missed and its pictures suggest the pill was then further behind the jaws, so the guess was wrong, possibly backwards. Correction set back to zero. What is needed is a measured landing point at pick height, not another guess.

**State at 02:55.** Arm Idle at rest, locked. Tray by program record: compartment 3 two red, compartment 4 one tan.

## 28. 10 December, 03:05 to 03:25: working round the slipped zero without moving pills (batches b4 to b7)

The operator asked whether I could go on without him moving pills. Tried for twenty minutes. Summary: tablets on the outer part of the board are picked, tablets nearer the base are not, and each fix I made exposed another effect of the slipped zero.

| Step | Change | Result |
|---|---|---|
| land test, 03:09 | jaws 3 mm further back, round tablet on the cross | closed on nothing; picture after closing shows the pads shut above the tablet. Round tablets are thinner: height, not aim |
| land test, 03:10 | pick height 92.5 (was 93.5), straight hand, round at X205 Y54 | held, delivered to compartment 2, 19 s |
| b4, 03:11 | pick height 92.5 for all | position check read the cross again (12.1 mm, 3.2 mm). 1 close, 1 round held and delivered. 6 pills looked at and left: room check too cautious |
| b5, 03:14 | slimmer finger model, hand turns every 15 degrees, hand may face either way round | 5 closes, 0 held. Red aim check at 193 mm reach read -6.9 mm, against +1.7 and +1.9 at 239 and 281 mm: the aim error changes with reach |
| b6, 03:19 | aim correction that varies with reach (from the red checks) | 6 closes, 1 held: the first softgel ever held (pads 2.1 mm apart), then judged lost at 1.4 mm and set back down. 0 delivered |
| b7, 03:22 | turned-hand offset sign reversed (ten pictures showed tablets 6 to 9 mm to one side at +60 and the other side at -60); held limit 1.2 mm | 7 closes, 0 held, including a red after its aim check and a round with a straight hand |

**Pattern.** Since 02:45, closes on pills more than about 215 mm from the base: mostly held. Closes nearer than that: almost all missed (counts printed by the program, see `runs/pills.csv`). The slip is in a joint, so the error in position, height and probably hand tilt all change with reach. The height was measured at one reach only.

**Judgement.** I changed five things in twenty minutes and the hold rate went down, not up. The honest fix is a re-home with the tower lifted off, which puts back the geometry that gave 4 of 5 on the 9th, now with the better detector, the thinned board and the measured camera shift. Carrying on without it means measuring height and aim at several reaches, a larger job with no guarantee.

**State at 03:25.** Arm Idle at rest, locked. Tray by program record: compartment 2 two round, compartment 3 two red, compartment 4 one tan. Board: 3 tan, 2 or 3 red, 2 round, 3 softgel, several nudged by missed closes.

## 29. 10 December, about 03:50: re-home

The operator lifted the tower off (its camera then showed the bench corner from the side) and confirmed he was clear. Homed with `home` on `/api/raw`: 5 s in state Home, then the sweep (base joint to -129 degrees, wrist rolls to +137 and -137) and back to zero, Idle after 10.5 s.

**Check against the marks, from one picture at rest, no movement:** cross at pixel (732.2, 344.0) against (755.2, 349.5) before the bump; gap to the dashed line 271.1 px against 269.3. That is 0.8 mm in X, 3.0 mm in Y and 1.0 mm in height. X and height are back within what the reading can resolve; 3 mm in Y is the size of the base-joint slack measured on the 9th. Before the re-home the same check read 12 mm and 3 mm.

**Reset for the homed arm.** Reach-dependent aim readings cleared. Height offset zero (readings under 1.5 mm are now ignored). Pick height 94.5 (95 held round tablets on the 9th; the lower values of this morning belonged to the slipped arm). Camera-on-hand shift stays at 27 px: homing does not change it.

## 30. 10 December (evening of the 9th, Mac clock): new repo, and the learned pill namer wired in

**Repo.** The Jetson login key had been committed and pushed to the old repo. Folder copied whole to a dated backup folder beside this one (old history and old remote). This folder restarted as one commit, `d405da5`, in a new private repo, without the key, the chat transcripts, the local tool settings or the 108 MB picture bundle.

**Learned namer.** Another session added `ml/`: a small picture classifier (YOLOv8n) that names each blob found by `find_pills` as red, tan, round, softgel or "not a pill". Its own offline figures: 99.6 % against 92.3 % for my rules on held-out thinned-board pictures. Trained on Z200 pictures only.

**Wiring (`wsort.py` only; nothing in `ml/` edited).** New switch `--namer rules|cnn`, written into the `setup` column. One function, `find_named`, is used for the survey and the second look (both Z200). Every pill keeps both names. With the learned namer, "not a pill" and anything under 0.8 confidence count as not recognised. `pills.csv` gains `named_cnn`, `cnn_conf`, `namer`, `named_close_rules`, `named_close_cnn`, `close_cnn_conf`; `named_survey` stays the rules' name. The red aim check at Z125 still uses colour only.

**Offline check on saved surveys, no arm movement.**

| Survey | Truth | Rules | Learned |
|---|---|---|---|
| b2_look (crowded) | 8 of each | 7 tan, 8 red, 7 round, 6 softgel | the same counts; 2 blobs the rules left unnamed got a name |
| b3_r0 (thinned) | 4 tan, 4 red, 4 round, 2 or 3 softgel | 4, 4, 4, 3 | 4, 4, 4, 4; 3 blobs the rules left unnamed got a name |

Naming ten pictures took about 1 s; loading the namer 6 s once per run. These pictures are from batches the namer was built on, so this shows the wiring works, not how accurate it is.

**Not yet done.** No pick since the re-home. The on-arm comparison (same thinned board, two batches per namer) needs the board reset between batches.

## 31. First batches after the re-home (b8, b9, b10), rules namer, tower and lamp on

Board reset by hand to the thinned layout, tray emptied. Position check each time: 1.6 to 2.1 mm in X, about 1 mm in Y, height within the 1.5 mm the reading can resolve.

| Batch | Closes | Held at the lift | Delivered | Notes |
|---|---|---|---|---|
| b8 | 7 | 4 | 2 (red, round) | a round and a tan held, then set back down on a bad second reading; 3 softgel closes on nothing; one tan rejected twice by a width limit (97 px with its shadow, limit 95) |
| b9 | 3 | 2 | 0 | the same tan held twice (8.0 and 8.3 mm) and set down twice: second reading -9.7 and -9.5 |
| b10 | 1 | 1 | 1 (red) | second reading now recorded only |

Totals: 11 closes, 7 held at the lift, 3 delivered. Four of the seven held pills were lost to my own second grip reading, not to the grip.

**Mistake.** The grip reading taken at travel height under the tower lamp returns None or about -9.7 with a tablet plainly held (the picture shows the tan between the pads). I had it wired to set the pill back down. The reading at the lift (Z150) has been right every time today, so it alone decides now.

**Other changes.** Tan width limit 105. Softgels get 3 mm less forward correction than tall tablets: the red aim check reads a tall tablet's top, which shows about 3 mm forward of its foot because the camera looks at the jaw point from roughly 30 degrees off vertical. A pill that is looked at and left now records which rule stopped it (room, pole, edge or reach) instead of "no room" for all four.

**Still open.** Softgels: 4 closes since the re-home, none held. Red aim check corrections after the re-home: 5.2 mm at 232 mm reach, 8.2 mm at 199 mm; larger than before the bump (1.7 to 1.9), not explained.

**State.** Arm Idle at rest, locked. Tray by program record: compartment 3 two red, compartment 4 one round. Board: 2 tan, 1 red, 2 round, the softgels.

## 32. Finishing the board as it lay (b11, b12)

The operator asked to carry on with the pills left on the board, no reset.

**b11: no picks.** All six remaining pills were refused by rules. Two refusals were wrong: fragments of the printed dashed line and pale glare patches counted as obstacles, and the blanket "no turned hand within 50 mm of an edge" rule.

**Rule changes.** Obstacles must look like pills (not over 240 px long, not under 35 px wide, some colour). The edge rule now checks where things would actually be: both fingers (21 mm out from the pill) at least 5 mm inside the far and tray-side edges, and the camera (60 mm from the hand's axis) at least 20 mm inside. Reason for the finger part: at the bump the hand was turned 73 degrees at a tablet 10 mm from the far edge, which puts the outer finger past the edge. That is my inference from the geometry; the operator saw the camera touch, so the camera margin is kept wide.

**b12: 1 close, 1 held, 1 delivered** (red, hand turned 68 degrees, 22 s to the release). Its aim check corrected by -13.1 mm, against +5.2 and +8.2 on earlier reds. The big values all come with a turned hand, so the turned-hand offset is still wrong in one direction or the other; reds survive it because they get the close check. Readings taken with the hand turned more than 20 degrees no longer feed the standing correction, which is back to the single straight-hand reading (5.2 mm at 232 mm reach).

**Left on the board, all refused for a stated reason:** tan X267 Y20 (camera would come within 20 mm of an edge), tan X251 Y-103 (tower pole), round X159 Y26 and round X174 Y-1 (nearer the base than the arm can pick), softgel X188 Y-96 (tower pole on the second look).

**Since the re-home, b8 to b12:** 12 closes, 8 held at the lift, 4 delivered (3 red, 1 round). Four held pills were set down by the faulty second reading (fixed before b10). Softgels 0 of 4.

**Tray by program record:** compartment 3 three red, compartment 4 one round.

## 33. Re-examining the refusals (b13, b14)

The operator, looking at the bench, said the refused pills looked far enough from everything. He was largely right.

**Limits replaced by measured ones.** Pole side: everything stays over the board (hand no further than Y -110, fingers 10 mm inside the edge, camera 15 mm inside) instead of a flat Y -95. Camera at edges: only has to stay over the board; from the picture scale its lens is about 53 mm above the board at pick height. Inner reach 175 mm instead of 181. Long tan tablets get the same close aim check as red ones. Tray check from the b12 pictures: three red in one compartment, one round in the next, matching the record; the red tablet lying beside the organizer is not one of these deliveries.

**b13: 4 closes, 2 delivered** (the round at X174 that had been "out of reach", 19 s to the release; the tan at X267 that had been "too near an edge", hand turned -66, aim check corrected 8.4 and 7.4 mm, 24 s). A softgel read as held (3.1 mm) but the lift picture shows it still on the board: false reading, empty trip to the tray.

**The operator asked: why did you put that pill back down?** The tan at X251 Y-103, hand turned -140. The lift picture shows it held. The grip reading returned -1.4 mm, which the program took as "nothing held", so it lowered and opened. Closed on nothing reads -0.8 to 1.0; -1.4 is a failed reading, not an empty hand. With the hand turned that far, part of the bench frame is behind one pad.

**b14: 3 closes, 0 delivered.** With failed readings now meaning "carry on", the same tan was "held" twice (readings -7.0 and 1.3) and the arm went to the tray with nothing both times; the tan moved 7 and 10 mm on the board each time. So with the hand turned about -130 the jaws are not landing on the tablet, and the reading cannot be trusted either way.

**Change after b14, not yet run.** After the lift the hand turns straight before the grip is read, since the reading was only ever checked with a straight hand.

**Open, in order of cost.** (1) Where the jaws land when the hand is turned: corrections of -13 to +8 mm seen in the close checks; needs a proper measurement at several turns, on red tablets. (2) Softgels: 6 closes since the re-home, 0 held. (3) The count of pills in the tray by camera.

**Since the re-home (b8 to b14):** 19 closes, 6 delivered: 3 red, 2 round, 1 tan.

**State.** Arm Idle at rest, locked. Tray by program record: tan 1 (compartment 2), red 3 (compartment 3), round 2 (compartment 4). Board: 1 tan (X240 Y-85), 2 round (one too near the base), softgels.

## 34. Turned-hand measurement, and a second slip found (10 December, 09:40 to 10:15 Jetson clock)

**What was done.** No red tablet was left on the board, so the turned-hand measurement was done without touching a pill
(`turncal.py`, pictures in `runs/2026-12-10/turn/`). The hand was parked over the printed cross at Z125 (jaws 30 mm above
the board), gripper open, and turned in steps; one wrist picture per step.

| Pass | Hand at | Turns | Cross distance from turning centre | Fit error |
|---|---|---|---|---|
| t1 | X190 Y-15 | -135 to +135 in 22.5 steps | 23 mm | 1.5 mm |
| t2 | X175.5 Y-16 | -90 to +90 in 22.5 steps | 6 mm | 0.2 mm |

**Result.** Plus C turns the hand anticlockwise seen from above (the other direction fits 10 times worse). The jaw point
sits 4.1 mm base-ward and 3.5 mm to the minus-Y side of the turning centre with the hand unturned. The sorter had
assumed 6.2 mm to the side, nothing base-ward, and (since the morning) the wrong direction. Difference between old and
new hand position: 0 mm at 0 degrees, 7 mm at -66, 13 mm at +68, 15 mm at +90. That matches the close-check corrections
seen earlier (-13 mm at 68 degrees). `wsort.py` now uses the measured offset (`JAW_D`); straight-hand picks unchanged.

**Batch b15: nothing picked.** The survey named only one pill and the rest-position check did not find its marks.

**Why: the arm's zero slipped about 28 mm during b13.** Found by re-reading saved survey pictures: the cross read
X191 in every survey up to b13 round 1, and X160 to 165 from the end of b13 on. A round tablet nobody touched read
X159 before and X132 after. The pick between those two surveys was the softgel at X187 Y-96 with the hand turned -72.

**Cause (my mistake).** The safety rule had the wrist camera on the base-ward side of the hand. It is on the outward
side (the middle of the picture moves 77 mm base-ward on the board as the hand rises 105 mm, so the camera looks back
at the base from about 60 mm out). Turned -72 at that spot, the camera swung to Y-152, 14 mm past the board edge
beside the tower pole. Loosening the pole rule before b13 let that pick through.

**Consequences.**
- b14 (0 delivered of 3 closes) and b15 ran on a slipped arm. Their results say nothing about the sorter. b13's two
  deliveries happened before the slip.
- The position check did not catch it: with the cross 190 px lower, the dashed line it also needs was out of the
  picture, so it reported "marks not found, keeping the last values" and carried on.
- The t1/t2 turn measurement was taken on the slipped arm. The turning direction and the sideways 3.5 mm stand. The
  base-ward 4.1 mm may be off by up to about 3 mm if the slip tilted the hand; repeat t2 after re-homing (2 minutes,
  nothing touched).

**Fixed in `wsort.py` (checked on saved pictures, not yet on the arm).**
- Camera side corrected in the pole and edge rules (`CAM_OUT`). The softgel pick that caused the slip is now refused.
- The position check now stops the batch if the cross shows more than 6 mm from its place. On the saved pictures it
  passes b10, b12 and b13 (2.4 mm) and stops b14 and b15 (25 mm).

**State.** Arm at rest, locked, tower on. Zero is about 28 mm out: needs re-homing with the tower lifted off before
any further batch. Not fixed: the detector split one softgel into two pieces in b15's survey (same scene as b14).

## 35. Second re-home, repeat measurement, by-eye tray count, and a void batch (10 December, about 16:00 Jetson clock)

- **Network.** The Mac had left the home Wi-Fi; nothing was sent to the arm until it was back.
- **Re-home, tower off.** Cross afterwards 0.4 mm (X) and 2.5 mm (Y) from its reference place; line gap 271.5 px against 269.3 (height right). Picture: `runs/2026-12-10/wrist_after_rehome2.jpg`.
- **Turn measurement repeated on the homed arm (pass t3, hand X196 Y-17, -90 to +90).** Jaw point 4.3 mm base-ward and 3.4 mm to the minus-Y side of the turning centre, fit error 0.3 mm. Pass t2 on the slipped arm gave 4.1 and 3.5. `JAW_D` set to (-4.3, -3.4).
- **By-eye count of the tray by the operator, with two photos** (`runs/2026-12-10/bench_photo_after_b15_*.jpg`): 2 round, 3 red, 1 tan, every pill in the compartment for its kind, none in a wrong one. The program's record says the same: 6 delivered, 0 misplaced. Not every pill reached the tray: 2 softgels and 2 tans lay off the board on the rail.
- **b16 is VOID.** Tower back on. During the run a cat moved pills around and shifted a camera. Its numbers are not to be used. b14 and b15 are also marked VOID in `runs/batches.csv` (slipped arm).
- **For the report (asked by the operator):** the printed lines on the board are sometimes flagged as a possible pill by the size-and-colour rules; the learned namer correctly calls them "no pill". Show this with pictures and counts from the namer comparison batches.
- **Next.** The operator re-aims the camera and resets the pills. Then position check, and the namer comparison: same board, two batches with `--namer rules`, two with `--namer cnn`.

## 36. Third re-home; hand camera aimed wrong after the cat (10 December, about 16:45 Jetson clock)

- The operator re-aimed the hand camera after the cat, took the tower down, and asked for a re-home. Homed; arm at rest, locked.
- The hand camera now looks back toward the base: the gripper pads fill both sides of the picture, the arm's base ring shows at the bottom, and the board is only a strip at the top. Cross shows at picture point (395, 414) against (755, 350) before. Pictures: `runs/2026-12-10/wrist_after_rehome3.jpg`, comparison `wrist_camera_aim_target_vs_now.jpg`.
- Not usable for sorting as it is: asked him to tilt the camera back to the earlier view using the comparison picture. After that the camera's numbers must be re-measured against the cross before any batch.

## 37. Camera re-aimed and re-calibrated; batch c2; softgel trials (10 December, 16:50 to 17:25 Jetson clock)

**Camera.** The operator re-aimed the hand camera a second time and put the tower back. The view is usable but about 5 degrees steeper than before (cross at rest at picture point 739, 240; was 736, 347). Rather than ask for another nudge, the program was re-calibrated:

| What | How | Result |
|---|---|---|
| Z200 view geometry | `camcal.py`: 35 stops at Z200 over the 16 pills, nothing touched; 13 pills seen 111 times | one pill's position between stops: 3.1 mm rms with the old straight-line formula, 1.4 mm with the fitted slant-view formula (worst 3.2). A lens-bulge term did not help. |
| Close-up aim point and turned-hand offset | `turncal.py` pass t4 over the cross | jaw 4.6 mm base-ward, 3.5 mm sideways of the turning centre (t3: 4.3, 3.4); cross at X186.7 Y-18.2 (t3: 186.6, -18.1). Aim shift set to (3.0, -84.1) px. |
| Grip reading | empty close and open in mid-air | -0.5 mm closed, 14.7 mm open (expected 0 and about 14) |

All camera-aim numbers now hang off one setting in `calibration.json` (aim shift, fitted geometry). Old values kept in `runs/2026-12-10/calibration_before_camera_reaim.json`.

**Board.** 16 pills, 4 of each kind (the operator's count). The rules namer's survey said 4 red, 3 tan, 5 round, 4 softgel: one tan named round. 4 pills lie in the near strip the arm cannot reach (X157 to X168).

**Batch c2 (rules namer, tower on, lamp on).** 384 s, 12 closes.

| Kind | Closes | Held | Delivered | Seconds each |
|---|---|---|---|---|
| red | 2 | 2 | 2 | 28.5, 25.0 |
| tan | 1 | 1 | 1 | 25.4 (hand turned 37) |
| round | 2 | 2 | 2 | 20.6, 19.0 |
| softgel | 7 | 0 | 0 | |

Red close-check corrections: (1.1, 1.9) and (1.5, 1.5) mm. Before the turned-hand measurement they were 5 to 13 mm. Two pills were refused at the second look ("not recognised": a tan read 120 px wide, a "round" read 152 x 107; both sizes swollen by shadow).

**Softgels: still 0 held.** Five single trials after c2, all closed on nothing:

| Trial | Seating | Aim correction | Hand | Seen in the pick-height pictures |
|---|---|---|---|---|
| c2 picks (7) | as tablets | none | mostly straight | softgel between the pads at their outward edge; still between them after closing; gone after the lift |
| 1 | 3 mm deeper | none | straight | softgel off to one side; knocked away |
| 2 | 3 mm deeper | +1.3, +1.7 | straight, softgel lying at -57 | centred and deep; after closing it lay outside the pads |
| 3 | 3 mm deeper | +1.3, +1.7 | across its width (-66) | centred, deep, lined up; gone after closing |
| 4 | not deeper | +1.3, +1.7 | across its width (120) | closed on nothing |
| 5 | 1.5 mm deeper | +1.3, +1.7 | across its width (109) | closed on nothing |

So with the softgel placed as well as the camera can place it, the pads still squeeze it out. No softgel has ever been delivered by the wrist-camera sorter (pills.csv). This looks like a gripper limit (smooth oval, flat pads, one closing force), not an aiming error. Open.

**Changes kept in `wsort.py`.** Standing aim correction in both directions, learned from every close check and applied to kinds that get none (`aim_fixes`); softgels gripped across their width when they look at all oval; softgel seating option `--softgel-deep` (default 0).

**State.** Arm at rest, locked. Delivered this board by program record: 2 red, 1 tan, 2 round.

## 38. Namer comparison, batch 1 of 4: n1-rules (10 December, about 17:40 Jetson clock)

Fresh board, 16 pills (4 of each), tray empty, tower and lamp on, rules namer. 377 s, 10 closes, 7 held, 7 delivered: 2 red, 2 tan, 2 round, 1 softgel (the first softgel this sorter has delivered: hand across its width at -76, grip reading 3.9 mm). Survey named 4 tan, 4 red, 4 round, 2 softgel, 6 unknown (2 of the softgels among them). Left: 3 out of reach, 1 crowded, 1 tan refused three times at the second look ("not recognised"), 1 softgel and 1 round closed on nothing. Red close-check corrections (-0.5, -0.8) and (0.3, -2.1) mm; one tan check at hand turn -68 asked for (4.0, 7.0). Compartments this batch: 2 softgel, 3 red, 4 tan, 5 round.

## 39. The operator's three requests, tested on the pills n1 left behind (10 December, about 18:10 to 18:30 Jetson clock)

He asked: try the pills nearest the arm again; relax the rule that sees a shadow and calls a pill too close to another; consider a move that nudges one pill away from another.

**Changes (`wsort.py`; the version that ran n1 is kept as `runs/2026-12-10/wsort_as_run_n1.py`).**
- Nearest reach 172.5 mm instead of 175 (the bench program itself refuses under 172).
- A long tablet whose middle cannot be gripped (reach, board edge, pole side) is gripped up to 6 mm along its length instead.
- Straight-hand list gains -90, so a round tablet at the tray-side edge can be taken with the camera swung inward.
- Crowding rule: a named pill's width now comes from what the gripper measured for that kind (round 10.5, tan 8.5, red 7.0, softgel 7.5 mm), not from its outline, which the lamp shadow swells (a tan reads 13 to 16 mm wide).
- Nudge: when nothing more can be picked and a pill has no room for the fingers, the closed gripper comes down 1.5 mm above pick height in free space behind it and slides it 16 mm, in the free direction that leads most away from its neighbour (tried in 30 degree steps). Logged in `runs/nudges.csv`. Switch: `--nudge on|off`.
- A close-check correction that would take the hand inside the reach limit is capped there (first try, n1b, was refused by the bench program at radius 169 before moving; no contact).

**Result on the 9 left-overs (n1b and n1c together, rules namer).**

| Pill left by n1 | Why n1 left it | Now |
|---|---|---|
| red X167 Y63 | hand turn too near tray-side edge | delivered, gripped 3 mm off its middle, 23.8 s |
| round X197 Y74 | same | delivered, hand at -90, 22.5 s |
| tan X254 Y-29 | refused three times at the second look | delivered, 24.4 s |
| softgel X181 Y-41 | no room: tan 15 mm away | nudged 16 mm in 15.5 s; then closed on once and missed |
| tan X168 Y-49 | out of reach | delivered after the nudge freed it, 26.0 s |
| red X165 Y-6 | out of reach | delivered, gripped off its middle with the hand at the reach limit, 23.4 s |
| round X160 Y20 | out of reach | still out of reach: the hand would need to be at 158 mm, limit 172 |
| softgel, round | closed on and missed in n1 | (softgel above; the round was the X197 one) |

6 closes, 5 delivered (2 red, 2 tan, 1 round), 1 nudge. Not part of the namer comparison.

**Report idea from the operator:** a confusion-matrix style table, true kind against compartment, perfect = one diagonal. Needs his by-eye count of each compartment by kind after every batch (the program's record only says what it believed it carried).

## 40. Round 1 finished by retries; learned namer on the arm; top camera tried (10 December, 18:35 to 19:10 Jetson clock)

The operator: keep trying pills that fail and measure how many attempts each takes; use the top camera with the arm parked toward the tray to re-look; keep track of what differs between rounds. He counts the board laid out for n1 as **round 1, to be scored**.

**Round 1 = one board of 16 pills (4 of each), worked in five batches as the rules changed.**

| Batch | What was different | Closes | Delivered | Running total in tray (program's record) |
|---|---|---|---|---|
| n1-rules | rules as of section 37 | 10 | 7 (2 red, 2 tan, 2 round, 1 softgel) | 7 |
| n1b-leftovers | reach 172.5, off-centre grip, shadow-free widths, nudge | 2 | 2 (red, round) | 9 (stopped by a refused move, no contact) |
| n1c-leftovers | plus: close-check correction capped at reach | 4 | 3 (2 tan, 1 red); 1 nudge | 12 |
| n1d-retries | plus: each pill followed and retried up to 5 closes | 1 | 1 softgel | 13 |
| n1e-cnn-retries | learned namer | 0 | 0 | 13 |

Program's record of the tray: 4 red, 4 tan, 3 round, 2 softgel. On the board: 1 round (out of reach). **Two softgels are unaccounted for**: neither camera finds them on the board. To be settled by the operator's count.

**Learned namer on the arm for the first time (n1e).** Same survey pictures, both namers: the rules called 9 things "unknown" (printed lines, cross, board edges); the learned namer called all 9 "no pill" at confidence 1.00, and agreed on the round. No pick resulted (nothing reachable was left).

**Retry bookkeeping (new).** Each pill gets a number at the first survey and is followed from survey to survey (nearest unmatched pill within 45 mm). `runs/pills.csv` gains `pill_no` and `try_no`; `runs/pill_tries.csv` has one line per pill per batch; `runs/batches.csv` gains closes per kind, closes per delivered pill, and pills given up on. A batch now ends only when nothing can be tried or nudged, not after one empty pass.

**What-differs-between-batches bookkeeping (new).** Every batch now saves, in `runs/<date>/sort/<batch>_as_run/`, the exact `wsort.py`, `benchmac.py`, `calibration.json`, `tray_map.json` and a `settings.json` (namer, nudge, reach, tries, pick height, offsets, widths).

**Height reading.** The position check read "1.5 mm" on an untouched arm before n1d and the program lowered the pick by that much. Height readings under 2.5 mm are now ignored.

**Top camera.** With the hand parked at X120 Y150 Z200 the top camera sees the board clear and sharp (`runs/2026-12-10/tower/`). Getting there and taking the picture: 4 to 7 s, against 31 s for the hand camera's ten stops. `towerlook.py` finds pill-like spots; the picture-to-board map is fitted fresh in each batch from pills the hand camera has just located. For now it runs in "shadow": after each survey one top picture is taken and its agreement with the hand-camera survey is written to `runs/tower_checks.csv`; the sorter does not act on it yet. Wiring tested (t-towerlook-test, not a scoring batch).

## 41. Round 1 scored by eye; board reset for round 2 (10 December, about 20:30 Jetson clock)

The operator photographed the bench before resetting it (`runs/2026-12-10/bench_photo_before_r2.jpg`) and reported where the two missing softgels were: **off the white board on the far (tower) side, partly under the tower**. So they were knocked off the board during softgel misses, not delivered and not left on the board.

**Round 1, by-eye count (from his picture), true kind against where it ended up:**

| True kind | Comp. 1 (unused) | Comp. 2 (softgel) | Comp. 3 (red) | Comp. 4 (tan) | Comp. 5 (round) | Left on board | Knocked off board |
|---|---|---|---|---|---|---|---|
| softgel | 0 | **2** | 0 | 0 | 0 | 0 | 2 |
| red | 0 | 0 | **4** | 0 | 0 | 0 | 0 |
| tan | 0 | 0 | 0 | **4** | 0 | 0 | 0 |
| round | 0 | 0 | 0 | 0 | **3** | 1 (out of reach) | 0 |

13 of 16 delivered, all 13 in the right compartment (no wrong-compartment pills). The by-eye count agrees with the program's record (4 red, 4 tan, 3 round, 2 softgel).

He then reset all 16 pills onto the board and emptied the tray for round 2.

Round 1's table is also kept in `Results - confusion tables.md` (for the report) and `runs/by_eye_counts.csv` (for charts); later rounds get added to both.

## 42. Round 2: learned namer, fresh board of 16 (10 December, 20:39 to 20:53 Jetson clock)

Batch **r2-cnn**: `--namer cnn --empty-tray`, nudge on, up to 5 closes per pill, top camera in shadow. Program and settings as run: `runs/2026-12-10/sort/r2-cnn_as_run/`. Log of the run: surveys 0 to 5, 25 closes, 867.5 s in all (184.5 s of it surveying).

| Kind | Seen | Delivered | Closes | Closes per delivered | Left / gave up |
|---|---|---|---|---|---|
| tan | 4 | 4 | 4 | 1.0 | 0 |
| red | 4 | 4 | 5 | 1.25 | 0 |
| round | 4 | 4 | 5 | 1.25 | 0 |
| softgel | 4 | 1 | 11 | 11 | 1 on board, out of reach; 2 no longer seen by either camera |

Compartments this round (program's record): 2 round, 3 red, 4 tan, 5 softgel.

- **Softgel pushed out of reach by its own misses.** One softgel started about 205 mm from the base and was closed on five times; each miss squeezed it out of the flat jaws and it ended at X150 Y-39 (about 155 mm out), inside the 172.5 mm near limit. The operator noticed this from the bench.
- **Learned namer:** named all 16 pills at the first survey, every softgel included, and called every printed line / edge "bg 1.00".
- **Top camera (shadow):** once the map was fitted it paired with the hand-camera survey at 0.8 to 1.6 mm rms on the late surveys (`runs/tower_checks.csv`).
- **By-eye count (the operator, two photos: `runs/2026-12-10/bench_photo_after_r2_trays.jpg`, `..._softgels.jpg`):** compartment 2 has 4 round, 3 has 4 red, 4 has 4 tan, 5 has 1 softgel; nothing in a wrong compartment; agrees with the program's record. The three other softgels: one on the board (out of reach), one off the plate under the tower, one in the gap between the plate and the tray. Added to `Results - confusion tables.md` and `runs/by_eye_counts.csv`.

## 43. Round 3: softgel grip styles within a normal round (10 December, 22:16 to 22:29 Jetson clock)

Committed day 3's work first (89d3a88), wrote `Progress summary.md`. Then added four softgel grip styles to `wsort.py`, taken in turn (`--softgel-grips cycle`, recorded per attempt in the new `softgel_grip` column of `runs/pills.csv`): **across** the width (as before); **quick** (lift 0.35 s after closing instead of 1.2 s); **lengthwise** (pads on the oval's two ends); **deep3** (across, hand 3 mm further forward). Reason for "quick": round 2's pick-height pictures show the softgel between the pads after closing and gone after the lift.

Batch **r3-cnn-softgel-grips**: fresh board of 16, tray emptied, learned namer, otherwise as round 2. 808.5 s (249.6 s surveying, 8 surveys), 17 closes, 12 delivered. Ring camera checked every 3 minutes: no cat.

| Kind | Delivered | Closes | Closes per delivered |
|---|---|---|---|
| tan | 4 of 4 | 4 | 1.0 |
| red | 4 of 4 | 4 | 1.0 |
| round | 4 of 4 | 4 | 1.0 |
| softgel | 0 of 4 | 5 | none delivered |

**All 12 tablets were delivered on the first close** (rounds 1 and 2 needed a few second tries).

**Softgels: 5 closes, 0 held.** quick lift 0 of 3, deep3 0 of 1, lengthwise 0 of 1. Three of the four softgels were not seen on the board again after their one miss (flicked off, to be confirmed by eye). The fourth stayed at X238 Y-9 and was missed twice.

Two faults of mine in this round:
- The rotation (pill number + try number) happened to give "quick" three times and "across" never, so the styles were not tried evenly.
- The last softgel was then looked at five more times without a close: four "not where the survey saw it" and one "not recognised in the second look", although the survey found it at the same spot every time. So the second look, not the grip, wasted the last five tries. Not yet explained.

So far no change of aim, depth, direction or timing holds a softgel reliably (all rounds: 3 delivered in about 30 closes). The evidence points to the flat hard pads, not the program.

**By-eye count (the operator's photo, `runs/2026-12-10/bench_photo_after_r3.jpg`):** compartment 2 has 4 round, 3 has 4 red, 4 has 4 tan; no softgel in the tray; nothing in a wrong compartment; agrees with the program's record. Softgels: one on the board lying on the far printed dashed line (which explains the five refused looks: the close-up cannot separate it from the line), three off the plate (far edge rail, gap by the tray's far corner, aluminium bed on the base side). Added to the results files.

## 44. Softgel review and changes for round 4 (10 December, about 23:00 Jetson clock)

The operator asked for a review of earlier softgel picks: was it direction, or how far down the hand goes?

- **All softgel closes in `runs/pills.csv`: 48, of which 5 held** (b6, b13, n1, n1d, r2; three delivered). Days 1 and 2 with the old program (top camera, straight hand, Z95): 3 held in a handful of tries (Bench log.md sections 13 and "Program results tonight").
- **Direction error found.** The hand camera's slant stretches every pill sideways in the picture: round tablets read long/short 1.04 to 1.36 with the "long" side always across the picture. `find_pills` measured direction in the picture, so a softgel (a short oval) often got a wrong direction. Re-measured on the board (new `angle_mm`, from the capsule's own colour mapped to board millimetres): turn used more than 20 degrees off, 0 held of 8; the 3 held since the hand geometry was measured were within 3, 10 and 18 degrees. About 7 closes within 20 degrees also missed, so direction is not the whole story.
- **Height.** Every softgel close so far was at the same height (Z94.5, tips just above the board), as were the early successes (Z95). Height has never been varied for softgels.
- **Changes for round 4 (`wsort.py`, `benchmac.py`):** softgel direction, oval test and middle now come from the board-frame measurement; softgel pick height taken in turn by a batch-wide count of softgel closes (so the styles come round evenly, unlike round 3): usual, 1.5 mm higher, 0.5 mm lower. Recorded per attempt: `softgel_grip`, `lies_board_deg`, `pick_z_used`. Quick lift, deeper and lengthwise were dropped (0 of 5 in round 3).

## 45. Round 4: softgel direction measured on the board, three pick heights (10 December, 23:32 to 23:44 Jetson clock)

Batch **r4-cnn-softgel-board**: fresh board of 16, tray emptied (the operator), learned namer, otherwise as round 2. Position check passed (0.1, -0.5 mm). 716.8 s (126.7 s surveying, 4 surveys), 19 closes, 11 delivered, 1 nudge. Ring camera checked every 3 minutes: no cat.

| Kind | Delivered | Closes | Notes |
|---|---|---|---|
| tan | 4 of 4 | 4 | |
| red | 3 of 4 | 4 | one at X267 Y82 missed once, then refused: needs a turned hand too near the board edge |
| round | 4 of 4 | 6 | one round missed twice with a straight hand, delivered third time |
| softgel | 0 of 4 | 5 | see below |

**Softgels, 5 closes, 0 held:** usual height 0 of 2, 1.5 mm higher 0 of 2, 0.5 mm lower 0 of 1. All five used the direction measured on the board (it differed from the in-picture direction by 52 degrees on the first one, under 10 on the others). One softgel left on the board at X169 Y-4 (pushed to the edge of reach); three no longer seen.

**False "held" readings.** Two softgel closes read -1.1 mm and were treated as "reading failed, assume held" (the rule from the morning: below -1 is a failed reading). The empty-hand reading has drifted from about -0.5 to about -0.9 today, so -1.1 is simply an empty hand. Both were empty trips to the tray; the release check did not count them as delivered, so the totals are right, but compartment 5 was assigned to softgel with nothing in it. To fix: move the "failed reading" line well below the empty reading.

**Conclusion on softgels after four rounds (about 35 closes since the hand geometry was measured, 3 delivered):** aim, depth, direction (picture or board), lift timing, lengthwise grip and pick height have each been varied; none holds a softgel reliably. What is left is the gripper itself: flat, hard pads and one closing force on a smooth, slippery oval.

By-eye count: asked of the operator, pending.
