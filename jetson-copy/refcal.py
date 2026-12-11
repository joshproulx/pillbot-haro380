#!/usr/bin/env python3
"""Find where a pill must appear in the wrist picture, at the aiming height, for the jaws to close on it centred.
Method: get a pill into the jaws, set it down, rise straight up to the aiming height, and see where it shows.
Also corrects the tower map's shift from where the tower camera sees the same pill. Run on the Jetson."""
import json, math, sys, time
import sorter, vision
C = sorter.CFG; C["aim_fix"] = False
sorter.api("/api/enable", {"on": True})
T = (232.0, -10.0)
sorter.moveto(z=100) if abs(sorter.api("/status")["arm"]["cartesian"][4]) > 1 else None
if abs(sorter.api("/status")["arm"]["cartesian"][4]) > 1:
    sorter.moveto(x=190, y=2.9); sorter.moveto(b=0)
sorter.moveto(z=202, c=0)
held = False
if len(sys.argv) > 2:   # tool point given by hand for a tilted pick at heading 0
    tx, ty = float(sys.argv[1]), float(sys.argv[2]); f = max(tx, 190.0) / tx
    p = {"kind": "given", "x": tx - 48.75, "y": ty, "plan": {"tilt": 30.0, "c": 0.0, "x": tx, "y": ty, "ax": tx * f, "ay": ty * f, "z": 84.4}}
    gap, c, data = sorter.pick(p); open("runs/ref_pick.jpg", "wb").write(data)
    print("tilted pick, gap", gap, flush=True)
    held = gap >= C["min_gap_px"]
    if not held:
        sorter.grip("a", 0.3); sorter.moveto(z=202); sorter.joints(C["park"])
else:
  for off in [(0, 0), (-8, 0), (8, 0), (0, -7), (0, 7), (-15, 0), (15, 0)]:
    pills = [p for p in sorter.look() if p["ok"] and not p["plan"] and p["turn"] == 0.0 and math.hypot(p["x"] - T[0], p["y"] - T[1]) > 30]
    if not pills: sys.exit("no pill in straight-down reach lying square to the jaws")
    p = max(pills, key=lambda p: p["near"])
    p["x"] += off[0]; p["y"] += off[1]
    gap, c, data = sorter.pick(p)
    print("try offset", off, p["kind"], "gap", gap, flush=True)
    if gap >= C["min_gap_px"]:
        held = True; break
    sorter.grip("a", 0.3); sorter.moveto(z=202)
if not held: sys.exit("could not get a pill into the jaws")
out = {"rows": []}
for c in (0.0, 45.0, 90.0, -45.0, 0.0):
    sorter.moveto(z=202); sorter.moveto(x=T[0], y=T[1], c=c); sorter.moveto(z=95.5); sorter.grip("a", 0.8); sorter.moveto(z=C["aim_z"]); time.sleep(0.6)
    img, data = sorter.snap("wrist"); open("runs/ref_%d.jpg" % c, "wb").write(data)
    b = vision.aim_blob(img, (600, 200), 600)
    sorter.moveto(z=150)
    seen = [q for q in sorter.look() if math.hypot(q["x"] - T[0], q["y"] - T[1]) < 35]
    row = {"c": c, "blob": b and [round(v) for v in b[:3]], "tower": seen and [round(seen[0]["x"] - T[0], 1), round(seen[0]["y"] - T[1], 1)]}
    out["rows"].append(row); print(row, flush=True)
    sorter.joints(C["board_ready"]); sorter.moveto(x=T[0], y=T[1], z=202, c=c); sorter.moveto(z=95); sorter.grip("b", 1.0); sorter.moveto(z=150)
sorter.moveto(z=202, c=0); sorter.moveto(x=T[0], y=T[1]); sorter.moveto(z=95.5); sorter.grip("a", 0.8); sorter.moveto(z=202)
json.dump(out, open("refcal.json", "w")); sorter.joints(C["park"])
