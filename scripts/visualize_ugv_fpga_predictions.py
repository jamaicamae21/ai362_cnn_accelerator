
from pathlib import Path
import sys

import matplotlib.pyplot as plt
import numpy as np
import torch

from torch.utils.data import DataLoader

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.data.ugv_dataset import UGVDataset
from src.models.ugv_cnn_fpga import UGVCNNFPGA

MANIFEST = (
    ROOT / "results" / "dataset_analysis"
    / "ugv_grouped_split_manifest.csv"
)

MODEL_PATH = ROOT / "models" / "ugv_cnn_fpga_fp32.pth"

OUTPUT_DIR = ROOT / "results" / "evaluation"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

dataset = UGVDataset(
    MANIFEST,
    split="valid",
    image_size=32,
)

loader = DataLoader(
    dataset,
    batch_size=32,
    shuffle=False,
    num_workers=0,
)

model = UGVCNNFPGA()
model.load_state_dict(
    torch.load(
        MODEL_PATH,
        map_location="cpu",
        weights_only=True,
    )
)
model.eval()

images_all = []
labels_all = []
probabilities_all = []

with torch.no_grad():
    for images, labels in loader:
        logits = model(images)
        probabilities = torch.softmax(logits, dim=1)[:, 1]

        images_all.append(images.cpu())
        labels_all.extend(labels.numpy())
        probabilities_all.extend(probabilities.numpy())

images_all = torch.cat(images_all)
labels_all = np.asarray(labels_all)
probabilities_all = np.asarray(probabilities_all)

rng = np.random.default_rng(42)

for label, class_name in [
    (0, "ugv_absent"),
    (1, "ugv_present"),
]:
    indices = np.where(labels_all == label)[0]

    selected = rng.choice(
        indices,
        size=min(16, len(indices)),
        replace=False,
    )

    fig, axes = plt.subplots(
        4, 4,
        figsize=(12, 12),
    )

    for ax in axes.flat:
        ax.axis("off")

    for ax, idx in zip(axes.flat, selected):
        image = images_all[idx].permute(1, 2, 0).numpy()

        ax.imshow(
            np.clip(image, 0, 1),
            interpolation="nearest",
        )

        ax.set_title(
            f"True: {class_name}\n"
            f"P(present): {probabilities_all[idx]:.3f}",
            fontsize=9,
        )

        ax.axis("off")

    fig.suptitle(
        f"Validation samples: {class_name}",
        fontsize=14,
    )

    fig.tight_layout()

    output_path = (
        OUTPUT_DIR
        / f"ugv_fpga_validation_{class_name}.png"
    )

    fig.savefig(output_path, dpi=200)
    plt.close(fig)

    print(f"Saved: {output_path}")
