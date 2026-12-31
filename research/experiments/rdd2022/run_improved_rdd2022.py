"""
UrbanPulse Phase II — RDD2022 Baseline Improvement, Error Diagnosis,
and Cross-Country vs Country-Stratified Evaluation.

Does NOT modify any original artifacts (evaluation_results.json,
predictions.csv, rdd2022_xgb_region_baseline.json, or production code).

Creates:
  - country_stratified_split.json
  - country_stratified_manifest.csv
  - improved_evaluation_results.json
  - error_diagnosis.json
  - improved_rdd2022_v2.json (XGBoost v2 checkpoint)
  - improved_confusion_matrix_stratified.png
"""

from __future__ import annotations

import csv
import json
import math
import random
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np
import xgboost as xgb
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run_rdd2022_experiment as base  # noqa: E402

CLASS_CODES = base.CLASS_CODES
CLASS_NAMES = base.CLASS_NAMES
IOU_THRESHOLDS = base.IOU_THRESHOLDS
SEED = 42


def true_ap_101(recalls: np.ndarray, precisions: np.ndarray, n_tp_total: int) -> float:
    """Strict 101-point COCO AP that returns 0.0 when TP=0 (no 1/101 floor artifact)."""
    if n_tp_total == 0 or len(recalls) == 0:
        return 0.0
    mrec = np.concatenate(([0.0], recalls, [1.0]))
    mpre = np.concatenate(([0.0], precisions, [0.0]))
    for i in range(len(mpre) - 2, -1, -1):
        mpre[i] = max(mpre[i], mpre[i + 1])
    ap = 0.0
    for r in np.linspace(0.0, 1.0, 101):
        inds = np.where(mrec >= r)[0]
        ap += float(mpre[inds[0]]) if len(inds) else 0.0
    return ap / 101.0


def eval_class_ap_strict(
    gt_by_img: Dict[str, List[Dict]],
    preds: List[Dict],
    cls_id: int,
    iou_thr: float,
) -> Tuple[float, int, int]:
    cls_gt = {}
    matched = {}
    n_gt = 0
    for img_id, boxes in gt_by_img.items():
        b = [x["box"] for x in boxes if x["cls"] == cls_id]
        cls_gt[img_id] = b
        matched[img_id] = np.zeros(len(b), dtype=bool)
        n_gt += len(b)
    c_preds = sorted([p for p in preds if p["cls"] == cls_id], key=lambda x: -x["score"])
    if n_gt == 0 or not c_preds:
        return 0.0, 0, n_gt
    tp = np.zeros(len(c_preds), dtype=np.float64)
    fp = np.zeros(len(c_preds), dtype=np.float64)
    for i, p in enumerate(c_preds):
        gbs = cls_gt.get(p["img_id"], [])
        bi, bj = 0.0, -1
        for j, gb in enumerate(gbs):
            v = base.iou_xyxy(p["box"], gb)
            if v > bi:
                bi, bj = v, j
        if bi >= iou_thr and bj >= 0 and not matched[p["img_id"]][bj]:
            tp[i] = 1.0
            matched[p["img_id"]][bj] = True
        else:
            fp[i] = 1.0
    tp_cum = np.cumsum(tp)
    fp_cum = np.cumsum(fp)
    rec = tp_cum / max(n_gt, 1)
    prec = tp_cum / np.maximum(tp_cum + fp_cum, 1e-12)
    return true_ap_101(rec, prec, int(tp_cum[-1])), int(tp_cum[-1]), n_gt


# ---------------------------------------------------------------------------
# Experiment B: Diagnosis of Original 458 Predictions & Proposal Recall
# ---------------------------------------------------------------------------

