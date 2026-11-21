
from pathlib import Path
import json
import sys

import numpy as np
import torch

from src.models.ugv_cnn import UGVCNN

sys.path.insert(0, str(Path("tools/ai362host.pyz").resolve()))
from ai362host.ref import quantize_multiplier


def quantize_weights(weights):
    # Symmetric INT8 quantization per output channel
    max_abs = np.max(
        np.abs(weights.reshape(weights.shape[0], -1)),
        axis=1
    )

    scales = np.where(max_abs > 0, max_abs / 127.0, 1.0)

    reshape_shape = (weights.shape[0],) + (1,) * (weights.ndim - 1)

    quantized = np.clip(
        np.rint(weights / scales.reshape(reshape_shape)),
        -127,
        127
    ).astype(np.int64)

    return quantized, scales


def quantize_shared_weights(weights):
    # Shared symmetric INT8 scale for the raw32 output layer
    shared_scale = max(
        float(np.max(np.abs(weights))) / 127.0,
        1e-12
    )

    quantized = np.clip(
        np.rint(weights / shared_scale),
        -127,
        127
    ).astype(np.int64)

    scales = np.full(
        weights.shape[0],
        shared_scale,
        dtype=np.float64
    )

    return quantized, scales


def main():
    output_dir = Path("results/fpga_export/ugv_cnn")
    output_dir.mkdir(parents=True, exist_ok=True)

    # Load post-activation calibration ranges
    with open(
        output_dir / "post_activation_ranges.json",
        encoding="utf-8"
    ) as file:
        ranges = json.load(file)

    # Symmetric INT8 activation scales
    input_scale = 1.0 / 127.0

    activation_scales = {
        "conv1": ranges["pool1"]["max"] / 127.0,
        "conv2": ranges["pool2"]["max"] / 127.0,
        "conv3": ranges["pool3"]["max"] / 127.0,
        "fc1": ranges["fc1_relu"]["max"] / 127.0
    }

    for name, scale in activation_scales.items():
        if not np.isfinite(scale) or scale <= 0:
            raise ValueError(f"Invalid activation scale: {name}")

    # Load trained FP32 model
    model = UGVCNN()

    checkpoint = torch.load(
        "models/ugv_cnn_fp32.pth",
        map_location="cpu",
        weights_only=True
    )

    if isinstance(checkpoint, dict) and "model_state_dict" in checkpoint:
        checkpoint = checkpoint["model_state_dict"]

    model.load_state_dict(checkpoint)
    model.eval()

    m0_width = 31

    export = {
        "input_scale": np.float64(input_scale),
        "m0_width": np.int64(m0_width)
    }

    report = {
        "model": "UGV-CNN 64x64",
        "quantization": "symmetric INT8",
        "input_scale": float(input_scale),
        "m0_width": m0_width,
        "activation_scales": {
            name: float(scale)
            for name, scale in activation_scales.items()
        },
        "layers": {}
    }

    previous_scale = input_scale

    for layer_name in ["conv1", "conv2", "conv3", "fc1", "fc2"]:
        layer = getattr(model, layer_name)

        weights = layer.weight.detach().cpu().numpy().astype(np.float64)
        biases = layer.bias.detach().cpu().numpy().astype(np.float64)

        # AI362 requires FC weights in (K, C, 1, 1) format
        if layer_name.startswith("fc"):
            weights = weights[:, :, None, None]

        # Use a shared scale for the final raw32 layer
        if layer_name == "fc2":
            q_weights, weight_scales = quantize_shared_weights(weights)
        else:
            q_weights, weight_scales = quantize_weights(weights)

        # Convert FP32 biases to INT32 accumulator values
        bias_scales = previous_scale * weight_scales

        q_biases = np.rint(
            biases / bias_scales
        ).astype(np.int64)

        if np.any(q_biases < -(2**31)) or np.any(q_biases > 2**31 - 1):
            raise ValueError(f"INT32 bias overflow: {layer_name}")

        export[f"{layer_name}_w"] = q_weights
        export[f"{layer_name}_b"] = q_biases

        layer_report = {
            "input_scale": float(previous_scale),
            "weight_scale_min": float(weight_scales.min()),
            "weight_scale_max": float(weight_scales.max()),
            "weight_min": int(q_weights.min()),
            "weight_max": int(q_weights.max()),
            "bias_min": int(q_biases.min()),
            "bias_max": int(q_biases.max())
        }

        if layer_name != "fc2":
            # Calculate requantization multipliers
            output_scale = activation_scales[layer_name]

            real_multipliers = (
                previous_scale * weight_scales / output_scale
            )

            multipliers = []
            shifts = []

            for multiplier in real_multipliers:
                m0, sh = quantize_multiplier(
                    float(multiplier),
                    m0_width
                )

                multipliers.append(m0)
                shifts.append(sh)

            export[f"{layer_name}_m0"] = np.asarray(
                multipliers,
                dtype=np.int64
            )

            export[f"{layer_name}_sh"] = np.asarray(
                shifts,
                dtype=np.int64
            )

            layer_report["output_scale"] = float(output_scale)
            layer_report["m0_min"] = int(min(multipliers))
            layer_report["m0_max"] = int(max(multipliers))
            layer_report["sh_min"] = int(min(shifts))
            layer_report["sh_max"] = int(max(shifts))

            previous_scale = output_scale

        else:
            # FC2 uses raw32 and requires one shared logit scale
            logit_scales = previous_scale * weight_scales

            if not np.allclose(
                logit_scales,
                logit_scales[0],
                rtol=1e-6,
                atol=0
            ):
                raise ValueError(
                    "FC2 raw32 requires a shared logit scale."
                )

            export["logit_scale"] = np.float64(
                logit_scales[0]
            )

            layer_report["logit_scale"] = float(
                logit_scales[0]
            )

        report["layers"][layer_name] = layer_report

    # Save AI362-compatible quantized weights
    weights_path = output_dir / "weights.npz"

    np.savez(
        weights_path,
        **export
    )

    # Save quantization report
    report_path = output_dir / "quantization_report.json"

    with open(report_path, "w", encoding="utf-8") as file:
        json.dump(report, file, indent=2)

    print("Saved:", weights_path)
    print("Saved:", report_path)

    for layer_name, values in report["layers"].items():
        print(
            f"{layer_name}: "
            f"weights=[{values['weight_min']}, "
            f"{values['weight_max']}], "
            f"bias=[{values['bias_min']}, "
            f"{values['bias_max']}]"
        )

        if layer_name != "fc2":
            print(
                f"  m0=[{values['m0_min']}, "
                f"{values['m0_max']}], "
                f"sh=[{values['sh_min']}, "
                f"{values['sh_max']}]"
            )

    print("Input scale:", export["input_scale"])
    print("Logit scale:", export["logit_scale"])
    print("M0 width:", export["m0_width"])


if __name__ == "__main__":
    main()
