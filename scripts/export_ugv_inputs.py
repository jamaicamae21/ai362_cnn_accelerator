
import argparse
import sys
from pathlib import Path

import numpy as np
from torch.utils.data import DataLoader

# Allow the script to import modules from the project root.
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.data.ugv_dataset import UGVDataset


def main():
    parser = argparse.ArgumentParser(
        description="Export UGV-CNN images and labels for FPGA evaluation."
    )
    parser.add_argument(
        "--split",
        choices=["valid", "test"],
        default="valid",
        help="Dataset split to export (default: valid).",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Output NPZ file path.",
    )
    args = parser.parse_args()

    manifest_path = (
        ROOT / "results/dataset_analysis/ugv_grouped_split_manifest.csv"
    )

    # Keep validation and test exports in separate directories.
    if args.output is None:
        output_path = (
            ROOT / "results/fpga_export"
            / ("ugv_cnn" if args.split == "valid" else "ugv_cnn_test")
            / "inputs.npz"
        )
    else:
        output_path = args.output
        if not output_path.is_absolute():
            output_path = ROOT / output_path

    # Prevent a test export from overwriting the validation inputs.
    validation_path = (
        ROOT / "results/fpga_export/ugv_cnn/inputs.npz"
    )
    if (
        args.split == "test"
        and output_path.resolve() == validation_path.resolve()
    ):
        parser.error(
            "Test inputs cannot overwrite the validation inputs.npz."
        )

    dataset = UGVDataset(
        manifest_path=manifest_path,
        split=args.split,
        image_size=64,
    )

    loader = DataLoader(
        dataset,
        batch_size=32,
        shuffle=False,
        num_workers=0,
    )

    images = []
    labels = []

    for batch_images, batch_labels in loader:
        images.append(batch_images.numpy())
        labels.append(batch_labels.numpy())

    x = np.concatenate(images, axis=0).astype(np.float64)
    y = np.concatenate(labels, axis=0).astype(np.int64)

    # Validate the input format expected by the AI362 host.
    assert x.ndim == 4
    assert x.shape[1:] == (3, 64, 64)
    assert y.shape == (x.shape[0],)
    assert np.all(np.isfinite(x))
    assert x.min() >= 0.0
    assert x.max() <= 1.0
    assert np.all(np.isin(y, [0, 1]))

    output_path.parent.mkdir(parents=True, exist_ok=True)

    np.savez(output_path, x=x, y=y)

    print("Dataset split:", args.split)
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
