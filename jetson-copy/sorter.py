#!/usr/bin/env python3
"""Sort the pills on the board into their bottles, with no person or agent in the loop.

Run on the Jetson while bench_server.py is running:
    python3 sorter.py            sort until the board is empty
    python3 sorter.py --count 1  do one pill and stop
    python3 sorter.py --look     only look and print what it would do

Each cycle: park, photograph the board with the tower camera, choose a pill,
pick it up, check through the wrist camera that it is held, carry it to the
bottle for that kind of pill, lower to the mouth, release.
"""
import argparse, csv, json, math, os, sys, time, urllib.request
import cv2, numpy as np
import vision

B = "http://localhost:8380"
CFG = {
    # tower pixel (u, v) to arm position (mm), hand straight down
    "x0": 238.3, "u0": 866.0, "v0": 317.1, "px_per_mm": 4.1,
    "aim_z": 125.0, "aim_px": (590, 185),
    "turn_hand": True, "turn_shift": (7.7, 9.1),          # every pill fits the open jaws without turning the hand
    "aim_fix": False,            # wrist-camera aim correction just before the hand goes down
    "pick_z": 88.5, "travel_z": 202.0, "check_z": 150.0,
    "reach_x": (178.0, 300.0), "reach_y": (-95.0, 75.0),
    "min_gap_px": 100,           # pads further apart than this after lifting = something is held
    "neighbour_px": 105,         # pills closer than this to another are left for later
    "park": [40.0, -35.94, 28.14, 0.0, 7.8, -3.26],
    "board_ready": [0.0, -24.77, 20.72, 0.0, 4.05, 0.0],
    "approach": [56.62, -81.87, 0.0, -29.74, 0.0],   # joints 2 to 6, above the bottles, tilted 55 degrees
    "retreat": [4.51, -12.04, 0.0, -47.47, 0.0],     # joints 2 to 6, pulled back, still tilted
    "drop_radius": 389.5,
    # kind of pill: (base angle in degrees, height at which to let go)
    # kind of pill: arm point (x, y, z) at which to let go, hand tilted 30 degrees toward the bottle
    # the fourth number is the hand tilt in degrees; bottle 3 is further out and needs 45
    "bottles": {"tan": (357.5, -95.4, 222.0, 30.0), "red": (343.8, -16.2, 147.0, 30.0),
                "round": (332.9, 163.8, 150.0, 30.0), "softgel": (380.2, 34.7, 190.0, 45.0)},
    # The black tray beside the board (--trays). Its divider walls were found by sliding the hand along it and
    # watching the wrist camera: walls every 45 mm. Kind of pill: compartment centre (x, y), hand straight down.
    "trays": {"tan": (112.0, 158.0), "red": (157.0, 158.0), "round": (202.0, 158.0), "softgel": (247.0, 158.0)},
    "tray_z": 122.0,             # jaw tips just inside the compartment
    "reach_r": (177.0, 328.0),   # distance from the base the hand can reach when straight down
    "tilt_z": 100.0,             # height at which the hand is tilted inward and carried to a pill near the base
}


def arm_joints(radius, z, b):
    """Joints 2, 3 and 5 for a hand position and tilt B (same model as in bench_server.py)."""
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


def can_reach(radius, z, b):
    q = arm_joints(radius, z, b)
    return q is not None and q[2] <= 7.0 and q[1] <= 51.5 and q[0] >= -36.5 and radius <= 295


def jaw_shift(c):
    """How far the jaws move sideways when the hand is turned to heading c (they sit a little off the turning axis)."""
    to_arm(0, 0)
    ts = (_MAP or {}).get("turn_shift", CFG["turn_shift"])   # measured at 90 degrees
    d = ((ts[1] - ts[0]) / 2.0, -(ts[0] + ts[1]) / 2.0)
    t = math.radians(c)
    return d[0] * math.cos(t) - d[1] * math.sin(t) - d[0], d[0] * math.sin(t) + d[1] * math.cos(t) - d[1]


