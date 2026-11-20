
from pathlib import Path
import sys

import torch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.models.ugv_cnn import UGVCNN


model = UGVCNN()
model.eval()

# Simulate one batch of 64x64 RGB images.
x = torch.randn(16, 3, 64, 64)

with torch.no_grad():
    logits = model(x)

parameter_count = sum(
    parameter.numel()
    for parameter in model.parameters()
)

print("Input shape:", tuple(x.shape))
print("Output shape:", tuple(logits.shape))
print("Trainable parameters:", parameter_count)

assert logits.shape == (16, 2)
assert torch.isfinite(logits).all()

print("Model forward pass: PASS")
