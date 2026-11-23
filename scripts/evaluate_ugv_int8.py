
import argparse
import json
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import torch
from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    classification_report,
    confusion_matrix,
    ConfusionMatrixDisplay,
    f1_score,
    precision_score,
    recall_score,
)

# Resolve paths relative to the project root.
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools" / "ai362host.pyz"))

from ai362host.netfile import load_net, load_weights, load_inputs
from ai362host.forward import forward
from src.models.ugv_cnn import UGVCNN

# Reuse the same INT8 network and weights for both dataset splits.
EXPORT_DIR = ROOT / "results" / "fpga_export" / "ugv_cnn"

CLASS_NAMES = ["UGV Absent", "UGV Present"]

EXPECTED_SPLITS = {
    "valid": {
        "total": 275,
        "absent": 28,
        "present": 247,
    },
    "test": {
        "total": 263,
        "absent": 31,
        "present": 232,
    },
}


def evaluate_fp32(x, checkpoint_path, batch_size=16):
    # Load the trained FP32 classifier.
    model = UGVCNN()

    checkpoint = torch.load(
        checkpoint_path,
        map_location="cpu",
        weights_only=True,
    )

    state_dict = checkpoint.get("model_state_dict", checkpoint)
    model.load_state_dict(state_dict)
    model.eval()

    predictions = []

    with torch.no_grad():
        for start in range(0, len(x), batch_size):
            batch = torch.from_numpy(
                x[start:start + batch_size].astype(np.float32)
            )

            logits = model(batch)

            predictions.extend(
                logits.argmax(dim=1).cpu().numpy().tolist()
            )

    return np.asarray(predictions, dtype=np.int64)


def evaluate_int8(x, layers, weights, batch_size=1):
    # Run the AI362 INT8 reference implementation.
    predictions = []

    for start in range(0, len(x), batch_size):
        batch = x[start:start + batch_size]

        output, _ = forward(
            layers,
            weights,
            batch,
            quantized=False,
        )

        predictions.extend(
            np.asarray(output)
            .reshape(-1)
            .astype(np.int64)
            .tolist()
        )

    return np.asarray(predictions, dtype=np.int64)


def calculate_metrics(y_true, y_pred):
    return {
        "accuracy": float(
            accuracy_score(y_true, y_pred)
        ),
        "balanced_accuracy": float(
            balanced_accuracy_score(y_true, y_pred)
        ),
        "macro_f1": float(
            f1_score(
                y_true,
                y_pred,
                average="macro",
                zero_division=0,
            )
        ),
        "macro_precision": float(
            precision_score(
                y_true,
                y_pred,
                average="macro",
                zero_division=0,
            )
        ),
        "macro_recall": float(
            recall_score(
                y_true,
                y_pred,
                average="macro",
                zero_division=0,
            )
        ),
        "correct_predictions": int(
            np.sum(y_true == y_pred)
        ),
        "total_images": int(len(y_true)),
    }


def save_confusion_matrix(
    y_true,
    y_pred,
    title,
    filename,
    output_dir,
):
    matrix = confusion_matrix(
        y_true,
        y_pred,
        labels=[0, 1],
    )

    display = ConfusionMatrixDisplay(
        confusion_matrix=matrix,
        display_labels=CLASS_NAMES,
    )

    display.plot(
        cmap="Blues",
        values_format="d",
        colorbar=False,
    )

    plt.title(title)
    plt.tight_layout()
    plt.savefig(output_dir / filename, dpi=200)
    plt.close()

    return matrix.tolist()