def tilt_plan(p, pills):
    """A pill too close to the base for a straight-down hand: tilt the hand inward so the jaw tips reach back
    toward the base while the wrist stays where the arm can go. Returns the plan or None."""
    mm = 1.0 / 4.35
    th = math.radians(-p["angle"])
    own = (math.degrees(th) + 90.0) % 180.0 - 90.0
    radial = math.degrees(math.atan2(p["y"], p["x"]))
    if p["long"] > 1.3 * p["short"]:
        cands = [own, own - 180.0, own + 180.0]
    else:
        cands = [radial, 0.0, own, own - 180.0, own + 180.0, 90.0, -90.0]
    cands = sorted({round(c, 1) for c in cands if abs(c) <= 115.0}, key=lambda c: abs(c - radial))
    for tilt in (30.0, 35.0):
        k = 97.5 * math.sin(math.radians(tilt))
        zp = round(CFG["pick_z"] - 97.5 + 97.5 * math.cos(math.radians(tilt)), 1)
        for c in cands:
            t = math.radians(c)
            ext = (p["long"] * abs(math.sin(th - t)) + p["short"] * abs(math.cos(th - t))) * mm
            if ext > 21.0:
                continue
            clear = True
            for q in pills:
                if q is p:
                    continue
                dx, dy = q["x"] - p["x"], q["y"] - p["y"]
                along, across = abs(-dx * math.sin(t) + dy * math.cos(t)), abs(dx * math.cos(t) + dy * math.sin(t))
                if along < 27 and across < 11:
                    clear = False
            sx, sy = jaw_shift(c)
            tx, ty = p["x"] + k * math.cos(t) - sx, p["y"] + k * math.sin(t) - sy
            r = math.hypot(tx, ty)
            f = max(r, 190.0) / r
            ax, ay = tx * f, ty * f
            if (clear and -60 <= ty <= 150 and can_reach(r, zp, tilt) and can_reach(r, CFG["tilt_z"], tilt)
                    and can_reach(190.0 if r < 190 else r, CFG["tilt_z"], tilt)):
                return {"tilt": tilt, "c": c, "x": round(tx, 1), "y": round(ty, 1), "ax": round(ax, 1), "ay": round(ay, 1), "z": zp}
    return None


class Stop(Exception):
    pass


def api(path, body=None):
    req = urllib.request.Request(B + path, data=None if body is None else json.dumps(body).encode())
    try:
        return json.loads(urllib.request.urlopen(req, timeout=10).read())
    except urllib.error.HTTPError as e:
        return json.loads(e.read())


def run(path, body):
    """Start a move and wait until it has finished. Raises Stop if it did not complete."""
    r = api(path, body)
    if not r.get("ok"):
        raise Stop(r.get("message"))
    while True:
        time.sleep(0.1)
        s = api("/status")
        if not s.get("busy"):
            break
    if s.get("note_bad"):
        raise Stop(s.get("note"))
    return s["arm"]


def joints(j):
    return run("/api/joints", {"j": j})


def moveto(**kw):
    return run("/api/moveto", kw)


def grip(to, wait=0.9):
    r = api("/api/gripper", {"to": to})
    if not r.get("ok"):
        raise Stop(r.get("message"))
    time.sleep(wait)


def snap(cam):
    data = urllib.request.urlopen(B + "/snap/%s.jpg" % cam, timeout=5).read()
    return cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR), data


def to_arm(u, v):
    """Tower pixel to arm position. Uses the fitted map in tower_map.json when it exists."""
    global _MAP
    if _MAP is None:
        try:
            _MAP = json.load(open("tower_map.json"))
        except Exception:
            _MAP = {}
    if _MAP:
        sx, sy = _MAP.get("shift", (0.0, 0.0))  # set-down tests leave the tablet a little to one side of the jaws
        return _MAP["x"][0] + _MAP["x"][1] * u + _MAP["x"][2] * v + sx, _MAP["y"][0] + _MAP["y"][1] * u + _MAP["y"][2] * v + sy
    return CFG["x0"] + (u - CFG["u0"]) / CFG["px_per_mm"], (CFG["v0"] - v) / CFG["px_per_mm"]


