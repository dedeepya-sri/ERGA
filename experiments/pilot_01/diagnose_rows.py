
from pathlib import Path
import sys
import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from services.ocr_preprocess import preprocess_image
from services.ocr_trocr import segment_lines

for image_id in ["S002", "S005", "S009", "S012"]:
    print(f"\n{'=' * 55}")
    print(f"Image: {image_id}")

    image_path = (
        ROOT / "experiments" / "pilot_01"
        / "data" / "raw" / f"{image_id}.jpeg"
    )

    image = cv2.imread(str(image_path))
    binary = preprocess_image(image)

    h, w = binary.shape
    row_counts = (binary < 128).sum(axis=1)

    threshold = max(1, int(0.002 * w))
    is_text_row = row_counts > threshold

    # Identify every continuous blank-row gap
    gaps = []
    start = None

    for y, is_text in enumerate(is_text_row):
        if not is_text and start is None:
            start = y
        elif is_text and start is not None:
            gaps.append((start, y - 1, y - start))
            start = None

    if start is not None:
        gaps.append((start, h - 1, h - start))

    print(f"Dimensions: {w} x {h}")
    print(f"Threshold: {threshold}")
    print(f"Total blank rows: {int((~is_text_row).sum())}")
    print(f"Number of blank gaps: {len(gaps)}")

    for gap in gaps:
        print(f"  Rows {gap[0]}-{gap[1]}: {gap[2]} rows")

    # Independently inspect the actual segmentation result
    boxes = segment_lines(binary)

    print(f"\nSegments returned by segment_lines(): {len(boxes)}")

    for i, box in enumerate(boxes, start=1):
        print(f"  Segment {i}: {box['bbox']}")
