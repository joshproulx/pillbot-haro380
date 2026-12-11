#!/usr/bin/env python3
"""Pill sorter that uses only the wrist camera. Runs on the Mac and drives the bench page.

    wsort.py look                                   photograph the board from ten stops, list every pill; no contact
    wsort.py batch --batch NAME [--count N]         survey, then pick and deliver every pill it can reach, with timings
    wsort.py one LOOK_X LOOK_Y KIND [--batch NAME]  pick the pill seen from that look position, deliver it as KIND

One pill: look from Z200, go over the pill at Z125, read which way it lies, turn the hand so the pads close across
its narrow width, correct the aim at Z125 and Z110, lower to Z95, close, lift to Z150, read how far apart the pads
are held. Held: rise, carry around the base to the compartment in tray_map.json, lower to its release height, open.
Not held: lower to Z96 and open there. Every step is timed and written to runs/moves.csv; every pill to runs/pills.csv.
"""
import argparse, csv, datetime, json, math, os, sys, time
import benchmac as M

CET = datetime.timezone(datetime.timedelta(hours=1))   # the bench log uses the Jetson clock

HERE = os.path.dirname(os.path.abspath(__file__))
TRAY = json.load(open(os.path.join(HERE, "tray_map.json")))
PICK_Z, AIM_Z, AIM2_Z, CHECK_Z, TRAVEL_Z = 95.0, 125.0, 110.0, 150.0, 200.0
JAW_Y = 6.2          # the jaws sit this far to the minus-Y side of the hand's axis (hand unturned)
HELD_MM = 2.0        # pads held further apart than this after lifting = something is held


class Run:
    """Timing and files for one pill."""

    def __init__(self, batch, kind, outdir):
        self.batch, self.kind, self.dir = batch, kind, outdir
        self.t0, self.last, self.steps = time.time(), time.time(), []
        self.id = datetime.datetime.now(CET).strftime("%Y%m%d-%H%M%S")
        os.makedirs(outdir, exist_ok=True)

    def step(self, name, **info):
        now = time.time()
        self.steps.append({"step": name, "start_s": round(self.last - self.t0, 2), "end_s": round(now - self.t0, 2),
                           "clock_end": datetime.datetime.now(CET).strftime("%H:%M:%S"), **info})
        print("%6.1f s  %-22s %s" % (now - self.t0, name, info or ""), flush=True)
        self.last = now

    def snap(self, tag):
        return M.snap(os.path.join(self.dir, "%s_%s.jpg" % (self.id, tag)))

    def save(self, row):
        json.dump({"pill": row, "steps": self.steps}, open(os.path.join(self.dir, self.id + ".json"), "w"), indent=1)
        runs = os.path.join(HERE, "runs")
        new = not os.path.exists(os.path.join(runs, "moves.csv"))
        with open(os.path.join(runs, "moves.csv"), "a", newline="") as f:
            w = csv.writer(f)
            if new:
                w.writerow(["batch", "pill_id", "kind", "step", "start_s", "end_s", "seconds", "clock_end"])
            for s in self.steps:
                w.writerow([self.batch, self.id, self.kind, s["step"], s["start_s"], s["end_s"], round(s["end_s"] - s["start_s"], 2), s["clock_end"]])
        new = not os.path.exists(os.path.join(runs, "pills.csv"))
        with open(os.path.join(runs, "pills.csv"), "a", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(row))
            if new:
                w.writeheader()
            w.writerow(row)


def grip(to, wait=1.0):
    r = M.api("/api/gripper", {"to": to})
    if not r.get("ok"):
        raise SystemExit("gripper refused: %s" % r.get("message"))
    time.sleep(wait)


def here():
    return M.status()["arm"]["cartesian"][:3]


def carry(x, y, z=TRAVEL_Z):
    """Move at travel height around the base: angle and distance from the base change together, in steps of at most
    20 degrees, so the path never cuts inside the arm's inner reach the way a straight line can."""
    cx, cy, _ = here()
    a0, a1, r0, r1 = math.atan2(cy, cx), math.atan2(y, x), math.hypot(cx, cy), math.hypot(x, y)
    n = max(1, int(math.ceil(abs(math.degrees(a1 - a0)) / 20.0)))
    for i in range(1, n + 1):
        a, r = a0 + (a1 - a0) * i / n, r0 + (r1 - r0) * i / n
        M.moveto(x=round(r * math.cos(a), 2), y=round(r * math.sin(a), 2), z=z)