_MAP = None


def look(save=None):
    joints(CFG["park"])
    time.sleep(0.8)
    img, data = snap("tower")
    if save:
        open(save, "wb").write(data)
    pills = vision.find_pills(img)
    for p in pills:
        p["x"], p["y"] = to_arm(p["u"], p["v"])
        others = [math.hypot(p["u"] - q["u"], p["v"] - q["v"]) for q in pills if q is not p]
        p["near"] = min(others) if others else 9999
        p["ok"] = (not p["edge"] and CFG["reach_r"][0] <= math.hypot(p["x"], p["y"]) <= CFG["reach_r"][1]
                   and p["x"] <= CFG["reach_x"][1]
                   and CFG["reach_y"][0] <= p["y"] <= CFG["reach_y"][1] and p["kind"] in CFG["bottles"])
    mm = 1.0 / 4.35   # millimetres per tower pixel
    for p in pills:
        # The jaws open along Y with the hand unturned, along X when turned 90 degrees. A grip is possible when the
        # pill fits the 27 mm opening that way and no other pill sits where the pads will come down.
        th = math.radians(-p["angle"])
        # Third choice: turn the hand to the pill's own angle, so the jaws close across its narrow side.
        own = round((math.degrees(th) + 90.0) % 180.0 - 90.0, 1)
        p["turn"] = None
        for turn in ((0.0, 90.0, own) if CFG["turn_hand"] else (0.0,)):
            t = math.radians(turn)
            ext = (p["long"] * abs(math.sin(th - t)) + p["short"] * abs(math.cos(th - t))) * mm
            clear = True
            for q in pills:
                if q is p:
                    continue
                dx, dy = q["x"] - p["x"], q["y"] - p["y"]
                along, across = abs(-dx * math.sin(t) + dy * math.cos(t)), abs(dx * math.cos(t) + dy * math.sin(t))
                if along < 27 and across < 11:
                    clear = False
            if ext <= (21.0 if turn == own else 14.0) and clear:
                p["turn"] = turn
                break
        p["ok"] = p["ok"] and p["turn"] is not None
    for p in pills:
        p["plan"] = None
        if (not p["ok"] and not p["edge"] and p["kind"] in CFG["bottles"] and math.hypot(p["x"], p["y"]) < CFG["reach_r"][0]
                and CFG["reach_y"][0] <= p["y"] <= CFG["reach_y"][1]):
            p["plan"] = tilt_plan(p, pills)
            p["ok"] = p["plan"] is not None
    return pills


def choose(pills, skip):
    c = [p for p in pills if p["ok"] and not any(math.hypot(p["u"] - a, p["v"] - b) < 25 for a, b in skip)]
    pool = c
    return max(pool, key=lambda p: p["near"]) if pool else None


