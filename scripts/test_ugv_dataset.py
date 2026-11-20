
from pathlib import Path
import sys

import torch
from torch.utils.data import DataLoader

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.data.ugv_dataset import UGVDataset

manifest = (
    ROOT / "results" / "dataset_analysis"
    / "ugv_grouped_split_manifest.csv"
)

for split in ["train", "valid", "test"]:
    dataset = UGVDataset(manifest, split)

    loader = DataLoader(
        dataset,
        batch_size=16,
        shuffle=(split == "train"),
        num_workers=0,
    )

    images, labels = next(iter(loader))

    print(f"{split}:")
    print(f"  Dataset size: {len(dataset)}")
    print(f"  Batch shape: {tuple(images.shape)}")
    print(f"  Labels shape: {tuple(labels.shape)}")
    print(
        f"  Pixel range: "
        f"{images.min().item():.4f} to "
        f"{images.max().item():.4f}"
    )
    print(
        f"  Batch labels: "
        f"{torch.bincount(labels, minlength=2).tolist()}"
    )
