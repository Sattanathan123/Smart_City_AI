"""
Ready-to-run GPU training script for YOLOv8s on RDD2022 (Colab / Kaggle / Linux GPU).
STATUS: PREPARED ONLY — NOT EXECUTED on this CPU-only Windows host.

Usage on a GPU environment:
  pip install ultralytics huggingface_hub
  python train_yolov8_gpu.py --data path/to/data.yaml --epochs 50 --batch 16 --imgsz 640
"""

import argparse
import json
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", required=True, help="Path to RDD2022 data.yaml")
    parser.add_argument("--model", default="yolov8s.pt", help="COCO-pretrained YOLOv8 weights")
    parser.add_argument("--epochs", type=int, default=50)
    parser.add_argument("--batch", type=int, default=16)
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--out", default="runs/rdd2022_yolov8s")
    args = parser.parse_args()

    from ultralytics import YOLO  # Imported here so script stays inspectable without ultralytics

    model = YOLO(args.model)
    model.train(
        data=args.data,
        epochs=args.epochs,
        batch=args.batch,
        imgsz=args.imgsz,
        seed=args.seed,
        optimizer="AdamW",
        lr0=1e-3,
        patience=10,
        project=args.out,
        name="train",
    )
    metrics = model.val(data=args.data, split="test", imgsz=args.imgsz)
    summary = {
        "model": args.model,
        "pretrained_origin": "COCO",
        "finetuned_on": args.data,
        "mAP50": float(metrics.box.map50),
        "mAP50_95": float(metrics.box.map),
        "precision": float(metrics.box.mp),
        "recall": float(metrics.box.mr),
        "per_class_ap50": [float(v) for v in metrics.box.ap50],
    }
    Path(args.out).mkdir(parents=True, exist_ok=True)
    (Path(args.out) / "test_metrics.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
