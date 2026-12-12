"""
UrbanPulse Phase 2C — CivicDex Preprocessing & Leakage-Free Split Preparation
- Preserves Tamil Unicode, Tanglish, and code-mixed text.
- Normalizes whitespace without destroying Tamil diacritics or characters.
- Maps CivicDex categories to the 5 UrbanPulse categories and reports unmapped categories.
- Deduplicates within splits and prevents duplicate/gloss overlap leakage across train/val/test.
"""

from __future__ import annotations

import json
import os
import re
import unicodedata
import pandas as pd

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ML_DIR = os.path.abspath(os.path.join(SCRIPT_DIR, ".."))
RAW_CSV = os.path.join(ML_DIR, "datasets", "raw", "civicdex", "train.csv")
PROCESSED_DIR = os.path.join(ML_DIR, "datasets", "processed")
META_DIR = os.path.join(ML_DIR, "datasets", "metadata")
MAPPING_PATH = os.path.join(META_DIR, "category_mapping.json")


def normalize_multilingual_whitespace(text: object) -> str:
    if text is None or (isinstance(text, float) and pd.isna(text)):
        return ""
    # NFC keeps Tamil composite vowel-consonant codepoints canonical without stripping diacritics
    s = unicodedata.normalize("NFC", str(text))
    s = re.sub(r"\s+", " ", s).strip()
    return s


def canonical_dedup_key(text: str) -> str:
    s = normalize_multilingual_whitespace(text).lower()
    s = re.sub(r"[^\w\u0b80-\u0bff\s]", "", s)
    return re.sub(r"\s+", " ", s).strip()


def prepare_civicdex(raw_csv: str = RAW_CSV, save_outputs: bool = True) -> tuple[pd.DataFrame, dict]:
    if not os.path.isfile(raw_csv):
        raise FileNotFoundError(f"CivicDex raw CSV not found: {raw_csv}")

    with open(MAPPING_PATH, "r", encoding="utf-8") as fp:
        mapping_cfg = json.load(fp)
    cat_map: dict = mapping_cfg["civicdex_mapping"]

    df = pd.read_csv(raw_csv)
    raw_count = len(df)

    # Track unmapped categories honestly before filtering
    unmapped_counts = (
        df[~df["category"].isin(cat_map.keys())]["category"]
        .value_counts(dropna=False)
        .to_dict()
    )

    df = df[df["category"].isin(cat_map.keys())].copy()
    mapped_count = len(df)

    df["raw_text"] = df["raw_text"].apply(normalize_multilingual_whitespace)
    df["normalized_text"] = df["normalized_text"].apply(normalize_multilingual_whitespace)
    df["english_gloss"] = df["english_gloss"].apply(normalize_multilingual_whitespace)
    # Retain original text; fall back only if normalized_text is blank
    df["text"] = df.apply(
        lambda r: r["raw_text"] if r["raw_text"] else r["normalized_text"],
        axis=1,
    )
    empty_dropped = int((df["text"].str.len() == 0).sum())
    df = df[df["text"].str.len() > 0].copy()

    df["urbanpulse_category"] = df["category"].map(cat_map)
    df["split"] = df["split"].astype(str).str.strip().str.lower().replace({"validation": "val"})
    df["provenance"] = "civicdex"
    df["text_key"] = df["normalized_text"].where(df["normalized_text"].str.len() > 0, df["text"]).apply(canonical_dedup_key)
    df["gloss_key"] = df["english_gloss"].apply(canonical_dedup_key)

    # Deduplicate within each split first (keeping original test/val priority)
    split_priority = {"test": 0, "val": 1, "train": 2}
    df["_prio"] = df["split"].map(lambda s: split_priority.get(s, 3))
    df = df.sort_values(["_prio", "request_id"])

    within_dedup_before = len(df)
    df = df.drop_duplicates(subset=["split", "text_key"], keep="first").copy()
    within_duplicates_removed = within_dedup_before - len(df)

    # Prevent translated/gloss or text duplicates across train/val/test (held-out test > val > train)
    test_text_keys = set(df[df["split"] == "test"]["text_key"])
    test_gloss_keys = set(df[df["split"] == "test"]["gloss_key"]) - {""}

    cross_leak_mask_val = (df["split"] == "val") & (
        df["text_key"].isin(test_text_keys) | df["gloss_key"].isin(test_gloss_keys)
    )
    val_vs_test_removed = int(cross_leak_mask_val.sum())
    df = df[~cross_leak_mask_val].copy()

    val_text_keys = set(df[df["split"] == "val"]["text_key"])
    val_gloss_keys = set(df[df["split"] == "val"]["gloss_key"]) - {""}
    protected_text = test_text_keys | val_text_keys
    protected_gloss = test_gloss_keys | val_gloss_keys

    cross_leak_mask_train = (df["split"] == "train") & (
        df["text_key"].isin(protected_text) | df["gloss_key"].isin(protected_gloss)
    )
    train_leak_removed = int(cross_leak_mask_train.sum())
    df = df[~cross_leak_mask_train].copy()

    out_cols = [
        "request_id",
        "text",
        "raw_text",
        "normalized_text",
        "english_gloss",
        "language_type",
        "intent",
        "category",
        "urbanpulse_category",
        "department",
        "urgency",
        "source_type",
        "provenance",
        "split",
    ]
    out_df = df[out_cols].reset_index(drop=True)

    stats = {
        "raw_total_records": raw_count,
        "mapped_records_before_dedup": mapped_count,
        "empty_records_removed": empty_dropped,
        "within_split_duplicates_removed": within_duplicates_removed,
        "cross_split_val_leak_removed": val_vs_test_removed,
        "cross_split_train_leak_removed": train_leak_removed,
        "final_clean_records": len(out_df),
        "unmapped_categories_excluded": {str(k): int(v) for k, v in unmapped_counts.items()},
        "split_counts": {str(k): int(v) for k, v in out_df["split"].value_counts().to_dict().items()},
        "category_counts": {str(k): int(v) for k, v in out_df["urbanpulse_category"].value_counts().to_dict().items()},
        "language_counts": {str(k): int(v) for k, v in out_df["language_type"].value_counts().to_dict().items()},
        "source_type_counts": {str(k): int(v) for k, v in out_df["source_type"].value_counts().to_dict().items()},
    }

    if save_outputs:
        os.makedirs(PROCESSED_DIR, exist_ok=True)
        out_path = os.path.join(PROCESSED_DIR, "civicdex_clean.csv")
        out_df.to_csv(out_path, index=False, encoding="utf-8")
        print(f"[prepare_civicdex] Saved {len(out_df)} clean leakage-free CivicDex records -> {out_path}")
        print(f"  Splits: {stats['split_counts']}")
        print(f"  Categories: {stats['category_counts']}")
        print(f"  Languages: {stats['language_counts']}")
        print(f"  Cross-split leak removed: val={val_vs_test_removed}, train={train_leak_removed}")

    return out_df, stats


if __name__ == "__main__":
    prepare_civicdex()
