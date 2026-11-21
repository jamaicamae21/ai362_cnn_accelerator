
from pathlib import Path
import argparse

import matplotlib.pyplot as plt
import numpy as np
import torch
from PIL import Image

from src.models.ugv_cnn import UGVCNN


def predict_image(image_path, checkpoint_path, output_dir):
    device = torch.device("cpu")

    # Load trained FP32 model
    model = UGVCNN().to(device)

    checkpoint = torch.load(
        checkpoint_path,
        map_location=device,
        weights_only=True
    )

    if isinstance(checkpoint, dict) and "model_state_dict" in checkpoint:
        checkpoint = checkpoint["model_state_dict"]

    model.load_state_dict(checkpoint)
    model.eval()

    # Load original image for visualization
    with Image.open(image_path) as image:
        original_image = image.convert("RGB")

    # Apply the same preprocessing used during training
    resized_image = original_image.resize(
        (64, 64),
        Image.Resampling.BILINEAR
    )

    image_array = np.asarray(
        resized_image,
        dtype=np.float32
    ) / 255.0

    image_tensor = torch.from_numpy(
        image_array.transpose(2, 0, 1).copy()
    ).unsqueeze(0).to(device)

    # Run model inference
    with torch.no_grad():
        logits = model(image_tensor)
        probabilities = torch.softmax(logits, dim=1)[0]

    predicted_class = int(torch.argmax(probabilities))
    confidence = probabilities[predicted_class].item()

    class_names = {
        0: "UGV Absent",
        1: "UGV Present"
    }

    prediction = class_names[predicted_class]

    print("Image:", image_path)
    print("Prediction:", prediction)
    print(f"Confidence: {confidence:.2%}")
    print(f"UGV Absent probability: {probabilities[0].item():.4f}")
    print(f"UGV Present probability: {probabilities[1].item():.4f}")

    # Create visualization
    fig, ax = plt.subplots(figsize=(9, 6))

    ax.imshow(original_image)
    ax.axis("off")

    color = "green" if predicted_class == 1 else "red"

    ax.set_title(
        f"Prediction: {prediction}\n"
        f"Confidence: {confidence:.2%}",
        fontsize=15,
        fontweight="bold",
        color=color,
        pad=15
    )

    # Save visualization
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    output_path = output_dir / f"{Path(image_path).stem}_prediction.png"

    fig.savefig(
        output_path,
        dpi=200,
        bbox_inches="tight"
    )

    plt.show()
    plt.close(fig)

    print("Saved prediction image:", output_path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()

    parser.add_argument("--image", required=True)

    parser.add_argument(
        "--checkpoint",
        default="models/ugv_cnn_fp32.pth"
    )

    parser.add_argument(
        "--output-dir",
        default="results/predictions"
    )

    args = parser.parse_args()

    predict_image(
        args.image,
        args.checkpoint,
        args.output_dir
    )
