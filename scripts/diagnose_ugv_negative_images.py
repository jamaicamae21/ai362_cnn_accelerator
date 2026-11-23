
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]

MANIFEST_PATH = (
    ROOT / "results/dataset_analysis/ugv_grouped_split_manifest.csv"
)

OUTPUT_DIR = ROOT / "results" / "dataset_analysis"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

OUTPUT_PATH = OUTPUT_DIR / "ugv_negative_comparison.png"


def main():
    manifest = pd.read_csv(MANIFEST_PATH)

    # Include representative negatives from each video source.
    negatives = manifest[manifest["label"] == 0].copy()

    groups = list(
        negatives.groupby(
            ["split", "video_source"],
            sort=True,
        )
    )

    images_per_group = 4
    rows = len(groups)

    fig, axes = plt.subplots(
        rows,
        images_per_group,
        figsize=(14, max(3, rows * 2.5)),
        squeeze=False,
    )

    for row, ((split, video), group) in enumerate(groups):
        # Sample deterministically for reproducibility.
        sample = group.sample(
            n=min(images_per_group, len(group)),
            random_state=42,
        )

        for col in range(images_per_group):
            ax = axes[row, col]
            ax.axis("off")

            if col >= len(sample):
                continue

            record = sample.iloc[col]
            image_path = ROOT / record["image_path"]

            if not image_path.is_file():
                raise FileNotFoundError(image_path)

            with Image.open(image_path) as image:
                ax.imshow(image.convert("RGB"))

            ax.set_title(
                f"{split} | {video}",
                fontsize=9,
            )

    fig.suptitle(
        "UGV Absent: Representative Images by Video Source",
        fontsize=14,
    )

    plt.tight_layout()
    plt.savefig(
        OUTPUT_PATH,
        dpi=180,
        bbox_inches="tight",
    )
    plt.close()

    print("Video groups:", rows)
    print("Saved:", OUTPUT_PATH)


if __name__ == "__main__":
    main()
