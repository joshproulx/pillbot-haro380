#!/usr/bin/env python3
"""Pill sorter that uses only the wrist camera. Runs on the Mac and drives the bench page.

    wsort.py look                                   photograph the board from ten stops, list every pill; no contact
    wsort.py batch --batch NAME [--count N]         survey, then pick and deliver every pill it can reach, with timings
    wsort.py one X Y KIND [--batch NAME]            pick the pill lying near board position X Y, deliver it as KIND

One pill: stop 58 mm outward of it at Z200 so it sits mid-picture, read where it is, which way it lies, what kind it
is and whether the fingers have room; go over it with the hand turned so the pads close across its narrow width,
lower to Z95, close, lift to Z150, read how far apart the pads are held. Held: rise, carry around the base to the compartment in tray_map.json, lower to its release height, open.
Not held: lower to Z96 and open there. Every step is timed and written to runs/moves.csv; every pill to runs/pills.csv.
"""
import argparse, csv, datetime, json, math, os, sys, time
import cv2
import numpy as np
import benchmac as M

CET = datetime.timezone(datetime.timedelta(hours=1))   # the bench log uses the Jetson clock

HERE = os.path.dirname(os.path.abspath(__file__))
TRAY_FILE = os.path.join(HERE, "tray_map.json")
TRAY = json.load(open(TRAY_FILE))
KINDS = ("tan", "red", "round", "softgel")
SLOT_ORDER = (2, 3, 1, 4, 0)      # hand out the middle compartments first; an end one stays empty
# The camera tower is back on the bench (10 December). With it on: never home, never go above Z200, and keep the
# hand away from the pole on the minus-Y side of the board. "--tower off" lifts the Y limit only.
TOWER = {"on": True, "min_hand_y": -95.0}


def slot_for(kind, assign=True):
    """Compartment for this kind. The first pill of a kind takes the next free compartment, and the choice is
    written to tray_map.json so later pills, and later runs, go straight there."""
    for sl in TRAY["slots"]:
        if sl["kind"] == kind:
            return sl
    if not assign:
        return None
    for i in SLOT_ORDER:
        if TRAY["slots"][i]["kind"] is None:
            TRAY["slots"][i]["kind"] = kind
            TRAY["slots"][i]["assigned"] = datetime.datetime.now(CET).strftime("%Y-%m-%d %H:%M:%S")
            json.dump(TRAY, open(TRAY_FILE, "w"), indent=1)
            print("        first %s: it gets compartment %d (X%.1f)" % (kind, i + 1, TRAY["slots"][i]["x"]), flush=True)
            return TRAY["slots"][i]
    return None


def append_csv(path, row):
    """Add a row; if the row has columns the file lacks, rewrite the file with the wider heading."""
    old, head = [], []
    if os.path.exists(path):
        with open(path, newline="") as f:
            r = csv.DictReader(f); head = list(r.fieldnames or []); old = list(r)
    extra = [k for k in row if k not in head]
    if extra and head:
        with open(path, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=head + extra, restval=""); w.writeheader(); w.writerows(old)
    with open(path, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=head + extra, restval="")
        if not head:
            w.writeheader()
        w.writerow(row)
PICK_Z, AIM_Z, AIM2_Z, CHECK_Z, TRAVEL_Z = 94.5, 125.0, 110.0, 150.0, 200.0
JAW_Y = 6.2          # the jaws sit this far to the minus-Y side of the hand's axis (hand unturned)
HELD_MM = 1.2        # pads held further apart than this after lifting = something is held (a softgel reads 1.4 to 2.1)
JAW_D = (-4.3, -3.4)  # jaw point from the hand's turning centre, hand unturned: (toward +X, toward +Y), measured with turncal.py
DEEP_MM = {"softgel": 0.0}   # extra mm along the hand's forward direction, by kind (see pick)
# Round 3 (10 December): softgel grips to compare, taken in turn (pill number + try number), so each softgel meets
# each style. across = pads across its width (as before); quick = the same but lifted 0.35 s after closing instead of
# 1.2 s (the pictures show the softgel still between the pads at 1.2 s and gone after the lift: less time squeezed);
# lengthwise = pads on the two ends of the oval; deep3 = across, hand 3 mm further forward.
SOFTGEL_STYLES = ["board", "board-high", "board-low"]
# Round 4: review of all 48 softgel closes on record. The slanted camera stretches every pill sideways in the picture
# (a round tablet reads about 1.17 wide to 1 tall), so a short oval got the wrong direction: in the 8 closes where the
# turn used was more than 20 degrees from the direction measured on the board, none held; the 3 held were all within
# 18 degrees. So softgels now take their direction and middle from the board-frame measurement of their own colour
# (benchmac.find_pills: angle_mm, core_dx, core_dy), and the styles compare pick height: board = usual height,
# board-high = 1.5 mm higher, board-low = 0.5 mm lower. Taken in turn by a count of softgel closes in the batch.
SOFTGEL_DZ = {"board-high": 1.5, "board-low": -0.5}
SOFTGEL_CLOSES = [0]
SOFTGEL_CYCLE = True
NUDGE = True         # push crowded pills apart when nothing else can be picked (--nudge off to compare without)
SETUP = ""
NAMER = None         # set by --namer cnn: the learned pill namer in ml/ (trained on Z200 pictures only)
CNN_MIN_CONF = 0.8


def find_named(img):
    """Pills in a Z200 picture, named by the size-and-colour rules or, with --namer cnn, by the learned namer.
    Each pill keeps both names: kind_rules always, kind_cnn and cnn_conf when the learned namer ran. 'kind' is the one
    in force. With the learned namer, 'bg' (not a pill) and anything under 0.8 confidence count as not recognised."""
    pills = M.find_pills(img)
    for p in pills:
        p["kind_rules"] = p["kind"]
    if NAMER:
        NAMER.name(img, pills)
        for p in pills:
            if "kind_cnn" in p:
                p["kind"] = p["kind_cnn"] if p["kind_cnn"] in KINDS and p["cnn_conf"] >= CNN_MIN_CONF else "unknown"
    return pills


class Run:
    """Timing and files for one pill."""

    def __init__(self, batch, kind, outdir):
        self.batch, self.kind, self.dir = batch, kind, outdir
        self.t0, self.last, self.steps = time.time(), time.time(), []
        self.id = datetime.datetime.now(CET).strftime("%Y%m%d-%H%M%S")
        os.makedirs(outdir, exist_ok=True)

    def step(self, name, **info):
        now = time.time()
        self.steps.append({"step": name, "start_s": round(self.last - self.t0, 2), "end_s": round(now - self.t0, 2),
                           "clock_end": datetime.datetime.now(CET).strftime("%H:%M:%S"), **info})
        print("%6.1f s  %-22s %s" % (now - self.t0, name, info or ""), flush=True)
        self.last = now

    def snap(self, tag):
        return M.snap(os.path.join(self.dir, "%s_%s.jpg" % (self.id, tag)))

    def save(self, row):
        json.dump({"pill": row, "steps": self.steps}, open(os.path.join(self.dir, self.id + ".json"), "w"), indent=1)
        runs = os.path.join(HERE, "runs")
        new = not os.path.exists(os.path.join(runs, "moves.csv"))
        with open(os.path.join(runs, "moves.csv"), "a", newline="") as f:
            w = csv.writer(f)
            if new:
                w.writerow(["batch", "pill_id", "kind", "step", "start_s", "end_s", "seconds", "clock_end"])
            for s in self.steps:
                w.writerow([self.batch, self.id, self.kind, s["step"], s["start_s"], s["end_s"], round(s["end_s"] - s["start_s"], 2), s["clock_end"]])
        append_csv(os.path.join(runs, "pills.csv"), row)


