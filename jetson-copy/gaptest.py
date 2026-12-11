import sys, cv2, vision
for f in sys.argv[1:]:
    g, runs = vision.grip_gap(cv2.imread(f))
    print(f.split("/")[-1], "gap", g, runs)
