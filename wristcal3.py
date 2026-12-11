#!/usr/bin/env python3
"""The wrist pixel under the hand's axis at lower heights. No contact. Runs on the Mac.

The hand goes over the red tablet (X200 Y0, found by wristcal2), then at Z150, Z125 and Z110 turns 20 degrees
each way. Lowest point leaves the jaw tips 16 mm above the board. Ends at home, unturned, locked.
"""
import json, sys, time
import benchmac as M

X, Y = 200.0, 0.0
out = []
try:
    s = M.status()["arm"]
    if s["state"] != "Idle" or max(abs(a - b) for a, b in zip(s["cartesian"][:3], M.HOME)) > 1:
        sys.exit("arm is not Idle at home: %s" % s)
    M.enable(True)
    M.moveto(x=X, y=Y, z=200.0, c=0.0)
    i = 0
    for z in (150.0, 125.0, 110.0):
        for c in (0.0, 20.0, -20.0, 0.0):
            got = M.moveto(x=X, y=Y, z=z, c=c)
            time.sleep(1.0)
            px = M.red_tablet(M.snap("wristcal3_%d.jpg" % i))
            out.append({"z": z, "c": c, "px": px})
            print("Z%.0f turn %+.0f -> red tablet at pixel %s" % (z, c, px), flush=True)
            i += 1
    json.dump(out, open("wristcal3.json", "w"))
finally:
    try:
        M.moveto(z=200.0, c=0.0)
        M.moveto(x=M.HOME[0], y=M.HOME[1], z=200.0)
    finally:
        M.enable(False)
        print("movement locked")
