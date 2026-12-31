# UrbanPulse — Consolidated Experimental Results

**Generated:** 2026-12-27  
**Repository:** `d:\Desktop\smart_city_ai`  
**Integrity Status:** All reported numbers are computed directly from scripts and artifacts in this repository. No metrics, datasets, cross-dataset pairs, or evaluation results have been fabricated. Production models (`smart_city_models/`, `ML/models/`) and application source code were left untouched.

> [!IMPORTANT]
> **Summary of Provenance & Blockers**
> - **Executed & reproduced:** Exp 1 (NYC 311 & CivicDex separate complaint classification), Exp 4 (CivicDex ordinal urgency prediction), Exp 6 (Priority-Greedy vs exact MILP resource allocation), Exp 7 (Urgency-error impact experiment).
> - **Previously executed & verified on disk:** Exp 2 ASR on openly accessible alternatives (**IISc-MILE SLR127 Tamil** and **AI4Bharat Svarah Indian English**) because **Mozilla Common Voice** is unavailable without manual browser authentication.
> - **Blocked / Not available on disk:** **Common Voice** (`0` files), **RDD2022** (`0` images/annotations/detector code), **Gated Transformer Fusion** (no implementation and no genuinely paired text+image dataset).
> - **Solver note for Exp 6 & 7:** `ortools-9.15.6755` was installed, but Windows Application Control blocks its native DLL on this host (`OSError: [WinError 4551]`). Experiments 6 & 7 therefore execute the exact same 0-1 integer linear assignment + shift-time-budget formulation to optimality using SciPy's HiGHS solver (`scipy.optimize.milp`).

---

## 1. Complaint Classification — NYC 311 and CivicDex (Run Separately)

