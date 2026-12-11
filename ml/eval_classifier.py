"""Compare the hand-written rules (benchmac.kind_of, 'unknown' counted as not-a-pill) with the CNN on the test split
(thinned-board batches b3-b7, never used in training). Run from the repo root. Writes ml/results/classifier_results.json."""
import json, os, sys, time, glob
import numpy as np
from sklearn.metrics import confusion_matrix, classification_report, accuracy_score
from ultralytics import YOLO
HERE = os.path.dirname(os.path.abspath(__file__))
L = [m for m in json.load(open(os.path.join(HERE, "labels.json"))) if m.get("split") == "test" and m["label"] != "unclear"]
C = ["red", "tan", "round", "softgel", "bg"]
y = [m["label"] for m in L]
rules = [m["kind_rule"] if m["kind_rule"] != "unknown" else "bg" for m in L]
net = YOLO(os.path.join(HERE, "weights", "pill_cls_yolov8n.pt"))
t = time.time()
res = net([os.path.join(HERE, "dataset", "test", m["label"], f"{m['id']:04d}.jpg") for m in L], imgsz=128, verbose=False)
ms = (time.time() - t) / len(L) * 1000
cnn = [r.names[int(r.probs.top1)] for r in res]
out = {"n": len(L), "ms_per_crop": ms, "classes": C}
for name, p in (("rules", rules), ("cnn", cnn)):
    out[name] = dict(acc=accuracy_score(y, p), cm=confusion_matrix(y, p, labels=C).tolist(),
                     rep=classification_report(y, p, labels=C, output_dict=True, zero_division=0))
    print(name, round(out[name]["acc"], 4)); print(classification_report(y, p, labels=C, digits=3, zero_division=0))
json.dump(out, open(os.path.join(HERE, "results", "classifier_results.json"), "w"), indent=1)
