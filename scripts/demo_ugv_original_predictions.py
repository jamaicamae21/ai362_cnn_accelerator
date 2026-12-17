"""Visualize real FP32 predictions with original images and CNN inputs."""
from pathlib import Path
import sys
import argparse
import numpy as np
import pandas as pd
import torch
import matplotlib.pyplot as plt
from PIL import Image
from torch.utils.data import DataLoader

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.data.ugv_dataset import UGVDataset
from src.models.ugv_cnn import UGVCNN

NAMES = ['UGV Absent', 'UGV Present']
MANIFEST = ROOT / 'results/dataset_analysis/ugv_grouped_split_manifest.csv'
MODEL = ROOT / 'models/ugv_cnn_fp32.pth'


def evaluate(model, split, count):
    dataset = UGVDataset(MANIFEST, split=split, image_size=64)
    out = ROOT / 'results/sample_predictions_original' / split
    out.mkdir(parents=True, exist_ok=True)
    records, tensors = [], []
    with torch.inference_mode():
        for images, labels in DataLoader(dataset, batch_size=32, shuffle=False, num_workers=0):
            probs = model(images).softmax(dim=1).cpu().numpy()
            for image, label, p in zip(images, labels, probs):
                i = len(records)
                pred = int(p.argmax())
                records.append(dict(index=i, split=split, image_path=dataset.samples.iloc[i]['image_path'], ground_truth=int(label), prediction=pred, correct=pred==int(label), confidence=float(p[pred]), p_absent=float(p[0]), p_present=float(p[1])))
                tensors.append(image.cpu().permute(1,2,0).numpy())
    df = pd.DataFrame(records)
    df.to_csv(out/'fp32_predictions.csv', index=False)
    print(f'{split}: {len(df)} images, accuracy {df.correct.mean():.4%}')
    print(pd.crosstab(df.ground_truth, df.prediction).reindex(index=[0,1],columns=[0,1],fill_value=0))
    rng = np.random.default_rng(42)
    selected = []
    for label in (0,1):
        for correct in (True,False):
            group = df[(df.ground_truth==label)&(df.correct==correct)]
            category = ('correct_' if correct else 'misclassified_') + ('absent' if label==0 else 'present')
            if group.empty:
                print(f'{category}: no samples; skipped')
                continue
            ids = rng.choice(group.index.to_numpy(), size=min(count,len(group)), replace=False)
            fig, axes = plt.subplots(len(ids), 2, figsize=(12,3.7*len(ids)), squeeze=False, layout='constrained')
            fig.suptitle(f'{split.upper()} | {category.replace("_", " ").title()} | FP32 CPU inference', fontsize=15, fontweight='bold')
            for row,i in enumerate(ids):
                r = df.loc[i]
                with Image.open(dataset.root / r.image_path) as im:
                    original = im.convert('RGB')
                    w,h = original.size
                    axes[row,0].imshow(original)
                axes[row,0].set_title(f'Sample {i} | Original ({w} × {h})\nTrue: {NAMES[int(r.ground_truth)]}', fontsize=11)
                axes[row,1].imshow(np.clip(tensors[i],0,1), interpolation='nearest')
                axes[row,1].set_title(f'CNN input (64 × 64) | {"CORRECT" if correct else "INCORRECT"}\nPred: {NAMES[int(r.prediction)]} | Softmax: {r.confidence:.2%}', color='#166534' if correct else '#b91c1c', fontsize=11)
                for ax in axes[row]: ax.axis('off')
                selected.append(dict(r, category=category))
            fig.savefig(out/f'{category}.png',dpi=200,bbox_inches='tight')
            plt.close(fig)
            print(f'Saved {out/category}.png')
    pd.DataFrame(selected).to_csv(out/'selected_samples.csv',index=False)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--split', choices=['valid','test','both'], default='both')
    parser.add_argument('--samples', type=int, default=3)
    args=parser.parse_args()
    if args.samples < 1: parser.error('--samples must be positive')
    model=UGVCNN().cpu()
    model.load_state_dict(torch.load(MODEL,map_location='cpu',weights_only=True))
    model.eval()
    for split in (['valid','test'] if args.split=='both' else [args.split]):
        evaluate(model,split,args.samples)

if __name__=='__main__':
    main()