def pick(p):
    """Returns the pad gap in pixels after lifting (0 means nothing held)."""
    if p.get("plan"):
        return pick_tilted(p)
    c = float(p.get("turn", 0.0))
    if c:  # turning the hand shifts the jaws; measured by setting a tablet down turned and unturned
        to_arm(0, 0)
        ts = (_MAP or {}).get("turn_shift", CFG["turn_shift"])
        # ts was measured at 90 degrees. It comes from the jaws sitting a little off the turning axis, by d.
        # At any other angle the jaws move by (d turned by that angle) minus d.
        d = ((ts[1] - ts[0]) / 2.0, -(ts[0] + ts[1]) / 2.0)
        t = math.radians(c)
        sx = d[0] * math.cos(t) - d[1] * math.sin(t) - d[0]
        sy = d[0] * math.sin(t) + d[1] * math.cos(t) - d[1]
        p["x"], p["y"] = p["x"] - sx, p["y"] - sy
    joints(CFG["board_ready"])
    grip("a", 0.1)
    moveto(x=p["x"], y=p["y"], z=CFG["travel_z"], c=c)
    moveto(z=CFG["aim_z"])
    x, y = p["x"], p["y"]
    p["aim"] = []
    for i in range(4):
        # Last-moment aim: the wrist camera sees the pill under the hand. Slide until it sits where pills that were
        # gripped cleanly have sat. Measured: the pill moves 14.8 px per mm of hand travel sideways, 12.7 px forward.
        time.sleep(0.4)
        aim, aimdata = snap("wrist")
        if i == 0:
            open("runs/last_aim.jpg", "wb").write(aimdata)
        found = vision.aim_blob(aim, CFG["aim_px"]) if CFG["aim_fix"] else None
        if not found:
            break
        ex, ey = CFG["aim_px"][0] - found[0], CFG["aim_px"][1] - found[1]
        p["aim"].append((round(-ex), round(-ey)))
        if math.hypot(ex, ey) < 40 or i == 3:
            break
        hx, hy = ey / 12.7, ex / 14.8          # in the hand's own frame
        t = math.radians(c)
        mx, my = hx * math.cos(t) - hy * math.sin(t), hx * math.sin(t) + hy * math.cos(t)
        n = max(1.0, math.hypot(mx, my) / 14.0)
        x, y = x + 0.9 * mx / n, y + 0.9 * my / n
        moveto(x=x, y=y)
    p["x_used"], p["y_used"] = x, y
    moveto(z=CFG["pick_z"])
    grip("b", 1.0)
    moveto(z=CFG["check_z"])
    time.sleep(0.5)
    img, data = snap("wrist")
    gap, runs = vision.grip_gap(img)
    p["held_red"] = vision.held_is_red(img, runs)
    return gap, c, data


def pick_tilted(p):
    """Pick a pill close to the base with the hand tilted inward. The grip check through the wrist camera only
    works with the hand straight down, so the pill is carried out to where the hand can stand up, and checked there."""
    pl = p["plan"]
    joints(CFG["board_ready"])
    grip("a", 0.1)
    moveto(x=pl["ax"], y=pl["ay"], z=CFG["travel_z"], c=pl["c"])
    moveto(z=CFG["tilt_z"])
    moveto(b=pl["tilt"])
    moveto(x=pl["x"], y=pl["y"])
    time.sleep(0.4)
    open("runs/last_aim.jpg", "wb").write(snap("wrist")[1])
    p["aim"] = []
    p["x_used"], p["y_used"] = pl["x"], pl["y"]
    moveto(z=pl["z"])
    grip("b", 1.0)
    moveto(z=CFG["tilt_z"])
    moveto(x=pl["ax"], y=pl["ay"])
    moveto(b=0)
    moveto(z=CFG["check_z"])
    time.sleep(0.5)
    img, data = snap("wrist")
    gap, runs = vision.grip_gap(img)
    p["held_red"] = vision.held_is_red(img, runs)
    return gap, pl["c"], data


def set_back(p):
    """Put down what is in the pads, straight below the hand. After a tilted pick that is further from the base
    than where the pill was, which also brings it into easier reach."""
    moveto(z=CFG["pick_z"] + 1)
    grip("a", 0.8)


def stand_up(p):
    """After a pick: bring the hand straight down again, at travel height, unturned."""
    moveto(z=CFG["travel_z"], c=0)


