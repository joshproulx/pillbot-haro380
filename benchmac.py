"""Helpers for driving the bench from the Mac through the bench page. Used by the wristcal scripts."""
import json, math, time, urllib.request
import cv2, numpy as np

B = "http://10.0.0.182:8380"
HOME = (257.5, 0.0, 200.0)


def api(path, body=None):
    req = urllib.request.Request(B + path, data=None if body is None else json.dumps(body).encode())
    try:
        return json.loads(urllib.request.urlopen(req, timeout=10).read())
    except urllib.error.HTTPError as e:
        return json.loads(e.read())


def status():
    return api("/status")


def enable(on):
    api("/api/enable", {"on": bool(on)})


def moveto(**kw):
    """Straight move to x, y, z, b, c (any subset). Waits, then checks the arm arrived."""
    r = api("/api/moveto", kw)
    if not r.get("ok"):
        raise SystemExit("refused: %s" % r.get("message"))
    while True:
        time.sleep(0.2)
        s = status()
        if not s.get("busy"):
            break
    if s.get("note_bad"):
        raise SystemExit("stopped: %s" % s.get("note"))
    got = dict(zip("xyzabc", s["arm"]["cartesian"][:6]))
    for k, v in kw.items():
        if abs(got[k] - v) > 0.6:
            raise SystemExit("arm is at %s, wanted %s" % (got, kw))
    return got


def snap(name=None, cam="wrist"):
    data = urllib.request.urlopen(B + "/snap/%s.jpg" % cam, timeout=5).read()
    if name:
        open(name, "wb").write(data)
    return cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)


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


def pills_px(img, bottom=560):
    """Every pill-coloured blob above the pads: list of (across, down, area). Pills are yellower or redder than the board."""
    roi = cv2.GaussianBlur(img[0:bottom], (11, 11), 0)
    lab = cv2.cvtColor(roi, cv2.COLOR_BGR2LAB).astype(np.float32)
    bg = np.median(lab.reshape(-1, 3), axis=0)
    da, db = lab[:, :, 1] - bg[1], lab[:, :, 2] - bg[2]
    mask = ((db > 7.0) | (da > 14.0)).astype(np.uint8) * 255
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((13, 13), np.uint8))
    n, _, st, cen = cv2.connectedComponentsWithStats(mask)
    return [(round(float(cen[i][0]), 1), round(float(cen[i][1]), 1), int(st[i][4])) for i in range(1, n) if st[i][4] > 2500]


def nearest(blobs, target):
    return min(blobs, key=lambda b: (b[0] - target[0]) ** 2 + (b[1] - target[1]) ** 2) if blobs else None


def axis_px(z):
    """Wrist pixel of the board point under the hand's turning axis at hand height z (fit of 9 December)."""
    return 678.0 - 10607.0 / (z - 41.5), -583.0 + 66764.0 / (z - 41.5)


def jaw_px(z):
    """Wrist pixel of the board point under the jaw centre: the axis pixel shifted by the jaw offset (110 px at Z94)."""
    u, v = axis_px(z)
    return u + 110.0 * 52.5 / (z - 41.5), v


def scale(z):
    """Wrist pixels per mm (across, down) on the board at hand height z."""
    k = 158.5 / (z - 41.5)
    return 7.70 * k, 7.03 * k


