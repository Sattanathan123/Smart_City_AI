# UrbanPulse Phase 2C — Public Datasets, Provenance & Baseline Metrics

## 1. Official Public Datasets & Model Weights Used

| Source | Type / Content | Official URL | License | Version | Local Status | Size & Record Count |
| --- | --- | --- | --- | --- | --- | --- |
| **CivicDex** (`JadeSamLee/civicdex`) | Tamil, Tanglish, English & Tamil-English code-mixed civic requests (`synthetic_realistic`, `synthetic`, `real` clearly distinguished) | https://huggingface.co/datasets/JadeSamLee/civicdex | See Hugging Face dataset card (`JadeSamLee/civicdex`) | `0.0.0` (HF `datasets` 5.2.0) | Downloaded (`ML/datasets/raw/civicdex/train.csv`) | `408,311` bytes; `1,260` raw rows (`384` clean unique rows mapped to UrbanPulse categories) |
| **NYC 311 Service Requests** (filtered sample) | Real public civic-service English complaint type & descriptor records | https://data.cityofnewyork.us/Social-Services/311-Service-Requests-from-2020-to-Present/erm2-nwe9 | NYC Open Data Terms of Use (Public) | `erm2-nwe9-socrata-sample` | Downloaded (`ML/datasets/raw/nyc_311/nyc_311_sample.csv`) | `2,809,183` bytes; `20,000` sampled rows (`366` unique mapped text records retained) |
| **IISc-MILE Tamil ASR Corpus** (`SLR127` / `deepdml/iisc-mile-tamil-asr` shard 0) | Real Tamil read speech (`16 kHz` mono PCM WAV + UTF-8 transcripts) from official `test` split | https://openslr.trmal.net/127/ | CC BY 2.0 | `test-00000-of-00005.parquet` (`test` subset) | Downloaded & unpacked (`ML/datasets/raw/tamil_asr/test/`) | `447,072,600` bytes (`250` `.wav` clips + `250` `.txt` transcripts extracted) |
| **AI4Bharat Svarah Indian English** (`Bhargav0044/svarah1` shard 0 mirror) | Real South Asian / Indian English speech + human reference transcripts | https://huggingface.co/datasets/ai4bharat/Svarah | Open Public Research (`arXiv:2408.11440`) | `svarah-00000-of-00003.parquet` (`test` subset) | Downloaded & unpacked (`ML/datasets/raw/indian_english_asr/test/`) | `407,918,870` bytes (`250` audio clips + `250` `.txt` transcripts extracted) |
| **Common Voice Tamil** | Public crowdsourced Tamil speech recordings | https://mozilladatacollective.com/datasets/cmu5x7cbc00dqo1071wdidlpf | Mozilla Common Voice / CC0 terms on Mozilla Data Collective | — | **Requires Manual Browser Consent / Download** (`ML/datasets/raw/common_voice_tamil/`) | Not available locally (`0` clips); replaced cleanly by IISc-MILE SLR127 for Tamil evaluation |
| **Common Voice South Asian English** | Public crowdsourced South Asian English speech recordings | https://mozilladatacollective.com/datasets?q=Common+Voice+Corpus | Mozilla Common Voice / CC0 terms on Mozilla Data Collective | — | **Requires Manual Browser Consent / Download** (`ML/datasets/raw/common_voice_south_asian_english/`) | Not available locally without authenticated browser session (`0` local audio clips) |
| **Pretrained Speech ASR** (`Systran/faster-whisper-small`) | Pretrained CTranslate2 Whisper `small` multilingual ASR weights (`en`, `ta`) | https://huggingface.co/Systran/faster-whisper-small | MIT | `small` (int8 CPU) | Verified offline (`ML/models/speech/faster-whisper-small/model.bin`) | `483,546,902` bytes (`model.bin`); loaded cleanly (`speechModelLoaded: true`); no training/fine-tuning performed |

> **Manual Common Voice Retrieval Steps:** Open each Mozilla Data Collective URL in an authenticated browser, accept dataset terms, download the archive (`.tar.gz`), extract `test.tsv` / `validated.tsv` + `clips/` into the respective `ML/datasets/raw/` folder, and run `ML/scripts/evaluate_speech_recognition.py` to compute Tamil WER and English WER separately.

---

## 2. Category Mapping & Excluded Records

All public datasets were mapped strictly to the **5 canonical UrbanPulse complaint categories** without inventing new database categories (`ML/datasets/metadata/category_mapping.json`):

1. `Road Damage`
2. `Water Leakage`
3. `Street Light Failure`
4. `Garbage Issue`
5. `Drainage Problem`

- **CivicDex Unmapped Excluded Categories (490 rows):** `certificates` (`142`), `electricity` (`128`), `public_health` (`98`), `transport` (`82`), `welfare` (`40`).
- **NYC 311 Excluded Types (among mapped query types):** `Damaged Tree` (`1,831`), `Root/Sewer/Sidewalk Condition` (`516`), `Highway Condition` (`111`).

---

## 3. Preprocessing & Leakage Prevention Summary

