"""
UrbanPulse Phase 2C — NYC 311 Preprocessing & Unified Train/Val/Test Dataset Builder
- Filters NYC 311 records cleanly by complaint_type + informative descriptor.
- Maps NYC 311 categories to UrbanPulse categories, keeping provenance="nyc_311" & source_type="real_public_311".
- Merges clean CivicDex (Tamil, Tanglish, Code-mixed, English) with bounded balanced NYC 311 English sample
  without crossing train/val/test boundaries.
- Outputs:
    ML/datasets/processed/nyc311_clean.csv
    ML/datasets/processed/complaint_classification.csv
    ML/datasets/processed/complaint_train.csv
    ML/datasets/processed/complaint_validation.csv
    ML/datasets/processed/complaint_test.csv
    ML/datasets/metadata/dataset_statistics.json
"""

from __future__ import annotations

import glob
import json
import os
import sys
import numpy as np
import pandas as pd

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

from prepare_civicdex import (
    META_DIR,
    ML_DIR,
    PROCESSED_DIR,
    canonical_dedup_key,
    normalize_multilingual_whitespace,
    prepare_civicdex,
)

NYC_RAW_DIR = os.path.join(ML_DIR, "datasets", "raw", "nyc_311")
MAPPING_PATH = os.path.join(META_DIR, "category_mapping.json")


def _map_nyc_row(complaint_type: str, descriptor: str) -> str | None:
    ct = str(complaint_type or "").strip()
    desc = str(descriptor or "").strip().lower()
    if ct in ("Street Condition", "Highway Condition", "Sidewalk Condition"):
        # Exclude highway graffiti/litter that aren't road structural defects
        if any(tok in desc for tok in ("litter", "graffiti", "dead animal", "high grass")):
            return None
        return "Road Damage"
    if ct in ("Water Leak", "Water System"):
        return "Water Leakage"
    if ct == "Street Light Condition":
        return "Street Light Failure"
    if ct in (
        "Sanitation Condition", "Dirty Condition", "Missed Collection",
        "Missed Collection (All Materials)", "Illegal Dumping",
        "Overflowing Litter Baskets", "Litter Basket / Request",
    ):
        return "Garbage Issue"
    if ct in ("Sewer", "Catch Basin"):
        return "Drainage Problem"
    if ct == "Root/Sewer/Sidewalk Condition" and "sewer" in desc:
        return "Drainage Problem"
    return None


def prepare_nyc311(max_per_category: int = 800, save_outputs: bool = True) -> tuple[pd.DataFrame, dict]:
    raw_files = sorted(glob.glob(os.path.join(NYC_RAW_DIR, "*.csv")))
    if not raw_files:
        return pd.DataFrame(), {"status": "NOT_AVAILABLE", "raw_records": 0}

    frames = [pd.read_csv(f, low_memory=False) for f in raw_files]
    raw_df = pd.concat(frames, ignore_index=True).drop_duplicates(subset=["unique_key"])
    raw_count = len(raw_df)

    raw_df["descriptor"] = raw_df["descriptor"].apply(normalize_multilingual_whitespace)
    raw_df["complaint_type"] = raw_df["complaint_type"].apply(normalize_multilingual_whitespace)
    raw_df = raw_df[
        (raw_df["descriptor"].str.len() > 2)
        & (~raw_df["descriptor"].str.lower().isin({"n/a", "na", "unknown", "none", "other"}))
    ].copy()

    raw_df["urbanpulse_category"] = raw_df.apply(
        lambda r: _map_nyc_row(r["complaint_type"], r["descriptor"]),
        axis=1,
    )
    excluded_types = raw_df[raw_df["urbanpulse_category"].isna()]["complaint_type"].value_counts().to_dict()
    mapped_df = raw_df[raw_df["urbanpulse_category"].notna()].copy()

    # Compose clear English text for complaint classification (complaint_type + descriptor + agency)
    mapped_df["text"] = mapped_df.apply(
        lambda r: f"{r['complaint_type']} - {r['descriptor']}"
        + (f" ({r['borough']})" if pd.notna(r.get("borough")) and str(r.get("borough")).strip() not in ("", "Unspecified") else ""),
        axis=1,
    )
    mapped_df["text_key"] = mapped_df["text"].apply(canonical_dedup_key)

    # Deduplicate exact texts globally so NYC text never leaks across train/val/test
    mapped_df = mapped_df.drop_duplicates(subset=["text_key"], keep="first").copy()

    # Take balanced stratified sample up to max_per_category
    sampled_parts = []
    rng = np.random.RandomState(42)
    for cat, group in mapped_df.groupby("urbanpulse_category"):
        n_take = min(len(group), max_per_category)
        sampled_parts.append(group.sample(n=n_take, random_state=42))
    sampled = pd.concat(sampled_parts, ignore_index=True)

    # Assign 80% train / 10% val / 10% test deterministically per category
    splits = []
    for cat, group in sampled.groupby("urbanpulse_category"):
        idx = group.index.tolist()
        rng.shuffle(idx)
        n = len(idx)
        n_test = max(1, round(n * 0.10))
        n_val = max(1, round(n * 0.10))
        test_idx = set(idx[:n_test])
        val_idx = set(idx[n_test : n_test + n_val])
        for row_i in group.index:
            splits.append((row_i, "test" if row_i in test_idx else "val" if row_i in val_idx else "train"))
    split_map = dict(splits)
    sampled["split"] = sampled.index.map(split_map)

    out_df = pd.DataFrame({
        "request_id": sampled["unique_key"].apply(lambda x: f"NYC311_{x}"),
        "text": sampled["text"],
        "raw_text": sampled["text"],
        "normalized_text": sampled["text"],
        "english_gloss": sampled["text"],
        "language_type": "english",
        "intent": "complaint",
        "category": sampled["complaint_type"],
        "urbanpulse_category": sampled["urbanpulse_category"],
        "department": sampled["agency_name"].fillna("NYC 311"),
        "urgency": "medium",
        "source_type": "real_public_311",
        "provenance": "nyc_311",
        "split": sampled["split"],
    })

    stats = {
        "raw_total_unique_records": raw_count,
        "mapped_unique_text_records": len(mapped_df),
        "sampled_records": len(out_df),
        "excluded_complaint_types": {str(k): int(v) for k, v in excluded_types.items()},
        "split_counts": {str(k): int(v) for k, v in out_df["split"].value_counts().to_dict().items()},
        "category_counts": {str(k): int(v) for k, v in out_df["urbanpulse_category"].value_counts().to_dict().items()},
    }
    if save_outputs:
        os.makedirs(PROCESSED_DIR, exist_ok=True)
        out_path = os.path.join(PROCESSED_DIR, "nyc311_clean.csv")
        out_df.to_csv(out_path, index=False, encoding="utf-8")
        print(f"[prepare_nyc311] Saved {len(out_df)} clean NYC 311 records -> {out_path}")
        print(f"  Categories: {stats['category_counts']}")
    return out_df, stats


