#!/usr/bin/env python3
"""Which wrist pixel lies straight under the hand. No contact. Runs on the Mac.

The hand stays over one spot and turns about its own vertical axis, 20 degrees each way, at Z200 and Z170.
The camera rides on the pincher, so the scene turns around the pixel under the hand's axis.
Ends at home, hand unturned, movement locked.
"""
import json, sys, time
import benchmac as M

X, Y, _ = M.HOME
out = []
try:
    s = M.status()["arm"]
    if s["state"] != "Idle" or max(abs(a - b) for a, b in zip(s["cartesian"][:3], M.HOME)) > 1:
        sys.exit("arm is not Idle at home: %s" % s)
    M.enable(True)
    i = 0
    for z in (200.0, 170.0):
        for c in (0.0, 20.0, 0.0, -20.0, 0.0):
            got = M.moveto(x=X, y=Y, z=z, c=c)
            time.sleep(1.0)
            px = M.red_tablet(M.snap("wristcal2_%d.jpg" % i))
            out.append({"z": z, "c": c, "reported_c": got["c"], "px": px})
            print("Z%.0f turn %+.0f (reported C %.1f) -> red tablet at pixel %s" % (z, c, got["c"], px), flush=True)
            i += 1
    json.dump(out, open("wristcal2.json", "w"))
finally:
    try:
        M.moveto(x=X, y=Y, z=200.0, c=0.0)
    finally:
        M.enable(False)
        print("movement locked")
