#!/usr/bin/env python3
"""Wrist camera scale, no contact. Runs on the Mac and talks to the bench page.

Moves the hand in small steps around the home position, never lower than Z170, and watches how far the
red tablet moves in the wrist picture. From that: wrist pixels per mm, and which way the picture points.
The jaws stay as they are. Nothing touches the board. Ends back at X257.5 Y0 Z200 with movement locked.
"""
import json, sys, time, urllib.request
import cv2, numpy as np

B = "http://10.0.0.182:8380"
HOME = (257.5, 0.0, 200.0)
# (x, y, z) stops: centre, 15 mm out, 15 mm in, 15 mm each way sideways, then 30 mm lower, then centre again
STOPS = [HOME, (272.5, 0, 200), (242.5, 0, 200), (257.5, 15, 200), (257.5, -15, 200), (257.5, 0, 170), HOME]


def api(path, body=None):
    req = urllib.request.Request(B + path, data=None if body is None else json.dumps(body).encode())
    try:
        return json.loads(urllib.request.urlopen(req, timeout=10).read())
    except urllib.error.HTTPError as e:
        return json.loads(e.read())


def moveto(x, y, z):
    r = api("/api/moveto", {"x": x, "y": y, "z": z})
    if not r.get("ok"):
        raise SystemExit("refused: %s" % r.get("message"))
    while True:
        time.sleep(0.2)
        s = api("/status")
        if not s.get("busy"):
            break
    if s.get("note_bad"):
        raise SystemExit("stopped: %s" % s.get("note"))
    got = s["arm"]["cartesian"][:3]
    if max(abs(a - b) for a, b in zip(got, (x, y, z))) > 0.6:
        raise SystemExit("arm is at %s, wanted %s" % (got, (x, y, z)))


def red_tablet(img):
    """Centre of the one red tablet above the pads, or None."""
    roi = cv2.GaussianBlur(img[0:540], (9, 9), 0)
    lab = cv2.cvtColor(roi, cv2.COLOR_BGR2LAB).astype(np.float32)
    bg = np.median(lab.reshape(-1, 3), axis=0)
    mask = ((lab[:, :, 1] - bg[1]) > 25).astype(np.uint8) * 255
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((9, 9), np.uint8))
    n, _, st, cen = cv2.connectedComponentsWithStats(mask)
    c = [(int(st[i][4]), cen[i]) for i in range(1, n) if st[i][4] > 1500]
    if len(c) != 1:
        return None
    return round(float(c[0][1][0]), 1), round(float(c[0][1][1]), 1), c[0][0]


try:
    start = api("/status")["arm"]
    if start["state"] != "Idle" or max(abs(a - b) for a, b in zip(start["cartesian"][:3], HOME)) > 1:
        sys.exit("arm is not Idle at home: %s" % start)
    api("/api/enable", {"on": True})
    out = []
    for i, (x, y, z) in enumerate(STOPS):
        moveto(x, y, z)
        time.sleep(1.0)
        data = urllib.request.urlopen(B + "/snap/wrist.jpg", timeout=5).read()
        open("wristcal1_%d.jpg" % i, "wb").write(data)
        px = red_tablet(cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR))
        out.append({"hand": [x, y, z], "px": px})
        print("hand X%.1f Y%.1f Z%.0f -> red tablet at pixel %s" % (x, y, z, px), flush=True)
    json.dump(out, open("wristcal1.json", "w"))
finally:
    api("/api/enable", {"on": False})
    print("movement locked")
