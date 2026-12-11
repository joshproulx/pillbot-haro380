"""Hand tools for finding bottle mouths with the hand tilted 30 degrees.
  bottle.py servo u v z [dz_probe]   steer the pads onto iPad pixel (u,v) at height z; save wrist picture
  bottle.py rel dx dy dz             move by that much; save wrist picture; print where the pads show in the iPad
  bottle.py away                     pull back over the board and level the hand"""
import sys, json, time, math
import cv2, numpy as np
import sorter as S
TILT = 30.0
STATE = "runs/bottle_state.json"

def pads():
    time.sleep(0.9)
    img, data = S.snap("ipad")
    open("runs/bt_ipad.jpg", "wb").write(data)
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    mask = ((hsv[:, :, 0] >= 5) & (hsv[:, :, 0] <= 22) & (hsv[:, :, 1] > 150) & (hsv[:, :, 2] > 140)).astype(np.uint8)
    mask[610:, :] = 0
    n, lab, st, cen = cv2.connectedComponentsWithStats(mask)
    c = [i for i in range(1, n) if st[i][4] > 60]
    if not c:
        return None
    try:
        ref = np.array(json.load(open(STATE))["pads"])
    except Exception:
        ref = np.array([747.0, 432.0])
    i = min(c, key=lambda i: math.hypot(cen[i][0] - ref[0], cen[i][1] - ref[1]))
    ys, xs = np.where(lab == i)
    tip = np.array([xs[ys >= ys.max() - 3].mean(), float(ys.max())])
    json.dump({"pads": [float(cen[i][0]), float(cen[i][1])]}, open(STATE, "w"))
    return tip

def here():
    return np.array(S.api("/status")["arm"]["cartesian"][:6])

def go(p):
    S.moveto(x=float(p[0]), y=float(p[1]), z=float(p[2]), c=round(math.degrees(math.atan2(p[1], p[0])), 1))

def wrist(tag):
    time.sleep(0.5)
    open("runs/bt_wrist_%s.jpg" % tag, "wb").write(S.snap("wrist")[1])

cmd = sys.argv[1]
cur = here()
if cmd == "away":
    S.moveto(z=min(cur[2] + 40, 222)); S.moveto(x=300, y=0, z=215); S.moveto(b=0, z=202); S.joints(S.CFG["park"]); sys.exit()
if abs(cur[4] + TILT) > 1:
    S.joints(S.CFG["board_ready"]); S.grip("b", 0.2)
    S.moveto(x=300, y=0, z=215, b=-TILT); S.moveto(x=330)
    json.dump({"pads": [747.0, 432.0]}, open(STATE, "w"))
if cmd == "servo":
    m = np.array([float(sys.argv[2]), float(sys.argv[3])]); z = float(sys.argv[4])
    p = here()[:3]; p[2] = z; go(p)
    t0 = pads()
    q = p.copy(); q[0] -= 12; go(q); tx = pads()
    q = p.copy(); sy = 12.0 if p[1] < 0 else -12.0; q[1] += sy; go(q); ty = pads()
    J = np.column_stack([(tx - t0) / -12.0, (ty - t0) / sy])
    go(p)
    for i in range(8):
        t = pads(); err = m - t
        if np.hypot(*err) < 2.0:
            break
        d = np.linalg.solve(J, err); n = max(1.0, np.hypot(*d) / 30.0)
        p[:2] += d / n; go(p)
    print("pads at", t.round(1), "target", m, "arm point", p.round(1))
    print("iPad pixels per mm: x", J[:, 0].round(2), "y", J[:, 1].round(2))
    if len(sys.argv) > 5:
        dz = float(sys.argv[5]); q = p.copy(); q[2] += dz; go(q); tz = pads(); go(p)
        print("iPad pixels per mm: z", ((tz - t) / dz).round(2))
    wrist("servo")
elif cmd == "at":
    p = np.array([float(v) for v in sys.argv[2:5]]); go(p)
    t = pads()
    print("arm point", p.round(1), "pads in iPad at", None if t is None else t.round(1))
    wrist(sys.argv[5] if len(sys.argv) > 5 else "at")
