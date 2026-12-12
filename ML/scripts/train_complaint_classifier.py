"""
UrbanPulse Phase 2C — Multilingual NLP Complaint Classifier Trainer
Trains & compares Word+Char TF-IDF + Logistic Regression vs Calibrated Linear SVM
on complaint_train.csv, tunes hyperparameters & confidence threshold strictly on
complaint_validation.csv, and saves the best validated artifacts under ML/models/nlp/.

Supports: Tamil (Unicode), English, Tanglish, and Tamil-English code-mixed text.
"""

from __future__ import annotations

import json
import os
import joblib
import numpy as np
import pandas as pd
from sklearn.calibration import CalibratedClassifierCV
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score
from sklearn.pipeline import FeatureUnion, Pipeline
from sklearn.svm import LinearSVC

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ML_DIR = os.path.abspath(os.path.join(SCRIPT_DIR, ".."))
PROCESSED_DIR = os.path.join(ML_DIR, "datasets", "processed")
NLP_MODEL_DIR = os.path.join(ML_DIR, "models", "nlp")
META_DIR = os.path.join(ML_DIR, "datasets", "metadata")


def build_multilingual_vectorizer() -> FeatureUnion:
    # Word n-grams preserve Tamil Unicode words (?u)\b[\w\u0b80-\u0bff]+\b as well as English/Tanglish;
    # Character wb n-grams (3-5) capture Tamil agglutinative suffixes & Tanglish spelling variations.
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


def _score_candidate(y_true, y_pred) -> dict:
    return {
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "macro_precision": round(float(precision_score(y_true, y_pred, average="macro", zero_division=0)), 4),
        "macro_recall": round(float(recall_score(y_true, y_pred, average="macro", zero_division=0)), 4),
        "macro_f1": round(float(f1_score(y_true, y_pred, average="macro", zero_division=0)), 4),
    }


def calibrate_threshold_on_validation(probs: np.ndarray, classes: list[str], y_val: pd.Series) -> dict:
    pred_idx = np.argmax(probs, axis=1)
    pred_labels = [classes[i] for i in pred_idx]
    max_probs = probs[np.arange(len(probs)), pred_idx]
    correct = np.array([p == t for p, t in zip(pred_labels, y_val)], dtype=bool)

    best_thr = 0.50
    best_score = -1.0
    sweep = []
    for thr in np.arange(0.45, 0.86, 0.05):
        thr = round(float(thr), 2)
        accepted = max_probs >= thr
        coverage = float(np.mean(accepted))
        selective_acc = float(np.mean(correct[accepted])) if np.any(accepted) else 0.0
        # Balance high selective accuracy (>=85% when possible) with reasonable coverage (>=65%)
        utility = selective_acc * (0.7 + 0.3 * coverage) if coverage >= 0.50 else selective_acc * 0.4
        sweep.append({
            "threshold": thr,
            "coverage": round(coverage, 4),
            "selective_accuracy": round(selective_acc, 4),
            "utility": round(utility, 4),
        })
        if utility > best_score:
            best_score = utility
            best_thr = thr

    return {"recommended_threshold": best_thr, "validation_sweep": sweep}


