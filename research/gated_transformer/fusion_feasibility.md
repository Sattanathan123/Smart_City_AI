# Gated Transformer Multimodal Fusion — Feasibility Audit

## 1. Current Implementation Status
- **Gated Transformer fusion:** **NOT IMPLEMENTED** — zero PyTorch/TensorFlow/Keras fusion architectures, cross-attention layers, or gating modules exist anywhere in `d:\Desktop\smart_city_ai`.
- **Road-damage vision model / RDD2022:** **NOT IMPLEMENTED** — neither the RDD2022 dataset nor any YOLO/CNN road-damage detector exists. `ML/app.py` line 1628 (`/predict/media-verification`) implements keyword/file-size/PIL forensic authenticity heuristics, not road-damage classification.
- **Standalone unimodal modules that DO exist:**
  1. **Text NLP Classifier (`ML/services/complaint_classifier.py`):** TF-IDF (word + char_wb) + `LogisticRegression(C=1.0)` trained on `CivicDex (384)` + `NYC 311 (366)` (`n=74` test: `Acc=0.9595`, `Macro F1=0.9582`).
  2. **Speech ASR (`ML/services/speech_service.py`):** Pretrained `faster-whisper-small` evaluated separately on `IISc-MILE SLR127` Tamil (`n=50`: `WER=0.7331`, `CER=0.2321`) and `AI4Bharat Svarah` Indian English (`n=50`: `WER=0.0908`, `CER=0.0391`).
  3. **Tabular Project ML (`ML/app.py`):** XGBoost conflict and priority models on synthetic project tables.

## 2. Multimodal Pairing Feasibility Check
| Dataset | Modality | Shared Incident / Sample ID with Any Other Dataset? | Valid Target Label for Fusion? |
| --- | --- | --- | --- |
| `NYC 311` (`nyc_311_sample.csv`) | Text (English) | **NO** | `complaint_type` only (no urgency) |
| `CivicDex` (`train.csv`) | Text (Tamil/Tanglish/EN/mixed) | **NO** | `category`, `intent`, `urgency` |
| `IISc-MILE SLR127` (`tamil_asr/`) | Audio (Tamil) + transcript | **NO** | Transcript only (no civic category/urgency) |
| `AI4Bharat Svarah` (`indian_english_asr/`) | Audio (Indian EN) + transcript | **NO** | Transcript only (no civic category/urgency) |
| `RDD2022` | Image | **MISSING FROM DISK** | N/A |
| `project_priority_...xlsx` | Tabular (project) | **NO** | Project `priority` (synthetic) |

- **Verdict:** **NO genuinely paired multimodal dataset exists in the repository.** There are zero shared incident IDs linking text, speech audio, and road-damage images.
- **Integrity rule:** Arbitrarily pairing unrelated NYC 311 text rows, IISc-MILE speech clips, and RDD2022 images would produce invalid, scientifically indefensible fusion results and **must NOT be done**.

## 3. Defensible Alternatives
1. **Text + Speech (Valid Real Pipeline):** Already possible cleanly via **cascaded ASR -> NLP** (`faster-whisper-small` transcript + `complaint_classifier.py`) evaluated end-to-end on real spoken civic recordings once collected (or TTS-free human-recorded Tamil/English complaint audio).
2. **True Multimodal Fusion (Image + Text + Tabular):** Requires collecting a **genuinely paired municipal dataset** (e.g., UrbanPulse's own MySQL `complaints` submissions with citizen text + voice audio + site photo sharing `complaint.id` + officer-validated `category` and `urgency`), OR framing the paper honestly around **modular late/decision-level fusion with real-world missing-modality handling** rather than fake cross-dataset pairing.
