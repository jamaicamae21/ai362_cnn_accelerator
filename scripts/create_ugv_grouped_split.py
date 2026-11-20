
from pathlib import Path
from itertools import combinations
import re

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
INPUT_PATH = (
    ROOT / "results" / "dataset_analysis"
    / "ugv_classification_manifest.csv"
)
OUTPUT_PATH = (
    ROOT / "results" / "dataset_analysis"
    / "ugv_grouped_split_manifest.csv"
)

df = pd.read_csv(INPUT_PATH)

def get_video_source(filename):
    stem = re.sub(r"\.rf\.[^.]+$", "", Path(filename).stem)
    match = re.match(r"^(.*?)-\d+_jpg$", stem)
    return match.group(1) if match else stem

df["video_source"] = df["image_path"].apply(
    lambda path: get_video_source(Path(path).name)
)

source_stats = (
    df.groupby("video_source")["label"]
    .agg(total="size", positives="sum")
)

source_stats["negatives"] = (
    source_stats["total"] - source_stats["positives"]
)

print("Video source statistics:")
print(source_stats.to_string())

sources = sorted(df["video_source"].unique())

# Search for a held-out validation source and test source.
# The remaining seven sources become the training split.
candidates = []

for valid_source, test_source in combinations(sources, 2):
    for valid_name, test_name in [
        (valid_source, test_source),
        (test_source, valid_source)
    ]:
        valid_stats = source_stats.loc[valid_name]
        test_stats = source_stats.loc[test_name]

        train_stats = source_stats.drop(
            [valid_name, test_name]
        ).sum()

        splits = [train_stats, valid_stats, test_stats]

        # Require both classes in every split.
        if any(
            stats["positives"] == 0
            or stats["negatives"] == 0
            for stats in splits
        ):
            continue

        total = len(df)

        fractions = [
            train_stats["total"] / total,
            valid_stats["total"] / total,
            test_stats["total"] / total
        ]

        # Prefer approximately 80/10/10 splits.
        size_error = sum(
            abs(actual - target)
            for actual, target in zip(
                fractions, [0.8, 0.1, 0.1]
            )
        )

        overall_positive_rate = df["label"].mean()

        balance_error = sum(
            abs(
                stats["positives"] / stats["total"]
                - overall_positive_rate
            )
            for stats in splits
        )

        score = size_error + balance_error

        candidates.append(
            (score, valid_name, test_name)
        )

if not candidates:
    raise ValueError(
        "No suitable source-disjoint split found."
    )

_, valid_source, test_source = min(candidates)

def assign_split(source):
    if source == valid_source:
        return "valid"
    if source == test_source:
        return "test"
    return "train"

df["original_split"] = df["split"]
df["split"] = df["video_source"].apply(assign_split)

# Confirm no video source appears in multiple splits.
assert (
    df.groupby("video_source")["split"].nunique().max()
    == 1
)

df.to_csv(OUTPUT_PATH, index=False)

print("\nSelected validation source:", valid_source)
print("Selected test source:", test_source)

print("\nNew split distribution:")
print(pd.crosstab(df["split"], df["label"]))

print("\nNew split sizes:")
print(df["split"].value_counts())

print(f"\nSaved: {OUTPUT_PATH}")
