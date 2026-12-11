"""Measure how turning the hand shifts the jaws: set one tablet down at the same arm position with the hand turned different ways."""
import sys, math, time, json
import sorter as S
S.CFG["aim_fix"] = False; S.CFG["turn_hand"] = False
pills = S.look()
c = [p for p in pills if p["kind"] == "round" and 180 < p["x"] < 300 and -90 < p["y"] < 70]
p = max(c, key=lambda q: q["near"])
gap, _, _ = S.pick(p)
print("start: round at X%.1f Y%.1f gap %d" % (p["x"], p["y"], gap), flush=True)
if gap < S.CFG["min_gap_px"]:
    S.grip("a"); S.moveto(z=202); sys.exit("first pick missed")
others = [q for q in pills if q is not p]
x, y = 240.0, -10.0
out = []
for c in (0, 90, -90, 45, -45, 0):
    S.moveto(z=202); S.moveto(x=x, y=y, c=c); S.moveto(z=96); S.grip("a", 0.8); S.moveto(z=202)
    now = S.look()
    new = [q for q in now if not any(math.hypot(q["u"] - a["u"], q["v"] - a["v"]) < 18 for a in others) and math.hypot(q["x"] - x, q["y"] - y) < 30]
    if len(new) == 1:
        q = new[0]; out.append((c, q["x"] - x, q["y"] - y))
        print("turn %4d: tablet at dX %+.1f dY %+.1f from the arm point" % (c, q["x"] - x, q["y"] - y), flush=True)
    else:
        print("turn %d: not found cleanly (%d)" % (c, len(new)), flush=True)
    S.joints(S.CFG["board_ready"]); S.moveto(x=x, y=y, z=202, c=c); S.moveto(z=95); S.grip("b", 1.0); S.moveto(z=150); time.sleep(0.5)
    g, _ = S.vision.grip_gap(S.snap("wrist")[0])
    if g < S.CFG["min_gap_px"]:
        print("lost the tablet (gap %d)" % g, flush=True); S.grip("a"); break
try:
    S.moveto(z=202, c=0); S.moveto(x=x, y=y); S.moveto(z=96); S.grip("a", 0.8); S.moveto(z=202)
except Exception as e:
    print(e)
json.dump(out, open("runs/rottour.json", "w"))
S.joints(S.CFG["park"])
