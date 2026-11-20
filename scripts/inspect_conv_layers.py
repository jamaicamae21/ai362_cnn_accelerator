
from pathlib import Path

import torch
from ultralytics import YOLO

ROOT = Path(__file__).resolve().parents[1]
MODEL_PATH = ROOT / "src" / "models" / "best.pt"

model = YOLO(str(MODEL_PATH))

print(f"Model: {MODEL_PATH.name}")
print(f"Task: {model.task}")

conv_layers = []

for name, module in model.model.named_modules():
    if isinstance(module, torch.nn.Conv2d):
        conv_layers.append({
            "name": name,
            "in_channels": module.in_channels,
            "out_channels": module.out_channels,
            "kernel": module.kernel_size,
            "stride": module.stride,
            "padding": module.padding,
            "groups": module.groups,
        })

for layer in conv_layers:
    print(
        f"{layer['name']}: "
        f"in={layer['in_channels']}, "
        f"out={layer['out_channels']}, "
        f"kernel={layer['kernel']}, "
        f"stride={layer['stride']}, "
        f"padding={layer['padding']}, "
        f"groups={layer['groups']}"
    )

print(f"Total convolutional layers: {len(conv_layers)}")
