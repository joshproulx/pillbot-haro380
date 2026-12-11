#!/usr/bin/env python3
"""Trial: pick a pill near the base with the hand tilted inward, then set it back. Run from the Mac.
   tiltpick.py PX PY HEADING ZPICK [TILT] [keep]"""
import json, math, sys, time, urllib.request
B = "http://<jetson-hostname>:8380"
def api(path, body=None):
    req = urllib.request.Request(B + path, data=None if body is None else json.dumps(body).encode())
    try: return json.loads(urllib.request.urlopen(req, timeout=10).read())
    except urllib.error.HTTPError as e: return json.loads(e.read())
def run(path, body):
    r = api(path, body)
    if not r.get("ok"): sys.exit("stopped: %s" % r.get("message"))
    while True:
        time.sleep(0.15); s = api("/status")
        if not s.get("busy"): break
    if s.get("note_bad"): sys.exit("stopped: %s" % s.get("note"))
    return s["arm"]
def mv(**kw): return run("/api/moveto", kw)
def snap(tag):
    time.sleep(0.6)
    for cam in ("wrist", "ipad"):
        open("views/trays/%s-%s.jpg" % (tag, cam), "wb").write(urllib.request.urlopen(B + "/snap/%s.jpg" % cam, timeout=8).read())
px, py, c, zp = [float(v) for v in sys.argv[1:5]]
tilt = float(sys.argv[5]) if len(sys.argv) > 5 else 30.0
keep = "keep" in sys.argv
k = 97.5 * math.sin(math.radians(tilt)); t = math.radians(c)
tx, ty = px + k * math.cos(t), py + k * math.sin(t)
r = math.hypot(tx, ty); f = max(r, 190.0) / r
ax, ay = tx * f, ty * f
print("tool point X%.1f Y%.1f (radius %.0f), approach X%.1f Y%.1f" % (tx, ty, r, ax, ay))
api("/api/enable", {"on": True})
api("/api/gripper", {"to": "a"})
mv(z=202, b=0); mv(x=ax, y=ay, c=c); mv(z=100); mv(b=tilt); mv(x=tx, y=ty); snap("tilt-above")
a = mv(z=zp); print([round(v, 1) for v in a["cartesian"][:6]], [round(v, 1) for v in a["angles"][:6]]); snap("tilt-down")
api("/api/gripper", {"to": "b"}); time.sleep(1.0)
mv(z=100); snap("tilt-held")
if not keep:
    mv(z=zp + 1); api("/api/gripper", {"to": "a"}); time.sleep(0.8); mv(z=100)
    mv(x=ax, y=ay); mv(b=0); mv(z=202)
