
from pathlib import Path
import json

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
REFERENCE_DIR = ROOT / "results" / "fpga_reference"
OUTPUT_DIR = REFERENCE_DIR / "rtl_vectors"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

data = np.load(REFERENCE_DIR / "conv0_int32_verified.npz")

# Select a compact test configuration.
input_height = 7
input_width = 7
output_channels = 2

x = data["input_int8"][
    :, :, :input_height, :input_width
].copy()

w = data["weights_int8"][
    :output_channels
].copy()

b = data["bias_int32"][
    :output_channels
].copy()

# Compute an independent integer convolution reference.
# Input layout: NCHW
# Weight layout: OIHW
stride = 2
padding = 1
kernel_size = 3

x_padded = np.pad(
    x.astype(np.int32),
    ((0, 0), (0, 0),
     (padding, padding), (padding, padding)),
    mode="constant",
)

out_h = (
    input_height + 2 * padding - kernel_size
) // stride + 1

out_w = (
    input_width + 2 * padding - kernel_size
) // stride + 1

accumulator = np.zeros(
    (1, output_channels, out_h, out_w),
    dtype=np.int32,
)

for oc in range(output_channels):
    for oy in range(out_h):
        for ox in range(out_w):
            total = 0

            for ic in range(x.shape[1]):
                for ky in range(kernel_size):
                    for kx in range(kernel_size):
                        iy = oy * stride + ky
                        ix = ox * stride + kx

                        total += (
                            int(x_padded[0, ic, iy, ix])
                            * int(w[oc, ic, ky, kx])
                        )

            accumulator[0, oc, oy, ox] = total

output = accumulator.astype(np.int64) + b.reshape(
    1, output_channels, 1, 1
)

assert output.min() >= np.iinfo(np.int32).min
assert output.max() <= np.iinfo(np.int32).max

output = output.astype(np.int32)

np.savez_compressed(
    OUTPUT_DIR / "conv0_small_test.npz",
    input_int8=x,
    weights_int8=w,
    bias_int32=b,
    accumulator_int32=accumulator,
    output_int32=output,
)

# Hexadecimal memory files for RTL testbenches.
# Signed values are stored in two's complement.
def save_hex(path, array, bits):
    mask = (1 << bits) - 1
    digits = bits // 4

    with open(path, "w", encoding="utf-8") as f:
        for value in array.flatten():
            encoded = int(value) & mask
            f.write(f"{encoded:0{digits}x}\n")

save_hex(OUTPUT_DIR / "input_int8.mem", x, 8)
save_hex(OUTPUT_DIR / "weights_int8.mem", w, 8)
save_hex(OUTPUT_DIR / "bias_int32.mem", b, 32)
save_hex(
    OUTPUT_DIR / "golden_accumulator_int32.mem",
    accumulator,
    32,
)
save_hex(
    OUTPUT_DIR / "golden_output_int32.mem",
    output,
    32,
)

metadata = {
    "input_shape": list(x.shape),
    "weight_shape": list(w.shape),
    "output_shape": list(output.shape),
    "stride": stride,
    "padding": padding,
    "kernel_size": kernel_size,
    "input_layout": "NCHW",
    "weight_layout": "OIHW",
    "flatten_order": "C",
    "input_bits": 8,
    "weight_bits": 8,
    "accumulator_bits": 32,
}

with open(
    OUTPUT_DIR / "metadata.json",
    "w",
    encoding="utf-8",
) as f:
    json.dump(metadata, f, indent=2)

print(f"Input shape: {x.shape}")
print(f"Weight shape: {w.shape}")
print(f"Accumulator shape: {accumulator.shape}")
print(f"Output shape: {output.shape}")
print(f"Saved RTL vectors to: {OUTPUT_DIR}")
