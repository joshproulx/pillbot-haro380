"""Fine-tune YOLOv8n-cls (ImageNet weights) on ml/dataset. Run from the repo root after make_crops.py.
Settings used for the report: 30 epochs, batch 32, 128 px, seed 0, CPU (about 5 minutes)."""
import os, shutil
from ultralytics import YOLO
HERE = os.path.dirname(os.path.abspath(__file__))
m = YOLO("yolov8n-cls.pt")
m.train(data=os.path.join(HERE, "dataset"), imgsz=128, epochs=30, batch=32, seed=0, deterministic=True,
        device="cpu", project=os.path.join(HERE, "train_runs"), name="pill", exist_ok=True)
shutil.copy(os.path.join(HERE, "train_runs", "pill", "weights", "best.pt"), os.path.join(HERE, "weights", "pill_cls_yolov8n.pt"))
