
from pathlib import Path
from collections import defaultdict
import hashlib
import re

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = (
    ROOT / "results" / "dataset_analysis"
    / "ugv_classification_manifest.csv"
)
OUTPUT_DIR = ROOT / "results" / "dataset_analysis"

df = pd.read_csv(MANIFEST)

required = {"split", "image_path", "label"}
if not required.issubset(df.columns):
    raise ValueError("Missing required manifest columns.")

def get_video_source(filename):
    # Remove Roboflow's image suffix.
    stem = re.sub(r"\.rf\.[^.]+$", "", Path(filename).stem)

    # Remove the frame number from the original video name.
    match = re.match(r"^(.*?)-\d+_jpg$", stem)

    if match:
        return match.group(1)

    return stem

def image_hash(path):
    # Exact file-content hash.
    digest = hashlib.sha256()

    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(65536), b""):
            digest.update(chunk)

    return digest.hexdigest()

df["video_source"] = df["image_path"].apply(
    lambda p: get_video_source(Path(p).name)
)

df["sha256"] = df["image_path"].apply(
    lambda p: image_hash(ROOT / p)
)

hash_groups = df.groupby("sha256")

duplicate_groups = []

for hash_value, group in hash_groups:
    if group["split"].nunique() > 1:
        duplicate_groups.append(group)

if duplicate_groups:
    duplicates = pd.concat(
        duplicate_groups,
        ignore_index=True
    )
else:
    duplicates = df.iloc[0:0].copy()

source_splits = (
    df.groupby("video_source")["split"]
    .agg(lambda values: ",".join(sorted(set(values))))
    .reset_index()
)

overlapping_sources = source_splits[
    source_splits["split"].str.contains(",")
]

duplicates.to_csv(
    OUTPUT_DIR / "cross_split_exact_duplicates.csv",
    index=False
)

overlapping_sources.to_csv(
    OUTPUT_DIR / "cross_split_video_sources.csv",
    index=False
)

print(f"Total images: {len(df)}")
print(f"Unique video sources: {df['video_source'].nunique()}")
print(f"Cross-split exact duplicate images: {len(duplicates)}")
print(
    "Video sources appearing in multiple splits: "
    f"{len(overlapping_sources)}"
)

print("\nVideo source distribution:")
print(
    pd.crosstab(
        df["video_source"],
        df["split"]
    ).to_string()
)

print("\nOverlapping video sources:")
print(overlapping_sources.to_string(index=False))

print("\nReports saved to:")
print("  cross_split_exact_duplicates.csv")
print("  cross_split_video_sources.csv")
