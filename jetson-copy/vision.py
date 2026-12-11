"""Find and name the pills in the tower picture."""
import math
import cv2, numpy as np

BOARD = (150, 0, 1100, 720)  # left, top, right, bottom of the white board in the tower picture

def find_pills(img, debug=None):
    x0, y0, x1, y1 = BOARD
    roi = img[y0:y1, x0:x1]
    lab = cv2.cvtColor(roi, cv2.COLOR_BGR2LAB).astype(np.float32)
    bg = cv2.medianBlur(roi, 101)
    bglab = cv2.cvtColor(bg, cv2.COLOR_BGR2LAB).astype(np.float32)
    d = lab - bglab
    # colour difference from the local board colour; lightness counts less (shadows, printed marks)
    dist = np.sqrt((0.35 * d[:, :, 0]) ** 2 + d[:, :, 1] ** 2 + d[:, :, 2] ** 2)
    # printed white lines and cross: clearly whiter than the board around them, with no colour of their own
    marks = ((d[:, :, 0] > 16) & (np.abs(d[:, :, 1]) < 5) & (d[:, :, 2] < 4)).astype(np.uint8)
    marks = cv2.dilate(marks, np.ones((5, 5), np.uint8))
    mask = ((dist > 6.0) & (marks == 0)).astype(np.uint8) * 255
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((15, 15), np.uint8))
    # shave off thin things stuck to a pill (bits of printed line) and split pills that only just touch
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (21, 21)))
    # a red pill touching a pale one would read as one odd shape: find the red ones separately
    red = ((d[:, :, 1] > 18) & (mask > 0)).astype(np.uint8) * 255
    red = cv2.morphologyEx(red, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15)))
    rest = cv2.bitwise_and(mask, cv2.bitwise_not(cv2.dilate(red, np.ones((7, 7), np.uint8))))
    rest = cv2.morphologyEx(rest, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (21, 21)))
    cnts = cv2.findContours(red, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[-2] + cv2.findContours(rest, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[-2]
    hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
    pills = []
    for c in cnts:
        area = cv2.contourArea(c)
        if not 500 < area < 9000:
            continue
        (cx, cy), (w, h), ang = cv2.minAreaRect(c)
        long, short = max(w, h), min(w, h)
        if short < 24 or area < 1000:
            continue  # leftovers of printed lines
        if w < h:
            ang += 90
        m = np.zeros(mask.shape, np.uint8)
        cv2.drawContours(m, [c], -1, 255, -1)
        m = cv2.erode(m, np.ones((5, 5), np.uint8))
        hh, ss, vv = [float(np.median(hsv[:, :, i][m > 0])) for i in range(3)]
        da, db = float(np.median(d[:, :, 1][m > 0])), float(np.median(d[:, :, 2][m > 0]))
        bx, by, bw, bh = cv2.boundingRect(c)
        edge = bx <= 1 or by <= 1 or bx + bw >= roi.shape[1] - 1 or by + bh >= roi.shape[0] - 1
        pills.append({"u": cx + x0, "v": cy + y0, "long": long, "short": short, "angle": ang % 180,
                      "area": area, "h": hh, "s": ss, "val": vv, "da": da, "db": db, "edge": edge,
                      "u0": bx + x0, "u1": bx + bw + x0, "v0": by + y0, "v1": by + bh + y0})
    for p in pills:
        p["kind"] = classify(p)
    if debug:
        out = img.copy()
        for p in pills:
            cv2.putText(out, p["kind"][:3], (int(p["u"]) - 20, int(p["v"]) - 22), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 255), 2)
            cv2.circle(out, (int(p["u"]), int(p["v"])), 4, (0, 0, 255), -1)
        cv2.imwrite(debug, out)
    return pills

def _pad_runs(hsv, lowest_hue):
    hue = hsv[:, :, 0]
    orange = ((((hue >= lowest_hue) & (hue < 14)) | ((hue > 170) if lowest_hue == 0 else False)) & (hsv[:, :, 1] > 140) & (hsv[:, :, 2] > 110))
    col = orange.mean(axis=0) > 0.35
    runs, start = [], None
    for i, on in enumerate(list(col) + [False]):
        if on and start is None:
            start = i
        if not on and start is not None:
            if i - start > 25:
                runs.append((start, i))
            start = None
    return runs


def grip_gap(img):
    """Width in pixels of the space between the two pincher pads in a wrist picture.
    About 0 when the pads are shut on nothing; clearly more when they hold something."""
    hsv = cv2.cvtColor(img[600:715], cv2.COLOR_BGR2HSV)
    # Each pad shows as orange, grey, orange. Four orange stripes means the pads are apart;
    # the pincher gap is the space between the second and third. Three stripes means the pads are shut.
    runs = _pad_runs(hsv, 0)
    if len(runs) < 4:
        # A red tablet held low in the pads is close in colour to the pads and joins the stripes into one.
        # Look again counting only true pad orange (hue 2 and up); the tablet is crimson (hue below 2).
        runs = _pad_runs(hsv, 2)
    if len(runs) >= 4:
        mid = len(runs) // 2
        return runs[mid][0] - runs[mid - 1][1], runs
    return 0, runs


def wrist_pill(img, target=(640, 245)):
    """Centre (x, y) of the pill nearest the target pixel in a wrist picture, or None.
    Only the part of the picture above the pads is searched."""
    roi = img[0:560]
    lab = cv2.cvtColor(cv2.GaussianBlur(roi, (9, 9), 0), cv2.COLOR_BGR2LAB).astype(np.float32)
    bg = np.median(lab.reshape(-1, 3), axis=0)
    d = lab - bg
    dist = np.sqrt(d[:, :, 1] ** 2 + d[:, :, 2] ** 2)  # colour only, so shadows do not count
    mask = (dist > 4.5).astype(np.uint8) * 255
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((15, 15), np.uint8))
    n, lab_, stats, cen = cv2.connectedComponentsWithStats(mask)
    best = None
    for i in range(1, n):
        if not 6000 < stats[i][4] < 150000:
            continue
        if stats[i][1] + stats[i][3] >= roi.shape[0] - 2 and cen[i][1] > 430:
            continue  # something down by the pads, not the pill being aimed at
        dd = math.hypot(cen[i][0] - target[0], cen[i][1] - target[1])
        if best is None or dd < best[0]:
            best = (dd, float(cen[i][0]), float(cen[i][1]), int(stats[i][4]))
    return best and best[1:]


