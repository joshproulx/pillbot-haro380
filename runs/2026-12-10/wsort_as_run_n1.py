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
        if abs(dz) < 1.5:
            dz = 0.0        # the height reading is only good to about 1.5 mm: below that, treat the height as right
    if ok:
        CAL.update(arm_dx=round(dx, 1), arm_dy=round(dy, 1), dz=round(dz, 1)); save_cal()
    append_csv(os.path.join(HERE, "runs", "position_checks.csv"), {"when": datetime.datetime.now(CET).strftime("%Y-%m-%d %H:%M:%S"), "tag": tag,
               "marks_found": ok, "cross_u": round(u, 1) if got else "", "cross_v": round(v, 1) if got else "", "line_gap_px": round(gap, 1) if got else "",
               "arm_dx_mm": CAL["arm_dx"], "arm_dy_mm": CAL["arm_dy"], "height_low_by_mm": CAL["dz"]})
    print("position check: marks %s. Arm reports %.1f mm more X and %.1f mm more Y than true; hand is %.1f mm lower than reported" % (
        "found" if ok else "NOT found, keeping the last values", CAL["arm_dx"], CAL["arm_dy"], CAL["dz"]), flush=True)
    return ok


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
    t = lambda c: math.radians(c)
    # hand position that puts the jaws on the pill. land_fwd: since the bump the jaws come down about 3 mm short
    # (base-ward) of where the pictures say, seen in the pick-height pictures of two missed round tablets; red tablets
    # get their own close check instead.
    # The red aim check reads about 3 mm forward for a tall tablet (the camera looks at the jaw point from 30 degrees
    # off straight down, so a tablet's top shows forward of its foot). Softgels lie lower: take 3 mm off for them.
    pr = math.hypot(p["x"], p["y"])
    # Standing aim correction, both directions on the board: the average of what the last close checks (red and tan)
    # asked for. Batch c2's two reds both asked for about +1.3 X, +1.7 Y; pills picked without a close check now get
    # that too. (This replaces the reach-dependent outward-only correction, which came from the slipped arm.)
    fixes = CAL.get("aim_fixes", [])[-8:]
    bx, by = (sum(f[0] for f in fixes) / len(fixes), sum(f[1] for f in fixes) / len(fixes)) if fixes else (0.0, 0.0)
    lf = math.hypot(bx, by)
    # Softgels: in batch c2 (7 closes, 0 held) the pick-height pictures show each one gripped only by the outward edge
    # of the pads, and it slipped out on the lift. So for softgels the hand goes DEEP_MM further along its own forward
    # direction, to seat the softgel deeper between the pads. (Before this, softgels got 3 mm the other way.)
    deep = DEEP_MM.get(p["kind"], 0.0)
    # Turned hand, measured 10 December evening (turncal.py, runs/2026-12-10/turn): the hand was parked over the printed
    # cross at Z125 and turned from -90 to +90; the cross traced a circle in the picture, fitted to 0.2 mm. Result:
    # plus C turns the hand anticlockwise seen from above, and the jaw point sits JAW_D = 4.1 mm base-ward and 3.5 mm
    # to the minus-Y side of the turning centre (hand unturned). The formula before this assumed the jaws 6.2 mm to
    # the side and nothing base-ward, and since the morning also the wrong turning direction: 13 mm out at +68.
    # Written so a straight hand goes exactly where it went before (those picks worked); only turned hands change.
    def spot(c):
        co, si = math.cos(t(c)), math.sin(t(c))
        return (p["x"] + bx + JAW_D[0] - (JAW_D[0] * co - JAW_D[1] * si) + deep * co,
                p["y"] + by + JAW_Y + JAW_D[1] - (JAW_D[0] * si + JAW_D[1] * co) + deep * si)
    ok = [c for c in turns if room_for_fingers(p, c, ps) and pole_ok(spot(c)[1], c) and edge_ok(p, c) and REACH[0] <= math.hypot(*spot(c)) <= REACH[1]]
    if not ok:
        # say which rule stopped it, so the records separate crowding from the pole, the edges and reach
        why = ("no room for the fingers" if not [c for c in turns if room_for_fingers(p, c, ps)] else
               "too near the tower pole" if not [c for c in turns if room_for_fingers(p, c, ps) and pole_ok(spot(c)[1], c)] else
               "needs a turned hand too near the board edge" if not [c for c in turns if room_for_fingers(p, c, ps) and pole_ok(spot(c)[1], c) and edge_ok(p, c)] else
               "out of reach")
        info["note"] = why; run.step("look: " + why); return False, None, info
    c = ok[0]
    hx, hy = spot(c)
    info.update(hand_turn_deg=c, pick_x=round(hx, 1), pick_y=round(hy, 1), land_mm=round(lf, 1), deep_mm=deep, aim_bias_mm=str([round(bx, 1), round(by, 1)]))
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
        if fix:
            M.moveto(x=hx, y=hy, z=low(AIM_Z), c=c)
        info.update(pick_x=round(hx, 1), pick_y=round(hy, 1), aim_fix_mm=str(fix))
        run.step("aim check on " + p["kind"], correction_mm=fix)
    else:
        run.snap("b_over_pill")
    M.moveto(z=low(PICK_Z)); run.step("lower")
    run.snap("d_at_pick_height")
    grip("b", 1.2); run.step("close"); info["closed"] = True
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


