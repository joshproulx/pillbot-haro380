#!/usr/bin/env python3
"""Haro380 bench page: live camera feeds, arm status and small guarded jogs.

Run on the Jetson:  python3 bench_server.py
Open from the Mac:  http://<jetson-hostname>:8380/

This program is the only thing that should hold the arm's serial port and
the two cameras while it runs. Movement is locked each time it starts and
must be unlocked from the page or the API. Every move is one straight line,
no longer than MAX_STEP, inside BOX, and only sent while the arm is Idle.
"""
import json
import math
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import cv2
import serial

PORT = 8380
ARM = "/dev/serial/by-id/usb-1a86_USB_Serial-if00-port0"
CAMERAS = {
    "tower": ("/dev/v4l/by-id/usb-KINGSEN_KS2A418-video-index0", 1280, 720),
    "wrist": ("/dev/v4l/by-id/usb-HSX-250218-XH_Integrated_Camera-video-index0", 1280, 720),
}
# Allowed hand positions in robot millimetres. Widen only after a region
# has been checked at the bench.
BOX = {"x": (-20.0, 400.0), "y": (-140.0, 290.0), "z": (70.0, 260.0)}
MAX_STEP = 260.0  # longest single move, mm
J1_RANGE = (-40.0, 95.0)  # base rotation allowed, degrees; plus is toward the tray
J1_STEP = 30.0  # largest single base rotation, degrees
ENABLED = False  # movement lock; off at every start
OPEN_Q = "4"     # pincher PWM value used for Open
RECORD_EVERY = 2.0  # seconds between saved time-lapse frames while the arm is working
RECORD_IDLE = 20.0  # seconds between frames when the arm has not moved for a minute
RECORDING = [False]
BUSY = None      # name of a multi-step routine while it runs
NOTE = ["", False]  # last routine result, shown on the page
PARK_J1, BOARD_J1 = 40.0, 3.26
STATUS = re.compile(r"<(\w+)(?::\d+)?,Cartesian:([-\d.,]+),Angle:([-\d.,]+?)(?:\|.*)?>")


class Camera(threading.Thread):
    """Keeps the newest JPEG frame from one camera."""

    def __init__(self, name, dev, w, h):
        super().__init__(daemon=True)
        self.name, self.dev, self.w, self.h = name, dev, w, h
        self.jpeg, self.stamp, self.error = None, 0.0, "starting"
        self.cond = threading.Condition()

    def run(self):
        while True:
            cap = cv2.VideoCapture(self.dev, cv2.CAP_V4L2)
            # The wrist camera only delivers frames in MJPG on this USB hub.
            cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.w)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.h)
            cap.set(cv2.CAP_PROP_FPS, 15)
            cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            if not cap.isOpened():
                self.error = "cannot open camera"
                time.sleep(3)
                continue
            misses = 0
            while misses < 20:
                ok, frame = cap.read()
                if not ok:
                    misses += 1
                    time.sleep(0.1)
                    continue
                misses = 0
                ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
                if ok:
                    with self.cond:
                        self.jpeg, self.stamp, self.error = buf.tobytes(), time.time(), None
                        self.cond.notify_all()
                time.sleep(0.05)
            self.error = "camera stopped sending frames"
            cap.release()
            time.sleep(2)


class PushCam:
    """A camera that sends its own frames to us (the iPad page)."""

    def __init__(self):
        self.jpeg, self.stamp, self.error = None, 0.0, "not connected"
        self.cond = threading.Condition()

    def put(self, data):
        with self.cond:
            self.jpeg, self.stamp, self.error = data, time.time(), None
            self.cond.notify_all()


class Recorder(threading.Thread):
    """Saves one frame from every live camera every RECORD_EVERY seconds, for a time lapse."""

    def run(self):
        import os
        while True:
            time.sleep(RECORD_EVERY)
            pose = tuple(round(v, 1) for v in ARM_THREAD.state.get("cartesian", [])[:6])
            if pose != getattr(self, "pose", None):
                self.pose, self.moved = pose, time.time()
            if time.time() - getattr(self, "moved", 0) > 60 and time.time() - getattr(self, "last", 0) < RECORD_IDLE:
                continue
            self.last = time.time()
            st = os.statvfs(".")
            if st.f_bavail * st.f_frsize < 1000 * 1024 * 1024:  # keep 1 GB free on the Jetson
                RECORDING[0] = False
                continue
            RECORDING[0] = True
            name = time.strftime("%Y%m%d-%H%M%S")
            for cam, c in CAMS.items():
                if c.jpeg and time.time() - c.stamp < 3:
                    d = os.path.join("timelapse", cam)
                    os.makedirs(d, exist_ok=True)
                    try:
                        with open(os.path.join(d, name + ".jpg"), "wb") as f:
                            f.write(c.jpeg)
                    except OSError:
                        pass


