#!/usr/bin/env python3
"""Pick test with the hand turned to match the pill. Runs on the Mac:  picktest3.py LOOK_X LOOK_Y NAME

Look from Z200, take the pill nearest the middle of the view, go over it at Z125, measure which way it lies,
turn the hand so the pads close across its narrow width, correct the aim at Z125 and Z110 (the camera turns
with the hand, so the aiming pixel stays the same), lower to Z95, close, lift to Z150, read the grip, then
always lower to Z96 before opening. Ends at home, unturned, locked. Every step is timed.
"""
import json, math, os, sys, time
import benchmac as M
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "jetson-copy"))
import vision

PICK_Z, LOOK, NAME = 95.0, (float(sys.argv[1]), float(sys.argv[2])), sys.argv[3]
HELD_PX = 40   # closed on nothing reads 0; a held tan tablet read 98
log, T0 = [], time.time()


def step(name, **info):
    log.append(dict(step=name, t=round(time.time() - T0, 2), **info))
    print("%6.1f s  %s %s" % (time.time() - T0, name, info or ""), flush=True)


def grip(to, wait=1.2):
    r = M.api("/api/gripper", {"to": to})
    if not r.get("ok"):
        raise SystemExit("gripper refused: %s" % r.get("message"))
    time.sleep(wait)


def see(name, z):
    """The pill nearest the jaw pixel at this height, and how far the hand must move (hand frame, mm) to centre it."""
    tgt, (su, sv) = M.jaw_px(z), M.scale(z)
    ps = M.pill_shapes(M.snap(name))
    if not ps:
        raise SystemExit("pill not seen at Z%.0f" % z)
    p = min(ps, key=lambda q: (q["u"] - tgt[0]) ** 2 + (q["v"] - tgt[1]) ** 2)
    return p, -(p["v"] - tgt[1]) / sv, -(p["u"] - tgt[0]) / su     # forward (X at C=0), sideways (Y at C=0)


def shift(hx, hy, fwd, side, c):
    """Apply a hand-frame correction with the hand turned c degrees counter-clockwise."""
    t = math.radians(c)
    dx, dy = fwd * math.cos(t) - side * math.sin(t), fwd * math.sin(t) + side * math.cos(t)
    if math.hypot(dx, dy) > 16:
        raise SystemExit("correction of %.1f mm is too large; stopping above the pill" % math.hypot(dx, dy))
    return hx + dx, hy + dy


try:
    s = M.status()["arm"]
    if s["state"] != "Idle" or max(abs(a - b) for a, b in zip(s["cartesian"][:3], M.HOME)) > 1:
        sys.exit("arm is not Idle at home: %s" % s)
    M.enable(True)
    grip("a", 0.5)
    M.moveto(x=LOOK[0], y=LOOK[1], z=200.0, c=0.0); time.sleep(0.8)
    ps = [p for p in M.pill_shapes(M.snap(NAME + "_a_look.jpg")) if not p["cut"]]
    if not ps:
        sys.exit("no pill seen from the look position")
    p = min(ps, key=lambda q: (q["u"] - 594) ** 2 + (q["v"] - 346) ** 2)
    px, py = M.look_xy(LOOK, p["u"], p["v"])
    step("look", pill=p, pill_xy=[round(px, 1), round(py, 1)])
    hx, hy, c = px, py + 6.2, 0.0
    M.moveto(x=hx, y=hy, z=125.0); time.sleep(0.8)
    p, fwd, side = see(NAME + "_b_aim_Z125_unturned.jpg", 125.0)
    hx, hy = shift(hx, hy, fwd, side, c)
    if p["long"] > 1.3 * p["short"]:
        c = p["angle"]
    step("aim Z125 unturned", pill=p, correction_mm=[round(fwd, 1), round(side, 1)], turn_to=c)
    M.moveto(x=hx, y=hy, z=125.0, c=c); time.sleep(0.8)
    p, fwd, side = see(NAME + "_b_aim_Z125_turned.jpg", 125.0)
    hx, hy = shift(hx, hy, fwd, side, c)
    step("aim Z125 turned", pill=p, correction_mm=[round(fwd, 1), round(side, 1)])
    M.moveto(x=hx, y=hy, z=110.0); time.sleep(0.8)
    p, fwd, side = see(NAME + "_b_aim_Z110.jpg", 110.0)
    hx, hy = shift(hx, hy, 0.0, side, c)          # at this height the pill runs off the picture; sideways only
    step("aim Z110", pill=p, correction_mm=[0.0, round(side, 1)])
    M.moveto(x=hx, y=hy, z=110.0); time.sleep(0.5); M.snap(NAME + "_c_before_descent.jpg")
    M.moveto(z=PICK_Z); step("lowered", hand=[round(hx, 1), round(hy, 1), PICK_Z, c])
    time.sleep(0.4); M.snap(NAME + "_d_at_pick_height.jpg")
    grip("b"); step("closed")
    M.moveto(z=150.0); time.sleep(0.6)
    gap, runs = vision.grip_gap(M.snap(NAME + "_e_grip.jpg"))
    held = gap > HELD_PX
    step("lifted", gap_px=int(gap), stripes=len(runs), held=bool(held))
    M.moveto(z=PICK_Z + 1.0); grip("a", 0.8); step("set down" if held else "missed, jaws opened low")
    M.moveto(z=200.0, c=0.0)
    M.moveto(x=LOOK[0], y=LOOK[1], z=200.0); time.sleep(0.8)
    step("after", pills=[q for q in M.pill_shapes(M.snap(NAME + "_f_after.jpg")) if not q["cut"]])
finally:
    try:
        M.moveto(z=200.0, c=0.0)
        M.moveto(x=M.HOME[0], y=M.HOME[1], z=200.0)
    finally:
        M.enable(False)
        json.dump(log, open(NAME + ".json", "w"))
        print("movement locked")
