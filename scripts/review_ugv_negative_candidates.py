
from pathlib import Path
import csv
import math

import matplotlib.pyplot as plt
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
OUTPUT_DIR = ROOT / "results" / "dataset_analysis"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp"}
IMAGES_PER_SHEET = 24
COLUMNS = 4
ROWS = 6

candidates = []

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
            candidates.append({
                "split": split,
                "image_path": str(image_path.relative_to(ROOT)),
                "filename": image_path.name,
                "label": "",
                "review_status": "pending"
            })

# Assign stable IDs to make visual review easier.
for index, candidate in enumerate(candidates, start=1):
    candidate["id"] = f"N{index:04d}"

manifest_path = OUTPUT_DIR / "negative_review_manifest.csv"

with manifest_path.open(
    "w", newline="", encoding="utf-8"
) as file:
    writer = csv.DictWriter(
        file,
        fieldnames=[
            "id",
            "split",
            "image_path",
            "filename",
            "label",
            "review_status"
        ]
    )
    writer.writeheader()
    writer.writerows(candidates)

sheet_count = math.ceil(
    len(candidates) / IMAGES_PER_SHEET
)

for sheet_index in range(sheet_count):
    start = sheet_index * IMAGES_PER_SHEET
    batch = candidates[start:start + IMAGES_PER_SHEET]

    fig, axes = plt.subplots(
        ROWS,
        COLUMNS,
        figsize=(16, 22)
    )

    for ax in axes.flat:
        ax.axis("off")

    for ax, candidate in zip(axes.flat, batch):
        image_path = ROOT / candidate["image_path"]

        with Image.open(image_path) as image:
            ax.imshow(image.convert("RGB"))

        ax.set_title(
            f"{candidate['id']} | {candidate['split']}",
            fontsize=11
        )
        ax.axis("off")

    fig.suptitle(
        f"UGV Negative Candidate Review "
        f"{sheet_index + 1}/{sheet_count}",
        fontsize=16
    )

    plt.tight_layout()

    output_path = OUTPUT_DIR / (
        f"negative_review_{sheet_index + 1:02d}.png"
    )

    fig.savefig(
        output_path,
        dpi=160,
        bbox_inches="tight"
    )
    plt.close(fig)

    print(f"Saved: {output_path.name}")

print(f"Candidates: {len(candidates)}")
print(f"Contact sheets: {sheet_count}")
print(f"Manifest: {manifest_path}")