def main():
    parser = argparse.ArgumentParser(
        description="Compare FP32 and INT8 UGV-CNN predictions."
    )

    parser.add_argument(
        "--split",
        choices=["valid", "test"],
        default="valid",
        help="Dataset split to evaluate (default: valid).",
    )

    args = parser.parse_args()

    # Select the correct dataset without changing model parameters.
    if args.split == "valid":
        input_path = EXPORT_DIR / "inputs.npz"

        # Preserve the existing validation result locations.
        output_dir = ROOT / "results" / "int8_evaluation"

    else:
        input_path = (
            ROOT
            / "results"
            / "fpga_export"
            / "ugv_cnn_test"
            / "inputs.npz"
        )

        output_dir = (
            ROOT
            / "results"
            / "int8_evaluation"
            / "test"
        )

    if not input_path.is_file():
        raise FileNotFoundError(
            f"Input file not found: {input_path}"
        )

    weights_path = EXPORT_DIR / "weights.npz"
    network_path = EXPORT_DIR / "net.json"
    checkpoint_path = ROOT / "models" / "ugv_cnn_fp32.pth"

    for path in [weights_path, network_path, checkpoint_path]:
        if not path.is_file():
            raise FileNotFoundError(
                f"Required model file not found: {path}"
            )

    # Load the selected dataset and the original quantized model.
    inputs = load_inputs(input_path)
    weights = load_weights(weights_path)
    layers = load_net(network_path)

    x = np.asarray(
        inputs["x"],
        dtype=np.float32,
    )

    y = np.asarray(
        inputs["y"],
        dtype=np.int64,
    ).reshape(-1)

    if len(x) != len(y):
        raise ValueError(
            "Image and label counts do not match."
        )

    if x.ndim != 4 or x.shape[1:] != (3, 64, 64):
        raise ValueError(
            f"Unexpected input shape: {x.shape}"
        )

    if not np.all(np.isfinite(x)):
        raise ValueError(
            "Input images contain non-finite values."
        )

    if np.any(x < 0.0) or np.any(x > 1.0):
        raise ValueError(
            "Input images must be normalized to [0, 1]."
        )

    if not np.all(np.isin(y, [0, 1])):
        raise ValueError(
            "Labels must be 0 or 1."
        )

    expected = EXPECTED_SPLITS[args.split]

    if len(y) != expected["total"]:
        raise ValueError(
            f"Expected {expected['total']} images for "
            f"{args.split}, but found {len(y)}."
        )

    absent_count = int(np.sum(y == 0))
    present_count = int(np.sum(y == 1))

    if (
        absent_count != expected["absent"]
        or present_count != expected["present"]
    ):
        raise ValueError(
            f"Unexpected class distribution for {args.split}: "
            f"absent={absent_count}, present={present_count}"
        )

    # Evaluate FP32 and INT8 using identical input images.
    fp32_predictions = evaluate_fp32(
        x,
        checkpoint_path,
    )

    int8_predictions = evaluate_int8(
        x,
        layers,
        weights,
    )

    if len(fp32_predictions) != len(y):
        raise ValueError(
            "FP32 prediction count does not match labels."
        )

    if len(int8_predictions) != len(y):
        raise ValueError(
            "INT8 prediction count does not match labels."
        )

    if not np.all(np.isin(fp32_predictions, [0, 1])):
        raise ValueError(
            "FP32 predictions contain invalid class labels."
        )

    if not np.all(np.isin(int8_predictions, [0, 1])):
        raise ValueError(
            "INT8 predictions contain invalid class labels."
        )

    fp32_metrics = calculate_metrics(
        y,
        fp32_predictions,
    )

    int8_metrics = calculate_metrics(
        y,
        int8_predictions,
    )

    disagreements = (
        fp32_predictions != int8_predictions
    )

    comparison = pd.DataFrame({
        "image_index": np.arange(len(y)),
        "true_label": y,
        "fp32_prediction": fp32_predictions,
        "int8_prediction": int8_predictions,
        "fp32_correct": fp32_predictions == y,
        "int8_correct": int8_predictions == y,
        "predictions_disagree": disagreements,
    })

    # Create the output directory only after input validation.
    output_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    comparison.to_csv(
        output_dir / "prediction_comparison.csv",
        index=False,
    )

    fp32_matrix = save_confusion_matrix(
        y,
        fp32_predictions,
        f"FP32 Confusion Matrix ({args.split})",
        "fp32_confusion_matrix.png",
        output_dir,
    )

    int8_matrix = save_confusion_matrix(
        y,
        int8_predictions,
        f"INT8 Confusion Matrix ({args.split})",
        "int8_confusion_matrix.png",
        output_dir,
    )

    report = {
        "dataset_split": args.split,
        "total_images": int(len(y)),
        "class_distribution": {
            "UGV Absent": absent_count,
            "UGV Present": present_count,
        },
        "fp32": fp32_metrics,
        "int8": int8_metrics,
        "accuracy_difference_percentage_points": (
            fp32_metrics["accuracy"]
            - int8_metrics["accuracy"]
        ) * 100,
        "prediction_disagreements": int(
            disagreements.sum()
        ),
        "fp32_confusion_matrix": fp32_matrix,
        "int8_confusion_matrix": int8_matrix,
        "fp32_classification_report": classification_report(
            y,
            fp32_predictions,
            labels=[0, 1],
            target_names=CLASS_NAMES,
            output_dict=True,
            zero_division=0,
        ),
        "int8_classification_report": classification_report(
            y,
            int8_predictions,
            labels=[0, 1],
            target_names=CLASS_NAMES,
            output_dict=True,
            zero_division=0,
        ),
    }

    with open(
        output_dir / "evaluation_metrics.json",
        "w",
        encoding="utf-8",
    ) as file:
        json.dump(
            report,
            file,
            indent=2,
        )

    print("Dataset split:", args.split)
    print("Total images:", len(y))
    print("UGV Absent:", absent_count)
    print("UGV Present:", present_count)
    print("FP32 metrics:", fp32_metrics)
    print("INT8 metrics:", int8_metrics)
    print(
        "Prediction disagreements:",
        int(disagreements.sum()),
    )
    print("Results saved to:", output_dir)


if __name__ == "__main__":
    main()
