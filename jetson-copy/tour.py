"""Calibrate tower picture -> arm position by carrying one tablet around the board.
Each stop: set the tablet down at a known arm position, park, photograph, pick it up again from the same spot."""
import sys, math, time, json
import sorter as S
S.CFG["aim_fix"] = False; S.CFG["turn_hand"] = False
pills = S.look()
c = [p for p in pills if 180 < p["x"] < 300 and -90 < p["y"] < 70 and p["long"] < 80 and p["short"] > 43 and p["da"] < 15]
print([(q["kind"], round(q["x"]), round(q["y"]), round(q["long"]), round(q["short"])) for q in pills], flush=True)
if not c:
    sys.exit("no reachable round tablet")
p = min(c, key=lambda q: math.hypot(q["x"] - 246, q["y"] + 19))
gap, _, _ = S.pick(p)
print("start: round at map X%.1f Y%.1f gap %d" % (p["x"], p["y"], gap), flush=True)
if gap < S.CFG["min_gap_px"]:
    S.grip("a"); S.moveto(z=202); sys.exit("first pick missed")
others = [q for q in pills if q is not p]
pts = []
grid = [(x, y) for x in (198, 226, 254, 280) for y in (-62, -28, 8, 42)]
for x, y in grid:
    if any(math.hypot(x - q["x"], y - q["y"]) < 30 for q in others):
        continue
    try:
        S.moveto(z=202); S.moveto(x=x, y=y); S.moveto(z=96)
    except S.Stop as e:
        print("cannot reach X%d Y%d: %s" % (x, y, e), flush=True)
        S.moveto(z=202); continue
    S.grip("a", 0.8); S.moveto(z=202)
    now = S.look()
    old = [(q["u"], q["v"]) for q in others]
    new = [q for q in now if not any(math.hypot(q["u"] - a, q["v"] - b) < 18 for a, b in old)]
    pred_u = S.CFG["u0"] + (x - S.CFG["x0"]) * S.CFG["px_per_mm"]; pred_v = S.CFG["v0"] - y * S.CFG["px_per_mm"]
    new = [q for q in new if math.hypot(q["u"] - pred_u, q["v"] - pred_v) < 90]
    if len(new) == 1:
        q = new[0]; pts.append((q["u"], q["v"], x, y))
        print("X%d Y%d -> u%.1f v%.1f (predicted u%.0f v%.0f)" % (x, y, q["u"], q["v"], pred_u, pred_v), flush=True)
    else:
        print("X%d Y%d -> tablet not found cleanly (%d candidates)" % (x, y, len(new)), flush=True)
    S.joints(S.CFG["board_ready"]); S.moveto(x=x, y=y, z=202); S.moveto(z=95); S.grip("b", 1.0); S.moveto(z=150); time.sleep(0.5)
    g, _ = S.vision.grip_gap(S.snap("wrist")[0])
    if g < S.CFG["min_gap_px"]:
        print("lost the tablet at X%d Y%d (gap %d)" % (x, y, g), flush=True)
        S.grip("a"); break
if True:
    try:
        S.moveto(z=202); S.moveto(x=240, y=-10); S.moveto(z=97); S.grip("a", 0.8); S.moveto(z=202)
    except Exception as e:
        print("final set-down problem:", e)
json.dump(pts, open("runs/tour_points.json", "w"))
print(len(pts), "points saved")
S.joints(S.CFG["park"])
