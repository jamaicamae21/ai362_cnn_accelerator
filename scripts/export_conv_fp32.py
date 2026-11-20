
from pathlib import Path

import numpy as np
import torch
from ultralytics import YOLO

ROOT = Path(__file__).resolve().parents[1]
MODEL_PATH = ROOT / "src" / "models" / "best.pt"
OUTPUT_DIR = ROOT / "results" / "fpga_reference"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

model = YOLO(str(MODEL_PATH))
model.model.eval()

# Select the first YOLOv8n-seg convolution block.
block = model.model.model[0]
conv = block.conv

# Extract FP32 weights and bias, if present.
weights = conv.weight.detach().cpu().numpy()
bias = (
    conv.bias.detach().cpu().numpy()
    if conv.bias is not None
    else np.zeros(conv.out_channels, dtype=np.float32)
)

# Use a deterministic test input for initial verification.
torch.manual_seed(42)
x = torch.rand(1, 3, 640, 640, dtype=torch.float32)

with torch.no_grad():
    conv_output = conv(x)

np.savez_compressed(
    OUTPUT_DIR / "conv0_fp32_reference.npz",
    input=x.numpy(),
    weights=weights,
    bias=bias,
    output=conv_output.numpy(),
)

print(f"Input shape: {tuple(x.shape)}")
print(f"Weight shape: {weights.shape}")
print(f"Output shape: {tuple(conv_output.shape)}")
print(f"Saved: {OUTPUT_DIR / 'conv0_fp32_reference.npz'}")
