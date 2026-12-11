#!/usr/bin/env python3
"""Photograph the whole board and the tray with the wrist camera. No contact. Runs on the Mac.

All at Z200 (jaw tips 106 mm above the board). At that height the camera sees a patch 23 to 100 mm nearer the
base than the hand and about 83 mm to each side. Nine stops cover the board, five look into the tray
compartments. The last compartment is looked at with the hand turned 90 degrees, because the unturned
position is out of reach. Ends at home, unturned, locked.
"""
import json, sys, time
import benchmac as M

STOPS = [("board", x, y, 0.0) for x in (180.0, 250.0, 320.0) for y in (-75.0, 0.0, 75.0)]
STOPS += [("tray%d" % (i + 1), cx + 60.0, 158.0, 0.0) for i, cx in enumerate((67.0, 112.0, 157.0, 202.0))]
STOPS += [("tray5", 247.0, 98.0, -90.0)]
out = []
try:
    s = M.status()["arm"]
    if s["state"] != "Idle" or max(abs(a - b) for a, b in zip(s["cartesian"][:3], M.HOME)) > 1:
        sys.exit("arm is not Idle at home: %s" % s)
    M.enable(True)
    for i, (name, x, y, c) in enumerate(STOPS):
        t0 = time.time()
        M.moveto(x=x, y=y, z=200.0, c=c)
        time.sleep(1.0)
        f = "survey1_%02d_%s_X%.0f_Y%.0f_C%.0f.jpg" % (i, name, x, y, c)
        M.snap(f)
        out.append({"name": name, "hand": [x, y, 200.0], "c": c, "file": f, "seconds": round(time.time() - t0, 2)})
        print(f, "%.1f s" % (time.time() - t0), flush=True)
    json.dump(out, open("survey1.json", "w"))
finally:
    try:
        M.moveto(z=200.0, c=0.0)
        M.moveto(x=M.HOME[0], y=M.HOME[1], z=200.0)
    finally:
        M.enable(False)
        print("movement locked")
