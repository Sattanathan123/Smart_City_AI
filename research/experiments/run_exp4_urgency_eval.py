"""
Experiment 4 — Reproducible Urgency Prediction Evaluation on CivicDex
Evaluates ordinal urgency (low=0, medium=1, high=2) with zero leakage (vectorizer fitted on train only).
Explicitly breaks down provenance (synthetic_realistic/synthetic vs real) because CivicDex is mostly synthetic.
Saves predictions (for Experiment 7 Urgency-Error Impact) and metrics to research/experiments/.
"""
import json
import os
import time
import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    mean_absolute_error,
    precision_score,
    recall_score,
)
from sklearn.pipeline import FeatureUnion

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
CDX_CLEAN = os.path.join(REPO_ROOT, "ML", "datasets", "processed", "civicdex_clean.csv")
OUT_JSON = os.path.join(os.path.dirname(__file__), "exp4_urgency_results.json")
OUT_PREDS = os.path.join(os.path.dirname(__file__), "exp4_urgency_test_predictions.csv")

ORDINAL_MAP = {"low": 0, "medium": 1, "high": 2}
LABEL_ORDER = ["low", "medium", "high"]


def build_vectorizer():
    return FeatureUnion([
        (
            "word_tfidf",
            TfidfVectorizer(
                lowercase=True,
                ngram_range=(1, 2),
                sublinear_tf=True,
                token_pattern=r"(?u)[\w\u0b80-\u0bff]{2,}",
                min_df=1,
            ),
        ),
        (
            "char_tfidf",
            TfidfVectorizer(
                lowercase=True,
                analyzer="char_wb",
                ngram_range=(3, 5),
                sublinear_tf=True,
                min_df=2,
            ),
        ),
    ])


def main():
    df = pd.read_csv(CDX_CLEAN)
    df["urgency"] = df["urgency"].astype(str).str.strip().str.lower()
    df["split"] = df["split"].astype(str).str.strip().str.lower().replace({"validation": "val"})
    df = df[df["urgency"].isin(ORDINAL_MAP.keys())].copy()

    train_df = df[df["split"] == "train"].copy()
    val_df = df[df["split"] == "val"].copy()
    test_df = df[df["split"] == "test"].copy()

    vec = build_vectorizer()
    X_train = vec.fit_transform(train_df["text"].astype(str))
    y_train = train_df["urgency"]
    X_val = vec.transform(val_df["text"].astype(str))
    y_val = val_df["urgency"]
    X_test = vec.transform(test_df["text"].astype(str))
    y_test = test_df["urgency"]

    best_c = 1.0
    best_val_f1 = -1.0
    for c_val in (0.5, 1.0, 3.0, 8.0):
        clf = LogisticRegression(C=c_val, max_iter=1500, class_weight="balanced", random_state=42)
        clf.fit(X_train, y_train)
        vf1 = f1_score(y_val, clf.predict(X_val), average="macro", zero_division=0)
        if vf1 > best_val_f1:
            best_val_f1 = vf1
            best_c = c_val

    model = LogisticRegression(C=best_c, max_iter=1500, class_weight="balanced", random_state=42)
    model.fit(X_train, y_train)

    # Measure inference latency (text transform + predict)
    t0 = time.perf_counter()
    X_test_timed = vec.transform(test_df["text"].astype(str))
    y_pred = model.predict(X_test_timed)
    total_ms = (time.perf_counter() - t0) * 1000.0
    ms_per_sample = total_ms / max(1, len(test_df))

    y_true_ord = [ORDINAL_MAP[v] for v in y_test]
    y_pred_ord = [ORDINAL_MAP[v] for v in y_pred]
    urgency_mae = float(mean_absolute_error(y_true_ord, y_pred_ord))

    # Provenance breakdown on test set
    prov_breakdown = {}
    test_eval = test_df[["request_id", "urbanpulse_category", "language_type", "source_type", "urgency"]].copy()
    test_eval["predicted_urgency"] = y_pred
    test_eval["actual_ord"] = y_true_ord
    test_eval["pred_ord"] = y_pred_ord
    test_eval.to_csv(OUT_PREDS, index=False)

    for src, grp in test_eval.groupby("source_type"):
        prov_breakdown[src] = {
            "count": int(len(grp)),
            "accuracy": round(float(accuracy_score(grp["urgency"], grp["predicted_urgency"])), 4),
            "macro_f1": round(float(f1_score(grp["urgency"], grp["predicted_urgency"], average="macro", zero_division=0)), 4),
            "urgency_mae": round(float(mean_absolute_error(grp["actual_ord"], grp["pred_ord"])), 4),
        }

    result = {
        "dataset": "CivicDex clean mapped subset (NOT NYC 311; NYC 311 has no urgency label)",
        "provenance_warning": "CivicDex contains mostly synthetic/synthetic_realistic records; see provenance_breakdown.",
        "model": f"Word+Char TF-IDF + LogisticRegression(C={best_c}, class_weight='balanced')",
        "ordinal_encoding": ORDINAL_MAP,
        "counts": {
            "train": int(len(train_df)),
            "validation": int(len(val_df)),
            "test": int(len(test_df)),
            "train_dist": train_df["urgency"].value_counts().to_dict(),
            "test_dist": test_df["urgency"].value_counts().to_dict(),
        },
        "test_metrics": {
            "accuracy": round(float(accuracy_score(y_test, y_pred)), 4),
            "macro_precision": round(float(precision_score(y_test, y_pred, average="macro", zero_division=0)), 4),
            "macro_recall": round(float(recall_score(y_test, y_pred, average="macro", zero_division=0)), 4),
            "macro_f1": round(float(f1_score(y_test, y_pred, average="macro", zero_division=0)), 4),
            "urgency_mae": round(urgency_mae, 4),
            "total_latency_ms": round(total_ms, 3),
            "latency_ms_per_sample": round(ms_per_sample, 4),
        },
        "labels": LABEL_ORDER,
        "confusion_matrix": confusion_matrix(y_test, y_pred, labels=LABEL_ORDER).tolist(),
        "classification_report": classification_report(y_test, y_pred, labels=LABEL_ORDER, output_dict=True, zero_division=0),
        "actual_vs_predicted_counts": {
            "actual": pd.Series(y_test).value_counts().to_dict(),
            "predicted": pd.Series(y_pred).value_counts().to_dict(),
        },
        "provenance_breakdown": prov_breakdown,
    }
    with open(OUT_JSON, "w", encoding="utf-8") as fp:
        json.dump(result, fp, indent=2)
    print(json.dumps({
        "counts": result["counts"],
        "test_metrics": result["test_metrics"],
        "provenance_breakdown": prov_breakdown,
        "actual_vs_predicted": result["actual_vs_predicted_counts"],
    }, indent=2))


if __name__ == "__main__":
    main()
