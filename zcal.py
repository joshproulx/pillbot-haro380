#!/usr/bin/env python3
"""Find the real height of the board under the jaw tips: with the hand straight down and the jaws shut, sweep
toward a pill at lower and lower heights until the tower camera sees the pill move. Run on the Jetson."""
import sys, time, math
import sorter
C = sorter.CFG
sorter.api("/api/enable", {"on": True})
def tan():
    c = [q for q in sorter.look() if q["x"] > 215 and q["y"] < -60]
    return c and c[0]
p = tan()
if not p: sys.exit("target pill not seen")
print("target", p["kind"], round(p["x"], 1), round(p["y"], 1), flush=True)
for z in (99.0, 96.0, 93.0, 90.0, 87.0, 84.0):
    sorter.joints(C["board_ready"]); sorter.grip("b", 0.4)
    sorter.moveto(x=p["x"] + 32, y=p["y"] + 6, z=202, c=0); sorter.moveto(z=z); sorter.moveto(x=p["x"] - 22)
    sorter.moveto(z=202); sorter.grip("a", 0.2)
    q = tan()
    d = q and math.hypot(q["x"] - p["x"], q["y"] - p["y"])
    print("sweep at Z%.0f: pill %s" % (z, "moved %.0f mm to X%.0f Y%.0f" % (d, q["x"], q["y"]) if q and d > 4 else ("not moved" if q else "not seen")), flush=True)
    if not q or d > 4: break
