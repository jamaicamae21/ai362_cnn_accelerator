
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]

INPUT_PATH = (
    ROOT / "results" / "fpga_reference"
    / "conv0_fp32_reference.npz"
)

CALIBRATION_PATH = (
    ROOT / "results" / "fpga_reference"
    / "conv0_calibration.json"
)

OUTPUT_PATH = (
    ROOT / "results" / "fpga_reference"
    / "conv0_per_channel_weights.npz"
)

import json

data = np.load(INPUT_PATH)

with open(CALIBRATION_PATH, encoding="utf-8") as f:
    calibration = json.load(f)

weights = data["weights"].astype(np.float32)
bias = data["bias"].astype(np.float32)

input_scale = float(calibration["input_scale"])

# Compute one symmetric scale per output channel.
max_abs = np.max(
    np.abs(weights),
    axis=(1, 2, 3)
)

weight_scales = np.maximum(
    max_abs / 127.0,
    1e-12
)

# Quantize each output channel independently.
weights_int8 = np.clip(
    np.round(
        weights / weight_scales[:, None, None, None]
    ),
    -127,
    127
).astype(np.int8)

# Quantize bias using the input and weight scales.
bias_scales = input_scale * weight_scales

bias_int32 = np.round(
    bias / bias_scales
).astype(np.int32)

# Reconstruct weights to measure quantization error.
weights_dequant = (
    weights_int8.astype(np.float32)
    * weight_scales[:, None, None, None]
)

weight_mae = np.mean(
    np.abs(weights - weights_dequant)
)

np.savez_compressed(
    OUTPUT_PATH,
    weights_int8=weights_int8,
    weight_scales=weight_scales.astype(np.float32),
    bias_int32=bias_int32,
    bias_scales=bias_scales.astype(np.float32),
    input_scale=np.float32(input_scale),
)

print(f"Weight shape: {weights_int8.shape}")
print(f"Number of weight scales: {len(weight_scales)}")
print(f"Bias shape: {bias_int32.shape}")
print(f"Weight quantization MAE: {weight_mae:.8f}")
print(f"Minimum weight scale: {weight_scales.min():.10f}")
print(f"Maximum weight scale: {weight_scales.max():.10f}")
print(f"Saved: {OUTPUT_PATH}")
