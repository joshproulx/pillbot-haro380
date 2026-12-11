"""Rebuild the 128x128 training crops from the saved survey pictures and ml/labels.json.
Run from the repo root:  python3 ml/make_crops.py   -> writes ml/dataset/{train,val,test}/<class>/<id>.jpg
Labels were assigned by hand from contact sheets of these crops (16 'unclear' crops are left out)."""
import json, os, sys, cv2
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pill_cnn import crop
HERE = os.path.dirname(os.path.abspath(__file__))
L = json.load(open(os.path.join(HERE, "labels.json")))
cache = {}
n = 0
for m in L:
    if m["label"] == "unclear":
        continue
    if m["file"] not in cache:
        cache = {m["file"]: cv2.imread(m["file"])}
    img = cache[m["file"]]
    if img is None:
        print("missing", m["file"]); continue
    d = os.path.join(HERE, "dataset", m["split"], m["label"]); os.makedirs(d, exist_ok=True)
    cv2.imwrite(os.path.join(d, f"{m['id']:04d}.jpg"), crop(img, m)); n += 1
print(n, "crops written")