def pill_shapes(img, bottom=560, pale=0.0):
    """Like pills_px, with shape: list of dicts with u, v, area, long, short (px), and angle: how far the long
    axis is turned counter-clockwise from straight up the picture, in degrees, -90 to 90."""
    roi = cv2.GaussianBlur(img[0:bottom], (11, 11), 0)
    lab = cv2.cvtColor(roi, cv2.COLOR_BGR2LAB).astype(np.float32)
    bg = np.median(lab.reshape(-1, 3), axis=0)
    da, db = lab[:, :, 1] - bg[1], lab[:, :, 2] - bg[2]
    mask = ((db > 7.0) | (da > 14.0)).astype(np.uint8) * 255
    if pale:
        # white tablets have almost no colour of their own: find them as spots lighter than the board around them
        L = lab[:, :, 0]
        dl = L - cv2.blur(L, (201, 201))
        mask |= (dl > pale).astype(np.uint8) * 255
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((13, 13), np.uint8))
    out = []
    for c in cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[-2]:
        area = cv2.contourArea(c)
        if area < 2500:
            continue
        pts = c.reshape(-1, 2).astype(np.float32)
        m = cv2.moments(c)
        mean, vecs, vals = cv2.PCACompute2(pts, mean=None)
        ax, ay = vecs[0]                       # long axis in picture coordinates (right, down)
        ang = np.degrees(np.arctan2(-ax, -ay))  # counter-clockwise from up
        ang = (ang + 90.0) % 180.0 - 90.0
        (_, _), (w, h), _ = cv2.minAreaRect(c)
        x, y, bw, bh = cv2.boundingRect(c)
        out.append({"u": round(m["m10"] / m["m00"], 1), "v": round(m["m01"] / m["m00"], 1), "area": int(area),
                    "long": round(max(w, h), 1), "short": round(min(w, h), 1), "angle": round(float(ang), 1),
                    "da": round(float(np.median(da[y:y + bh, x:x + bw][mask[y:y + bh, x:x + bw] > 0])), 1),
                    "db": round(float(np.median(db[y:y + bh, x:x + bw][mask[y:y + bh, x:x + bw] > 0])), 1),
                    "cut": bool(x <= 1 or y <= 1 or x + bw >= roi.shape[1] - 1 or y + bh >= roi.shape[0] - 1)})
    return out


# 10 December: the wrist camera sits a little differently on the hand than when it was measured on the 9th (most
# likely nudged when the tower went back on). The printed dashed line and cross on the board, photographed from the
# same four stops on both days, are 26 to 28 px lower in the picture and 0 to 2 px to the right.
CAM_DU, CAM_DV = 1.0, 27.0


CAM_H = None      # set from calibration.json: the Z200 view's true geometry, fitted by camcal.py after the camera was re-aimed


def cam_offs(u, v):
    """Picture point in a Z200 picture (hand unturned) -> mm from the hand, (toward +X, toward +Y). Uses the fitted
    slant-view geometry (8 numbers from camcal.py); the camera looks back at the base at a slant, so a millimetre
    is more pixels at the top of the picture than at the bottom."""
    h = CAM_H
    un, vn = (u - 640.0) / 640.0, (v - 360.0) / 640.0
    w = 1.0 + h[6] * un + h[7] * vn
    return (h[0] * un + h[1] * vn + h[2]) / w, (h[3] * un + h[4] * vn + h[5]) / w


def look_xy(hand, u, v):
    """Board X, Y of a wrist pixel in a picture taken from Z200 with the hand unturned at hand=(x, y)."""
    if CAM_H:
        dx, dy = cam_offs(u, v)
        return hand[0] + dx, hand[1] + dy
    return hand[0] - 57.6 - (v - CAM_DV - 241.0) / 7.03, hand[1] - (u - CAM_DU - 594.0) / 7.70


def grip_width(img):
    """How far apart the pads are held, in mm, read from the OUTER orange stripes (a held pill hides the inner ones).
    Closed on nothing reads about 0; fully open about 14. Measured 9 December: outer span 579 to 611 px closed on
    nothing, 816 to 831 holding a tan tablet, 1107 open; 35.7 px per mm of opening."""
    r0 = int(round(601 + CAM_DV))                         # the pads move in the picture with the camera's aim (CAM_DV)
    hsv = cv2.cvtColor(img[r0:r0 + 87], cv2.COLOR_BGR2HSV)
    hue = hsv[:, :, 0]
    # Saturation limit 70, not 140: over the dark tray the camera brightens the picture and the pads wash out pale.
    orange = (((hue < 16) | (hue > 170)) & (hsv[:, :, 1] > 70) & (hsv[:, :, 2] > 110))
    col = orange.mean(axis=0) > 0.35
    runs, start = [], None
    for i, on in enumerate(list(col) + [False]):
        if on and start is None:
            start = i
        if not on and start is not None:
            if i - start > 25:
                runs.append((start, i))
            start = None
    if len(runs) < 2:
        return None
    return round((runs[-1][0] - runs[0][1] - 595.0) / 35.7, 1)


