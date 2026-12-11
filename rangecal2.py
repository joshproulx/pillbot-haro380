"""Calibrate the wrist camera at tilt 30 with one red tablet set down under the tips:
for each height above it, record where it appears and how far it shifts for a 12 mm sideways slide."""
import sys, json, time, math
import cv2, numpy as np
import sorter as S

def red(img):
    roi = cv2.GaussianBlur(img[0:600], (9, 9), 0)
    lab = cv2.cvtColor(roi, cv2.COLOR_BGR2LAB).astype(np.float32)
    bg = np.median(lab.reshape(-1, 3), axis=0)
    hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
    mask = (((lab[:, :, 1] - bg[1]) > 22) & ((hsv[:, :, 0] < 5) | (hsv[:, :, 0] > 168))).astype(np.uint8) * 255   # red, not the orange pads
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((7, 7), np.uint8))
    n, _, st, cen = cv2.connectedComponentsWithStats(mask)
    c = [(st[i][4], cen[i]) for i in range(1, n) if st[i][4] > 800]
    if not c:
        return None
    a, ce = max(c, key=lambda t: t[0])
    return float(ce[0]), float(ce[1]), int(a)

S.CFG["turn_hand"] = False
pills = S.look()
c = [p for p in pills if p["ok"] and p["kind"] == "red"]
if not c:
    sys.exit("no reachable red tablet")
p = max(c, key=lambda q: q["near"])
gap, _, _ = S.pick(p)
print("picked red gap", gap, flush=True)
if gap < 60:
    S.grip("a"); S.moveto(z=202, c=0); sys.exit("missed the pick")
others = [q for q in pills if q is not p]
def room(y):
    return min([abs(q["y"] - y) for q in others if 235 < q["x"] < 300] + [99])
y0 = max(range(-60, 31, 5), key=room)
Pr = np.array([215.0, float(y0), 84.0])
S.moveto(z=170, c=0); S.moveto(x=Pr[0], y=Pr[1], z=170, b=-30); S.moveto(z=Pr[2]); S.grip("a", 1.2)
out = []
for k in (12, 20, 30, 40, 55, 70, 85, 100, 120, 138):
    S.moveto(x=Pr[0], y=Pr[1], z=Pr[2] + k); time.sleep(0.7); a = red(S.snap("wrist")[0])
    S.moveto(y=Pr[1] + 12); time.sleep(0.7); b = red(S.snap("wrist")[0])
    S.moveto(y=Pr[1])
    if a and b:
        out.append([k, a[0], a[1], b[0] - a[0], b[1] - a[1]])
        print("height %3d: tablet at (%.0f, %.0f), shift for 12 mm: %.0f px sideways, %.0f px up-down" % (k, a[0], a[1], b[0] - a[0], b[1] - a[1]), flush=True)
    else:
        print("height %3d: tablet not found" % k, flush=True)
json.dump(out, open("runs/range_cal.json", "w"))
S.moveto(z=170); S.moveto(b=0, z=202); S.joints(S.CFG["park"])
