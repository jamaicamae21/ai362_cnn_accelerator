
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F

ROOT = Path(__file__).resolve().parents[1]
REFERENCE_DIR = ROOT / "results" / "fpga_reference"

fp32_data = np.load(
    REFERENCE_DIR / "conv0_fp32_reference.npz"
)

quant_data = np.load(
    REFERENCE_DIR / "conv0_per_channel_weights.npz"
)

x_fp32 = fp32_data["input"].astype(np.float32)
y_fp32 = fp32_data["output"].astype(np.float32)

w_int8 = quant_data["weights_int8"]
b_int32 = quant_data["bias_int32"]

input_scale = float(quant_data["input_scale"])
weight_scales = quant_data["weight_scales"].astype(np.float64)

# Quantize the input using the calibrated scale.
x_int8 = np.clip(
    np.round(x_fp32 / input_scale),
    -127,
    127
).astype(np.int8)

# Float64 represents these small integer values exactly.
# The convolution produces integer-equivalent accumulations.
with torch.no_grad():
    accumulator = F.conv2d(
        torch.from_numpy(x_int8.astype(np.float64)),
        torch.from_numpy(w_int8.astype(np.float64)),
        bias=None,
        stride=2,
        padding=1,
    ).numpy()

# Verify that accumulator values fit in INT32.
assert np.all(accumulator == np.round(accumulator))
assert accumulator.min() >= np.iinfo(np.int32).min
assert accumulator.max() <= np.iinfo(np.int32).max

accumulator_int32 = accumulator.astype(np.int32)

# Add the quantized bias.
output_int32 = (
    accumulator_int32.astype(np.int64)
    + b_int32.reshape(1, -1, 1, 1).astype(np.int64)
)

assert output_int32.min() >= np.iinfo(np.int32).min
assert output_int32.max() <= np.iinfo(np.int32).max

output_int32 = output_int32.astype(np.int32)

# Dequantize each output channel independently.
output_dequant = (
    output_int32.astype(np.float64)
    * input_scale
    * weight_scales.reshape(1, -1, 1, 1)
)

error = np.abs(
    y_fp32.astype(np.float64) - output_dequant
)

mae = float(error.mean())
max_error = float(error.max())
rmse = float(np.sqrt(np.mean(error ** 2)))

np.savez_compressed(
    REFERENCE_DIR / "conv0_int32_verified.npz",
    input_int8=x_int8,
    weights_int8=w_int8,
    bias_int32=b_int32,
    accumulator_int32=accumulator_int32,
    output_int32=output_int32,
    output_dequant=output_dequant.astype(np.float32),
    input_scale=np.float32(input_scale),
    weight_scales=weight_scales.astype(np.float32),
)

print(f"Input shape: {x_int8.shape}")
print(f"Weight shape: {w_int8.shape}")
print(f"Accumulator shape: {accumulator_int32.shape}")
print(f"Accumulator minimum: {accumulator_int32.min()}")
print(f"Accumulator maximum: {accumulator_int32.max()}")
print(f"Output INT32 minimum: {output_int32.min()}")
print(f"Output INT32 maximum: {output_int32.max()}")
print(f"Mean absolute error: {mae:.8f}")
print(f"Maximum absolute error: {max_error:.8f}")
print(f"Root mean squared error: {rmse:.8f}")
print("Saved: results/fpga_reference/conv0_int32_verified.npz")
