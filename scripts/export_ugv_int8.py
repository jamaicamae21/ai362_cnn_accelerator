
import argparse
import json
import sys
from pathlib import Path

import numpy as np
import torch

# Resolve paths relative to the project root.
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools" / "ai362host.pyz"))

from ai362host.ref import quantize_multiplier
from src.models.ugv_cnn import UGVCNN


def quantize_weights(weights):
    # Symmetric INT8 quantization per output channel.
    max_abs = np.max(
        np.abs(weights.reshape(weights.shape[0], -1)),
        axis=1,
    )

    scales = np.where(max_abs > 0, max_abs / 127.0, 1.0)

    reshape_shape = (weights.shape[0],) + (1,) * (weights.ndim - 1)

    quantized = np.clip(
        np.rint(weights / scales.reshape(reshape_shape)),
        -127,
        127,
    ).astype(np.int64)

    return quantized, scales


def quantize_shared_weights(weights):
    # Use one symmetric INT8 scale for the final raw32 layer.
    shared_scale = max(
        float(np.max(np.abs(weights))) / 127.0,
        1e-12,
    )

    quantized = np.clip(
        np.rint(weights / shared_scale),
        -127,
        127,
    ).astype(np.int64)

    scales = np.full(
        weights.shape[0],
        shared_scale,
        dtype=np.float64,
    )

    return quantized, scales


