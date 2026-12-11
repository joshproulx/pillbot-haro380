#!/usr/bin/env python3
"""Measure the wrist camera: pixels per mm, image directions, and the pixel
the hand's vertical axis points at. Moves the hand a few cm and turns it."""
import json, time, urllib.request
import cv2, numpy as np
B = "http://localhost:8380"

def api(path, body=None):
    req = urllib.request.Request(B + path, data=None if body is None else json.dumps(body).encode())
    try:
        return json.loads(urllib.request.urlopen(req, timeout=8).read())
    except urllib.error.HTTPError as e:
        return json.loads(e.read())

def pose():
    return api("/status")["arm"]

def move(**kw):
    r = api("/api/move", kw)
    if not r["ok"]:
        raise SystemExit("stopped: " + r["message"])
    last = None
    for _ in range(40):
        time.sleep(0.4)
        a = pose()
        cur = a["cartesian"][:6]
        if a["state"] == "Idle" and last and max(abs(x - y) for x, y in zip(cur, last)) < 0.01:
            break
        last = cur
    time.sleep(0.8)  # let the camera settle
    return [round(v, 2) for v in cur]

def blobs():
    data = urllib.request.urlopen(B + "/snap/wrist.jpg", timeout=5).read()
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    mask = ((hsv[:, :, 2] < 95) | ((hsv[:, :, 1] > 130) & (hsv[:, :, 2] < 210))).astype(np.uint8) * 255
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((11, 11), np.uint8))
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((31, 31), np.uint8))
    n, lab, stats, cen = cv2.connectedComponentsWithStats(mask)
    h, w = mask.shape
    out = []
    for i in range(1, n):
        x, y, bw, bh, area = stats[i]
        if area > 8000 and x > 1 and y > 1 and x + bw < w - 1 and y + bh < h - 1:
            out.append((round(float(cen[i][0]), 1), round(float(cen[i][1]), 1), int(area)))
    return out

def track(prev):
    b = blobs()
    if not b:
        return None
    return min(b, key=lambda p: (p[0] - prev[0]) ** 2 + (p[1] - prev[1]) ** 2)

start = move()
print("start", start)
b = blobs()
print("blobs", b)
p0 = min(b, key=lambda p: (p[0] - 640) ** 2 + (p[1] - 360) ** 2)
print("p0", p0)
x0, y0 = start[0], start[1]
print("x+15", move(x=x0 + 15), track(p0)); print("back", move(x=x0), track(p0))
print("y+15", move(y=y0 + 15), track(p0)); print("back", move(y=y0), track(p0))
print("c+30", move(c=30), track(p0)); move(c=0)
print("c-30", move(c=-30), track(p0)); print("back", move(c=0), track(p0))
