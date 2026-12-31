# UrbanPulse — Complete Implementation & Research Evidence Audit

**Audit Date:** 2026-12-27  
**Repository:** `d:\Desktop\smart_city_ai`  
**Audit Scope:** Read-only code, config, schema, test, and experiment-output inspection. Zero application, ML, or manuscript files were modified.

---

## Executive Summary

1. **Overall Implementation Status:** Full-stack **React 19 + TypeScript + Spring Boot 3.2 (Java 21) + MySQL (Flyway) + Python Flask** smart-city platform is implemented and wired across citizen engagement, RBAC governance, GIS hotspots, weather risk, and live voice/NLP complaints.
2. **Critical Architectural Gap:** Several UI/manuscript features are **rule-based/heuristic** rather than trained ML (`media-verification`, `recommendations`, `weather-risk`, Flask `resource-optimization`), the frontend `/resource-optimization` page uses **hardcoded static cards**, **duplicate complaint detection does not exist**, and frontend notifications use **6s/10s polling** rather than subscribing to the backend STOMP WebSocket.
3. **Offline Research vs Live App:** **YOLOv8s (RDD2022)**, **Gated Transformer Fusion (StreetView Global)**, **CivicDex Urgency Classifier**, and **Exact MILP Resource Optimization** are **completed offline research experiments** and are **not** deployed in `ML/app.py` or Spring Boot.

---

## PART 1 — Project Structure & Technology Audit

| Component | Technology | Evidence File | Actual Status |
| --- | --- | --- | --- |
| **Frontend** | React `19.2.0`, TypeScript `5.8.3`, TanStack Router `1.168.25` / Start `1.167.50`, Tailwind CSS `4.2.1`, Vite `8.0.16`, Recharts `2.15.4`, Radix UI | `frontend/package.json` | **Implemented** (`tsc --noEmit` passed with 0 errors) |
| **Backend** | Java `21`, Spring Boot `3.2.12`, Spring Data JPA, Spring Security, Spring Mail, OpenPDF `1.3.39`, Apache POI `5.2.5` | `backend/pom.xml` | **Implemented** (8 test files on disk; `mvn test` blocked in shell by missing `JAVA_HOME`) |
| **Database & Migrations** | MySQL (`mysql-connector-j`), Flyway (`flyway-core`, `flyway-mysql`), `V1__initial_schema.sql`, `V2__add_gis_coordinates.sql`, `V3__add_chat_messages.sql` | `backend/src/main/resources/application.properties`, `db/migration/` | **Implemented** (`ddl-auto=validate`, schema migrations versioned) |
| **AI / ML Service** | Python `3.11.9`, Flask `>=3.0`, scikit-learn `1.9.0`, XGBoost `3.2.0`, `faster-whisper>=1.0`, NumPy `2.4.6`, pandas `3.1.2`, Pillow, `jiwer` | `ML/requirements.txt`, `ML/app.py` | **Implemented** (`29/29` ML unit tests pass; live server not running during audit) |
| **Authentication & RBAC** | Stateless JWT (`jjwt 0.11.5`), BCrypt, `@EnableMethodSecurity`, roles `CITIZEN`, `DEPARTMENT_OFFICER`, `ADMIN` | `SecurityConfig.java`, `JwtAuthFilter.java`, `JwtUtil.java` | **Implemented** (env-based `JWT_SECRET`, no hardcoded secret) |
| **API Communication** | REST JSON & Multipart (`RestTemplate` Java→Flask, `fetch` React→Spring, direct `fetch` React→Flask for SHAP); SSE (`TEXT_EVENT_STREAM`) for Chatbot | `MlServiceClient.java`, `frontend/src/lib/api.ts`, `ChatbotController.java` | **Implemented** |
| **Real-Time Communication** | Backend STOMP/SockJS (`/ws-notifications`, `/topic/notifications`); Frontend **6s/10s HTTP polling** (`setInterval`) | `WebSocketConfig.java`, `NotificationService.java`, `NotificationBell.tsx:25`, `NotificationsPopover.tsx:27` | **Split:** Backend broadcasts STOMP; frontend polls HTTP instead |
| **Deployment & Config** | Dockerfiles (`backend/Dockerfile`, `ML/Dockerfile`), `render.yaml`, `vercel.json`, env-var properties | `render.yaml`, `vercel.json`, `application.properties` | **Configured** |

