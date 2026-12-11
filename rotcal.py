import sys, time
import sorter as S, vision
x, y = float(sys.argv[1]), float(sys.argv[2])
S.joints(S.CFG["board_ready"]); S.grip("a", 0.1)
S.moveto(x=x, y=y, z=202, c=0); S.moveto(z=125)
def see(tag):
    time.sleep(0.7)
    img, data = S.snap("wrist")
    open("/tmp/bench-d5/rc_%s.jpg" % tag, "wb").write(data)
    f = vision.wrist_pill(img, (640, 245))
    print(tag, f and [round(v) for v in f], flush=True)
see("c0")
S.moveto(x=x + 6); see("x+6"); S.moveto(x=x)
S.moveto(y=y + 6); see("y+6"); S.moveto(y=y)
for c in (-60, -30, 30, 60):
    S.moveto(c=c); see("c%d" % c)
S.moveto(c=0); see("c0again")
S.moveto(z=202)