def see(run, tag, z):
    """The pill nearest the jaw pixel at this height, and the hand-frame move (forward, sideways, mm) that centres it."""
    tgt, (su, sv) = M.jaw_px(z), M.scale(z)
    ps = M.pill_shapes(run.snap(tag))
    if not ps:
        return None, 0.0, 0.0
    p = min(ps, key=lambda q: (q["u"] - tgt[0]) ** 2 + (q["v"] - tgt[1]) ** 2)
    return p, -(p["v"] - tgt[1]) / sv, -(p["u"] - tgt[0]) / su


def shift(hx, hy, fwd, side, c):
    t = math.radians(c)
    return hx + fwd * math.cos(t) - side * math.sin(t), hy + fwd * math.sin(t) + side * math.cos(t)


def pick(run, look=None, known=None):
    """Returns (held, width_mm, info). Leaves the hand at CHECK_Z holding the pill, or opened low over the board.
    Either look from a position first, or go straight to a pill already found by the survey (known)."""
    info = {}
    grip("a", 0.3)
    if known:
        px, py = known["x"], known["y"]
        info.update(board_x=round(px, 1), board_y=round(py, 1), lies_deg=known["angle"], long_px=known["long"], short_px=known["short"], redness=known["da"])
        carry(px, py + JAW_Y); M.moveto(c=0.0); run.step("go to pill")
    else:
        carry(look[0], look[1]); M.moveto(c=0.0); time.sleep(0.7)
        ps = [p for p in M.pill_shapes(run.snap("a_look")) if not p["cut"]]
        if not ps:
            run.step("look: nothing seen"); return False, None, info
        p = min(ps, key=lambda q: (q["u"] - 594) ** 2 + (q["v"] - 346) ** 2)
        px, py = M.look_xy(look, p["u"], p["v"])
        info.update(board_x=round(px, 1), board_y=round(py, 1), lies_deg=p["angle"], long_px=p["long"], short_px=p["short"], redness=p["da"])
        run.step("look", pill_xy=[round(px, 1), round(py, 1)])
    hx, hy, c = px, py + JAW_Y, 0.0
    M.moveto(x=hx, y=hy, z=AIM_Z); time.sleep(0.7)
    p, fwd, side = see(run, "b_aim125_unturned", AIM_Z)
    if not p or math.hypot(fwd, side) > 16:
        run.step("aim: pill not where expected"); M.moveto(z=TRAVEL_Z); return False, None, info
    hx, hy = shift(hx, hy, fwd, side, c)
    if p["long"] > 1.3 * p["short"]:
        c = p["angle"]
    info["hand_turn_deg"] = c
    info["named_close"] = name_close(p)
    run.step("aim at Z125", correction_mm=[round(fwd, 1), round(side, 1)], turn_to=c)
    if c:
        M.moveto(x=hx, y=hy, z=AIM_Z, c=c); time.sleep(0.7)
        p, fwd, side = see(run, "b_aim125_turned", AIM_Z)
        if not p or math.hypot(fwd, side) > 16:
            run.step("aim: pill lost after the turn"); M.moveto(z=TRAVEL_Z, c=0.0); return False, None, info
        hx, hy = shift(hx, hy, fwd, side, c)
        if not p["cut"]:
            info["named_close"] = name_close(p)     # the turned picture shows a long pill whole
        run.step("turn and re-aim", correction_mm=[round(fwd, 1), round(side, 1)])
    M.moveto(x=hx, y=hy, z=AIM2_Z); time.sleep(0.6)
    p, fwd, side = see(run, "b_aim110", AIM2_Z)
    if p and abs(side) < 8:
        hx, hy = shift(hx, hy, 0.0, side, c)     # the pill runs off the picture at this height: sideways only
        M.moveto(x=hx, y=hy, z=AIM2_Z)
    run.step("aim at Z110", correction_mm=[0.0, round(side, 1)])
    M.moveto(z=PICK_Z); run.step("lower")
    run.snap("d_at_pick_height")
    grip("b", 1.2); run.step("close")
    M.moveto(z=CHECK_Z); time.sleep(0.5)
    w = M.grip_width(run.snap("e_grip"))
    held = w is not None and w > HELD_MM
    info.update(pick_x=round(hx, 1), pick_y=round(hy, 1), grip_mm=w)
    run.step("lift and check grip", grip_mm=w, held=held)
    if not held:
        M.moveto(z=PICK_Z + 1.0); grip("a", 0.6); M.moveto(z=TRAVEL_Z, c=0.0); run.step("miss: opened low")
    return held, w, info


