# UrbanPulse — Evidence-First Research Audit Report

**Audit Date:** 2026-12-27  
**Repository:** `d:\Desktop\smart_city_ai`  
**Mode:** Strictly read-only inspection (no production code modified, no models overwritten or retrained).

---

## 1. Executive Summary of Evidence Status

| Component | Claimed Status | Actual Verified Status | Evidence Distinction |
| --- | --- | --- | --- |
| **NLP Complaint Classifier** (`CivicDex` + `NYC 311`) | Prepared | `ML/services/complaint_classifier.py`, `ML/models/nlp/` (`LogisticRegression(C=1.0)`) | **Implemented, Executed, Tested** (`n=74` test: `Acc=0.9595`, `Macro F1=0.9582`; unit tests pass). Zero cross-split text leakage verified. |
| **Speech Recognition (ASR)** (`faster-whisper-small`) | Common Voice prepared | **Common Voice NOT on disk.** Replaced by `IISc-MILE SLR127` (`tamil_asr/`) & `AI4Bharat Svarah` mirror (`indian_english_asr/`) | **Implemented, Executed, Evaluated** separately (`n=50` Tamil: `WER=0.7331`, `CER=0.2321`; `n=50` Indian EN: `WER=0.0908`, `CER=0.0391`). |
| **Priority Prediction** (`priority_model.pkl`) | Tested on real data | `smart_city_models/ML_Model_Comparison/priority_prediction_model.ipynb` & `ML/app.py` `/predict/priority` | **Implemented & Executed on SYNTHETIC project-planning data** (`project_priority_prediction_dataset_v2_balanced.xlsx`, `10,000` balanced rows, saved `Acc=0.9030`, `Weighted F1=0.9027`). **NOT real complaint urgency.** |
| **Project Conflict Prediction** (`xgboost_conflict_model.pkl`) | Implemented | `smart_city_models/ML_Model_Comparison/` & `ML/app.py` `/predict/conflict` | **Implemented & Executed on synthetic project-pair data** (`processed_project_conflict_dataset_v3.csv`, `10,000` rows, `conflict=1: 9,403 / 0: 597`). |
| **Road-Damage Vision / RDD2022** | Prepared | **NOT PRESENT** anywhere in repo | **Missing.** `/predict/media-verification` in `ML/app.py` is an authenticity heuristic (filename keywords, file size, PIL checks), not a road-damage detector. |
| **Gated Transformer Fusion** | Not implemented | **NOT IMPLEMENTED** | Zero fusion code; **no genuinely paired multimodal dataset** exists on disk (no shared IDs across text, audio, and images). |
| **OR-Tools Resource Optimiser** | Not implemented | **NOT IMPLEMENTED** | `/predict/resource-optimization` in `ML/app.py` is a heuristic formula using synthetic pool capacities; no crew/capacity/travel-cost schema exists in MySQL. |
| **E1–E12 Experiment Definitions** | Manuscript submitted | **NOT FOUND** in repository | No `.pdf`/`.docx`/`.tex` manuscript or E1–E12 protocol exists on disk; all 12 rows logged as `MISSING_SOURCE_DOCUMENT`. |

---

## 2. Dataset Audit Summary
See full structured inventory in [dataset_manifest.csv](file:///d:/Desktop/smart_city_ai/research/datasets/dataset_manifest.csv).

1. **NYC 311 (`ML/datasets/raw/nyc_311/nyc_311_sample.csv`):** PRESENT (`20,000` raw -> `366` clean unique English rows; `432` missing `incident_zip` in raw; `0` missing in clean; no urgency label).
2. **CivicDex (`ML/datasets/raw/civicdex/train.csv`):** PRESENT (`1,260` raw with `600` exact duplicates -> `384` clean mapped rows; `0` missing; contains `urgency`, but `945` `synthetic_realistic` + `187` `synthetic` vs only `128` `real` raw / `37` `real` clean).
3. **Common Voice:** **ABSENT** (`0` files under `common_voice_tamil/` and `common_voice_south_asian_english/`). Real open alternatives **IISc-MILE SLR127** (`250` Tamil test clips) and **AI4Bharat Svarah** mirror (`250` Indian English clips) are present and evaluated.
4. **RDD2022:** **ABSENT** (`0` images, `0` labels, `0` detector code).
5. **Internal synthetic tabular datasets:** `project_priority_prediction_dataset_v2_balanced.xlsx` (`10,000` rows; `openpyxl` missing in `ML/.venv` to re-read directly) and `processed_project_conflict_dataset_v3.csv` (`10,000` rows) / `project_conflict_detection_dataset.csv` (`3,000` rows).

---

## 3. Detailed Sub-Reports
- [dataset_manifest.csv](file:///d:/Desktop/smart_city_ai/research/datasets/dataset_manifest.csv)
- [E1_E12_experiment_register.csv](file:///d:/Desktop/smart_city_ai/research/experiments/E1_E12_experiment_register.csv)
- [priority_evaluation_readiness.md](file:///d:/Desktop/smart_city_ai/research/priority_prediction/priority_evaluation_readiness.md)
- [fusion_feasibility.md](file:///d:/Desktop/smart_city_ai/research/gated_transformer/fusion_feasibility.md)
- [optimization_readiness.md](file:///d:/Desktop/smart_city_ai/research/resource_optimization/optimization_readiness.md)

---

## 4. Key Blockers & Exact Next Recommended Task
1. **Blockers:**
   - No Phase I manuscript / E1–E12 specification in the repository.
   - `RDD2022` and `Common Voice` are absent on disk.
   - No paired multimodal dataset exists (cannot train valid Gated Transformer fusion across unrelated public datasets).
   - `priority_model.pkl` is trained on synthetic project-planning priority, not real complaint urgency (`openpyxl` also missing in `ML/.venv`).
   - Database lacks `urgency`, `crew_resources`, capacity, and travel-cost tables for real OR-Tools dispatch.
2. **Recommended Next Task:**
   - **First:** Add the submitted manuscript/E1–E12 specification into `research/experiments/` so E1–E12 can be mapped strictly against verified evidence.
   - **Second (strongest immediate engineering experiment with existing real/public data):** Build a dedicated **Complaint Urgency Baseline & Evaluation** on `CivicDex` (explicitly reporting `real` vs `synthetic` splits and ordinal MAE after remapping `{low:0, medium:1, high:2}`), while keeping `priority_model.pkl` accurately labeled as *project-planning priority*, OR install `openpyxl` and independently reproduce `priority_model.pkl` with encoder fitting moved inside the train split.