def one(kind, batch, outdir, known):
    run = Run(batch, kind, outdir)
    row = {"batch": batch, "pill_id": run.id, "kind": kind, "clock_start": datetime.datetime.now(CET).strftime("%H:%M:%S")}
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
    for k in ("board_x", "board_y", "lies_deg", "long_px", "short_px", "redness", "hand_turn_deg", "pick_x", "pick_y", "grip_mm", "named_close", "closed", "note", "moved_since_survey_mm", "aim_fix_mm", "land_mm", "named_close_rules", "named_close_cnn", "close_cnn_conf", "grip_unreadable"):
        row.setdefault(k, "")
    run.save(dict(sorted(row.items())))
    return row


BOARD = (90.0, 305.0, -138.0, 82.0)      # x0, x1, y0, y1 of the white board, inside its edges (the plus-Y edge shows as a pale strip)
REACH = (175.0, 322.0)                  # distance from the base at which the hand, straight down, can pick
# Ten look positions at Z200. Each picture covers 23 to 100 mm base-ward of the hand and 83 mm to each side.
# Rows 42 mm apart, so a 21 mm tablet cut off by the pads in one picture is whole in the next.
GRID = [(x, y) for x in (180.0, 222.0, 264.0, 306.0) for y in (-62.0, 22.0)] + [(328.0, -40.0), (328.0, 22.0)]
LINE_X = (276.0, 286.0)                 # the printed dashed line: pale false sightings come from here


PX_MM = 7.4                             # picture scale at Z200, the scale find_pills reports sizes in
FINGER = (5.0, 16.0, 5.0)               # each open finger covers 5 to 16 mm out from the pill's centre, 5 mm each way along it
STRAIGHT_FIRST = [0.0, 15.0, -15.0, 30.0, -30.0, 45.0, -45.0, 60.0, -60.0, 75.0, -75.0, 90.0]


def turns_for(p):
    """Hand turns worth trying. A long pill must be gripped across its width, but the hand may face either way round
    (the second choice keeps the camera on the other side). Round tablets have no long side: straight hand first."""
    # A softgel is an oval: gripped corner to corner it twists out of the pads (seen 10 December: one that sat centred
    # and deep between the pads, lying at -57 degrees to a straight hand, ended up outside them). So a softgel is
    # gripped across its width as soon as it looks even a little longer than wide.
    if p["long"] > (1.12 if p["kind"] == "softgel" else 1.3) * p["short"] and p["kind"] != "round":
        a = p["angle"]
        return [a, a - 180.0 if a > 0 else a + 180.0]
    return STRAIGHT_FIRST