def train_and_select_best_model() -> dict:
    train_path = os.path.join(PROCESSED_DIR, "complaint_train.csv")
    val_path = os.path.join(PROCESSED_DIR, "complaint_validation.csv")
    if not os.path.isfile(train_path) or not os.path.isfile(val_path):
        raise FileNotFoundError("Processed train/validation CSVs missing. Run prepare_nyc311.py first.")

    train_df = pd.read_csv(train_path)
    val_df = pd.read_csv(val_path)

    X_train = train_df["text"].astype(str)
    y_train = train_df["urbanpulse_category"].astype(str)
    X_val = val_df["text"].astype(str)
    y_val = val_df["urbanpulse_category"].astype(str)

    # Fit shared multilingual feature union strictly on training split
    vectorizer = build_multilingual_vectorizer()
    X_train_vec = vectorizer.fit_transform(X_train)
    X_val_vec = vectorizer.transform(X_val)

    candidates = []
    for c_val in (1.0, 3.0, 8.0, 15.0):
        lr = LogisticRegression(
            C=c_val,
            max_iter=1500,
            class_weight="balanced",
            random_state=42,
        )
        lr.fit(X_train_vec, y_train)
        val_pred = lr.predict(X_val_vec)
        metrics = _score_candidate(y_val, val_pred)
        candidates.append({
            "name": f"LogisticRegression(C={c_val})",
            "family": "LogisticRegression",
            "params": {"C": c_val},
            "estimator": lr,
            "validation_metrics": metrics,
        })

    for c_val in (0.5, 1.0, 2.0, 5.0):
        base_svm = LinearSVC(C=c_val, class_weight="balanced", random_state=42, max_iter=3000)
        # Calibrate LinearSVC via 5-fold sigmoid CV on training set so probabilities are calibrated (never raw margins)
        cal_svm = CalibratedClassifierCV(estimator=base_svm, method="sigmoid", cv=5)
        cal_svm.fit(X_train_vec, y_train)
        val_pred = cal_svm.predict(X_val_vec)
        metrics = _score_candidate(y_val, val_pred)
        candidates.append({
            "name": f"CalibratedLinearSVM(C={c_val})",
            "family": "LinearSVM_Calibrated",
            "params": {"C": c_val, "calibration": "sigmoid_5fold"},
            "estimator": cal_svm,
            "validation_metrics": metrics,
        })

    # Rank models strictly by validation macro_f1 then accuracy
    candidates.sort(
        key=lambda item: (item["validation_metrics"]["macro_f1"], item["validation_metrics"]["accuracy"]),
        reverse=True,
    )
    best_lr = max((c for c in candidates if c["family"] == "LogisticRegression"), key=lambda c: c["validation_metrics"]["macro_f1"])
    best_svm = max((c for c in candidates if c["family"] == "LinearSVM_Calibrated"), key=lambda c: c["validation_metrics"]["macro_f1"])
    winner = candidates[0]

    best_model = winner["estimator"]
    val_probs = best_model.predict_proba(X_val_vec)
    classes = list(best_model.classes_)
    thr_info = calibrate_threshold_on_validation(val_probs, classes, y_val)

    os.makedirs(NLP_MODEL_DIR, exist_ok=True)
    with open(os.path.join(META_DIR, "category_mapping.json"), "r", encoding="utf-8") as fp:
        category_mapping = json.load(fp)

    model_path = os.path.join(NLP_MODEL_DIR, "best_complaint_classifier.joblib")
    vec_path = os.path.join(NLP_MODEL_DIR, "multilingual_tfidf_vectorizer.joblib")
    meta_out_path = os.path.join(NLP_MODEL_DIR, "classifier_metadata.json")

    joblib.dump(best_model, model_path)
    joblib.dump(vectorizer, vec_path)

    metadata = {
        "model_version": "urbanpulse-nlp-v1",
        "selected_model": winner["name"],
        "selected_family": winner["family"],
        "selected_params": winner["params"],
        "classes": classes,
        "recommended_threshold": thr_info["recommended_threshold"],
        "validation_threshold_sweep": thr_info["validation_sweep"],
        "comparison_summary": {
            "best_logistic_regression": {
                "name": best_lr["name"],
                **best_lr["validation_metrics"],
            },
            "best_calibrated_linear_svm": {
                "name": best_svm["name"],
                **best_svm["validation_metrics"],
            },
        },
        "all_candidates_validation": [
            {"name": c["name"], **c["validation_metrics"]} for c in candidates
        ],
        "category_mapping": category_mapping,
        "artifacts": {
            "model_path": model_path,
            "vectorizer_path": vec_path,
        },
        "train_samples": int(len(train_df)),
        "validation_samples": int(len(val_df)),
    }
    with open(meta_out_path, "w", encoding="utf-8") as fp:
        json.dump(metadata, fp, indent=2)

    print(f"[train_complaint_classifier] Best model: {winner['name']} (val macro_f1={winner['validation_metrics']['macro_f1']}, acc={winner['validation_metrics']['accuracy']})")
    print(f"  Best LR: {best_lr['name']} -> {best_lr['validation_metrics']}")
    print(f"  Best SVM: {best_svm['name']} -> {best_svm['validation_metrics']}")
    print(f"  Calibrated confidence threshold: {thr_info['recommended_threshold']}")
    return metadata


if __name__ == "__main__":
    train_and_select_best_model()
