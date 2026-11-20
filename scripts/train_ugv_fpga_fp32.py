
from pathlib import Path
import random
import sys

import numpy as np
import pandas as pd
import torch

from torch.utils.data import DataLoader

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.data.ugv_dataset import UGVDataset
from src.models.ugv_cnn_fpga import UGVCNNFPGA
from src.training.train import train_model


SEED = 42
random.seed(SEED)
np.random.seed(SEED)
torch.manual_seed(SEED)

torch.set_num_threads(4)

DEVICE = torch.device("cpu")

MANIFEST = (
    ROOT / "results" / "dataset_analysis"
    / "ugv_grouped_split_manifest.csv"
)

MODEL_DIR = ROOT / "models"
RESULTS_DIR = ROOT / "results" / "training"

MODEL_DIR.mkdir(parents=True, exist_ok=True)
RESULTS_DIR.mkdir(parents=True, exist_ok=True)

# Load images at the FPGA-oriented resolution.
train_dataset = UGVDataset(
    MANIFEST,
    split="train",
    image_size=32,
)

valid_dataset = UGVDataset(
    MANIFEST,
    split="valid",
    image_size=32,
)

train_loader = DataLoader(
    train_dataset,
    batch_size=32,
    shuffle=True,
    num_workers=0,
)

valid_loader = DataLoader(
    valid_dataset,
    batch_size=32,
    shuffle=False,
    num_workers=0,
)

# Calculate class weights using training labels only.
manifest_df = pd.read_csv(MANIFEST)
train_labels = manifest_df.loc[
    manifest_df["split"] == "train",
    "label",
].to_numpy(dtype=np.int64)

counts = np.bincount(train_labels, minlength=2)

if np.any(counts == 0):
    raise ValueError("Both classes must exist in training.")

weights = len(train_labels) / (2.0 * counts)

class_weights = torch.tensor(
    weights,
    dtype=torch.float32,
    device=DEVICE,
)

print("Training class counts:", counts.tolist())
print("Class weights:", weights.tolist())

model = UGVCNNFPGA().to(DEVICE)

criterion = torch.nn.CrossEntropyLoss(
    weight=class_weights,
)

optimizer = torch.optim.Adam(
    model.parameters(),
    lr=0.001,
)

model, history = train_model(
    model=model,
    train_loader=train_loader,
    valid_loader=valid_loader,
    criterion=criterion,
    optimizer=optimizer,
    device=DEVICE,
    epochs=20,
    patience=5,
)

model_path = MODEL_DIR / "ugv_cnn_fpga_fp32.pth"
torch.save(model.state_dict(), model_path)

history_path = (
    RESULTS_DIR / "ugv_fpga_fp32_history.csv"
)
pd.DataFrame(history).to_csv(history_path, index=False)

print(f"Model saved: {model_path}")
print(f"Training history saved: {history_path}")
