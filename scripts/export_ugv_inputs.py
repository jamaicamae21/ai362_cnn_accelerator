
from pathlib import Path

import numpy as np
from torch.utils.data import DataLoader

from src.data.ugv_dataset import UGVDataset


def main():
    manifest_path = Path(
        "results/dataset_analysis/ugv_grouped_split_manifest.csv"
    )

    output_dir = Path("results/fpga_export/ugv_cnn")
    output_dir.mkdir(parents=True, exist_ok=True)

    # Load the validation split using the same preprocessing
    # used during FP32 training
    dataset = UGVDataset(
        manifest_path=manifest_path,
        split="valid",
        image_size=64
    )

    loader = DataLoader(
        dataset,
        batch_size=32,
        shuffle=False,
        num_workers=0
    )

    images = []
    labels = []

    for batch_images, batch_labels in loader:
        images.append(batch_images.numpy())
        labels.append(batch_labels.numpy())

    # Concatenate all validation batches
    x = np.concatenate(images, axis=0).astype(np.float64)
    y = np.concatenate(labels, axis=0).astype(np.int64)

    # Check the expected input format
    assert x.ndim == 4
    assert x.shape[1:] == (3, 64, 64)
    assert y.shape == (x.shape[0],)

    assert np.all(np.isfinite(x))
    assert x.min() >= 0.0
    assert x.max() <= 1.0

    assert np.all(np.isin(y, [0, 1]))

    output_path = output_dir / "inputs.npz"

    np.savez(
        output_path,
        x=x,
        y=y
    )

    print("Saved:", output_path)
    print("Input shape:", x.shape)
    print("Input dtype:", x.dtype)
    print("Label shape:", y.shape)
    print("Label dtype:", y.dtype)
    print("Input range:", float(x.min()), "to", float(x.max()))
    print("UGV Absent:", int(np.sum(y == 0)))
    print("UGV Present:", int(np.sum(y == 1)))


if __name__ == "__main__":
    main()
