#!/usr/bin/env python3
"""Move the hand (straight down) to a point and save what each camera sees. Run from the Mac.
   trayprobe.py X Y Z tag"""
import json, sys, time, urllib.request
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
x, y, z, tag = float(sys.argv[1]), float(sys.argv[2]), float(sys.argv[3]), sys.argv[4]
api("/api/enable", {"on": True})
a = run("/api/moveto", {"x": x, "y": y, "z": z, "c": 0})
print([round(v, 1) for v in a["cartesian"][:6]], a["state"])
time.sleep(0.8)
for cam in ("wrist", "ipad"):
    open("views/trays/%s-%s.jpg" % (tag, cam), "wb").write(urllib.request.urlopen(B + "/snap/%s.jpg" % cam, timeout=8).read())
