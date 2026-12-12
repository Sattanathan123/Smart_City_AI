"""
UrbanPulse Phase 2C — Held-Out Test Evaluation for NLP Complaint Classifier
Evaluates the saved model & vectorizer strictly on ML/datasets/processed/complaint_test.csv
and computes overall accuracy, macro precision/recall/F1, per-category report,
per-language breakdown (tamil/tanglish/code_mixed/english), and confusion matrix.
"""

from __future__ import annotations

import json
import os
import joblib
import pandas as pd
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ML_DIR = os.path.abspath(os.path.join(SCRIPT_DIR, ".."))
PROCESSED_DIR = os.path.join(ML_DIR, "datasets", "processed")
NLP_MODEL_DIR = os.path.join(ML_DIR, "models", "nlp")


def evaluate_on_test() -> dict:
    model_path = os.path.join(NLP_MODEL_DIR, "best_complaint_classifier.joblib")
    vec_path = os.path.join(NLP_MODEL_DIR, "multilingual_tfidf_vectorizer.joblib")
    meta_path = os.path.join(NLP_MODEL_DIR, "classifier_metadata.json")
    test_path = os.path.join(PROCESSED_DIR, "complaint_test.csv")

    model = joblib.load(model_path)
    vectorizer = joblib.load(vec_path)
    with open(meta_path, "r", encoding="utf-8") as fp:
        meta = json.load(fp)
    test_df = pd.read_csv(test_path)

    X_test = vectorizer.transform(test_df["text"].astype(str))
    y_test = test_df["urbanpulse_category"].astype(str)
    y_pred = model.predict(X_test)
    probs = model.predict_proba(X_test)
    max_probs = probs.max(axis=1)
    thr = float(meta.get("recommended_threshold", 0.55))

    classes = list(model.classes_)
    cm = confusion_matrix(y_test, y_pred, labels=classes)
    cls_report = classification_report(y_test, y_pred, labels=classes, output_dict=True, zero_division=0)

    by_language = {}
    for lang, grp in test_df.groupby("language_type"):
        idx = grp.index.tolist()
        yt = y_test.iloc[idx]
        yp = y_pred[idx]
        by_language[str(lang)] = {
            "count": int(len(grp)),
            "accuracy": round(float(accuracy_score(yt, yp)), 4),
            "macro_f1": round(float(f1_score(yt, yp, average="macro", zero_division=0)), 4),
        }

    by_provenance = {}
    for prov, grp in test_df.groupby("provenance"):
        idx = grp.index.tolist()
        yt = y_test.iloc[idx]
        yp = y_pred[idx]
        by_provenance[str(prov)] = {
            "count": int(len(grp)),
            "accuracy": round(float(accuracy_score(yt, yp)), 4),
            "macro_f1": round(float(f1_score(yt, yp, average="macro", zero_division=0)), 4),
        }

    accepted_mask = max_probs >= thr
    selective_acc = float(accuracy_score(y_test[accepted_mask], y_pred[accepted_mask])) if accepted_mask.any() else 0.0

    report = {
        "model_name": meta.get("selected_model"),
        "model_version": meta.get("model_version"),
        "test_samples": int(len(test_df)),
        "overall": {
            "accuracy": round(float(accuracy_score(y_test, y_pred)), 4),
            "macro_precision": round(float(precision_score(y_test, y_pred, average="macro", zero_division=0)), 4),
            "macro_recall": round(float(recall_score(y_test, y_pred, average="macro", zero_division=0)), 4),
            "macro_f1": round(float(f1_score(y_test, y_pred, average="macro", zero_division=0)), 4),
        },
        "threshold_evaluation": {
            "threshold": thr,
            "accepted_count": int(accepted_mask.sum()),
            "manual_fallback_count": int((~accepted_mask).sum()),
            "coverage": round(float(accepted_mask.mean()), 4),
            "selective_accuracy": round(selective_acc, 4),
        },
        "labels": classes,
        "confusion_matrix": cm.tolist(),
        "per_class_report": cls_report,
        "by_language": by_language,
        "by_provenance": by_provenance,
    }

    out_path = os.path.join(NLP_MODEL_DIR, "evaluation_report.json")
    with open(out_path, "w", encoding="utf-8") as fp:
        json.dump(report, fp, indent=2)

    print(f"[evaluate_complaint_classifier] Test samples={len(test_df)} | Overall Acc={report['overall']['accuracy']} | Macro F1={report['overall']['macro_f1']}")
    print(f"  By language: {by_language}")
    print(f"  By provenance: {by_provenance}")
    print(f"  Confusion Matrix (labels={classes}):\n{cm}")
    return report


if __name__ == "__main__":
    evaluate_on_test()
