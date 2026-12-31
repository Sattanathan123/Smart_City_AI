"""
UrbanPulse Phase II — Reproducible Offline RDD2022 Road Damage Detection Evaluation.

Data source:
  Verified 4-class YOLO export of official RDD2022 (dronefreak/RDD2022, cc-by-sa-4.0;
  derived from Figshare doi:10.6084/m9.figshare.21431547, CC BY 4.0).

Classes:
  0: D00 - longitudinal_crack
  1: D10 - transverse_crack
  2: D20 - alligator_crack
  3: D40 - pothole

HONEST BASELINE NOTE:
  This host has no NVIDIA GPU (12 CPU cores only) and enforces Windows Application
  Control policies that block third-party native DLLs. We therefore implement and
  evaluate an honest, fully trained **classical_region_detector_baseline**
  (multi-scale edge/gradient/orientation/texture region descriptor + balanced
  XGBoost classifier + per-class Non-Maximum Suppression), clearly distinguished
  from YOLO and Faster R-CNN deep detectors (which remain documented as compute/
  runtime-blocked on this host).
"""

from __future__ import annotations

import csv
import hashlib
import json
import math
import platform
import random
import time
from collections import Counter
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
import sklearn
import xgboost as xgb
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[2]
DATA_ROOT = REPO_ROOT / "ML" / "datasets" / "raw" / "rdd2022_subset" / "data"

CLASS_CODES = ["D00", "D10", "D20", "D40"]
CLASS_NAMES = ["longitudinal_crack", "transverse_crack", "alligator_crack", "pothole"]
CLASS_COLORS = [
    (239, 68, 68),   # D00 red
    (245, 158, 11),  # D10 amber
    (59, 130, 246),  # D20 blue
    (16, 185, 129),  # D40 green
]
SEED = 42
IOU_THRESHOLDS = [round(0.50 + 0.05 * k, 2) for k in range(10)]  # 0.50..0.95
MAX_NEG_PER_IMG = 4
NMS_IOU = 0.40


# ---------------------------------------------------------------------------
# Font helpers for Pillow plots
# ---------------------------------------------------------------------------

