#!/usr/bin/env python3
"""Slide the hand along the tray and record how bright the spot under the jaw tips is (dark = divider wall)."""
import json, sys, time, urllib.request, io
from PIL import Image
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
y, z = float(sys.argv[1]), float(sys.argv[2]); x0, x1, step = float(sys.argv[3]), float(sys.argv[4]), float(sys.argv[5])
x = x0
while x <= x1 + 0.01:
    a = run("/api/moveto", {"x": x, "y": y, "z": z, "c": 0}); time.sleep(0.7)
    data = urllib.request.urlopen(B + "/snap/wrist.jpg", timeout=8).read()
    open("views/trays/scan-x%03d.jpg" % x, "wb").write(data)
    g = Image.open(io.BytesIO(data)).convert("L")
    rows = [sum(g.crop((450, yy, 800, yy + 40)).getdata()) / (350 * 40) for yy in (440, 500, 560, 610)]
    print("X%5.1f got X%5.1f  bright %s" % (x, a["cartesian"][0], " ".join("%4.0f" % r for r in rows)), flush=True)
    x += step
