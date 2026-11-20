
from pathlib import Path
from collections import Counter
import csv

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
OUTPUT_DIR = ROOT / "results" / "dataset_analysis"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

VISUAL_PATH = OUTPUT_DIR / "ugv_negative_candidate_visual_review.csv"
MANUAL_PATH = OUTPUT_DIR / "ugv_uncertain_labels.csv"
OUTPUT_PATH = OUTPUT_DIR / "ugv_classification_manifest.csv"

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp"}
SPLITS = ["train", "valid", "test"]

visual = pd.read_csv(VISUAL_PATH, dtype=str).fillna("")
manual = pd.read_csv(MANUAL_PATH, dtype=str).fillna("")

assert len(visual) == 303
assert len(manual) == 16

if visual["candidate_id"].duplicated().any():
    raise ValueError("Duplicate IDs in visual review.")

if manual["sample_id"].duplicated().any():
    raise ValueError("Duplicate IDs in manual review.")

visual_map = visual.set_index("candidate_id").to_dict("index")
manual_map = manual.set_index("sample_id").to_dict("index")

candidates = []
all_images = []

for split in SPLITS:
    image_dir = DATA_DIR / split / "images"
    label_dir = DATA_DIR / split / "labels"

    for image_path in sorted(image_dir.iterdir()):
        if image_path.suffix.lower() not in IMAGE_EXTENSIONS:
            continue

        label_path = label_dir / f"{image_path.stem}.txt"

        if not label_path.exists():
            raise FileNotFoundError(label_path)

        has_annotation = bool(
            label_path.read_text(encoding="utf-8").strip()
        )

        all_images.append((split, image_path, has_annotation))

        if not has_annotation:
            candidates.append((split, image_path))

if len(candidates) != 303:
    raise ValueError(
        f"Expected 303 empty annotations, found {len(candidates)}"
    )

candidate_map = {
    f"N{i:04d}": (split, path)
    for i, (split, path) in enumerate(candidates, start=1)
}

if set(candidate_map) != set(visual_map):
    raise ValueError("Visual-review IDs do not match dataset IDs.")

if not set(manual_map).issubset(candidate_map):
    raise ValueError("Unknown IDs in manual review.")

for sample_id, row in visual_map.items():
    split, _ = candidate_map[sample_id]

    if row["split"] != split:
        raise ValueError(f"Split mismatch: {sample_id}")

for sample_id, row in manual_map.items():
    split, path = candidate_map[sample_id]

    if row["split"] != split:
        raise ValueError(f"Manual split mismatch: {sample_id}")

    if Path(row["image_path"]).name != path.name:
        raise ValueError(f"Filename mismatch: {sample_id}")

    if row["label"] not in {"0", "1"}:
        raise ValueError(f"Unresolved manual label: {sample_id}")

path_to_id = {
    path: sample_id
    for sample_id, (_, path) in candidate_map.items()
}

records = []

for split, image_path, has_annotation in all_images:
    sample_id = path_to_id.get(image_path, "")

    if has_annotation:
        label = 1
        source = "original_annotation"
        status = "annotated_positive"

    elif sample_id in manual_map:
        label = int(manual_map[sample_id]["label"])
        source = "manual_review"
        status = "manually_verified"

    else:
        row = visual_map[sample_id]
        value = row["provisional_label"]

        if value not in {"0", "1"}:
            raise ValueError(
                f"Unresolved visual label: {sample_id}"
            )

        label = int(value)
        source = "contact_sheet_review"
        status = row["review_status"]

    records.append({
        "split": split,
        "image_path": image_path.relative_to(ROOT).as_posix(),
        "label": label,
        "label_source": source,
        "review_status": status,
        "candidate_id": sample_id,
    })

df = pd.DataFrame(records)

if len(df) != 2322:
    raise ValueError(f"Unexpected image count: {len(df)}")

if df["image_path"].duplicated().any():
    raise ValueError("Duplicate image paths found.")

if df["label"].isna().any():
    raise ValueError("Unresolved labels remain.")

df.to_csv(OUTPUT_PATH, index=False)

print(f"Saved: {OUTPUT_PATH}")
print(f"Total images: {len(df)}")

print("\nClass distribution by split:")
print(pd.crosstab(df["split"], df["label"]))

print("\nLabel source distribution:")
print(df["label_source"].value_counts())

print("\nReview status distribution:")
print(df["review_status"].value_counts())
