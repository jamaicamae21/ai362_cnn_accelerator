
from pathlib import Path
import csv

import matplotlib.pyplot as plt
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
OUTPUT_DIR = ROOT / "results" / "dataset_analysis"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp"}

negative_images = []

for split in ["train", "valid", "test"]:
    image_dir = DATA_DIR / split / "images"
    label_dir = DATA_DIR / split / "labels"

    for image_path in sorted(image_dir.iterdir()):
        if image_path.suffix.lower() not in IMAGE_EXTENSIONS:
            continue

        label_path = label_dir / f"{image_path.stem}.txt"

        if label_path.exists() and not label_path.read_text(
            encoding="utf-8"
        ).strip():
            negative_images.append((split, image_path))

print(f"Negative candidates found: {len(negative_images)}")

if not negative_images:
    raise ValueError("No negative candidates found.")

# Export the complete candidate manifest.
manifest_path = OUTPUT_DIR / "ugv_negative_candidate_manifest.csv"

with manifest_path.open("w", newline="", encoding="utf-8") as file:
    writer = csv.writer(file)
    writer.writerow(["sample_id", "split", "image_path", "filename"])

    for index, (split, image_path) in enumerate(
        negative_images, start=1
    ):
        writer.writerow([
            f"N{index:04d}",
            split,
            str(image_path.relative_to(ROOT)),
            image_path.name,
        ])

print(f"Saved manifest: {manifest_path}")

# Preserve the original 24-image visualization.
sample_count = min(24, len(negative_images))

indices = [
    int(i * len(negative_images) / sample_count)
    for i in range(sample_count)
]

samples = [negative_images[i] for i in indices]

fig, axes = plt.subplots(4, 6, figsize=(18, 12))

for ax in axes.flat:
    ax.axis("off")

for ax, (split, image_path) in zip(axes.flat, samples):
    with Image.open(image_path) as image:
        ax.imshow(image.convert("RGB"))

    ax.set_title(f"{split}: {image_path.stem[:18]}", fontsize=8)

fig.suptitle(
    "UGV Dataset: Empty-Annotation Image Samples",
    fontsize=15,
)

plt.tight_layout()

output_path = OUTPUT_DIR / "ugv_negative_samples.png"
plt.savefig(output_path, dpi=200, bbox_inches="tight")
plt.show()
plt.close(fig)

print(f"Saved visualization: {output_path}")
