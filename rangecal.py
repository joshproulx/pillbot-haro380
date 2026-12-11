"""Wrist camera rangefinder. With the hand tilted 30 degrees, slide 12 mm sideways and measure the picture shift.
  rangecal.py board            calibrate over the board at known heights (writes runs/range_cal.json)
  rangecal.py here [tag]       measure at the current pose (hand already tilted), print shift and height above what is seen"""
import sys, json, time, math
import cv2, numpy as np
import sorter as S
STEP = 12.0

def grab():
    time.sleep(0.7)
    img, data = S.snap("wrist")
    return img, data

def shift(a, b):
    """Sideways picture shift in pixels between two wrist pictures, from the central part above the pads."""
    ga = cv2.cvtColor(a, cv2.COLOR_BGR2GRAY)[40:520, 240:1040].astype(np.float32)
    gb = cv2.cvtColor(b, cv2.COLOR_BGR2GRAY)[40:520, 240:1040].astype(np.float32)
    ga = cv2.GaussianBlur(ga, (0, 0), 3); gb = cv2.GaussianBlur(gb, (0, 0), 3)
    best = None
    for dx in range(-330, 331, 2):     # search sideways shifts by direct comparison of the overlapping part
        if dx >= 0:
            d = ga[:, :800 - dx] - gb[:, dx:]
        else:
            d = ga[:, -dx:] - gb[:, :800 + dx]
        if d.shape[1] < 380:
            continue
        e = float(np.mean(np.abs(d - d.mean())))
        if best is None or e < best[0]:
            best = (e, dx)
    return best[1], best[0]

def measure(tag=None):
    p = S.api("/status")["arm"]["cartesian"]
    a, da = grab()
    S.moveto(y=p[1] + STEP)
    b, db = grab()
    S.moveto(y=p[1])
    if tag:
        open("runs/rg_%s_a.jpg" % tag, "wb").write(da); open("runs/rg_%s_b.jpg" % tag, "wb").write(db)
    return shift(a, b)

if sys.argv[1] == "board":
    S.joints(S.CFG["board_ready"]); S.grip("b", 0.2)
    S.moveto(x=212, y=-30, z=170, b=-30)
    out = []
    for z in (101, 111, 121, 141, 161, 181, 201, 221):
        S.moveto(z=z)
        dx, e = measure("cal%d" % z)
        h = z - 94 + 97.5 * (1 - math.cos(math.radians(30)))
        out.append([z, h, dx, e]); print("z %d tips %.0f mm above board: shift %d px (%.1f px/mm) err %.1f" % (z, h, dx, dx / STEP, e), flush=True)
    json.dump(out, open("runs/range_cal.json", "w"))
    S.moveto(z=170); S.moveto(b=0, z=202); S.joints(S.CFG["park"])
else:
    dx, e = measure(sys.argv[2] if len(sys.argv) > 2 else None)
    cal = json.load(open("runs/range_cal.json"))
    hs = np.array([c[1] for c in cal]); inv = np.array([STEP / max(abs(c[2]), 1) for c in cal])  # mm per px is linear in distance
    A = np.column_stack([hs, np.ones(len(hs))]); k, c0 = np.linalg.lstsq(A, inv, rcond=None)[0]
    h = (STEP / max(abs(dx), 1) - c0) / k
    print("shift %d px (%.1f px/mm): tips about %.0f mm above what the camera sees (match err %.1f)" % (dx, dx / STEP, h, e))
