
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from torch.utils.data import DataLoader
from sklearn.metrics import confusion_matrix

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.data.ugv_dataset import UGVDataset
from src.models.ugv_cnn import UGVCNN

MANIFEST_PATH = (
    ROOT / "results/dataset_analysis/ugv_grouped_split_manifest.csv"
)

MODEL_PATH = ROOT / "models/ugv_cnn_fp32.pth"

OUTPUT_DIR = ROOT / "results/environment_analysis"


def get_environment(video_source):
    # Identify the environment from the video filename.
    name = str(video_source).lower()

    if name.startswith("grass"):
        return "grass"

    if name.startswith("sand"):
        return "sand"

    return "other"


def main():
    manifest = pd.read_csv(MANIFEST_PATH)

    # Evaluate only the training and validation splits.
    # Keep the reserved test set out of this diagnostic.
    selected_splits = ["train", "valid"]

    model = UGVCNN()

    checkpoint = torch.load(
        MODEL_PATH,
        map_location="cpu",
        weights_only=True,
    )

    state_dict = checkpoint.get(
        "model_state_dict",
        checkpoint,
    )

    model.load_state_dict(state_dict)
    model.eval()

    all_results = []

    for split in selected_splits:
        dataset = UGVDataset(
            manifest_path=MANIFEST_PATH,
            split=split,
            image_size=64,
        )

        loader = DataLoader(
            dataset,
            batch_size=32,
            shuffle=False,
            num_workers=0,
        )

        predictions = []
        labels = []

        with torch.no_grad():
            for images, batch_labels in loader:
                logits = model(images)

                batch_predictions = logits.argmax(dim=1)

                predictions.extend(
                    batch_predictions.cpu().numpy().tolist()
                )

                labels.extend(
                    batch_labels.cpu().numpy().tolist()
                )

        # The dataset loader must preserve manifest row order.
        split_manifest = (
            manifest[manifest["split"] == split]
            .reset_index(drop=True)
        )

        if len(split_manifest) != len(predictions):
            raise ValueError(
                f"Prediction count mismatch for {split}."
            )

        if not np.array_equal(
            split_manifest["label"].to_numpy(dtype=np.int64),
            np.asarray(labels, dtype=np.int64),
        ):
            raise ValueError(
                f"Manifest and dataset label order mismatch: {split}. "
                "Check UGVDataset ordering before using this diagnostic."
            )

        for index, prediction in enumerate(predictions):
            record = split_manifest.iloc[index]

            all_results.append({
                "split": split,
                "video_source": record["video_source"],
                "environment": get_environment(
                    record["video_source"]
                ),
                "true_label": int(labels[index]),
                "prediction": int(prediction),
                "correct": int(
                    prediction == labels[index]
                ),
            })

    results = pd.DataFrame(all_results)

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    results.to_csv(
        OUTPUT_DIR / "environment_predictions.csv",
        index=False,
    )

    summary = []

    for (split, environment), group in results.groupby(
        ["split", "environment"]
    ):
        y_true = group["true_label"].to_numpy()
        y_pred = group["prediction"].to_numpy()

        tn, fp, fn, tp = confusion_matrix(
            y_true,
            y_pred,
            labels=[0, 1],
        ).ravel()

        absent_total = tn + fp
        present_total = tp + fn

        absent_recall = (
            tn / absent_total
            if absent_total > 0
            else np.nan
        )

        present_recall = (
            tp / present_total
            if present_total > 0
            else np.nan
        )

        summary.append({
            "split": split,
            "environment": environment,
            "total_images": len(group),
            "absent_images": absent_total,
            "present_images": present_total,
            "absent_recall": absent_recall,
            "present_recall": present_recall,
            "accuracy": float(
                np.mean(y_true == y_pred)
            ),
            "true_negatives": int(tn),
            "false_positives": int(fp),
            "false_negatives": int(fn),
            "true_positives": int(tp),
        })

    summary_df = pd.DataFrame(summary)

    summary_df.to_csv(
        OUTPUT_DIR / "environment_summary.csv",
        index=False,
    )

    print("\nEnvironment-specific FP32 performance:")
    print(
        summary_df.to_string(
            index=False,
            float_format=lambda x: f"{x:.4f}",
        )
    )

    print("\nResults saved to:", OUTPUT_DIR)


if __name__ == "__main__":
    main()
