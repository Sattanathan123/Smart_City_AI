# RDD2022 Dataset Audit — UrbanPulse Phase II

**Audit Date:** 2026-12-27  
**Local Subset Path:** `d:\Desktop\smart_city_ai\ML\datasets\raw\rdd2022_subset\data\`  
**Manifest:** [dataset_manifest.csv](file:///d:/Desktop/smart_city_ai/research/experiments/rdd2022/dataset_manifest.csv)

---

## 1. Source, Accessibility & License

- **Official Repository:** RDD2022 — Figshare (`https://doi.org/10.6084/m9.figshare.21431547`), **`CC BY 4.0`**, maintained by Sekilab (`https://github.com/sekilab/RoadDamageDetector`).
  - *Direct automated Figshare API access returned `HTTP 403 Forbidden` (no browser session).*
- **Verified Mirror Used:** **`dronefreak/RDD2022`** on Hugging Face (`34,999` downloads), 4-class YOLO export of official RDD2022, license **`cc-by-sa-4.0`**.
- **Format:** JPG images paired with YOLO normalized bounding-box `.txt` annotations (`class_id cx cy w h`).
- **Class Mapping (Verified from `data/data.yaml`):**
  - `0`: **`D00`** — `longitudinal_crack`
  - `1`: **`D10`** — `transverse_crack`
  - `2`: **`D20`** — `alligator_crack`
  - `3`: **`D40`** — `pothole`

---

## 2. Downloaded Subset Integrity & Counts

| Split | Images | Corrupt | Missing Labels | Invalid Boxes | Empty (BG) Images | Total Boxes | `D00` | `D10` | `D20` | `D40` |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Train** | 180 | 0 | 0 | 0 | 2 | 353 | 177 | 101 | 37 | 38 |
| **Valid** | 60 | 0 | 0 | 0 | 26 | 81 | 26 | 17 | 18 | 20 |
| **Test** | 60 | 0 | 0 | 0 | 22 | 75 | 21 | 14 | 17 | 23 |
| **Total** | **300** | **0** | **0** | **0** | **50** | **509** | **224** | **132** | **72** | **81** |

- **Cross-split SHA-256 duplicate leakage:** `train ∩ valid = 0`, `train ∩ test = 0`, `valid ∩ test = 0`.
- **Download status:** `600 / 600` files downloaded (`0` failures).

---

## 3. Critical Country / Domain-Shift Finding

Because `train/shard_000` is ordered alphabetically by filename, selecting `shard_000` alone produced a **severe camera-viewpoint & country shift** between train and val/test:
- **Train (`180`):** `China_Drone` = **`105`**, `China_MotorBike` = **`75`** *(100% China, heavily top-down drone imagery)*
- **Valid (`60`):** `India = 23, Japan = 15, Czech = 9, China_Drone = 7, China_MotorBike = 6`
- **Test (`60`):** `India = 23, Japan = 14, Czech = 9, China_Drone = 8, China_MotorBike = 6`

Any subsequent full-scale RDD2022 training run must sample **proportionally across all countries and shards** (`shard_000`–`shard_008`).
