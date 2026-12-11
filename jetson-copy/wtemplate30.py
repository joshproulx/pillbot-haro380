"""Wrist-camera reference pictures at tilt 40: set a tablet down from the tilted pads (so it lies under the tips),
then back away along the iPad's line of sight by known distances and photograph it each time."""
import sys, time, json, math
import numpy as np
import sorter as S
TILT = 30.0
RAY_UP = np.array([0.457, -0.579, 0.675])   # from a bottle mouth toward the iPad, unit length
pills = S.look()
c = [p for p in pills if p["ok"] and p["kind"] in ("round", "tan") and p["near"] > 90]
p = max(c, key=lambda q: q["near"])
gap, _, _ = S.pick(p)
print("picked", p["kind"], "gap", gap, flush=True)
if gap < S.CFG["min_gap_px"]:
    S.grip("a"); S.moveto(z=202, c=0); sys.exit("missed the pick")
others = [q for q in pills if q is not p]
def room(y):
    return min([abs(q["y"] - y) for q in others if 240 < q["x"] < 320] + [99])
y0 = max(range(-60, 41, 5), key=room)
Pr = np.array([215.0, float(y0), 84.0])
S.moveto(z=170, c=0); S.moveto(x=Pr[0], y=Pr[1], z=170, b=-TILT); S.moveto(z=Pr[2])
S.grip("a", 1.2)
out = {"release": Pr.tolist(), "tilt": TILT, "shots": []}
for k, ox, oy in [(0,0,0),(10,0,0),(20,0,0),(30,0,0),(40,0,0),(40,10,0),(40,0,10),(55,0,0),(70,0,0),(90,0,0),(110,0,0)]:
    P = Pr + np.array([ox, oy, k], float)
    S.moveto(x=float(P[0]), y=float(P[1]), z=float(P[2])); time.sleep(0.7)
    tag = "%03d_%d_%d" % (k, ox, oy)
    open("runs/wv_%s.jpg" % tag, "wb").write(S.snap("wrist")[1])
    out["shots"].append([k, ox, oy, P.tolist()])
    print("shot", tag, P.round(1), flush=True)
json.dump(out, open("runs/wtemplate30.json", "w"))
S.moveto(z=170); S.moveto(b=0, z=202)
after = S.look()
new = [q for q in after if not any(math.hypot(q["u"] - a["u"], q["v"] - a["v"]) < 20 for a in others)]
for q in new:
    print("tablet now at X%.1f Y%.1f: %.1f mm out from the arm point, %.1f sideways" % (q["x"], q["y"], q["x"] - Pr[0], q["y"] - Pr[1]))