def deliver(run, kind):
    cx, cy = TRAY["compartments"][kind]["x"], TRAY["release_y"]
    M.moveto(z=TRAVEL_Z, c=0.0)
    w = M.grip_width(run.snap("f_before_carry"))
    if w is None or w <= HELD_MM:
        # never open the jaws up high on the strength of a reading: go back down over the board first
        M.moveto(z=PICK_Z + 1.0); grip("a", 0.6); M.moveto(z=TRAVEL_Z)
        run.step("lost while rising: opened low", grip_mm=w); return False
    run.step("rise")
    carry(cx, cy + JAW_Y); run.step("carry")
    w = M.grip_width(run.snap("g_over_tray"))
    sure = w is not None and w > HELD_MM
    # whatever the reading says, finish the delivery: lower into the compartment before opening
    M.moveto(z=TRAY["release_z"]); run.step("lower into compartment", grip_mm=w)
    grip("a", 0.8); run.step("release")
    M.moveto(z=TRAVEL_Z); run.step("rise from tray")
    return sure


def one(look, kind, batch, outdir, known=None):
    run = Run(batch, kind, outdir)
    row = {"batch": batch, "pill_id": run.id, "kind": kind, "clock_start": datetime.datetime.now(CET).strftime("%H:%M:%S")}
    held, w, info = pick(run, look, known)
    # The close picture is the better view. Where it names the pill differently from the survey, go by the close one.
    close = info.get("named_close", "unknown")
    row["named_survey"] = kind
    if close in TRAY["compartments"] and close != kind:
        print("        named %s from far, %s from close: going by the close picture" % (kind, close), flush=True)
        kind = close
    row["kind"] = run.kind = kind
    delivered = deliver(run, kind) if held else False
    row.update(info)
    row.update(held=held, delivered=delivered, compartment=kind if delivered else "", seconds=round(time.time() - run.t0, 1))
    for k in ("board_x", "board_y", "lies_deg", "long_px", "short_px", "redness", "hand_turn_deg", "pick_x", "pick_y", "grip_mm", "named_close"):
        row.setdefault(k, "")
    run.save(dict(sorted(row.items())))
    return row


BOARD = (90.0, 305.0, -138.0, 82.0)      # x0, x1, y0, y1 of the white board, inside its edges (the plus-Y edge shows as a pale strip)
REACH = (181.0, 322.0)                  # distance from the base at which the hand, straight down, can pick
# Ten look positions at Z200. Each picture covers 23 to 100 mm base-ward of the hand and 83 mm to each side.
# Rows 42 mm apart, so a 21 mm tablet cut off by the pads in one picture is whole in the next.
GRID = [(x, y) for x in (180.0, 222.0, 264.0, 306.0) for y in (-62.0, 22.0)] + [(328.0, -40.0), (328.0, 22.0)]
LINE_X = (276.0, 286.0)                 # the printed dashed line: pale false sightings come from here


def name_pill(p):
    """Kind of pill from its size and colour in a wrist picture taken at Z200 (about 7.4 px per mm)."""
    if not (55 <= p["long"] <= 235 and p["short"] >= 40):
        return "unknown"
    if p["da"] > 30:
        return "red"
    if p["long"] >= 140:
        return "tan"
    if p["long"] <= 105:
        if p["db"] >= 12:
            return "softgel"            # yellow-green; the round tablets are near white
        if p["long"] >= 70 and p["short"] / p["long"] >= 0.75:
            return "round"
    return "unknown"


def name_close(p):
    """Kind of pill from the close picture at Z125, the one taken with the pill under the jaws (about 14 px per mm).
    Measured 9 December: red redness 55 to 65; tan 370 to 436 px long; round 215 to 232 by 208 to 223."""
    if p["da"] > 30:
        return "red"
    if p["long"] >= 300:
        return "tan"
    if p["long"] >= 195 and p["short"] / p["long"] >= 0.85:
        return "round"
    if 110 <= p["long"] < 215:
        return "softgel"
    return "unknown"


def survey(outdir, tag):
    """Photograph the board from ten stops at Z200 and list every pill with its board position and kind."""
    found = []
    M.moveto(z=TRAVEL_Z, c=0.0)
    for i, (x, y) in enumerate(GRID):
        carry(x, y); time.sleep(0.7)
        for p in M.pill_shapes(M.snap(os.path.join(outdir, "%s_survey_%d.jpg" % (tag, i))), pale=9.0):
            px, py = M.look_xy((x, y), p["u"], p["v"])
            if p["cut"] or not (BOARD[0] < px < BOARD[1] and BOARD[2] < py < BOARD[3]):
                continue
            if LINE_X[0] < px < LINE_X[1] and p["da"] < 20 and p["db"] < 8:
                continue
            p.update(x=px, y=py, kind=name_pill(p), centred=abs(p["u"] - 594) + abs(p["v"] - 290))
            found.append(p)
    pills = []
    for p in sorted(found, key=lambda q: q["centred"]):      # where two pictures show the same pill keep the better view
        if all(math.hypot(p["x"] - q["x"], p["y"] - q["y"]) > 14 for q in pills):
            pills.append(p)
    for p in pills:
        p["r"] = math.hypot(p["x"], p["y"])
        p["near"] = min([math.hypot(p["x"] - q["x"], p["y"] - q["y"]) for q in pills if q is not p] or [999.0])
    return pills