def wrist_blob(img, near=(600, 167), reach=380):
    """Centre of the pill nearest a given pixel in a wrist picture, by colour.
    Pills are yellower or redder than the white board; shadows are bluer, so they do not count."""
    roi = cv2.GaussianBlur(img[0:545], (15, 15), 0)
    lab = cv2.cvtColor(roi, cv2.COLOR_BGR2LAB).astype(np.float32)
    bg = np.median(lab.reshape(-1, 3), axis=0)
    da, db = lab[:, :, 1] - bg[1], lab[:, :, 2] - bg[2]
    mask = ((db > 6.0) | (da > 14.0)).astype(np.uint8) * 255
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((13, 13), np.uint8))
    n, lab_, stats, cen = cv2.connectedComponentsWithStats(mask)
    best = None
    for i in range(1, n):
        if not 2500 < stats[i][4] < 90000:
            continue
        dd = math.hypot(cen[i][0] - near[0], cen[i][1] - near[1])
        if dd < reach and (best is None or dd < best[0]):
            best = (dd, float(cen[i][0]), float(cen[i][1]), int(stats[i][4]))
    return best and best[1:]


def aim_blob(img, near=(575, 185), reach=450):
    """The pill under the hand in a wrist picture taken from the aiming height, by colour (pills are yellower
    or redder than the board; the hand's shadow is not). Returns (x, y, area, touches_top) or None."""
    roi = cv2.GaussianBlur(img[0:560], (15, 15), 0)
    lab = cv2.cvtColor(roi, cv2.COLOR_BGR2LAB).astype(np.float32)
    bg = np.median(lab.reshape(-1, 3), axis=0)
    da, db = lab[:, :, 1] - bg[1], lab[:, :, 2] - bg[2]
    mask = ((db > 14.0) | (da > 14.0)).astype(np.uint8) * 255
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((13, 13), np.uint8))
    n, lab_, stats, cen = cv2.connectedComponentsWithStats(mask)
    best = None
    for i in range(1, n):
        if not 6000 < stats[i][4] < 120000:
            continue
        dd = math.hypot(cen[i][0] - near[0], cen[i][1] - near[1])
        if dd < reach and (best is None or dd < best[0]):
            best = (dd, float(cen[i][0]), float(cen[i][1]), int(stats[i][4]), bool(stats[i][1] <= 2))
    return best and best[1:]