---

## PART 2 — Module-by-Module Implementation Audit

### A. Citizen Engagement

| Module | Frontend | Backend | ML/API | Functional Test Evidence | Quantitative Evaluation | Status |
| --- | --- | --- | --- | --- | --- | --- |
| 1. Citizen registration & login | `routes/login.tsx` | `AuthController`, `AuthService` | N/A | `SecurityAndGovernanceTest.java` (not run here; `JAVA_HOME` unset), `EmailAndNotificationTest.java` | N/A | **IMPLEMENTED, TEST NOT FOUND** *(tests exist on disk, not executed in this session)* |
| 2. Complaint registration | `routes/citizen.tsx` | `ComplaintController`, `ComplaintService` | Calls `/predict/media-verification` | `VoiceAndNlpComplaintTest.java` (on disk) | N/A | **IMPLEMENTED, TEST NOT FOUND** *(in this session)* |
| 3. Complaint tracking & status updates | `routes/citizen.tsx` | `ComplaintController` (`GET /user/{id}`, `PATCH /{id}/status`) | N/A | `SecurityAndGovernanceTest.java` (on disk) | N/A | **IMPLEMENTED, TEST NOT FOUND** |
| 4. Image & document uploads | `routes/citizen.tsx` | `ComplaintService.create()` (`uploads/complaints`) | `/predict/media-verification` | `VoiceAndNlpComplaintTest.java` (on disk) | No quantitative benchmark | **IMPLEMENTED BUT NOT QUANTITATIVELY EVALUATED** |
| 5. Complaint text classification | `citizen.tsx` (`classifyText`) | `ComplaintController.classifyComplaint` → `VoiceComplaintService` | `ML/app.py` `/api/ml/complaints/classify` (`complaint_classifier.py`) | `ML/tests/test_complaint_classifier.py` (4/4 pass), `ML/test_app.py` (pass) | `evaluation_report.json`: `n=74`, Acc `95.95%`, Macro-F1 `0.9582`; separate NYC 311 `0.7939` & CivicDex `0.9498` | **IMPLEMENTED AND FUNCTIONALLY TESTED** *(ML side)* / **TRAINED AND EVALUATED OFFLINE** |
| 6. Multilingual support (EN/TA) | `lib/i18n.tsx`, `geminiTranslate.ts` (note: client Gemini translation is a no-op stub returning raw text to avoid exposing API keys) | `ChatbotService` Tamil detection + `VoiceComplaintService` (`ta`/`en`) | `complaint_classifier.py` (Unicode + Tanglish) | `test_complaint_classifier.py` (Tamil/Tanglish pass) | Tamil F1 `0.9283` (`n=30`), Tanglish Acc `1.0` (`n=6`) | **PARTIALLY IMPLEMENTED** *(client translation stubbed; NLP & Chatbot support EN/TA)* |
| 7. Speech-to-text | `citizen.tsx` (MediaRecorder + 16kHz WAV) | `VoiceComplaintService` | `speech_service.py` (`faster-whisper-small`) | `ML/tests/test_speech_service.py` (5/5 pass), `ML/test_app.py` (pass) | `speech_evaluation_report.json`: SLR127 TA `WER=0.7331` (`n=50`), Svarah EN `WER=0.0908` (`n=50`) | **IMPLEMENTED AND FUNCTIONALLY TESTED** *(ML side)* |
| 8. Voice complaint registration | `citizen.tsx` (record, stop, cancel, 1.8s stream-chunk, preview) | `ComplaintController` (`/voice/transcribe`, `/voice/stream-chunk`, `create`) | `/api/ml/speech/transcribe` & `/stream-chunk` | `VoiceAndNlpComplaintTest.java` (on disk) | Same as #5 & #7 | **IMPLEMENTED, TEST NOT FOUND** *(Java test not run in session)* |
| 9. Citizen chatbot | `components/CityChatbot.tsx` (SSE streaming) | `ChatbotController`, `ChatbotService`, `RAGService`, `LLMService` (Gemini + fallback) | N/A (Spring Boot handles LLM/RAG) | `ChatbotIntegrationTest.java` (11 `@Test` on disk), `LLMServiceTest.java` (4 `@Test` on disk) | **None** (E12 not run) | **IMPLEMENTED BUT NOT QUANTITATIVELY EVALUATED** |
| 10. Duplicate complaint detection | **None** | **None** | **None** | **None** | **None** | **NOT IMPLEMENTED** |
| 11. Complaint recommendations | **None** *(project recommendations exist in `admin.tsx` / `ML/app.py`, not complaint recommendations)* | **None** | **None** | **None** | **None** | **NOT IMPLEMENTED** |
| 12. Notifications (in-app & email) | `NotificationBell.tsx` (6s poll), `NotificationsPopover.tsx` (10s poll) | `NotificationService` (DB + STOMP + `EmailService` SMTP) | N/A | `EmailAndNotificationTest.java` (on disk) | N/A | **PARTIALLY IMPLEMENTED** *(frontend polls HTTP instead of STOMP; email works when env configured)* |

