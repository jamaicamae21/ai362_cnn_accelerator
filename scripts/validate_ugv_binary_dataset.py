
from pathlib import Path
from collections import Counter

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp"}

total_counts = Counter()

for split in ["train", "valid", "test"]:
    image_dir = DATA_DIR / split / "images"
    label_dir = DATA_DIR / split / "labels"

    counts = Counter()
    annotation_lengths = Counter()
    invalid_examples = []

    images = sorted(
        p for p in image_dir.iterdir()
        if p.suffix.lower() in IMAGE_EXTENSIONS
    )

    for image_path in images:
        label_path = label_dir / f"{image_path.stem}.txt"

        if not label_path.exists():
            counts["missing"] += 1
            continue

        lines = [
            line.strip()
            for line in label_path.read_text(
                encoding="utf-8"
            ).splitlines()
            if line.strip()
        ]

        if not lines:
            counts["empty"] += 1
            continue

        valid = True

        for line in lines:
            values = line.split()
            annotation_lengths[len(values)] += 1

            try:
                class_id = int(values[0])
                coords = [float(v) for v in values[1:]]

                is_bbox = len(coords) == 4
                is_polygon = (
                    len(coords) >= 6
                    and len(coords) % 2 == 0
                )

                if class_id != 0:
                    valid = False

                if not (is_bbox or is_polygon):
                    valid = False

                if not all(
                    0 <= value <= 1
                    for value in coords
                ):
                    valid = False

            except (ValueError, IndexError):
                valid = False

        if valid:
            counts["positive"] += 1
        else:
            counts["invalid"] += 1
            invalid_examples.append(image_path.name)

    total_counts.update(counts)

    print(f"{split.upper()}")
    print(f"  Images: {len(images)}")
    print(f"  Valid UGV annotations: {counts['positive']}")
    print(f"  Empty annotations: {counts['empty']}")
    print(f"  Missing labels: {counts['missing']}")
    print(f"  Invalid annotations: {counts['invalid']}")
    print(
        f"  Annotation lengths: "
        f"{dict(annotation_lengths.most_common(10))}"
    )

    if invalid_examples:
        print(
            f"  Invalid examples: "
            f"{invalid_examples[:5]}"
        )

print("TOTAL")
print(f"  Valid UGV annotations: {total_counts['positive']}")
print(f"  Empty annotations: {total_counts['empty']}")
print(f"  Missing labels: {total_counts['missing']}")
print(f"  Invalid annotations: {total_counts['invalid']}")