def _capsule_gap(px, py, q):
    """Distance in mm from a point to the outline of pill q, taken as a rod with round ends."""
    t = math.radians(q["angle"])
    # outlines read about 15 % large: the pill stands above the board and its shadow side is included
    half, rad = max(0.0, (q["long"] - q["short"]) / 2.0 / PX_MM), 0.85 * q["short"] / 2.0 / PX_MM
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
        p["r"] = math.hypot(p["x"], p["y"] + JAW_Y)
        p["near"] = round(min([math.hypot(p["x"] - q["x"], p["y"] - q["y"]) for q in pills if q is not p] or [999.0]), 1)
        p["c"], p["why_not"] = 0.0, ""
        if p["kind"] not in KINDS:
            p["why_not"] = "not recognised"
        elif not (REACH[0] <= p["r"] + max(0.0, land(p["r"])) and p["r"] <= REACH[1]):
            p["why_not"] = "out of reach"
        elif not pole_ok(p["y"] + JAW_Y, 0.0):
            p["why_not"] = "too near the tower pole"
        elif slot_for(p["kind"], assign=False) is None and all(sl["kind"] for sl in TRAY["slots"]):
            p["why_not"] = "no compartment left"
        else:
            turns = turns_for(p)
            ok = [c for c in turns if room_for_fingers(p, c, pills)]
            if ok and not [c for c in ok if edge_ok(p, c)]:
                p["why_not"] = "needs a turned hand too near the board edge"
            elif ok and not [c for c in ok if pole_ok(p["y"] + JAW_Y, c)]:
                p["why_not"] = "too near the tower pole"
            elif ok:
                ok = [c for c in ok if pole_ok(p["y"] + JAW_Y, c) and edge_ok(p, c)]
                p["c"] = ok[0]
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


def batch(name, outdir, limit):
    t0 = time.time()
    clock0 = datetime.datetime.now(CET).strftime("%H:%M:%S")
    rows, first, survey_s, rounds, pills = [], None, 0.0, 0, []
    CAL["aim_checked"] = False
    M.moveto(z=TRAVEL_Z, c=0.0); poscheck(outdir, name)
    for rnd in range(10):
        ts = time.time()
        pills = survey(outdir, "%s_r%d" % (name, rnd)); survey_s += time.time() - ts; rounds += 1
        if first is None:
            first = [dict(p) for p in pills]
        print("survey %d: %d things seen, %d can be picked now" % (rnd, len(pills), sum(not p["why_not"] for p in pills)), flush=True)
        show(pills)
        got = tried = 0
        while not (limit and len(rows) >= limit):
            todo = [p for p in plan(pills) if not p["why_not"]]
            if not todo:
                break
            # the pill with the most room around it first; but a red one first of all until the aim has been checked on one
            p = max(todo, key=lambda q: q["near"] + (1000 if q["kind"] == "red" and not CAL["aim_checked"] else 0))
            print("--- %s at X%.0f Y%.0f, hand turn %.0f" % (p["kind"], p["x"], p["y"], p["c"]), flush=True)
            row = one(p["kind"], name, outdir, p)
            rows.append(row); got += row["delivered"]; tried += 1
            # gone if delivered; if not, it has probably been pushed, so leave it for the next survey
            pills = [q for q in pills if q is not p]
        if (limit and len(rows) >= limit) or not tried or (not got and rnd > 0):
            break
    left = survey(outdir, name + "_end") if rows else pills
    print("left on the board:"); show(left)
    summary = {"batch": name, "setup": SETUP, "clock_start": clock0, "clock_end": datetime.datetime.now(CET).strftime("%H:%M:%S"),
               "total_s": round(time.time() - t0, 1), "survey_s": round(survey_s, 1), "survey_rounds": rounds,
               "attempts": sum(bool(r["closed"]) for r in rows), "looked_and_left": sum(not r["closed"] for r in rows), "held": sum(r["held"] for r in rows), "delivered": sum(r["delivered"] for r in rows)}
    for k in KINDS + ("unknown",):
        summary["seen_" + k] = sum(p["kind"] == k for p in first)
        summary["delivered_" + k] = sum(r["delivered"] and r["kind"] == k for r in rows)
        summary["left_" + k] = sum(p["kind"] == k for p in left)
    for col, why in (("left_out_of_reach", "out of reach"), ("left_crowded", "no room for the fingers"), ("left_near_pole", "too near the tower pole")):
        summary[col] = sum(p["why_not"] == why for p in left)
    summary["slots"] = " ".join("%d:%s" % (i + 1, sl["kind"] or "-") for i, sl in enumerate(TRAY["slots"]))
    append_csv(os.path.join(HERE, "runs", "batches.csv"), summary)
    json.dump({"summary": summary, "first_survey": first, "left": left, "rows": rows}, open(os.path.join(outdir, name + "_batch.json"), "w"), indent=1)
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
    SETUP = ("tower on" if TOWER["on"] else "tower off") + "; namer " + a.namer + ("; " + a.setup if a.setup else "")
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
