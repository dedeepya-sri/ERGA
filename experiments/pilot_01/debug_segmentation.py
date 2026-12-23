
from pathlib import Path
import sys
import cv2

# Project paths
ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"

# Allow importing the existing backend services
sys.path.insert(0, str(BACKEND))

from services.ocr_preprocess import preprocess_image
from services.ocr_trocr import segment_lines


# Images to inspect
IMAGE_IDS = ["S002", "S005", "S009", "S012"]

RAW_DIR = ROOT / "experiments" / "pilot_01" / "data" / "raw"
OUTPUT_DIR = (
    ROOT / "experiments" / "pilot_01" / "results"
    / "segmentation_debug"
)

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

for image_id in IMAGE_IDS:
    print(f"\nProcessing {image_id}...")

    image_path = RAW_DIR / f"{image_id}.jpeg"
    image = cv2.imread(str(image_path))

    if image is None:
        print(f"ERROR: Could not read {image_path}")
        continue

    # Use the exact preprocessing used by TrOCR
    binary = preprocess_image(image)

    # Use the existing segmentation function without modification
    line_boxes = segment_lines(binary)

    # Create an output folder for this image
    image_output = OUTPUT_DIR / image_id
    crops_dir = image_output / "crops"
    crops_dir.mkdir(parents=True, exist_ok=True)

    # Save the complete preprocessed binary page
    cv2.imwrite(
        str(image_output / "preprocessed.png"),
        binary
    )

    # Convert binary page to BGR for drawing rectangles
    annotated = cv2.cvtColor(binary, cv2.COLOR_GRAY2BGR)

    metadata = []

    for index, line in enumerate(line_boxes, start=1):
        bbox = line["bbox"]

        left = bbox["left"]
        top = bbox["top"]
        width = bbox["width"]
        height = bbox["height"]

        right = left + width
        bottom = top + height

        # Extract the exact crop passed to TrOCR
        crop = binary[top:bottom, left:right]

        if crop.size == 0:
            print(f"  Line {index}: empty crop, skipped")
            continue

        crop_name = f"line_{index:02d}.png"
        crop_path = crops_dir / crop_name

        cv2.imwrite(str(crop_path), crop)

        # Draw detected bounding box
        cv2.rectangle(
            annotated,
            (left, top),
            (right - 1, bottom - 1),
            (0, 180, 0),
            3
        )

        # Label each detected region
        cv2.putText(
            annotated,
            str(index),
            (10, max(25, top + 25)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.8,
            (0, 0, 255),
            2
        )

        metadata.append(
            f"Line {index}: {crop_name}, "
            f"left={left}, top={top}, "
            f"width={width}, height={height}"
        )

    # Save annotated page
    cv2.imwrite(
        str(image_output / "detected_regions.png"),
        annotated
    )

    # Save bounding-box details
    with open(
        image_output / "metadata.txt",
        "w",
        encoding="utf-8"
    ) as file:
        file.write(f"Image: {image_id}\n")
        file.write(f"Detected segments: {len(line_boxes)}\n\n")
        file.write("\n".join(metadata))

    print(f"  Detected segments: {len(line_boxes)}")
    print(f"  Saved to: {image_output}")

print("\nSegmentation debugging completed.")
print(f"Output directory: {OUTPUT_DIR}")
