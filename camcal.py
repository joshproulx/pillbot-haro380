"""Calibrate the wrist camera's Z200 view after it has been re-aimed. 10 December 2026.

The hand steps over the board on a grid at travel height (Z200, hand unturned) and photographs whatever pills lie
there. Nothing is touched. The same pill is then seen at many places in the picture; since the pill has not moved,
the hand positions tell how picture points map to millimetres on the board, including the stretch from the camera
looking at a slant. Pictures and the list of stops go to runs/<date>/camcal/.

    python3 camcal.py shoot TAG      move and photograph
    python3 camcal.py fit TAG        fit from saved pictures (no movement)
"""
import datetime, json, math, os, sys, time
import cv2, numpy as np
import benchmac as M
import wsort as W

STOPS = [(float(x), float(y)) for x in range(180, 311, 20) for y in (-80, -50, -20, 10, 40)]
out = os.path.join(W.HERE, "runs", "2026-12-10", "camcal")
cmd, tag = sys.argv[1], sys.argv[2]
os.makedirs(out, exist_ok=True)

if cmd == "shoot":
    if M.status()["arm"]["state"] != "Idle":
        sys.exit("arm is not Idle")
    M.enable(True)
    try:
        M.moveto(z=W.TRAVEL_Z, c=0.0)
        order = sorted(STOPS, key=lambda s: (s[0], s[1] if int(s[0] / 20) % 2 else -s[1]))
        for i, (x, y) in enumerate(order):
            W.carry(x, y); time.sleep(0.7)
            M.snap(os.path.join(out, "%s_%02d_x%.0f_y%+.0f.jpg" % (tag, i, x, y)))
        json.dump(order, open(os.path.join(out, tag + "_stops.json"), "w"))
    finally:
        try:
            W.carry(M.HOME[0], M.HOME[1])
        finally:
            M.enable(False); print("movement locked")

if cmd == "fit":
    from scipy.optimize import least_squares
    stops = json.load(open(os.path.join(out, tag + "_stops.json")))
    obs = []                                   # (stop index, u, v, rough x, rough y, kind)
    for i, (x, y) in enumerate(stops):
        img = cv2.imread(os.path.join(out, "%s_%02d_x%.0f_y%+.0f.jpg" % (tag, i, x, y)))
        for p in M.find_pills(img):
            if p["cut"] or p["kind"] not in W.KINDS:
                continue
            rx, ry = M.look_xy((x, y), p["u"], p["v"])
            obs.append([i, p["u"], p["v"], rx, ry, p["kind"]])
    groups = []                                # the same pill seen from several stops
    for o in obs:
        for g in groups:
            if g[0][5] == o[5] and math.hypot(np.mean([q[3] for q in g]) - o[3], np.mean([q[4] for q in g]) - o[4]) < 14:
                g.append(o); break
        else:
            groups.append([o])
    groups = [g for g in groups if len(g) >= 3]
    n = sum(len(g) for g in groups)
    print("%d pills seen %d times in all" % (len(groups), n))

    NH = 8
    def offs(h, u, v):                         # picture point -> mm from the hand (toward +X, toward +Y)
        un, vn = (u - 640.0) / 640.0, (v - 360.0) / 640.0
        if len(h) > 8:                         # lens bulge: points move outward from the picture centre with distance
            k = 1.0 + h[8] * (un * un + vn * vn); un, vn = un * k, vn * k
        w = 1.0 + h[6] * un + h[7] * vn
        return (h[0] * un + h[1] * vn + h[2]) / w, (h[3] * un + h[4] * vn + h[5]) / w

    # the translation cannot come from pills (it cancels): fix it with the printed cross, whose place is known
    CROSS, cross_seen = (190.9, -18.1), ((257.5, 0.0), (739.1, 239.5))

    def resid(par):
        h, r = par[:NH], []
        for k, g in enumerate(groups):
            px, py = par[NH + 2 * k], par[NH + 1 + 2 * k]
            for i, u, v, _, _, _ in g:
                dx, dy = offs(h, u, v)
                r += [stops[i][0] + dx - px, stops[i][1] + dy - py]
        dx, dy = offs(h, *cross_seen[1])
        r += [5 * (cross_seen[0][0] + dx - CROSS[0]), 5 * (cross_seen[0][1] + dy - CROSS[1])]
        return r
    h0 = [0.0, -640 / 7.03, -57.6 - (360 - M.CAM_DV - 241) / 7.03, -640 / 7.70, 0.0, -(640 - M.CAM_DU - 594) / 7.70, 0.0, 0.0, 0.0][:NH]
    p0 = h0 + [c for g in groups for c in (np.mean([q[3] for q in g]), np.mean([q[4] for q in g]))]
    r0 = np.array(resid(p0)[:-2]).reshape(-1, 2)
    sol = least_squares(resid, p0, loss="soft_l1", f_scale=1.5)
    r1 = np.array(resid(sol.x)[:-2]).reshape(-1, 2)
    e0, e1 = np.hypot(r0[:, 0], r0[:, 1]), np.hypot(r1[:, 0], r1[:, 1])
    print("spread of one pill's position between stops: before  rms %.2f  worst %.1f mm" % (math.sqrt((e0 ** 2).mean()), e0.max()))
    print("                                             after   rms %.2f  worst %.1f mm  (%d readings over 2 mm)" % (math.sqrt((e1 ** 2).mean()), e1.max(), (e1 > 2).sum()))
    us = [o[1] for g in groups for o in g]; vs = [o[2] for g in groups for o in g]
    print("picture area covered: u %.0f to %.0f, v %.0f to %.0f" % (min(us), max(us), min(vs), max(vs)))
    print("h =", [round(float(v), 5) for v in sol.x[:NH]])
    for k, g in enumerate(groups):
        print("  %-8s X%6.1f Y%7.1f  seen %d times" % (g[0][5], sol.x[NH + 2 * k], sol.x[NH + 1 + 2 * k], len(g)))
    json.dump({"h": [float(v) for v in sol.x[:NH]], "rms_mm": float(math.sqrt((e1 ** 2).mean())), "readings": n, "pills": len(groups),
               "u_range": [min(us), max(us)], "v_range": [min(vs), max(vs)]}, open(os.path.join(out, tag + "_fit.json"), "w"), indent=1)
