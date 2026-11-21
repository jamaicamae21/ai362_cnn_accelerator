
from pathlib import Path
import json

import torch
from torch.utils.data import DataLoader

from src.data.ugv_dataset import UGVDataset
from src.models.ugv_cnn import UGVCNN


def main():
    device = torch.device("cpu")

    dataset = UGVDataset(
        manifest_path="results/dataset_analysis/ugv_grouped_split_manifest.csv",
        split="train",
        image_size=64
    )

    loader = DataLoader(
        dataset,
        batch_size=32,
        shuffle=False,
        num_workers=0
    )

    model = UGVCNN().to(device)

    checkpoint = torch.load(
        "models/ugv_cnn_fp32.pth",
        map_location=device,
        weights_only=True
    )

    if isinstance(checkpoint, dict) and "model_state_dict" in checkpoint:
        checkpoint = checkpoint["model_state_dict"]

    model.load_state_dict(checkpoint)
    model.eval()

    ranges = {}

    def record_range(name, tensor):
        minimum = float(tensor.detach().min())
        maximum = float(tensor.detach().max())

        if name not in ranges:
            ranges[name] = {
                "min": minimum,
                "max": maximum
            }
        else:
            ranges[name]["min"] = min(ranges[name]["min"], minimum)
            ranges[name]["max"] = max(ranges[name]["max"], maximum)

    pool_count = [0]

    def pool_hook(module, inputs, output):
        pool_count[0] += 1
        record_range(f"pool{pool_count[0]}", output)

    def fc1_hook(module, inputs, output):
        record_range("fc1_relu", torch.relu(output))

    def fc2_hook(module, inputs, output):
        record_range("fc2", output)

    handles = [
        model.pool.register_forward_hook(pool_hook),
        model.fc1.register_forward_hook(fc1_hook),
        model.fc2.register_forward_hook(fc2_hook)
    ]

    with torch.no_grad():
        for images, _ in loader:
            pool_count[0] = 0
            model(images.to(device))

    for handle in handles:
        handle.remove()

    output_dir = Path("results/fpga_export/ugv_cnn")
    output_dir.mkdir(parents=True, exist_ok=True)

    output_path = output_dir / "post_activation_ranges.json"

    with open(output_path, "w", encoding="utf-8") as file:
        json.dump(ranges, file, indent=2)

    print("Calibration images:", len(dataset))

    for name, values in ranges.items():
        print(
            f"{name}: "
            f"min={values['min']:.6f}, "
            f"max={values['max']:.6f}"
        )

    print("Saved:", output_path)


if __name__ == "__main__":
    main()
