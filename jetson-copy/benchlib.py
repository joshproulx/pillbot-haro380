"""Helpers for the Haro380 bench, used on the Jetson next to bench_server.py."""
import json, time, urllib.request
import cv2, numpy as np
B = "http://localhost:8380"
AXIS = np.array([510.0, 408.0])            # wrist pixel under the hand's centre line at Z202
K = np.array([[0.0, -7.4], [-9.0, 0.0]])   # wrist pixels per robot mm at Z202
BOARD_Z = 94.0                             # hand Z at which the jaw tips touch the white board

def api(path, body=None):
    req = urllib.request.Request(B + path, data=None if body is None else json.dumps(body).encode())
    try:
        return json.loads(urllib.request.urlopen(req, timeout=8).read())
    except urllib.error.HTTPError as e:
        return json.loads(e.read())

def pose():
    return api("/status")["arm"]["cartesian"][:6]

def settle():
    last = None
    for _ in range(50):
        time.sleep(0.3)
        a = api("/status")["arm"]
        cur = a["cartesian"][:6]
        if a["state"] == "Idle" and last and max(abs(x - y) for x, y in zip(cur, last)) < 0.01:
            return cur
        last = cur
    raise SystemExit("arm did not settle")

def move(**kw):
    """Straight move; long ones are split into steps the server allows."""
    cur = pose()
    tgt = [kw.get(k, cur[i]) for i, k in enumerate("xyz")]
    n = int(max(1, np.ceil(np.linalg.norm(np.subtract(tgt, cur[:3])) / 55.0)))
    for i in range(1, n + 1):
        step = {k: round(cur[j] + (tgt[j] - cur[j]) * i / n, 2) for j, k in enumerate("xyz")}
        if i == n:
            step.update({k: kw[k] for k in "abc" if k in kw})
        r = api("/api/move", step)
        if not r["ok"]:
            raise SystemExit("stopped: " + r["message"])
        got = settle()
        if max(abs(got[j] - step[k]) for j, k in enumerate("xyz")) > 0.5:
            raise SystemExit("arm stopped short at %s, wanted %s" % (got[:3], step))
    return got

def grip(to):
    r = api("/api/gripper", {"to": to})
    if not r["ok"]:
        raise SystemExit("stopped: " + r["message"])
    time.sleep(1.5)

def snap(cam):
    data = urllib.request.urlopen(B + "/snap/%s.jpg" % cam, timeout=5).read()
    return cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)

def dark_blobs(img, vmax=75, amin=4000):
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    mask = (hsv[:, :, 2] < vmax).astype(np.uint8) * 255
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((9, 9), np.uint8))
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((25, 25), np.uint8))
    n, lab, stats, cen = cv2.connectedComponentsWithStats(mask)
    return [(float(cen[i][0]), float(cen[i][1]), int(stats[i][4])) for i in range(1, n) if stats[i][4] >= amin]

def centre_over(target_px=None, tries=5, tol=6, save=None):
    """Slide the hand until the dark chocolate nearest target_px sits on AXIS."""
    target = AXIS if target_px is None else np.array(target_px, float)
    for t in range(tries):
        time.sleep(0.8)
        img = snap("wrist")
        bl = dark_blobs(img)
        if not bl:
            raise SystemExit("no dark chocolate in the wrist view")
        b = min(bl, key=lambda p: np.hypot(p[0] - target[0], p[1] - target[1]))
        err = np.array(b[:2]) - AXIS
        if save:
            cv2.circle(img, (int(b[0]), int(b[1])), 8, (0, 255, 0), 2)
            cv2.drawMarker(img, (int(AXIS[0]), int(AXIS[1])), (0, 0, 255), cv2.MARKER_CROSS, 40, 2)
            cv2.imwrite(save, img)
        cur = pose()
        print("try %d blob %s err px %s hand %s" % (t, [round(v) for v in b], err.round(1).tolist(), [round(v, 1) for v in cur[:2]]))
        if np.hypot(*err) <= tol:
            return cur
        d = np.linalg.solve(K, err)
        move(x=cur[0] + float(d[0]), y=cur[1] + float(d[1]))
        target = AXIS
    return pose()