- **Tamil Unicode Preservation:** Normalized whitespace cleanly (`re.sub(r"\s+", " ", unicodedata.normalize("NFC", s))`) without stripping Tamil characters (`\u0B80–\u0BFF`) or translating Tamil into English.
- **Deduplication & Zero Split Leakage:** Removed `377` within-split normalized-text duplicates and excluded `2` validation + `7` training records whose `english_gloss` overlapped with the held-out test split in CivicDex (`ML/scripts/prepare_civicdex.py`). Verified `0` normalized-text overlaps across `complaint_train.csv`, `complaint_validation.csv`, and `complaint_test.csv`.
- **Provenance Separation:**
  - **Synthetic / Public CivicDex (`384` rows):** `288` `synthetic_realistic`, `59` `synthetic`, `37` `real`; languages: `286` Tamil, `50` Tanglish, `31` English, `17` Tamil-English code-mixed.
  - **Real Public NYC 311 (`366` rows):** `366` unique English descriptions (`real_public_311`), held to balanced split (`train=291`, `validation=37`, `test=38`).
  - **Combined Processed Corpus (`ML/datasets/processed/complaint_classification.csv`):** `750` total (`train=606`, `validation=70`, `test=74`).
  - **Actual Live UrbanPulse Citizen Complaints:** Kept completely separate in MySQL `complaints` table; public synthetic/NYC records are not conflated with production citizen data.

---

## 4. NLP Complaint Classifier Validation & Test Metrics (`ML/scripts/train_complaint_classifier.py`, `evaluate_complaint_classifier.py`)

Feature pipeline: Union of Word TF-IDF (`ngram_range=(1,2)`, `sublinear_tf=True`) and Character WB TF-IDF (`ngram_range=(3,5)`).

- **Validation Selection (`n=70`):**
  - Best Logistic Regression: `LogisticRegression(C=1.0)` -> `accuracy=0.9857`, `macro_precision=0.98`, `macro_recall=0.9913`, `macro_f1=0.985`
  - Best Calibrated Linear SVM (`CalibratedClassifierCV` sigmoid 5-fold): `CalibratedLinearSVM(C=0.5)` -> `accuracy=0.9857`, `macro_precision=0.98`, `macro_recall=0.9913`, `macro_f1=0.985`
  - Selected threshold (calibrated on validation sweep `0.45..0.85`): `0.45` (`coverage=0.9714`, `selective_accuracy=0.9853`)

- **Held-Out Test Evaluation (`n=74`):**
  - **Overall:** `accuracy=0.9595`, `macro_precision=0.9683`, `macro_recall=0.9512`, `macro_f1=0.9582`
  - **Selective Confidence Threshold (`0.45`):** accepted `67/74` (`coverage=0.9054`, `selective_accuracy=0.9851`), routed `7` uncertain samples to manual citizen selection
  - **By Language:**
    - `english` (`n=38`): `accuracy=0.9737`, `macro_f1=0.7939` (single test sample for rare NYC Drainage class drives macro-average down)
    - `tamil` (`n=30`): `accuracy=0.9333`, `macro_f1=0.9283`
    - `tanglish` (`n=6`): `accuracy=1.0`, `macro_f1=1.0`
- **By Provenance:**
    - `civicdex` (`n=36`): `accuracy=0.9444`, `macro_f1=0.9426`
    - `nyc_311` (`n=38`): `accuracy=0.9737`, `macro_f1=0.7939`

---

## 5. Offline Speech Recognition Evaluation (`ML/scripts/evaluate_speech_recognition.py`, `speech_evaluation_report.json`)

- **Tamil ASR (`faster-whisper-small`, `language="ta"`):**
  - Dataset: **IISc-MILE Tamil ASR Corpus (OpenSLR SLR127 Test Split)** via `deepdml/iisc-mile-tamil-asr` shard 0 (`CC BY 2.0`), `250` real `16 kHz` mono PCM WAV clips & UTF-8 `.txt` transcripts unpacked under `ML/datasets/raw/tamil_asr/test/`.
  - Measured on `50` held-out test samples (`failed_transcriptions=0`): **Tamil WER = `0.7331`**, **Tamil CER = `0.2321`** (zero-shot multilingual Whisper `small` captures most Tamil character sequences cleanly while frequently splitting/altering agglutinative compound suffixes and occasional out-of-script code tokens).
- **South Asian / Indian English ASR (`faster-whisper-small`, `language="en"`):**
  - Dataset: **AI4Bharat Svarah Indian English ASR Benchmark** via un-gated mirror `Bhargav0044/svarah1` shard 0 (`250` real audio clips & `.txt` transcripts unpacked under `ML/datasets/raw/indian_english_asr/test/`).
  - Measured on `50` samples (`failed_transcriptions=0`): **Indian English WER = `0.0908`**, **Indian English CER = `0.0391`** (kept completely separate from Tamil metrics).

> **Honest Scope Note:** Passing unit tests and achieving 95.95% on a cleaned 74-sample public test split demonstrates functional integration and multilingual feasibility—not standalone production readiness for live city deployment without collecting real Tamil/Tanglish citizen audio and grievance distributions from the target municipality.
