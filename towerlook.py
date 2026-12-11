"""Top (tower) camera look at the board with the arm parked toward the tray. 10 December 2026.

One picture instead of the hand camera's ten stops. Finds pill-like spots in the top picture; the map from top-picture
points to board millimetres is fitted fresh in each batch from pills the hand camera has just located (the tower gets
lifted off and put back, so an old map cannot be trusted).
"""
import math
import cv2, numpy as np

PARK = (120.0, 150.0)          # hand position (Z200) that leaves the board clear under the top camera


def spots(img):
    """Pill-like spots in a top picture: dicts with u, v, long, short (px), db (yellowness), da (redness)."""
    blur = cv2.GaussianBlur(img, (5, 5), 0)
    lab = cv2.cvtColor(blur, cv2.COLOR_BGR2LAB).astype(np.float32)
    small = cv2.resize(blur, None, fx=0.25, fy=0.25, interpolation=cv2.INTER_AREA)
    bg = cv2.cvtColor(cv2.resize(cv2.medianBlur(small, 41), (img.shape[1], img.shape[0])), cv2.COLOR_BGR2LAB).astype(np.float32)
    d = lab - bg
    colour = np.sqrt(d[:, :, 1] ** 2 + d[:, :, 2] ** 2)
    m = ((colour > 5) | (np.abs(d[:, :, 0]) > 22)).astype(np.uint8) * 255
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((7, 7), np.uint8))
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
    out = []
    for c in cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[-2]:
        a = cv2.contourArea(c)
        (cx, cy), (w, h), _ = cv2.minAreaRect(c)
        lo, sh = max(w, h), min(w, h)
        x, y, bw, bh = cv2.boundingRect(c)
        if not (500 <= a <= 6000 and sh >= 20 and lo <= 130 and lo <= 3.6 * sh):
            continue                     # print on the board is thin; the arm and rails are huge
        if x <= 2 or y <= 2 or x + bw >= img.shape[1] - 2 or y + bh >= img.shape[0] - 2:
            continue
        one = np.zeros(m.shape, np.uint8); cv2.drawContours(one, [c], -1, 255, -1)
        if a < 0.7 * lo * sh * 0.785:
            continue                     # not a filled oval: the cross
        mo = cv2.moments(c)
        out.append({"u": mo["m10"] / mo["m00"], "v": mo["m01"] / mo["m00"], "long": lo, "short": sh, "area": a,
                    "da": float(np.median(d[:, :, 1][one > 0])), "db": float(np.median(d[:, :, 2][one > 0]))})
    return out


def fit_map(pairs):
    """pairs: [((u, v), (x, y)), ...], at least 4, top-picture point against board mm. Returns (3x3 map, rms mm, n used)."""
    src = np.float32([p[0] for p in pairs]); dst = np.float32([p[1] for p in pairs])
    H, mask = cv2.findHomography(src, dst, cv2.RANSAC, 4.0)
    if H is None:
        return None, None, 0
    pr = cv2.perspectiveTransform(src.reshape(-1, 1, 2), H).reshape(-1, 2)
    e = np.hypot(*(pr - dst).T)[mask.ravel() > 0]
    return H, float(math.sqrt((e ** 2).mean())), int(mask.sum())


def to_board(H, u, v):
    p = cv2.perspectiveTransform(np.float32([[[u, v]]]), H)[0][0]
    return float(p[0]), float(p[1])
