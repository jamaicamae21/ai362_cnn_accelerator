
from pathlib import Path
import sys

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import torch

from sklearn.metrics import (
    balanced_accuracy_score,
    f1_score,
    confusion_matrix,
)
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

labels_all = []
probabilities_all = []

with torch.no_grad():
    for images, labels in loader:
        logits = model(images)
        probabilities = torch.softmax(logits, dim=1)[:, 1]

        labels_all.extend(labels.numpy())
        probabilities_all.extend(probabilities.numpy())

labels_all = np.asarray(labels_all)
probabilities_all = np.asarray(probabilities_all)

print("Probability statistics by true class:")

for label, name in [(0, "UGV absent"), (1, "UGV present")]:
    values = probabilities_all[labels_all == label]

    print(
        f"{name}: "
        f"min={values.min():.4f}, "
        f"median={np.median(values):.4f}, "
        f"mean={values.mean():.4f}, "
        f"max={values.max():.4f}"
    )

thresholds = np.arange(0.30, 0.951, 0.01)

records = []

for threshold in thresholds:
    predictions = (
        probabilities_all >= threshold
    ).astype(int)

    records.append({
        "threshold": threshold,
        "balanced_accuracy": balanced_accuracy_score(
            labels_all, predictions
        ),
        "macro_f1": f1_score(
            labels_all,
            predictions,
            average="macro",
            zero_division=0,
        ),
    })

results = pd.DataFrame(records)

best_row = results.loc[
    results["balanced_accuracy"].idxmax()
]

best_threshold = float(best_row["threshold"])

print("\nBest validation threshold:")
print(best_row.to_string())

predictions = (
    probabilities_all >= best_threshold
).astype(int)

print("\nConfusion matrix at selected threshold:")
print(
    confusion_matrix(
        labels_all,
        predictions,
        labels=[0, 1],
    )
)

results.to_csv(
    OUTPUT_DIR / "ugv_fpga_threshold_analysis.csv",
    index=False,
)

fig, ax = plt.subplots(figsize=(8, 5))

for label, name in [(0, "UGV absent"), (1, "UGV present")]:
    ax.hist(
        probabilities_all[labels_all == label],
        bins=20,
        alpha=0.6,
        density=True,
        label=name,
    )

ax.axvline(
    best_threshold,
    linestyle="--",
    label=f"Selected threshold: {best_threshold:.2f}",
)

ax.set_xlabel("Predicted probability of UGV present")
ax.set_ylabel("Density")
ax.set_title("FPGA-Oriented CNN Validation Probabilities")
ax.legend()

fig.tight_layout()
fig.savefig(
    OUTPUT_DIR / "ugv_fpga_probability_distribution.png",
    dpi=200,
)
plt.close(fig)

fig, ax = plt.subplots(figsize=(8, 5))

ax.plot(
    results["threshold"],
    results["balanced_accuracy"],
    label="Balanced accuracy",
)

ax.plot(
    results["threshold"],
    results["macro_f1"],
    label="Macro F1",
)

ax.axvline(
    best_threshold,
    linestyle="--",
    label=f"Selected threshold: {best_threshold:.2f}",
)

ax.set_xlabel("Decision threshold")
ax.set_ylabel("Score")
ax.set_title("FPGA-Oriented CNN Threshold Sensitivity")
ax.legend()
ax.grid(alpha=0.3)

fig.tight_layout()
fig.savefig(
    OUTPUT_DIR / "ugv_fpga_threshold_curve.png",
    dpi=200,
)
plt.close(fig)

print(f"\nSaved analysis to: {OUTPUT_DIR}")
