# UrbanPulse — Author Input Required

Items below **cannot** be determined by inspecting the repository (`d:\Desktop\smart_city_ai`) and require explicit confirmation from the research authors before final EAI manuscript submission.

---

### 1. Complete Bibliographic Reference & Publication Status of Phase I
- **Why needed:** No Phase I manuscript (`.pdf`, `.docx`, `.tex`), DOI, or citation entry exists anywhere in the repository (`research/experiments/E1_E12_experiment_register.csv`).
- **What author must provide:** Exact title, authors, venue/journal, year, submission/acceptance status, and DOI/URL of Phase I.
- **Manuscript section affected:** Introduction, Related Work, and Phase I vs Phase II Novelty Comparison table.

### 2. Exact Mapping of Experiments E1–E12 to the Submitted Manuscript
- **Why needed:** The repository contains no specification defining E1–E12 (`research/experiments/E1_E12_experiment_register.csv` marks all 12 as `MISSING_SOURCE_DOCUMENT`).
- **What author must provide:** The exact E1–E12 table from the previous manuscript draft so each experiment ID maps unambiguously to the audited scripts and JSON outputs.
- **Manuscript section affected:** Experimental Setup & Results (E1–E12).

### 3. Hardware & Environment Specifications for Earlier Offline Runs
- **Why needed:** `ML/datasets/metadata/speech_evaluation_report.json` and `ML/models/nlp/evaluation_report.json` do not record CPU/RAM/wall-clock timing metadata (unlike the newer `gated_transformer` and `rdd2022` experiments, which record `Windows 10/11`, `13th Gen Intel Core i5-1335U`, Python `3.11.9`).
- **What author must provide:** Confirmation that all local benchmarks ran on the same workstation (or specify separate hardware if any model ran elsewhere) and whether `yolov8s` will be re-run for 50 epochs on a Colab T4 GPU using `urbanpulse_rdd2022_yolov8s_colab.ipynb`.
- **Manuscript section affected:** Experimental Environment & Reproducibility section.

### 4. End-to-End Functional Testing Screenshots, Demo Logs & MySQL Live State
- **Why needed:** During this read-only audit, MySQL, Spring Boot (`:8082`), and Flask (`:8000`) were not running (`verify_all_ml_models.py` returned `WinError 10061`), and `JAVA_HOME` was not configured in the shell to execute Maven tests (`mvn test`).
- **What author must provide:** Live screenshots/screen recordings of citizen voice submission, officer status update, admin dashboard, and a clean `mvn test` run log with `JAVA_HOME` set, if live UI claims are included.
- **Manuscript section affected:** System Implementation & Functional Verification section.

### 5. Clarification on Phase I / Phase II Conflict & Priority Model Re-evaluation Scope
- **Why needed:** `xgboost_conflict_model.pkl` and `priority_model.pkl` were trained in `smart_city_models/ML_Model_Comparison/` notebooks on synthetic datasets (`10,000` rows each). No independent real-world municipal project conflict dataset exists in the repo.
- **What author must provide:** Confirmation on how the manuscript will frame `xgboost_conflict_model.pkl` and `priority_model.pkl` (e.g., as synthetic infrastructure-planning baselines vs CivicDex complaint urgency evaluation).
- **Manuscript section affected:** Conflict Prediction, Priority/Urgency Evaluation, and Limitations.

### 6. Choice of Dataset Framing for Gated Transformer Fusion (`StreetView Global`)
- **Why needed:** `Reubencf/streetview-global` uses real Mapillary photos paired with **VLM-generated (`google/gemma-4-31B-it`) descriptions and `setting` labels** — not human-authored citizen complaints.
- **What author must provide:** Approval of the exact wording framing F1–F5 as a *paired multimodal urban-scene classification benchmark* rather than citizen complaint fusion.
- **Manuscript section affected:** Multimodal Fusion Methodology, Results, and Threats to Validity.

### 7. Decision on Unimplemented / Missing-Evaluation Modules (E7, E8, E10, E11, E12)
- **Why needed:** The repository has no quantitative evaluation outputs for SHAP faithfulness (E7), image authenticity detection (E8), recommendation quality (E10), end-to-end integrated latency (E11), or chatbot safety/grounding (E12), and **zero** implementation of duplicate complaint detection.
- **What author must provide:** Either authorize scoping these out of Phase II claims (marking them as engineering/heuristic features or future work) OR specify if quantitative benchmarks should be added before submission.
- **Manuscript section affected:** Abstract, Architecture Claims, Evaluation Matrix, and Future Work.