class Arm(threading.Thread):
    """Asks the controller for its status once a second. Sends nothing else."""

    def __init__(self):
        super().__init__(daemon=True)
        self.lock = threading.Lock()
        self.state = {"state": "unknown", "error": "starting"}
        self.port = None

    def run(self):
        while True:
            try:
                s = serial.Serial(None, 115200, timeout=0.5, write_timeout=1)
                s.dtr = s.rts = False  # do not reset the controller on open
                s.port = ARM
                with s:
                    self.port = s
                    time.sleep(0.5)
                    while True:
                        self.poll()
                        time.sleep(0.4 if self.state.get("state") != "Idle" else 1.0)
            except Exception as e:  # port missing or unplugged; keep trying
                self.port = None
                self.state = {"state": "unknown", "error": str(e)}
                time.sleep(3)

    def poll(self):
        with self.lock:
            self.port.reset_input_buffer()
            self.port.write(b"?\r\n")
            line = self.port.readline().decode("utf-8", "replace").strip()
        m = STATUS.search(line)
        if m:
            xyz = [float(v) for v in m.group(2).split(",")]
            ang = [float(v) for v in m.group(3).split(",")]
            self.state = {"state": m.group(1), "cartesian": xyz,
                          "angles": ang, "stamp": time.time(), "error": None}
        else:
            self.state = dict(self.state, error="no status reply: " + repr(line))
        return self.state

    def send(self, text, wait=0.6):
        """Send one line and return what the controller says back."""
        if not self.port:
            raise RuntimeError("arm is not connected")
        with self.lock:
            self.port.reset_input_buffer()
            self.port.write(text.encode() + b"\r\n")
            out, end = [], time.time() + wait
            while time.time() < end:
                line = self.port.readline().decode("utf-8", "replace").strip()
                if line:
                    out.append(line)
                    if line == "ok" or line.lower().startswith(("error", "alarm")):
                        break
        LOG.write("%s  %s  ->  %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), text, " | ".join(out)))
        LOG.flush()
        return out

    def wait_idle(self, timeout=25):
        last, end = None, time.time() + timeout
        while time.time() < end:
            time.sleep(0.12)
            st = self.poll()
            cur = st.get("cartesian")
            if cur and st.get("state") == "Idle" and last and max(abs(a - b) for a, b in zip(cur[:6], last[:6])) < 0.01:
                return st
            last = cur
        raise RuntimeError("The arm did not settle.")

    def moveto(self, tgt):
        """Straight move to a pose, split into allowed steps, checking each one arrived."""
        cur = self.wait_idle()["cartesian"]
        goal = [float(tgt.get(k, cur[i])) for i, k in enumerate("xyzabc")]
        dist = sum((goal[i] - cur[i]) ** 2 for i in range(3)) ** 0.5
        turn = max(abs(goal[i] - cur[i]) for i in range(3, 6))
        n = int(max(1, -(-dist // 250), -(-turn // 90)))
        for i in range(1, n + 1):
            step = {k: round(cur[j] + (goal[j] - cur[j]) * i / n, 2) for j, k in enumerate("xyzabc")}
            ok, msg = self.move(step)
            if not ok:
                raise RuntimeError(msg)
            got = self.wait_idle()["cartesian"]
            if max(abs(got[j] - step[k]) for j, k in enumerate("xyzabc")) > 0.6:
                raise RuntimeError("The arm stopped short at X%.1f Y%.1f Z%.1f tilt %.0f. It reached a limit." % (got[0], got[1], got[2], -got[4]))

    def rotate_to(self, j1):
        while True:
            a = self.wait_idle()["angles"][0]
            if abs(j1 - a) < 0.05:
                return
            nxt = j1 if abs(j1 - a) <= 25 else a + (25 if j1 > a else -25)
            ok, msg = self.rotate({"j1": nxt})
            if not ok:
                raise RuntimeError(msg)

    def routine(self, name, steps):
        """Run a list of (method, argument) steps in the background."""
        global BUSY
        if BUSY:
            return False, "Busy with: %s." % BUSY
        if not ENABLED:
            return False, "Movement is locked."
        BUSY = name

        def work():
            global BUSY
            try:
                for fn, arg in steps:
                    getattr(self, fn)(arg)
                NOTE[:] = ["Done: %s." % name, False]
            except Exception as e:
                NOTE[:] = ["Stopped during %s: %s" % (name, e), True]
            BUSY = None
        threading.Thread(target=work, daemon=True).start()
        return True, "Started: %s." % name

    def goto(self, to):
        j1 = self.poll()["angles"][0]
        if to == "park":
            return self.routine("park", [("moveto", {"z": 202}), ("moveto", {"b": 0})] +
                                ([] if j1 > 30 else [("moveto", {"x": 175.5, "y": 10, "c": 0})]) + [("rotate_to", PARK_J1)])
        if to == "board":
            return self.routine("go over the board", [("moveto", {"z": 202}), ("moveto", {"b": 0})] +
                                ([("rotate_to", BOARD_J1)] if j1 > 15 else []) + [("moveto", {"x": 200, "y": 0, "c": 0})])
        return False, "Unknown place."

    def joints(self, j):
        """Move all six joints to the given angles in one motion and wait for it."""
        if not ENABLED:
            raise RuntimeError("Movement is locked.")
        j = [float(v) for v in j]
        if len(j) != 6 or not J1_RANGE[0] <= j[0] <= J1_RANGE[1]:
            raise RuntimeError("Joint target not allowed.")
        self.wait_idle()
        out = self.send("G09G90X%gY%gZ%gA%gB%gC%g" % tuple(round(v, 3) for v in j))
        if any(o.lower().startswith(("error", "alarm")) for o in out):
            raise RuntimeError("Controller refused: " + " | ".join(out))
        got = self.wait_idle()["angles"]
        if max(abs(a - b) for a, b in zip(got[:6], j)) > 0.6:
            raise RuntimeError("The arm stopped short of the joint target. It reached a limit.")

    def rotate(self, req):
        """Turn the base joint only; the other joints keep their angles."""
        if not ENABLED:
            return False, "Movement is locked."
        st = self.poll()
        if st.get("error") or st.get("state") != "Idle":
            return False, "Arm is not Idle (%s)." % (st.get("error") or st.get("state"))
        a = st["angles"]
        j1 = float(req["j1"]) if "j1" in req else a[0] + float(req.get("dj1", 0))
        if not J1_RANGE[0] <= j1 <= J1_RANGE[1]:
            return False, "Base angle %.1f is outside the allowed %g to %g degrees." % ((j1,) + J1_RANGE)
        if abs(j1 - a[0]) > J1_STEP + 0.01:
            return False, "Turn of %.1f degrees is more than the %g degree limit." % (abs(j1 - a[0]), J1_STEP)
        line = "G09G90X%gY%gZ%gA%gB%gC%g" % tuple([round(j1, 2)] + [round(v, 3) + 0 for v in a[1:6]])
        out = self.send(line)
        if any(o.lower().startswith(("error", "alarm")) for o in out):
            return False, "Controller refused: " + " | ".join(out)
        return True, "Sent %s (%s)" % (line, " | ".join(out) or "no reply yet")

    def move(self, req):
        """One straight-line move. Returns (ok, message)."""
        if not ENABLED:
            return False, "Movement is locked."
        st = self.poll()
        if st.get("error") or st.get("state") != "Idle":
            return False, "Arm is not Idle (%s)." % (st.get("error") or st.get("state"))
        cur = st["cartesian"]
        tgt = []
        for i, k in enumerate("xyz"):
            v = float(req[k]) if k in req else cur[i] + float(req.get("d" + k, 0))
            lo, hi = BOX[k]
            if not lo <= v <= hi:
                return False, "%s=%.1f is outside the allowed %g to %g mm." % (k.upper(), v, lo, hi)
            tgt.append(round(v, 2))
        dist = sum((a - b) ** 2 for a, b in zip(tgt, cur)) ** 0.5
        if dist > MAX_STEP + 0.01:
            return False, "Move of %.1f mm is longer than the %g mm limit." % (dist, MAX_STEP)
        rot = [float(req[k]) if k in req else round(cur[3 + i], 2) + 0 for i, k in enumerate("abc")]
        # Reach check. A target past the arm's reach once left the controller stuck and creeping,
        # and the only cure was a restart and homing, which is not safe with the camera tower in place.
        tilt = -rot[1]
        radius = (tgt[0] ** 2 + tgt[1] ** 2) ** 0.5
        if rot[0] != 0 or not -41 <= tilt <= 56:
            return False, "That hand angle is outside what has been tested."
        if tilt < -1:
            # Hand tilted inward, jaws toward the base, to pick pills close to the base. Allowed only where the
            # joints stay inside angles already reached: joint 5 stops at +8, joint 3 was taken to 50, joint 2 to -36.
            q = arm_joints(radius, tgt[2], rot[1])
            if q is None or q[2] > 7.5 or q[1] > 52.0 or q[0] < -37.0 or radius > 300.0:
                return False, "With the hand tilted inward %.0f degrees that spot is outside the joint limits." % -tilt
            radius_ok = True
        else:
            radius_ok = False
        r_max = min(332.0 + 1.47 * tilt, 384.0)  # measured: 336 straight down, 380 at 30 degrees, 388 at 42
        z_max = 206.0 + 0.6 * tilt
        if not radius_ok and (radius > r_max or radius < 172.0 or tgt[2] > z_max):
            return False, "Target is outside the tested reach (radius %.0f of %.0f to %.0f mm, height %.0f of %.0f)." % (radius, 172, r_max, tgt[2], z_max)
        turn = max(abs(r - v) for r, v in zip(rot, cur[3:6]))
        if turn > 95.01:
            return False, "Hand turn of more than 95 degrees in one move."
        if dist < 0.05 and turn < 0.05:
            return True, "Already there."
        line = "G01G90X%gY%gZ%gA%gB%gC%g" % tuple(tgt + rot)
        out = self.send(line)
        if any(o.lower().startswith(("error", "alarm")) for o in out):
            return False, "Controller refused: " + " | ".join(out)
        return True, "Sent %s (%s)" % (line, " | ".join(out) or "no reply yet")


def arm_joints(radius, z, b):
    """Joints 2, 3 and 5 (degrees) for a hand position and tilt B. Fitted to 17 measured poses, exact to 0.1 degree.
    Returns None when the position is out of reach."""
    A, F, H, R0, Z0 = 135.9, 205.55, 40.9, 51.94, 104.84
    s = math.radians(b)
    pr, pz = radius + H * math.sin(s) - R0, z + H * math.cos(s) - Z0
    v = (A * A + F * F - pr * pr - pz * pz) / (2 * A * F)
    if abs(v) > 1:
        return None
    q3 = math.asin(v)
    q2 = math.degrees(math.atan2(pr, pz) - math.atan2(F * math.cos(q3), A - F * math.sin(q3)))
    q3 = math.degrees(q3)
    return q2, q3, b - q2 - q3


def page(name="page.html"):
    import os
    return open(os.path.join(os.path.dirname(os.path.abspath(__file__)), name), "rb").read()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, ctype, body):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/":
            return self.send(200, "text/html; charset=utf-8", page())
        if path == "/ipad":
            return self.send(200, "text/html; charset=utf-8", page("ipad.html"))
        if path == "/status":
            cams = {n: {"error": c.error, "age": round(time.time() - c.stamp, 1) if c.stamp else None}
                    for n, c in CAMS.items()}
            return self.send(200, "application/json", json.dumps({"arm": ARM_THREAD.state, "cameras": cams, "enabled": ENABLED, "box": BOX, "max_step": MAX_STEP, "busy": BUSY, "recording": RECORDING[0], "note": NOTE[0], "note_bad": NOTE[1]}).encode())
        m = re.match(r"^/(stream|snap)/(\w+?)(?:\.jpg)?$", path)
        if m and m.group(2) in CAMS:
            cam = CAMS[m.group(2)]
            if m.group(1) == "snap":
                if not cam.jpeg or time.time() - cam.stamp > 3:
                    return self.send(503, "text/plain", (cam.error or "no fresh frame").encode())
                return self.send(200, "image/jpeg", cam.jpeg)
            self.send_response(200)
            self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            last = 0.0
            try:
                while True:
                    with cam.cond:
                        cam.cond.wait_for(lambda: cam.stamp > last, timeout=5)
                        jpeg, stamp = cam.jpeg, cam.stamp
                    if not jpeg or stamp == last:
                        continue
                    last = stamp
                    self.wfile.write(b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                                     + str(len(jpeg)).encode() + b"\r\n\r\n" + jpeg + b"\r\n")
                    time.sleep(0.08)
            except (BrokenPipeError, ConnectionResetError):
                return
        return self.send(404, "text/plain", b"not found")

    def do_POST(self):
        global ENABLED
        try:
            n = int(self.headers.get("Content-Length") or 0)
            if self.path == "/upload/ipad":
                if not 0 < n < 4000000:
                    return self.send(413, "text/plain", b"too large")
                data = self.rfile.read(n)
                if data[:2] != b"\xff\xd8":
                    return self.send(400, "text/plain", b"not a jpeg")
                CAMS["ipad"].put(data)
                return self.send(200, "text/plain", b"ok")
            req = json.loads(self.rfile.read(n) or b"{}")
            if self.path == "/api/enable":
                ENABLED = bool(req.get("on"))
                ok, msg = True, "Movement unlocked." if ENABLED else "Movement locked."
            elif self.path == "/api/move":
                ok, msg = (False, "Busy with: %s." % BUSY) if BUSY else ARM_THREAD.move(req)
            elif self.path == "/api/moveto":
                ok, msg = ARM_THREAD.routine("move", [("moveto", {k: float(v) for k, v in req.items() if k in "xyzabc"})])
            elif self.path == "/api/joints":
                ok, msg = ARM_THREAD.routine("joint move", [("joints", req["j"])])
            elif self.path == "/api/goto":
                ok, msg = ARM_THREAD.goto(req.get("to"))
            elif self.path == "/api/gripper":
                if "q" in req and 2.5 <= float(req["q"]) <= 8.0:
                    q = "%g" % float(req["q"])
                else:
                    q = {"off": "0", "a": OPEN_Q, "b": "7.5"}[req.get("to")]
                if not ENABLED:
                    ok, msg = False, "Movement is locked."
                else:
                    ok, msg = True, "Sent M67 E0 Q%s (%s)" % (q, " | ".join(ARM_THREAD.send("M67 E0 Q" + q)))
            elif self.path == "/api/rotate":
                ok, msg = ARM_THREAD.rotate(req)
            elif self.path == "/api/hold":
                ENABLED = False
                ARM_THREAD.send("!", wait=0.3)
                ok, msg = True, "Pause sent and movement locked. Use the red stop if the arm keeps moving."
            elif self.path == "/api/raw":
                allowed = {"stop": "o117", "unlock": "$X", "status": "?", "settings": "$$", "restart": "o100", "home": "o105=8"}
                ok, msg = True, " | ".join(ARM_THREAD.send(allowed[req.get("cmd")], wait=1.5))
            elif self.path == "/api/resume":
                ARM_THREAD.send("~", wait=0.3)
                ok, msg = True, "Resume sent."
            else:
                return self.send(404, "text/plain", b"not found")
        except Exception as e:
            ok, msg = False, "Error: %s" % e
        self.send(200 if ok else 409, "application/json", json.dumps({"ok": ok, "message": msg}).encode())


if __name__ == "__main__":
    CAMS = {n: Camera(n, *v) for n, v in CAMERAS.items()}
    for c in CAMS.values():
        c.start()
    CAMS["ipad"] = PushCam()
    Recorder(daemon=True).start()
    LOG = open("commands.log", "a")
    ARM_THREAD = Arm()
    ARM_THREAD.start()
    ThreadingHTTPServer.daemon_threads = True
    import os, ssl
    if os.path.exists("tls/cert.pem"):  # the iPad camera page needs https
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain("tls/cert.pem", "tls/key.pem")
        tls = ThreadingHTTPServer(("0.0.0.0", 8443), Handler)
        tls.socket = ctx.wrap_socket(tls.socket, server_side=True)
        threading.Thread(target=tls.serve_forever, daemon=True).start()
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
