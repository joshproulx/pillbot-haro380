import json, sys, numpy as np
pts = []
for f in sys.argv[1:]:
    pts += json.load(open(f))
pts = np.array(pts)  # u, v, x, y
A = np.column_stack([np.ones(len(pts)), pts[:, 0], pts[:, 1]])
cx, *_ = np.linalg.lstsq(A, pts[:, 2], rcond=None)
cy, *_ = np.linalg.lstsq(A, pts[:, 3], rcond=None)
ex, ey = A @ cx - pts[:, 2], A @ cy - pts[:, 3]
print("X = %.3f + %.5f u + %.5f v" % tuple(cx)); print("Y = %.3f + %.5f u + %.5f v" % tuple(cy))
print("fit error mm: rms %.2f, worst %.2f" % (np.sqrt(np.mean(ex ** 2 + ey ** 2)), np.max(np.hypot(ex, ey))))
print("scale px/mm about %.2f" % (1 / np.hypot(cx[1], cy[1])))
json.dump({"x": list(cx), "y": list(cy), "n": len(pts)}, open("tower_map.json", "w"))