def diagnose_original_baseline(test_recs: List[Dict]) -> Dict:
    pred_path = HERE / "predictions.csv"
    preds_v1: List[Dict] = []
    with pred_path.open("r", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            preds_v1.append(
                {
                    "img_id": row["img_id"],
                    "cls": int(row["class_id"]),
                    "score": float(row["score"]),
                    "box": (float(row["x1"]), float(row["y1"]), float(row["x2"]), float(row["y2"])),
                }
            )

    by_img_pred = defaultdict(list)
    for p in preds_v1:
        by_img_pred[p["img_id"]].append(p)

    # 1. Localized-but-misclassified boxes (class-agnostic IoU >= 0.50)
    misclassified_localized = []
    # 2. Oracle recall of original fixed-grid proposals
    oracle_hits_50 = 0
    oracle_hits_30 = 0
    total_gt = 0
    oracle_by_cls = Counter()
    gt_by_cls = Counter()
    best_iou_list = []

    fp_by_country = Counter()
    pred_by_country = Counter()
    gt_by_country = Counter()

    for r in test_recs:
        c = r["country"]
        gt_by_country[c] += len(r["boxes"])
        props = base.generate_proposals(r["width"], r["height"])
        for gb in r["boxes"]:
            total_gt += 1
            gt_by_cls[CLASS_CODES[gb["cls"]]] += 1
            best_i = max((base.iou_xyxy(pb, gb["box"]) for pb in props), default=0.0)
            best_iou_list.append(best_i)
            if best_i >= 0.50:
                oracle_hits_50 += 1
                oracle_by_cls[CLASS_CODES[gb["cls"]]] += 1
            if best_i >= 0.30:
                oracle_hits_30 += 1

        used_gt = set()
        for p in sorted(by_img_pred.get(r["img_id"], []), key=lambda x: -x["score"]):
            pred_by_country[c] += 1
            bi, bj = 0.0, -1
            for j, gb in enumerate(r["boxes"]):
                if j in used_gt:
                    continue
                v = base.iou_xyxy(p["box"], gb["box"])
                if v > bi:
                    bi, bj = v, j
            if bi >= 0.50 and bj >= 0:
                used_gt.add(bj)
                if p["cls"] != r["boxes"][bj]["cls"]:
                    misclassified_localized.append(
                        {
                            "img_id": r["img_id"],
                            "country": c,
                            "gt_code": CLASS_CODES[r["boxes"][bj]["cls"]],
                            "pred_code": CLASS_CODES[p["cls"]],
                            "score": round(p["score"], 4),
                            "iou": round(bi, 4),
                            "gt_box": [round(x, 1) for x in r["boxes"][bj]["box"]],
                            "pred_box": [round(x, 1) for x in p["box"]],
                        }
                    )
            else:
                fp_by_country[c] += 1

    # Strict AP (fixing 1/101 floor) on original v1 predictions
    gt_map = {r["img_id"]: r["boxes"] for r in test_recs}
    strict_ap_v1 = {}
    for cid in range(4):
        ap50, tp_c, ngt = eval_class_ap_strict(gt_map, preds_v1, cid, 0.50)
        strict_ap_v1[CLASS_CODES[cid]] = {"strict_ap50": round(ap50, 4), "tp_total_any_thr": tp_c, "gt_boxes": ngt}

    return {
        "total_v1_predictions": len(preds_v1),
        "total_gt_boxes": total_gt,
        "oracle_proposal_recall_iou50": round(oracle_hits_50 / max(total_gt, 1), 4),
        "oracle_proposal_hits_iou50": oracle_hits_50,
        "oracle_proposal_recall_iou30": round(oracle_hits_30 / max(total_gt, 1), 4),
        "oracle_proposal_hits_iou30": oracle_hits_30,
        "mean_best_proposal_iou": round(float(np.mean(best_iou_list)), 4),
        "oracle_hits_iou50_by_class": {CLASS_CODES[i]: {"hits": oracle_by_cls[CLASS_CODES[i]], "gt": gt_by_cls[CLASS_CODES[i]]} for i in range(4)},
        "misclassified_but_localized_iou50": misclassified_localized,
        "predictions_by_country": dict(pred_by_country.most_common()),
        "background_fp_by_country": dict(fp_by_country.most_common()),
        "gt_boxes_by_country": dict(gt_by_country.most_common()),
        "strict_ap_v1_no_floor_artifact": strict_ap_v1,
    }


# ---------------------------------------------------------------------------
# Experiment A: Country-Stratified Split (zero SHA-256 duplicates)
# ---------------------------------------------------------------------------

def build_country_stratified_split(all_recs: List[Dict]) -> Tuple[List[Dict], List[Dict], List[Dict], Dict]:
    rng = random.Random(SEED)
    by_country = defaultdict(list)
    for r in all_recs:
        by_country[r["country"]].append(r)

    tr, va, te = [], [], []
    summary = {}
    for c, recs in sorted(by_country.items()):
        # Sort by sha256 then deterministic shuffle to prevent near-adjacent filename leakage
        recs_copy = list(recs)
        rng.shuffle(recs_copy)
        n = len(recs_copy)
        n_tr = max(1, int(round(0.60 * n)))
        n_va = max(1, int(round(0.20 * n)))
        if n_tr + n_va >= n:
            n_va = max(1, n - n_tr - 1)
        c_tr = recs_copy[:n_tr]
        c_va = recs_copy[n_tr : n_tr + n_va]
        c_te = recs_copy[n_tr + n_va :]
        tr.extend(c_tr)
        va.extend(c_va)
        te.extend(c_te)
        summary[c] = {"total": n, "train": len(c_tr), "valid": len(c_va), "test": len(c_te)}

    def split_dist(recs: List[Dict]) -> Dict:
        bc = Counter(b["cls"] for r in recs for b in r["boxes"])
        return {
            "images": len(recs),
            "total_boxes": sum(len(r["boxes"]) for r in recs),
            "class_box_counts": {f"{CLASS_CODES[i]}_{CLASS_NAMES[i]}": int(bc[i]) for i in range(4)},
            "countries": dict(Counter(r["country"] for r in recs).most_common()),
        }

    # Verify zero duplicate SHA-256 across splits
    s_tr = {r["sha256"] for r in tr}
    s_va = {r["sha256"] for r in va}
    s_te = {r["sha256"] for r in te}
    assert s_tr.isdisjoint(s_va) and s_tr.isdisjoint(s_te) and s_va.isdisjoint(s_te)

    split_json = {
        "seed": SEED,
        "strategy": "Country-stratified 60/20/20 split across all 300 unique RDD2022 images",
        "sha256_leakage_verified_zero": True,
        "per_country_counts": summary,
        "splits": {"train": split_dist(tr), "valid": split_dist(va), "test": split_dist(te)},
        "img_ids": {
            "train": [r["img_id"] for r in tr],
            "valid": [r["img_id"] for r in va],
            "test": [r["img_id"] for r in te],
        },
    }
    (HERE / "country_stratified_split.json").write_text(json.dumps(split_json, indent=2), encoding="utf-8")

    with (HERE / "country_stratified_manifest.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["img_id", "stratified_split", "orig_split", "country", "width", "height", "sha256", "num_boxes"])
        for s_name, recs in [("train", tr), ("valid", va), ("test", te)]:
            for r in recs:
                w.writerow([r["img_id"], s_name, r["split"], r["country"], r["width"], r["height"], r["sha256"], len(r["boxes"])])

    return tr, va, te, split_json


# ---------------------------------------------------------------------------
# Experiment D: Improved Detector v2 (Denser Proposals + 78-dim Features + Hard Negatives)
# ---------------------------------------------------------------------------

def generate_proposals_v2(W: int, H: int) -> List[Tuple[float, float, float, float]]:
    """Denser multi-scale + aspect-ratio proposals covering full road surface."""
    props = []
    configs = [
        (0.14, 0.22, 0.14, 0.16),  # small / narrow cracks
        (0.24, 0.22, 0.15, 0.15),  # medium square
        (0.16, 0.38, 0.16, 0.18),  # tall longitudinal D00
        (0.46, 0.16, 0.18, 0.14),  # wide transverse D10
        (0.36, 0.36, 0.18, 0.18),  # large alligator D20 / pothole D40
        (0.55, 0.42, 0.22, 0.22),  # big distress zones
    ]
    y_min = int(0.18 * H)
    for wf, hf, sx, sy in configs:
        bw = max(16.0, wf * W)
        bh = max(16.0, hf * H)
        step_x = max(12.0, sx * W)
        step_y = max(12.0, sy * H)
        y = float(y_min)
        while y + bh <= H + 1.0:
            x = 0.0
            while x + bw <= W + 1.0:
                props.append((x, y, min(float(W), x + bw), min(float(H), y + bh)))
                x += step_x
            y += step_y
    return props


def extract_features_v2(arr_rgb: np.ndarray, box: Tuple[float, float, float, float]) -> np.ndarray:
    """78-dim descriptor: v1 46-dim + 16-dim 4x4 gradient energy + 16-dim local contrast/dark-crack maps."""
    f46 = base.extract_patch_features(arr_rgb, box)
    H, W, _ = arr_rgb.shape
    x1 = int(max(0, min(W - 2, round(box[0]))))
    y1 = int(max(0, min(H - 2, round(box[1]))))
    x2 = int(max(x1 + 2, min(W, round(box[2]))))
    y2 = int(max(y1 + 2, min(H, round(box[3]))))
    crop_im = Image.fromarray(arr_rgb[y1:y2, x1:x2]).resize((32, 32), Image.BILINEAR)
    c_arr = np.asarray(crop_im, dtype=np.float32) / 255.0
    gray = 0.299 * c_arr[:, :, 0] + 0.587 * c_arr[:, :, 1] + 0.114 * c_arr[:, :, 2]

    gx = np.diff(gray, axis=1, prepend=gray[:, :1])
    gy = np.diff(gray, axis=0, prepend=gray[:1, :])
    mag = np.sqrt(gx * gx + gy * gy)
    grad_grid = mag.reshape(4, 8, 4, 8).mean(axis=(1, 3)).ravel().astype(np.float32)

    g_med = float(np.median(gray))
    dark_mask = (gray < g_med - 0.08).astype(np.float32)
    dark_grid = dark_mask.reshape(4, 8, 4, 8).mean(axis=(1, 3)).ravel().astype(np.float32)

    return np.concatenate([f46, grad_grid, dark_grid])


def train_and_eval_v2(
    split_label: str,
    tr_recs: List[Dict],
    va_recs: List[Dict],
    te_recs: List[Dict],
    save_model: bool = False,
) -> Dict:
    rng = random.Random(SEED)
    X_tr, y_tr = [], []

    for r in tr_recs:
        with Image.open(r["path"]) as im:
            arr = np.asarray(im.convert("RGB"), dtype=np.uint8)
        for b in r["boxes"]:
            X_tr.append(extract_features_v2(arr, b["box"]))
            y_tr.append(b["cls"])

        props = generate_proposals_v2(r["width"], r["height"])
        # Hard-negative mining: near-misses (0.10 <= IoU < 0.35) + random easy negatives
        hard_negs, easy_negs = [], []
        for pb in props:
            max_iou = max((base.iou_xyxy(pb, gb["box"]) for gb in r["boxes"]), default=0.0)
            if 0.10 <= max_iou < 0.35:
                hard_negs.append(pb)
            elif max_iou < 0.10:
                easy_negs.append(pb)
        rng.shuffle(hard_negs)
        rng.shuffle(easy_negs)
        chosen_neg = hard_negs[:4] + easy_negs[:4]
        for nb in chosen_neg:
            X_tr.append(extract_features_v2(arr, nb))
            y_tr.append(4)

    X_tr = np.stack(X_tr, axis=0)
    y_tr = np.array(y_tr, dtype=np.int32)
    counts = np.bincount(y_tr, minlength=5).astype(np.float32)
    cw = counts.sum() / (5.0 * np.maximum(counts, 1.0))

    t0 = time.perf_counter()
    clf = xgb.XGBClassifier(
        n_estimators=180,
        max_depth=6,
        learning_rate=0.06,
        subsample=0.85,
        colsample_bytree=0.80,
        objective="multi:softprob",
        num_class=5,
        eval_metric="mlogloss",
        random_state=SEED,
        n_jobs=4,
    )
    clf.fit(X_tr, y_tr, sample_weight=cw[y_tr])
    train_sec = time.perf_counter() - t0

    model_size_kb = 0.0
    if save_model:
        mp = HERE / "improved_rdd2022_v2.json"
        clf.save_model(str(mp))
        model_size_kb = round(mp.stat().st_size / 1024.0, 2)

    def infer(recs: List[Dict], floor: float = 0.25) -> Tuple[List[Dict], float]:
        preds = []
        ti = time.perf_counter()
        for r in recs:
            with Image.open(r["path"]) as im:
                arr = np.asarray(im.convert("RGB"), dtype=np.uint8)
            props = generate_proposals_v2(r["width"], r["height"])
            feats = np.stack([extract_features_v2(arr, pb) for pb in props], axis=0)
            probs = clf.predict_proba(feats)
            raw = []
            for idx, pb in enumerate(props):
                cp = probs[idx, :4]
                bc = int(np.argmax(cp))
                sc = float(cp[bc])
                if sc >= floor:
                    raw.append({"img_id": r["img_id"], "cls": bc, "score": sc, "box": pb})
            preds.extend(base.nms_per_class(raw, 0.35))
        lat_ms = ((time.perf_counter() - ti) * 1000.0) / max(len(recs), 1)
        return preds, lat_ms

    # Tune threshold on valid split ONLY
    val_preds, _ = infer(va_recs, floor=0.25)
    best_thr, best_vf1 = 0.45, -1.0
    for thr in [0.30, 0.35, 0.40, 0.45, 0.50, 0.55, 0.60, 0.65]:
        fp = [p for p in val_preds if p["score"] >= thr]
        f1s = []
        for c in range(4):
            tp = fpc = fn = 0
            for r in va_recs:
                gbs = [b["box"] for b in r["boxes"] if b["cls"] == c]
                pbs = sorted([p["box"] for p in fp if p["img_id"] == r["img_id"] and p["cls"] == c])
                used = set()
                for pb in pbs:
                    bi, bj = 0.0, -1
                    for j, gb in enumerate(gbs):
                        if j in used:
                            continue
                        v = base.iou_xyxy(pb, gb)
                        if v > bi:
                            bi, bj = v, j
                    if bi >= 0.50 and bj >= 0:
                        tp += 1
                        used.add(bj)
                    else:
                        fpc += 1
                fn += len(gbs) - len(used)
            pv = tp / max(tp + fpc, 1)
            rv = tp / max(tp + fn, 1)
            f1s.append((2 * pv * rv) / max(pv + rv, 1e-12))
        mf1 = float(np.mean(f1s))
        if mf1 > best_vf1:
            best_vf1 = mf1
            best_thr = thr

    # Held-out test evaluation
    te_preds_all, lat_ms = infer(te_recs, floor=0.25)
    te_preds_thr = [p for p in te_preds_all if p["score"] >= best_thr]
    gt_map = {r["img_id"]: r["boxes"] for r in te_recs}

    per_class = []
    cm = np.zeros((5, 5), dtype=np.int64)
    for c in range(4):
        ap50, tp_any, ngt = eval_class_ap_strict(gt_map, te_preds_all, c, 0.50)
        ap_all = float(np.mean([eval_class_ap_strict(gt_map, te_preds_all, c, thr)[0] for thr in IOU_THRESHOLDS]))
        tp = fp = fn = 0
        for r in te_recs:
            gbs = [b["box"] for b in r["boxes"] if b["cls"] == c]
            pbs = sorted([p for p in te_preds_thr if p["img_id"] == r["img_id"] and p["cls"] == c], key=lambda x: -x["score"])
            used = set()
            for p in pbs:
                bi, bj = 0.0, -1
                for j, gb in enumerate(gbs):
                    if j in used:
                        continue
                    v = base.iou_xyxy(p["box"], gb)
                    if v > bi:
                        bi, bj = v, j
                if bi >= 0.50 and bj >= 0:
                    tp += 1
                    used.add(bj)
                else:
                    fp += 1
            fn += len(gbs) - len(used)
        pv = tp / max(tp + fp, 1)
        rv = tp / max(tp + fn, 1)
        f1v = (2 * pv * rv) / max(pv + rv, 1e-12)
        per_class.append({
            "code": CLASS_CODES[c], "gt_boxes": ngt, "tp": tp, "fp": fp, "fn": fn,
            "tp_any_thr": tp_any, "precision": round(pv, 4), "recall": round(rv, 4),
            "f1": round(f1v, 4), "ap50": round(ap50, 4), "ap50_95": round(ap_all, 4),
        })

    for r in te_recs:
        gbs = r["boxes"]
        pbs = sorted([p for p in te_preds_thr if p["img_id"] == r["img_id"]], key=lambda x: -x["score"])
        used = set()
        for p in pbs:
            bi, bj = 0.0, -1
            for j, gb in enumerate(gbs):
                if j in used:
                    continue
                v = base.iou_xyxy(p["box"], gb["box"])
                if v > bi:
                    bi, bj = v, j
            if bi >= 0.50 and bj >= 0:
                cm[gbs[bj]["cls"], p["cls"]] += 1
                used.add(bj)
            else:
                cm[4, p["cls"]] += 1
        for j, gb in enumerate(gbs):
            if j not in used:
                cm[gb["cls"], 4] += 1

    # Also measure oracle recall of v2 proposals on test split
    oracle_50 = 0
    total_gt = 0
    for r in te_recs:
        props = generate_proposals_v2(r["width"], r["height"])
        for gb in r["boxes"]:
            total_gt += 1
            if max((base.iou_xyxy(pb, gb["box"]) for pb in props), default=0.0) >= 0.50:
                oracle_50 += 1

    res = {
        "split": split_label,
        "model": "improved_xgb_region_detector_v2 (78-dim + hard-neg mining + dense proposals + NMS)",
        "train_regions": int(len(y_tr)),
        "val_tuned_conf_threshold": best_thr,
        "val_best_macro_f1": round(best_vf1, 4),
        "oracle_proposal_recall_v2_iou50": round(oracle_50 / max(total_gt, 1), 4),
        "mAP_50_strict": round(float(np.mean([x["ap50"] for x in per_class])), 4),
        "mAP_50_95_strict": round(float(np.mean([x["ap50_95"] for x in per_class])), 4),
        "macro_precision": round(float(np.mean([x["precision"] for x in per_class])), 4),
        "macro_recall": round(float(np.mean([x["recall"] for x in per_class])), 4),
        "macro_f1": round(float(np.mean([x["f1"] for x in per_class])), 4),
        "total_test_predictions": len(te_preds_thr),
        "training_duration_sec": round(train_sec, 2),
        "inference_latency_ms_per_image": round(lat_ms, 2),
        "model_size_kb": model_size_kb,
        "per_class": per_class,
        "confusion_matrix": cm.tolist(),
    }
    if save_model:
        base.save_confusion_matrix_png(cm, CLASS_CODES + ["BG"], HERE / "improved_confusion_matrix_stratified.png")
    return res


def main() -> None:
    tr_orig, _ = base.load_split("train")
    va_orig, _ = base.load_split("valid")
    te_orig, _ = base.load_split("test")
    all_recs = tr_orig + va_orig + te_orig

    print("=== Running Experiment B: Error Diagnosis on v1 ===")
    diag = diagnose_original_baseline(te_orig)
    (HERE / "error_diagnosis.json").write_text(json.dumps(diag, indent=2), encoding="utf-8")
    print(json.dumps({
        "oracle_v1_iou50": diag["oracle_proposal_recall_iou50"],
        "oracle_v1_iou30": diag["oracle_proposal_recall_iou30"],
        "mean_best_iou_v1": diag["mean_best_proposal_iou"],
        "misclassified_localized": diag["misclassified_but_localized_iou50"],
    }, indent=2))

    print("\n=== Running Experiment A: Country-Stratified Split ===")
    tr_s, va_s, te_s, split_s_json = build_country_stratified_split(all_recs)
    print("Stratified counts:", split_s_json["per_country_counts"])

    print("\n=== Running Experiment D: Improved Detector v2 (Cross-Country Split) ===")
    res_cc = train_and_eval_v2("original_cross_country", tr_orig, va_orig, te_orig, save_model=False)
    print(json.dumps({k: res_cc[k] for k in ["oracle_proposal_recall_v2_iou50", "mAP_50_strict", "mAP_50_95_strict", "macro_f1", "total_test_predictions", "val_tuned_conf_threshold"]}, indent=2))

    print("\n=== Running Experiment D: Improved Detector v2 (Country-Stratified Split) ===")
    res_cs = train_and_eval_v2("country_stratified", tr_s, va_s, te_s, save_model=True)
    print(json.dumps({k: res_cs[k] for k in ["oracle_proposal_recall_v2_iou50", "mAP_50_strict", "mAP_50_95_strict", "macro_f1", "total_test_predictions", "val_tuned_conf_threshold", "model_size_kb"]}, indent=2))

    out = {"diagnosis": diag, "improved_v2_cross_country": res_cc, "improved_v2_country_stratified": res_cs}
    (HERE / "improved_evaluation_results.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    print("\n=== ALL IMPROVED RDD2022 EXPERIMENTS DONE ===")


if __name__ == "__main__":
    main()
