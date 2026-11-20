from pathlib import Path
import json

from ultralytics import YOLO

ROOT = Path(__file__).resolve().parents[1]

MODEL_PATH = ROOT / "src" / "models" / "best.pt"
DATASET_PATH = ROOT / "configs" / "ugv_test.yaml"
OUTPUT_DIR = ROOT / "results" / "fp32_test_evaluation"

model = YOLO(str(MODEL_PATH))

metrics = model.val(
    data=str(DATASET_PATH),
    split="test",
    imgsz=640,
    batch=1,
    device="cpu",
    project=str(OUTPUT_DIR.parent),
    name=OUTPUT_DIR.name,
    exist_ok=True,
    plots=True,
)

results = {
    "box_precision": float(metrics.box.mp),
    "box_recall": float(metrics.box.mr),
    "box_map50": float(metrics.box.map50),
    "box_map50_95": float(metrics.box.map),
    "mask_precision": float(metrics.seg.mp),
    "mask_recall": float(metrics.seg.mr),
    "mask_map50": float(metrics.seg.map50),
    "mask_map50_95": float(metrics.seg.map),
    "speed_ms": {
        key: float(value)
        for key, value in metrics.speed.items()
    },
}

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

with open(OUTPUT_DIR / "metrics.json", "w") as f:
    json.dump(results, f, indent=4)

print("FP32 evaluation metrics:")
print(json.dumps(results, indent=4))