def grip(to, wait=1.0):
    r = M.api("/api/gripper", {"to": to})
    if not r.get("ok"):
        raise SystemExit("gripper refused: %s" % r.get("message"))
    time.sleep(wait)


def here():
    return M.status()["arm"]["cartesian"][:3]


def carry(x, y, z=TRAVEL_Z):
    """Move at travel height around the base: angle and distance from the base change together, in steps of at most
    20 degrees, so the path never cuts inside the arm's inner reach the way a straight line can."""
    cx, cy, _ = here()
    a0, a1, r0, r1 = math.atan2(cy, cx), math.atan2(y, x), math.hypot(cx, cy), math.hypot(x, y)
    n = max(1, int(math.ceil(abs(math.degrees(a1 - a0)) / 20.0)))
    for i in range(1, n + 1):
        a, r = a0 + (a1 - a0) * i / n, r0 + (r1 - r0) * i / n
        M.moveto(x=round(r * math.cos(a), 2), y=round(r * math.sin(a), 2), z=z)


# ---- Self-calibration without homing (10 December, after the bump) ----
# Reference, taken at the rest position before the bump, when picks at Z95 were still right: the printed cross showed
# at pixel (755.2, 349.5) and the dashed line 269.3 px below it.
REF = {"cross": (755.2, 349.5), "line_gap": 269.3}     # cross place is re-set below from the camera's aim
CAL_FILE = os.path.join(HERE, "calibration.json")
CAL = {"land_fwd": 0.0, "arm_dx": 0.0, "arm_dy": 0.0, "dz": 0.0, "aim_du": 1.0, "aim_dv": 27.0, "aim_checked": False}
if os.path.exists(CAL_FILE):
    CAL.update(json.load(open(CAL_FILE)))
M.CAM_DU, M.CAM_DV = CAL["aim_du"], CAL["aim_dv"]
M.CAM_H = CAL.get("cam_h")
# The cross's place in the rest picture moves with the camera's aim: (755.2, 349.5) was with aim (1, 27).
REF["cross"] = (754.2 + CAL["aim_du"], 322.5 + CAL["aim_dv"])


def land(r):
    """How far outward (mm, along the line from the base) the jaws must be shifted for a pill at distance r from the
    base. Since the bump the error between where a picture says a pill is and where the jaws come down changes with
    reach. Read off the red-tablet aim checks: straight-line between the measured distances, flat beyond them."""
    pts = sorted(CAL.get("aim_samples", []))
    if not pts:
        return 0.0
    if r <= pts[0][0]:
        return pts[0][1]
    for (r0, e0), (r1, e1) in zip(pts, pts[1:]):
        if r <= r1:
            return e0 + (e1 - e0) * (r - r0) / max(1e-6, r1 - r0)
    return pts[-1][1]


def add_sample(r, e):
    """Keep one reading per 15 mm of reach; a new one near an old one is averaged with it."""
    pts = CAL.setdefault("aim_samples", [])
    for q in pts:
        if abs(q[0] - r) < 15:
            q[0], q[1] = round((q[0] + r) / 2, 1), round((q[1] + e) / 2, 2); return
    pts.append([round(r, 1), round(e, 2)])


def save_cal():
    M.CAM_DU, M.CAM_DV = CAL["aim_du"], CAL["aim_dv"]
    json.dump(CAL, open(CAL_FILE, "w"), indent=1)


def low(z):
    """Height to command so that the jaws are truly at z."""
    return round(z + CAL["dz"], 1)


def marks(img):
    """Cross pixel and the gap in px from the cross down to the dashed line, or None if either is hidden."""
    c = M.find_cross(img, bottom=720)
    if not c:
        return None
    g = cv2.cvtColor(cv2.GaussianBlur(img, (3, 3), 0), cv2.COLOR_BGR2GRAY).astype("float32")
    d = (np.roll(g, 8, 0) + np.roll(g, -8, 0)) / 2 - g
    sc = (d[:, 400:820] > 6).mean(axis=1); sc[:int(c[1]) + 150] = 0; sc[-12:] = 0
    r = int(np.argmax(sc))
    if sc[r] < 0.5:
        return None
    w = sc[r - 6:r + 7]
    return c, float((np.arange(r - 6, r + 7) * w).sum() / w.sum()) - c[1]


def poscheck(outdir, tag):
    """Before each round, at the rest position: where do the printed cross and dashed line show, and how far apart?
    Where the cross shows gives how far the arm's true position is from what it reports (used for the tray).
    The gap between cross and line grows as the camera gets nearer the board, so it gives the true height (used for
    every low move). Nothing is touched. If pills hide the marks, the last values stay in use."""
    carry(M.HOME[0], M.HOME[1]); M.moveto(c=0.0); time.sleep(1.0)
    shots = [M.snap(os.path.join(outdir, "%s_poscheck_%d.jpg" % (tag, i))) for i in range(3)]
    got = [m for m in (marks(im) for im in shots) if m]
    # The cross alone, wherever it is in the picture: if it shows more than 6 mm from its place, the arm's zero has
    # slipped and nothing after this can be trusted. (b14 and b15 ran on an arm that had slipped 28 mm in b13: the
    # line was out of the picture, so the check said "marks not found, keeping the last values" and carried on.)
    xs = [c for c in (M.find_cross(im, bottom=720) for im in shots) if c]
    if xs:
        cu, cv_ = float(np.median([c[0] for c in xs])), float(np.median([c[1] for c in xs]))
        off = math.hypot((cu - REF["cross"][0]) / 7.70, (cv_ - REF["cross"][1]) / 7.03)
        if off > 6.0:
            append_csv(os.path.join(HERE, "runs", "position_checks.csv"), {"when": datetime.datetime.now(CET).strftime("%Y-%m-%d %H:%M:%S"), "tag": tag,
                       "marks_found": "SLIPPED", "cross_u": round(cu, 1), "cross_v": round(cv_, 1)})
            raise SystemExit("STOP: the printed cross shows %.0f mm from its place at rest (picture point %.0f, %.0f; should be %.0f, %.0f). "
                             "The arm's zero has slipped. Nothing was picked." % (off, cu, cv_, REF["cross"][0], REF["cross"][1]))
    ok = len(got) >= 2
    if ok:
        u, v, gap = (float(np.median([m[0][0] for m in got])), float(np.median([m[0][1] for m in got])), float(np.median([m[1] for m in got])))
        dx, dy, dz = (REF["cross"][1] - v) / 7.03, -(u - REF["cross"][0]) / 7.70, 158.5 * (1.0 - REF["line_gap"] / gap)
        ok = abs(dx) < 25 and abs(dy) < 25 and abs(dz) < 8
        if abs(dz) < 2.5:
            dz = 0.0        # the height reading is only good to about 2.5 mm (it read -1.5 on an untouched arm on 10 December): below that, treat the height as right
    if ok:
        CAL.update(arm_dx=round(dx, 1), arm_dy=round(dy, 1), dz=round(dz, 1)); save_cal()
    append_csv(os.path.join(HERE, "runs", "position_checks.csv"), {"when": datetime.datetime.now(CET).strftime("%Y-%m-%d %H:%M:%S"), "tag": tag,
               "marks_found": ok, "cross_u": round(u, 1) if got else "", "cross_v": round(v, 1) if got else "", "line_gap_px": round(gap, 1) if got else "",
               "arm_dx_mm": CAL["arm_dx"], "arm_dy_mm": CAL["arm_dy"], "height_low_by_mm": CAL["dz"]})
    print("position check: marks %s. Arm reports %.1f mm more X and %.1f mm more Y than true; hand is %.1f mm lower than reported" % (
        "found" if ok else "NOT found, keeping the last values", CAL["arm_dx"], CAL["arm_dy"], CAL["dz"]), flush=True)
    return ok


