
import argparse
import sys
from pathlib import Path
from time import perf_counter

import matplotlib.pyplot as plt
import numpy as np
import torch
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]

sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools" / "ai362host.pyz"))

from ai362host.netfile import load_net, load_weights
from ai362host.forward import forward
from src.models.ugv_cnn import UGVCNN

CLASS_NAMES = ["UGV Absent", "UGV Present"]

EXPORT_DIR = ROOT / "results" / "fpga_export" / "ugv_cnn"


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument("--image", required=True)
    parser.add_argument("--label", type=int, choices=[0, 1])

    args = parser.parse_args()

    # Load and preprocess the image
    with Image.open(args.image) as image:
        original = image.convert("RGB")

    resized = original.resize(
        (64, 64),
        Image.Resampling.BILINEAR
    )

    x = np.asarray(resized, dtype=np.float32) / 255.0
    x = x.transpose(2, 0, 1).copy()[None, ...]

    # Load FP32 model
    model = UGVCNN()

    checkpoint = torch.load(
        ROOT / "models" / "ugv_cnn_fp32.pth",
        map_location="cpu",
        weights_only=True
    )

    model.load_state_dict(
        checkpoint.get("model_state_dict", checkpoint)
    )

    model.eval()

    tensor = torch.from_numpy(x)

    # FP32 inference
    with torch.no_grad():
        start = perf_counter()
        logits = model(tensor)
        fp32_ms = (perf_counter() - start) * 1000

        probabilities = torch.softmax(logits, dim=1)[0]

    fp32_pred = int(probabilities.argmax())
    confidence = float(probabilities[fp32_pred])

    # Load INT8 model
    layers = load_net(EXPORT_DIR / "net.json")
    weights = load_weights(EXPORT_DIR / "weights.npz")

    # INT8 reference inference
    start = perf_counter()

    output, _ = forward(
        layers,
        weights,
        x,
        quantized=False
    )

    int8_ms = (perf_counter() - start) * 1000

    int8_pred = int(np.asarray(output).reshape(-1)[0])

    agreement = fp32_pred == int8_pred

    ground_truth = (
        CLASS_NAMES[args.label]
        if args.label is not None
        else "Unknown"
    )

    # Display results
    print("\n" + "=" * 55)
    print("UGV-CNN SINGLE-IMAGE DEMONSTRATION")
    print("=" * 55)

    print("Image:", args.image)
    print("Ground truth:", ground_truth)

    print("\nFP32 - CPU")
    print("Prediction:", CLASS_NAMES[fp32_pred])
    print(f"Confidence: {confidence:.2%}")
    print(f"Inference time: {fp32_ms:.3f} ms")

    print("\nINT8 - CPU Integer Reference")
    print("Prediction:", CLASS_NAMES[int8_pred])
    print(f"Inference time: {int8_ms:.3f} ms")

    print("\nFP32 vs INT8 Agreement:",
          "YES" if agreement else "NO")

    if args.label is not None:
        print("FP32 Correct:", fp32_pred == args.label)
        print("INT8 Correct:", int8_pred == args.label)

    print("=" * 55)

    # Visualization
    fig, ax = plt.subplots(figsize=(10, 8))

    ax.imshow(original)
    ax.axis("off")

    ax.set_title(
        f"Ground Truth: {ground_truth}\n"
        f"FP32: {CLASS_NAMES[fp32_pred]} "
        f"({confidence:.2%})\n"
        f"INT8: {CLASS_NAMES[int8_pred]}\n"
        f"Prediction Agreement: "
        f"{'YES' if agreement else 'NO'}",
        fontsize=14,
        fontweight="bold",
        pad=15
    )

    output_dir = ROOT / "results" / "demo_single_image"
    output_dir.mkdir(parents=True, exist_ok=True)

    output_path = (
        output_dir /
        f"{Path(args.image).stem}_comparison.png"
    )

    fig.savefig(
        output_path,
        dpi=200,
        bbox_inches="tight"
    )

    print("Saved visualization:", output_path)

    plt.show()
    plt.close(fig)


if __name__ == "__main__":
    main()
