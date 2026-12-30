
"""
ERGA Pilot 01 - Baseline grading experiment.

Grades the 15 typed reference transcripts using the existing ERGA
TF-IDF + lexical pipeline, then compares predictions against
provisional criterion annotations.

This script uses an isolated SQLite database. It does not modify
the production database or production model configuration.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from collections import defaultdict

# ---------------------------------------------------------
# 1. Paths and isolated environment
# ---------------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parents[2]
PILOT_DIR = PROJECT_ROOT / "experiments" / "pilot_01"
GROUND_TRUTH_DIR = PILOT_DIR / "data" / "ground_truth"
RUBRIC_DIR = PILOT_DIR / "rubrics"
RESULTS_DIR = PILOT_DIR / "results"

RESULTS_DIR.mkdir(parents=True, exist_ok=True)

DATABASE_PATH = RESULTS_DIR / "pilot01_baseline.db"

# Set environment variables BEFORE importing ERGA modules.
os.environ["DATABASE_URL"] = (
    "sqlite:///" + DATABASE_PATH.resolve().as_posix()
)
os.environ["ERGA_CONFIG_PATH"] = str(
    PROJECT_ROOT / "backend" / "config" / "model_config.yaml"
)

# Allow imports from backend/.
sys.path.insert(0, str(PROJECT_ROOT / "backend"))

# ---------------------------------------------------------
# 2. Import the existing ERGA implementation
# ---------------------------------------------------------

from database.db import Base, engine, SessionLocal
from database.models import (
    Assessment,
    Question,
    RubricCriterion,
    Submission,
    ExtractedAnswer,
)
from services.grading_pipeline import grade_submission
from config.settings import config

from sklearn.metrics import (
    accuracy_score,
    precision_recall_fscore_support,
    confusion_matrix,
    mean_absolute_error,
    mean_squared_error,
    cohen_kappa_score,
)

# ---------------------------------------------------------
# 3. Load experiment files
# ---------------------------------------------------------

def load_json(path: Path) -> dict:
    with open(path, "r", encoding="utf-8") as file:
        return json.load(file)


question_data = load_json(GROUND_TRUTH_DIR / "question.json")
reference_data = load_json(GROUND_TRUTH_DIR / "reference_answers.json")
rubric_data = load_json(RUBRIC_DIR / "rubric.json")
annotation_data = load_json(
    GROUND_TRUTH_DIR / "criterion_annotations.json"
)

# ---------------------------------------------------------
# 4. Validate input consistency
# ---------------------------------------------------------

assert len(reference_data["responses"]) == 15, (
    "Expected exactly 15 reference responses."
)

assert len(rubric_data["criteria"]) == 5, (
    "Expected exactly 5 rubric criteria."
)

assert len(annotation_data["annotations"]) == 75, (
    "Expected exactly 75 criterion annotations."
)

reference_ids = {
    response["response_id"]
    for response in reference_data["responses"]
}

annotation_ids = {
    item["response_id"]
    for item in annotation_data["annotations"]
}

assert reference_ids == annotation_ids, (
    "Reference response IDs and annotation IDs do not match."
)

assert annotation_data["annotation_status"] == (
    "provisional_model_generated_not_faculty_validated"
), "Unexpected annotation status."

# Map (student ID, criterion ID) -> provisional score.
reference_scores = {
    (item["response_id"], item["criterion_id"]): item["score"]
    for item in annotation_data["annotations"]
}

# ---------------------------------------------------------
# 5. Create isolated experiment database
# ---------------------------------------------------------

Base.metadata.create_all(bind=engine)

session = SessionLocal()

try:
    # Create one assessment and one question.
    assessment = Assessment(
        name="ERGA Pilot 01 - Newton's Second Law",
        subject="Physics",
    )
    session.add(assessment)
    session.flush()

    question = Question(
        assessment_id=assessment.id,
        question_text=question_data["question"],
        max_marks=rubric_data["total_marks"],
    )
    session.add(question)
    session.flush()

    # Create rubric criteria and retain their database IDs.
    criterion_id_map = {}

    for index, criterion in enumerate(rubric_data["criteria"]):
        db_criterion = RubricCriterion(
            question_id=question.id,
            description=criterion["description"],
            marks=criterion["max_marks"],
            reference_concepts=criterion["expected_concepts"],
            order_index=index,
        )
        session.add(db_criterion)
        session.flush()

        criterion_id_map[db_criterion.id] = criterion["criterion_id"]

    session.commit()

    # -----------------------------------------------------
    # 6. Grade every reference response
    # -----------------------------------------------------

    all_results = []

    for response in reference_data["responses"]:
        response_id = response["response_id"]

        submission = Submission(
            question_id=question.id,
            student_identifier=response_id,
            input_type="typed",
        )
        session.add(submission)
        session.flush()

        extracted_answer = ExtractedAnswer(
            submission_id=submission.id,
            text=response["text"],
            recognition_confidence=1.0,
            manually_corrected=False,
            engine="typed-reference-transcript",
        )
        session.add(extracted_answer)
        session.commit()

        # Run the actual ERGA grading pipeline.
        grade_submission(session, submission, config)

        predicted_criteria = []

        for result in submission.criterion_results:
            criterion_code = criterion_id_map[result.criterion_id]

            predicted_criteria.append({
                "criterion_id": criterion_code,
                "predicted_status": result.status,
                "predicted_marks": result.marks,
                "max_marks": result.max_marks,
                "composite_score": result.composite_score,
                "grading_confidence": result.grading_confidence,
                "missing_concepts": result.missing_concepts,
                "evidence": [
                    evidence.text for evidence in result.evidence
                ],
                "reference_score": reference_scores[
                    (response_id, criterion_code)
                ],
            })

        predicted_criteria.sort(
            key=lambda item: item["criterion_id"]
        )

        predicted_total = round(
            sum(item["predicted_marks"] for item in predicted_criteria),
            2,
        )

        reference_total = sum(
            item["reference_score"] for item in predicted_criteria
        )

        all_results.append({
            "response_id": response_id,
            "predicted_total_marks": predicted_total,
            "provisional_reference_total": reference_total,
            "criteria": predicted_criteria,
        })

        print(
            f"{response_id}: "
            f"ERGA = {predicted_total}/10 | "
            f"Provisional reference = {reference_total}/10"
        )

    # -----------------------------------------------------
    # 7. Calculate evaluation metrics
    # -----------------------------------------------------

    y_true = []
    y_pred = []
    true_marks = []
    predicted_marks = []

    for response_result in all_results:
        for criterion in response_result["criteria"]:
            true_score = criterion["reference_score"]

            status_to_score = {
                "not_supported": 0,
                "partially_supported": 1,
                "supported": 2,
            }

            predicted_score = status_to_score[
                criterion["predicted_status"]
            ]

            y_true.append(true_score)
            y_pred.append(predicted_score)

            true_marks.append(float(true_score))
            predicted_marks.append(float(criterion["predicted_marks"]))

    precision, recall, f1, _ = precision_recall_fscore_support(
        y_true,
        y_pred,
        labels=[0, 1, 2],
        average="macro",
        zero_division=0,
    )

    criterion_metrics = {
        "accuracy": accuracy_score(y_true, y_pred),
        "macro_precision": precision,
        "macro_recall": recall,
        "macro_f1": f1,
        "quadratic_weighted_kappa": cohen_kappa_score(
            y_true, y_pred, weights="quadratic"
        ),
        "confusion_matrix_labels": [0, 1, 2],
        "confusion_matrix": confusion_matrix(
            y_true, y_pred, labels=[0, 1, 2]
        ).tolist(),
        "criterion_mark_mae": mean_absolute_error(
            true_marks, predicted_marks
        ),
        "criterion_mark_rmse": mean_squared_error(
            true_marks, predicted_marks
        ) ** 0.5,
    }

    reference_totals = [
        item["provisional_reference_total"] for item in all_results
    ]
    predicted_totals = [
        item["predicted_total_marks"] for item in all_results
    ]

    total_mark_metrics = {
        "mae": mean_absolute_error(
            reference_totals, predicted_totals
        ),
        "rmse": mean_squared_error(
            reference_totals, predicted_totals
        ) ** 0.5,
    }

    output = {
        "experiment": "ERGA Pilot 01 - Baseline Grading",
        "annotation_status": annotation_data["annotation_status"],
        "input_type": "typed_reference_transcripts",
        "embedding_engine": config.embedding.engine,
        "nli_engine": config.nli.engine,
        "scoring_mode": config.scoring.mode,
        "responses_evaluated": len(all_results),
        "criterion_predictions": len(y_true),
        "criterion_metrics": criterion_metrics,
        "total_mark_metrics": total_mark_metrics,
        "student_results": all_results,
    }

    output_path = RESULTS_DIR / "baseline_evaluation.json"

    with open(output_path, "w", encoding="utf-8") as file:
        json.dump(output, file, indent=2, ensure_ascii=False)

    # -----------------------------------------------------
    # 8. Print summary
    # -----------------------------------------------------

    print("\n========== BASELINE EVALUATION ==========")
    print(f"Responses evaluated: {len(all_results)}")
    print(f"Criterion predictions: {len(y_true)}")
    print(f"Accuracy: {criterion_metrics['accuracy']:.4f}")
    print(f"Macro F1: {criterion_metrics['macro_f1']:.4f}")
    print(
        "Quadratic Weighted Kappa: "
        f"{criterion_metrics['quadratic_weighted_kappa']:.4f}"
    )
    print(
        "Criterion mark MAE: "
        f"{criterion_metrics['criterion_mark_mae']:.4f}"
    )
    print(
        "Total mark MAE: "
        f"{total_mark_metrics['mae']:.4f}"
    )
    print(f"\nDetailed results saved to:\n{output_path}")
    print(f"Isolated database:\n{DATABASE_PATH}")

finally:
    session.close()
