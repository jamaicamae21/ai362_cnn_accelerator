
from pathlib import Path
import shutil

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]

SOURCE = ROOT / "results/fpga_export/ugv_cnn"
DESTINATION = ROOT / "results/fpga_demo"

SAMPLES = {
    "ugv_present": {
        "image": "data/train/images/grass3_MP4-100_jpg.rf.17d3a128dd2d751dc7f90e944bbe4680.jpg",
        "label": 1,
    },
    "ugv_absent": {
        "image": "data/train/images/grass3_MP4-11_jpg.rf.623cd3ef22f5244889acded790a51991.jpg",
        "label": 0,
    },
    "false_positive": {
        "image": "data/train/images/grass3_MP4-0_jpg.rf.ef126eba032202ac07af39dca8222207.jpg",
        "label": 0,
    },
}

# Load original validation inputs for verification
with np.load(SOURCE / "inputs.npz") as data:
    original_x = data["x"]
    original_y = data["y"]

for name, sample in SAMPLES.items():

    output_dir = DESTINATION / name
    output_dir.mkdir(parents=True, exist_ok=True)

    image_path = ROOT / sample["image"]

    # Apply the same preprocessing
    with Image.open(image_path) as image:
        image = image.convert("RGB")
        image = image.resize(
            (64, 64),
            Image.Resampling.BILINEAR
        )

        x = np.asarray(image, dtype=np.float32) / 255.0

    x = x.transpose(2, 0, 1).copy()[None, ...]

    # Locate the matching exported validation input
    matches = np.flatnonzero(
        np.all(
            np.isclose(
                original_x,
                x,
                rtol=0,
                atol=1e-7
            ),
            axis=(1, 2, 3)
        ) & (original_y == sample["label"])
    )

    if len(matches) == 0:
        raise ValueError(
            f"No matching validation input for {name}"
        )

    index = int(matches[0])

    # Reuse the exact original exported input
    x = original_x[index:index + 1].copy()
    y = original_y[index:index + 1].copy()

    # Save single-image input
    np.savez(
        output_dir / "inputs.npz",
        x=x,
        y=y
    )

    # Copy the frozen network and weights
    shutil.copy2(
        SOURCE / "net.json",
        output_dir / "net.json"
    )

    shutil.copy2(
        SOURCE / "weights.npz",
        output_dir / "weights.npz"
    )

    # Copy original image for visualization
    shutil.copy2(
        image_path,
        output_dir / "original.jpg"
    )

    print("=" * 55)
    print("Demo sample:", name)
    print("Validation index:", index)
    print("Input shape:", x.shape)
    print("Input dtype:", x.dtype)
    print("Ground truth:", y[0])
    print("Saved to:", output_dir)

print("\nAll FPGA demo packages created successfully.")