def deliver(kind):
    """Carry the held pill to its bottle and let go just above the mouth.
    Drop poses were found by centring the tips over each mouth with the wrist camera, hand tilted 30 degrees."""
    x, y, z, tilt = CFG["bottles"][kind]
    head = round(math.degrees(math.atan2(y, x)), 1)
    top = max(z, 215.0)
    moveto(z=CFG["travel_z"], c=0)
    moveto(x=300, y=0, z=215, b=-tilt)
    moveto(x=x, y=y, z=top, c=head)
    if top > z:
        moveto(z=z)
    grip("a", 1.0)
    if top > z:
        moveto(z=top)
    moveto(x=300, y=0, z=215, c=0)
    moveto(b=0, z=CFG["travel_z"])


def deliver_tray(kind):
    """Carry the held pill to its compartment in the black tray, hand straight down, and let go inside it."""
    x, y = CFG["trays"][kind]
    moveto(z=CFG["travel_z"], c=0)
    moveto(x=x, y=y)
    moveto(z=CFG["tray_z"])
    grip("a", 0.8)
    moveto(z=CFG["travel_z"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--count", type=int, default=999)
    ap.add_argument("--look", action="store_true")
    ap.add_argument("--only", help="only this kind of pill")
    ap.add_argument("--trays", action="store_true", help="sort into the black tray instead of the bottles")
    a = ap.parse_args()
    os.makedirs("runs", exist_ok=True)
    log = open("runs/sorter_log.csv", "a", newline="")
    w = csv.writer(log)
    if log.tell() == 0:
        w.writerow(["time", "kind", "u", "v", "x", "y", "turn", "gap_px", "result", "seconds"])
    if not api("/status").get("enabled"):
        sys.exit("Movement is locked. Unlock it on the bench page first.")
    done, miss, skip = 0, 0, []
    # After any bump the arm's aim drifts by several millimetres. When a pick misses, the next tries use
    # small offsets; the first offset that works is kept in tower_map.json for later picks.
    trials = [(0, 0), (-8, 0), (8, 0), (0, -6), (0, 6), (-14, 0), (14, 0)]
    trial = 0
    try:
        while done + miss < a.count:
            stamp = time.strftime("%Y%m%d-%H%M%S")
            pills = look(save="runs/%s_board.jpg" % stamp)
            try:
                table0 = snap("ipad")[0]
            except Exception:
                table0 = None
            left = {}
            for p in pills:
                left[p["kind"]] = left.get(p["kind"], 0) + 1
            print("board:", left, "reachable:", sum(p["ok"] for p in pills), flush=True)
            if a.only:
                for q in pills:
                    q["ok"] = q["ok"] and q["kind"] == a.only
            p = choose(pills, skip)
            if a.look:
                for q in sorted(pills, key=lambda q: -q["near"]):
                    how = "skip" if not q["ok"] else ("tilted %s" % q["plan"] if q["plan"] else "ok, turn %s" % q["turn"])
                    print("  %-8s u%5.0f v%5.0f -> X%6.1f Y%6.1f near %4.0f %s" % (q["kind"], q["u"], q["v"], q["x"], q["y"], q["near"], how))
                print("would pick:", p and (p["kind"], round(p["x"], 1), round(p["y"], 1)))
                return
            if not p:
                print("nothing left that I can reach")
                break
            t0 = time.time()
            off = trials[trial % len(trials)]
            p["x"], p["y"] = p["x"] + off[0], p["y"] + off[1]
            if p.get("plan"):
                for kx, ky in (("x", "y"), ("ax", "ay")):
                    p["plan"][kx], p["plan"][ky] = p["plan"][kx] + off[0], p["plan"][ky] + off[1]
            try:
                gap, c, wrist = pick(p)
            except Stop as e:
                print("  could not reach %s at X%.0f Y%.0f: %s" % (p["kind"], p["x"], p["y"], e), flush=True)
                skip.append((p["u"], p["v"]))
                w.writerow([stamp, p["kind"], round(p["u"]), round(p["v"]), round(p["x"], 1), round(p["y"], 1), "", "", "unreachable", round(time.time() - t0, 1)])
                log.flush()
                grip("a", 0.2)
                try:
                    if p.get("plan") and abs(api("/status")["arm"]["cartesian"][4]) > 1:
                        # stopped part way through a tilted pick: back out the way it came in
                        if api("/status")["arm"]["cartesian"][2] < CFG["tilt_z"] - 1:
                            moveto(z=CFG["tilt_z"])
                        moveto(x=p["plan"]["ax"], y=p["plan"]["ay"])
                        moveto(b=0)
                    stand_up(p)
                except Stop as e2:
                    sys.exit("Stopped with the hand in an awkward pose: %s" % e2)
                continue
            open("runs/%s_grip.jpg" % stamp, "wb").write(wrist)
            held = gap >= CFG["min_gap_px"]
            if held and trial and not p.get("plan"):
                m = json.load(open("tower_map.json")); sh = m.get("shift", [0.0, 0.0])
                if c and abs(c - 90.0) > 1:
                    pass    # turned to an odd angle: keep the offset for this pick only
                elif c:     # the miss was with the hand turned: correct the turned-hand offset, not the map
                    ts = m.get("turn_shift", list(CFG["turn_shift"]))
                    m["turn_shift"] = [ts[0] - off[0], ts[1] - off[1]]
                else:
                    m["shift"] = [sh[0] + off[0], sh[1] + off[1]]
                json.dump(m, open("tower_map.json", "w"))
                global _MAP
                _MAP = None
                print("  aim corrected by %s mm; map shift now %s, turned-hand shift %s" % (off, m["shift"], m.get("turn_shift")), flush=True)
            trial = 0 if held else trial + 1
            if held and not vision.grip_matches(p["kind"], gap, p.get("held_red")):
                # Not what we aimed for (wrong width or colour): never carry it to a bottle. Set it back down.
                set_back(p)
                stand_up(p)
                skip.append((p["u"], p["v"]))
                miss += 1
                secs = round(time.time() - t0, 1)
                w.writerow([stamp, p["kind"], round(p["u"]), round(p["v"]), round(p["x"], 1), round(p["y"], 1), round(c, 1), gap, "wrong pill in the pads, put back", secs])
                log.flush()
                print("  picked something that is not a %s (pad gap %d px, red %s): put it back" % (p["kind"], gap, p.get("held_red")), flush=True)
                continue
            if held:
                stand_up(p)
                (deliver_tray if a.trays else deliver)(p["kind"])
                joints(CFG["park"]); time.sleep(0.8)
                spills = vision.table_spills(table0, snap("ipad")[0]) if table0 is not None else []
                done += 1
                result = "delivered" if not spills else "dropped but a new pale spot is on the table at %s" % [tuple(round(v) for v in sp) for sp in spills]
            else:
                grip("a", 0.3)
                stand_up(p)
                miss += 1
                result = "missed"
                if sum(1 for s in skip if math.hypot(s[0] - p["u"], s[1] - p["v"]) < 60) >= 2:
                    skip.append((p["u"], p["v"]))
                skip.append((-1, -1))
            secs = round(time.time() - t0, 1)
            w.writerow([stamp, p["kind"], round(p["u"]), round(p["v"]), round(p["x"], 1), round(p["y"], 1), round(c, 1), gap, result + (", hand tilted in %d" % p["plan"]["tilt"] if p.get("plan") else ""), secs])
            log.flush()
            print("  %s %s at X%.0f Y%.0f, turn %.0f, pad gap %d px, %.1f s" % (result, p["kind"], p["x"], p["y"], c, gap, secs), flush=True)
            os.replace("runs/last_aim.jpg", "runs/%s_aim.jpg" % stamp)
            print("    aim view: pill at", p.get("aim"), flush=True)
    finally:
        try:
            joints(CFG["park"])
        except Exception:
            pass
        print("delivered %d, missed %d" % (done, miss))


if __name__ == "__main__":
    main()
