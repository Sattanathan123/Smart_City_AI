"""
Experiment 1 — Separate Complaint Classification on NYC 311 and CivicDex
Uses exact processed datasets and their existing train/val/test splits without cross-dataset mixing.
Saves measured JSON metrics to research/experiments/exp1_classification_results.json.
"""
import json
import os
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)
from sklearn.pipeline import FeatureUnion

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PROC_DIR = os.path.join(REPO_ROOT, "ML", "datasets", "processed")
OUT_JSON = os.path.join(os.path.dirname(__file__), "exp1_classification_results.json")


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


def evaluate_dataset(name: str, csv_path: str, text_col: str, label_col: str) -> dict:
    df = pd.read_csv(csv_path)
    df["split"] = df["split"].astype(str).str.strip().str.lower().replace({"validation": "val"})

    train_df = df[df["split"] == "train"].copy()
    val_df = df[df["split"] == "val"].copy()
    test_df = df[df["split"] == "test"].copy()

    vec = build_vectorizer()
    X_train = vec.fit_transform(train_df[text_col].astype(str))
    y_train = train_df[label_col].astype(str)
    X_val = vec.transform(val_df[text_col].astype(str))
    y_val = val_df[label_col].astype(str)
    X_test = vec.transform(test_df[text_col].astype(str))
    y_test = test_df[label_col].astype(str)

    # Tune C strictly on validation Macro-F1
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
    y_pred = model.predict(X_test)

    labels = sorted(list(set(y_train) | set(y_test)))
    cm = confusion_matrix(y_test, y_pred, labels=labels).tolist()
    report = classification_report(y_test, y_pred, labels=labels, output_dict=True, zero_division=0)

    return {
        "dataset": name,
        "csv_path": csv_path,
        "model": f"Word+Char TF-IDF + LogisticRegression(C={best_c}, class_weight='balanced')",
        "counts": {
            "train": int(len(train_df)),
            "validation": int(len(val_df)),
            "test": int(len(test_df)),
            "total": int(len(df)),
        },
        "validation_macro_f1": round(float(best_val_f1), 4),
        "test_metrics": {
            "accuracy": round(float(accuracy_score(y_test, y_pred)), 4),
            "accuracy_pct": round(float(accuracy_score(y_test, y_pred) * 100.0), 2),
            "macro_precision": round(float(precision_score(y_test, y_pred, average="macro", zero_division=0)), 4),
            "macro_recall": round(float(recall_score(y_test, y_pred, average="macro", zero_division=0)), 4),
            "macro_f1": round(float(f1_score(y_test, y_pred, average="macro", zero_division=0)), 4),
            "weighted_precision": round(float(precision_score(y_test, y_pred, average="weighted", zero_division=0)), 4),
            "weighted_recall": round(float(recall_score(y_test, y_pred, average="weighted", zero_division=0)), 4),
            "weighted_f1": round(float(f1_score(y_test, y_pred, average="weighted", zero_division=0)), 4),
        },
        "labels": labels,
        "confusion_matrix": cm,
        "classification_report": report,
    }


def main():
    nyc_res = evaluate_dataset(
        "NYC 311 (English public civic requests)",
        os.path.join(PROC_DIR, "nyc311_clean.csv"),
        text_col="text",
        label_col="urbanpulse_category",
    )
    cdx_res = evaluate_dataset(
        "CivicDex (Tamil/Tanglish/EN/code-mixed)",
        os.path.join(PROC_DIR, "civicdex_clean.csv"),
        text_col="text",
        label_col="urbanpulse_category",
    )
    results = {"nyc_311": nyc_res, "civicdex": cdx_res}
    with open(OUT_JSON, "w", encoding="utf-8") as fp:
        json.dump(results, fp, indent=2, ensure_ascii=False)
    print(json.dumps({
        "nyc_311": {"counts": nyc_res["counts"], "test": nyc_res["test_metrics"]},
        "civicdex": {"counts": cdx_res["counts"], "test": cdx_res["test_metrics"]},
    }, indent=2))


if __name__ == "__main__":
    main()
