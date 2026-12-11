"""Collect wrist-camera sightings of one red tablet from many known hand poses."""
import sys, math, time, json
import cv2, numpy as np
import sorter as S

def red(img):
    roi = cv2.GaussianBlur(img[0:560], (9, 9), 0)
    lab = cv2.cvtColor(roi, cv2.COLOR_BGR2LAB).astype(np.float32)
    bg = np.median(lab.reshape(-1, 3), axis=0)
    mask = ((lab[:, :, 1] - bg[1]) > 22).astype(np.uint8) * 255
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((9, 9), np.uint8))
    n, _, st, cen = cv2.connectedComponentsWithStats(mask)
    c = [(st[i][4], cen[i]) for i in range(1, n) if st[i][4] > 1200 and st[i][0] > 2 and st[i][1] > 2
         and st[i][0] + st[i][2] < roi.shape[1] - 2 and st[i][1] + st[i][3] < roi.shape[0] - 2]
    if len(c) != 1:
        return None
    return [float(c[0][1][0]), float(c[0][1][1]), int(c[0][0])]

T = (272.0, 30.0)
pills = S.look()
reds = [p for p in pills if p["kind"] == "red" and 180 < p["x"] < 300 and p["y"] > -100]
for q in reds:
    print("red", round(q["x"],1), round(q["y"],1), q["edge"], round(q["long"]), round(q["short"]))
    if q["edge"]:
        q["y"] -= 4
if not reds:
    sys.exit("no reachable red tablet")
p = max(reds, key=lambda q: q["near"])
gap, _, _ = S.pick(p)
if gap < S.CFG["min_gap_px"]:
    S.grip("a"); S.moveto(z=202, c=0); sys.exit("missed the red tablet")
S.moveto(z=202, c=0); S.moveto(x=T[0], y=T[1]); S.moveto(z=96); S.grip("a", 0.8); S.moveto(z=202)
after = S.look()
cand = [q for q in after if q["kind"] == "red" and math.hypot(q["x"] - T[0], q["y"] - T[1]) < 25]
if len(cand) != 1:
    sys.exit("cannot find the red tablet after setting it down")
t = cand[0]
near = [round(math.hypot(q["x"] - t["x"], q["y"] - t["y"])) for q in after if q is not t]
print("target red at X%.1f Y%.1f; nearest other pill %s mm" % (t["x"], t["y"], min(near)), flush=True)
obs = []
S.joints(S.CFG["board_ready"])
plan = []
for z in (202, 165, 130):
    for dx in (25, 50, 75, 100):
        for dy in (-35, 0, 35):
            plan.append((t["x"] + dx, t["y"] + dy, z, 0))
for b in (-15, -30):
    for z in (202, 160):
        for dx in (-45, -15, 15, 45, 75):
            for dy in (-30, 0, 30):
                plan.append((t["x"] + dx, t["y"] + dy, z, b))
for x, y, z, b in plan:
    try:
        S.moveto(x=x, y=y, z=z, b=b)
    except S.Stop:
        continue
    time.sleep(0.55)
    img, _ = S.snap("wrist")
    f = red(img)
    obs.append({"P": [x, y, z], "b": b, "px": f})
    if f:
        print("P %.0f %.0f %.0f b %d -> %.0f %.0f" % (x, y, z, b, f[0], f[1]), flush=True)
S.moveto(b=0, z=202)
json.dump({"target": [t["x"], t["y"]], "obs": obs}, open("runs/wcal2.json", "w"))
print(sum(1 for o in obs if o["px"]), "sightings of", len(obs), "poses")
S.joints(S.CFG["park"])
