# Priority Prediction — Evaluation Readiness Audit

## 1. Existing Implementation Located
- **Training notebook:** `smart_city_models/ML_Model_Comparison/priority_prediction_model.ipynb` (14 cells, saved outputs present).
- **Standalone training script:** `smart_city_models/ML_Model_Comparison/diag_priority.py` (199 lines).
- **Serialized artifacts:** `smart_city_models/ML_Model_Comparison/priority_model.pkl` (XGBoost `XGBClassifier`, `multi:softprob`, 3 classes) and `priority_label_encoders.pkl` (`['department', 'project_type', 'zone', 'priority']`).
- **Inference endpoint:** `ML/app.py` lines 754–818 (`POST /predict/priority`), returning `priorityPrediction` (`High`, `Low`, `Medium`), `conflictProbabilityUsed`, `predictionSource`, `usingTrainedModel`.

## 2. Target Label Audit — Critical Finding
- The trained `priority_model.pkl` predicts **project-planning priority** (`High` / `Low` / `Medium`) from `smart_city_models/ML_Model_Comparison/dataset/project_priority_prediction_dataset_v2_balanced.xlsx` (`10,000` rows, `16` columns: `project_id`, `department`, `project_type`, `zone` (`Zone_1`..`Zone_20`), `budget_lakhs`, `duration_days`, `traffic_density`, `weather_risk`, `utility_dependency`, `population_density`, `critical_infrastructure`, `citizen_impact`, `resource_requirement`, `contractor_availability`, `conflict_probability`, `priority`).
- **It is NOT trained on real citizen complaint urgency data** (neither NYC 311 nor CivicDex).
- **Class distribution (saved notebook Cell 1 output):** `Medium=3,400`, `Low=3,300`, `High=3,300` (balanced synthetic-style tabular dataset; no external provenance or license documented in the repository).
- **Encoding issue:** `LabelEncoder` encodes `priority` alphabetically as `0 -> High`, `1 -> Low`, `2 -> Medium` (NOT ordinal `Low=0, Medium=1, High=2`). Any ordinal MAE calculation must first remap labels to `{Low: 0, Medium: 1, High: 2}`.

## 3. Data Leakage & Independence Assessment
- **Split:** Stratified 80/20 random split (`train=8,000`, `test=2,000`, `random_state=42`).
- **Minor preprocessing leakage:** In both `priority_prediction_model.ipynb` (Cells 3–4) and `diag_priority.py` (lines 42–50), `LabelEncoder.fit_transform(...)` is run on the full `df` before `train_test_split`.
- **Internal validation split:** `final_model` splits `X_train` 90/10 for early stopping (separate from `X_test`).
- **Domain/external independence:** There is **no independent real-world test set** evaluating `priority_model.pkl` on real municipal projects or real citizen complaints.

## 4. Saved Metrics & Reproducibility
- **Saved notebook Cell 9 outputs (on 2,000-row synthetic holdout):**
  - Accuracy: `0.9030`
  - Weighted Precision: `0.9025`
  - Weighted Recall: `0.9030`
  - Weighted F1: `0.9027` (`CV Weighted F1: 0.9166`, `best_iteration: 1156`)
  - Per-class F1: `High=0.94`, `Low=0.91`, `Medium=0.86`
- **Reproducibility blocker:** `openpyxl` is not installed in `ML/.venv`, so `project_priority_prediction_dataset_v2_balanced.xlsx` could not be re-read during this read-only audit, and `diag_priority.py` uses a relative path (`dataset/...xlsx`). Also, `sklearn` emits `InconsistentVersionWarning` (`1.8.0` -> `1.9.0`) when unpickling `priority_label_encoders.pkl`.
- **Urgency MAE status:** Cannot be computed on real complaint urgency because **NYC 311 (`nyc_311_sample.csv`) has no urgency label** and **CivicDex has `urgency` (`high=548, medium=537, low=175`) on mostly synthetic text (`synthetic_realistic=945, synthetic=187, real=128`)** which is not connected to `priority_model.pkl`.

## 5. Readiness Verdict
- **Status:** `IMPLEMENTED` and `EXECUTED` (notebook outputs saved) on an internal **synthetic project-planning dataset**.
- **NOT `VALIDATED` or `INDEPENDENTLY REPRODUCED` on real citizen complaint urgency data.**
- **Recommended next step:** Keep `priority_model.pkl` strictly scoped as the *inter-departmental project priority model* (fix docs to stop claiming real complaint urgency). For real complaint urgency prediction, build a separate CivicDex/text urgency model (mapping `low=0, medium=1, high=2` for ordinal MAE + macro F1), clearly reporting the synthetic-vs-real provenance breakdown.
