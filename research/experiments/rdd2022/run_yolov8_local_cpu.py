"""
Real local CPU training & dual-split evaluation of COCO-pretrained YOLOv8s
on the exact audited 300-image RDD2022 dataset.

Creates strictly separate evaluations on:
  1. Country-stratified held-out test split (country_stratified_split.json)
  2. Original cross-country held-out test split (dataset_manifest.csv)

Does NOT modify v1/v2 XGBoost results or production application code.
"""

from __future__ import annotations

import csv
import json
import random
import shutil
import time
from pathlib import Path
from typing import Dict, List

import numpy as np
import pandas as pd
import torch
import yaml

# NumPy 2.4 removed np.trapz in favor of np.trapezoid; alias for ultralytics 8.3.55 compatibility.
if not hasattr(np, "trapz"):
    np.trapz = np.trapezoid

# PyTorch 2.6+ defaults torch.load(..., weights_only=True), which breaks ultralytics 8.3.55 checkpoint loading.
_orig_torch_load = torch.load


def _compat_torch_load(*args, **kwargs):
    kwargs.setdefault("weights_only", False)
    return _orig_torch_load(*args, **kwargs)


torch.load = _compat_torch_load

from ultralytics import YOLO

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[2]
RAW_DATA = REPO_ROOT / "ML" / "datasets" / "raw" / "rdd2022_subset" / "data"
WORK = HERE / "yolov8_runs"
CLASS_NAMES = [
    "D00_longitudinal_crack",
    "D10_transverse_crack",
    "D20_alligator_crack",
    "D40_pothole",
]

SEED = 42
MODEL_WEIGHTS = "yolov8s.pt"
EPOCHS = 10
BATCH = 8
IMGSZ = 416


def build_raw_index() -> Dict[str, Dict]:
    idx: Dict[str, Dict] = {}
    for split in ("train", "valid", "test"):
        img_dir = RAW_DATA / "images" / split / "shard_000"
        lbl_dir = RAW_DATA / "labels" / split / "shard_000"
        for im in img_dir.glob("*.jpg"):
            lbl = lbl_dir / f"{im.stem}.txt"
            if lbl.exists():
                idx[im.stem] = {"img": im, "lbl": lbl, "orig_split": split}
    return idx


def materialize_yolo_split(name: str, split_ids: Dict[str, List[str]], raw_idx: Dict[str, Dict]) -> Path:
    sdir = WORK / name
    if sdir.exists():
        shutil.rmtree(sdir)
    for s in ("train", "val", "test"):
        (sdir / "images" / s).mkdir(parents=True, exist_ok=True)
        (sdir / "labels" / s).mkdir(parents=True, exist_ok=True)
        for img_id in split_ids[s]:
            item = raw_idx[img_id]
            shutil.copy2(item["img"], sdir / "images" / s / f"{img_id}.jpg")
            shutil.copy2(item["lbl"], sdir / "labels" / s / f"{img_id}.txt")
    yp = sdir / "data.yaml"
    yp.write_text(
        yaml.safe_dump(
            {
                "path": str(sdir.resolve()),
                "train": "images/train",
                "val": "images/val",
                "test": "images/test",
                "nc": 4,
                "names": {i: CLASS_NAMES[i] for i in range(4)},
            }
        ),
        encoding="utf-8",
    )
    return yp


def eval_on_split(model: YOLO, yaml_path: Path, tag: str, train_sec: float, model_size_mb: float) -> Dict:
    m = model.val(
        data=str(yaml_path),
        split="test",
        imgsz=IMGSZ,
        batch=BATCH,
        device="cpu",
        workers=0,
        conf=0.001,
        iou=0.60,
        project=str(WORK),
        name=f"eval_{tag}",
        exist_ok=True,
        plots=True,
    )
    per_class = []
    for i, cname in enumerate(CLASS_NAMES):
        per_class.append(
            {
                "class_id": i,
                "class_name": cname,
                "precision": round(float(m.box.p[i]), 4) if i < len(m.box.p) else 0.0,
                "recall": round(float(m.box.r[i]), 4) if i < len(m.box.r) else 0.0,
                "ap50": round(float(m.box.ap50[i]), 4) if i < len(m.box.ap50) else 0.0,
                "ap50_95": round(float(m.box.ap[i]), 4) if i < len(m.box.ap) else 0.0,
            }
        )
    summary = {
        "split": tag,
        "model": MODEL_WEIGHTS,
        "pretrained_origin": "COCO (fine-tuned on RDD2022 country-stratified train split)",
        "mAP_50": round(float(m.box.map50), 4),
        "mAP_50_95": round(float(m.box.map), 4),
        "precision": round(float(m.box.mp), 4),
        "recall": round(float(m.box.mr), 4),
        "inference_latency_ms_per_image": round(float(m.speed.get("inference", 0.0)), 2),
        "training_time_sec": round(train_sec, 2),
        "model_size_mb": model_size_mb,
        "per_class": per_class,
    }
    return summary


