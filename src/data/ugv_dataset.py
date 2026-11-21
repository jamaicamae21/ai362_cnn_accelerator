
from pathlib import Path

import numpy as np
import pandas as pd
import torch

from PIL import Image
from torch.utils.data import Dataset


class UGVDataset(Dataset):
    def __init__(
        self,
        manifest_path,
        split,
        image_size=64,
        transform=None,
    ):
        self.manifest_path = Path(manifest_path)
        self.root = self.manifest_path.parents[2]

        df = pd.read_csv(self.manifest_path)
        self.samples = (
            df[df["split"] == split]
            .reset_index(drop=True)
        )

        if self.samples.empty:
            raise ValueError(f"No images for split: {split}")

        self.image_size = image_size
        self.transform = transform

    def __len__(self):
        return len(self.samples)

    def __getitem__(self, index):
        row = self.samples.iloc[index]

        image_path = self.root / row["image_path"]

        with Image.open(image_path) as image:
            image = image.convert("RGB")
            image = image.resize(
                (self.image_size, self.image_size),
                Image.Resampling.BILINEAR,
            )
            image = np.asarray(
                image,
                dtype=np.float32,
            ) / 255.0

        image = torch.from_numpy(
            image.transpose(2, 0, 1).copy()
        )

        label = torch.tensor(
            int(row["label"]),
            dtype=torch.long,
        )

        if self.transform is not None:
            image = self.transform(image)

        return image, label
