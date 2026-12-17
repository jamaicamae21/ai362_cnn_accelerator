"""Visualize actual FP32 predictions using the final UGV evaluation pipeline."""
from pathlib import Path
import sys
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import torch
from torch.utils.data import DataLoader

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.data.ugv_dataset import UGVDataset
from src.models.ugv_cnn import UGVCNN

OUTPUT = ROOT / 'results' / 'sample_predictions'
OUTPUT.mkdir(parents=True, exist_ok=True)
CLASSES = ['UGV Absent', 'UGV Present']
dataset = UGVDataset(ROOT / 'results/dataset_analysis/ugv_grouped_split_manifest.csv', split='valid')
loader = DataLoader(dataset, batch_size=32, shuffle=False, num_workers=0)
model = UGVCNN()
model.load_state_dict(torch.load(ROOT / 'models/ugv_cnn_fp32.pth', map_location='cpu', weights_only=True))
model.eval()
images_all, records = [], []
with torch.inference_mode():
    for images, labels in loader:
        logits = model(images)
        probs = logits.softmax(dim=1)
        preds = logits.argmax(dim=1)
        for image, label, pred, prob, logit in zip(images, labels, preds, probs, logits):
            y, p = int(label), int(pred)
            records.append(dict(index=len(records), ground_truth=y, prediction=p,
                                true_class=CLASSES[y], predicted_class=CLASSES[p],
                                p_absent=float(prob[0]), p_present=float(prob[1]),
                                confidence=float(prob[p]), logit_absent=float(logit[0]),
                                logit_present=float(logit[1]), correct=y == p))
            images_all.append(image.cpu().numpy())
df = pd.DataFrame(records)
df.to_csv(OUTPUT / 'fp32_predictions.csv', index=False)
print(f'Validation: {len(df)} images; accuracy: {df.correct.mean():.4%}')
print(f'CNN input shape: {images_all[0].shape}')
rng = np.random.default_rng(42)
groups = [('correct_absent', 'Correct predictions: UGV Absent', df[df.correct & (df.ground_truth == 0)]),
          ('correct_present', 'Correct predictions: UGV Present', df[df.correct & (df.ground_truth == 1)]),
          ('misclassified', 'Misclassified validation samples', df[~df.correct])]
selected_records = []
for name, title, group in groups:
    if group.empty:
        continue
    ids = rng.choice(group.index.to_numpy(), size=min(6, len(group)), replace=False)
    selected_records.extend(ids.tolist())
    fig, axes = plt.subplots(2, 3, figsize=(12, 8))
    for ax in axes.flat:
        ax.axis('off')
    for ax, idx in zip(axes.flat, ids):
        r = df.loc[idx]
        image = images_all[idx].transpose(1, 2, 0)
        # Display the actual model input; clipping assumes RGB values in [0,1].
        ax.imshow(np.clip(image, 0, 1), interpolation='nearest')
        ax.set_title(f"Sample {idx} | {'CORRECT' if r.correct else 'INCORRECT'}\nTrue: {r.true_class}\nPred: {r.predicted_class}\nSoftmax score: {r.confidence:.2%}", fontsize=10, color='#166534' if r.correct else '#b91c1c')
    fig.suptitle(title + ' — FP32 CPU inference', fontsize=16, fontweight='bold')
    fig.tight_layout(rect=[0, 0, 1, .94])
    for ext in ['png', 'pdf']:
        fig.savefig(OUTPUT / f'{name}.{ext}', dpi=300, bbox_inches='tight')
    plt.close(fig)
    print(f'Saved: {name}.png and {name}.pdf')
df.loc[selected_records].to_csv(OUTPUT / 'selected_samples.csv', index=False)
print(f'All outputs: {OUTPUT}')
