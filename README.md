# Haro380 pill sorter

A WLKATA Haro380 robot arm that picks pills off a white board and sorts them, by kind, into a five-compartment tray. A small camera on the arm's hand finds and names each pill; the program then picks it up, checks that it is really held, carries it to the compartment for its kind and records every step.

The project is also a measured experiment: every round is timed, every pick attempt is logged with pictures, and the tray is counted by eye afterwards, so that changes to the method can be compared in a report.

## Where it stands (10 December 2026)

Four scored rounds, 16 pills each (4 long tan tablets, 4 red oblong tablets, 4 round pale tablets, 4 yellow softgels):

- Every pill delivered so far went into the correct compartment; none has gone into a wrong one.
- Tablets (tan, red, round) are reliable: 11 or 12 of 12 per round, mostly on the first try.
- Softgels are not: about 3 delivered of 16. The gripper's flat, hard pads squeeze the smooth capsule out. This is the main open problem.
- A round of 16 takes 12 to 15 minutes.

For the current results and open problems, read **`Progress summary.md`** first. It points to everything else.

## What is on the bench

| Part | Notes |
|---|---|
| Arm | WLKATA Haro380, six joints, electric two-finger gripper with orange pads, on the WLKATA platform with a white board |
| Controller | WLKATA E-Box, connected by USB to the Jetson |
| Bench computer | Jetson Nano (Ubuntu, Python 3.8) on the home network at `10.0.0.182`. Runs `bench_server.py`, the only program that talks to the arm and cameras |
| Hand ("wrist") camera | USB camera on the gripper. Finds, names and aims at pills, and reads whether a pill is held |
| Top ("tower") camera | USB camera on a pole, looking down at the board. Used as a second check; it must be lifted off before homing |
| Tray | Black five-compartment tray beside the board |
| Red stop button | On the bench. The only reliable stop |
| Mac | Runs the sorter (`wsort.py`), which drives the arm through the bench server over the network |

## How the pieces fit

```
Mac: wsort.py  --(HTTP, home network)-->  Jetson: bench_server.py  --(USB)-->  E-Box --> arm
     benchmac.py (vision, helpers)                 |
     ml/pill_cnn.py (learned namer)                +--> hand camera, top camera
```

- `bench_server.py` (on the Jetson, in `~/bench`) serves a web page at `http://10.0.0.182:8380/` with the camera views and arm position, and a small web interface for moves, the gripper and camera snapshots. It refuses moves outside the arm's safe reach.
- `wsort.py` (on the Mac) surveys the board, names the pills, plans which can be picked, picks, checks the grip, delivers, retries, and writes the records.
- `benchmac.py` holds the picture processing (finding pills, reading the grip) and the helpers for talking to the bench server.
- `ml/` holds the learned pill namer (a small YOLOv8 classifier) and how it was trained. See `ml/README.md`.

## Setup

### 1. The Mac (runs the sorter)

Needs Python 3.10 or newer (3.12 is what is in use).

```
git clone <this repository's URL>
cd pillbot-haro380
python3 -m venv .venv && source .venv/bin/activate     # optional but tidy
pip install -r requirements.txt
```

Dependencies (also in `requirements.txt`):

| Package | Used for |
|---|---|
| `opencv-python` (4.11) | all picture processing |
| `numpy` (1.26) | all picture processing |
| `scipy` (1.13) | `camcal.py` only: fitting the hand camera's view |
| `ultralytics` (8.4, brings `torch`) | the learned namer, `--namer cnn`. Not needed for `--namer rules` |
| `scikit-learn`, `scikit-image` | only for re-training or evaluating in `ml/` |

The Mac must be on the same home network as the Jetson. Check with:

```
curl http://10.0.0.182:8380/status
```

If the Jetson's address ever changes, change the line `B = "http://10.0.0.182:8380"` near the top of `benchmac.py`.

### 2. The Jetson (runs the bench server)

Already set up. For a fresh one it needs Python 3.8 or newer with `opencv` (4.12 in use), `numpy` (1.24) and `pyserial` (3.4), the E-Box on USB, both cameras on USB, and the programs from `jetson-copy/` placed in `~/bench`.

