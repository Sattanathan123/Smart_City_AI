"""
Complete, reproducible UrbanPulse Gated Transformer Fusion experiment runner
using genuinely paired image + text records from Reubencf/streetview-global
(shard 0: data/train-00000-of-00003.parquet, Mapillary photographs paired with
VLM-generated scene descriptions and structured tags under cc-by-sa-4.0).

Outputs (under research/experiments/gated_transformer/):
  - dataset_manifest.csv
  - split_summary.json
  - training_config.json
  - text_only_results.json
  - image_only_results.json
  - early_fusion_results.json
  - late_fusion_results.json
  - gated_transformer_results.json
  - ablation_results.json
  - missing_modality_results.json
  - fusion_comparison.csv
  - per_class_results.csv
  - confusion_matrices/*.png
  - training_curves/*.png
  - checkpoints/*.npz
  - predictions/*.csv
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import platform
import random
import re
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
import sklearn
from PIL import Image
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    precision_recall_fscore_support,
)

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[2]
PARQUET_PATH = REPO_ROOT / "ML" / "datasets" / "raw" / "streetview_global" / "data" / "train-00000-of-00003.parquet"

sys.path.insert(0, str(HERE))
import fusion_models as fm  # noqa: E402
from plot_utils import save_confusion_matrix_png, save_training_curve_png  # noqa: E402

# ---------------------------------------------------------------------------
# Experiment Configuration
# ---------------------------------------------------------------------------

SEEDS = [42, 123, 2026]
TARGET_COL = "setting"            # Primary supervised scene classification target
MAX_CLASSES = 4                   # Top 4 well-supported classes: urban, suburban, highway, rural (each >=240 rows)
TEXT_TOKENS = 8                   # Divide scene_description into 8 contiguous chunks
TEXT_DIM = 64                     # Train-fit TF-IDF + TruncatedSVD dim per token
IMG_SIZE = 64                     # Resize RGB image to 64x64
PATCH_SIZE = 16                   # 4x4 grid -> 16 visual patches of 16x16x3 = 768 dims
D_MODEL = 64
N_HEADS = 4
D_FF = 128
EPOCHS = 18
BATCH_SIZE = 32
LR = 2.5e-3
WEIGHT_DECAY = 1e-2
PATIENCE = 5                      # Early stop on validation Macro-F1
MAX_SAMPLES = 2400                # Clean cap if shard has >2400 valid rows (keeps 3-seed runtime crisp)

CONFIG = {
    "dataset": "Reubencf/streetview-global",
    "shard": "data/train-00000-of-00003.parquet",
    "license": "cc-by-sa-4.0",
    "provenance_note": (
        "Photographs are real Mapillary street-view images. scene_description and structured "
        "tags (including target 'setting') were VLM-generated (google/gemma-4-31B-it via Together AI). "
        "They are NOT independent human-authored citizen complaints."
    ),
    "target_column": TARGET_COL,
    "max_classes": MAX_CLASSES,
    "max_samples": MAX_SAMPLES,
    "split_strategy": "Group-aware stratified split by Mapillary 'sequence' id (70% train / 15% val / 15% test)",
    "seeds": SEEDS,
    "text_tokens": TEXT_TOKENS,
    "text_svd_dim": TEXT_DIM,
    "img_size": IMG_SIZE,
    "patch_size": PATCH_SIZE,
    "img_tokens": (IMG_SIZE // PATCH_SIZE) ** 2,
    "img_patch_dim": PATCH_SIZE * PATCH_SIZE * 3,
    "d_model": D_MODEL,
    "n_heads": N_HEADS,
    "d_ff": D_FF,
    "epochs": EPOCHS,
    "batch_size": BATCH_SIZE,
    "lr": LR,
    "weight_decay": WEIGHT_DECAY,
    "early_stopping_patience": PATIENCE,
    "missing_modality_strategy": (
        "Explicit binary indicator flags [m_text, m_image] fed into the modality gates + "
        "train-split mean-token imputation for the absent stream (avoids silent zero-vector masking)."
    ),
    "environment": {
        "python": platform.python_version(),
        "numpy": np.__version__,
        "pandas": pd.__version__,
        "scikit_learn": sklearn.__version__,
        "pillow": Image.__version__,
        "platform": platform.platform(),
    },
}


# ---------------------------------------------------------------------------
# Data Loading, Deduplication & Group-Aware Splitting
# ---------------------------------------------------------------------------

def _extract_image_bytes(val) -> Optional[bytes]:
    if isinstance(val, dict):
        b = val.get("bytes")
        return bytes(b) if b is not None else None
    if isinstance(val, (bytes, bytearray)):
        return bytes(val)
    return None


def _image_to_patches(img_bytes: bytes) -> Optional[np.ndarray]:
    try:
        with Image.open(io.BytesIO(img_bytes)) as im:
            im = im.convert("RGB").resize((IMG_SIZE, IMG_SIZE), Image.BILINEAR)
            arr = np.asarray(im, dtype=np.float32) / 255.0  # (64, 64, 3)
        grid = IMG_SIZE // PATCH_SIZE
        patches = (
            arr.reshape(grid, PATCH_SIZE, grid, PATCH_SIZE, 3)
            .transpose(0, 2, 1, 3, 4)
            .reshape(grid * grid, PATCH_SIZE * PATCH_SIZE * 3)
        )
        return patches
    except Exception:
        return None


def _chunk_text(text: str, n_chunks: int = TEXT_TOKENS) -> List[str]:
    words = text.strip().split()
    if not words:
        return [""] * n_chunks
    chunks: List[str] = []
    for k in range(n_chunks):
        start = (k * len(words)) // n_chunks
        end = ((k + 1) * len(words)) // n_chunks
        if end <= start:
            end = min(start + 1, len(words))
        chunks.append(" ".join(words[start:end]))
    return chunks


def _group_aware_split(
    groups: List[str], labels: List[int], seed: int = 42,
    train_frac: float = 0.70, val_frac: float = 0.15,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """
    Deterministic group-aware split: every sample sharing a Mapillary 'sequence'
    stays in the exact same split (zero sequence leakage across train/val/test).
    Groups are ordered deterministically with shuffled ties balanced by dominant class.
    """
    rng = random.Random(seed)
    group_to_idxs: Dict[str, List[int]] = {}
    for idx, g in enumerate(groups):
        group_to_idxs.setdefault(g, []).append(idx)

    # Sort groups by dominant class to stratify group assignment across splits
    by_dom_class: Dict[int, List[str]] = {}
    for g, idxs in group_to_idxs.items():
        dom = Counter(labels[i] for i in idxs).most_common(1)[0][0]
        by_dom_class.setdefault(dom, []).append(g)

    train_idx: List[int] = []
    val_idx: List[int] = []
    test_idx: List[int] = []

    for dom, g_list in sorted(by_dom_class.items()):
        rng.shuffle(g_list)
        total = sum(len(group_to_idxs[g]) for g in g_list)
        t_goal = int(round(total * train_frac))
        v_goal = int(round(total * val_frac))
        t_cur = 0
        v_cur = 0
        for g in g_list:
            idxs = group_to_idxs[g]
            if t_cur < t_goal or (t_cur == 0 and len(g_list) >= 3):
                train_idx.extend(idxs)
                t_cur += len(idxs)
            elif v_cur < v_goal or (v_cur == 0 and len(g_list) >= 3):
                val_idx.extend(idxs)
                v_cur += len(idxs)
            else:
                test_idx.extend(idxs)

    return np.array(train_idx, dtype=np.int64), np.array(val_idx, dtype=np.int64), np.array(test_idx, dtype=np.int64)


def prepare_data():
    print(f"Loading parquet: {PARQUET_PATH}")
    df = pd.read_parquet(PARQUET_PATH)
    raw_count = len(df)
    print(f"Raw shard rows: {raw_count}, columns: {list(df.columns)}")

    # Audit missingness before filtering
    null_counts = {col: int(df[col].isna().sum()) for col in df.columns if col != "image"}

    # Clean & deduplicate
    seen_img_hashes = set()
    seen_ids = set()
    records = []
    raw_patches = []
    dup_img_count = 0
    invalid_img_count = 0
    missing_text_count = 0
    missing_target_count = 0

    for row in df.itertuples(index=False):
        rid = str(getattr(row, "id", ""))
        if rid in seen_ids:
            continue
        desc = getattr(row, "scene_description", None)
        if not isinstance(desc, str) or len(desc.strip()) < 10:
            missing_text_count += 1
            continue
        tgt = getattr(row, TARGET_COL, None)
        if not isinstance(tgt, str) or not tgt.strip():
            missing_target_count += 1
            continue
        tgt = tgt.strip().lower()
        img_bytes = _extract_image_bytes(getattr(row, "image", None))
        if img_bytes is None:
            invalid_img_count += 1
            continue
        ihash = hashlib.sha256(img_bytes).hexdigest()
        if ihash in seen_img_hashes:
            dup_img_count += 1
            continue
        patches = _image_to_patches(img_bytes)
        if patches is None:
            invalid_img_count += 1
            continue

        seen_ids.add(rid)
        seen_img_hashes.add(ihash)
        seq = getattr(row, "sequence", None)
        group_id = str(seq).strip() if isinstance(seq, str) and str(seq).strip() else f"img_{rid}"
        records.append(
            {
                "id": rid,
                "sequence_group": group_id,
                "region": str(getattr(row, "region", "")),
                "target": tgt,
                "weather": str(getattr(row, "weather", "")),
                "time_of_day": str(getattr(row, "time_of_day", "")),
                "road_type": str(getattr(row, "road_type", "")),
                "scene_description": desc.strip(),
                "image_sha256": ihash[:16],
            }
        )
        raw_patches.append(patches)

    # Filter to top MAX_CLASSES classes
    raw_class_counts = Counter(r["target"] for r in records)
    top_classes = [c for c, _ in raw_class_counts.most_common(MAX_CLASSES)]
    top_classes_sorted = sorted(top_classes)
    label_to_idx = {c: i for i, c in enumerate(top_classes_sorted)}

    filt_records = []
    filt_patches = []
    for r, p in zip(records, raw_patches):
        if r["target"] in label_to_idx:
            filt_records.append(r)
            filt_patches.append(p)

    # Optional deterministic cap to keep multi-seed CPU training crisp
    if len(filt_records) > MAX_SAMPLES:
        rng = random.Random(42)
        order = list(range(len(filt_records)))
        rng.shuffle(order)
        order = sorted(order[:MAX_SAMPLES])
        filt_records = [filt_records[i] for i in order]
        filt_patches = [filt_patches[i] for i in order]

    n = len(filt_records)
    labels = [label_to_idx[r["target"]] for r in filt_records]
    groups = [r["sequence_group"] for r in filt_records]

    train_idx, val_idx, test_idx = _group_aware_split(groups, labels, seed=42)
    split_assign = np.array([""] * n, dtype=object)
    split_assign[train_idx] = "train"
    split_assign[val_idx] = "val"
    split_assign[test_idx] = "test"

    # Verify ZERO sequence leakage
    tr_g = {groups[i] for i in train_idx}
    va_g = {groups[i] for i in val_idx}
    te_g = {groups[i] for i in test_idx}
    assert tr_g.isdisjoint(va_g) and tr_g.isdisjoint(te_g) and va_g.isdisjoint(te_g), "Sequence leakage!"

    # Save dataset_manifest.csv
    manifest_path = HERE / "dataset_manifest.csv"
    with manifest_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "id", "split", "sequence_group", "region", "target", "label_idx",
                "weather", "time_of_day", "road_type", "image_sha256", "text_len_chars",
            ],
        )
        writer.writeheader()
        for i, r in enumerate(filt_records):
            writer.writerow(
                {
                    "id": r["id"],
                    "split": split_assign[i],
                    "sequence_group": r["sequence_group"],
                    "region": r["region"],
                    "target": r["target"],
                    "label_idx": labels[i],
                    "weather": r["weather"],
                    "time_of_day": r["time_of_day"],
                    "road_type": r["road_type"],
                    "image_sha256": r["image_sha256"],
                    "text_len_chars": len(r["scene_description"]),
                }
            )

    # Fit TF-IDF + SVD strictly on TRAIN descriptions (zero leakage!)
    print("Fitting TF-IDF + TruncatedSVD on training split text...")
    train_texts = [filt_records[i]["scene_description"] for i in train_idx]
    tfidf = TfidfVectorizer(max_features=4000, ngram_range=(1, 2), sublinear_tf=True, min_df=2)
    X_tfidf_train = tfidf.fit_transform(train_texts)
    svd = TruncatedSVD(n_components=TEXT_DIM, random_state=42)
    svd.fit(X_tfidf_train)

    text_tokens = np.zeros((n, TEXT_TOKENS, TEXT_DIM), dtype=np.float32)
    for i, r in enumerate(filt_records):
        chunks = _chunk_text(r["scene_description"], TEXT_TOKENS)
        Xc = tfidf.transform(chunks)
        text_tokens[i] = svd.transform(Xc).astype(np.float32)

    # Standardize text tokens & image patches strictly using TRAIN stats
    txt_mean = text_tokens[train_idx].mean(axis=(0, 1), keepdims=True)
    txt_std = np.maximum(text_tokens[train_idx].std(axis=(0, 1), keepdims=True), 1e-5)
    text_tokens_std = (text_tokens - txt_mean) / txt_std

    img_patches = np.stack(filt_patches, axis=0).astype(np.float32)  # (N, 16, 768)
    img_mean = img_patches[train_idx].mean(axis=(0, 1), keepdims=True)
    img_std = np.maximum(img_patches[train_idx].std(axis=(0, 1), keepdims=True), 1e-5)
    img_patches_std = (img_patches - img_mean) / img_std

    y = np.array(labels, dtype=np.int64)

    # Save split summary
    def _dist(idxs: np.ndarray) -> Dict[str, int]:
        c = Counter(int(y[i]) for i in idxs)
        return {top_classes_sorted[k]: int(c.get(k, 0)) for k in range(len(top_classes_sorted))}

    split_summary = {
        "raw_shard_rows": raw_count,
        "raw_null_counts_excluding_image": null_counts,
        "duplicate_images_removed": dup_img_count,
        "invalid_images_removed": invalid_img_count,
        "missing_text_removed": missing_text_count,
        "missing_target_removed": missing_target_count,
        "raw_target_class_counts": dict(raw_class_counts.most_common()),
        "selected_classes": top_classes_sorted,
        "total_clean_paired_samples": n,
        "unique_sequence_groups": len(set(groups)),
        "sequence_leakage_verified_zero": True,
        "splits": {
            "train": {"count": int(len(train_idx)), "unique_groups": len(tr_g), "class_dist": _dist(train_idx)},
            "val": {"count": int(len(val_idx)), "unique_groups": len(va_g), "class_dist": _dist(val_idx)},
            "test": {"count": int(len(test_idx)), "unique_groups": len(te_g), "class_dist": _dist(test_idx)},
        },
    }
    (HERE / "split_summary.json").write_text(json.dumps(split_summary, indent=2), encoding="utf-8")
    (HERE / "training_config.json").write_text(json.dumps(CONFIG, indent=2), encoding="utf-8")

    # Save raw texts for noisy-text robustness test
    test_texts = [filt_records[i]["scene_description"] for i in test_idx]
    test_ids = [filt_records[i]["id"] for i in test_idx]

    return {
        "classes": top_classes_sorted,
        "text_x": text_tokens_std,
        "img_x": img_patches_std,
        "y": y,
        "train_idx": train_idx,
        "val_idx": val_idx,
        "test_idx": test_idx,
        "tfidf": tfidf,
        "svd": svd,
        "txt_mean_raw": txt_mean,
        "txt_std_raw": txt_std,
        "test_texts": test_texts,
        "test_ids": test_ids,
        "split_summary": split_summary,
    }


# ---------------------------------------------------------------------------
# Training, Evaluation & Robustness Helpers
# ---------------------------------------------------------------------------

def compute_metrics(y_true: np.ndarray, y_pred: np.ndarray, classes: List[str]) -> Dict:
    acc = float(accuracy_score(y_true, y_pred))
    mp, mr, mf1, _ = precision_recall_fscore_support(y_true, y_pred, average="macro", zero_division=0)
    _, _, wf1, _ = precision_recall_fscore_support(y_true, y_pred, average="weighted", zero_division=0)
    cp, cr, cf1, csup = precision_recall_fscore_support(
        y_true, y_pred, labels=list(range(len(classes))), average=None, zero_division=0
    )
    cm = confusion_matrix(y_true, y_pred, labels=list(range(len(classes))))
    per_class = {
        classes[i]: {
            "precision": round(float(cp[i]), 4),
            "recall": round(float(cr[i]), 4),
            "f1": round(float(cf1[i]), 4),
            "support": int(csup[i]),
        }
        for i in range(len(classes))
    }
    return {
        "accuracy": round(acc, 4),
        "macro_precision": round(float(mp), 4),
        "macro_recall": round(float(mr), 4),
        "macro_f1": round(float(mf1), 4),
        "weighted_f1": round(float(wf1), 4),
        "confusion_matrix": cm.tolist(),
        "per_class": per_class,
    }


def predict_batched(
    model: fm.Module,
    text_x: np.ndarray,
    img_x: np.ndarray,
    m_text: Optional[np.ndarray] = None,
    m_img: Optional[np.ndarray] = None,
    batch_size: int = 64,
) -> Tuple[np.ndarray, float]:
    n = text_x.shape[0]
    preds = []
    t0 = time.perf_counter()
    for start in range(0, n, batch_size):
        end = min(start + batch_size, n)
        mt = m_text[start:end] if m_text is not None else None
        mv = m_img[start:end] if m_img is not None else None
        logits = model.forward(text_x[start:end], img_x[start:end], mt, mv)
        preds.append(np.argmax(logits, axis=-1))
    elapsed = time.perf_counter() - t0
    return np.concatenate(preds, axis=0), (elapsed * 1000.0) / max(n, 1)


def train_one(
    model_name: str,
    model_factory,
    data: Dict,
    seed: int,
    save_artifacts: bool = False,
) -> Tuple[Dict, fm.Module, Dict]:
    rng = np.random.default_rng(seed)
    tr_idx, va_idx, te_idx = data["train_idx"], data["val_idx"], data["test_idx"]
    classes = data["classes"]
    y = data["y"]

    # Balanced class weights computed from TRAIN split only
    counts = np.bincount(y[tr_idx], minlength=len(classes)).astype(np.float32)
    class_w = counts.sum() / (len(classes) * np.maximum(counts, 1.0))

    model: fm.Module = model_factory(seed)
    opt = fm.AdamW(model.params_and_grads(), lr=LR, weight_decay=WEIGHT_DECAY, grad_clip=1.0)

    best_val_f1 = -1.0
    best_state = model.state_dict()
    best_epoch = 0
    bad_epochs = 0

    ep_list: List[int] = []
    tr_losses: List[float] = []
    va_f1s: List[float] = []

    t_start = time.perf_counter()
    for ep in range(1, EPOCHS + 1):
        # Cosine learning rate decay
        lr_ep = LR * (0.1 + 0.9 * 0.5 * (1.0 + np.cos(np.pi * (ep - 1) / max(EPOCHS - 1, 1))))
        perm = rng.permutation(tr_idx)
        batch_losses = []

        for s in range(0, len(perm), BATCH_SIZE):
            b = perm[s : s + BATCH_SIZE]
            model.zero_grad()
            logits = model.forward(data["text_x"][b], data["img_x"][b])
            loss, dlogits = fm.cross_entropy_loss(logits, y[b], class_w)
            model.backward(dlogits)
            opt.step(lr_override=float(lr_ep))
            batch_losses.append(loss)

        mean_loss = float(np.mean(batch_losses))
        va_pred, _ = predict_batched(model, data["text_x"][va_idx], data["img_x"][va_idx])
        _, _, va_mf1, _ = precision_recall_fscore_support(y[va_idx], va_pred, average="macro", zero_division=0)
        ep_list.append(ep)
        tr_losses.append(round(mean_loss, 5))
        va_f1s.append(round(float(va_mf1), 5))

        if va_mf1 > best_val_f1:
            best_val_f1 = float(va_mf1)
            best_state = model.state_dict()
            best_epoch = ep
            bad_epochs = 0
        else:
            bad_epochs += 1
            if bad_epochs >= PATIENCE:
                break

    train_duration = time.perf_counter() - t_start
    model.load_state_dict(best_state)

    te_pred, lat_ms = predict_batched(model, data["text_x"][te_idx], data["img_x"][te_idx])
    metrics = compute_metrics(y[te_idx], te_pred, classes)
    metrics.update(
        {
            "seed": seed,
            "best_epoch": best_epoch,
            "epochs_run": len(ep_list),
            "best_val_macro_f1": round(best_val_f1, 4),
            "training_duration_sec": round(train_duration, 3),
            "inference_latency_ms_per_sample": round(lat_ms, 4),
            "num_parameters": model.num_parameters(),
        }
    )

    if save_artifacts:
        # Checkpoint
        ckpt_dir = HERE / "checkpoints"
        ckpt_dir.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(ckpt_dir / f"{model_name}_seed{seed}.npz", **best_state)

        # Predictions CSV
        pred_dir = HERE / "predictions"
        pred_dir.mkdir(parents=True, exist_ok=True)
        with (pred_dir / f"{model_name}_seed{seed}_test_preds.csv").open("w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(["id", "y_true", "y_true_label", "y_pred", "y_pred_label"])
            for i, tid in enumerate(data["test_ids"]):
                yt = int(y[te_idx[i]])
                yp = int(te_pred[i])
                w.writerow([tid, yt, classes[yt], yp, classes[yp]])

        # Plots
        save_confusion_matrix_png(
            np.array(metrics["confusion_matrix"]),
            classes,
            f"{model_name} — Test Confusion Matrix (seed={seed})",
            HERE / "confusion_matrices" / f"{model_name}_seed{seed}.png",
        )
        save_training_curve_png(
            ep_list,
            tr_losses,
            va_f1s,
            f"{model_name} — Training Curve (seed={seed})",
            HERE / "training_curves" / f"{model_name}_seed{seed}.png",
        )

    history = {"epochs": ep_list, "train_loss": tr_losses, "val_macro_f1": va_f1s}
    return metrics, model, history


def aggregate_seeds(runs: List[Dict]) -> Dict:
    keys = ["accuracy", "macro_precision", "macro_recall", "macro_f1", "weighted_f1",
            "training_duration_sec", "inference_latency_ms_per_sample"]
    agg = {}
    for k in keys:
        vals = np.array([r[k] for r in runs], dtype=float)
        agg[k] = {"mean": round(float(vals.mean()), 4), "std": round(float(vals.std(ddof=0)), 4)}
    agg["num_parameters"] = runs[0]["num_parameters"]
    return agg


def add_text_noise(texts: List[str], seed: int = 42, drop_prob: float = 0.35, swap_prob: float = 0.15) -> List[str]:
    rng = random.Random(seed)
    noisy = []
    for t in texts:
        words = t.split()
        kept = [w for w in words if rng.random() > drop_prob]
        if not kept and words:
            kept = [words[0]]
        for i in range(len(kept)):
            if rng.random() < swap_prob and len(kept[i]) >= 4:
                chars = list(kept[i])
                j = rng.randrange(len(chars) - 1)
                chars[j], chars[j + 1] = chars[j + 1], chars[j]
                kept[i] = "".join(chars)
        noisy.append(" ".join(kept))
    return noisy


def run_missing_noisy_tests(model: fm.Module, data: Dict) -> Dict:
    """
    Missing-modality strategy (explicitly documented):
    - Absent text: replace token tensor with TRAIN-split mean token (zeros after standardization)
      AND set explicit indicator m_text = 0.0.
    - Absent image: replace patch tensor with TRAIN-split mean patch (zeros after standardization)
      AND set explicit indicator m_image = 0.0.
    """
    te_idx = data["test_idx"]
    y_te = data["y"][te_idx]
    classes = data["classes"]
    tx = data["text_x"][te_idx]
    ix = data["img_x"][te_idx]
    n = len(te_idx)

    # Train-split mean after standardization is 0.0 by construction; we compute it explicitly.
    tx_impute = np.broadcast_to(data["text_x"][data["train_idx"]].mean(axis=(0, 1), keepdims=True), tx.shape).copy()
    ix_impute = np.broadcast_to(data["img_x"][data["train_idx"]].mean(axis=(0, 1), keepdims=True), ix.shape).copy()

    ones = np.ones((n, 1), dtype=np.float32)
    zeros = np.zeros((n, 1), dtype=np.float32)

    # Build noisy text tensors
    noisy_texts = add_text_noise(data["test_texts"], seed=42, drop_prob=0.40, swap_prob=0.20)
    tx_noisy = np.zeros_like(tx)
    for i, t in enumerate(noisy_texts):
        chunks = _chunk_text(t, TEXT_TOKENS)
        Xc = data["tfidf"].transform(chunks)
        raw = data["svd"].transform(Xc).astype(np.float32)
        tx_noisy[i] = (raw - data["txt_mean_raw"][0]) / data["txt_std_raw"][0]

    # Build degraded image tensors (Gaussian noise + heavy blur/contrast drop)
    rng = np.random.default_rng(42)
    ix_degraded = (0.5 * ix + rng.normal(0.0, 1.0, size=ix.shape)).astype(np.float32)

    conditions = {
        "clean_both": (tx, ix, ones, ones),
        "missing_image_mean_impute": (tx, ix_impute, ones, zeros),
        "missing_text_mean_impute": (tx_impute, ix, zeros, ones),
        "noisy_text_40pct_drop": (tx_noisy, ix, ones, ones),
        "degraded_image_gauss_noise": (tx, ix_degraded, ones, ones),
    }

    out = {}
    for cond_name, (c_tx, c_ix, mt, mv) in conditions.items():
        preds, lat = predict_batched(model, c_tx, c_ix, mt, mv)
        m = compute_metrics(y_te, preds, classes)
        m["inference_latency_ms_per_sample"] = round(lat, 4)
        if hasattr(model, "last_gate_stats") and model.last_gate_stats:
            m["last_batch_gate_stats"] = model.last_gate_stats
        out[cond_name] = m
    return out


# ---------------------------------------------------------------------------
# Main Runner
# ---------------------------------------------------------------------------

def main() -> None:
    if not PARQUET_PATH.exists():
        raise FileNotFoundError(f"Missing downloaded shard: {PARQUET_PATH}")

    data = prepare_data()
    classes = data["classes"]
    n_cls = len(classes)
    t_dim, t_len = data["text_x"].shape[2], data["text_x"].shape[1]
    i_dim, i_len = data["img_x"].shape[2], data["img_x"].shape[1]

    print(
        f"Prepared dataset: {data['split_summary']['total_clean_paired_samples']} paired samples, "
        f"classes={classes}, splits=({len(data['train_idx'])}, {len(data['val_idx'])}, {len(data['test_idx'])})"
    )

    model_specs = [
        ("text_only", lambda s: fm.TextOnlyTransformer(t_dim, t_len, n_cls, seed=s, d_model=D_MODEL, n_heads=N_HEADS, d_ff=D_FF, n_layers=2)),
        ("image_only", lambda s: fm.ImageOnlyViT(i_dim, i_len, n_cls, seed=s, d_model=D_MODEL, n_heads=N_HEADS, d_ff=D_FF, n_layers=2)),
        ("early_fusion", lambda s: fm.EarlyFusionTransformer(t_dim, t_len, i_dim, i_len, n_cls, seed=s, d_model=D_MODEL, n_heads=N_HEADS, d_ff=D_FF, n_layers=2)),
        ("late_fusion", lambda s: fm.LateFusionModel(t_dim, t_len, i_dim, i_len, n_cls, seed=s, d_model=D_MODEL, n_heads=N_HEADS, d_ff=D_FF, n_layers=2)),
        ("gated_transformer", lambda s: fm.GatedTransformerFusion(t_dim, t_len, i_dim, i_len, n_cls, seed=s, d_model=D_MODEL, n_heads=N_HEADS, d_ff=D_FF, enc_layers=1, fusion_layers=2, use_gates=True, use_fusion_transformer=True)),
    ]

    comparison_rows = []
    per_class_rows = []
    best_f5_model = None
    all_summaries = {}

    for m_name, factory in model_specs:
        print(f"\n=== Training {m_name} across seeds {SEEDS} ===")
        runs = []
        histories = {}
        for idx, seed in enumerate(SEEDS):
            m, model_obj, hist = train_one(m_name, factory, data, seed, save_artifacts=(idx == 0))
            runs.append(m)
            histories[str(seed)] = hist
            print(
                f"  seed={seed}: acc={m['accuracy']:.4f} macro_f1={m['macro_f1']:.4f} "
                f"weighted_f1={m['weighted_f1']:.4f} best_ep={m['best_epoch']} time={m['training_duration_sec']:.1f}s"
            )
            if m_name == "gated_transformer" and idx == 0:
                best_f5_model = model_obj

        agg = aggregate_seeds(runs)
        payload = {"model": m_name, "classes": classes, "aggregate": agg, "seed_runs": runs, "seed0_history": histories[str(SEEDS[0])]}
        (HERE / f"{m_name}_results.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
        all_summaries[m_name] = agg

        comparison_rows.append(
            {
                "model": m_name,
                "num_parameters": agg["num_parameters"],
                "accuracy_mean": agg["accuracy"]["mean"],
                "accuracy_std": agg["accuracy"]["std"],
                "macro_precision_mean": agg["macro_precision"]["mean"],
                "macro_precision_std": agg["macro_precision"]["std"],
                "macro_recall_mean": agg["macro_recall"]["mean"],
                "macro_recall_std": agg["macro_recall"]["std"],
                "macro_f1_mean": agg["macro_f1"]["mean"],
                "macro_f1_std": agg["macro_f1"]["std"],
                "weighted_f1_mean": agg["weighted_f1"]["mean"],
                "weighted_f1_std": agg["weighted_f1"]["std"],
                "train_sec_mean": agg["training_duration_sec"]["mean"],
                "latency_ms_mean": agg["inference_latency_ms_per_sample"]["mean"],
            }
        )
        for cls_name, stats in runs[0]["per_class"].items():
            per_class_rows.append({"model": m_name, "seed": SEEDS[0], "class": cls_name, **stats})

    # Write fusion_comparison.csv & per_class_results.csv
    with (HERE / "fusion_comparison.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(comparison_rows[0].keys()))
        w.writeheader()
        w.writerows(comparison_rows)

    with (HERE / "per_class_results.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(per_class_rows[0].keys()))
        w.writeheader()
        w.writerows(per_class_rows)

    # STEP 5A: Ablation studies (using seed=42 for crisp apples-to-apples comparison)
    print("\n=== Running Ablation Studies (seed=42) ===")
    ablation_specs = [
        ("ungated_fusion_transformer", lambda s: fm.GatedTransformerFusion(t_dim, t_len, i_dim, i_len, n_cls, seed=s, d_model=D_MODEL, n_heads=N_HEADS, d_ff=D_FF, enc_layers=1, fusion_layers=2, use_gates=False, use_fusion_transformer=True)),
        ("gated_pooling_mlp", lambda s: fm.GatedTransformerFusion(t_dim, t_len, i_dim, i_len, n_cls, seed=s, d_model=D_MODEL, n_heads=N_HEADS, d_ff=D_FF, enc_layers=1, fusion_layers=2, use_gates=True, use_fusion_transformer=False)),
    ]
    ablation_out = {
        "text_only_alone": json.loads((HERE / "text_only_results.json").read_text())["seed_runs"][0],
        "image_only_alone": json.loads((HERE / "image_only_results.json").read_text())["seed_runs"][0],
        "full_gated_transformer": json.loads((HERE / "gated_transformer_results.json").read_text())["seed_runs"][0],
    }
    for a_name, a_factory in ablation_specs:
        m, _, _ = train_one(a_name, a_factory, data, seed=SEEDS[0], save_artifacts=False)
        ablation_out[a_name] = m
        print(f"  ablation {a_name}: acc={m['accuracy']:.4f} macro_f1={m['macro_f1']:.4f}")
    (HERE / "ablation_results.json").write_text(json.dumps(ablation_out, indent=2), encoding="utf-8")

    # STEP 5B: Missing & noisy modality robustness tests on trained F5 (seed=42)
    print("\n=== Running Missing/Noisy Modality Robustness Tests (F5 seed=42) ===")
    assert best_f5_model is not None
    miss_out = run_missing_noisy_tests(best_f5_model, data)
    for k, v in miss_out.items():
        print(f"  {k}: acc={v['accuracy']:.4f} macro_f1={v['macro_f1']:.4f}")
    (HERE / "missing_modality_results.json").write_text(
        json.dumps(
            {
                "strategy": CONFIG["missing_modality_strategy"],
                "evaluated_model": "gated_transformer (seed=42)",
                "conditions": miss_out,
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    print("\n=== ALL GATED TRANSFORMER EXPERIMENTS COMPLETED ===")


if __name__ == "__main__":
    main()