### B. Administrative & Governance

| Module | Frontend | Backend | ML/API | Functional Test Evidence | Quantitative Evaluation | Status |
| --- | --- | --- | --- | --- | --- | --- |
| 13. Admin dashboard | `routes/admin.tsx` | `AdminController`, `DashboardController`, `AnalyticsController` | Indirect (via projects) | `SecurityAndGovernanceTest.java` (on disk) | N/A | **IMPLEMENTED, TEST NOT FOUND** |
| 14. Department-wise dashboard | `routes/officer.tsx` | `OfficerController` | Indirect | `SecurityAndGovernanceTest.java` (on disk) | N/A | **IMPLEMENTED, TEST NOT FOUND** |
| 15. Role-based access control | Route guards in UI | `SecurityConfig.java` + `@PreAuthorize` | N/A | `SecurityAndGovernanceTest.java`, `RoleTest.java` (on disk) | N/A | **IMPLEMENTED, TEST NOT FOUND** |
| 16. JWT authentication | `lib/api.ts` Bearer token | `JwtUtil.java`, `JwtAuthFilter.java` | N/A | `SecurityAndGovernanceTest.java` (on disk) | N/A | **IMPLEMENTED, TEST NOT FOUND** |
| 17. Interdepartmental project coordination | `routes/projects.tsx`, `admin.tsx`, `officer.tsx` | `ProjectController`, `ProjectService` | Calls `/predict/conflict`, `/predict/recommendations` | `ProjectAndPredictionIntegrationTest.java` (on disk) | N/A | **IMPLEMENTED, TEST NOT FOUND** |
| 18. Project conflict detection | `routes/ai-conflict.tsx`, `conflict-heatmap.tsx` | `PredictionService`, `ProjectService`, `MlServiceClient` | `/predict/conflict` (`xgboost_conflict_model.pkl`) | `ML/test_app.py` (conflict tests pass) | Trained on **synthetic** 10k rows (`processed_project_conflict_dataset_v3.csv`); no Phase II real-data re-eval | **IMPLEMENTED AND FUNCTIONALLY TESTED** *(ML unit tests)* |
| 19. GIS map & hotspot identification | `routes/gis-map.tsx`, `admin/gis-map.tsx`, `officer/gis-map.tsx` | `HotspotController`, `HotspotService` | `/gis/hotspots` (Haversine `DBSCAN`) | `ML/test_app.py` (DBSCAN tests pass) | No quantitative spatial ground-truth eval | **IMPLEMENTED BUT NOT QUANTITATIVELY EVALUATED** |
| 20. Weather info & risk analysis | `routes/weather-risk.tsx` | `WeatherRiskController`, `WeatherService` (Open-Meteo API) | `/predict/weather-risk` (weighted formula) | None found | None | **IMPLEMENTED BUT NOT QUANTITATIVELY EVALUATED** |
| 21. Resource allocation & optimisation | `routes/resource-optimization.tsx` (**hardcoded static state!**) | **None** | `/predict/resource-optimization` (heuristic in `ML/app.py`, **unused by UI**); offline MILP in `research/experiments/` | None for UI/endpoint | Offline MILP on CivicDex + simulated crews (`exp6_exp7_optimization_results.json`) | **PARTIALLY IMPLEMENTED** *(UI is static; research MILP is offline only)* |
| 22. Priority & urgency prediction | `admin.tsx`, `ai-conflict.tsx` (`priorityPrediction`) | `PredictionService` (`priority_model.pkl` = project priority) | `/predict/priority` (`priority_model.pkl`); offline CivicDex urgency in `research/experiments/` | `ML/test_app.py` (priority test passes) | Project priority (synthetic 10k): Acc `0.9030`; Complaint urgency (CivicDex `n=36`): Macro-F1 `0.5556`, MAE `0.3333` | **IMPLEMENTED AND FUNCTIONALLY TESTED** *(project priority)* / **TRAINED AND EVALUATED OFFLINE** *(complaint urgency)* |
| 23. SHAP explainability | `ShapExplanationCard.tsx` (`admin.tsx:536`) | **None** (frontend calls Flask directly) | `/predict/shap-explanation` (XGBoost `TreeSHAP`) | `ML/test_app.py` (SHAP test passes) | **None** (E7 faithfulness not run) | **IMPLEMENTED BUT NOT QUANTITATIVELY EVALUATED** |

