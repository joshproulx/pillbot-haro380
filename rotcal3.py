#!/usr/bin/env python3
"""Measure where the jaws really are when the hand is turned. Holds one pill, sets it down at the same commanded
spot with the hand at several headings, and reads where it lands from the tower camera. Run on the Jetson."""
import json, math, sys, time
import numpy as np
import sorter
C = sorter.CFG
C["aim_fix"] = False
sorter.api("/api/enable", {"on": True})
T = (232.0, -10.0)
def near(pills, x, y, lim):
    c = [q for q in pills if math.hypot(q["x"] - x, q["y"] - y) < lim]
    return min(c, key=lambda q: math.hypot(q["x"] - x, q["y"] - y)) if c else None
pills = sorter.look()
cand = [p for p in pills if p["ok"] and (not p["plan"] or abs(p["plan"]["c"]) < 10)]
if len(sys.argv) > 2:   # pill position given by hand: tilted pick, hand heading 0
    px, py = float(sys.argv[1]), float(sys.argv[2])
    tx = px + 48.75; f = max(tx, 190.0) / tx
    cand = [{"kind": "given", "x": px, "y": py, "near": 0, "plan": {"tilt": 30.0, "c": 0.0, "x": tx, "y": py, "ax": tx * f, "ay": py * f, "z": 84.4}}]
if not cand: sys.exit("nothing pickable")
p = max(cand, key=lambda p: p["near"]); print("using", p["kind"], round(p["x"]), round(p["y"]), "tilted" if p["plan"] else "straight", flush=True)
x0, y0 = p["x"], p["y"]
sorter.pick(p)
sorter.moveto(z=202, c=0)
rows = []
for c in (0.0, 45.0, 90.0, -45.0, -90.0, 0.0):
    sorter.moveto(x=T[0], y=T[1], z=202, c=c); sorter.moveto(z=96.5); sorter.grip("a", 0.8); sorter.moveto(z=150)
    seen = near(sorter.look(), T[0], T[1], 30)
    if not seen:
        print("heading", c, ": no pill near the test spot (pick or hold failed)"); break
    rows.append((c, seen["x"] - T[0], seen["y"] - T[1])); print("heading %5.0f: pill lands %+.1f, %+.1f mm from the commanded spot" % rows[-1], flush=True)
    sorter.joints(C["board_ready"]); sorter.moveto(x=T[0], y=T[1], z=202, c=c); sorter.moveto(z=95); sorter.grip("b", 1.0); sorter.moveto(z=150)
if len(rows) >= 4:
    sorter.moveto(x=T[0], y=T[1], z=202, c=0); sorter.moveto(z=96.5); sorter.grip("a", 0.8)
    A, b = [], []
    for c, mx, my in rows:
        t = math.radians(c); A += [[math.cos(t), -math.sin(t), 1, 0], [math.sin(t), math.cos(t), 0, 1]]; b += [mx, my]
    sol, res = np.linalg.lstsq(np.array(A), np.array(b), rcond=None)[:2]
    err = np.array(A) @ sol - np.array(b)
    print("jaw offset from the turning axis d = (%.1f, %.1f) mm; constant part (%.1f, %.1f); worst fit error %.1f mm" % (sol[0], sol[1], sol[2], sol[3], abs(err).max()))
    json.dump({"d": [float(sol[0]), float(sol[1])], "const": [float(sol[2]), float(sol[3])], "rows": rows}, open("jaw_offset.json", "w"))
sorter.moveto(z=202, c=0); sorter.joints(C["park"])
