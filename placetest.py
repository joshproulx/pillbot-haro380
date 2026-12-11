"""Pick one pill, set it down with the hand tilted, and report where it landed.
usage: placetest.py tilt x z [kind]   (it picks a free Y itself)"""
import sys, math, time
import sorter as S
tilt, x, z = [float(v) for v in sys.argv[1:4]]
kind = sys.argv[4] if len(sys.argv) > 4 else "tan"
before = S.look()
c = [p for p in before if p["ok"] and p["kind"] == kind]
if not c:
    sys.exit("no reachable %s pill" % kind)
p = max(c, key=lambda p: p["near"])
others = [q for q in before if q is not p]
def room(y):
    return min([abs(q["y"] - y) for q in others if x - 10 < q["x"] < x + 150] + [99])
y = max(range(-70, 51, 5), key=room)
print("lane Y%d has %.0f mm of room" % (y, room(y)))
gap, _, _ = S.pick(p)
print("picked %s at X%.1f Y%.1f gap %d" % (kind, p["x"], p["y"], gap), flush=True)
if gap < S.CFG["min_gap_px"]:
    S.grip("a"); S.moveto(z=202, c=0); sys.exit("missed the pick")
S.moveto(z=170, c=0)
S.moveto(x=x, y=y, z=170, b=-tilt)
got = S.moveto(z=z)
print("released at", [round(v, 1) for v in got["cartesian"][:6]], "joints", [round(v, 1) for v in got["angles"][:6]])
S.grip("a", 1.2)
S.moveto(z=170)
S.moveto(b=0, z=202)
after = S.look(save="runs/placetest.jpg")
new = [q for q in after if not any(math.hypot(q["u"] - a["u"], q["v"] - a["v"]) < 20 for a in others)]
for q in new:
    print("landed (%s): X%.1f Y%.1f ; from the arm point: dX %+.1f dY %+.1f" % (q["kind"], q["x"], q["y"], q["x"] - x, q["y"] - y))
if not new:
    print("could not find where it landed")
