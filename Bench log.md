# WLKATA Haro380 bench log

Started 7 December 2026. Kept for a later report. Times are Jetson clock (CET).
Everything here was observed on the bench unless marked "guess" or "untested".

## 1. The bench

- **Arm:** WLKATA Haro380, six joints, electric pincher with orange pads, on a WLKATA platform with a white board.
- **Controller:** WLKATA E-Box, USB serial on the Jetson at `/dev/serial/by-id/usb-1a86_USB_Serial-if00-port0`, 115200 baud.
- **Computer:** Jetson Nano, hostname `nano`. Home LAN 10.0.0.182, also on Tailscale.
- **Cameras:**
  - Tower: KINGSEN KS2A418 on a pole, looking down at the board. 1280x720.
  - Wrist: "Integrated Camera" on the pincher, tilted by the operator so the jaw tips show at the bottom of its picture. It only delivers frames in MJPG mode; the default YUYV mode hangs.
  - iPad: The operator's iPad on a stand, side view of the whole bench, sent through a web page.
- **People:** The operator is at the bench with the physical red stop.

## 2. How an agent works with the bench

One program on the Jetson owns the arm and the cameras: `~/bench/bench_server.py` (copy beside this log).
Nothing else should open the serial port or the cameras while it runs.

- **Page for people:** `http://<jetson-hostname>:8380/` (or `http://10.0.0.182:8380/`).
- **iPad camera page:** `https://10.0.0.182:8443/ipad` (self-made certificate; Safari warns once).
- **Start it:** on the Jetson, `cd ~/bench && nohup python3 bench_server.py > server.log 2>&1 < /dev/null & echo $! > server.pid`. Stop it with `kill $(cat server.pid)`.
- **Movement lock:** off at every start. Unlock with `POST /api/enable {"on":true}`.

| Call | What it does |
|---|---|
| `GET /status` | Arm state, position, joint angles, camera ages, lock, busy routine, last note |
| `GET /snap/tower.jpg`, `/snap/wrist.jpg`, `/snap/ipad.jpg` | One fresh frame |
| `GET /stream/<camera>` | Live MJPEG |
| `POST /api/move {dx,dy,dz}` or `{x,y,z,a,b,c}` | One straight move, at most 60 mm and 45 degrees |
| `POST /api/moveto {x,y,z,b,c}` | Longer straight move, split into steps, each step checked for arrival |
| `POST /api/rotate {j1}` | Turn the base joint only, at most 30 degrees |
| `POST /api/goto {"to":"park"}` or `"board"` | Park clear of the tower view, or return over the board |
| `POST /api/gripper {"to":"a"}` open, `"b"` close, `"off"` relax, or `{"q":2.5..8}` | Pincher |
| `POST /api/hold` | Pause and lock (untested) |

Every command sent to the arm is appended to `~/bench/commands.log`.
A time lapse is saved to `~/bench/timelapse/<camera>/` at one frame every 2 seconds, and stops by itself if the Jetson has less than 1 GB free.

## 3. What the arm does (learned by testing)

