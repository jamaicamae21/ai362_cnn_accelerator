from pathlib import Path
from ultralytics import YOLO

ROOT = Path(__file__).resolve().parents[1]
MODEL_PATH = ROOT / "src" / "models" / "best.pt"

model = YOLO(str(MODEL_PATH))

print("Model task:", model.task)
print("Class names:", model.names)
print("Model architecture:")
print(model.model)

model.info(detailed=True)