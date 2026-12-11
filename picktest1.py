#!/usr/bin/env python3
"""First pick test with the wrist camera only: one long tan tablet near X220 Y88. Runs on the Mac.

Look from Z200, go over the tablet, correct the aim from wrist pictures at Z125 and Z110, lower to Z95, close,
lift to Z150, read the grip. If held, set it back down at Z96. Ends at home, locked. Every step is timed.
"""
import json, sys, time
import benchmac as M
sys.path.insert(0, __import__("os").path.join(__import__("os").path.dirname(__import__("os").path.abspath(__file__)), "jetson-copy"))
import vision

PICK_Z, LOOK = 95.0, (290.0, 88.0)
log, T0 = [], time.time()


def step(name, **info):
    log.append(dict(step=name, t=round(time.time() - T0, 2), **info))
    print("%6.1f s  %s %s" % (time.time() - T0, name, info or ""), flush=True)


def grip(to, wait=1.2):
    r = M.api("/api/gripper", {"to": to})
    if not r.get("ok"):
        raise SystemExit("gripper refused: %s" % r.get("message"))
    time.sleep(wait)


try:
    s = M.status()["arm"]
    if s["state"] != "Idle" or max(abs(a - b) for a, b in zip(s["cartesian"][:3], M.HOME)) > 1:
        sys.exit("arm is not Idle at home: %s" % s)
    M.enable(True)
    grip("a", 0.5)
    M.moveto(x=LOOK[0], y=LOOK[1], z=200.0, c=0.0); time.sleep(0.8)
    b = M.nearest(M.pills_px(M.snap("pick1_a_look.jpg")), (594, 346))
    if not b:
        sys.exit("no pill seen from the look position")
    px = LOOK[0] - 57.6 - (b[1] - 241.0) / 7.03
    py = LOOK[1] - (b[0] - 594.0) / 7.70
    step("look", pixel=b, pill_xy=[round(px, 1), round(py, 1)])
    hx, hy = px, py + 6.2          # the jaws sit about 6 mm to the minus-Y side of the hand's axis
    for z, use_v in ((125.0, True), (110.0, False)):
        M.moveto(x=hx, y=hy, z=z); time.sleep(0.8)
        tgt, (su, sv) = M.jaw_px(z), M.scale(z)
        b = M.nearest(M.pills_px(M.snap("pick1_b_aim_Z%.0f.jpg" % z)), tgt)
        if not b:
            sys.exit("pill not seen at Z%.0f" % z)
        dy, dx = -(b[0] - tgt[0]) / su, (-(b[1] - tgt[1]) / sv if use_v else 0.0)
        step("aim Z%.0f" % z, pixel=b, target=[round(t) for t in tgt], correction_mm=[round(dx, 1), round(dy, 1)])
        if abs(dx) > 14 or abs(dy) > 14:
            sys.exit("correction too large; stopping above the pill")
        hx, hy = hx + dx, hy + dy
        M.moveto(x=hx, y=hy, z=z)
    time.sleep(0.6); M.snap("pick1_c_before_descent.jpg")
    M.moveto(z=PICK_Z); step("lowered", hand=[round(hx, 1), round(hy, 1), PICK_Z])
    time.sleep(0.4); M.snap("pick1_d_at_pick_height.jpg")
    grip("b"); step("closed")
    M.moveto(z=150.0); time.sleep(0.6)
    gap, runs = vision.grip_gap(M.snap("pick1_e_grip.jpg"))
    step("lifted", gap_px=int(gap), stripes=len(runs))
    if gap > 100:
        M.moveto(z=PICK_Z + 1.0); grip("a", 0.8); step("set down")
    else:
        grip("a", 0.5); step("missed, jaws opened")
    M.moveto(z=200.0)
    M.moveto(x=LOOK[0], y=LOOK[1], z=200.0); time.sleep(0.8)
    step("after", pills=M.pills_px(M.snap("pick1_f_after.jpg")))
finally:
    try:
        M.moveto(z=200.0, c=0.0)
        M.moveto(x=M.HOME[0], y=M.HOME[1], z=200.0)
    finally:
        M.enable(False)
        json.dump(log, open("pick1.json", "w"))
        print("movement locked")
