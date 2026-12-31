# UrbanPulse Phase II — RDD2022 Road Damage Detection Report

**Date:** 2026-12-27  
**Directory:** `d:\Desktop\smart_city_ai\research\experiments\rdd2022\`  
**Integrity Status:** All metrics below are **real, unfabricated measurements** on `60` held-out official-format RDD2022 test images (`75` ground-truth bounding boxes). Production code and existing models were not modified.

---

## 1. Model Status & Hardware Constraints

| Model | Status | Details |
| --- | --- | --- |
| **YOLOv8 / YOLO baseline** | **NOT RUN (compute/runtime blocked)** | Host has **no NVIDIA GPU** (`12` CPU cores only); `torch` / `torchvision` / `ultralytics` are not installed, and Windows Application Control blocks certain third-party native DLLs (`WinError 4551`). |
| **Faster R-CNN baseline** | **NOT RUN (compute/runtime blocked)** | Same GPU/runtime blocker (`torch` / `torchvision` not installed). |
| **UrbanPulse proposed detector** | **NOT IMPLEMENTED** | No custom road-damage detector architecture exists in this repository. |
| **Classical Region-Detector Baseline** | **EXECUTED & EVALUATED** | Pure NumPy/XGBoost multi-scale region classifier (`46`-dim edge/gradient/orientation/texture/geometry descriptor + `140` trees × `5` classes + per-class NMS, **trained from scratch on the RDD2022 train split** — NOT pretrained weights and NOT a deep detector). |

---

## 2. Dataset Summary

Full audit: [dataset_audit.md](file:///d:/Desktop/smart_city_ai/research/experiments/rdd2022/dataset_audit.md) | Manifest: [dataset_manifest.csv](file:///d:/Desktop/smart_city_ai/research/experiments/rdd2022/dataset_manifest.csv)
- **Source:** `dronefreak/RDD2022` (`cc-by-sa-4.0`, 4-class YOLO export of official Figshare RDD2022 `doi:10.6084/m9.figshare.21431547`, `CC BY 4.0`).
- **Splits:** `train = 180` (`353` boxes), `valid = 60` (`81` boxes), `test = 60` (`75` boxes). Zero corrupt images, zero missing labels, zero cross-split SHA-256 duplicates.
- **Note:** `train/shard_000` is alphabetically dominated by `China_Drone (105)` + `China_MotorBike (75)`, creating a strong domain shift against the multi-country `test` split (`India=23, Japan=14, Czech=9, China_Drone=8, China_MotorBike=6`).

---

## 3. Held-Out Test Evaluation Results (`n = 60` images, `75` GT boxes)

Full JSON: [evaluation_results.json](file:///d:/Desktop/smart_city_ai/research/experiments/rdd2022/evaluation_results.json) | Per-class CSV: [per_class_metrics.csv](file:///d:/Desktop/smart_city_ai/research/experiments/rdd2022/per_class_metrics.csv) | Predictions: [predictions.csv](file:///d:/Desktop/smart_city_ai/research/experiments/rdd2022/predictions.csv)

- **Confidence threshold (tuned on `valid` only):** `0.25`
- **Model size:** **`967.65 KB`** (`rdd2022_xgb_region_baseline.json`, `700` total trees: `140` per class × `5`)
- **Training time:** **`0.62 s`** | **Inference latency:** **`38.98 ms/image`**
- **Total test predictions (post-NMS):** `458`
- **Overall mAP@0.5:** **`0.0099`** *(technical note: `1/101 = 0.0099` is the COCO 101-point interpolation floor at `recall = 0.0` when `TP = 0`; true interpolated AP is **`0.0000`**)*
- **Overall mAP@0.5:0.95:** **`0.0099`** *(true floor = `0.0000`)*
- **Macro-Precision / Recall / F1 (@IoU=0.50):** **`0.0000 / 0.0000 / 0.0000`**

| Class | Code | GT Boxes | TP | FP | FN | Precision | Recall | F1 | AP@0.5* | AP@0.5:0.95* |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `longitudinal_crack` | `D00` | 21 | 0 | 235 | 21 | 0.0000 | 0.0000 | 0.0000 | 0.0099 | 0.0099 |
| `transverse_crack` | `D10` | 14 | 0 | 34 | 14 | 0.0000 | 0.0000 | 0.0000 | 0.0099 | 0.0099 |
| `alligator_crack` | `D20` | 17 | 0 | 78 | 17 | 0.0000 | 0.0000 | 0.0000 | 0.0099 | 0.0099 |
| `pothole` | `D40` | 23 | 0 | 111 | 23 | 0.0000 | 0.0000 | 0.0000 | 0.0099 | 0.0099 |

**Confusion Matrix** (`[D00, D10, D20, D40, BG]`, rows = actual, cols = predicted):
```
[[  0,   0,   0,   0,  21],  # D00 missed (FN=21)
 [  0,   0,   0,   0,  14],  # D10 missed (FN=14)
 [  2,   1,   0,   0,  14],  # D20 localized 3x (misclassified as D00/D10), missed 14x
 [  0,   0,   0,   0,  23],  # D40 missed (FN=23)
 [233,  33,  78, 111,   0]]  # Background false positives (455 total)
```

---

## 4. Visual Artifacts Generated

- [confusion_matrix.png](file:///d:/Desktop/smart_city_ai/research/experiments/rdd2022/confusion_matrix.png)
- [precision_recall_curve.png](file:///d:/Desktop/smart_city_ai/research/experiments/rdd2022/precision_recall_curve.png)
- [class_performance.png](file:///d:/Desktop/smart_city_ai/research/experiments/rdd2022/class_performance.png)
- Side-by-side GT vs Predicted bounding-box examples under `detection_examples/` (`6` PNGs).

---

## 5. Honest Failure Analysis & Next Steps for Real GPU Training

1. **Why this classical baseline failed (`TP = 0`):**
   - **Country/viewpoint domain shift:** `100%` of `train` came from `China_Drone` / `China_MotorBike`, whereas `62%` of `test` came from `India` / `Japan` / `Czech`.
   - **Proposal/feature bottleneck:** Fixed multi-scale grid windows + 46-dim color/gradient descriptors cannot tightly localize thin cracks (`IoU >= 0.50`) under road shadows, lane markings, and varying perspectives. Only `3` boxes (`D20`) reached `IoU >= 0.50`, and all `3` were misclassified as `D00`/`D10`.
2. **Recommended GPU workflow (Colab / Kaggle / Linux GPU server):**
   - Train **YOLOv8s/m** (pretrained COCO weights fine-tuned on full multi-country RDD2022 shards `shard_000–shard_008`) and **Faster R-CNN R50-FPN** on the **exact same multi-country split**.
   - Never report the `classical_region_detector_baseline` as YOLO, Faster R-CNN, or a competitive road-damage detector — report it strictly as a **negative CPU baseline demonstrating the necessity of deep end-to-end detectors** on multi-national RDD2022.