def batch(name, outdir, limit):
    t0 = time.time()
    clock0 = datetime.datetime.now(CET).strftime("%H:%M:%S")
    rows, first, survey_s, rounds = [], None, 0.0, 0
    for rnd in range(3):
        ts = time.time()
        pills = survey(outdir, "%s_r%d" % (name, rnd)); survey_s += time.time() - ts; rounds += 1
        if first is None:
            first = pills
        print("survey %d: %d pills: %s" % (rnd, len(pills), ", ".join("%s X%.0f Y%.0f" % (p["kind"], p["x"], p["y"]) for p in pills)), flush=True)
        todo = [p for p in pills if p["kind"] in TRAY["compartments"] and REACH[0] <= p["r"] <= REACH[1] and p["near"] > 17]
        todo.sort(key=lambda p: -p["near"])
        if not todo:
            break
        got = 0
        for p in todo:
            if limit and len(rows) >= limit:
                break
            print("--- %s at X%.0f Y%.0f" % (p["kind"], p["x"], p["y"]), flush=True)
            row = one(None, p["kind"], name, outdir, known=p)
            rows.append(row); got += row["delivered"]
        if (limit and len(rows) >= limit) or not got:
            break
    left = survey(outdir, name + "_end") if rows else first
    kinds = ("tan", "red", "round", "softgel", "unknown")
    summary = {"batch": name, "clock_start": clock0, "clock_end": datetime.datetime.now(CET).strftime("%H:%M:%S"),
               "total_s": round(time.time() - t0, 1), "survey_s": round(survey_s, 1), "survey_rounds": rounds,
               "attempts": len(rows), "held": sum(r["held"] for r in rows), "delivered": sum(r["delivered"] for r in rows)}
    for k in kinds:
        summary["seen_" + k] = sum(p["kind"] == k for p in first)
        summary["delivered_" + k] = sum(r["delivered"] and r["kind"] == k for r in rows)
        summary["left_" + k] = sum(p["kind"] == k for p in left)
    summary["left_out_of_reach"] = sum(not (REACH[0] <= p["r"] <= REACH[1]) for p in left)
    summary["left_crowded"] = sum(REACH[0] <= p["r"] <= REACH[1] and p["near"] <= 17 for p in left)
    f = os.path.join(HERE, "runs", "batches.csv"); new = not os.path.exists(f)
    with open(f, "a", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(summary))
        if new:
            w.writeheader()
        w.writerow(summary)
    json.dump({"summary": summary, "first_survey": first, "left": left}, open(os.path.join(outdir, name + "_batch.json"), "w"), indent=1)
    # pictures of the tray for the count
    for x in (160.0, 250.0):
        carry(x, 98.0); M.moveto(c=-90.0); time.sleep(0.8); M.snap(os.path.join(outdir, "%s_tray_X%.0f.jpg" % (name, x)))
    M.moveto(c=0.0)
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["one", "batch", "look"])
    ap.add_argument("look_x", type=float, nargs="?"); ap.add_argument("look_y", type=float, nargs="?"); ap.add_argument("kind", nargs="?")
    ap.add_argument("--batch", default="test")
    ap.add_argument("--count", type=int, default=0, help="stop after this many attempts")
    a = ap.parse_args()
    s = M.status()["arm"]
    if s["state"] != "Idle":
        sys.exit("arm is not Idle: %s" % s)
    out = os.path.join(HERE, "runs", datetime.datetime.now(CET).strftime("%Y-%m-%d"), "sort")
    M.enable(True)
    try:
        os.makedirs(out, exist_ok=True)
        if a.cmd == "one":
            print(one((a.look_x, a.look_y), a.kind, a.batch, out))
        elif a.cmd == "look":
            for p in survey(out, a.batch + "_look"):
                print("%-8s X%6.1f Y%7.1f  from base %4.0f  nearest other %4.0f mm  long %3.0f short %3.0f redness %5.1f yellow %5.1f  %s" % (
                    p["kind"], p["x"], p["y"], p["r"], p["near"], p["long"], p["short"], p["da"], p["db"],
                    "" if REACH[0] <= p["r"] <= REACH[1] else "OUT OF REACH"))
        else:
            batch(a.batch, out, a.count)
    finally:
        try:
            M.moveto(z=TRAVEL_Z, c=0.0); carry(M.HOME[0], M.HOME[1])
        finally:
            M.enable(False); print("movement locked")
