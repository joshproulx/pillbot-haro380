"""Where do the jaws go when the hand turns? 10 December 2026.

The hand is parked over the printed cross at aim height (Z125, jaws 30 mm above the board) and turned in steps.
Nothing is touched or picked. At each turn a wrist picture is saved; where the cross shows in each picture tells
where the jaw point really is for that turn. Pictures and a list of the poses go to runs/<date>/turn/.
"""
import datetime, json, os, sys, time
import benchmac as M
import wsort as W

# t1: hand at X190 Y-15, turns to +-135 (cross 23 mm from the turning centre: direction clear, offset blurred)
# t2: hand at X175.5 Y-16, turns to +-90 (cross within a few mm of the turning centre)
PASSES = {"t1": (190.0, -15.0, [0.0, 22.5, 45.0, 67.5, 90.0, 112.5, 135.0, 0.0, -22.5, -45.0, -67.5, -90.0, -112.5, -135.0, 0.0]),
          # t3: after the second re-home, cross back at X190: same as t2 with the hand over the cross again
          "t3": (196.0, -17.0, [0.0, 22.5, 45.0, 67.5, 90.0, 0.0, -22.5, -45.0, -67.5, -90.0, 0.0]),
          # t4: after the cat: hand camera re-aimed by hand, arm re-homed a third time. Ends with an empty close and open.
          "t4": (196.0, -17.0, [0.0, 22.5, 45.0, 67.5, 90.0, 0.0, -22.5, -45.0, -67.5, -90.0, 0.0]),
          "t2": (175.5, -16.0, [0.0, 22.5, 45.0, 67.5, 90.0, 0.0, -22.5, -45.0, -67.5, -90.0, 0.0])}
Z = 125.0
out = os.path.join(W.HERE, "runs", datetime.datetime.now(W.CET).strftime("%Y-%m-%d"), "turn")
os.makedirs(out, exist_ok=True)
tag = sys.argv[1] if len(sys.argv) > 1 else "t1"
HX, HY, TURNS = PASSES[tag]
if M.status()["arm"]["state"] != "Idle":
    sys.exit("arm is not Idle")
M.enable(True)
rows = []
try:
    W.grip("a", 0.3)
    M.moveto(z=W.TRAVEL_Z, c=0.0); W.carry(HX, HY); M.moveto(z=Z)
    for i, c in enumerate(TURNS):
        got = M.moveto(c=c); time.sleep(0.8)
        f = "%s_%02d_c%+06.1f.jpg" % (tag, i, c)
        M.snap(os.path.join(out, f))
        rows.append({"file": f, "c": c, "reported": got, "clock": datetime.datetime.now(W.CET).strftime("%H:%M:%S")})
        print(f, got, flush=True)
    if tag == "t4":
        M.moveto(c=0.0); M.moveto(z=W.CHECK_Z); time.sleep(0.5)
        W.grip("b", 1.2); M.snap(os.path.join(out, tag + "_grip_closed_empty.jpg"))
        W.grip("a", 1.0); M.snap(os.path.join(out, tag + "_grip_open.jpg"))
    json.dump({"hand": [HX, HY, Z], "poses": rows}, open(os.path.join(out, tag + "_poses.json"), "w"), indent=1)
finally:
    try:
        M.moveto(c=0.0); M.moveto(z=W.TRAVEL_Z); W.carry(M.HOME[0], M.HOME[1])
    finally:
        M.enable(False); print("movement locked")
