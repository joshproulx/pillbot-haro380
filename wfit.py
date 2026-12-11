"""Fit a pinhole model of the wrist camera in the hand's own frame from wcal2.json."""
import json, sys, numpy as np
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation as R
LP = 97.5                      # arm point to jaw tips, mm
BOARD_Z = 94.0 - LP            # board surface in arm Z
d = json.load(open(sys.argv[1] if len(sys.argv) > 1 else "runs/wcal2.json"))
T = np.array([d["target"][0], d["target"][1], BOARD_Z + 4.0])   # centre of the tablet, a little above the board
obs = [o for o in d["obs"] if o["px"]]
P = np.array([o["P"] for o in obs]); B = np.array([o["b"] for o in obs], float); px = np.array([o["px"][:2] for o in obs])

def hand_frame(w, P, b):
    """World point -> coordinates in the hand frame (hand tilted b degrees about Y)."""
    return R.from_euler("y", b, degrees=True).inv().apply(w - P)

def project(par, h):
    f, rx, ry, rz, tx, ty, tz, k1 = par
    c = R.from_rotvec([rx, ry, rz]).apply(h - np.array([tx, ty, tz]))
    x, y = c[:, 0] / c[:, 2], c[:, 1] / c[:, 2]
    r2 = x * x + y * y
    return np.column_stack([640 + f * x * (1 + k1 * r2), 360 + f * y * (1 + k1 * r2)])

H = np.array([hand_frame(T, P[i], B[i]) for i in range(len(obs))])
def res(par):
    return (project(par, H) - px).ravel()
best = None
# camera looks roughly down (hand -Z), image up = hand +X, image left = hand +Y; try a few starting guesses
for tilt in (0, 20, 40):
    for tz in (-20, -50):
        for tx in (0, 40):
            r0 = (R.from_euler("y", tilt, degrees=True) * R.from_matrix(np.array([[0, -1, 0], [-1, 0, 0], [0, 0, -1]]))).as_rotvec()
            try:
                s = least_squares(res, [900, *r0, tx, 0, tz, 0], loss="soft_l1", f_scale=8)
            except Exception:
                continue
            if best is None or s.cost < best.cost:
                best = s
par = best.x
e = np.hypot(*(project(par, H) - px).T)
print("sightings %d  rms %.1f px  median %.1f  worst %.1f" % (len(obs), np.sqrt(np.mean(e ** 2)), np.median(e), e.max()))
print("focal %.0f px, k1 %.3f, camera at hand xyz %s, " % (par[0], par[7], np.round(par[4:7], 1)))
print("by tilt:", {int(b): round(float(np.median(e[B == b])), 1) for b in sorted(set(B))})
json.dump({"par": list(par), "LP": LP, "board_z": BOARD_Z}, open("wrist_cam.json", "w"))