### C. Multimodal AI & Computer Vision

| Module | Frontend | Backend | ML/API | Functional Test Evidence | Quantitative Evaluation | Status |
| --- | --- | --- | --- | --- | --- | --- |
| 24. Text classification model | `citizen.tsx` | `VoiceComplaintService` | `complaint_classifier.py` | `test_complaint_classifier.py` + `test_app.py` (pass) | `evaluation_report.json` + `exp1_classification_results.json` | **IMPLEMENTED AND FUNCTIONALLY TESTED** *(live)* / **TRAINED AND EVALUATED OFFLINE** |
| 25. Speech recognition model | `citizen.tsx` | `VoiceComplaintService` | `speech_service.py` | `test_speech_service.py` + `test_app.py` (pass) | `speech_evaluation_report.json` (SLR127 TA, Svarah EN) | **IMPLEMENTED AND FUNCTIONALLY TESTED** *(live)* |
| 26. Image-based road damage detection | **None** | **None** | **None** (offline `research/experiments/rdd2022/` only) | N/A | YOLOv8s (`mAP@0.5=0.1809`), XGB v1/v2 (`0.0000`) | **TRAINED AND EVALUATED OFFLINE** |
| 27. Image authenticity / manipulation detection | Shown on complaint cards | `ComplaintService` → `MediaVerification` | `/predict/media-verification` (keywords + ELA + FFT + Laplacian heuristics) | `ML/test_app.py` (1 unit test passes) | **None** (E8 not run) | **IMPLEMENTED BUT NOT QUANTITATIVELY EVALUATED** |
| 28. Gated Transformer multimodal fusion | **None** | **None** | **None** (offline `research/experiments/gated_transformer/` only) | `fusion_models.py` gradient check passed | StreetView Global 3-seed Macro-F1 `0.7771 ± 0.0063` | **TRAINED AND EVALUATED OFFLINE** |
| 29. Missing-modality handling | N/A | N/A | Offline `fusion_models.py` (`[m_t, m_v]` + train-mean imputation) | Audited at logit level (`final_research_audit.md`) | `missing_modality_results.json` | **TRAINED AND EVALUATED OFFLINE** |
| 30. Urgency error analysis | N/A | N/A | Offline `run_exp6_exp7_optimization.py` | Verified output JSON | `+26.89%` avg cost penalty (`MAE = 0.3333`) | **TRAINED AND EVALUATED OFFLINE** |