def aim_bias():
    """Standing aim correction, both directions on the board: the average of what the last close checks (red and tan)
    asked for. Pills picked without a close check get it too."""
    fixes = CAL.get("aim_fixes", [])[-8:]
    return (sum(f[0] for f in fixes) / len(fixes), sum(f[1] for f in fixes) / len(fixes)) if fixes else (0.0, 0.0)


def hand_spot(x, y, c, deep=0.0):
    """Where the arm must be told to go so the jaws close on board point (x, y) with the hand turned to c.
    Turned hand, measured 10 December (turncal.py): plus C turns the hand anticlockwise seen from above, and the jaw
    point sits JAW_D from the turning centre. Written so a straight hand goes where it always went."""
    bx, by = aim_bias()
    co, si = math.cos(math.radians(c)), math.sin(math.radians(c))
    return (x + bx + JAW_D[0] - (JAW_D[0] * co - JAW_D[1] * si) + deep * co,
            y + by + JAW_Y + JAW_D[1] - (JAW_D[0] * si + JAW_D[1] * co) + deep * si)


def grip_point(p, turns):
    """Where on the pill to close. Normally its middle. A long tablet whose middle cannot be gripped because of the
    arm's nearest reach, a board edge or the pole side is gripped up to 6 mm along its length instead, whichever way
    makes it possible. Returns (x, y, mm off the middle)."""
    def can(x, y):
        g = dict(p, x=x, y=y)
        return any(REACH[0] <= math.hypot(*hand_spot(x, y, c)) <= REACH[1] and edge_ok(g, c) and pole_ok(hand_spot(x, y, c)[1], c) for c in turns)
    if p["kind"] in ("red", "tan") and p["long"] > 1.3 * p["short"] and not can(p["x"], p["y"]):
        t = math.radians(turns[0]); ax, ay = math.cos(t), math.sin(t)      # the tablet's long direction on the board
        for s in (1.5, -1.5, 3.0, -3.0, 4.5, -4.5, 6.0, -6.0):
            if can(p["x"] + s * ax, p["y"] + s * ay):
                return p["x"] + s * ax, p["y"] + s * ay, s
    return p["x"], p["y"], 0.0


def _jaws_clear(x, y, d, pills, margin=2.0):
    """True if the closed jaws, centred on (x, y) with the fingers in line with direction d, touch none of pills.
    Closed, the jaws cover about 11 mm either way along the fingers' line and 5 mm either way across it."""
    for along in (-11.0, -5.5, 0.0, 5.5, 11.0):
        for across in (-5.0, 0.0, 5.0):
            fx, fy = x + along * d[0] - across * d[1], y + along * d[1] + across * d[0]
            if any(_capsule_gap(fx, fy, q) < margin for q in pills):
                return False
    return True


NUDGE_MM = 16.0


