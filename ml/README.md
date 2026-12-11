# ml/: learned pill naming and deblurring

Everything here runs offline on pictures already saved under `runs/`. Nothing in this folder moves the arm.

## Contents

| File | What it is |
|---|---|
| `pill_cnn.py` | Runtime: `PillNamer().name(img, pills)` adds `kind_cnn` and `cnn_conf` to each pill from `benchmac.find_pills` |
| `weights/pill_cls_yolov8n.pt` | Fine-tuned YOLOv8n-cls, 5 classes: red, tan, round, softgel, bg (not a pill) |
| `labels.json` | 1,214 hand-labelled proposals (file, blob geometry, rule name, hand label, split) |
| `make_crops.py` | Rebuilds the 128x128 crops into `ml/dataset/` from `runs/` + `labels.json` |
| `train_classifier.py` | Fine-tunes YOLOv8n-cls from ImageNet weights (30 epochs, 128 px, about 5 minutes on CPU) |
| `eval_classifier.py` | Rules vs CNN on the test split, writes `results/classifier_results.json` |
| `deblur.py` | Small U-Net deblurring autoencoder, trained on synthetic defocus; writes `weights/deblur_ae.pt` |
| `deblur_eval.py` | None / unsharp / Wiener / Richardson-Lucy / autoencoder at blur radii 3-20 px |
| `results/` | Result JSON and figures used in the slides and report |

## Reproduce (from the repo root)

    pip install ultralytics scikit-learn scikit-image
    python3 ml/make_crops.py
    python3 ml/train_classifier.py      # optional: weights are already in ml/weights
    python3 ml/eval_classifier.py
    python3 ml/deblur.py                # optional: about 20 minutes on CPU
    python3 ml/deblur_eval.py

## Data and split

- Proposals: `benchmac.find_pills` on 290 wrist survey pictures (Z200), 9-10 December, excluding blobs cut by the picture edge.
  The sample was stratified by the rule's name (up to 230 per kind, 320 "unknown").
- Labels: assigned by hand from contact sheets; 16 unclear crops are excluded.
- Split by board layout, not by picture: train and val come from the crowded 32-pill board (b2, b2-test*) and 9 December;
  test is the thinned board (b3-b7), never seen in training. Train 614, val 116, test 468.

## Results (test split, 468 crops)

| Namer | Accuracy |
|---|---|
| Hand-written rules (`kind_of`, unknown counted as not a pill) | 92.3% |
| YOLOv8n-cls, fine-tuned | 99.6% (2.6 ms per crop, CPU) |

Deblurring (CNN accuracy on test crops blurred with a disk kernel of radius r): with no processing, accuracy is 99.6% at r=6,
98.9% at r=14 and 82.7% at r=20. The autoencoder gives 99.4%, 98.3% and 97.0%. Unsharp masking and Wiener make it worse.
None of the methods recovers the real close-ups at pick height.

## Limits

- Crops only: pills the classical proposer never finds are not counted.
- One labeller (the author), working from the rule's grouping, so labels may lean toward the rule's names.
- Trained on Z200 wrist pictures only. Do not use it on close-ups or tower pictures without retraining.
