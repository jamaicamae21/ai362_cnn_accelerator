
from pathlib import Path
from collections import Counter

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"

print("Dataset directories:")
for folder in sorted(DATA_DIR.iterdir()):
    if folder.is_dir():
        print(folder.relative_to(ROOT))

label_files = list(DATA_DIR.rglob("*.txt"))

class_counts = Counter()
objects_per_image = Counter()
empty_files = 0
invalid_lines = []

for file in label_files:
    if file.name.lower() in {"classes.txt"}:
        continue

    lines = [
        line.strip()
        for line in file.read_text(
            encoding="utf-8"
        ).splitlines()
        if line.strip()
    ]

    if not lines:
        empty_files += 1

    objects_per_image[len(lines)] += 1

    for line in lines:
        values = line.split()

        try:
            class_id = int(values[0])
            class_counts[class_id] += 1
        except (ValueError, IndexError):
            invalid_lines.append(str(file))

print(f"Label files found: {len(label_files)}")
print(f"Empty label files: {empty_files}")
print(f"Class distribution: {dict(class_counts)}")
print(f"Objects per image: {dict(objects_per_image)}")
print(f"Invalid label lines: {len(invalid_lines)}")
