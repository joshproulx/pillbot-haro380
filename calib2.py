#!/usr/bin/env python3
"""Wrist camera calibration by matching whole pictures between hand poses.
Prints K (pixels per robot mm, 2x2) and the pixel the hand axis points at."""
import json, sys, time, urllib.request
import cv2, numpy as np
B = "http://localhost:8380"

def api(path, body=None):
    req = urllib.request.Request(B + path, data=None if body is None else json.dumps(body).encode())
    try:
        return json.loads(urllib.request.urlopen(req, timeout=8).read())
    except urllib.error.HTTPError as e:
        return json.loads(e.read())

def move(**kw):
    r = api("/api/move", kw)
    if not r["ok"]:
        raise SystemExit("stopped: " + r["message"])
    last = None
    for _ in range(40):
        time.sleep(0.4)
        a = api("/status")["arm"]
        cur = a["cartesian"][:6]
        if a["state"] == "Idle" and last and max(abs(x - y) for x, y in zip(cur, last)) < 0.01:
            break
        last = cur
    time.sleep(1.0)
    return [round(v, 2) for v in cur]

def grab(name):
    data = urllib.request.urlopen(B + "/snap/wrist.jpg", timeout=5).read()
    open("/tmp/bench-d5/cal_%s.jpg" % name, "wb").write(data)
    return cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_GRAYSCALE)

orb = cv2.ORB_create(4000)
def xform(a, b):
    ka, da = orb.detectAndCompute(a, None)
    kb, db = orb.detectAndCompute(b, None)
    m = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True).match(da, db)
    pa = np.float32([ka[x.queryIdx].pt for x in m]); pb = np.float32([kb[x.trainIdx].pt for x in m])
    A, inl = cv2.estimateAffinePartial2D(pa, pb, method=cv2.RANSAC, ransacReprojThreshold=3)
    return A, int(inl.sum()), len(m)

s = move(); print("start", s)
x0, y0 = s[0], s[1]
i0 = grab("0")
move(x=x0 + 12); ix = grab("x"); move(x=x0)
move(y=y0 + 12); iy = grab("y"); move(y=y0)
move(c=20); ip = grab("cp"); move(c=0); move(c=-20); im = grab("cm"); move(c=0)
Ax, nx, mx = xform(i0, ix); Ay, ny, my = xform(i0, iy); Ar, nr, mr = xform(im, ip)
print("inliers x %d/%d  y %d/%d  rot %d/%d" % (nx, mx, ny, my, nr, mr))
dx = Ax[:, 2] + (Ax[:, :2] - np.eye(2)) @ np.array([640, 360]); dy = Ay[:, 2] + (Ay[:, :2] - np.eye(2)) @ np.array([640, 360])
K = -np.column_stack([dx, dy]) / 12.0
print("shift for x+12:", dx.round(1), " y+12:", dy.round(1))
print("K", K.round(3).tolist())
ang = np.degrees(np.arctan2(Ar[1, 0], Ar[0, 0])); sc = np.hypot(Ar[0, 0], Ar[1, 0])
c = np.linalg.solve(np.eye(2) - Ar[:, :2], Ar[:, 2])
print("rotation seen %.1f deg scale %.3f  axis pixel %s" % (ang, sc, c.round(1).tolist()))
