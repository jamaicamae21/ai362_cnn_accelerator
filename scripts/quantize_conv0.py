
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F

ROOT = Path(__file__).resolve().parents[1]
INPUT_PATH = ROOT / "results" / "fpga_reference" / "conv0_fp32_reference.npz"
OUTPUT_PATH = ROOT / "results" / "fpga_reference" / "conv0_int8_reference.npz"

data = np.load(INPUT_PATH)

x = data["input"].astype(np.float32)
w = data["weights"].astype(np.float32)
b = data["bias"].astype(np.float32)
y_fp32 = data["output"].astype(np.float32)

# Symmetric INT8 quantization for weights and activations.
def quantize_symmetric(values):
    max_abs = float(np.max(np.abs(values)))
    scale = max(max_abs / 127.0, 1e-12)
    quantized = np.clip(
        np.round(values / scale), -127, 127
    ).astype(np.int8)
    return quantized, scale

x_int8, x_scale = quantize_symmetric(x)
w_int8, w_scale = quantize_symmetric(w)

# Integer accumulation with INT32 arithmetic.
# This is a software reference, not FPGA execution.
x_tensor = torch.from_numpy(x_int8.astype(np.float64))
w_tensor = torch.from_numpy(w_int8.astype(np.float64))

with torch.no_grad():
    y_acc = F.conv2d(
        x_tensor,
        w_tensor,
        bias=None,
        stride=2,
        padding=1,
    ).numpy().astype(np.int32)

# Restore FP32 values and add the original convolution bias.
y_dequant = (
    y_acc.astype(np.float32) * (x_scale * w_scale)
    + b.reshape(1, -1, 1, 1)
)

mae = float(np.mean(np.abs(y_fp32 - y_dequant)))
max_error = float(np.max(np.abs(y_fp32 - y_dequant)))

print(f"Input scale: {x_scale:.10f}")
print(f"Weight scale: {w_scale:.10f}")
print(f"INT32 output shape: {y_acc.shape}")
print(f"Mean absolute error: {mae:.8f}")
print(f"Maximum absolute error: {max_error:.8f}")

np.savez_compressed(
    OUTPUT_PATH,
    input_int8=x_int8,
    weights_int8=w_int8,
    accumulator_int32=y_acc,
    input_scale=np.float32(x_scale),
    weight_scale=np.float32(w_scale),
    bias_fp32=b,
    output_dequant=y_dequant,
    output_fp32=y_fp32,
)

print(f"Saved: {OUTPUT_PATH}")