def main():
    parser = argparse.ArgumentParser(
        description="Export calibrated INT8 weights for the UGV-CNN."
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Explicitly allow replacing existing INT8 export files.",
    )
    args = parser.parse_args()

    output_dir = ROOT / "results" / "fpga_export" / "ugv_cnn"

    weights_path = output_dir / "weights.npz"
    report_path = output_dir / "quantization_report.json"

    # Protect the previously validated quantized model.
    existing_files = [
        path for path in (weights_path, report_path)
        if path.exists()
    ]

    if existing_files and not args.overwrite:
        raise FileExistsError(
            "Existing INT8 export detected. "
            "To intentionally regenerate it, use --overwrite. "
            f"Files: {[str(path) for path in existing_files]}"
        )

    calibration_path = output_dir / "post_activation_ranges.json"
    checkpoint_path = ROOT / "models" / "ugv_cnn_fp32.pth"

    if not calibration_path.is_file():
        raise FileNotFoundError(
            f"Missing calibration file: {calibration_path}"
        )

    if not checkpoint_path.is_file():
        raise FileNotFoundError(
            f"Missing FP32 checkpoint: {checkpoint_path}"
        )

    # Load the existing post-activation calibration ranges.
    with open(calibration_path, encoding="utf-8") as file:
        ranges = json.load(file)

    required_ranges = {
        "conv1": "pool1",
        "conv2": "pool2",
        "conv3": "pool3",
        "fc1": "fc1_relu",
    }

    input_scale = 1.0 / 127.0

    activation_scales = {}

    for layer_name, range_name in required_ranges.items():
        if range_name not in ranges or "max" not in ranges[range_name]:
            raise ValueError(
                f"Missing calibration maximum for {range_name}."
            )

        maximum = float(ranges[range_name]["max"])
        scale = maximum / 127.0

        if not np.isfinite(scale) or scale <= 0:
            raise ValueError(
                f"Invalid activation scale for {layer_name}: {scale}"
            )

        activation_scales[layer_name] = scale

    # Load the trained FP32 model without changing its parameters.
    model = UGVCNN()

    checkpoint = torch.load(
        checkpoint_path,
        map_location="cpu",
        weights_only=True,
    )

    if isinstance(checkpoint, dict) and "model_state_dict" in checkpoint:
        checkpoint = checkpoint["model_state_dict"]

    model.load_state_dict(checkpoint)
    model.eval()

    m0_width = 31

    export = {
        "input_scale": np.float64(input_scale),
        "m0_width": np.int64(m0_width),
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
        "layers": {},
    }

    previous_scale = input_scale

    for layer_name in ["conv1", "conv2", "conv3", "fc1", "fc2"]:
        layer = getattr(model, layer_name)

        weights = (
            layer.weight.detach().cpu().numpy().astype(np.float64)
        )
        biases = (
            layer.bias.detach().cpu().numpy().astype(np.float64)
        )

        if not np.all(np.isfinite(weights)):
            raise ValueError(f"Non-finite weights: {layer_name}")

        if not np.all(np.isfinite(biases)):
            raise ValueError(f"Non-finite biases: {layer_name}")

        # AI362 requires FC weights in (K, C, 1, 1) format.
        if layer_name.startswith("fc"):
            weights = weights[:, :, None, None]

        if layer_name == "fc2":
            q_weights, weight_scales = quantize_shared_weights(weights)
        else:
            q_weights, weight_scales = quantize_weights(weights)

        if np.any(q_weights < -127) or np.any(q_weights > 127):
            raise ValueError(f"INT8 weight overflow: {layer_name}")

        bias_scales = previous_scale * weight_scales

        if not np.all(np.isfinite(bias_scales)) or np.any(bias_scales <= 0):
            raise ValueError(f"Invalid bias scales: {layer_name}")

        # Convert FP32 biases to INT32 accumulator values.
        scaled_biases = biases / bias_scales

        if not np.all(np.isfinite(scaled_biases)):
            raise ValueError(f"Invalid scaled biases: {layer_name}")

        rounded_biases = np.rint(scaled_biases)

        if np.any(rounded_biases < -(2**31)) or np.any(
            rounded_biases > 2**31 - 1
        ):
            raise ValueError(f"INT32 bias overflow: {layer_name}")

        q_biases = rounded_biases.astype(np.int64)

        export[f"{layer_name}_w"] = q_weights
        export[f"{layer_name}_b"] = q_biases

        layer_report = {
            "input_scale": float(previous_scale),
            "weight_scale_min": float(weight_scales.min()),
            "weight_scale_max": float(weight_scales.max()),
            "weight_min": int(q_weights.min()),
            "weight_max": int(q_weights.max()),
            "bias_min": int(q_biases.min()),
            "bias_max": int(q_biases.max()),
        }

        if layer_name != "fc2":
            # Compute fixed-point requantization parameters.
            output_scale = activation_scales[layer_name]

            real_multipliers = (
                previous_scale * weight_scales / output_scale
            )

            multipliers = []
            shifts = []

            for multiplier in real_multipliers:
                m0, sh = quantize_multiplier(
                    float(multiplier),
                    m0_width,
                )
                multipliers.append(m0)
                shifts.append(sh)

            export[f"{layer_name}_m0"] = np.asarray(
                multipliers,
                dtype=np.int64,
            )
            export[f"{layer_name}_sh"] = np.asarray(
                shifts,
                dtype=np.int64,
            )

            layer_report["output_scale"] = float(output_scale)
            layer_report["m0_min"] = int(min(multipliers))
            layer_report["m0_max"] = int(max(multipliers))
            layer_report["sh_min"] = int(min(shifts))
            layer_report["sh_max"] = int(max(shifts))

            previous_scale = output_scale

        else:
            # FC2 uses raw32 with a shared output logit scale.
            logit_scales = previous_scale * weight_scales

            if not np.allclose(
                logit_scales,
                logit_scales[0],
                rtol=1e-6,
                atol=0,
            ):
                raise ValueError(
                    "FC2 raw32 requires a shared logit scale."
                )

            export["logit_scale"] = np.float64(logit_scales[0])
            layer_report["logit_scale"] = float(logit_scales[0])

        report["layers"][layer_name] = layer_report

    # Save the quantized model only after all checks pass.
    output_dir.mkdir(parents=True, exist_ok=True)

    np.savez(weights_path, **export)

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