def _font(size: int = 13, bold: bool = False) -> ImageFont.ImageFont:
    candidates = (
        [r"C:\Windows\Fonts\segoeuib.ttf", r"C:\Windows\Fonts\arialbd.ttf"]
        if bold
        else [r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\arial.ttf"]
    )
    for c in candidates:
        if Path(c).exists():
            try:
                return ImageFont.truetype(c, size)
            except Exception:
                pass
    return ImageFont.load_default()


# ---------------------------------------------------------------------------
# Geometry & Metrics
# ---------------------------------------------------------------------------

def iou_xyxy(a: Tuple[float, float, float, float], b: Tuple[float, float, float, float]) -> float:
    ax1, ay1, ax2, ay2 = a
    bx1, by1, bx2, by2 = b
    ix1 = max(ax1, bx1)
    iy1 = max(ay1, by1)
    ix2 = min(ax2, bx2)
    iy2 = min(ay2, by2)
    iw = max(0.0, ix2 - ix1)
    ih = max(0.0, iy2 - iy1)
    inter = iw * ih
    if inter <= 0.0:
        return 0.0
    ua = max(0.0, ax2 - ax1) * max(0.0, ay2 - ay1)
    ub = max(0.0, bx2 - bx1) * max(0.0, by2 - by1)
    denom = ua + ub - inter
    return inter / denom if denom > 0.0 else 0.0


def nms_per_class(dets: List[Dict], iou_thr: float = NMS_IOU) -> List[Dict]:
    kept: List[Dict] = []
    for cls in range(len(CLASS_NAMES)):
        c_dets = sorted([d for d in dets if d["cls"] == cls], key=lambda x: -x["score"])
        while c_dets:
            top = c_dets.pop(0)
            kept.append(top)
            c_dets = [d for d in c_dets if iou_xyxy(top["box"], d["box"]) < iou_thr]
    return kept


def compute_ap_101(recalls: np.ndarray, precisions: np.ndarray) -> float:
    """COCO 101-point interpolated AP."""
    if len(recalls) == 0:
        return 0.0
    mrec = np.concatenate(([0.0], recalls, [1.0]))
    mpre = np.concatenate(([1.0], precisions, [0.0]))
    for i in range(len(mpre) - 2, -1, -1):
        mpre[i] = max(mpre[i], mpre[i + 1])
    recall_levels = np.linspace(0.0, 1.0, 101)
    ap = 0.0
    for r in recall_levels:
        inds = np.where(mrec >= r)[0]
        ap += float(mpre[inds[0]]) if len(inds) else 0.0
    return ap / 101.0


def evaluate_class_ap(
    gt_by_img: Dict[str, List[Dict]],
    preds: List[Dict],
    cls_id: int,
    iou_thr: float,
) -> Tuple[float, np.ndarray, np.ndarray, int]:
    """Return (AP, recalls, precisions, n_gt) for a single class & IoU threshold."""
    cls_gt: Dict[str, List[Tuple[float, float, float, float]]] = {}
    matched: Dict[str, np.ndarray] = {}
    n_gt = 0
    for img_id, boxes in gt_by_img.items():
        b = [x["box"] for x in boxes if x["cls"] == cls_id]
        cls_gt[img_id] = b
        matched[img_id] = np.zeros(len(b), dtype=bool)
        n_gt += len(b)

    c_preds = sorted([p for p in preds if p["cls"] == cls_id], key=lambda x: -x["score"])
    if n_gt == 0 or len(c_preds) == 0:
        return 0.0, np.array([]), np.array([]), n_gt

    tp = np.zeros(len(c_preds), dtype=np.float64)
    fp = np.zeros(len(c_preds), dtype=np.float64)
    for i, p in enumerate(c_preds):
        img_id = p["img_id"]
        gbs = cls_gt.get(img_id, [])
        best_iou = 0.0
        best_j = -1
        for j, gb in enumerate(gbs):
            val = iou_xyxy(p["box"], gb)
            if val > best_iou:
                best_iou = val
                best_j = j
        if best_iou >= iou_thr and best_j >= 0 and not matched[img_id][best_j]:
            tp[i] = 1.0
            matched[img_id][best_j] = True
        else:
            fp[i] = 1.0

    tp_cum = np.cumsum(tp)
    fp_cum = np.cumsum(fp)
    rec = tp_cum / max(n_gt, 1)
    prec = tp_cum / np.maximum(tp_cum + fp_cum, 1e-12)
    return compute_ap_101(rec, prec), rec, prec, n_gt


# ---------------------------------------------------------------------------
# Feature Extraction (Pure NumPy — Edge, Orientation, Intensity & Texture)
# ---------------------------------------------------------------------------

def extract_patch_features(arr_rgb: np.ndarray, box: Tuple[float, float, float, float]) -> np.ndarray:
    """
    Extract a 46-dim scale-normalized road-damage descriptor from an RGB crop:
      - Box geometry (aspect ratio, rel_area, rel_cx, rel_cy, rel_w, rel_h) [6]
      - RGB & grayscale summary (mean, std, p10, p50, p90, dark-pixel frac) [12]
      - 8-bin gradient orientation histogram (Sobel-like finite differences) [8]
      - Vertical vs horizontal edge ratio & gradient magnitude stats [4]
      - 4x4 spatial grid mean luminance (normalized) [16]
    """
    H, W, _ = arr_rgb.shape
    x1 = int(max(0, min(W - 2, round(box[0]))))
    y1 = int(max(0, min(H - 2, round(box[1]))))
    x2 = int(max(x1 + 2, min(W, round(box[2]))))
    y2 = int(max(y1 + 2, min(H, round(box[3]))))

    bw = (x2 - x1) / max(W, 1)
    bh = (y2 - y1) / max(H, 1)
    cx = (0.5 * (x1 + x2)) / max(W, 1)
    cy = (0.5 * (y1 + y2)) / max(H, 1)
    aspect = bw / max(bh, 1e-4)
    area = bw * bh
    geom = np.array([aspect, area, cx, cy, bw, bh], dtype=np.float32)

    crop = arr_rgb[y1:y2, x1:x2]
    # Resize crop to 32x32 for fixed-length descriptor
    crop_im = Image.fromarray(crop).resize((32, 32), Image.BILINEAR)
    c_arr = np.asarray(crop_im, dtype=np.float32) / 255.0
    gray = 0.299 * c_arr[:, :, 0] + 0.587 * c_arr[:, :, 1] + 0.114 * c_arr[:, :, 2]

    rgb_mean = c_arr.mean(axis=(0, 1))
    rgb_std = c_arr.std(axis=(0, 1))
    g_mean = float(gray.mean())
    g_std = float(gray.std())
    p10, p50, p90 = np.percentile(gray, [10, 50, 90])
    dark_frac = float(np.mean(gray < (g_mean - 0.5 * max(g_std, 1e-4))))
    color_stats = np.concatenate([rgb_mean, rgb_std, [g_mean, g_std, p10, p50, p90, dark_frac]]).astype(np.float32)

    # Gradients & orientation histogram
    gx = np.diff(gray, axis=1, prepend=gray[:, :1])
    gy = np.diff(gray, axis=0, prepend=gray[:1, :])
    mag = np.sqrt(gx * gx + gy * gy)
    ang = np.arctan2(gy, gx) % math.pi  # unsigned [0, pi)
    hist, _ = np.histogram(ang.ravel(), bins=8, range=(0.0, math.pi), weights=mag.ravel())
    hist = hist / max(float(hist.sum()), 1e-6)

    gx_abs = float(np.mean(np.abs(gx)))
    gy_abs = float(np.mean(np.abs(gy)))
    hv_ratio = gx_abs / max(gy_abs, 1e-5)
    g_stats = np.array([float(mag.mean()), float(mag.std()), float(np.percentile(mag, 90)), hv_ratio], dtype=np.float32)

    # 4x4 spatial luminance grid (centered relative to crop mean)
    grid = (gray.reshape(4, 8, 4, 8).mean(axis=(1, 3)) - g_mean).ravel().astype(np.float32)

    return np.concatenate([geom, color_stats, hist.astype(np.float32), g_stats, grid])


# ---------------------------------------------------------------------------
# Dataset Loading & Audit
# ---------------------------------------------------------------------------

def load_split(split_name: str) -> Tuple[List[Dict], Dict]:
    img_dir = DATA_ROOT / "images" / split_name / "shard_000"
    lbl_dir = DATA_ROOT / "labels" / split_name / "shard_000"
    records = []
    corrupt = 0
    missing_lbl = 0
    invalid_box = 0
    box_counts = Counter()

    for img_path in sorted(img_dir.glob("*.jpg")):
        lbl_path = lbl_dir / f"{img_path.stem}.txt"
        if not lbl_path.exists():
            missing_lbl += 1
            continue
        raw = img_path.read_bytes()
        sha = hashlib.sha256(raw).hexdigest()[:16]
        try:
            with Image.open(img_path) as im:
                im = im.convert("RGB")
                W, H = im.size
        except Exception:
            corrupt += 1
            continue

        boxes = []
        txt = lbl_path.read_text(encoding="utf-8", errors="ignore").strip()
        if txt:
            for line in txt.splitlines():
                parts = line.strip().split()
                if len(parts) < 5:
                    invalid_box += 1
                    continue
                try:
                    cid = int(float(parts[0]))
                    cx, cy, bw, bh = map(float, parts[1:5])
                    if not (0 <= cid < len(CLASS_NAMES)):
                        invalid_box += 1
                        continue
                    x1 = max(0.0, (cx - bw / 2.0) * W)
                    y1 = max(0.0, (cy - bh / 2.0) * H)
                    x2 = min(float(W), (cx + bw / 2.0) * W)
                    y2 = min(float(H), (cy + bh / 2.0) * H)
                    if x2 <= x1 + 1.0 or y2 <= y1 + 1.0:
                        invalid_box += 1
                        continue
                    boxes.append({"cls": cid, "box": (x1, y1, x2, y2)})
                    box_counts[cid] += 1
                except Exception:
                    invalid_box += 1

        records.append(
            {
                "img_id": img_path.stem,
                "split": split_name,
                "country": "_".join(img_path.stem.split("_")[:-1]),
                "path": str(img_path),
                "width": W,
                "height": H,
                "sha256": sha,
                "boxes": boxes,
            }
        )

    stats = {
        "images": len(records),
        "corrupt_images": corrupt,
        "missing_labels": missing_lbl,
        "invalid_boxes": invalid_box,
        "empty_background_images": sum(1 for r in records if len(r["boxes"]) == 0),
        "total_boxes": sum(len(r["boxes"]) for r in records),
        "class_box_counts": {f"{CLASS_CODES[i]}_{CLASS_NAMES[i]}": int(box_counts[i]) for i in range(4)},
        "countries": dict(Counter(r["country"] for r in records).most_common()),
    }
    return records, stats


# ---------------------------------------------------------------------------
# Candidate Proposal Generation (Multi-Scale Road-Area Grid)
# ---------------------------------------------------------------------------

def generate_proposals(W: int, H: int) -> List[Tuple[float, float, float, float]]:
    """Deterministic multi-scale proposals focused on road surface region (lower 78% of frame)."""
    props: List[Tuple[float, float, float, float]] = []
    # (window_w_frac, window_h_frac, stride_x_frac, stride_y_frac)
    configs = [
        (0.24, 0.22, 0.20, 0.18),
        (0.16, 0.34, 0.20, 0.22),  # tall longitudinal cracks
        (0.42, 0.18, 0.22, 0.18),  # wide transverse cracks
        (0.38, 0.34, 0.25, 0.22),  # alligator / large pothole regions
    ]
    y_min = int(0.22 * H)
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


# ---------------------------------------------------------------------------
# Plotting Helpers
# ---------------------------------------------------------------------------

def save_confusion_matrix_png(cm: np.ndarray, labels: List[str], out_path: Path) -> None:
    n = len(labels)
    cell = 92
    lp, tp, rp, bp = 155, 76, 32, 100
    w, h = lp + n * cell + rp, tp + n * cell + bp
    im = Image.new("RGB", (w, h), (255, 255, 255))
    dr = ImageDraw.Draw(im)
    dr.text((lp, 18), "RDD2022 Baseline Confusion Matrix (IoU>=0.50)", fill=(15, 23, 42), font=_font(17, True))
    dr.text((lp, 44), "Rows: Actual | Columns: Predicted (incl. background = FN / FP)", fill=(71, 85, 105), font=_font(11))
    rs = np.maximum(cm.sum(axis=1, keepdims=True), 1)
    norm = cm / rs
    for i in range(n):
        dr.text((14, tp + i * cell + 36), labels[i], fill=(30, 41, 59), font=_font(12))
        for j in range(n):
            x0, y0 = lp + j * cell, tp + i * cell
            v = float(norm[i, j])
            color = (int(242 - 208 * v), int(246 - 170 * v), int(252 - 90 * v))
            dr.rectangle([x0, y0, x0 + cell - 2, y0 + cell - 2], fill=color, outline=(226, 232, 240))
            tc = (255, 255, 255) if v > 0.55 else (15, 23, 42)
            dr.text((x0 + 30, y0 + 28), str(int(cm[i, j])), fill=tc, font=_font(14, True))
            dr.text((x0 + 24, y0 + 50), f"{v*100:.1f}%", fill=tc, font=_font(11))
    for j in range(n):
        dr.text((lp + j * cell + 14, tp + n * cell + 12), labels[j][:10], fill=(30, 41, 59), font=_font(12))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    im.save(out_path)


def save_pr_curve_png(curves: Dict[str, Tuple[np.ndarray, np.ndarray, float]], out_path: Path) -> None:
    w, h = 760, 460
    pl, pr, pt, pb = 70, 34, 62, 72
    pw, ph = w - pl - pr, h - pt - pb
    im = Image.new("RGB", (w, h), (255, 255, 255))
    dr = ImageDraw.Draw(im)
    dr.text((pl, 18), "RDD2022 Precision-Recall Curves (IoU = 0.50)", fill=(15, 23, 42), font=_font(17, True))
    for k in range(5):
        gy = pt + int(ph * k / 4)
        gx = pl + int(pw * k / 4)
        dr.line([(pl, gy), (pl + pw, gy)], fill=(229, 231, 235))
        dr.line([(gx, pt), (gx, pt + ph)], fill=(229, 231, 235))
        dr.text((28, gy - 7), f"{1.0 - k*0.25:.2f}", fill=(71, 85, 105), font=_font(11))
        dr.text((gx - 12, pt + ph + 8), f"{k*0.25:.2f}", fill=(71, 85, 105), font=_font(11))
    dr.rectangle([pl, pt, pl + pw, pt + ph], outline=(148, 163, 184))

    lx = pl
    for idx, (label, (rec, prec, ap)) in enumerate(curves.items()):
        col = CLASS_COLORS[idx % len(CLASS_COLORS)]
        if len(rec) >= 2:
            step = max(1, len(rec) // 120)
            pts = [(pl + int(pw * float(rec[k])), pt + ph - int(ph * float(prec[k]))) for k in range(0, len(rec), step)]
            pts.append((pl + int(pw * float(rec[-1])), pt + ph - int(ph * float(prec[-1]))))
            dr.line(pts, fill=col, width=3)
        dr.line([(lx, h - 24), (lx + 22, h - 24)], fill=col, width=3)
        dr.text((lx + 28, h - 32), f"{label} (AP={ap:.3f})", fill=(30, 41, 59), font=_font(11, True))
        lx += 172
    im.save(out_path)


def save_class_bar_png(per_class: List[Dict], out_path: Path) -> None:
    w, h = 760, 420
    pl, pr, pt, pb = 64, 30, 62, 68
    pw, ph = w - pl - pr, h - pt - pb
    im = Image.new("RGB", (w, h), (255, 255, 255))
    dr = ImageDraw.Draw(im)
    dr.text((pl, 18), "RDD2022 Class-Wise Detection Performance (Baseline)", fill=(15, 23, 42), font=_font(17, True))
    for k in range(5):
        gy = pt + int(ph * k / 4)
        dr.line([(pl, gy), (pl + pw, gy)], fill=(229, 231, 235))
        dr.text((22, gy - 7), f"{1.0 - k*0.25:.2f}", fill=(71, 85, 105), font=_font(11))
    dr.rectangle([pl, pt, pl + pw, pt + ph], outline=(148, 163, 184))

    metrics = [("precision", (37, 99, 235)), ("recall", (16, 185, 129)), ("f1", (234, 88, 12)), ("ap50", (124, 58, 237))]
    gw = pw / len(per_class)
    bw = int(gw * 0.18)
    for i, row in enumerate(per_class):
        gx = pl + int(i * gw) + 18
        for m_i, (mk, col) in enumerate(metrics):
            val = float(row[mk])
            bh = int(ph * max(0.0, min(1.0, val)))
            x0 = gx + m_i * (bw + 4)
            y0 = pt + ph - bh
            dr.rectangle([x0, y0, x0 + bw, pt + ph], fill=col)
        dr.text((gx, pt + ph + 10), f"{row['code']} ({row['gt_boxes']})", fill=(30, 41, 59), font=_font(12, True))
    lx = pl
    for mk, col in metrics:
        dr.rectangle([lx, h - 28, lx + 14, h - 14], fill=col)
        dr.text((lx + 20, h - 29), mk.upper(), fill=(30, 41, 59), font=_font(11, True))
        lx += 130
    im.save(out_path)


def save_detection_pair(rec: Dict, pred_boxes: List[Dict], out_path: Path, tag: str) -> None:
    with Image.open(rec["path"]) as raw_im:
        gt_im = raw_im.convert("RGB").resize((420, 420), Image.BILINEAR)
        pr_im = gt_im.copy()
    sx = 420.0 / max(rec["width"], 1)
    sy = 420.0 / max(rec["height"], 1)
    dg = ImageDraw.Draw(gt_im)
    dp = ImageDraw.Draw(pr_im)
    for b in rec["boxes"]:
        x1, y1, x2, y2 = b["box"]
        col = CLASS_COLORS[b["cls"]]
        dg.rectangle([x1 * sx, y1 * sy, x2 * sx, y2 * sy], outline=col, width=3)
        dg.text((x1 * sx + 2, max(0, y1 * sy - 14)), CLASS_CODES[b["cls"]], fill=col, font=_font(12, True))
    for p in pred_boxes:
        x1, y1, x2, y2 = p["box"]
        col = CLASS_COLORS[p["cls"]]
        dp.rectangle([x1 * sx, y1 * sy, x2 * sx, y2 * sy], outline=col, width=3)
        dp.text((x1 * sx + 2, max(0, y1 * sy - 14)), f"{CLASS_CODES[p['cls']]} {p['score']:.2f}", fill=col, font=_font(11, True))

    canvas = Image.new("RGB", (856, 468), (248, 250, 252))
    canvas.paste(gt_im, (4, 42))
    canvas.paste(pr_im, (432, 42))
    dc = ImageDraw.Draw(canvas)
    dc.text((8, 10), f"GT — {rec['img_id']} ({tag})", fill=(15, 23, 42), font=_font(14, True))
    dc.text((436, 10), f"Predicted ({len(pred_boxes)} boxes)", fill=(15, 23, 42), font=_font(14, True))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path)


# ---------------------------------------------------------------------------
# Main Pipeline
# ---------------------------------------------------------------------------

def main() -> None:
    t_total = time.perf_counter()
    rng = random.Random(SEED)

    # Step 1: Load & Audit splits
    train_recs, tr_stats = load_split("train")
    val_recs, va_stats = load_split("valid")
    test_recs, te_stats = load_split("test")
    all_recs = train_recs + val_recs + test_recs

    # Duplicate SHA-256 check across splits
    split_shas = {
        s: {r["sha256"] for r in recs}
        for s, recs in [("train", train_recs), ("valid", val_recs), ("test", test_recs)]
    }
    dup_tr_va = len(split_shas["train"] & split_shas["valid"])
    dup_tr_te = len(split_shas["train"] & split_shas["test"])
    dup_va_te = len(split_shas["valid"] & split_shas["test"])

    # Save dataset_manifest.csv
    with (HERE / "dataset_manifest.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["img_id", "split", "country", "width", "height", "sha256", "num_boxes", "D00", "D10", "D20", "D40"])
        for r in all_recs:
            cc = Counter(b["cls"] for b in r["boxes"])
            w.writerow([r["img_id"], r["split"], r["country"], r["width"], r["height"], r["sha256"],
                        len(r["boxes"]), cc[0], cc[1], cc[2], cc[3]])

    print("Audit stats:", {"train": tr_stats["images"], "valid": va_stats["images"], "test": te_stats["images"],
                           "dup_cross_split": (dup_tr_va, dup_tr_te, dup_va_te)})

    # Step 2: Build region training set (positive GT boxes + hard/random background windows)
    X_tr, y_tr = [], []
    for r in train_recs:
        with Image.open(r["path"]) as im:
            arr = np.asarray(im.convert("RGB"), dtype=np.uint8)
        for b in r["boxes"]:
            X_tr.append(extract_patch_features(arr, b["box"]))
            y_tr.append(b["cls"])
        props = generate_proposals(r["width"], r["height"])
        rng.shuffle(props)
        neg_added = 0
        for pbox in props:
            if all(iou_xyxy(pbox, gb["box"]) < 0.15 for gb in r["boxes"]):
                X_tr.append(extract_patch_features(arr, pbox))
                y_tr.append(4)  # background class
                neg_added += 1
                if neg_added >= MAX_NEG_PER_IMG:
                    break

    X_tr = np.stack(X_tr, axis=0)
    y_tr = np.array(y_tr, dtype=np.int32)
    print(f"Training samples (regions): {len(y_tr)}, dist={dict(Counter(y_tr.tolist()))}")

    # Step 3: Train XGBoost region classifier baseline
    cls_counts = np.bincount(y_tr, minlength=5).astype(np.float32)
    cls_w = cls_counts.sum() / (5.0 * np.maximum(cls_counts, 1.0))
    sw = cls_w[y_tr]

    t_fit = time.perf_counter()
    clf = xgb.XGBClassifier(
        n_estimators=140,
        max_depth=5,
        learning_rate=0.08,
        subsample=0.85,
        colsample_bytree=0.85,
        objective="multi:softprob",
        num_class=5,
        eval_metric="mlogloss",
        random_state=SEED,
        n_jobs=4,
    )
    clf.fit(X_tr, y_tr, sample_weight=sw)
    train_sec = time.perf_counter() - t_fit

    model_path = HERE / "rdd2022_xgb_region_baseline.json"
    clf.save_model(str(model_path))
    model_size_kb = round(model_path.stat().st_size / 1024.0, 2)

    # Inference helper on any split
    def infer_split(recs: List[Dict], score_floor: float = 0.20) -> Tuple[List[Dict], float]:
        all_preds: List[Dict] = []
        t0 = time.perf_counter()
        for r in recs:
            with Image.open(r["path"]) as im:
                arr = np.asarray(im.convert("RGB"), dtype=np.uint8)
            props = generate_proposals(r["width"], r["height"])
            feats = np.stack([extract_patch_features(arr, pb) for pb in props], axis=0)
            probs = clf.predict_proba(feats)
            raw_dets = []
            for p_i, pb in enumerate(props):
                c_probs = probs[p_i, :4]
                best_c = int(np.argmax(c_probs))
                sc = float(c_probs[best_c])
                if sc >= score_floor:
                    raw_dets.append({"img_id": r["img_id"], "cls": best_c, "score": sc, "box": pb})
            kept = nms_per_class(raw_dets, NMS_IOU)
            all_preds.extend(kept)
        elapsed_ms = ((time.perf_counter() - t0) * 1000.0) / max(len(recs), 1)
        return all_preds, elapsed_ms

    # Tune confidence threshold on VALID split ONLY (zero test leakage!)
    val_preds, _ = infer_split(val_recs, score_floor=0.20)
    val_gt = {r["img_id"]: r["boxes"] for r in val_recs}
    best_thr, best_val_f1 = 0.35, -1.0
    for thr in [0.25, 0.30, 0.35, 0.40, 0.45, 0.50, 0.55]:
        fp_filt = [p for p in val_preds if p["score"] >= thr]
        f1s = []
        for c in range(4):
            tp = fp = fn = 0
            for r in val_recs:
                gbs = [b["box"] for b in r["boxes"] if b["cls"] == c]
                pbs = sorted([p["box"] for p in fp_filt if p["img_id"] == r["img_id"] and p["cls"] == c])
                used = set()
                for pb in pbs:
                    best_iou, best_j = 0.0, -1
                    for j, gb in enumerate(gbs):
                        if j in used:
                            continue
                        val = iou_xyxy(pb, gb)
                        if val > best_iou:
                            best_iou, best_j = val, j
                    if best_iou >= 0.50 and best_j >= 0:
                        tp += 1
                        used.add(best_j)
                    else:
                        fp += 1
                fn += len(gbs) - len(used)
            p_v = tp / max(tp + fp, 1)
            r_v = tp / max(tp + fn, 1)
            f1s.append((2 * p_v * r_v) / max(p_v + r_v, 1e-12))
        mf1 = float(np.mean(f1s))
        if mf1 > best_val_f1:
            best_val_f1 = mf1
            best_thr = thr
    print(f"Validation-tuned confidence threshold: {best_thr} (val macro-F1@0.5={best_val_f1:.4f})")

    # Evaluate on held-out TEST split
    test_preds_all, inf_lat_ms = infer_split(test_recs, score_floor=0.20)
    test_gt = {r["img_id"]: r["boxes"] for r in test_recs}
    test_preds_thr = [p for p in test_preds_all if p["score"] >= best_thr]

    # Save predictions.csv
    with (HERE / "predictions.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["img_id", "class_id", "class_code", "class_name", "score", "x1", "y1", "x2", "y2"])
        for p in test_preds_thr:
            w.writerow([
                p["img_id"], p["cls"], CLASS_CODES[p["cls"]], CLASS_NAMES[p["cls"]],
                round(p["score"], 4), *[round(v, 2) for v in p["box"]],
            ])

    # Compute mAP@0.5, mAP@0.5:0.95, PR curves, and per-class P/R/F1 at best_thr
    per_class_rows = []
    pr_curves = {}
    cm = np.zeros((5, 5), dtype=np.int64)  # 4 classes + background (index 4)

    for c in range(4):
        ap50, rec_c, prec_c, n_gt = evaluate_class_ap(test_gt, test_preds_all, c, 0.50)
        aps_all = [evaluate_class_ap(test_gt, test_preds_all, c, thr)[0] for thr in IOU_THRESHOLDS]
        ap50_95 = float(np.mean(aps_all))
        pr_curves[CLASS_CODES[c]] = (rec_c, prec_c, ap50)

        # P/R/F1 at tuned threshold & IoU=0.50
        tp = fp = fn = 0
        for r in test_recs:
            gbs = [b["box"] for b in r["boxes"] if b["cls"] == c]
            pbs = sorted([p for p in test_preds_thr if p["img_id"] == r["img_id"] and p["cls"] == c], key=lambda x: -x["score"])
            used = set()
            for p in pbs:
                bi, bj = 0.0, -1
                for j, gb in enumerate(gbs):
                    if j in used:
                        continue
                    v = iou_xyxy(p["box"], gb)
                    if v > bi:
                        bi, bj = v, j
                if bi >= 0.50 and bj >= 0:
                    tp += 1
                    used.add(bj)
                else:
                    fp += 1
            fn += len(gbs) - len(used)
        prec_v = tp / max(tp + fp, 1)
        rec_v = tp / max(tp + fn, 1)
        f1_v = (2 * prec_v * rec_v) / max(prec_v + rec_v, 1e-12)
        per_class_rows.append(
            {
                "class_id": c,
                "code": CLASS_CODES[c],
                "class_name": CLASS_NAMES[c],
                "gt_boxes": n_gt,
                "tp": tp,
                "fp": fp,
                "fn": fn,
                "precision": round(prec_v, 4),
                "recall": round(rec_v, 4),
                "f1": round(f1_v, 4),
                "ap50": round(ap50, 4),
                "ap50_95": round(ap50_95, 4),
            }
        )

    # Full 5x5 detection confusion matrix (incl. background)
    for r in test_recs:
        gbs = r["boxes"]
        pbs = sorted([p for p in test_preds_thr if p["img_id"] == r["img_id"]], key=lambda x: -x["score"])
        used_gt = set()
        for p in pbs:
            bi, bj = 0.0, -1
            for j, gb in enumerate(gbs):
                if j in used_gt:
                    continue
                v = iou_xyxy(p["box"], gb["box"])
                if v > bi:
                    bi, bj = v, j
            if bi >= 0.50 and bj >= 0:
                cm[gbs[bj]["cls"], p["cls"]] += 1
                used_gt.add(bj)
            else:
                cm[4, p["cls"]] += 1  # FP against background
        for j, gb in enumerate(gbs):
            if j not in used_gt:
                cm[gb["cls"], 4] += 1  # FN missed detection

    map50 = round(float(np.mean([r["ap50"] for r in per_class_rows])), 4)
    map50_95 = round(float(np.mean([r["ap50_95"] for r in per_class_rows])), 4)
    macro_p = round(float(np.mean([r["precision"] for r in per_class_rows])), 4)
    macro_r = round(float(np.mean([r["recall"] for r in per_class_rows])), 4)
    macro_f1 = round(float(np.mean([r["f1"] for r in per_class_rows])), 4)

    # Save CSV & JSON outputs
    with (HERE / "per_class_metrics.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(per_class_rows[0].keys()))
        w.writeheader()
        w.writerows(per_class_rows)

    training_config = {
        "dataset": "dronefreak/RDD2022 (4-class YOLO export of official RDD2022)",
        "official_source": "https://doi.org/10.6084/m9.figshare.21431547 (CC BY 4.0)",
        "mirror_license": "cc-by-sa-4.0",
        "detector_type": "classical_region_detector_baseline (XGBoost multi-scale region classifier + NMS)",
        "weights_origin": "trained_from_scratch_on_rdd2022_train_split",
        "deep_detectors_status": {
            "yolo_baseline": "NOT_RUN (no NVIDIA GPU on host; CPU-only + WDAC DLL risk)",
            "faster_rcnn_baseline": "NOT_RUN (no NVIDIA GPU on host; torch/torchvision not installed)",
            "urbanpulse_proposed_detector": "NOT_IMPLEMENTED (no custom detector architecture in repo)",
        },
        "classes": {str(i): f"{CLASS_CODES[i]}_{CLASS_NAMES[i]}" for i in range(4)},
        "seed": SEED,
        "xgb_params": {"n_estimators": 140, "max_depth": 5, "learning_rate": 0.08, "subsample": 0.85, "colsample_bytree": 0.85},
        "nms_iou_threshold": NMS_IOU,
        "tuned_conf_threshold_from_val": best_thr,
        "environment": {"python": platform.python_version(), "xgboost": xgb.__version__, "scikit_learn": sklearn.__version__, "numpy": np.__version__},
    }
    (HERE / "training_config.json").write_text(json.dumps(training_config, indent=2), encoding="utf-8")

    eval_results = {
        "model": "classical_region_detector_baseline (XGBoost + 46-dim descriptor + NMS)",
        "audit": {"train": tr_stats, "valid": va_stats, "test": te_stats,
                  "cross_split_sha256_duplicates": {"train_valid": dup_tr_va, "train_test": dup_tr_te, "valid_test": dup_va_te}},
        "test_summary": {
            "mAP_50": map50,
            "mAP_50_95": map50_95,
            "macro_precision": macro_p,
            "macro_recall": macro_r,
            "macro_f1": macro_f1,
            "conf_threshold_val_tuned": best_thr,
            "inference_latency_ms_per_image": round(inf_lat_ms, 2),
            "training_duration_sec": round(train_sec, 2),
            "model_size_kb": model_size_kb,
            "n_trees_per_class": 140,
            "total_trees": 700,
            "total_test_predictions": len(test_preds_thr),
        },
        "per_class": per_class_rows,
        "confusion_matrix_labels": CLASS_CODES + ["BG"],
        "confusion_matrix": cm.tolist(),
    }
    (HERE / "evaluation_results.json").write_text(json.dumps(eval_results, indent=2), encoding="utf-8")

    # Step 5: Visual outputs
    save_confusion_matrix_png(cm, CLASS_CODES + ["BG"], HERE / "confusion_matrix.png")
    save_pr_curve_png(pr_curves, HERE / "precision_recall_curve.png")
    save_class_bar_png(per_class_rows, HERE / "class_performance.png")

    # Save 6 detection examples (3 best hits, 3 failure/missed cases)
    ex_dir = HERE / "detection_examples"
    scored_imgs = []
    for r in test_recs:
        if not r["boxes"]:
            continue
        p_img = [p for p in test_preds_thr if p["img_id"] == r["img_id"]]
        hits = sum(1 for gb in r["boxes"] if any(p["cls"] == gb["cls"] and iou_xyxy(p["box"], gb["box"]) >= 0.50 for p in p_img))
        scored_imgs.append((hits, -len(r["boxes"]), r, p_img))
    scored_imgs.sort(key=lambda x: (-x[0], x[1]))
    for idx, (hits, _, r, p_img) in enumerate(scored_imgs[:3]):
        save_detection_pair(r, p_img, ex_dir / f"success_{idx+1}_{r['img_id']}.png", f"hits={hits}/{len(r['boxes'])}")
    for idx, (hits, _, r, p_img) in enumerate(scored_imgs[-3:]):
        save_detection_pair(r, p_img, ex_dir / f"failure_{idx+1}_{r['img_id']}.png", f"hits={hits}/{len(r['boxes'])}")

    print("\n=== RDD2022 EVALUATION COMPLETE ===")
    print(json.dumps(eval_results["test_summary"], indent=2))
    print(f"Total pipeline time: {time.perf_counter() - t_total:.1f}s")


if __name__ == "__main__":
    main()
