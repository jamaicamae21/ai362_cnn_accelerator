
from pathlib import Path
import sys

import torch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.models.ugv_cnn_fpga import UGVCNNFPGA

model = UGVCNNFPGA().eval()
x = torch.randn(1, 3, 32, 32)

with torch.no_grad():
    y = model(x)

print("Input shape:", tuple(x.shape))
print("Output shape:", tuple(y.shape))
print(
    "Trainable parameters:",
    sum(p.numel() for p in model.parameters())
)

assert y.shape == (1, 2)
assert torch.isfinite(y).all()

print("FPGA-oriented model forward pass: PASS")
