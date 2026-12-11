"""Find a bottle mouth in arm coordinates using the iPad picture.
Steer the orange pads onto the mouth's pixel at two heights (that fixes the true line of sight),
then walk down that line until the bottle's near rim starts hiding the pads.
usage: mouthfind.py name mouth_u mouth_v [tilt]"""
import sys, json, time, math
import cv2, numpy as np
import sorter as S
name, mu, mv = sys.argv[1], float(sys.argv[2]), float(sys.argv[3])
tilt = float(sys.argv[4]) if len(sys.argv) > 4 else 30.0
Z1 = float(sys.argv[5]) if len(sys.argv) > 5 else 220.0
Z2 = float(sys.argv[6]) if len(sys.argv) > 6 else 198.0
m = np.array([mu, mv])
last = [None]

def pads(tag=None):
    time.sleep(0.9)
    img, data = S.snap("ipad")
    if tag:
        open("runs/mf_%s_%s.jpg" % (name, tag), "wb").write(data)
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    mask = ((hsv[:, :, 0] >= 5) & (hsv[:, :, 0] <= 22) & (hsv[:, :, 1] > 150) & (hsv[:, :, 2] > 140)).astype(np.uint8)
    mask[600:, :] = 0  # bottle labels
    n, lab, st, cen = cv2.connectedComponentsWithStats(mask)
    c = [i for i in range(1, n) if st[i][4] > 60]
    if not c:
        return None
    ref = last[0] if last[0] is not None else np.array([747.0, 432.0])
    i = min(c, key=lambda i: math.hypot(cen[i][0] - ref[0], cen[i][1] - ref[1]))
    ys, xs = np.where(lab == i)
    bottom = ys.max()
    tip = np.array([xs[ys >= bottom - 3].mean(), float(bottom)])
    last[0] = np.array(cen[i])
    return tip, int(st[i][4])

def here():
    return np.array(S.api("/status")["arm"]["cartesian"][:3])

def go(p):
    S.moveto(x=float(p[0]), y=float(p[1]), z=float(p[2]))

def servo(z):
    p = here(); p[2] = z; go(p)
    t0, _ = pads()
    q = p.copy(); q[0] -= 12; go(q); tx, _ = pads()
    q = p.copy(); q[1] += 12 if p[1] < 0 else -12; go(q); ty, _ = pads()
    J = np.column_stack([(tx - t0) / -12.0, (ty - t0) / (12.0 if p[1] < 0 else -12.0)])
    go(p); t = t0
    for i in range(8):
        t, area = pads()
        err = m - t
        print("  z %.0f step %d pads at %s err %s" % (z, i, t.round(1), err.round(1)), flush=True)
        if np.hypot(*err) < 2.5:
            break
        d = np.linalg.solve(J, err)
        n = max(1.0, np.hypot(*d) / 30.0)
        p[:2] += d / n
        go(p)
    return p.copy(), J

S.joints(S.CFG["board_ready"]); S.grip("b", 0.2)
S.moveto(x=300, y=0, z=215, b=-tilt); S.moveto(x=330); S.moveto(z=Z1)
out = {"name": name, "mouth_px": [mu, mv], "tilt": tilt}
try:
    p1, J1 = servo(Z1)
    p2, J2 = servo(Z2)
    ray = (p2 - p1) / np.linalg.norm(p2 - p1)
    print("line of sight: P1 %s P2 %s direction %s" % (p1.round(1), p2.round(1), ray.round(3)), flush=True)
    out.update({"p1": p1.tolist(), "p2": p2.tolist(), "ray": ray.tolist(), "walk": []})
    base_area = None
    for k in range(0, 40):
        p = p2 + ray * (4.0 * k) / abs(ray[2]) * 1.0
        try:
            go(p)
        except S.Stop as e:
            print("  stopped by reach check at", p.round(1), e, flush=True); break
        r = pads("walk%02d" % k)
        if r is None:
            print("  pads not visible at z %.0f" % p[2], flush=True); out["walk"].append([p.tolist(), None, 0]); break
        t, area = r
        base_area = area if base_area is None else max(base_area, area)
        print("  walk z %.1f pads at %s (target %s) orange %d" % (p[2], t.round(1), m.round(0), area), flush=True)
        out["walk"].append([p.tolist(), t.tolist(), area])
        if area < 0.6 * base_area:
            print("  pads being hidden: rim reached near z %.1f" % p[2], flush=True); break
finally:
    json.dump(out, open("runs/mouth_%s.json" % name, "w"))
    cur = here()
    try:
        S.moveto(z=min(cur[2] + 40, 206 + 0.6 * tilt - 1)); S.moveto(x=300, y=0, z=215); S.moveto(b=0, z=202)
    except Exception as e:
        print("retreat problem:", e)
