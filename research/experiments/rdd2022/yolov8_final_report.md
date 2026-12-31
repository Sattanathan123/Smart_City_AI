# UrbanPulse Phase II — RDD2022 YOLOv8s Final Report

**Date:** 2026-12-27  
**Status:** **`COMPLETED_LOCAL_CPU`** (Real training, checkpointing, and evaluation executed locally!)  
**Preservation Guarantee:** Original handcrafted XGBoost v1/v2 results (`strict mAP@0.5 = 0.0000`) and production UrbanPulse code were **NOT** modified.

---

## 1. Fair Comparison Against Previous Baselines

Full JSON: [yolov8_evaluation.json](file:///d:/Desktop/smart_city_ai/research/experiments/rdd2022/yolov8_evaluation.json) | Per-class CSV: [yolov8_per_class_metrics.csv](file:///d:/Desktop/smart_city_ai/research/experiments/rdd2022/yolov8_per_class_metrics.csv) | Training log: [yolov8_training_log.md](file:///d:/Desktop/smart_city_ai/research/experiments/rdd2022/yolov8_training_log.md)

| Model | Split | Status | **mAP@0.5** | **mAP@0.5:0.95** | Precision | Recall | Train (s) | Latency (ms/img) | Size |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **XGBoost v1** (`46`-dim + grid) | `original_cross_country` | Completed | `0.0000` | `0.0000` | 0.0000 | 0.0000 | 0.62 | 38.98 | 0.95 MB |
| **XGBoost v2** (`78`-dim + hard-neg) | `country_stratified` | Completed | `0.0000` | `0.0000` | 0.0000 | 0.0000 | 1.57 | 109.68 | 1.53 MB |
| **YOLOv8s** (`imgsz=416, ep=10`) | **`country_stratified_test` (strictly held-out)** | **COMPLETED** | **`0.1809`** | **`0.0759`** | **`0.2093`** | **`0.3580`** | **884.71** | **96.32** | **21.44 MB** |
| **YOLOv8s** (`imgsz=416, ep=10`) | `cross_country_test` *(see overlap caveat!)* | Completed | `0.2591*` | `0.1256*` | `0.3537*` | `0.3170*` | 884.71 | 113.53 | 21.44 MB |
| **Faster R-CNN R50-FPN** | — | NOT RUN (CPU budget) | — | — | — | — | — | — | — |

> [!CAUTION]
> **\*Leakage Disclaimer for `cross_country_test`:** Because YOLOv8s was trained on the `country_stratified` **train** split (which pools images from all 5 countries), a subset of images in the original `cross_country` **test** split appeared in `country_stratified` **train**. **Report `country_stratified_test` (`mAP@0.5 = 0.1809`, `mAP@0.5:0.95 = 0.0759`) as the sole strictly leakage-free YOLOv8s test result.** Do NOT report `0.2591` as unseen cross-country generalization.

---

## 2. Per-Class Held-Out Test Metrics (`country_stratified_test`, `n = 60` images, `99` GT boxes)

| Class | Code | Precision | Recall | **AP@0.5** | **AP@0.5:0.95** |
| --- | --- | ---: | ---: | ---: | ---: |
| `longitudinal_crack` | `D00` | 0.2083 | 0.4524 | **0.2055** | 0.0802 |
| `transverse_crack` | `D10` | 0.2497 | 0.5652 | **0.2355** | 0.0808 |
| `alligator_crack` | `D20` | 0.1992 | 0.2143 | **0.1411** | 0.0492 |
| `pothole` | `D40` | 0.1802 | 0.2000 | **0.1415** | 0.0934 |
| **All (Macro)** | — | **0.2093** | **0.3580** | **0.1809** | **0.0759** |

**Confusion Matrix (`conf = 0.25, IoU >= 0.50`, `[D00, D10, D20, D40, BG]`):**
```
[[14,  0,  0,  0, 28],   # D00: 14 TP, 28 FN
 [ 1,  1,  0,  0, 21],   # D10:  1 TP,  1->D00, 21 FN
 [ 0,  0,  1,  0, 13],   # D20:  1 TP, 13 FN
 [ 0,  0,  1,  2, 17],   # D40:  2 TP,  1->D20, 17 FN
 [38, 10,  5,  6,  0]]   # Background FP: 59 total (vs 455 in XGBoost v1!)
```

---

## 3. Visual Outputs & Artifacts

- **Confusion Matrix PNG:** [yolov8_confusion_matrix.png](file:///d:/Desktop/smart_city_ai/research/experiments/rdd2022/yolov8_confusion_matrix.png)
- **Detection Examples (`12` real held-out test images):** `yolov8_detection_examples/`
- **Trained Checkpoint:** `yolov8_runs/train_stratified/weights/best.pt` (`21.44 MB`, COCO pretrained `yolov8s.pt` fine-tuned 10 epochs on RDD2022 `country_stratified` train)
- **Script:** [run_yolov8_local_cpu.py](file:///d:/Desktop/smart_city_ai/research/experiments/rdd2022/run_yolov8_local_cpu.py)
- **Full-scale GPU Notebook (for 50 epochs @ `imgsz=640`):** [urbanpulse_rdd2022_yolov8s_colab.ipynb](file:///d:/Desktop/smart_city_ai/research/experiments/rdd2022/urbanpulse_rdd2022_yolov8s_colab.ipynb)
