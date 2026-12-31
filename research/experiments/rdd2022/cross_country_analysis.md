# RDD2022 Cross-Country Domain Shift & Split Analysis

**Date:** 2026-12-27  
**Dataset:** `dronefreak/RDD2022` (`300` unique verified images, `509` bounding boxes, `0` SHA-256 duplicates)  
**Manifests:**  
- Original cross-country split: [dataset_manifest.csv](file:///d:/Desktop/smart_city_ai/research/experiments/rdd2022/dataset_manifest.csv)  
- New country-stratified split: [country_stratified_split.json](file:///d:/Desktop/smart_city_ai/research/experiments/rdd2022/country_stratified_split.json) & [country_stratified_manifest.csv](file:///d:/Desktop/smart_city_ai/research/experiments/rdd2022/country_stratified_manifest.csv)

---

## 1. Original Cross-Country Split (Domain-Shift Diagnosis)

| Split | Images | `China_Drone` | `China_MotorBike` | `India` | `Japan` | `Czech` | Empty (BG) | Total Boxes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Train** | 180 | **105** | **75** | **0** | **0** | **0** | 2 | 353 |
| **Valid** | 60 | 7 | 6 | 23 | 15 | 9 | 26 | 81 |
| **Test** | 60 | 8 | 6 | 23 | 14 | 9 | 22 | 75 |

**Root cause of domain shift:** Inside `train/shard_000`, filenames are sorted alphabetically, placing `China_Drone` (top-down aerial viewpoint) and `China_MotorBike` first. **100% of training images came from China**, while **`76.7%` (`46/60`) of test images came from India, Japan, and Czech** (forward-facing vehicle/dashcam viewpoints). This original split is preserved strictly as a **cross-country generalization benchmark**.

---

## 2. New Country-Stratified Split (60 / 20 / 20, `seed = 42`)

| Country / Viewpoint | Total | Train (60%) | Valid (20%) | Test (20%) |
| --- | ---: | ---: | ---: | ---: |
| `China_Drone` (aerial) | 120 | 72 | 24 | 24 |
| `China_MotorBike` (motorbike) | 87 | 52 | 17 | 18 |
| `India` (street-level) | 46 | 28 | 9 | 9 |
| `Japan` (street-level) | 29 | 17 | 6 | 6 |
| `Czech` (street-level) | 18 | 11 | 4 | 3 |
| **Total** | **300** | **180** | **60** | **60** |

**Verified anti-leakage:** `train ∩ valid = 0`, `train ∩ test = 0`, `valid ∩ test = 0` SHA-256 duplicates.

---

## 3. Empirical Proof of Domain-Shift Impact

Running the exact same **Improved Detector v2** on both splits shows the dramatic impact of country shift on false-positive calibration:
- **Cross-country split (China-only train → multi-country test):** **`472` false positives** on test!
- **Country-stratified split (all 5 countries in train/val/test):** **`1` false positive** on test (**`−99.8%` reduction in background false positives**).
