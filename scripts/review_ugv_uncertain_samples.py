
from pathlib import Path
import csv

import matplotlib.pyplot as plt
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = ROOT / "results" / "dataset_analysis"

MANIFEST_PATH = OUTPUT_DIR / "ugv_negative_candidate_manifest.csv"
REVIEW_PATH = OUTPUT_DIR / "ugv_uncertain_labels.csv"

UNCERTAIN_IDS = [
    "N0001", "N0061", "N0062", "N0144",
    "N0159", "N0160", "N0162", "N0163",
    "N0177", "N0178", "N0193", "N0209",
    "N0230", "N0243", "N0281", "N0301",
]

with MANIFEST_PATH.open(newline="", encoding="utf-8") as file:
    manifest = {
        row["sample_id"]: row
        for row in csv.DictReader(file)
    }

reviews = {}

if REVIEW_PATH.exists():
    with REVIEW_PATH.open(newline="", encoding="utf-8") as file:
        reviews = {
            row["sample_id"]: row
            for row in csv.DictReader(file)
        }

for sample_id in UNCERTAIN_IDS:
    if sample_id not in manifest:
        print(f"Missing from manifest: {sample_id}")
        continue

    row = manifest[sample_id]
    image_path = ROOT / row["image_path"]

    if not image_path.exists():
        print(f"Image not found: {image_path}")
        continue

    with Image.open(image_path) as image:
        fig, ax = plt.subplots(figsize=(11, 8))
        ax.imshow(image.convert("RGB"))

    ax.set_title(
        f"{sample_id} | {row['split']} | {row['filename']}"
    )
    ax.axis("off")
    plt.show(block=True)
    plt.close(fig)

    print(f"\n{sample_id}: {row['filename']}")
    print("0 = UGV absent")
    print("1 = UGV present")
    print("u = uncertain")
    print("q = save and quit")

    while True:
        label = input("Your decision: ").strip().lower()

        if label in {"0", "1", "u", "q"}:
            break

        print("Please enter 0, 1, u, or q.")

    if label == "q":
        break

    reviews[sample_id] = {
        "sample_id": sample_id,
        "split": row["split"],
        "image_path": row["image_path"],
        "filename": row["filename"],
        "label": label,
    }

    with REVIEW_PATH.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(
            file,
            fieldnames=[
                "sample_id",
                "split",
                "image_path",
                "filename",
                "label",
            ],
        )
        writer.writeheader()
        writer.writerows(reviews.values())

    print(f"Saved: {sample_id} = {label}")

print(f"Review file: {REVIEW_PATH}")
