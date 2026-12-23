
import json
import sys
import time
from pathlib import Path

import cv2
import jiwer

# Project paths
PROJECT_ROOT = Path(__file__).resolve().parents[2]
PILOT_DIR = PROJECT_ROOT / "experiments" / "pilot_01"

IMAGE_PATH = PILOT_DIR / "data" / "raw" / "S001.jpeg"
REFERENCE_PATH = (
    PILOT_DIR / "data" / "ground_truth" / "reference_answers.json"
)
RESULTS_DIR = PILOT_DIR / "results"

# Make backend services importable
sys.path.insert(0, str(PROJECT_ROOT / "backend"))

from services.ocr import TesseractOCREngine
from services.ocr_trocr import TrOCREngine


def load_reference():
    with open(REFERENCE_PATH, "r", encoding="utf-8") as file:
        data = json.load(file)

    for response in data["responses"]:
        if response["response_id"] == "S001":
            return response["text"]

    raise ValueError("S001 reference answer was not found.")


def run_engine(name, engine, image):
    start = time.perf_counter()

    result = engine.recognize(
        image=image.copy(),
        page=1,
        lang="eng",
        psm=6,
    )

    elapsed = time.perf_counter() - start

    extracted_text = "\n".join(line.text for line in result.lines)

    return {
        "engine": name,
        "text": extracted_text,
        "confidence": result.mean_confidence,
        "time_seconds": round(elapsed, 3),
    }


def main():
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    if not IMAGE_PATH.exists():
        raise FileNotFoundError(f"Image not found: {IMAGE_PATH}")

    reference = load_reference()

    image = cv2.imread(str(IMAGE_PATH))
    if image is None:
        raise ValueError("OpenCV could not read S001.jpeg")

    print("Reference answer loaded.")
    print("Image:", IMAGE_PATH.name)
    print("\nRunning Tesseract...")

    results = []

    engines = [
        ("tesseract", TesseractOCREngine()),
        ("trocr", TrOCREngine()),
    ]

    for name, engine in engines:
        print(f"\nRunning {name}...")

        result = run_engine(name, engine, image)

        result["cer"] = round(
            jiwer.cer(reference, result["text"]), 4
        )
        result["wer"] = round(
            jiwer.wer(reference, result["text"]), 4
        )

        results.append(result)

        print("Extracted text:")
        print(result["text"])
        print("Confidence:", result["confidence"])
        print("Time (seconds):", result["time_seconds"])
        print("CER:", result["cer"])
        print("WER:", result["wer"])

        text_path = RESULTS_DIR / f"S001_{name}.txt"
        text_path.write_text(result["text"], encoding="utf-8")

    report = {
        "response_id": "S001",
        "image": IMAGE_PATH.name,
        "reference_type": "original_typed_answers",
        "reference_text": reference,
        "results": results,
    }

    report_path = RESULTS_DIR / "S001_ocr_metrics.json"
    report_path.write_text(
        json.dumps(report, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    print("\nS001 comparison completed.")
    print("Metrics saved to:", report_path)


if __name__ == "__main__":
    main()
