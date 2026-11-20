
from pathlib import Path
import json

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
IMAGE_DIR = ROOT / "data" / "train" / "images"
OUTPUT_DIR = ROOT / "results" / "fpga_reference"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

IMAGE_SIZE = 640
MAX_IMAGES = 100

image_paths = sorted(
    p for p in IMAGE_DIR.iterdir()
    if p.suffix.lower() in {".jpg", ".jpeg", ".png"}
)[:MAX_IMAGES]

if not image_paths:
    raise RuntimeError(f"No calibration images found in {IMAGE_DIR}")

min_value = float("inf")
max_value = float("-inf")

for path in image_paths:
    with Image.open(path) as image:
        image = image.convert("RGB")
        image = image.resize((IMAGE_SIZE, IMAGE_SIZE))
        x = np.asarray(image, dtype=np.float32) / 255.0

    min_value = min(min_value, float(x.min()))
    max_value = max(max_value, float(x.max()))

# Symmetric signed INT8 quantization.
input_scale = max(abs(min_value), abs(max_value)) / 127.0
input_scale = max(input_scale, 1e-12)

calibration = {
    "layer": "model.0.conv",
    "num_images": len(image_paths),
    "image_size": IMAGE_SIZE,
    "input_min": min_value,
    "input_max": max_value,
    "input_scale": input_scale,
    "input_zero_point": 0,
    "quantization": "symmetric_int8",
}

output_path = OUTPUT_DIR / "conv0_calibration.json"

with open(output_path, "w", encoding="utf-8") as f:
    json.dump(calibration, f, indent=2)

print(f"Calibration images: {len(image_paths)}")
print(f"Input minimum: {min_value:.8f}")
print(f"Input maximum: {max_value:.8f}")
print(f"Input scale: {input_scale:.10f}")
print(f"Saved: {output_path}")