def table_spills(before, after):
    """New pale spots on the dark table in the iPad picture: pills that missed a bottle. Returns their pixel centres."""
    hb = cv2.cvtColor(before, cv2.COLOR_BGR2HSV); ha = cv2.cvtColor(after, cv2.COLOR_BGR2HSV)
    dark = (cv2.erode((hb[:, :, 2] < 85).astype(np.uint8), np.ones((9, 9), np.uint8)) > 0)
    new = (dark & (ha[:, :, 2] > 135)).astype(np.uint8)
    new[:380, :] = 0
    new = cv2.morphologyEx(new, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    n, _, st, cen = cv2.connectedComponentsWithStats(new)
    return [(float(cen[i][0]), float(cen[i][1])) for i in range(1, n) if 25 < st[i][4] < 900]


def held_is_red(img, runs):
    """Is the thing between the pads red? Looks at the strip between the two inner orange stripes."""
    if len(runs) < 4:
        return None
    mid = len(runs) // 2
    x0, x1 = runs[mid - 1][1] + 12, runs[mid][0] - 12
    if x1 - x0 < 20:
        return None
    lab = cv2.cvtColor(img[585:700, x0:x1], cv2.COLOR_BGR2LAB).astype(np.float32)
    return bool(np.median(lab[:, :, 1]) - 128 > 22)


def grip_matches(kind, gap, red):
    """Does what is in the pads look like the kind of pill we meant to pick? Widths are the pad gap in wrist pixels."""
    if red is not None and (kind == "red") != red:
        return False
    lo, hi = {"round": (270, 380), "softgel": (120, 215), "tan": (130, 290), "red": (150, 290)}[kind]
    return lo <= gap <= hi


def classify(p):
    if p["long"] > 125 or p["short"] > 62:
        return "unknown"   # two things touching, or a pill merged with a printed mark
    if p["da"] > 15:
        return "red"
    if p["long"] >= 82:
        return "tan"
    if p["short"] < 43 and p["long"] < 64:
        return "softgel"
    if p["short"] >= 43 and p["long"] < 72:
        return "round"
    return "unknown"

if __name__ == "__main__":
    import sys, urllib.request
    src = sys.argv[1] if len(sys.argv) > 1 else None
    data = open(src, "rb").read() if src else urllib.request.urlopen("http://localhost:8380/snap/tower.jpg", timeout=5).read()
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    ps = find_pills(img, debug="/tmp/bench-d5/pills_debug.jpg")
    for p in sorted(ps, key=lambda p: (p["kind"], p["u"])):
        print("%-8s u%6.1f v%6.1f long%5.1f short%5.1f ang%5.1f area%6.0f h%4.0f s%4.0f v%4.0f da%5.1f db%5.1f box u%d-%d v%d-%d %s" % (
            p["kind"], p["u"], p["v"], p["long"], p["short"], p["angle"], p["area"], p["h"], p["s"], p["val"], p["da"], p["db"], p["u0"], p["u1"], p["v0"], p["v1"], "EDGE" if p["edge"] else ""))
    print(len(ps), "pills")
