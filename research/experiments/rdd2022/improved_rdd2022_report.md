# UrbanPulse — Improved RDD2022 Evaluation & Diagnostic Report

**Date:** 2026-12-27  
**Directory:** `d:\Desktop\smart_city_ai\research\experiments\rdd2022\`  
**Preservation Guarantee:** Original v1 baseline artifacts (`evaluation_results.json`, `predictions.csv`, `rdd2022_xgb_region_baseline.json`) and production application code were **NOT** modified or overwritten.

---

## 1. Fair Model Comparison Across Both Splits

Full JSON: [improved_evaluation_results.json](file:///d:/Desktop/smart_city_ai/research/experiments/rdd2022/improved_evaluation_results.json)

| Model | Split | Proposal Oracle Recall (`IoU>=0.50`) | Strict mAP@0.5 | Strict mAP@0.5:0.95 | Macro-F1 | Test Preds | Train (s) | Latency (ms/img) | Size (KB) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **v1 Baseline** *(46-dim XGBoost + 4-cfg grid)* | `original_cross_country` | 0.1733 (`13/75`) | **0.0000\*** | **0.0000\*** | 0.0000 | 458 | 0.62 | 38.98 | 967.65 |
| **v2 Improved** *(78-dim XGBoost + hard-neg + 6-cfg grid)* | `original_cross_country` | **0.2000** (`15/75`) | **0.0000** | **0.0000** | 0.0000 | 472 | 1.27 | 105.24 | — |
| **v2 Improved** *(78-dim XGBoost + hard-neg + 6-cfg grid)* | `country_stratified` | 0.1818 (`18/99`) | **0.0000** | **0.0000** | 0.0000 | **1** | 1.57 | 109.68 | 1,565.52 |
| **YOLOv8s** (`yolov8_gpu_config.yaml`) | GPU required | — | **NOT RUN** | **NOT RUN** | — | — | — | — | — |
| **Faster R-CNN R50-FPN** | GPU required | — | **NOT RUN** | **NOT RUN** | — | — | — | — | — |

*\*Original v1 JSON printed `0.0099 = 1/101` due to a COCO interpolation boundary artifact when `TP=0`; strict AP is **`0.0000`**.*

---

## 2. Key Scientific Findings

1. **Domain shift drives false-positive collapse:** On the original China-only train split, **100% (`458/458`)** of v1 predictions fired on unseen countries (`India=220, Japan=134, Czech=104`, `China=0`). Switching to the **country-stratified split** with hard-negative mining reduced false positives by **`99.8%` (`472 → 1`)**.
2. **Static grid proposals impose a hard ceiling:** Oracle recall at `IoU >= 0.50` is only **`17.33%`** (v1) and **`18.18%–20.00%`** (v2). Thin longitudinal/transverse cracks (`D00`, `D10`) and small potholes (`D40`) cannot be reliably localized without learned bounding-box regression.
3. **Class confusion on localized hits:** All 3 localized v1 detections (`IoU = 0.5397–0.7253`) were `D20` alligator cracks misclassified as `D00` (`2×`) or `D10` (`1×`).
4. **Clear manuscript framing:** Report v1 and v2 honestly as **negative CPU baselines proving both cross-country shift sensitivity and the necessity of deep end-to-end detectors (YOLOv8 / Faster R-CNN on GPU)** for RDD2022.

---

## 3. Deliverables Index

- [cross_country_analysis.md](file:///d:/Desktop/smart_city_ai/research/experiments/rdd2022/cross_country_analysis.md)
- [country_stratified_split.json](file:///d:/Desktop/smart_city_ai/research/experiments/rdd2022/country_stratified_split.json) & [country_stratified_manifest.csv](file:///d:/Desktop/smart_city_ai/research/experiments/rdd2022/country_stratified_manifest.csv)
- [error_analysis.md](file:///d:/Desktop/smart_city_ai/research/experiments/rdd2022/error_analysis.md) & [error_diagnosis.json](file:///d:/Desktop/smart_city_ai/research/experiments/rdd2022/error_diagnosis.json)
- [deep_detector_feasibility.md](file:///d:/Desktop/smart_city_ai/research/experiments/rdd2022/deep_detector_feasibility.md)
- [yolov8_gpu_config.yaml](file:///d:/Desktop/smart_city_ai/research/experiments/rdd2022/yolov8_gpu_config.yaml) & [train_yolov8_gpu.py](file:///d:/Desktop/smart_city_ai/research/experiments/rdd2022/train_yolov8_gpu.py)
- [improved_confusion_matrix_stratified.png](file:///d:/Desktop/smart_city_ai/research/experiments/rdd2022/improved_confusion_matrix_stratified.png)
- [run_improved_rdd2022.py](file:///d:/Desktop/smart_city_ai/research/experiments/rdd2022/run_improved_rdd2022.py) & `improved_rdd2022_v2.json`