- **Commands that work:** `?` status, `$$` settings, `G01G90X..Y..Z..A..B..C..` straight move, `G09G90X..Y..Z..A..B..C..` joint move, `M67 E0 Q4` open, `M67 E0 Q7.5` close, `M67 E0 Q0` relax.
- **Silent limits:** when a target is out of reach the controller answers `ok` and stops short, with no alarm. Always read the position back.
- **Speed:** a 20 mm move finishes in under 3 seconds at the default speed. No speed command has been sent.
- **Directions:** plus X is away from the base, toward the far edge of the board and the bottles. Plus Y is toward the tray. Plus base rotation turns toward the tray.
- **Tilt (the B value):** minus values tip the jaws outward, away from the base. Plus 20 was not reached. Minus 55 was reached.
- **Park pose:** base joint 40 degrees, hand at X134.7 Y113 Z202. The tower then sees the board.
- **Heights:** with the hand straight down at Z202 the jaw tips are 108 mm above the white board (the operator's ruler). So tips touch the board near Z94.
- **Reach, hand straight down, Z202, Y0:** from X175.5 (inner limit) to X336 (outer limit).
- **Reach, hand tilted 30 degrees, Y0:** X380 at Z202; at X380 the highest Z is 216.4.
- **Reach, hand tilted 42 degrees, Y0:** X388 at Z216.4. This put the jaws over the mouth of the third bottle.
- **Pincher:** opens about 27 mm (guess based on pad width). Settings below Q4 add almost nothing.
- **Homing:** needed again after any power cycle of the arm.

## 4. Camera facts

- **Tower picture to arm position (hand straight down, after the operator raised the tower at about 08:50):**
  X = 235 + (u - 841) / 4.75, Y = (268 - v) / 4.75, where u,v are pixels in the 1280x720 picture. Good to roughly 5 mm. Based on two pushes only.
- **Tower orientation:** right in the picture is plus X, up is plus Y.
- **Wrist camera:** earlier measurements (8 to 9 pixels per mm at Z202) were made before the operator re-aimed it and no longer apply.
- **iPad:** The operator moved it once during the reach test, so its view is not fixed.

## 5. Timeline

- **08:05** Took over. Arm Idle at X257.5 Y0 Z202. Tower view filled by the arm. Wrist camera hung in its default video mode.
- **08:10** Started the bench page (view only), then added locked jog controls.
- **08:15** First moves with the operator at the red stop: pulled the hand back in 20 mm steps. Stopped short at X175.5.
- **08:17** Turned the base 40 degrees toward the tray. Tower view clear. This became the park pose.
- **08:20** Pincher cycled. Confirmed by tilting the hand 55 degrees under the tower camera.
- **08:25** The operator re-aimed the wrist camera so it sees the jaw tips.
- **08:40** Tried to pick a fake chocolate with the hand tilted 30 degrees. Missed: the pads closed slightly above it (the operator's observation). Chocolates are about as wide as the jaw opening.
- **08:48** The operator replaced the chocolates with pills: 5 long tan tablets, 4 round beige tablets, 4 yellow-green softgels, 4 red oblong tablets.
- **08:50** Two push tests with closed jaws 2 mm above the board. Each moved a pill about 35 mm. Used to tie the tower picture to arm positions.
- **08:55** Added the iPad camera page.
- **09:00** The operator set four open bottles on the table beyond the far edge of the platform. New goal: put each pill back in its own bottle, working out which is which without being told.
- **09:05** Reach test toward the bottles (section 3). Time-lapse recording started.

## 6. The bottles (read from the iPad picture)

Left to right as the iPad sees them:

1. Kirkland Vitamin C 1000 mg. Large white bottle, wide mouth, tan tablets visible inside.
2. Tension Headache Relief. Small bottle, red inside.
3. Kirkland Vitamin D3 50 mcg. Medium bottle.
4. Nature's Bounty Vitamin C 500 mg. Green bottle, tablets visible inside.

Which pill goes where is my inference, not confirmed by the operator:
long tan tablets to bottle 1, red tablets to bottle 2, softgels to bottle 3, round beige tablets to bottle 4.

## 7. Open questions

- Can the pincher pick up a pill lying flat? Not tried yet.
- How far are the jaw tips from the point the arm reports, when the hand is tilted? Two estimates disagree.
- Can the arm reach bottles 1, 2 and 4? Only bottle 3 has been reached.
- "Pause" on the page is untested. The red stop is the only proven stop.

## 8. First pill into a bottle (about 09:40)

- **Result:** one round beige tablet picked from the board and released over bottle 4. The tower picture afterwards no longer shows that tablet. Not confirmed that it landed inside the bottle; no camera sees into it.
- **What made the pick work:** hand straight down, jaws open (`Q4`), lowered to Z95, closed (`Q7.5`), lifted. At Z95 the pads reach the board.
- **How I knew it was held:** in the wrist picture after lifting, the pads stayed apart with the tablet between them. On a miss the pads close completely.
- **Aim:** the tablet has to sit within a few millimetres of the centre between the pads. At C=0 the jaws open along Y.
- **Tower picture to arm position, corrected:** X = 241 + (u - 841) / 4.75, Y = (305 - v) / 4.75. The earlier Y offset (268) was 8 mm out; the wrist picture at Z125 showed the tablet off-centre and I corrected from that.
- **Carry route that worked:** lift to Z202, straight to X300 Y0, tilt to 42 degrees while rising to Z216, out to X385, then turn the base joint. Base joint 0 degrees is over bottle 3; plus 6 degrees is over bottle 4.
- **Release:** open the jaws. Return by turning back to 0 degrees, pulling in to X300, then Park.

## 9. Attempt tally

| # | Target | Method | Outcome |
|---|---|---|---|
| 1 | Fake chocolate | Tilted 30 degrees, Z89 | Miss. Pads closed slightly above it. |
| 2 | Round tablet | Straight down, Z95, sideways aim 8 mm out | Miss. One pad nudged the tablet 5 mm. |
| 3 | Round tablet | Straight down, Z95, aim corrected | Picked, carried, released over bottle 4. |

## 10. Things that went wrong, and what they taught

- **Pushing as a measuring method was unreliable.** Softgels squirt sideways or stick to the pads; one rode along on the pincher and dropped off somewhere else. A long tablet spun instead of sliding. Only round tablets pushed cleanly.
- **The operator raised the tower camera between two of my pushes**, so numbers from before and after did not agree until I noticed the picture had changed scale.
- **Sideways moves at full stretch were refused** because holding X fixed while changing Y asks for more reach. Turning the base joint keeps the same reach and works.
- **The pill finder** mistakes the printed cross for a softgel and loses round tablets that sit on a printed dashed line.

## 11. Correction: the bottle drops missed (about 10:05 to 10:35)

- **Section 8 was wrong about the first drop.** The operator watched: every pill I released near the bottles missed. He returned them to the board by hand each time. I could not tell from my cameras.
- **Why I was fooled:** the iPad looks at the bottles from the front and above. From there, jaws that are high up and well past a bottle line up with its mouth in the picture exactly like jaws that are low and over it. The operator warned about this twice before I understood it.
- **The underlying fact I had wrong:** when the hand tilts, the arm's reported point stays put and the jaw tips swing outward and upward by a lot. A tower picture with the hand tilted 55 degrees shows the tips more than 90 mm outward of the reported point. So my "drop poses" (tilt 55, radius 389.5) held the pills far past the bottles and far above them.
- **Not yet measured:** the exact length from the reported point to the tips. A set-down test for this was started and its pick missed.
- **Picture scale fixed:** the tower picture is 4.1 pixels per mm, not 4.75. New mapping: X = 246.3 + (u - 866) / 4.1, Y = (317.1 - v) / 4.1.
- **The wrist camera looks back under the hand.** At Z202 the ground it shows next to the jaw tips is about 100 mm nearer the base than the tips are.
- **Turning the hand (C) moves the jaws sideways** by roughly 8 mm, so the jaws are not centred on the turning axis. Picks now keep C at 0; every pill fits the 27 mm opening without turning.

## 12. The automatic sorter, first version

- Files on the Jetson: `~/bench/sorter.py` (the loop), `~/bench/vision.py` (finds and names pills, checks the grip), copies beside this log.
- Loop: park, photograph the board, choose the most isolated reachable pill, pick it, check through the wrist camera that the pads stayed apart, carry, release.
- **Works:** finding and naming the four kinds from the tower picture; picking with the hand straight down; knowing whether something is held (pads stay apart by more than 100 pixels).
- **Does not work yet:** the drop position. Also no check that a pill went into a bottle.
- Speed so far: about 10 to 14 seconds for a missed pick, about 21 seconds for a pick and carry.

## 13. Attempt tally (replaces section 9)

| # | Target | Who | Pick | Drop |
|---|---|---|---|---|
| 1 | Fake chocolate | me, by hand | miss | - |
| 2 | Round tablet | me, by hand | miss | - |
| 3 | Round tablet | me, by hand | held | missed bottle 4 |
| 4 | Round tablet | sorter | miss (scale error) | - |
| 5 | Long tan tablet | sorter | miss (hand turned) | - |
| 6 | Red tablet | sorter | miss (hand turned) | - |
| 7 | Softgel | sorter | held | missed bottle 3 |
| 8 | Red tablet | sorter | miss (hand turned) | - |
| 9 | Long tan tablet | sorter | held | missed bottle 1 |
| 10 | Long tan tablet | sorter | miss (hand turned) | - |
| 11 | Long tan tablet | sorter | miss (hand turned) | - |
| 12 | Long tan tablet | set-down test | miss | - |

Picks: 3 held of 12. Drops into a bottle: 0 of 3.

## 14. Overnight, 7 December (about 10:40 to 12:10 Jetson clock)

The operator's brief for the night: work alone, practise placing pills by hand first, only then run the program on the last few pills, and be very confident.

### What changed physically
- **The arm got stuck once.** A calibration script asked for a point past the arm's reach with the hand straight down (X345 when the limit is X336). The controller answered `ok`, then crept sideways at about 6 mm a minute in a state it would not leave. Pause slowed it (state `Hold:1`) but did not stop it; resume, `o117` and a reset character did nothing.
- **Recovery hit the tower.** The only cure was `o100` (controller restart) and `o105=8` (homing). Homing swings the base joint about 130 degrees toward the tower side with the arm part folded, and the arm struck the camera tower. The operator took the tower off; I homed twice more with it off (once from the folded park pose) and logged the sweep. He then refitted and re-centred the tower.
- **Homing facts:** base joint to about -130 degrees, shoulder -46, elbow +46, wrist rolls +138 and -138, then back to zero, about 10 seconds. From any start the hand passes low over the tower's mount. **Homing is not safe with the tower on its mount.**
- **A restart alone makes the controller believe it is at home without moving.** Never restart without homing.
- **Every bump shifts the arm's zero by about 8 mm.** After the re-home the hand landed 9 mm further out than before; after the pads dragged bottle 3 it moved another 8 mm; after the pads dipped into bottle 1's mouth, another 8 mm. Each time picking failed until the offset was found again.
- **I moved bottle 3.** While searching for its mouth the pads went into it and dragged the bottle a few centimetres. Nothing fell over. Bottle 3 now stands further out than the others.
- **The operator re-aimed the wrist camera once more** after the homing trouble; the jaws sit about a tenth of the picture further left than before.

### Guards added
- **Reach check in the bench program** before every straight move: radius 172 mm to (332 + 1.47 x tilt, at most 384) mm, height at most 206 + 0.6 x tilt, only tilts from 0 to 55 degrees. A refused move never reaches the controller.
- **Recovery commands** on `POST /api/raw`: `stop`, `status`, `settings`, `restart`, `home`. Not for unattended use while the tower is on.

### What I learned about seeing
- **The tower picture to arm map must be measured, not assumed.** Method that works: carry one round tablet to a grid of known arm positions, set it down, park, photograph, pick it up again from the same spot. Fit a straight-line map from the pairs (`fitmap.py`, saved in `tower_map.json`). Scale came out at 4.35 to 4.42 pixels per mm.
- **That method has a built-in bias:** the tablet sits wherever in the pads it was first gripped, so the whole map is offset by that amount. A wrist picture at the bottom of a pick shows it directly. The offset lives in `tower_map.json` as `shift` and is now corrected automatically (see the sorter below).
- **Jaw tips when tilted:** set-down tests at 20, 30, 35 and 40 degrees put the tablet 34, 46, 56 and 62 mm outward of the arm's reported point. That fits a length of about 97 mm from the reported point to the tips.
- **The iPad cannot place the hand over a bottle.** Steering the pads onto a mouth in the iPad picture puts them somewhere on the line of sight, and they stay on that pixel all the way down into the mouth with nothing hiding them. That is how bottle 3 got dragged.
- **The wrist camera can, with the hand tilted 30 degrees.** At that tilt it looks straight down past the tips. A reference run (tablet set down under the tips, then photographed from 0 to 110 mm above) shows a target directly under the tips always appears in the same column (about pixel 610 across), and its height in the picture tells the height above it. From 20 cm up it shows every bottle mouth and what is inside.
- **Bottle contents, seen through the mouths:** bottle 1 long tan tablets, bottle 2 red tablets, bottle 3 gold softgels, bottle 4 (green glass) round pale tablets. This confirms the label reading in section 6.
- **Heights by eye were unreliable.** Three different by-eye estimates of height above a bottle disagreed by a factor of three. Sliding the hand 15 mm sideways and matching the two pictures by software gave consistent numbers on textured scenes, and nonsense over the plain white board.

### Drop poses (arm point x, y, z; hand tilt; all checked through the wrist camera)
| Bottle | Pill | Pose | Tilt | Note |
|---|---|---|---|---|
| 1 Kirkland C 1000 | long tan | 357.5, -95.4, 222 | 30 | Rim is so tall this is 2 mm under the height limit |
| 2 Tension Headache | red | 343.8, -16.2, 147 | 30 | |
| 3 Kirkland D3 | softgel | 380.2, 34.7, 190 | 45 | Out of reach at 30 degrees after I dragged it |
| 4 green C 500 | round pale | 332.9, 163.8, 150 | 30 | |

These hold only while the bottles stay exactly where they are and the arm's zero does not shift.

### The sorter as it stands (`sorter.py`, `vision.py` on the Jetson; copies in `jetson-copy/`)
- Looks from the park pose, names each pill, splits red pills from pale ones they touch, ignores printed lines.
- Chooses a jaw direction (unturned or turned 90 degrees) in which the pill fits the 27 mm opening and no neighbour is under the pads.
- Picks with the hand straight down at Z95, lifts, and reads the pad gap from the wrist picture.
- **Checks the grip matches the pill it aimed for** (gap width range per kind, and red or not red). If not, it sets the pill back down and leaves it. Added after the mistake below.
- Carries to the bottle pose, lowers, lets go, retreats, parks.
- **Checks the table:** compares the iPad picture before and after for a new pale spot on the dark table.
- **Corrects its own aim:** after a miss the next tries use offsets of 8 and 6 mm each way; the first that works is saved.
- Run it: `cd ~/bench && python3 sorter.py` (add `--count N`, `--only tan`, or `--look`). Movement must be unlocked on the page first.

### Program results tonight
| Time | Aimed at | Picked | Went to | Table check |
|---|---|---|---|---|
| 11:59 | round | round | bottle 4 | clean |
| 12:01 | tan | tan | bottle 1 | clean |
| 12:04 | softgel | softgel | bottle 3 | clean |
| 12:05 | red (hand turned) | **a round tablet lying against it** | **bottle 2, the wrong bottle** | clean |
| 12:06 | red | red | bottle 2 | clean |

- **One pill is in the wrong bottle:** a round pale tablet is in the Tension Headache bottle. The grip picture shows a 343 pixel gap and not red; a red tablet reads about 241 and red. The grip check written straight afterwards refuses exactly this case.
- "Clean" means no new pale spot on the table. No camera can see inside a bottle after the drop, so none of these is proven to be inside.
- Cycle time is 24 to 28 seconds per delivered pill.
- Practice picks (pick, check, set back down) before the bottle work: 9 held of 10 before the re-home, 9 of 10 after recalibrating.

### Left on the board
Six or more pills remain, all in the half of the board nearest the arm's base (X under 172 mm) or cut off by the picture edge. With the hand straight down the arm cannot reach closer than about 175 mm, and I did not probe that limit again because an out-of-reach target is what got the arm stuck.

### Not done
- No check that a pill is inside a bottle.
- Movements are not yet faster or smoother; every move still stops and settles.
- The turned-hand offset has not been re-measured since the re-home.
- The pause button is now known to be unreliable in the stuck state.

## 15. Day two: sorting into the black tray (7 December, midday)

The operator asked for the pills to be sorted into the black tray on the plus-Y side of the board instead of the bottles.

**Finding the tray.** The tower camera does not see the tray. I slid the hand along it at Y150, Z140, in 5 mm steps and recorded how bright the spot under the jaw tips was in the wrist picture. The pattern repeats every 45 mm, so the divider walls are 45 mm apart. Compartment centres are at X 67, 112, 157, 202 and 247. The first test drop showed my count was off by one compartment (I thought X247 was the fourth; it is the fifth), and that Y150 is toward the board side, so drops now go to Y158. The tray is sorted as: long tan X112 (second compartment from the base), red X157, round X202, softgel X247. The hand goes straight down to Z122 and lets go inside the compartment. Run with `python3 sorter.py --trays`.

**Arm model.** Recorded joints at 17 poses and fitted a model that is exact to 0.1 degree: shoulder link 135.9 mm, forearm 205.6 mm, hand 40.9 mm from the wrist pitch joint to the reported point, jaw tips a further 97.5 mm. Joints 2 + 3 + 5 always add up to the B angle. The controller's `$154=8` is the cause of the 175 mm inner limit: joint 5 stops at plus 8 degrees. `arm_joints()` in bench_server.py and sorter.py gives joints 2, 3 and 5 for any hand position.

**Reaching pills near the base.** With the hand tilted inward (B plus 30, jaws pointing back toward the base) the tips land 49 mm closer to the base than the reported point, and joint 5 stays inside its limit as long as the hand is low (Z100 or less). This brings the nearest pickable pill from 177 mm to about 112 mm from the base. The server now allows inward tilt to 40 degrees where the model says the joints stay inside angles already reached. First trial gripped a red tablet at X152. Sequence: straight down to Z100 at 190 mm or more from the base, tilt, slide in, lower to Z84.4, close, lift, slide out, stand up, check grip at Z150.

**Jaws turned to the pill's own angle.** Long pills lying diagonally are now picked with the hand turned to match, not only at 0 or 90 degrees.

**Mistakes and near misses today.**
- The grip check read a held red tablet as a miss, three times today and twice overnight (found on re-reading the saved pictures). A red tablet held low in the pads is nearly the same colour as the orange pads and joined the two pads into one. Fixed: when the normal reading fails, read again counting only true pad orange (hue 2 and up). Checked against all 60-odd saved grip pictures; only the red-tablet cases change.
- A missed pick shoves the pill, and the program then chased one red tablet across the board for six tries, changing its aim offset each time. The saved aim pictures show the pill was 3 to 12 mm off under the hand and often lying diagonally while the jaws were square.
- Added a last-moment aim correction from the wrist camera (pill moves 14.8 px per mm sideways, 12.7 px per mm forward at Z125). Not proven: the one pick that used it still missed.
- **The wrist camera was knocked** during tilted picks at Y about minus 82, close to the tower pole. After that the pads are no longer in its picture, so the grip check reads every pick as a miss (seven false or real misses on one round tablet). Tilted picks are now kept to Y minus 60 or more. The camera needs re-aiming by hand before any more runs.

**Tally today.** 27 pick attempts, 5 pills carried to the tray (softgel, round, long tan, red, long tan), about 21 to 24 seconds each. The iPad shows the softgel, the red and one tan in their compartments. The round tablet and the second tan are not visible from the iPad (the near wall hides part of each floor), so they are not confirmed.

**The operator's direction for what comes next.** Try finding the tray by touch ("resistance tapping"). Then focus on speed, and track progress over time.

**Later the same day.** The operator's observations: the hand does not know how to turn and still end up centred over the pill, and the tray drops are broad rather than placed. Both are right. The turned-hand offset in use was measured once, at 90 degrees only, before the arm was re-homed; and every pill of a kind is released from one fixed point 28 mm above board level. Started `rotcal3.py` to measure the jaw offset at five headings using the tower camera (the wrist camera no longer shows the jaws). It could not start: two tilted picks in a row closed on nothing and left the pill untouched, at a heading where tilted picks worked before the wrist camera was knocked. The pincher opens and closes (checked on the iPad). Most likely the same knock shifted the arm's zero again, as each earlier bump did. Stopped with the arm parked and locked.

**After the operator re-aimed the wrist camera.** Still no pick succeeded. What was tried, in order:
- Two more tilted picks at heading 0 closed on nothing. The tower camera showed the pill had not moved at all.
- Swept the closed, tilted jaws outward past the same pill thirteen times, at heights from Z84.4 down to Z78 and 9 mm to either side. The pill never moved. (For a while I suspected the tower picture was frozen; it was not. The iPad view confirmed the pill stayed put. The tower picture only covers Y minus 95 to plus 76 of the board, so the iPad shows pills the tower cannot.)
- `zcal.py`: with the hand straight down and jaws shut, swept toward a long tan tablet at decreasing heights. Nothing at Z99 or Z96; a 5 mm nudge at Z93. This morning the tips touched the board at Z94. They now ride about 6.5 mm higher than reported, so the arm's joints slipped in the knock near the tower pole. Picks at the old Z95 were closing above the thinner pills.
- Lowered the pick height to Z88.5 (tilted: Z75.4; server floor limit lowered from 76 to 70). The next tilted pick still left the pill untouched, so the error is not only in height.
- The wrist camera's aim is not stable. With the hand upright at Z98 the pads were at the bottom of its picture; a few minutes and several tilted moves later, upright at Z150, the pads were out of the picture and it was looking back toward the base. The mount appears loose and swings when the hand tilts.

**State at stop.** Arm parked and locked. Tray holds the same five pills. The arm's zero is off by an unknown amount in more than one joint, and the wrist camera cannot be relied on. Both need hands: a re-home with the tower lifted off, and a tightened camera mount.

**Lesson for the report.** One light contact near the tower pole cost the whole afternoon: it moved a camera and shifted the arm's zero, and the program had no way to notice either. A sorter that runs without an agent needs a self-check it can run by itself, for example touching a known mark on the board and comparing with the tower camera, before it trusts its own aim.
