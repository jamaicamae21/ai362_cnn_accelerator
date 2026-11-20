
from pathlib import Path
import sys

import numpy as np
import torch

from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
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

device = torch.device("cpu")

model = UGVCNNFPGA().to(device)
model.load_state_dict(
    torch.load(
        MODEL_PATH,
        map_location=device,
        weights_only=True,
    )
)
model.eval()


def evaluate_split(split):
    dataset = UGVDataset(
        MANIFEST,
        split=split,
        image_size=32,
    )

    loader = DataLoader(
        dataset,
        batch_size=32,
        shuffle=False,
        num_workers=0,
    )

    labels_all = []
    predictions_all = []
    probabilities_all = []

    with torch.no_grad():
        for images, labels in loader:
            logits = model(images.to(device))
            probabilities = torch.softmax(logits, dim=1)

            predictions = logits.argmax(dim=1)

            labels_all.extend(labels.tolist())
            predictions_all.extend(
                predictions.cpu().tolist()
            )
            probabilities_all.extend(
                probabilities[:, 1].cpu().tolist()
            )

    labels_all = np.asarray(labels_all)
    predictions_all = np.asarray(predictions_all)
    probabilities_all = np.asarray(probabilities_all)

    print(f"\n{split.upper()} RESULTS")
    print(
        "Accuracy:",
        round(accuracy_score(labels_all, predictions_all), 4)
    )
    print(
        "Balanced accuracy:",
        round(
            balanced_accuracy_score(
                labels_all, predictions_all
            ),
            4,
        )
    )
    print(
        "Macro F1:",
        round(
            f1_score(
                labels_all,
                predictions_all,
                average="macro",
                zero_division=0,
            ),
            4,
        )
    )

    print(
        "Prediction counts:",
        np.bincount(
            predictions_all,
            minlength=2,
        ).tolist()
    )

    print(
        "Positive probability range:",
        (
            float(probabilities_all.min()),
            float(probabilities_all.max()),
        )
    )

    print(
        "Mean positive probability:",
        float(probabilities_all.mean())
    )

    print(
        "\nConfusion matrix:\n",
        confusion_matrix(
            labels_all,
            predictions_all,
            labels=[0, 1],
        ),
    )

    print(
        "\nClassification report:\n",
        classification_report(
            labels_all,
            predictions_all,
            labels=[0, 1],
            target_names=["UGV absent", "UGV present"],
            zero_division=0,
        ),
    )


for split in ["train", "valid"]:
    evaluate_split(split)
