
from pathlib import Path
import sys

import matplotlib.pyplot as plt
import pandas as pd
import torch

from sklearn.metrics import (
    balanced_accuracy_score,
    classification_report,
    ConfusionMatrixDisplay,
    confusion_matrix,
    f1_score,
    accuracy_score,
    average_precision_score,
)

from torch.utils.data import DataLoader

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.data.ugv_dataset import UGVDataset
from src.models.ugv_cnn import UGVCNN


MANIFEST = (
    ROOT / "results" / "dataset_analysis"
    / "ugv_grouped_split_manifest.csv"
)

MODEL_PATH = ROOT / "models" / "ugv_cnn_fp32.pth"
HISTORY_PATH = ROOT / "results" / "training" / "ugv_fp32_history.csv"

OUTPUT_DIR = ROOT / "results" / "evaluation"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

device = torch.device("cpu")

dataset = UGVDataset(MANIFEST, split="valid")

loader = DataLoader(
    dataset,
    batch_size=32,
    shuffle=False,
    num_workers=0,
)

model = UGVCNN().to(device)

model.load_state_dict(
    torch.load(
        MODEL_PATH,
        map_location=device,
        weights_only=True,
    )
)

model.eval()

all_labels = []
all_predictions = []
all_probabilities = []

with torch.no_grad():
    for images, labels in loader:
        logits = model(images.to(device))
        probabilities = torch.softmax(logits, dim=1)

        predictions = logits.argmax(dim=1)

        all_labels.extend(labels.tolist())
        all_predictions.extend(predictions.cpu().tolist())
        all_probabilities.extend(
            probabilities[:, 1].cpu().tolist()
        )

accuracy = accuracy_score(
    all_labels, all_predictions
)

balanced_accuracy = balanced_accuracy_score(
    all_labels, all_predictions
)

macro_f1 = f1_score(
    all_labels,
    all_predictions,
    average="macro",
    zero_division=0,
)

average_precision = average_precision_score(
    all_labels,
    all_probabilities,
)

print(f"Validation accuracy: {accuracy:.4f}")
print(f"Balanced accuracy: {balanced_accuracy:.4f}")
print(f"Macro F1: {macro_f1:.4f}")
print(f"Average precision (UGV present): {average_precision:.4f}")

print("\nClassification report:")
print(
    classification_report(
        all_labels,
        all_predictions,
        labels=[0, 1],
        target_names=["UGV absent", "UGV present"],
        zero_division=0,
    )
)

cm = confusion_matrix(
    all_labels,
    all_predictions,
    labels=[0, 1],
)

disp = ConfusionMatrixDisplay(
    confusion_matrix=cm,
    display_labels=["Absent", "Present"],
)

disp.plot(cmap="Blues", values_format="d")
plt.title("UGV-CNN FP32 Validation Confusion Matrix")
plt.tight_layout()
plt.savefig(
    OUTPUT_DIR / "ugv_fp32_confusion_matrix.png",
    dpi=200,
)
plt.close()

history = pd.read_csv(HISTORY_PATH)

fig, ax = plt.subplots(figsize=(8, 5))

ax.plot(
    history["epoch"],
    history["train_loss"],
    label="Train loss",
)

ax.plot(
    history["epoch"],
    history["valid_loss"],
    label="Validation loss",
)

ax.set_xlabel("Epoch")
ax.set_ylabel("Loss")
ax.set_title("UGV-CNN FP32 Training and Validation Loss")
ax.legend()
ax.grid(alpha=0.3)

fig.tight_layout()
fig.savefig(
    OUTPUT_DIR / "ugv_fp32_loss_curve.png",
    dpi=200,
)
plt.close(fig)

fig, ax = plt.subplots(figsize=(8, 5))

ax.plot(
    history["epoch"],
    history["valid_balanced_accuracy"],
    label="Balanced accuracy",
)

ax.plot(
    history["epoch"],
    history["valid_macro_f1"],
    label="Macro F1",
)

ax.set_xlabel("Epoch")
ax.set_ylabel("Score")
ax.set_title("UGV-CNN FP32 Validation Performance")
ax.legend()
ax.grid(alpha=0.3)

fig.tight_layout()
fig.savefig(
    OUTPUT_DIR / "ugv_fp32_validation_metrics.png",
    dpi=200,
)
plt.close(fig)

print(f"\nEvaluation figures saved to: {OUTPUT_DIR}")
