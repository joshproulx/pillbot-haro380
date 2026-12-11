import sys, time, json
import sorter as S, vision
x, y = float(sys.argv[1]), float(sys.argv[2])
S.joints(S.CFG["board_ready"]); S.grip("a", 0.1)
S.moveto(x=x, y=y, z=202, c=0); S.moveto(z=125)
def see(tag):
    time.sleep(0.7)
    img, data = S.snap("wrist")
    open("/tmp/bench-d5/wcal_%s.jpg" % tag, "wb").write(data)
    print(tag, vision.wrist_pill(img), flush=True)
see("base")
S.moveto(x=x + 5); see("x+5"); S.moveto(x=x)
S.moveto(y=y + 5); see("y+5"); S.moveto(y=y)
S.moveto(c=30); see("c30"); S.moveto(x=x + 5); see("c30x+5"); S.moveto(x=x, c=0)
S.moveto(z=202)
