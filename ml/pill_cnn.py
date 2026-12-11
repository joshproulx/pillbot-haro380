"""Name pills with the fine-tuned YOLOv8n classifier.

Drop-in second stage for benchmac.find_pills(): the classical detector proposes blobs,
this names each one red / tan / round / softgel / bg (not a pill).

    import cv2, benchmac as bm
    from ml.pill_cnn import PillNamer
    namer = PillNamer()                      # loads ml/weights/pill_cls_yolov8n.pt once
    img = cv2.imread("survey.jpg")           # BGR wrist picture taken at Z200
    pills = bm.find_pills(img)
    namer.name(img, pills)                   # adds p["kind_cnn"] and p["cnn_conf"] to each pill

Trained only on wrist pictures at Z200 (1280x720). Needs: pip install ultralytics
"""
import math, os
import cv2

HERE = os.path.dirname(os.path.abspath(__file__))
WEIGHTS = os.path.join(HERE, "weights", "pill_cls_yolov8n.pt")
CLASSES = ("red", "tan", "round", "softgel", "bg")


def crop(img, p, size=128):
    """The square crop the classifier was trained on: centred on the blob, 1.25x its rotated box, reflected at edges."""
    a = math.radians(p["angle"])
    L, S = p["long"] / 2, p["short"] / 2
    dx, dy = -math.sin(a), -math.cos(a)
    hw = abs(dx) * L + abs(dy) * S
    hh = abs(dy) * L + abs(dx) * S
    s = int(max(hw, hh) * 1.25) + 6
    cx, cy = int(p["u"]), int(p["v"])
    pad = cv2.copyMakeBorder(img, 400, 400, 400, 400, cv2.BORDER_REFLECT)
    c = pad[cy - s + 400:cy + s + 400, cx - s + 400:cx + s + 400]
    return cv2.resize(c, (size, size), interpolation=cv2.INTER_AREA)


class PillNamer:
    def __init__(self, weights=WEIGHTS):
        from ultralytics import YOLO
        self.net = YOLO(weights)

    def name(self, img, pills, skip_cut=True):
        todo = [p for p in pills if not (skip_cut and p.get("cut"))]
        if not todo:
            return pills
        res = self.net([crop(img, p) for p in todo], imgsz=128, verbose=False)
        for p, r in zip(todo, res):
            p["kind_cnn"] = r.names[int(r.probs.top1)]
            p["cnn_conf"] = round(float(r.probs.top1conf), 3)
        return pills
