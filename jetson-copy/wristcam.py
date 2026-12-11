"""Pinhole model of the wrist camera for the hand tilted 30 degrees, in a frame fixed to the jaw tips:
x = outward along the hand's heading, y = sideways (left as seen from the base), z = up, origin at the tips.
  wristcam.py fit      fit the model from the reference sightings below, save wrist_cam30.json"""
import json, sys, numpy as np
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation as R

# (target position relative to the tips, mm) -> (pixel) ; read from the reference pictures of 7 Dec
REF = [((0, 0, 1.5), (608, 688)), ((0, 0, -8.5), (592, 650)), ((0, 0, -18.5), (608, 624)), ((0, 0, -28.5), (614, 576)),
       ((0, 0, -38.5), (611, 534)), ((0, 0, -53.5), (608, 486)), ((0, 0, -68.5), (618, 435)), ((0, 0, -88.5), (618, 403)),
       ((0, 0, -108.5), (624, 384)), ((-10, 0, -38.5), (608, 650)), ((0, -10, -38.5), (704, 512))]

def project(par, X):
    f, rx, ry, rz, cx, cy, cz = par
    c = R.from_rotvec([rx, ry, rz]).apply(np.atleast_2d(X) - np.array([cx, cy, cz]))
    return np.column_stack([640 + f * c[:, 0] / c[:, 2], 360 + f * c[:, 1] / c[:, 2]])

def load():
    return np.array(json.load(open("wrist_cam30.json"))["par"])

def ray(par, px):
    """Camera centre and unit direction (tip frame) of the sight line through a pixel."""
    f, rx, ry, rz, cx, cy, cz = par
    d = R.from_rotvec([rx, ry, rz]).inv().apply(np.array([(px[0] - 640) / f, (px[1] - 360) / f, 1.0]))
    return np.array([cx, cy, cz]), d / np.linalg.norm(d)

def triangulate(par, px1, px2, move):
    """Point seen at px1, then at px2 after the tips moved by `move` (tip frame, mm). Returned relative to the first tip position."""
    c1, d1 = ray(par, px1); c2, d2 = ray(par, px2); c2 = c2 + np.array(move, float)
    A = np.column_stack([d1, -d2]); t = np.linalg.lstsq(A, c2 - c1, rcond=None)[0]
    p1, p2 = c1 + t[0] * d1, c2 + t[1] * d2
    return (p1 + p2) / 2, float(np.linalg.norm(p1 - p2))

if __name__ == "__main__" and sys.argv[1:] == ["fit"]:
    X = np.array([r[0] for r in REF], float); P = np.array([r[1] for r in REF], float)
    best = None
    for f0 in (900, 1300, 1800):
        for ang in (-30, -15, 0, 15):
            for cz in (40, 80, 130):
                for cxo in (20, 50, 80):
                    # camera looks down: image right = -y, image up = +x
                    base = R.from_matrix(np.array([[0, -1, 0], [-1, 0, 0], [0, 0, -1]], float))
                    r0 = (base * R.from_euler("y", ang, degrees=True)).as_rotvec()
                    try:
                        s = least_squares(lambda p: (project(p, X) - P).ravel(), [f0, *r0, cxo, 0, cz])
                    except Exception:
                        continue
                    if s.x[0] > 300 and (best is None or s.cost < best.cost):
                        best = s
    par = best.x; e = np.hypot(*(project(par, X) - P).T)
    print("focal %.0f px, camera at %s mm from the tips, fit error px: rms %.1f worst %.1f" % (par[0], np.round(par[4:7], 1), np.sqrt(np.mean(e ** 2)), e.max()))
    json.dump({"par": list(par)}, open("wrist_cam30.json", "w"))
    # self-check: triangulate the reference at 38.5 from two views 20 mm apart in height
    m, gap = triangulate(par, (611, 534), (608, 624), (0, 0, -20))
    print("self-check: target at 38.5 below tips comes out as", np.round(m, 1), "ray gap %.1f" % gap)