**Script:** [run_exp1_separate_classification.py](file:///d:/Desktop/smart_city_ai/research/experiments/run_exp1_separate_classification.py)  
**Output:** [exp1_classification_results.json](file:///d:/Desktop/smart_city_ai/research/experiments/exp1_classification_results.json)  
**Model:** Word+Char TF-IDF + `LogisticRegression(C=0.5, class_weight='balanced')` (tuned on validation split only).

### 1A. NYC 311 (English Public Civic Requests)
- **Dataset:** `ML/datasets/processed/nyc311_clean.csv`
- **Sample counts:** Train = `291`, Validation = `37`, Test = `38`, Total = `366`
- **Validation Macro-F1:** `1.0000`
- **Test Summary:** Accuracy = **`97.37%`** (`0.9737`), Macro-Precision = **`0.7882`**, Macro-Recall = **`0.8000`**, Macro-F1 = **`0.7939`** (Weighted F1 = `0.9609`)

| Class | Precision | Recall | F1-score | Support |
| --- | ---: | ---: | ---: | ---: |
| Drainage Problem | 0.0000 | 0.0000 | 0.0000 | 1 |
| Garbage Issue | 1.0000 | 1.0000 | 1.0000 | 8 |
| Road Damage | 0.9412 | 1.0000 | 0.9697 | 16 |
| Street Light Failure | 1.0000 | 1.0000 | 1.0000 | 11 |
| Water Leakage | 1.0000 | 1.0000 | 1.0000 | 2 |

**Confusion Matrix** (rows = actual, cols = predicted: `[Drainage, Garbage, Road, StreetLight, Water]`):
```
[[ 0,  0,  1,  0,  0],
 [ 0,  8,  0,  0,  0],
 [ 0,  0, 16,  0,  0],
 [ 0,  0,  0, 11,  0],
 [ 0,  0,  0,  0,  2]]
```
*Note:* Macro-F1 drops sharply from weighted F1 (`0.9609` → `0.7939`) solely because `Drainage Problem` has only `support = 1` in the held-out test split and that single sample was predicted as `Road Damage`.

### 1B. CivicDex (Tamil / Tanglish / English / Code-Mixed)
- **Dataset:** `ML/datasets/processed/civicdex_clean.csv`
- **Sample counts:** Train = `315`, Validation = `33`, Test = `36`, Total = `384`
- **Validation Macro-F1:** `0.9713`
- **Test Summary:** Accuracy = **`94.44%`** (`0.9444`), Macro-Precision = **`0.9692`**, Macro-Recall = **`0.9381`**, Macro-F1 = **`0.9498`** (Weighted F1 = `0.9444`)

| Class | Precision | Recall | F1-score | Support |
| --- | ---: | ---: | ---: | ---: |
| Drainage Problem | 1.0000 | 1.0000 | 1.0000 | 6 |
| Garbage Issue | 1.0000 | 1.0000 | 1.0000 | 6 |
| Road Damage | 1.0000 | 0.8333 | 0.9091 | 6 |
| Street Light Failure | 1.0000 | 0.8571 | 0.9231 | 7 |
| Water Leakage | 0.8462 | 1.0000 | 0.9167 | 11 |

**Confusion Matrix** (rows = actual, cols = predicted: `[Drainage, Garbage, Road, StreetLight, Water]`):
```
[[ 6,  0,  0,  0,  0],
 [ 0,  6,  0,  0,  0],
 [ 0,  0,  5,  0,  1],
 [ 0,  0,  0,  6,  1],
 [ 0,  0,  0,  0, 11]]
```

---

## 2. Speech Recognition — Common Voice (Blocked) & Open Alternatives

**Report:** [speech_evaluation_report.json](file:///d:/Desktop/smart_city_ai/ML/datasets/metadata/speech_evaluation_report.json)  
**Model:** `faster-whisper-small` (`ML/models/speech/faster-whisper-small`, `en`/`ta`)

- **Mozilla Common Voice Status:** **BLOCKED / NOT ON DISK** (`0` Tamil and `0` South Asian English files). Mozilla Data Collective requires manual browser authentication.
- **Evaluated Open Public Alternatives (kept strictly separate by language):**

| Language | Dataset | Samples Tested | Succeeded | Failed | WER | CER | Avg Transcription Time |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |
| Tamil (`ta`) | IISc-MILE Tamil ASR Corpus (OpenSLR SLR127, test split, CC BY 2.0) | 50 (of 250 on disk) | 50 | 0 | **0.7331** | **0.2321** | Not recorded in existing JSON report |
| Indian English (`en`) | AI4Bharat Svarah (mirror `Bhargav0044/svarah1`, test split) | 50 (of 250 on disk) | 50 | 0 | **0.0908** | **0.0391** | Not recorded in existing JSON report |

---

## 3. Road Damage Detection — RDD2022

- **Status:** **BLOCKED / NOT AVAILABLE ON DISK**
- **Verified findings:** Zero RDD2022 images, zero XML/YOLO/COCO annotations, and no trained object detector or vision model (`torch` and `transformers` are not installed in the Python environment). Existing `/predict/media-verification` in `ML/app.py` performs heuristic authenticity checks only.
- **Metrics (Precision, Recall, F1, mAP@0.5, mAP@0.5:0.95, per-class, confusion matrix, train/test image counts):** **Not available — requires downloading RDD2022 and installing/training a detector.**

---

## 4. Priority / Urgency Prediction — Reproducible Evaluation

**Important distinction:** The repository's existing `smart_city_models/.../priority_model.pkl` predicts *synthetic project-planning priority* (`project_priority_prediction_dataset_v2_balanced.xlsx`, `10,000` rows; saved notebook test metrics: Acc `0.9030`, Weighted F1 `0.9027`), **not** citizen complaint urgency. NYC 311 contains no urgency label.

To evaluate complaint urgency reproducibly, we ran:  
**Script:** [run_exp4_urgency_eval.py](file:///d:/Desktop/smart_city_ai/research/experiments/run_exp4_urgency_eval.py)  
**Outputs:** [exp4_urgency_results.json](file:///d:/Desktop/smart_city_ai/research/experiments/exp4_urgency_results.json), [exp4_urgency_test_predictions.csv](file:///d:/Desktop/smart_city_ai/research/experiments/exp4_urgency_test_predictions.csv)  
**Dataset:** CivicDex clean mapped subset (`ML/datasets/processed/civicdex_clean.csv`; **note:** majority synthetic/synthetic-realistic provenance — breakdown shown below).  
**Model:** Word+Char TF-IDF + `LogisticRegression(C=3.0, class_weight='balanced')`  
**Ordinal Encoding:** `low = 0`, `medium = 1`, `high = 2`  
**Splits:** Train = `315` (`high=170, medium=130, low=15`), Validation = `33`, Test = `36` (`high=29, medium=7, low=0`)

### Test Metrics (Overall, `n = 36`)
- **Accuracy:** **`0.6667`** (`66.67%`)
- **Macro-Precision (2 present classes):** **`0.5564`**
- **Macro-Recall (2 present classes):** **`0.5764`**
- **Macro-F1 (2 present classes: medium, high):** **`0.5556`** *(3-label macro-F1 including absent `low` class = `0.3704`)*
- **Urgency MAE:** **`0.3333`**
- **Actual vs Predicted Counts:** Actual = `{high: 29, medium: 7}`, Predicted = `{high: 25, medium: 11}`
- **Prediction Latency:** `6.231 ms` total for 36 test records (**`0.1731 ms/sample`**)

### Per-Class Performance
| Class | Precision | Recall | F1-score | Support |
| --- | ---: | ---: | ---: | ---: |
| low (0) | 0.0000 | 0.0000 | 0.0000 | 0 |
| medium (1) | 0.2727 | 0.4286 | 0.3333 | 7 |
| high (2) | 0.8400 | 0.7241 | 0.7778 | 29 |

**Confusion Matrix** (rows = actual, cols = predicted: `[low, medium, high]`):
```
[[ 0,  0,  0],
 [ 0,  3,  4],
 [ 0,  8, 21]]
```

### Provenance Breakdown (Real vs Synthetic in Test Split)
| `source_type` | Count | Accuracy | Macro-F1 | Urgency MAE |
| --- | ---: | ---: | ---: | ---: |
| `real` | 8 | 0.5000 | 0.3333 | **0.5000** |
| `synthetic` | 2 | 0.5000 | 0.3333 | **0.5000** |
| `synthetic_realistic` | 26 | 0.7308 | 0.6410 | **0.2692** |

---

## 5. Gated Transformer Fusion

- **Status:** **BLOCKED — NO GENUINELY PAIRED MULTIMODAL DATASET**
- **Verified findings:** Zero shared incident/sample identities link any text dataset (`NYC 311`, `CivicDex`) with any image dataset (`RDD2022` is absent on disk). No Gated Transformer, early fusion, or late fusion code exists, and `torch` / `transformers` are not installed.
- Per the strict research-integrity requirement, **no artificial cross-dataset pairs were created**.

| Model | Macro-F1 | Status |
| --- | --- | --- |
| Text-only | — | Blocked (no valid paired dataset) |
| Image-only | — | Blocked (no valid paired dataset / no RDD2022) |
| Early fusion | — | Blocked |
| Late fusion | — | Blocked |
| Gated Transformer | — | Blocked |

---

## 6. Resource Optimisation — Priority-Greedy vs Exact MILP (OR-Tools Formulation)

**Script:** [run_exp6_exp7_optimization.py](file:///d:/Desktop/smart_city_ai/research/experiments/run_exp6_exp7_optimization.py)  
**Output:** [exp6_exp7_optimization_results.json](file:///d:/Desktop/smart_city_ai/research/experiments/exp6_exp7_optimization_results.json)  
**Solver Executed:** `scipy_milp_highs` (exact MILP) — fallback triggered because Windows Application Control blocked `ortools-9.15.6755` DLL loading (`OSError: [WinError 4551]`).

**Instance & Constraint Design:**
- **Complaints:** The exact `n = 36` held-out CivicDex test complaints from Exp 4 (`high=29, medium=7`), with demand `{Street Light: 7, Water: 11, Drainage: 6, Garbage: 6, Road: 6}`.
- **Simulated operational constraints (`SEED = 42`):** 10 km × 10 km grid; 5 department-specialized crews + 2 cross-trained mobile rapid-response crews (`mobile_overhead = +1.5 km`); urban travel `3 min/km`; fixed service durations (`25–50 min`); SLA unserved penalties (`low=10, medium=25, high=60`).
- **Evaluation:** Every method's resulting dispatch plan is scored using the **true actual urgency** SLA penalty.

### Average Across All 3 Shift Scenarios (Tight, Moderate, Relaxed)
| Metric | Priority-Greedy (pred. urg.) | Exact MILP (pred. urg.) | Priority-Greedy (actual urg.) | Exact MILP (actual urg., ref.) |
| --- | ---: | ---: | ---: | ---: |
| High-priority complaints served (of 29) | 22.00 | 22.33 | 24.33 | **25.33** |
| Delayed / unserved high-priority | 7.00 | 6.67 | 4.67 | **3.67** |
| Total objective cost (ground truth) | 586.71 | **558.88** | 504.01 | **440.45** |
| Travel distance cost (km equiv.) | 108.38 | 108.88 | 107.35 | **103.78** |
| Resource utilisation (%) | 89.68% | **91.27%** | 89.29% | **92.46%** |
| Unserved complaints | 9.33 | **8.67** | 9.33 | **8.33** |
| Execution time (seconds) | 0.0001 | 0.0121 | 0.0000 | 0.0090 |

### Per-Scenario Breakdown
| Scenario | Method | High Served | Delayed High | Total Obj. Cost | Travel Cost | Util. (%) | Unserved | Exec. Time (s) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Tight** (cap=3, 150 min/crew) | Priority-Greedy (pred.) | 17 | 12 | 893.77 | 73.77 | 95.24% | 16 | 0.000078 |
| **Tight** (cap=3, 150 min/crew) | Exact MILP (pred.) | 16 | 13 | 929.95 | 74.95 | 95.24% | 16 | 0.015795 |
| **Tight** (cap=3, 150 min/crew) | Priority-Greedy (actual) | 19 | 10 | 852.90 | 77.90 | 90.48% | 17 | 0.000038 |
| **Tight** (cap=3, 150 min/crew) | Exact MILP (actual, ref.) | **20** | **9** | **777.15** | **62.15** | **95.24%** | **16** | 0.005153 |
| **Moderate** (cap=4, 210 min/crew) | Priority-Greedy (pred.) | 21 | 8 | 637.08 | 107.08 | 92.86% | 10 | 0.000040 |
| **Moderate** (cap=4, 210 min/crew) | Exact MILP (pred.) | 22 | 7 | 603.09 | 108.09 | 92.86% | 10 | 0.011816 |
| **Moderate** (cap=4, 210 min/crew) | Priority-Greedy (actual) | 25 | 4 | 473.88 | 108.88 | 96.43% | 9 | 0.000028 |
| **Moderate** (cap=4, 210 min/crew) | Exact MILP (actual, ref.) | **27** | **2** | **400.60** | **105.60** | **96.43%** | **9** | 0.011881 |
| **Relaxed** (cap=6, 300 min/crew) | Priority-Greedy (pred.) | 28 | 1 | 229.30 | 144.30 | 80.95% | 2 | 0.000071 |
| **Relaxed** (cap=6, 300 min/crew) | Exact MILP (pred.) | **29** | **0** | **143.59** | 143.59 | **85.71%** | **0** | 0.008750 |
| **Relaxed** (cap=6, 300 min/crew) | Priority-Greedy (actual) | 29 | 0 | 185.26 | **135.26** | 80.95% | 2 | 0.000049 |
| **Relaxed** (cap=6, 300 min/crew) | Exact MILP (actual, ref.) | **29** | **0** | **143.59** | 143.59 | **85.71%** | **0** | 0.009876 |

---

## 7. Urgency-Error Impact Experiment

Using identical test complaints (`n = 36`, **Urgency MAE = `0.3333`**, `8` high→medium false downgrades and `4` medium→high false upgrades) and identical simulated crew/budget constraints:

| Scenario | MILP Cost (Actual Ref.) | MILP Cost (Predicted) | Cost Penalty from Urgency Error | High-Priority Lost | Greedy Cost (Predicted) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Tight | 777.15 | 929.95 | **+152.80 (+19.66%)** | **4** | 893.77 |
| Moderate | 400.60 | 603.09 | **+202.49 (+50.55%)** | **5** | 637.08 |
| Relaxed | 143.59 | 143.59 | **+0.00 (+0.00%)** | **0** | 229.30 |
| **Average** | **440.45** | **558.88** | **+118.43 (+26.89%)** | **3.00** | **586.71** |

**Key research takeaway:**
1. With **accurate urgency labels**, exact MILP strictly outperforms Priority-Greedy in **every** scenario (avg cost `440.45` vs `504.01`, **−12.6%**, serving `+1.0` more high-priority complaint).
2. With **noisy urgency predictions (`MAE = 0.3333`)**, downstream optimization cost degrades by **+26.89% on average** (peaking at **+50.55%** and **5 lost high-priority complaints** under moderate capacity).
3. In the **Tight** capacity regime, global optimization against misclassified urgency labels *amplifies* false downgrades slightly more than the greedy heuristic (`929.95` vs `893.77`) — highlighting why improving urgency prediction accuracy directly governs optimization effectiveness.

---

## 8. Overall Results Table

| Experiment | Dataset | Main Result |
| --- | --- | --- |
| Complaint classification | NYC 311 (`n_train=291, n_test=38`) | Macro-F1 = **0.7939** (Acc = **97.37%**, Weighted F1 = 0.9609) |
| Complaint classification | CivicDex (`n_train=315, n_test=36`) | Macro-F1 = **0.9498** (Acc = **94.44%**) |
| Speech recognition | Common Voice *(blocked; open alternatives shown)* | Common Voice: **BLOCKED**; SLR127 Tamil (`n=50`): WER = **0.7331**, CER = **0.2321**; Svarah EN (`n=50`): WER = **0.0908**, CER = **0.0391** |
| Road damage | RDD2022 | **BLOCKED** (dataset and object detector absent on disk) |
| Priority / urgency prediction | CivicDex clean subset (`n_test=36`; mostly synthetic) | Macro-F1 = **0.5556** (2 present classes), Urgency MAE = **0.3333** (`real n=8`: MAE = **0.5000**), latency = **0.1731 ms/sample** |
| Fusion comparison | Valid paired multimodal dataset | **BLOCKED** (no genuinely paired text+image dataset on disk) |
| Resource optimisation | Common simulated scenarios on CivicDex test (`n=36`, 7 crews, 3 regimes; HiGHS MILP fallback) | Avg obj. cost: Exact MILP = **440.45** (actual urg.) / **558.88** (pred. urg.) vs Priority-Greedy = **504.01** (actual) / **586.71** (pred.) |
| Urgency-error impact | Common simulated scenarios (`MAE = 0.3333`) | Avg cost penalty = **+118.43 (+26.89%)**; avg **3.0** high-priority complaints lost (worst: **+50.55%**, **5 lost** in Moderate shift) |
