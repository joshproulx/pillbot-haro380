#!/usr/bin/env python3
"""Measure how a pill moves in the wrist picture when the hand moves, at the aiming height. Run on the Jetson."""
import sys, time, json
import sorter, vision
sorter.api("/api/enable", {"on": True})
pills = [p for p in sorter.look() if p["ok"] and not p["plan"]]
if not pills: sys.exit("no pill in straight-down reach")
p = max(pills, key=lambda p: p["near"]); print("using", p["kind"], round(p["x"], 1), round(p["y"], 1))
sorter.joints(sorter.CFG["board_ready"]); sorter.grip("a", 0.1)
sorter.moveto(x=p["x"], y=p["y"], z=202, c=0); sorter.moveto(z=125)
out = []
for dx, dy in ((0, 0), (6, 0), (-6, 0), (0, 0), (0, 6), (0, -6), (0, 0)):
    sorter.moveto(x=p["x"] + dx, y=p["y"] + dy); time.sleep(0.6)
    b = vision.aim_blob(sorter.snap("wrist")[0]); out.append((dx, dy, b)); print(dx, dy, b and [round(v) for v in b[:3]], flush=True)
sorter.moveto(z=202); sorter.joints(sorter.CFG["park"])
