#!/usr/bin/env python3
"""Find where the tilted jaw tips really are: sweep the closed tips outward past a pill at several heights and
side positions and see, from the tower camera, which sweep first moves it. Run on the Jetson."""
import sys, time
import sorter
C = sorter.CFG
sorter.api("/api/enable", {"on": True})
px, py = float(sys.argv[1]), float(sys.argv[2])
def moved():
    c = [q for q in sorter.look() if q["x"] > px + 12 and abs(q["y"] - py) < 45 and q["x"] < 285]
    return c and (round(c[0]["x"], 1), round(c[0]["y"], 1), c[0]["kind"])
for z in (81.0, 79.5, 78.0):
    for dy in (0.0, -9.0, 9.0):
        sorter.joints(C["board_ready"]); sorter.grip("b", 0.4)
        sorter.moveto(x=190, y=py + dy, z=202, c=0); sorter.moveto(z=100); sorter.moveto(b=30); sorter.moveto(x=165, y=py + dy); sorter.moveto(z=z)
        sorter.moveto(x=262, y=py + dy)
        sorter.moveto(z=100); sorter.moveto(b=0); sorter.moveto(z=202); sorter.grip("a", 0.2)
        m = moved(); print("sweep Z%.1f side %+.0f -> %s" % (z, dy, m or "not moved"), flush=True)
        if m: sys.exit(0)