def build_unified_splits(save_outputs: bool = True) -> dict:
    civic_df, civic_stats = prepare_civicdex(save_outputs=save_outputs)
    nyc_df, nyc_stats = prepare_nyc311(save_outputs=save_outputs)

    combined = pd.concat([civic_df, nyc_df], ignore_index=True) if not nyc_df.empty else civic_df.copy()

    # Final global leakage safety check between train/val/test
    combined["_key"] = combined["text"].apply(canonical_dedup_key)
    test_keys = set(combined[combined["split"] == "test"]["_key"])
    val_keys = set(combined[combined["split"] == "val"]["_key"])
    combined = combined[~((combined["split"] == "val") & combined["_key"].isin(test_keys))].copy()
    combined = combined[~((combined["split"] == "train") & combined["_key"].isin(test_keys | val_keys))].copy()
    combined = combined.drop(columns=["_key"]).reset_index(drop=True)

    train_df = combined[combined["split"] == "train"].reset_index(drop=True)
    val_df = combined[combined["split"] == "val"].reset_index(drop=True)
    test_df = combined[combined["split"] == "test"].reset_index(drop=True)

    all_stats = {
        "civicdex": civic_stats,
        "nyc_311": nyc_stats,
        "combined": {
            "total_records": len(combined),
            "train_records": len(train_df),
            "validation_records": len(val_df),
            "test_records": len(test_df),
            "category_distribution": {str(k): int(v) for k, v in combined["urbanpulse_category"].value_counts().to_dict().items()},
            "language_distribution": {str(k): int(v) for k, v in combined["language_type"].value_counts().to_dict().items()},
            "provenance_distribution": {str(k): int(v) for k, v in combined["provenance"].value_counts().to_dict().items()},
            "source_type_distribution": {str(k): int(v) for k, v in combined["source_type"].value_counts().to_dict().items()},
        },
    }

    if save_outputs:
        combined.to_csv(os.path.join(PROCESSED_DIR, "complaint_classification.csv"), index=False, encoding="utf-8")
        train_df.to_csv(os.path.join(PROCESSED_DIR, "complaint_train.csv"), index=False, encoding="utf-8")
        val_df.to_csv(os.path.join(PROCESSED_DIR, "complaint_validation.csv"), index=False, encoding="utf-8")
        test_df.to_csv(os.path.join(PROCESSED_DIR, "complaint_test.csv"), index=False, encoding="utf-8")
        stats_path = os.path.join(META_DIR, "dataset_statistics.json")
        with open(stats_path, "w", encoding="utf-8") as fp:
            json.dump(all_stats, fp, indent=2)
        print(f"[build_unified_splits] Combined={len(combined)} | train={len(train_df)} | val={len(val_df)} | test={len(test_df)}")
    return all_stats


if __name__ == "__main__":
    build_unified_splits()
