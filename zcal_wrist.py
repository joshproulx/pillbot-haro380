#!/usr/bin/env python3
"""Board height by touch, watched by the wrist camera. Runs on the Mac:  zcal_wrist.py LOOK_X LOOK_Y NAME [TOP_Z]

With the hand straight down and the jaws shut, sweep sideways (toward minus Y) at a pill from 26 mm away, stopping
8 mm short of its centre, at lower and lower heights, 1.5 mm apart. After each sweep look from Z200 and see whether the pill
moved. Stops at the first movement. Lowest sweep Z91. Ends at home, jaws open, locked.
"""
import json, math, sys, time
import benchmac as M

LOOK, NAME = (float(sys.argv[1]), float(sys.argv[2])), sys.argv[3]
TOP = float(sys.argv[4]) if len(sys.argv) > 4 else 103.0   # first sweep height
log = []


def grip(to, wait=1.0):
    r = M.api("/api/gripper", {"to": to})
    if not r.get("ok"):
        raise SystemExit("gripper refused: %s" % r.get("message"))
    time.sleep(wait)


def look(tag):
    M.moveto(x=LOOK[0], y=LOOK[1] + 30.0, z=200.0)   # always arrive from the plus-Y side: the base joint has
    M.moveto(x=LOOK[0], y=LOOK[1], z=200.0); time.sleep(0.8)   # about half a degree of slack (2.5 mm out here)
    ps = [p for p in M.pill_shapes(M.snap("%s_%s.jpg" % (NAME, tag))) if p["v"] < 450]
    if not ps:
        return None
    p = min(ps, key=lambda q: (q["u"] - 594) ** 2 + (q["v"] - 320) ** 2)
    others = [q for q in ps if q is not p]
    if not others:
        raise SystemExit("no second pill in view to measure against")
    r = min(others, key=lambda q: (q["u"] - p["u"]) ** 2 + (q["v"] - p["v"]) ** 2)
    # position relative to a neighbouring pill, so a shift of the hand between looks cancels out
    return {"u": p["u"], "v": p["v"], "ru": p["u"] - r["u"], "rv": p["v"] - r["v"]}


try:
    s = M.status()["arm"]
    if s["state"] != "Idle" or max(abs(a - b) for a, b in zip(s["cartesian"][:3], M.HOME)) > 1:
        sys.exit("arm is not Idle at home: %s" % s)
    M.enable(True)
    p0 = look("start_open")
    if not p0:
        sys.exit("no pill seen")
    px, py = M.look_xy(LOOK, p0["u"], p0["v"])
    grip("b")
    p0 = look("start_closed")   # reference taken with the jaws shut, like the later looks
    print("pill at X%.1f Y%.1f, pixel with jaws closed %.0f %.0f" % (px, py, p0["u"], p0["v"]), flush=True)
    for z in [h for h in (TOP - 1.5 * i for i in range(20)) if h >= 91.0]:
        M.moveto(x=px, y=py + 26.0 + 6.2, z=125.0)      # jaws 26 mm to the plus-Y side of the pill
        M.moveto(z=z)
        M.moveto(y=py + 8.0 + 6.2)                      # sweep 18 mm toward it
        M.moveto(z=125.0)
        p = look("after_Z%.1f" % z)
        d = p and math.hypot(p["ru"] - p0["ru"], p["rv"] - p0["rv"])
        log.append({"z": z, "pixel": p and [p["u"], p["v"]], "moved_px": d and round(d, 1)})
        print("sweep at Z%.1f: %s" % (z, "pill not seen" if not p else "moved %.0f px (%.1f mm)" % (d, d / 7.4)), flush=True)
        if not p or d > 8:
            break
    json.dump({"pill_xy": [px, py], "start_pixel": [p0["u"], p0["v"]], "sweeps": log}, open(NAME + ".json", "w"))
finally:
    try:
        M.moveto(z=200.0, c=0.0)
        M.api("/api/gripper", {"to": "a"}); time.sleep(0.8)
        M.moveto(x=M.HOME[0], y=M.HOME[1], z=200.0)
    finally:
        M.enable(False)
        print("movement locked")