def main() -> None:
    random.seed(SEED)
    np.random.seed(SEED)
    torch.manual_seed(SEED)

    raw_idx = build_raw_index()
    print(f"Indexed {len(raw_idx)} raw paired RDD2022 images.")

    # Load exact audited splits
    cs_json = json.loads((HERE / "country_stratified_split.json").read_text(encoding="utf-8"))
    cs_ids = {
        "train": cs_json["img_ids"]["train"],
        "val": cs_json["img_ids"]["valid"],
        "test": cs_json["img_ids"]["test"],
    }
    orig_df = pd.read_csv(HERE / "dataset_manifest.csv")
    cc_ids = {
        "train": orig_df[orig_df["split"] == "train"]["img_id"].tolist(),
        "val": orig_df[orig_df["split"] == "valid"]["img_id"].tolist(),
        "test": orig_df[orig_df["split"] == "test"]["img_id"].tolist(),
    }

    yaml_strat = materialize_yolo_split("split_country_stratified", cs_ids, raw_idx)
    yaml_cross = materialize_yolo_split("split_cross_country", cc_ids, raw_idx)
    print("Materialized both YOLO dataset splits cleanly.")

    # Train real YOLOv8s on CPU (country-stratified train split, val-only selection)
    t0 = time.perf_counter()
    model = YOLO(str(WORK / MODEL_WEIGHTS))
    model.train(
        data=str(yaml_strat),
        epochs=EPOCHS,
        batch=BATCH,
        imgsz=IMGSZ,
        device="cpu",
        workers=0,
        seed=SEED,
        deterministic=True,
        optimizer="AdamW",
        lr0=1e-3,
        patience=6,
        project=str(WORK),
        name="train_stratified",
        exist_ok=True,
        plots=True,
        verbose=True,
    )
    train_sec = time.perf_counter() - t0
    best_pt = WORK / "train_stratified" / "weights" / "best.pt"
    assert best_pt.exists(), f"Missing trained checkpoint: {best_pt}"
    model_size_mb = round(best_pt.stat().st_size / (1024 * 1024), 2)
    print(f"Training DONE in {train_sec:.1f}s | checkpoint={best_pt} ({model_size_mb} MB)")

    # Separate test evaluations
    best_model = YOLO(str(best_pt))
    res_strat = eval_on_split(best_model, yaml_strat, "country_stratified_test", train_sec, model_size_mb)
    res_cross = eval_on_split(best_model, yaml_cross, "cross_country_test", train_sec, model_size_mb)

    # Copy confusion matrix & sample detection examples to top-level rdd2022/
    cm_src = WORK / "eval_country_stratified_test" / "confusion_matrix.png"
    if cm_src.exists():
        shutil.copy2(cm_src, HERE / "yolov8_confusion_matrix.png")

    ex_out = HERE / "yolov8_detection_examples"
    if ex_out.exists():
        shutil.rmtree(ex_out)
    ex_out.mkdir(parents=True, exist_ok=True)
    test_imgs = sorted((WORK / "split_country_stratified" / "images" / "test").glob("*.jpg"))[:12]
    best_model.predict(
        source=[str(p) for p in test_imgs],
        imgsz=IMGSZ,
        conf=0.15,
        device="cpu",
        save=True,
        project=str(WORK),
        name="pred_examples",
        exist_ok=True,
    )
    for p in (WORK / "pred_examples").glob("*.jpg"):
        shutil.copy2(p, ex_out / p.name)

    final_json = {
        "status": "COMPLETED_LOCAL_CPU",
        "device": f"CPU ({torch.get_num_threads()} threads)",
        "seed": SEED,
        "epochs": EPOCHS,
        "batch": BATCH,
        "imgsz": IMGSZ,
        "pretrained_weights": MODEL_WEIGHTS,
        "pretrained_origin": "COCO",
        "trained_checkpoint": str(best_pt),
        "model_size_mb": model_size_mb,
        "training_time_sec": round(train_sec, 2),
        "torch_version": torch.__version__,
        "country_stratified_test": res_strat,
        "cross_country_test": res_cross,
        "faster_rcnn_r50_fpn": {"status": "NOT_RUN (CPU budget)"},
    }
    (HERE / "yolov8_evaluation.json").write_text(json.dumps(final_json, indent=2), encoding="utf-8")
    pd.DataFrame(res_strat["per_class"]).to_csv(HERE / "yolov8_per_class_metrics.csv", index=False)

    print("\n=== REAL YOLOv8s EVALUATION COMPLETED ===")
    print(json.dumps(final_json, indent=2))


if __name__ == "__main__":
    main()