def plan_nudge(p, pills):
    """A push that moves crowded pill p away from its nearest neighbour: closed jaws come down in free space behind
    it and slide it NUDGE_MM along the board. Returns the plan, or None if no direction is free.
    Tried in 30 degree steps; the direction that leads most directly away from the neighbour wins."""
    solid = [q for q in pills if q is not p and in_the_way(q)]
    if not solid:
        return None
    nb = min(solid, key=lambda q: math.hypot(q["x"] - p["x"], q["y"] - p["y"]))
    dist = math.hypot(p["x"] - nb["x"], p["y"] - nb["y"]) or 1.0
    ux, uy = (p["x"] - nb["x"]) / dist, (p["y"] - nb["y"]) / dist
    best = None
    for deg in range(0, 360, 30):
        d = (math.cos(math.radians(deg)), math.sin(math.radians(deg)))
        away = d[0] * ux + d[1] * uy
        if away < -0.1:
            continue
        sx, sy = p["x"] - 20.0 * d[0], p["y"] - 20.0 * d[1]                # jaws land here, 4 mm short of the pill
        ex, ey = sx + (4.0 + NUDGE_MM) * d[0], sy + (4.0 + NUDGE_MM) * d[1]
        nx, ny = p["x"] + NUDGE_MM * d[0], p["y"] + NUDGE_MM * d[1]        # where the pill should end up
        if not (BOARD[0] + 12 < nx < BOARD[1] - 12 and BOARD[2] + 12 < ny < BOARD[3] - 12):
            continue
        if any(math.hypot(nx - q["x"], ny - q["y"]) < 20.0 for q in solid):
            continue
        if not _jaws_clear(sx, sy, d, solid + [p]):
            continue
        steps = int((4.0 + NUDGE_MM) // 3) + 1
        if not all(_jaws_clear(sx + (ex - sx) * i / steps, sy + (ey - sy) * i / steps, d, solid, 1.0) for i in range(1, steps + 1)):
            continue
        for c in (math.degrees(math.atan2(-d[0], d[1])), math.degrees(math.atan2(d[0], -d[1]))):   # fingers in line with d, either way round
            if abs(c) > 135:
                continue
            hs, he = hand_spot(sx, sy, c), hand_spot(ex, ey, c)
            g0, g1 = {"x": sx, "y": sy}, {"x": ex, "y": ey}
            if all(REACH[0] <= math.hypot(*h) <= REACH[1] and pole_ok(h[1], c) for h in (hs, he)) and edge_ok(g0, c) and edge_ok(g1, c):
                if best is None or away > best["away"]:
                    best = {"away": away, "dir_deg": deg, "c": round(c, 1), "start": hs, "end": he, "to": (round(nx, 1), round(ny, 1)),
                            "neighbour": nb["kind"], "gap_mm": round(dist, 1)}
                break
    return best


def nudge(batch, outdir, p, n):
    """Carry out a planned push n on pill p. The gripper is closed, lowered to just above the board behind the pill,
    slid along, lifted and opened again. Recorded in runs/nudges.csv."""
    t0 = time.time(); tag = datetime.datetime.now(CET).strftime("%Y%m%d-%H%M%S")
    M.moveto(z=TRAVEL_Z, c=0.0); grip("b", 0.8)
    carry(n["start"][0], n["start"][1]); M.moveto(c=n["c"]); M.moveto(z=low(AIM_Z))
    M.snap(os.path.join(outdir, "%s_nudge_a_above.jpg" % tag))
    M.moveto(z=low(PICK_Z + 1.5))
    M.moveto(x=round(n["end"][0], 1), y=round(n["end"][1], 1))
    M.snap(os.path.join(outdir, "%s_nudge_b_pushed.jpg" % tag))
    M.moveto(z=TRAVEL_Z); M.moveto(c=0.0); grip("a", 0.5)
    append_csv(os.path.join(HERE, "runs", "nudges.csv"), {"batch": batch, "id": tag, "clock": datetime.datetime.now(CET).strftime("%H:%M:%S"), "kind": p["kind"],
               "from_x": round(p["x"], 1), "from_y": round(p["y"], 1), "to_x": n["to"][0], "to_y": n["to"][1], "push_dir_deg": n["dir_deg"], "hand_turn_deg": n["c"],
               "neighbour": n["neighbour"], "gap_before_mm": n["gap_mm"], "seconds": round(time.time() - t0, 1), "setup": SETUP})
    print("   nudged %s at X%.0f Y%.0f %.0f mm toward %d degrees, away from a %s %.0f mm off: %.1f s" % (
        p["kind"], p["x"], p["y"], NUDGE_MM, n["dir_deg"], n["neighbour"], n["gap_mm"], time.time() - t0), flush=True)


def aim_check(run, p, hx, hy, c):
    """Red tablets only: they stay red in the hand's shadow, so the close picture can be trusted for them.
    Over the tablet at Z125, see how far it sits from the jaw point, correct this pick, and move the standing aim
    correction half-way toward what was seen, so the other kinds, picked without a close look, benefit."""
    z = AIM_Z
    tgt, (su, sv) = M.jaw_px(z), M.scale(z)
    tgt = (tgt[0] + CAL["aim_du"], tgt[1] + CAL["aim_dv"])     # where the camera is aimed now, against the 9th
    # red tablets by their red; long tan tablets by being long and clearly yellow (also readable in shadow)
    reds = [q for q in M.find_pills(run.snap("b_aim_check"), z)
            if (q["red"] if p["kind"] == "red" else (not q["red"] and q["long"] >= 130 and q["db"] >= 12))]
    if not reds:
        return hx, hy, None
    q = min(reds, key=lambda r: (r["u"] - tgt[0]) ** 2 + (r["v"] - tgt[1]) ** 2)
    fwd, side = -(q["v"] - tgt[1]) / sv, -(q["u"] - tgt[0]) / su
    t = math.radians(c)
    ex, ey = fwd * math.cos(t) - side * math.sin(t), fwd * math.sin(t) + side * math.cos(t)
    if math.hypot(ex, ey) > 14:
        return hx, hy, None
    return hx + ex, hy + ey, [round(ex, 1), round(ey, 1)]


def pick(run, known):
    """Returns (held, width_mm, info). Leaves the hand at CHECK_Z holding the pill, or opened low over the board.

    10 December, tower lamp on: the close-up aim at Z125 and Z110 is gone. Under the lamp the hand throws a hard
    shadow on the pill it is about to pick, and no detector I tried reads those pictures reliably. Instead the hand
    stops 58 mm outward of the pill at Z200, which puts the pill in the middle of a clean, unshadowed picture, reads
    its position, direction, kind and the room around it from that one picture, then goes straight to it."""
    info = {"closed": False}
    grip("a", 0.3)
    px, py = known["x"], known["y"]
    # stand where the pill shows in the clear upper middle of the picture (the pads fill the bottom since the re-aim)
    ox, oy = M.cam_offs(640.0, 230.0) if M.CAM_H else (-57.6, 0.0)
    ly = py - oy
    lx = min(px - ox, math.sqrt(326.0 ** 2 - ly ** 2))          # as near to that as the arm's reach allows
    carry(lx, ly); M.moveto(c=0.0); time.sleep(0.7)
    ps = find_named(run.snap("a_look"))
    for q in ps:
        q["x"], q["y"] = M.look_xy((lx, ly), q["u"], q["v"])
    near = [q for q in ps if not q["cut"] and math.hypot(q["x"] - px, q["y"] - py) < 12]
    if not near:
        info["note"] = "not where the survey saw it"; run.step("look: " + info["note"]); return False, None, info
    p = min(near, key=lambda q: math.hypot(q["x"] - px, q["y"] - py))
    info.update(board_x=round(p["x"], 1), board_y=round(p["y"], 1), lies_deg=p["angle"], long_px=p["long"], short_px=p["short"],
                redness=p["da"], named_close=p["kind"], named_close_rules=p["kind_rules"], named_close_cnn=p.get("kind_cnn", ""),
                close_cnn_conf=p.get("cnn_conf", ""), moved_since_survey_mm=round(math.hypot(p["x"] - px, p["y"] - py), 1))
    if p["kind"] not in KINDS:
        info["note"] = "not recognised in the second look"; run.step("look: " + info["note"]); return False, None, info
    turns = turns_for(p)
    style = ""
    if p["kind"] == "softgel":
        style = SOFTGEL_STYLES[SOFTGEL_CLOSES[0] % len(SOFTGEL_STYLES)] if SOFTGEL_CYCLE else "across"
        if "core_dx" in p and SOFTGEL_CYCLE:
            # the softgel's own middle (its colour, without the shadow) in place of the whole blob's
            p["x"], p["y"] = lx + p["core_dx"], ly + p["core_dy"]
        info.update(softgel_grip=style, lies_board_deg=p.get("angle_mm", ""), long_mm=p.get("long_mm", ""), short_mm=p.get("short_mm", ""))
    t = lambda c: math.radians(c)
    # hand position that puts the jaws on the pill. land_fwd: since the bump the jaws come down about 3 mm short
    # (base-ward) of where the pictures say, seen in the pick-height pictures of two missed round tablets; red tablets
    # get their own close check instead.
    # The red aim check reads about 3 mm forward for a tall tablet (the camera looks at the jaw point from 30 degrees
    # off straight down, so a tablet's top shows forward of its foot). Softgels lie lower: take 3 mm off for them.
    gx, gy, shift = grip_point(p, turns)
    deep = DEEP_MM.get(p["kind"], 0.0)
    pz = PICK_Z + SOFTGEL_DZ.get(style, 0.0)
    bx, by = aim_bias(); lf = math.hypot(bx, by)
    spot = lambda c: hand_spot(gx, gy, c, deep)
    g = dict(p, x=gx, y=gy)                 # the pill as gripped (same pill, grip point possibly off its middle)
    ok = [c for c in turns if room_for_fingers(g, c, [q for q in ps if q is not p]) and pole_ok(spot(c)[1], c) and edge_ok(g, c) and REACH[0] <= math.hypot(*spot(c)) <= REACH[1]]
    if not ok:
        # say which rule stopped it, so the records separate crowding from the pole, the edges and reach
        others = [q for q in ps if q is not p]
        why = ("no room for the fingers" if not [c for c in turns if room_for_fingers(g, c, others)] else
               "too near the tower pole" if not [c for c in turns if room_for_fingers(g, c, others) and pole_ok(spot(c)[1], c)] else
               "needs a turned hand too near the board edge" if not [c for c in turns if room_for_fingers(g, c, others) and pole_ok(spot(c)[1], c) and edge_ok(g, c)] else
               "out of reach")
        info["note"] = why; run.step("look: " + why); return False, None, info
    c = ok[0]
    hx, hy = spot(c)
    info.update(hand_turn_deg=c, pick_x=round(hx, 1), pick_y=round(hy, 1), land_mm=round(lf, 1), deep_mm=deep, aim_bias_mm=str([round(bx, 1), round(by, 1)]), grip_off_centre_mm=shift)
    run.step("second look", pill_xy=[round(p["x"], 1), round(p["y"], 1)], kind=p["kind"], turn_to=c)
    M.moveto(x=hx, y=hy, z=low(AIM_Z), c=c); run.step("go over pill, hand turned")
    if p["kind"] in ("red", "tan"):
        time.sleep(0.6)
        hx, hy, fix = aim_check(run, p, hx, hy, c)
        if fix:
            # every close check teaches the standing correction (the turned-hand offset is now measured, so turned
            # hands count too): what was applied plus what the check still asked for
            CAL.setdefault("aim_fixes", []).append([round(bx + fix[0], 2), round(by + fix[1], 2)])
            CAL["aim_fixes"] = CAL["aim_fixes"][-8:]
            CAL["aim_checked"] = True; save_cal()
        if fix and math.hypot(hx, hy) < REACH[0] + 0.3:
            # the correction would take the hand inside the arm's nearest reach (the bench program refuses under 172):
            # go only as far in as allowed, and grip the tablet that much off its middle
            k = (REACH[0] + 0.3) / math.hypot(hx, hy); hx, hy = hx * k, hy * k
            info["aim_fix_capped_at_reach"] = True
        if fix:
            M.moveto(x=hx, y=hy, z=low(AIM_Z), c=c)
        info.update(pick_x=round(hx, 1), pick_y=round(hy, 1), aim_fix_mm=str(fix))
        run.step("aim check on " + p["kind"], correction_mm=fix)
    else:
        run.snap("b_over_pill")
    M.moveto(z=low(pz)); run.step("lower"); info["pick_z_used"] = pz
    run.snap("d_at_pick_height")
    grip("b", 1.2); run.step("close"); info["closed"] = True
    if style:
        SOFTGEL_CLOSES[0] += 1
    run.snap("d2_closed_at_pick_height")
    # Lift, then turn the hand straight before reading the grip: the reading was only ever checked with a straight
    # hand, and with the hand turned far round it has read -1.4 and -7.0 (bench frame behind one pad).
    M.moveto(z=low(CHECK_Z)); M.moveto(c=0.0); time.sleep(0.5)
    w = M.grip_width(run.snap("e_grip"))
    # Closed on nothing reads -0.8 to 1.0. A value below -1, or no value, is a failed reading, not an empty hand: on
    # 10 December a tan held with the hand turned 140 degrees read -1.4 and was set back down. A failed reading now
    # means "carry on to the tray": carrying nothing costs ten seconds, putting a held pill back costs the pick.
    unreadable = w is None or w < -1.0
    held = unreadable or w > HELD_MM
    info["grip_mm"], info["grip_unreadable"] = w, unreadable
    run.step("lift and check grip", grip_mm=w, held=held)
    if not held:
        M.moveto(z=low(PICK_Z + 1.0)); grip("a", 0.6); M.moveto(z=TRAVEL_Z, c=0.0); run.step("miss: opened low")
        info["note"] = "closed on nothing"
    return held, w, info


def deliver(run, kind):
    cx, cy = slot_for(kind)["x"] + CAL["arm_dx"], TRAY["release_y"] + CAL["arm_dy"]   # the arm reports this much more than true
    M.moveto(z=TRAVEL_Z, c=0.0)
    w = M.grip_width(run.snap("f_before_carry"))
    # This reading is recorded only. Under the tower lamp it has read -9.7 and None with a tan plainly held (two held
    # tans were set back down because of it on 10 December). The reading at the lift, which has been reliable, decides.
    run.steps.append({"step": "grip reading at travel height (record only)", "start_s": round(run.last - run.t0, 2),
                      "end_s": round(run.last - run.t0, 2), "clock_end": "", "grip_mm": w})
    run.step("rise")
    carry(cx, cy + JAW_Y); run.step("carry")
    w = M.grip_width(run.snap("g_over_tray"))
    sure = w is not None and w > HELD_MM
    # whatever the reading says, finish the delivery: lower into the compartment before opening
    M.moveto(z=low(TRAY["release_z"])); run.step("lower into compartment", grip_mm=w)
    grip("a", 0.8); run.step("release")
    M.moveto(z=TRAVEL_Z); run.step("rise from tray")
    return sure


def one(kind, batch, outdir, known, extra=None):
    run = Run(batch, kind, outdir)
    row = {"batch": batch, "pill_id": run.id, "kind": kind, "clock_start": datetime.datetime.now(CET).strftime("%H:%M:%S"), "pill_no": "", "try_no": ""}
    row.update(extra or {})
    held, w, info = pick(run, known)
    # The close picture is the better view. Where it names the pill differently from the survey, go by the close one.
    close = info.get("named_close", "unknown")
    row["named_survey"] = known.get("kind_rules", kind)      # what the rules said from the survey picture
    row["named_cnn"], row["cnn_conf"], row["namer"] = known.get("kind_cnn", ""), known.get("cnn_conf", ""), "cnn" if NAMER else "rules"
    if close in KINDS and close != kind:
        print("        named %s from far, %s from close: going by the close picture" % (kind, close), flush=True)
        kind = close
    row["kind"] = run.kind = kind
    delivered = deliver(run, kind) if held else False
    row.update(info)
    row.update(held=held, delivered=delivered, compartment=kind if delivered else "", seconds=round(time.time() - run.t0, 1),
               slot=(TRAY["slots"].index(slot_for(kind)) + 1) if delivered else "", setup=SETUP)
    for k in ("board_x", "board_y", "lies_deg", "long_px", "short_px", "redness", "hand_turn_deg", "pick_x", "pick_y", "grip_mm", "named_close", "closed", "note", "moved_since_survey_mm", "aim_fix_mm", "land_mm", "named_close_rules", "named_close_cnn", "close_cnn_conf", "grip_unreadable", "softgel_grip", "lies_board_deg", "pick_z_used"):
        row.setdefault(k, "")
    run.save(dict(sorted(row.items())))
    return row


BOARD = (90.0, 305.0, -138.0, 82.0)      # x0, x1, y0, y1 of the white board, inside its edges (the plus-Y edge shows as a pale strip)
# Distance from the base at which the hand can pick. The near limit was 175 (measured by hand on day 1); the bench
# program itself refuses anything under 172 and has been tested down to there, so 172.5 since 10 December evening.
REACH = (172.5, 322.0)
# Ten look positions at Z200. Each picture covers 23 to 100 mm base-ward of the hand and 83 mm to each side.
# Rows 42 mm apart, so a 21 mm tablet cut off by the pads in one picture is whole in the next.
GRID = [(x, y) for x in (180.0, 222.0, 264.0, 306.0) for y in (-62.0, 22.0)] + [(328.0, -40.0), (328.0, 22.0)]
LINE_X = (276.0, 286.0)                 # the printed dashed line: pale false sightings come from here


PX_MM = 7.4                             # picture scale at Z200, the scale find_pills reports sizes in
FINGER = (5.0, 16.0, 5.0)               # each open finger covers 5 to 16 mm out from the pill's centre, 5 mm each way along it
BODY_MM = {"round": 10.5, "tan": 8.5, "red": 7.0, "softgel": 7.5}    # width across, from the grip reading plus 2 to 3 mm
STRAIGHT_FIRST = [0.0, 15.0, -15.0, 30.0, -30.0, 45.0, -45.0, 60.0, -60.0, 75.0, -75.0, 90.0, -90.0]


def turns_for(p):
    """Hand turns worth trying. A long pill must be gripped across its width, but the hand may face either way round
    (the second choice keeps the camera on the other side). Round tablets have no long side: straight hand first."""
    # A softgel is an oval: gripped corner to corner it twists out of the pads (seen 10 December: one that sat centred
    # and deep between the pads, lying at -57 degrees to a straight hand, ended up outside them). So a softgel is
    # gripped across its width as soon as it looks even a little longer than wide.
    if p["kind"] == "softgel" and SOFTGEL_CYCLE and "angle_mm" in p:
        a = p["angle_mm"]                       # direction measured on the board, see SOFTGEL_STYLES
        return [a, a - 180.0 if a > 0 else a + 180.0] if p["long_mm"] > 1.12 * p["short_mm"] else STRAIGHT_FIRST
    if p["long"] > (1.12 if p["kind"] == "softgel" else 1.3) * p["short"] and p["kind"] != "round":
        a = p["angle"]
        return [a, a - 180.0 if a > 0 else a + 180.0]
    return STRAIGHT_FIRST


def _capsule_gap(px, py, q):
    """Distance in mm from a point to the outline of pill q, taken as a rod with round ends."""
    t = math.radians(q["angle"])
    # Outlines read large: the pill stands above the board and its shadow under the lamp is included (a tan tablet
    # about 8 mm wide reads 13 to 16). For a named pill the width comes from what the gripper measured when holding
    # that kind (BODY_MM), not from the outline; an unnamed thing keeps 85 % of its outline.
    wide = BODY_MM.get(q["kind"], 0.85 * q["short"] / PX_MM)
    half, rad = max(0.0, (q["long"] - q["short"]) / 2.0 / PX_MM), min(wide, 0.85 * q["short"] / PX_MM) / 2.0
    dx, dy = px - q["x"], py - q["y"]
    along = max(-half, min(half, dx * math.cos(t) + dy * math.sin(t)))
    return math.hypot(dx - along * math.cos(t), dy - along * math.sin(t)) - rad


def room_for_fingers(p, c, pills):
    """True if both open fingers can come down beside pill p, with the hand turned to c, without landing on another pill."""
    t = math.radians(c)
    for side in (-1, 1):
        for out in (FINGER[0] + 1, 9.0, 12.0, 15.0, FINGER[1]):
            for along in (-FINGER[2], 0.0, FINGER[2]):
                fx = p["x"] + along * math.cos(t) - side * out * math.sin(t)
                fy = p["y"] + along * math.sin(t) + side * out * math.cos(t)
                # things far too long to be a pill are print on the board (the dashed line), not something in the way
                if any(q is not p and in_the_way(q) and _capsule_gap(fx, fy, q) < 1.0 for q in pills):
                    return False
    return True


CAM_OUT = 60.0      # the wrist camera sits this far from the hand's turning centre, on the OUTWARD (+X) side of an unturned hand


def pole_ok(hand_y, c):
    """With the tower on, everything stays over the board on the pole side (the pole foot and a rail stand just outside
    the board's minus-Y edge, around X160): hand no further than Y -110, fingers at least 10 mm inside the edge,
    camera at least 15 mm inside.
    10 December, late: until now this had the camera on the wrong side of the hand (base-ward). It is outward: the
    middle of the picture moves 77 mm base-ward on the board as the hand rises 105 mm, so the camera looks back
    toward the base from about 60 mm outward of the hand. With the wrong side, batch b13 allowed a softgel pick at
    X187 Y-96 with the hand turned -72: that swung the camera to Y-152, 14 mm past the board edge by the pole, and the
    arm's zero slipped 28 mm (seen in the survey pictures: the cross read X191 before that pick and X162 after)."""
    if not TOWER["on"]:
        return True
    t = math.radians(c)
    return (hand_y >= -110.0 and hand_y - 21.0 * abs(math.cos(t)) >= BOARD[2] + 10.0
            and hand_y + CAM_OUT * math.sin(t) >= BOARD[2] + 15.0)


def edge_ok(p, c):
    """Fingers stay over the board, and the camera does not swing out past the tray-side edge.
    On 10 December a hand turned 73 degrees at a tablet 10 mm from the far edge put its outer finger (16 mm out from
    the tablet, plus the finger's own width) on the raised edge, and the arm's zero slipped. So both finger positions
    must be at least 5 mm inside the far edge and the tray-side edge.
    The camera (outward of the hand, lens about 53 mm above the board at pick height) overhangs the far edge on every
    straight-hand pick beyond X245 and that has always been fine, so the far edge is not tested for it; toward the
    tray it must stay over the board. The pole side is pole_ok's job."""
    t = math.radians(c)
    for side in (-1, 1):
        fx, fy = p["x"] - side * 21.0 * math.sin(t), p["y"] + side * 21.0 * math.cos(t)
        if fx > BOARD[1] - 5.0 or fy > BOARD[3] - 5.0:
            return False
    return p["y"] + CAM_OUT * math.sin(t) <= BOARD[3]


def in_the_way(q):
    """Is this blob something a finger could land on? Pills are; print on the board and pale glare patches are not:
    far too long, very thin, or with no colour of their own."""
    return q["long"] <= 240 and q["short"] >= 35 and (q.get("red") or q["db"] >= 5)


def plan(pills):
    """For every pill: the hand turn to use (c) and, if it cannot be picked now, the reason (why_not)."""
    for p in pills:
        p["near"] = round(min([math.hypot(p["x"] - q["x"], p["y"] - q["y"]) for q in pills if q is not p] or [999.0]), 1)
        p["c"], p["why_not"] = 0.0, ""
        turns = turns_for(p) if p["kind"] in KINDS else [0.0]
        gx, gy, _ = grip_point(p, turns) if p["kind"] in KINDS else (p["x"], p["y"], 0.0)
        g = dict(p, x=gx, y=gy); deep = DEEP_MM.get(p["kind"], 0.0)
        hs = {c: hand_spot(gx, gy, c, deep) for c in turns}
        p["r"] = min(math.hypot(*h) for h in hs.values()) if max(math.hypot(*h) for h in hs.values()) < REACH[0] else max(math.hypot(*h) for h in hs.values())
        reach = [c for c in turns if REACH[0] <= math.hypot(*hs[c]) <= REACH[1]]
        if p["kind"] not in KINDS:
            p["why_not"] = "not recognised"
        elif not reach:
            p["why_not"] = "out of reach"
        elif slot_for(p["kind"], assign=False) is None and all(sl["kind"] for sl in TRAY["slots"]):
            p["why_not"] = "no compartment left"
        else:
            others = [q for q in pills if q is not p]
            ok = [c for c in reach if room_for_fingers(g, c, others)]
            if ok and not [c for c in ok if edge_ok(g, c)]:
                p["why_not"] = "needs a turned hand too near the board edge"
            elif ok and not [c for c in ok if pole_ok(hs[c][1], c)]:
                p["why_not"] = "too near the tower pole"
            elif ok:
                p["c"] = [c for c in ok if pole_ok(hs[c][1], c) and edge_ok(g, c)][0] if [c for c in ok if pole_ok(hs[c][1], c) and edge_ok(g, c)] else 0.0
                if not [c for c in ok if pole_ok(hs[c][1], c) and edge_ok(g, c)]:
                    p["why_not"] = "too near the tower pole"
            else:
                p["why_not"] = "no room for the fingers"
    return pills


def survey(outdir, tag, reuse=False):
    """Photograph the board from ten stops at Z200 and list every pill with its board position and kind."""
    found = []
    if not reuse:
        M.moveto(z=TRAVEL_Z, c=0.0)
    for i, (x, y) in enumerate(GRID):
        if not reuse:
            carry(x, y); time.sleep(0.7)
        f = os.path.join(outdir, "%s_survey_%d.jpg" % (tag, i))
        for p in find_named(cv2.imread(f) if reuse else M.snap(f)):
            px, py = M.look_xy((x, y), p["u"], p["v"])
            if not (BOARD[0] < px < BOARD[1] and BOARD[2] < py < BOARD[3]):
                continue
            # a pill cut off by the picture edge is kept only as something in the way, and only if no whole view exists
            p.update(x=px, y=py, view=i, centred=abs(p["u"] - 594) + abs(p["v"] - 263 - M.CAM_DV) + (2000 if p["cut"] else 0) + (1000 if p["kind"] not in KINDS else 0))
            found.append(p)
    pills = []
    for p in sorted(found, key=lambda q: q["centred"]):      # where two pictures show the same pill keep the better view
        if all(math.hypot(p["x"] - q["x"], p["y"] - q["y"]) > (14 if p["kind"] in KINDS else 20) for q in pills):
            pills.append(p)
    return plan(pills)


def show(pills):
    for p in pills:
        print("   %-8s X%6.1f Y%7.1f  %s%s" % (p["kind"], p["x"], p["y"], p["why_not"] or "can pick",
              "   (rules: %s, learned: %s %.2f)" % (p["kind_rules"], p["kind_cnn"], p["cnn_conf"]) if "kind_cnn" in p else ""), flush=True)


MAX_TRIES = 5
TOWER_LOOK = "shadow"     # shadow: after each hand-camera survey also take one top-camera picture and record how well
                          # the two agree (the sorter does not act on it yet); off: do not
TOWER_MAP = {"H": None}


def tower_shadow(name, outdir, tag, pills):
    """Park the arm toward the tray, take one top-camera picture, find the pills in it and compare with the survey the
    hand camera has just made. Nothing is decided from it yet: this measures whether the top camera could replace the
    ten-stop survey (The operator's question, 10 December). One line per look in runs/tower_checks.csv."""
    import towerlook as T
    t0 = time.time()
    carry(*T.PARK); time.sleep(0.8)
    img = M.snap(os.path.join(outdir, tag + "_tower.jpg"), cam="tower")
    secs = time.time() - t0
    sp = T.spots(img)
    real = [p for p in pills if p["kind"] in KINDS]
    # rough map from the cross and one tablet seen on 10 December; only used to pair spots with pills the first time
    rough = lambda s: (190.9 + (s["u"] - 638.0) / 4.1, -18.1 - (s["v"] - 385.0) / 4.25)
    where = (lambda s: T.to_board(TOWER_MAP["H"], s["u"], s["v"])) if TOWER_MAP["H"] is not None else rough
    def pair(tol):
        out = []
        for p in real:
            c = [(math.hypot(where(s)[0] - p["x"], where(s)[1] - p["y"]), s) for s in sp]
            if c and min(c, key=lambda e: e[0])[0] < tol:
                out.append((p, min(c, key=lambda e: e[0])[1]))
        return out
    fitted = ""
    if TOWER_MAP["H"] is None and len(pair(25.0)) >= 6:
        H, rms, n = T.fit_map([((s["u"], s["v"]), (p["x"], p["y"])) for p, s in pair(25.0)])
        if H is not None and n >= 6:
            TOWER_MAP["H"] = H; fitted = "fitted on %d pills, %.1f mm" % (n, rms)
    row = {"batch": name, "look": tag, "clock": datetime.datetime.now(CET).strftime("%H:%M:%S"), "tower_look_s": round(secs, 1),
           "hand_camera_pills": len(real), "tower_spots": len(sp), "map": fitted or ("in use" if TOWER_MAP["H"] is not None else "none yet")}
    if TOWER_MAP["H"] is not None:
        pr = pair(10.0)
        e = [math.hypot(where(s)[0] - p["x"], where(s)[1] - p["y"]) for p, s in pr]
        on = [s for s in sp if BOARD[0] < where(s)[0] < BOARD[1] and BOARD[2] < where(s)[1] < BOARD[3]]
        row.update(paired=len(pr), rms_mm=round(math.sqrt(sum(v * v for v in e) / len(e)), 2) if e else "", worst_mm=round(max(e), 1) if e else "",
                   hand_only=len(real) - len(pr), tower_spots_on_board=len(on), tower_only=len(on) - len(pr))
    append_csv(os.path.join(HERE, "runs", "tower_checks.csv"), row)
    print("   top camera: %s" % {k: v for k, v in row.items() if k not in ("batch", "clock")}, flush=True)


def follow(tracks, pills):
    """Give every pill in a new survey its running number, so tries can be counted per physical pill. A pill is the
    same one as before if it is the nearest not-yet-matched one within 45 mm (a missed pill is usually pushed a
    little), same kind preferred. Delivered pills are out of the game."""
    free = [t for t in tracks if not t["delivered"]]
    for p in sorted(pills, key=lambda q: q["kind"] not in KINDS):
        if not in_the_way(p) and p["kind"] not in KINDS:
            p["track"] = {"no": 0, "closes": 0, "looks": 0, "delivered": False, "kind": p["kind"]}; continue
        c = [t for t in free if math.hypot(t["x"] - p["x"], t["y"] - p["y"]) < 45]
        if c:
            t = min(c, key=lambda t: math.hypot(t["x"] - p["x"], t["y"] - p["y"]) + (0 if t["kind"] == p["kind"] else 15))
            free.remove(t)
        else:
            t = {"no": len(tracks) + 1, "kind": p["kind"], "x0": round(p["x"], 1), "y0": round(p["y"], 1), "closes": 0, "looks": 0, "delivered": False}
            tracks.append(t)
        t["x"], t["y"] = p["x"], p["y"]
        if p["kind"] in KINDS:
            t["kind"] = p["kind"]
        p["track"] = t


def snapshot(name, outdir):
    """Keep, with each batch, the exact programs and settings it ran with, so two batches can be compared line by line."""
    d = os.path.join(outdir, name + "_as_run"); os.makedirs(d, exist_ok=True)
    for f in ("wsort.py", "benchmac.py", "calibration.json", "tray_map.json"):
        open(os.path.join(d, f), "wb").write(open(os.path.join(HERE, f), "rb").read())
    json.dump({"setup": SETUP, "namer": "cnn" if NAMER else "rules", "nudge": NUDGE, "nudge_mm": NUDGE_MM, "max_tries": MAX_TRIES, "reach": REACH, "board": BOARD,
               "pick_z": PICK_Z, "jaw_d": JAW_D, "jaw_y": JAW_Y, "deep_mm": DEEP_MM, "softgel_grips": SOFTGEL_STYLES if SOFTGEL_CYCLE else ["across"], "body_mm": BODY_MM, "finger": FINGER, "held_mm": HELD_MM,
               "tower": TOWER, "aim_bias_at_start": aim_bias(), "survey_stops": GRID, "tower_look": TOWER_LOOK, "cnn_min_conf": CNN_MIN_CONF},
              open(os.path.join(d, "settings.json"), "w"), indent=1)


def batch(name, outdir, limit):
    t0 = time.time()
    clock0 = datetime.datetime.now(CET).strftime("%H:%M:%S")
    rows, first, survey_s, rounds, pills, nudges = [], None, 0.0, 0, [], 0
    CAL["aim_checked"] = False
    M.moveto(z=TRAVEL_Z, c=0.0); poscheck(outdir, name)
    tracks = []                                 # one entry per physical pill, followed from survey to survey
    snapshot(name, outdir)
    for rnd in range(15):
        ts = time.time()
        pills = survey(outdir, "%s_r%d" % (name, rnd)); survey_s += time.time() - ts; rounds += 1
        follow(tracks, pills)
        if TOWER_LOOK == "shadow" and TOWER["on"]:
            try:
                tower_shadow(name, outdir, "%s_r%d" % (name, rnd), pills)
            except Exception as e:                     # a side measurement must never stop a batch
                print("   top camera look failed: %s" % e, flush=True)
        if first is None:
            first = [{k: v for k, v in p.items() if k != "track"} for p in pills]
        print("survey %d: %d things seen, %d can be picked now" % (rnd, len(pills), sum(not p["why_not"] for p in pills)), flush=True)
        show(pills)
        got = tried = 0
        while not (limit and len(rows) >= limit):
            # a pill is tried again after a miss, up to MAX_TRIES closes (and MAX_TRIES looks that end without a close)
            todo = [p for p in plan(pills) if not p["why_not"] and p["track"]["closes"] < MAX_TRIES and p["track"]["looks"] < MAX_TRIES]
            if not todo:
                break
            # the pill with the most room around it first; but a red one first of all until the aim has been checked on one
            p = max(todo, key=lambda q: q["near"] + (1000 if q["kind"] == "red" and not CAL["aim_checked"] else 0))
            print("--- %s at X%.0f Y%.0f, hand turn %.0f" % (p["kind"], p["x"], p["y"], p["c"]), flush=True)
            tk = p["track"]
            p["style_n"] = tk["no"] + tk["closes"]
            row = one(p["kind"], name, outdir, p, extra={"pill_no": tk["no"], "try_no": tk["closes"] + 1})
            tk["closes"] += bool(row["closed"]); tk["looks"] += not row["closed"]; tk["delivered"] = bool(row["delivered"]); tk["kind"] = row["kind"]
            rows.append(row); got += row["delivered"]; tried += 1
            # gone if delivered; if not, it has probably been pushed, so leave it for the next survey
            pills = [q for q in pills if q is not p]
        # nothing more can be picked: push crowded pills apart (up to three a round), then look again
        nudged = 0
        if NUDGE and not (limit and len(rows) >= limit):
            for p in [q for q in plan(pills) if q["why_not"] == "no room for the fingers"]:
                n = plan_nudge(p, pills)
                if n and nudged < 3:
                    nudge(name, outdir, p, n); nudged += 1; nudges += 1
        if (limit and len(rows) >= limit) or not (tried or nudged):
            break
    left = survey(outdir, name + "_end") if rows else pills
    print("left on the board:"); show(left)
    summary = {"batch": name, "setup": SETUP, "clock_start": clock0, "clock_end": datetime.datetime.now(CET).strftime("%H:%M:%S"),
               "total_s": round(time.time() - t0, 1), "survey_s": round(survey_s, 1), "survey_rounds": rounds,
               "attempts": sum(bool(r["closed"]) for r in rows), "looked_and_left": sum(not r["closed"] for r in rows), "held": sum(r["held"] for r in rows), "delivered": sum(r["delivered"] for r in rows), "nudges": nudges}
    for k in KINDS + ("unknown",):
        summary["seen_" + k] = sum(p["kind"] == k for p in first)
        summary["delivered_" + k] = sum(r["delivered"] and r["kind"] == k for r in rows)
        summary["left_" + k] = sum(p["kind"] == k for p in left)
    for k in KINDS:
        tk = [t for t in tracks if t["kind"] == k]
        summary["closes_" + k] = sum(t["closes"] for t in tk)
        d = [t["closes"] for t in tk if t["delivered"]]
        summary["closes_per_delivered_" + k] = round(sum(d) / len(d), 2) if d else ""
        summary["gave_up_" + k] = sum(not t["delivered"] and (t["closes"] >= MAX_TRIES or t["looks"] >= MAX_TRIES) for t in tk)
    for t in tracks:
        if t["closes"] or t["looks"]:
            append_csv(os.path.join(HERE, "runs", "pill_tries.csv"), {"batch": name, "pill_no": t["no"], "kind": t["kind"], "first_x": t["x0"], "first_y": t["y0"],
                       "closes": t["closes"], "looks_without_close": t["looks"], "delivered": t["delivered"], "setup": SETUP})
    for col, why in (("left_out_of_reach", "out of reach"), ("left_crowded", "no room for the fingers"), ("left_near_pole", "too near the tower pole")):
        summary[col] = sum(p["why_not"] == why for p in left)
    summary["slots"] = " ".join("%d:%s" % (i + 1, sl["kind"] or "-") for i, sl in enumerate(TRAY["slots"]))
    append_csv(os.path.join(HERE, "runs", "batches.csv"), summary)
    for q in first + left:
        q.pop("track", None)
    json.dump({"summary": summary, "pills_followed": tracks, "first_survey": first, "left": left, "rows": rows}, open(os.path.join(outdir, name + "_batch.json"), "w"), indent=1)
    # pictures of the tray for the count
    for x in (160.0, 250.0):
        carry(x, 98.0); M.moveto(c=-90.0); time.sleep(0.8); M.snap(os.path.join(outdir, "%s_tray_X%.0f.jpg" % (name, x)))
    M.moveto(c=0.0)
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["one", "batch", "look"])
    ap.add_argument("look_x", type=float, nargs="?"); ap.add_argument("look_y", type=float, nargs="?"); ap.add_argument("kind", nargs="?")
    ap.add_argument("--batch", default="test")
    ap.add_argument("--count", type=int, default=0, help="stop after this many attempts")
    ap.add_argument("--pick-z", type=float, default=PICK_Z, help="true height of the jaws at the pick (default 95)")
    ap.add_argument("--softgel-deep", type=float, default=None, help="mm further forward for softgels (trial value)")
    ap.add_argument("--tower-look", choices=["shadow", "off"], default="shadow", help="also take a top-camera picture after each survey and record how it agrees")
    ap.add_argument("--nudge", choices=["on", "off"], default="on", help="push crowded pills apart when nothing else can be picked")
    ap.add_argument("--softgel-grips", choices=["cycle", "across"], default="cycle", help="cycle = softgel direction measured on the board, pick heights taken in turn; across = the grip used up to round 2")
    ap.add_argument("--land", type=float, default=None, help="mm to shift the landing point forward (trial value)")
    ap.add_argument("--namer", choices=["rules", "cnn"], default="rules", help="how pills are named: size-and-colour rules, or the learned namer in ml/")
    ap.add_argument("--tower", choices=["on", "off"], default="on", help="off = the camera tower has been lifted away")
    ap.add_argument("--setup", default="", help="a few words on how the bench is set up, kept with the results")
    ap.add_argument("--empty-tray", action="store_true", help="the tray was emptied: forget which kind went where")
    a = ap.parse_args()
    s = M.status()["arm"]
    if s["state"] != "Idle":
        sys.exit("arm is not Idle: %s" % s)
    out = os.path.join(HERE, "runs", datetime.datetime.now(CET).strftime("%Y-%m-%d"), "sort")
    TOWER["on"] = a.tower == "on"
    PICK_Z = a.pick_z
    if a.softgel_deep is not None:
        DEEP_MM["softgel"] = a.softgel_deep
    if a.land is not None:
        CAL["land_fwd"] = a.land
    NUDGE = a.nudge == "on"
    SOFTGEL_CYCLE = a.softgel_grips == "cycle"
    TOWER_LOOK = a.tower_look
    SETUP = ("tower on" if TOWER["on"] else "tower off") + "; namer " + a.namer + "; nudge " + a.nudge + ("; " + a.setup if a.setup else "")
    if a.namer == "cnn":
        sys.path.insert(0, HERE)
        from ml.pill_cnn import PillNamer
        NAMER = PillNamer()
    if a.empty_tray:
        for sl in TRAY["slots"]:
            sl["kind"] = None; sl.pop("assigned", None)
        json.dump(TRAY, open(TRAY_FILE, "w"), indent=1)
    M.enable(True)
    try:
        os.makedirs(out, exist_ok=True)
        if a.cmd == "one":
            print(one(a.kind, a.batch, out, {"x": a.look_x, "y": a.look_y}))
        elif a.cmd == "look":
            M.moveto(z=TRAVEL_Z, c=0.0); poscheck(out, a.batch + "_look")
            for p in survey(out, a.batch + "_look"):
                print("%-8s X%6.1f Y%7.1f  from base %4.0f  nearest other %4.0f mm  long %3.0f short %3.0f redness %5.1f yellow %5.1f  %s" % (
                    p["kind"], p["x"], p["y"], p["r"], p["near"], p["long"], p["short"], p["da"], p["db"], p["why_not"] or "can pick, hand turn %.0f" % p["c"]))
        else:
            batch(a.batch, out, a.count)
    finally:
        try:
            M.moveto(z=TRAVEL_Z, c=0.0); carry(M.HOME[0], M.HOME[1])
        finally:
            M.enable(False); print("movement locked")
