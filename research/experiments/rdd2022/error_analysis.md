# RDD2022 Baseline Error Analysis (Original 458 Test Predictions)

**Source Data:** [error_diagnosis.json](file:///d:/Desktop/smart_city_ai/research/experiments/rdd2022/error_diagnosis.json) & [predictions.csv](file:///d:/Desktop/smart_city_ai/research/experiments/rdd2022/predictions.csv)  
**Test Split:** `60` images, `75` ground-truth bounding boxes (`D00=21, D10=14, D20=17, D40=23`)

---

## 1. Strict AP (Correcting the `1/101` Interpolation Floor)

The initial report's `mAP@0.5 = 0.0099` was the COCO 101-point interpolation floor artifact (`1/101`) caused by setting `mpre[0] = 1.0` at `recall = 0.0` with zero true positives. With strict interpolation (`mpre[0] = 0.0`), the true v1 baseline AP is **`0.0000`** across all 4 classes (`tp_total_any_thr = 0`).

---

## 2. Country Breakdown of All 458 v1 Predictions

| Country | GT Boxes | Total v1 Predictions | Background FP | Share of All FPs |
| --- | ---: | ---: | ---: | ---: |
| `India` | 16 | **220** | 218 | **47.9%** |
| `Japan` | 25 | **134** | 133 | **29.2%** |
| `Czech` | 2 | **104** | 104 | **22.9%** |
| `China_Drone` | 10 | **0** | 0 | **0.0%** |
| `China_MotorBike` | 22 | **0** | 0 | **0.0%** |
| **Total** | **75** | **458** | **455** | **100.0%** |

**Finding:** **100% (`458 / 458`)** of v1 test predictions fired on **unseen out-of-domain countries** (`India, Japan, Czech`). Zero fired on China images. The XGBoost model memorized top-down/China asphalt statistics and treated forward-facing street-level road surfaces, shadows, and lane markings as cracks/potholes.

---

## 3. Oracle Proposal Recall Ceiling (Proposals vs Classifier Diagnosis)

Measuring the maximum possible IoU between every ground-truth box and **any** fixed-grid proposal box (ignoring the classifier entirely):

| Proposal Generator | Oracle Hits (`IoU >= 0.50`) | Oracle Recall (`IoU >= 0.50`) | Oracle Recall (`IoU >= 0.30`) | Mean Best IoU |
| --- | ---: | ---: | ---: | ---: |
| **v1 Fixed Grid** (4 configs) | `13 / 75` | **`17.33%`** | `50.67%` (`38/75`) | `0.3042` |
| **v2 Denser Grid** (6 configs, cross-country) | `15 / 75` | **`20.00%`** | — | — |
| **v2 Denser Grid** (6 configs, stratified) | `18 / 99` | **`18.18%`** | — | — |

**Per-class v1 oracle hits (`IoU >= 0.50`):** `D00 = 3/21`, `D10 = 1/14`, `D20 = 7/17`, `D40 = 2/23`.  
**Diagnosis:** **Both** the fixed-grid proposals (**82.7% unreachable at `IoU >= 0.50`**) **and** the handcrafted descriptor/domain shift contribute to failure. Thin cracks (`D00`, `D10`) and small potholes (`D40`) require **learned anchor-free regression heads** (as in YOLOv8) rather than static sliding grids.

---

## 4. All Three Correctly Localized but Misclassified `D20` Boxes (`IoU >= 0.50`)

| Image ID | Country | GT Class | Pred Class | IoU | Score | GT Box `[x1, y1, x2, y2]` | Pred Box `[x1, y1, x2, y2]` |
| --- | --- | --- | --- | ---: | ---: | --- | --- |
| `India_001877` | India | `D20` | `D10` | **0.5397** | 0.2792 | `[4.0, 486.0, 213.0, 720.0]` | `[0.0, 546.8, 172.8, 705.2]` |
| `India_009245` | India | `D20` | `D00` | **0.6681** | 0.3678 | `[11.0, 512.0, 195.0, 711.0]` | `[0.0, 546.8, 172.8, 705.2]` |
| `Japan_005494` | Japan | `D20` | `D00` | **0.7253** | 0.3696 | `[256.0, 460.0, 405.0, 594.0]` | `[240.0, 456.0, 384.0, 588.0]` |

All 3 detections accurately located large alligator-crack regions (`D20`) but confused their internal crack pattern with single longitudinal (`D00`) or transverse (`D10`) cracks due to weak gradient-histogram separation.