def board_pills(img, bottom=545):
    """Pills on the white board in a wrist picture taken from Z200, hand unturned. Finds pale pills as well as
    coloured ones by comparing each spot with the board colour around it. Returns dicts like pill_shapes, plus
    db (yellowness) and dl (lightness against the board)."""
    roi = img[0:bottom]
    lab = cv2.cvtColor(cv2.GaussianBlur(roi, (7, 7), 0), cv2.COLOR_BGR2LAB).astype(np.float32)
    bg = cv2.cvtColor(cv2.medianBlur(roi, 151), cv2.COLOR_BGR2LAB).astype(np.float32)
    d = lab - bg
    dist = np.sqrt((0.5 * d[:, :, 0]) ** 2 + d[:, :, 1] ** 2 + d[:, :, 2] ** 2)
    mask = (dist > 5.0).astype(np.uint8) * 255
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((9, 9), np.uint8))
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((21, 21), np.uint8))
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (25, 25)))
    out = []
    for c in cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[-2]:
        area = cv2.contourArea(c)
        if not 2000 < area < 26000:
            continue
        m = cv2.moments(c)
        _, vecs, _ = cv2.PCACompute2(c.reshape(-1, 2).astype(np.float32), mean=None)
        ang = (np.degrees(np.arctan2(-vecs[0][0], -vecs[0][1])) + 90.0) % 180.0 - 90.0
        (_, _), (w, h), _ = cv2.minAreaRect(c)
        x, y, bw, bh = cv2.boundingRect(c)
        one = np.zeros(mask.shape, np.uint8); cv2.drawContours(one, [c], -1, 255, -1)
        one = cv2.erode(one, np.ones((7, 7), np.uint8)) > 0
        if not one.any():
            continue
        out.append({"u": round(m["m10"] / m["m00"], 1), "v": round(m["m01"] / m["m00"], 1), "area": int(area),
                    "long": round(max(w, h), 1), "short": round(min(w, h), 1), "angle": round(float(ang), 1),
                    "da": round(float(np.median(d[:, :, 1][one])), 1), "db": round(float(np.median(d[:, :, 2][one])), 1),
                    "dl": round(float(np.median(d[:, :, 0][one])), 1), "fill": round(area / max(1.0, w * h), 2),
                    "cut": bool(x <= 1 or y <= 1 or x + bw >= roi.shape[1] - 1 or y + bh >= roi.shape[0] - 1)})
    return out


# ---- 10 December: detector for the brighter light (tower lamp and room light on), and for pills that touch ----