elif cmd in ("locate", "centre"):
    import wristcam as W
    par = W.load()
    def mouth(tag):
        time.sleep(0.8)
        img, data = S.snap("wrist"); open("runs/bt_wrist_%s.jpg" % tag, "wb").write(data)
        hsv = cv2.cvtColor(cv2.GaussianBlur(img, (9, 9), 0), cv2.COLOR_BGR2HSV)
        mask = ((hsv[:, :, 1] > 80) & (hsv[:, :, 2] > 50)).astype(np.uint8) * 255
        mask[585:, :] = 0
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((15, 15), np.uint8))
        n, lab, st, cen = cv2.connectedComponentsWithStats(mask)
        c = [i for i in range(1, n) if st[i][4] > 8000]
        if not c:
            return None
        i = min(c, key=lambda i: math.hypot(cen[i][0] - 610, cen[i][1] - 480))
        blob = (lab == i).astype(np.uint8)
        cnts = cv2.findContours(blob, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[-2]
        filled = np.zeros_like(blob); cv2.drawContours(filled, cnts, -1, 1, -1)
        hole = cv2.morphologyEx(((filled == 1) & (blob == 0)).astype(np.uint8), cv2.MORPH_OPEN, np.ones((9, 9), np.uint8))
        if hole.sum() > 4000:   # a coloured glass bottle: the mouth is the pale hole in the middle
            ys, xs = np.where(hole > 0)
            return np.array([xs.mean(), ys.mean()]), int(hole.sum())
        return np.array([cen[i][0], cen[i][1]]), int(st[i][4])
    p0 = here(); c = math.radians(p0[5]); rhat = np.array([math.cos(c), math.sin(c)]); that = np.array([-math.sin(c), math.cos(c)])
    q1 = mouth("loc1")
    S.moveto(x=float(p0[0] + 15 * that[0]), y=float(p0[1] + 15 * that[1]))
    q2 = mouth("loc2")
    S.moveto(x=float(p0[0]), y=float(p0[1]))
    if q1 is None or q2 is None:
        print("no mouth seen"); sys.exit()
    # height by picture matching: how far the scene under the tips shifts for the 15 mm sideways slide
    ia = cv2.imread("runs/bt_wrist_loc1.jpg"); ib = cv2.imread("runs/bt_wrist_loc2.jpg")
    ga = cv2.GaussianBlur(cv2.cvtColor(ia, cv2.COLOR_BGR2GRAY)[300:580, 400:900].astype(np.float32), (0, 0), 2)
    gbf = cv2.GaussianBlur(cv2.cvtColor(ib, cv2.COLOR_BGR2GRAY).astype(np.float32), (0, 0), 2)
    bestm = None
    for dxx in range(0, 380, 2):
        gb = gbf[300:580, 400 + dxx:900 + dxx]
        if gb.shape[1] < 500:
            break
        dd = ga - gb; ee = float(np.mean(np.abs(dd - dd.mean())))
        if bestm is None or ee < bestm[0]:
            bestm = (ee, dxx)
    spx = bestm[1] / 15.0
    print("picture shift %d px for 15 mm (%.1f px/mm): tips about %.0f mm above what is under them" % (bestm[1], spx, 1400.0 / max(spx, 0.1) - 100.0))
    M, gap = W.triangulate(par, q1[0], q2[0], (0, 15, 0))
    print("mouth contents seen at pixel %s (area %d) and %s after 15 mm sideways" % (q1[0].round(0), q1[1], q2[0].round(0)))
    print("relative to the tips: %.1f mm outward, %.1f mm sideways, %.1f mm below (ray gap %.1f)" % (M[0], M[1], -M[2], gap))
    if cmd == "centre":
        new = p0[:2] + M[0] * rhat + M[1] * that
        S.moveto(x=float(new[0]), y=float(new[1]))
        q3 = mouth("loc3")
        pred = W.project(par, [0, 0, M[2]])[0]
        print("moved to arm point %s ; contents now at pixel %s, expected about %s" % (np.append(new, p0[2]).round(1), None if q3 is None else q3[0].round(0), pred.round(0)))
    pads()
elif cmd == "rel":
    d = np.array([float(v) for v in sys.argv[2:5]])
    p = here()[:3] + d; go(p)
    t = pads()
    print("arm point", p.round(1), "pads in iPad at", None if t is None else t.round(1))
    wrist("rel")