Logging in: see `login/README.md`. The login key itself is deliberately not in the repo; it stays on the computers that use it.

Start the bench server (on the Jetson):

```
cd ~/bench && nohup python3 bench_server.py > server.log 2>&1 < /dev/null & echo $! > server.pid
```

Stop it with `cd ~/bench && kill $(cat server.pid)`. Nothing else should use the arm or the cameras while it runs.

### 3. Homing the arm

The arm must be homed after every power cycle of the arm or controller, and after any bump.

1. **Lift the top camera tower off.** Homing swings the arm through where the tower stands.
2. Keep clear, hand near the red stop button, then: `curl -X POST http://10.0.0.182:8380/api/raw -d '{"cmd":"home"}'`
3. Put the tower back.

Never restart the controller without homing straight after: a restart alone makes it believe it is at home without moving.

### 4. Calibration (only after a re-home, a bump, or moving a camera)

Settings live in `calibration.json`. The sorter checks the arm's position against the printed cross on the board at the start of every batch and stops if it is more than 6 mm off.

| Script | What it measures |
|---|---|
| `turncal.py` | where the jaws sit relative to the hand's turning centre |
| `camcal.py shoot TAG` then `camcal.py fit TAG` | the hand camera's view of the board (after the camera is moved or re-aimed) |

`Bench log day 3.md`, sections 34 to 37, shows these being used.

## Running a round

Lay the pills out on the white board (not touching each other, away from the edges and the strip nearest the arm's base), empty the tray, unlock movement on the bench page, then on the Mac:

```
python3 wsort.py batch --batch r5-cnn --namer cnn --empty-tray --setup "a few words on what is different this round"
```

| Option | Meaning |
|---|---|
| `--batch NAME` | name for this run; used in every record |
| `--namer rules` or `cnn` | name pills by size-and-colour rules, or by the learned namer |
| `--empty-tray` | the tray was emptied: forget which kind went in which compartment |
| `--setup "..."` | free text stored with the results |
| `--nudge on` or `off` | push crowded pills apart when nothing else can be picked (default on) |
| `--tower on` or `off` | whether the top camera tower is in place (default on; keeps the arm clear of it) |
| `--tower-look shadow` or `off` | also take a top-camera picture after each survey and record how well it agrees |
| `--softgel-grips cycle` or `across` | trial softgel grips, or the original one |
| `--count N` | stop after N attempts |

`python3 wsort.py look --batch NAME` surveys and prints what it sees and plans, without picking. Note that it still moves the arm over the board.

After the round, count the tray by eye (a photo is enough) and add the count to `runs/by_eye_counts.csv` and `Results - confusion tables.md`.

## Safety rules

- The red stop button is the only reliable stop. The Pause button on the web page is not.
- Stay clear of the arm whenever movement is unlocked.
- Home only with the tower lifted off. With the tower on, nothing should go above the travel height (Z200).
- Any bump shifts the arm's zero; re-home and re-check before trusting picks.
- Do not send hand-made moves outside the measured reach (about 172 to 332 mm from the base with the hand straight down).

## Where things are

| Path | What |
|---|---|
| `Progress summary.md` | **start here**: results so far, what was learned, open problems, and where every data file is |
| `Results - confusion tables.md` | which kind ended up where, per round and combined |
| `Bench log.md`, `Bench log day 3.md` | the full diary: every step, measurement and mistake |
| `wsort.py`, `benchmac.py` | the sorter and its vision and helpers |
| `turncal.py`, `camcal.py`, `towerlook.py` | measuring scripts and the top-camera helper |
| `ml/` | learned namer: weights, labels, training and evaluation (`ml/README.md`) |
| `calibration.json`, `tray_map.json` | current settings and which kind is in which compartment |
| `runs/*.csv` | results: batches, pick attempts, tries per pill, moves, position checks, nudges, by-eye counts |
| `runs/<date>/sort/` | pictures of every step of every attempt, and the exact program and settings each batch ran with |
| `jetson-copy/` | the programs as they are on the Jetson |
| `login/` | how to log in to the Jetson (the key is not in the repo) |
| other `.py` files at the top | earlier test and measuring scripts from days 1 and 2 |