def _split(blob, dent_min, neck_max, piece_min, out, level=0):
    """Cut a blob of touching pills along the line joining its deepest dent to the dent across the neck from it,
    and repeat on the pieces. A cut is kept only if both pieces are big enough to be pills."""
    for c in cv2.findContours(blob, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[-2]:
        area = cv2.contourArea(c)
        if area < piece_min:
            continue
        done = False
        if level < 6 and area >= 2 * piece_min and len(c) >= 5:
            try:
                df = cv2.convexityDefects(c, cv2.convexHull(c, returnPoints=False))
            except cv2.error:
                df = None
            dents = [] if df is None else sorted(
                [(d[0][3] / 256.0, tuple(int(i) for i in c[d[0][2]][0])) for d in df if d[0][3] / 256.0 > dent_min], reverse=True)
            if len(dents) >= 2:
                p = dents[0][1]
                q = min(dents[1:], key=lambda e: math.hypot(e[1][0] - p[0], e[1][1] - p[1]) - 1.5 * e[0])[1]
                if math.hypot(q[0] - p[0], q[1] - p[1]) < neck_max:
                    one = np.zeros_like(blob); cv2.drawContours(one, [c], -1, 255, -1)
                    cv2.line(one, p, q, 0, 3)
                    parts = [k for k in cv2.findContours(one, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[-2] if cv2.contourArea(k) >= piece_min]
                    if len(parts) >= 2:
                        _split(one, dent_min, neck_max, piece_min, out, level + 1); done = True
        if not done:
            out.append(c)


def find_pills(img, z=200.0, bottom=None):
    """Pills in a wrist picture taken with the hand at height z. Sizes (long, short) are given as they would be at
    Z200, about 7.4 px per mm, whatever the height, so one set of size rules names pills far and close.
    Each pill: u, v (picture position), long, short, angle (long axis, degrees counter-clockwise from up),
    da (redness), db (yellowness), dl (lightness), all against the board around it, red (True/False), cut (runs off
    the picture), kind."""
    if bottom is None:
        bottom = int(min(560, 533 + CAM_DV))     # stop above the gripper pads, which move with the camera's aim
    k = 158.5 / (z - 41.5)
    roi = cv2.GaussianBlur(img[0:bottom], (9, 9), 0)
    lab = cv2.cvtColor(roi, cv2.COLOR_BGR2LAB).astype(np.float32)
    small = cv2.resize(roi, None, fx=0.25, fy=0.25, interpolation=cv2.INTER_AREA)
    bg = cv2.medianBlur(small, min(int(75 * k) | 1, 151))
    bg = cv2.cvtColor(cv2.resize(bg, (roi.shape[1], roi.shape[0])), cv2.COLOR_BGR2LAB).astype(np.float32)
    d = lab - bg
    dist = np.sqrt((0.4 * d[:, :, 0]) ** 2 + d[:, :, 1] ** 2 + d[:, :, 2] ** 2)
    n = int(7 * k) | 1
    red = cv2.morphologyEx((lab[:, :, 1] > 155).astype(np.uint8) * 255, cv2.MORPH_OPEN, np.ones((n, n), np.uint8))
    # everything that is not board, not dark shadow or print, and not red
    other = ((dist > 6) & (d[:, :, 0] > -30) & (cv2.dilate(red, np.ones((9, 9), np.uint8)) == 0)).astype(np.uint8) * 255
    other = cv2.morphologyEx(other, cv2.MORPH_OPEN, np.ones((int(11 * k) | 1, int(11 * k) | 1), np.uint8))
    out = []
    for is_red, m in ((True, red), (False, other)):
        cs = []
        _split(m, 7 * k, 95 * k, 1500 * k * k, cs)
        for c in cs:
            mo = cv2.moments(c)
            (_, _), (w, h), _ = cv2.minAreaRect(c)
            _, vecs, _ = cv2.PCACompute2(c.reshape(-1, 2).astype(np.float32), mean=None)
            ang = (np.degrees(np.arctan2(-vecs[0][0], -vecs[0][1])) + 90.0) % 180.0 - 90.0
            x, y, bw, bh = cv2.boundingRect(c)
            one = np.zeros(m.shape, np.uint8); cv2.drawContours(one, [c], -1, 255, -1)
            inner = cv2.erode(one, np.ones((n, n), np.uint8)) > 0
            if not inner.any():
                inner = one > 0
            p = {"u": round(mo["m10"] / mo["m00"], 1), "v": round(mo["m01"] / mo["m00"], 1), "area": int(cv2.contourArea(c) / k / k),
                 "long": round(max(w, h) / k, 1), "short": round(min(w, h) / k, 1), "angle": round(float(ang), 1),
                 "da": round(float(np.median(d[:, :, 1][inner])), 1), "db": round(float(np.median(d[:, :, 2][inner])), 1),
                 "dl": round(float(np.median(d[:, :, 0][inner])), 1), "red": is_red,
                 "cut": bool(x <= 1 or y <= 1 or x + bw >= roi.shape[1] - 1 or y + bh >= roi.shape[0] - 1)}
            # Shape on the board, not in the picture (10 December): the camera looks at a slant, which stretches every
            # pill sideways in the picture (a round tablet reads 1.17 times wider than tall), so a short oval like a
            # softgel got the wrong direction. Take the pill's own colour (not its shadow), map those points to board
            # millimetres and measure there. angle_mm: long axis, degrees from +X toward +Y (same sense as 'angle').
            if CAM_H and abs(z - 200.0) < 1 and not is_red:
                col = d[:, :, 2] if p["db"] >= 6 else -d[:, :, 0]
                core = (one > 0) & (col > 0.5 * float(np.median(col[inner])))
                ys, xs = np.nonzero(core)
                if len(xs) > 0.3 * cv2.countNonZero(one) and len(xs) > 20:
                    un, vn = (xs - 640.0) / 640.0, (ys - 360.0) / 640.0
                    wq = 1.0 + CAM_H[6] * un + CAM_H[7] * vn
                    bx = (CAM_H[0] * un + CAM_H[1] * vn + CAM_H[2]) / wq; by = (CAM_H[3] * un + CAM_H[4] * vn + CAM_H[5]) / wq
                    ev, evec = np.linalg.eigh(np.cov(np.vstack([bx, by])))
                    ax = evec[:, 1]
                    p.update(core_u=round(float(xs.mean()), 1), core_v=round(float(ys.mean()), 1), core_dx=round(float(bx.mean()), 2), core_dy=round(float(by.mean()), 2),
                             long_mm=round(4.0 * float(np.sqrt(ev[1])), 2), short_mm=round(4.0 * float(np.sqrt(ev[0])), 2),
                             angle_mm=round((float(np.degrees(np.arctan2(ax[1], ax[0]))) + 90.0) % 180.0 - 90.0, 1))
            p["kind"] = kind_of(p)
            if p["kind"] != "shadow":
                out.append(p)
    return out


def kind_of(p):
    """Name from size and colour. Measured 10 December under the tower lamp, at Z200 scale:
    red 150 to 182 long; tan 180 long, 66 to 70 wide, yellowness 18 to 21; round 88 to 107 by 63 to 90, slightly pink
    (redness 2 to 8); softgel 73 to 100 long, yellow-green (redness -2 to 1, yellowness 17 to 20)."""
    if not p["red"] and p["dl"] < -8 and p["db"] < 5:
        return "shadow"
    if p["cut"]:
        return "unknown"
    L, S = p["long"], p["short"]
    if p["red"]:
        return "red" if 120 <= L <= 215 and 55 <= S <= 105 else "unknown"
    if L >= 140:
        return "tan" if L <= 225 and 50 <= S <= 105 and p["db"] >= 10 else "unknown"   # 97 wide with its shadow under the lamp
    if 55 <= L <= 125 and S >= 33:      # a softgel seen mid-picture reads 37 to 43 wide; a round on the printed cross 122 long
        # A softgel is yellow and no lighter than the board (it is see-through); a round tablet is lighter than the
        # board and only faintly coloured. Yellowness minus lightness: softgels 17 to 38, round tablets -2 to 7.
        if p["db"] - p["dl"] >= 11 and p["db"] >= 8 and L <= 105:
            return "softgel"
        if p["db"] >= 5 and p["da"] >= 0.5 and L >= 78 and S / L >= 0.62:
            return "round"
    return "unknown"


def find_cross(img, bottom=560):
    """The printed cross on the board in a Z200 wrist picture: (u, v) of where its two strokes meet, or None.
    Looks for a thin dark upright stroke 70 to 160 px tall with a short thin stroke crossing it."""
    g = cv2.cvtColor(cv2.GaussianBlur(img[0:bottom], (5, 5), 0), cv2.COLOR_BGR2GRAY).astype(np.float32)
    up = ((np.roll(g, 9, 1) + np.roll(g, -9, 1)) / 2 - g > 10).astype(np.uint8)       # darker than 9 px to either side
    flat = ((np.roll(g, 9, 0) + np.roll(g, -9, 0)) / 2 - g > 10).astype(np.uint8)     # darker than 9 px above and below
    up[:, :12] = 0; up[:, -12:] = 0; flat[:12] = 0; flat[-12:] = 0
    up = cv2.morphologyEx(up, cv2.MORPH_OPEN, np.ones((25, 1), np.uint8))
    flat = cv2.morphologyEx(flat, cv2.MORPH_OPEN, np.ones((1, 15), np.uint8))
    best = None
    n, lab, st, cen = cv2.connectedComponentsWithStats(up)
    for i in range(1, n):
        x, y, w, h, a = st[i]
        if not (70 <= h <= 160 and w <= 22):
            continue
        u = cen[i][0]
        band = flat[y:y + h, max(0, int(u) - 60):int(u) + 60]
        rows = band.sum(axis=1)
        if rows.max() < 30:
            continue
        r = np.where(rows >= 0.6 * rows.max())[0]
        cand = (round(float(u), 1), round(float(y + r.mean()), 1), int(h))
        if best is None or cand[2] > best[2]:
            best = cand
    return best and best[:2]
