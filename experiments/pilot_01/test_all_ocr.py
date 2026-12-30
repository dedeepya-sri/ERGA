
import json
import sys
import time
from pathlib import Path

import cv2
from jiwer import cer, wer

# Project paths
ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"

sys.path.insert(0, str(BACKEND))

from services.ocr import TesseractOCREngine
from services.ocr_trocr import TrOCREngine
import pytesseract

pytesseract.pytesseract.tesseract_cmd = r"C:\Program Files\Tesseract-OCR\tesseract.exe"


PILOT_DIR = ROOT / "experiments" / "pilot_01"
IMAGE_DIR = PILOT_DIR / "data" / "raw"
REFERENCE_FILE = (
    PILOT_DIR / "data" / "ground_truth" / "reference_answers.json"
)
RESULTS_DIR = PILOT_DIR / "results"

RESULTS_DIR.mkdir(parents=True, exist_ok=True)


def load_references():
    with open(REFERENCE_FILE, "r", encoding="utf-8") as file:
        data = json.load(file)

    return {
        item["response_id"]: item["text"]
        for item in data["responses"]
    }


def extract_text(result):
    return "\n".join(line.text for line in result.lines).strip()


def run_engine(engine_name, engine, references):
    engine_results = []

    print(f"\n{'=' * 60}")
    print(f"Running {engine_name.upper()}")
    print(f"{'=' * 60}")

    for number in range(1, 16):
        response_id = f"S{number:03d}"
        image_name = f"{response_id}.jpeg"
        image_path = IMAGE_DIR / image_name

        print(f"\nProcessing {response_id}...")

        if response_id not in references:
            print(f"ERROR: Reference not found for {response_id}")
            continue

        if not image_path.exists():
            print(f"ERROR: Image not found: {image_path}")
            continue

        image = cv2.imread(str(image_path))

        if image is None:
            print(f"ERROR: Could not read image: {image_path}")
            continue

        reference_text = references[response_id]

        try:
            start_time = time.perf_counter()

            result = engine.recognize(
                image=image.copy(),
                page=1,
                lang="eng",
                psm=6
            )

            elapsed = time.perf_counter() - start_time

            extracted_text = extract_text(result)

            image_cer = cer(reference_text, extracted_text)
            image_wer = wer(reference_text, extracted_text)

            confidence = result.mean_confidence

            record = {
                "response_id": response_id,
                "image": image_name,
                "engine": engine_name,
                "reference_text": reference_text,
                "extracted_text": extracted_text,
                "confidence": float(confidence),
                "time_seconds": round(elapsed, 4),
                "cer": float(image_cer),
                "wer": float(image_wer),
                "status": "success"
            }

            # Save individual OCR output
            output_file = (
                RESULTS_DIR / f"{response_id}_{engine_name}.txt"
            )

            with open(output_file, "w", encoding="utf-8") as file:
                file.write(extracted_text)

            engine_results.append(record)

            print(f"CER        : {image_cer:.4f}")
            print(f"WER        : {image_wer:.4f}")
            print(f"Confidence : {confidence:.4f}")
            print(f"Time       : {elapsed:.2f} seconds")

        except Exception as error:
            print(f"ERROR processing {response_id}: {error}")

            engine_results.append({
                "response_id": response_id,
                "image": image_name,
                "engine": engine_name,
                "status": "failed",
                "error": str(error)
            })

    return engine_results


def calculate_summary(records):
    successful = [
        item for item in records
        if item["status"] == "success"
    ]

    if not successful:
        return {
            "successful_images": 0,
            "failed_images": len(records)
        }

    reference_texts = [
        item["reference_text"] for item in successful
    ]

    extracted_texts = [
        item["extracted_text"] for item in successful
    ]

    return {
        "successful_images": len(successful),
        "failed_images": len(records) - len(successful),

        "mean_image_cer": sum(
            item["cer"] for item in successful
        ) / len(successful),

        "mean_image_wer": sum(
            item["wer"] for item in successful
        ) / len(successful),

        "corpus_cer": float(cer(reference_texts, extracted_texts)),
        "corpus_wer": float(wer(reference_texts, extracted_texts)),

        "mean_confidence": sum(
            item["confidence"] for item in successful
        ) / len(successful),

        "mean_time_seconds": sum(
            item["time_seconds"] for item in successful
        ) / len(successful),

        "total_time_seconds": sum(
            item["time_seconds"] for item in successful
        )
    }


def main():
    references = load_references()

    print(f"References loaded: {len(references)}")
    print(f"Image folder: {IMAGE_DIR}")

    # Create each engine only once.
    tesseract_engine = TesseractOCREngine()
    trocr_engine = TrOCREngine()

    tesseract_results = run_engine(
        "tesseract", tesseract_engine, references
    )

    trocr_results = run_engine(
        "trocr", trocr_engine, references
    )

    report = {
        "experiment": "ERGA 15-image handwriting OCR comparison",
        "reference_type": "original_typed_answers",
        "tesseract": {
            "summary": calculate_summary(tesseract_results),
            "individual_results": tesseract_results
        },
        "trocr": {
            "summary": calculate_summary(trocr_results),
            "individual_results": trocr_results
        },
        "notes": [
            "Mean image CER/WER are averages of individual image scores.",
            "Corpus CER/WER are calculated across all successful images.",
            "Confidence values are engine-specific and not directly comparable.",
            "The first TrOCR call may include model-loading time.",
            "These prepared answers are exploratory data, not independent natural student responses."
        ]
    }

    report_path = RESULTS_DIR / "all_ocr_metrics.json"

    with open(report_path, "w", encoding="utf-8") as file:
        json.dump(report, file, indent=2, ensure_ascii=False)

    print("\n" + "=" * 60)
    print("FINAL OCR COMPARISON")
    print("=" * 60)

    for engine_name in ["tesseract", "trocr"]:
        summary = report[engine_name]["summary"]

        print(f"\n{engine_name.upper()}")
        print(f"Successful images : {summary['successful_images']}")
        print(f"Failed images     : {summary['failed_images']}")

        if summary["successful_images"] > 0:
            print(f"Mean image CER    : {summary['mean_image_cer']:.4f}")
            print(f"Mean image WER    : {summary['mean_image_wer']:.4f}")
            print(f"Corpus CER        : {summary['corpus_cer']:.4f}")
            print(f"Corpus WER        : {summary['corpus_wer']:.4f}")
            print(f"Mean confidence   : {summary['mean_confidence']:.4f}")
            print(f"Mean time         : {summary['mean_time_seconds']:.2f}s")

    print(f"\nReport saved to: {report_path}")


if __name__ == "__main__":
    main()
