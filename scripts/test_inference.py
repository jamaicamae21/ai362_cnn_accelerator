from pathlib import Path
from ultralytics import YOLO

ROOT = Path(__file__).resolve().parents[1]

MODEL_PATH = ROOT / "src" / "models" / "best.pt"
IMAGE_DIR = ROOT / "data" / "ugv_test" / "images"
OUTPUT_DIR = ROOT / "results" / "fp32_inference"

model = YOLO(str(MODEL_PATH))

results = model.predict(
    source=str(IMAGE_DIR),
    imgsz=640,
    conf=0.25,
    device="cpu",
    save=True,
    project=str(OUTPUT_DIR.parent),
    name=OUTPUT_DIR.name,
    exist_ok=True,
    verbose=False,
)

print("Images processed:", len(results))
print("Output directory:", OUTPUT_DIR)