---

## PART 3 — Verify Deployed Models
See full deployment matrix in [URBANPULSE_DEPLOYMENT_VERIFICATION.md](file:///d:/Desktop/smart_city_ai/URBANPULSE_DEPLOYMENT_VERIFICATION.md).

---

## PART 4 — Experiment E1–E12 Audit

*Note: `research/experiments/E1_E12_experiment_register.csv` records `MISSING_SOURCE_DOCUMENT` because no Phase I manuscript defining E1–E12 is in the repo. Mapping below uses the standard E1–E12 titles from your audit specification:*

| Experiment | Script Exists | Executed | Dataset | Eval Output Exists | Metrics Available | Reproducible | Missing Work / Limitations |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **E1:** Complaint text classification | **Yes** (`ML/scripts/train_complaint_classifier.py`, `run_exp1_separate_classification.py`) | **COMPLETED** | NYC 311 (`366`), CivicDex (`384`) | `evaluation_report.json`, `exp1_classification_results.json` | Acc, Macro-P/R/F1, Weighted-F1, CM | **Yes** | Small clean test sets (`n=38`, `n=36`); `Drainage` NYC test support=1 |
| **E2:** Road damage detection | **Yes** (`run_rdd2022_experiment.py`, `run_improved_rdd2022.py`, `run_yolov8_local_cpu.py`) | **PARTIALLY COMPLETED** | `dronefreak/RDD2022` (`300` images) | `evaluation_results.json`, `improved_evaluation_results.json`, `yolov8_evaluation.json` | XGB v1/v2 `mAP@0.5=0.0000`; YOLOv8s `mAP@0.5=0.1809` | **Yes** | YOLOv8s ran 10 epochs @ `416` on CPU (`300` images); Faster R-CNN **NOT RUN** (GPU needed) |
| **E3:** Speech recognition | **Yes** (`ML/scripts/evaluate_speech_recognition.py`) | **PARTIALLY COMPLETED** | SLR127 Tamil (`n=50`), Svarah EN (`n=50`) | `speech_evaluation_report.json` | WER, CER, failed=0 | **Yes** | **Common Voice BLOCKED** (manual auth); avg transcription time not logged in JSON |
| **E4:** Multimodal fusion comparison | **Yes** (`run_gated_transformer_experiments.py`) | **COMPLETED** | `Reubencf/streetview-global` shard 0 (`2,400` paired) | `fusion_comparison.csv`, `*_results.json`, `statistical_comparison.md` | 3-seed Acc, Macro-P/R/F1, Weighted-F1, latency, params | **Yes** | VLM-generated captions/labels (not citizen complaints); `64×64` ViT from scratch |
| **E5:** Missing-modality robustness | **Yes** (`run_gated_transformer_experiments.py`) | **COMPLETED** | Same (`n=358` test) | `missing_modality_results.json`, `final_research_audit.md` | Acc, Macro-F1, gate activations, logit deltas | **Yes** | No modality dropout during training; text-branch dominance |
| **E6:** Priority & urgency prediction | **Yes** (`priority_prediction_model.ipynb`, `run_exp4_urgency_eval.py`) | **COMPLETED** | Synthetic 10k xlsx (project); CivicDex `n=36` (complaint urgency) | `exp4_urgency_results.json` | Acc, Macro-F1, **Urgency MAE**, latency, `real` vs `synth` | **Yes** | CivicDex test set small (`n=36`, only `8` real rows); `openpyxl` missing for `.xlsx` |
| **E7:** SHAP explanation faithfulness | **No** (only endpoint unit test) | **NOT RUN** | — | **OUTPUT NOT FOUND** | None | No | Design & run deletion/insertion faithfulness benchmark |
| **E8:** Image authenticity detection | **No** (only endpoint unit test) | **NOT RUN** | — | **OUTPUT NOT FOUND** | None | No | Evaluate `/predict/media-verification` on labeled real vs AI/tampered images |
| **E9:** Resource allocation optimisation | **Yes** (`run_exp6_exp7_optimization.py`) | **PARTIALLY COMPLETED** | CivicDex test (`n=36`) + simulated 7-crew benchmark (`SEED=42`) | `exp6_exp7_optimization_results.json` | Obj cost, high-priority served, travel cost, util %, runtime, urgency-error impact | **Yes** | Ran **SciPy HiGHS MILP** (WDAC blocked `ortools` DLL); crew/depot/budgets are simulated |
| **E10:** Recommendation quality | **No** | **NOT RUN** | — | **OUTPUT NOT FOUND** | None | No | Define & evaluate ranking/relevance metrics |
| **E11:** End-to-end integrated latency | **No** | **NOT RUN** | — | **OUTPUT NOT FOUND** | None | No | Measure live Spring+Flask+MySQL P50/P95 latency under load |
| **E12:** Chatbot safety & grounding | **No** (only JUnit integration tests on disk) | **NOT RUN** | — | **OUTPUT NOT FOUND** | None | No | Run quantitative faithfulness / prompt-injection benchmark |

---

## PART 5 — Verification of Previously Reported Research Results

Every reported number below was **cross-checked directly against its saved JSON/CSV file on disk**:

1. **Text Classification (`research/experiments/exp1_classification_results.json`):**
   - **NYC 311:** `train=291, val=37, test=38` (total `366`). Acc = **`97.37%`**, Macro-P = `0.7882`, Macro-R = `0.8000`, Macro-F1 = **`0.7939`**, Weighted-F1 = `0.9609`. *(Safe to report with note that `Drainage Problem` test support = `1`.)*
   - **CivicDex:** `train=315, val=33, test=36` (total `384`). Acc = **`94.44%`**, Macro-P = `0.9692`, Macro-R = `0.9381`, Macro-F1 = **`0.9498`**, Weighted-F1 = `0.9444`. *(Safe to report; note mostly synthetic/synthetic-realistic provenance.)*
   - **Combined NLP Deployment Model (`ML/models/nlp/evaluation_report.json`):** `n_test=74`, Acc = **`95.95%`**, Macro-F1 = **`0.9582`**.
2. **Speech Recognition (`ML/datasets/metadata/speech_evaluation_report.json`):**
   - **Common Voice:** **0 files on disk** (not downloaded/evaluated).
   - **Tamil (IISc-MILE SLR127, `n=50`):** WER = **`0.7331`**, CER = **`0.2321`**, `0` failed.
   - **Indian English (AI4Bharat Svarah mirror, `n=50`):** WER = **`0.0908`**, CER = **`0.0391`**, `0` failed.
   - *(Safe to report as open-access replacements for Common Voice; avg transcription time is not recorded in JSON.)*
3. **Priority / Urgency Prediction (`research/experiments/exp4_urgency_results.json`):**
   - **CivicDex (`n_test=36`):** Acc = **`0.6667`**, Macro-F1 (2 present classes) = **`0.5556`**, Urgency MAE = **`0.3333`**, latency = **`0.1731 ms/sample`**. Real-labelled subset (`n=8`): Acc = `0.5000`, Macro-F1 = `0.3333`, MAE = **`0.5000`**. *(Safe to report with provenance breakdown.)*
4. **Gated Transformer (`research/experiments/gated_transformer/fusion_comparison.csv`, `final_research_audit.md`):**
   - `Reubencf/streetview-global` shard 0 (`cc-by-sa-4.0`), `2,400` paired samples across `1,826` Mapillary `sequence` groups (`train=1,682, val=360, test=358`; `0` sequence leakage).
   - 3-seed Macro-F1 (`mean ± ddof=0 std`): F1 = `0.7408 ± 0.0394`, F2 = `0.3404 ± 0.0459`, F3 = **`0.7965 ± 0.0266`**, F4 = `0.7945 ± 0.0253`, F5 = `0.7771 ± 0.0063`.
   - **Offline research only** — not used in the live application.
5. **Road Damage Detection (`research/experiments/rdd2022/yolov8_evaluation.json`, `improved_evaluation_results.json`):**
   - `dronefreak/RDD2022` (`cc-by-sa-4.0`, derived from Figshare `CC BY 4.0`), `300` images (`0` cross-split SHA-256 duplicates).
   - **Primary held-out result (`country_stratified_test`, `n=60`):** YOLOv8s (`10` epochs @ `416` CPU, `21.44 MB`) = **`mAP@0.5 = 0.1809`**, **`mAP@0.5:0.95 = 0.0759`**. *(Do NOT report `cross_country_test = 0.2591` as unseen generalization due to train-split overlap.)*
   - Handcrafted XGBoost v1 & v2 both = **`0.0000` strict mAP@0.5**. **Offline research only.**
6. **Resource Optimisation (`research/experiments/exp6_exp7_optimization_results.json`):**
   - Executed via **SciPy HiGHS MILP** (`ortools` DLL blocked by WDAC `WinError 4551`).
   - Exact MILP avg objective cost: **`440.4454`** (actual urgency) vs **`558.8766`** (predicted urgency, `MAE = 0.3333`) vs Priority-Greedy **`504.0135`** (actual) / **`586.7147`** (predicted).
   - **Verified `26.89%` penalty calculation:** `(558.8766 - 440.4454) / 440.4454 = 118.4312 / 440.4454 = +26.889%` → **`+26.89%`**!
   - Spatial grid, crew depots, capacities, and SLA weights are **deterministic simulated constraints (`SEED=42`)**.

---

## PART 6 — Real-Time Functionality Audit (Code-Traced)

| Flow | Verified Code Path (Frontend → API → Backend → DB/ML → Response) | Real-Time Mechanism |
| --- | --- | --- |
| 1. Citizen submits complaint | `citizen.tsx` → `complaintsApi.create` → `ComplaintController.create` → `ComplaintService.create()` | Sync HTTP REST |
| 2. Saved in MySQL | `ComplaintService.create()` → `ComplaintRepository.save()` (`complaints` + `media_verification` tables) | Sync JPA/MySQL |
| 3. Backend invokes ML | `ComplaintService.create()` → `MlServiceClient.verifyMedia()` (`/predict/media-verification`); voice uses `/voice/transcribe` & `/classify` | Sync `RestTemplate` |
| 4. Prediction stored/returned | `MediaVerificationRepository.save()` + `PredictionRepository.save()` (for `/api/predict`) | Sync JPA/MySQL |
| 5. Admin views complaint | `admin.tsx` → `complaintsApi.getAll()` → `ComplaintController.getAll()` → `ComplaintService.getAll()` | Manual/page-load HTTP |
| 6. Department assignment | Automatic rule-matching in `ComplaintService.findMatchingOfficer(category)` by keyword | Sync at creation |
| 7. Status updates reach citizen | `ComplaintController.updateStatus` → `ComplaintService.updateStatus()` → `EmailService` + `NotificationService` | Citizen sees on reload or **6s poll** |
| 8. Notifications delivered | Backend `NotificationService` saves to MySQL + sends STOMP `/topic/...` + SMTP email | **Frontend uses 6s/10s HTTP polling** (`NotificationBell.tsx`, `NotificationsPopover.tsx`), NOT STOMP |
| 9. Chatbot retrieves live DB | `CityChatbot.tsx` → `POST /api/chatbot/stream` → `ChatbotService` (role-scoped MySQL + RAG + Gemini SSE) | **Real SSE streaming** |
| 10. RBAC blocks unauthorized access | `SecurityConfig.java` + `@PreAuthorize` + `ComplaintController` ownership checks | Enforced at filter/controller |
| 11. Duplicate complaint detection | **Not found in codebase** | **NOT IMPLEMENTED** |
| 12. GIS hotspots update | `gis-map.tsx` → `GET /api/gis/hotspots` → `HotspotService.analyze()` → `POST /gis/hotspots` (DBSCAN) | On-demand HTTP GET |

---

## PART 7 — Testing & Execution Audit

| Test | Command | Executed? | Result | Evidence |
| --- | --- | --- | --- | --- |
| **ML Service Unit Tests (`ML/tests`)** | `python -m unittest discover -s d:\Desktop\smart_city_ai\ML\tests -v` | **Yes** | **9 / 9 PASSED** (`0.109s`) | Executed in this session |
| **ML Flask App Tests (`ML/test_app.py`)** | `python -m unittest d:\Desktop\smart_city_ai\ML\test_app.py -v` | **Yes** | **20 / 20 PASSED** (`2.584s`) | Executed in this session |
| **Frontend TypeScript Check** | `cd frontend; node ./node_modules/typescript/bin/tsc --noEmit` | **Yes** | **PASSED** (`exit code 0`) | Executed in this session |
| **Backend Maven Tests (`8` JUnit files, `37` `@Test`)** | `apache-maven-3.9.6\bin\mvn.cmd test -q` | **No** (Blocked) | `JAVA_HOME environment variable is not defined correctly` | Files verified under `backend/src/test/java/com/smartcity/` |
| **Live End-to-End Integration (`verify_all_ml_models.py`)** | `python ML/verify_all_ml_models.py` | **No** (Servers stopped) | `WinError 10061` (ports `8000` / `8082` refused) | Executed in this session |

---

## PART 8–10 — Summary, Remaining Work & Recommended Order

- **Author Input Required:** See [URBANPULSE_AUTHOR_INPUT_REQUIRED.md](file:///d:/Desktop/smart_city_ai/URBANPULSE_AUTHOR_INPUT_REQUIRED.md).
- **EAI Gap Analysis:** See [URBANPULSE_EAI_EXPERIMENT_GAP_ANALYSIS.md](file:///d:/Desktop/smart_city_ai/URBANPULSE_EAI_EXPERIMENT_GAP_ANALYSIS.md).
- **Model Deployment Matrix:** See [URBANPULSE_DEPLOYMENT_VERIFICATION.md](file:///d:/Desktop/smart_city_ai/URBANPULSE_DEPLOYMENT_VERIFICATION.md).

### Exact Remaining Work & Recommended Priority Order Before EAI Resubmission
1. **Supply Phase I reference & E1–E12 mapping** (Author input) so the Phase I vs Phase II boundary is unambiguous.
2. **Align manuscript claims strictly with verified evidence** (`URBANPULSE_DEPLOYMENT_VERIFICATION.md` & `URBANPULSE_EAI_EXPERIMENT_GAP_ANALYSIS.md`): separate live app models from offline research benchmarks, disclose VLM-generated `StreetView Global` provenance, and disclose SciPy HiGHS MILP + simulated crew constraints.
3. **Run `urbanpulse_rdd2022_yolov8s_colab.ipynb` on a T4 GPU** (50 epochs, `imgsz=640`) if stronger RDD2022 mAP is needed beyond the 10-epoch CPU baseline (`mAP@0.5 = 0.1809`).
4. **Run `mvn test` with `JAVA_HOME` set** and capture clean Java test logs + live UI screenshots if functional test logs are cited.
5. **Decide on E7, E8, E10, E11, E12 & Duplicate Detection:** either scope them out of quantitative Phase II claims or implement/benchmark them before submission.
