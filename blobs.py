#!/usr/bin/env python3
"""Print dark blobs (chocolates) seen by one camera: area, centre x, centre y.
usage: blobs.py wrist|tower [save.jpg]"""
import sys, urllib.request
import cv2, numpy as np
cam = sys.argv[1]
data = urllib.request.urlopen("http://localhost:8380/snap/%s.jpg" % cam, timeout=5).read()
if len(sys.argv) > 2:
    open(sys.argv[2], "wb").write(data)
img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
# chocolate = clearly darker or clearly more coloured than the white board
mask = ((hsv[:, :, 2] < 120) | (hsv[:, :, 1] > 110)).astype(np.uint8) * 255
mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((9, 9), np.uint8))
mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((25, 25), np.uint8))
n, lab, stats, cen = cv2.connectedComponentsWithStats(mask)
h, w = mask.shape
for i in range(1, n):
    x, y, bw, bh, area = stats[i]
    if area < 3000:
        continue
    edge = x <= 1 or y <= 1 or x + bw >= w - 1 or y + bh >= h - 1
    print("%7d %7.1f %7.1f %s" % (area, cen[i][0], cen[i][1], "edge" if edge else "whole"))
