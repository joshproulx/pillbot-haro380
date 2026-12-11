"""Practice: pick a pill, check the grip, set it back down somewhere free on the board. Repeat.
usage: practice.py N"""
import sys, math, random, time, csv, os
import sorter as S
n = int(sys.argv[1]) if len(sys.argv) > 1 else 5
os.makedirs("runs", exist_ok=True)
log = open("runs/practice_log.csv", "a", newline=""); w = csv.writer(log)
if log.tell() == 0:
    w.writerow(["time", "kind", "u", "v", "x_map", "y_map", "x_used", "y_used", "turn", "aim_steps", "gap_px", "held", "seconds"])
held_n = 0
for k in range(n):
    stamp = time.strftime("%Y%m%d-%H%M%S")
    pills = S.look(save="runs/%s_board.jpg" % stamp)
    p = None
    c = [q for q in pills if q["ok"]]
    if not c:
        print("nothing reachable"); break
    p = random.choice(c)
    t0 = time.time()
    try:
        gap, turn, wrist = S.pick(p)
    except S.Stop as e:
        print("stopped:", e, flush=True); S.grip("a", 0.2); S.moveto(z=202, c=0); continue
    held = gap >= S.CFG["min_gap_px"]
    held_n += held
    if held:  # set it down in a free spot
        for _ in range(60):
            x, y = random.uniform(195, 285), random.uniform(-70, 45)
            if all(math.hypot(x - q["x"], y - q["y"]) > 32 for q in pills if q is not p):
                break
        S.moveto(z=202, c=0); S.moveto(x=x, y=y); S.moveto(z=98); S.grip("a", 0.8); S.moveto(z=202)
    else:
        S.grip("a", 0.3); S.moveto(z=202, c=0)
    secs = round(time.time() - t0, 1)
    w.writerow([stamp, p["kind"], round(p["u"]), round(p["v"]), round(p["x"], 1), round(p["y"], 1), round(p["x_used"], 1), round(p["y_used"], 1), round(turn, 1), p["aim"], gap, int(held), secs]); log.flush()
    print("%d %-7s map X%.1f Y%.1f used X%.1f Y%.1f turn %.0f aim %s gap %d %s %.1fs" % (k, p["kind"], p["x"], p["y"], p["x_used"], p["y_used"], turn, p["aim"], gap, "HELD" if held else "miss", secs), flush=True)
S.joints(S.CFG["park"])
print("held %d of %d" % (held_n, n))
