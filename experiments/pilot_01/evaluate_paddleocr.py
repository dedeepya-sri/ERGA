
import json
import time
from pathlib import Path

from paddleocr import PaddleOCR
from jiwer import cer, wer


BASE = Path("experiments/pilot_01")
IMAGE_DIR = BASE / "data" / "raw"
GROUND_TRUTH = BASE / "data" / "ground_truth" / "reference_answers.json"
OUTPUT_DIR = BASE / "results" / "paddleocr_evaluation"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

# Load reference answers
with open(GROUND_TRUTH, "r", encoding="utf-8") as f:
    reference_data = json.load(f)

references = {
    item["response_id"]: item["text"]
    for item in reference_data["responses"]
}

# Initialize PaddleOCR once
ocr = PaddleOCR(
    use_doc_orientation_classify=False,
    use_doc_unwarping=False,
    use_textline_orientation=False,
    text_det_limit_side_len=1200,
    text_det_limit_type="max"
)

results = []

for response_id, reference_text in references.items():

    image_path = IMAGE_DIR / f"{response_id}.jpeg"

    if not image_path.exists():
        print(f"WARNING: Missing image {image_path}")
        continue

    print("\n" + "=" * 60)
    print("Processing:", response_id)

    start = time.time()
    pages = ocr.predict(str(image_path))
    elapsed = time.time() - start

    extracted_lines = []
    confidence_scores = []

    for page in pages:
        data = page.json

        if callable(data):
            data = data()

        res = data.get("res", data)

        extracted_lines.extend(res.get("rec_texts", []))
        confidence_scores.extend(
            float(score) for score in res.get("rec_scores", [])
        )

    extracted_text = " ".join(extracted_lines)

    # Calculate per-image metrics
    image_cer = cer(reference_text, extracted_text)
    image_wer = wer(reference_text, extracted_text)

    avg_confidence = (
        sum(confidence_scores) / len(confidence_scores)
        if confidence_scores else 0.0
    )

    result = {
        "response_id": response_id,
        "image_dimensions": list(__import__("PIL").Image.open(image_path).size),
        "detected_lines": len(extracted_lines),
        "reference_text": reference_text,
        "extracted_text": extracted_text,
        "cer": image_cer,
        "wer": image_wer,
        "average_confidence": avg_confidence,
        "processing_time_seconds": elapsed
    }

    results.append(result)

    print("Detected lines:", len(extracted_lines))
    print(f"CER: {image_cer:.4f}")
    print(f"WER: {image_wer:.4f}")
    print(f"Average confidence: {avg_confidence:.4f}")
    print(f"Time: {elapsed:.2f} seconds")


# Corpus-level metrics: concatenate all references and hypotheses
all_references = " ".join(
    item["reference_text"] for item in results
)

all_hypotheses = " ".join(
    item["extracted_text"] for item in results
)

corpus_cer = cer(all_references, all_hypotheses)
corpus_wer = wer(all_references, all_hypotheses)

summary = {
    "engine": "PaddleOCR",
    "configuration": {
        "text_det_limit_side_len": 1200,
        "text_det_limit_type": "max"
    },
    "images_processed": len(results),
    "mean_image_cer": (
        sum(item["cer"] for item in results) / len(results)
        if results else 0
    ),
    "mean_image_wer": (
        sum(item["wer"] for item in results) / len(results)
        if results else 0
    ),
    "corpus_cer": corpus_cer,
    "corpus_wer": corpus_wer,
    "total_processing_time_seconds": sum(
        item["processing_time_seconds"] for item in results
    ),
    "mean_processing_time_seconds": (
        sum(item["processing_time_seconds"] for item in results) / len(results)
        if results else 0
    )
}

# Save detailed results
with open(OUTPUT_DIR / "detailed_results.json", "w", encoding="utf-8") as f:
    json.dump(results, f, indent=2, ensure_ascii=False)

# Save summary
with open(OUTPUT_DIR / "summary.json", "w", encoding="utf-8") as f:
    json.dump(summary, f, indent=2, ensure_ascii=False)

print("\n" + "=" * 60)
print("PADDLEOCR EVALUATION SUMMARY")
print("=" * 60)

for key, value in summary.items():
    print(f"{key}: {value}")

print("\nResults saved in:", OUTPUT_DIR)
