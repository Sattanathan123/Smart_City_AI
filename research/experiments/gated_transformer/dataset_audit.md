# Dataset Audit — Gated Transformer Fusion Experiment (UrbanPulse)

**Audit Date:** 2026-12-27  
**Experiment Folder:** `d:\Desktop\smart_city_ai\research\experiments\gated_transformer\`

---

## 1. Primary Candidate: RoadBench (`arXiv:2507.17353`)

- **Paper Title:** *RoadBench: A Vision-Language Foundation Model and Benchmark for Road Damage Understanding* (Xi Xiao et al.; proposes RoadCLIP and RoadBench-100K).
- **Accessibility Status:** **NOT PUBLICLY DOWNLOADABLE** via automated/open repository access.
  - Checked Hugging Face Hub (`HfApi().list_datasets(search="RoadBench")`): returned only `tsinghua-fib-lab/RoadBench`, which is a **different** paper (`arXiv:2511.18011`, ECCV spatial-reasoning MLLM benchmark for urban road markings — not road-damage RoadBench-100K).
  - RoadBench-100K relies on request-based access / author contact and builds partly on **RDD2022** (`sekilab/RoadDamageDetector`), which contains images + bounding boxes only (no paired text descriptions).
- **Decision:** Excluded from automated download to avoid misattributing the unrelated Tsinghua dataset or fabricating request-gated files.

---

## 2. Secondary Candidate: StreetView Global (`Reubencf/streetview-global`)

- **Source URL:** https://huggingface.co/datasets/Reubencf/streetview-global
- **License:** `cc-by-sa-4.0` (Creative Commons Attribution-ShareAlike 4.0 International)
- **Accessibility Status:** **OPEN & DOWNLOADABLE** (3 Parquet shards, ~1.01 GB total):
  - `data/train-00000-of-00003.parquet` — `340.28 MB` *(selected reproducible shard; download in progress)*
  - `data/train-00001-of-00003.parquet` — `340.11 MB`
  - `data/train-00002-of-00003.parquet` — `325.32 MB`
- **Total Published Examples:** `10,209` across `140` distinct regions.
- **Image Source:** Real street-level photographs from **Mapillary** public image API (stored inline as JPEG bytes).
- **Text & Labels Provenance (CRITICAL DISCLOSURE):**
  - `scene_description` (natural-language text), structured tags (`setting`, `weather`, `time_of_day`, `road_type`, `infrastructure`), and 5 `vqa` pairs per image were **VLM-generated using `google/gemma-4-31B-it` via Together AI**.
  - **These descriptions are NOT independent human-authored citizen complaints.** We explicitly report this limitation and treat the dataset strictly as a **paired street-view scene-understanding benchmark** for evaluating Gated Transformer Fusion vs unimodal/early/late baselines.
- **Schema (18 columns):**
  `image`, `id`, `latitude`, `longitude`, `compass_angle`, `captured_at`, `is_pano`, `width`, `height`, `region`, `sequence`, `scene_description`, `setting`, `weather`, `time_of_day`, `road_type`, `infrastructure`, `vqa`.
- **Supervised Target Selected:** `setting` — top 4 well-supported classes (`highway`, `rural`, `suburban`, `urban`; each ≥240 rows in shard 0). Minor tail classes (`forest=29, mountain=25, coastal=23, desert=6, unknown=1`) were excluded to avoid single-digit test-split Macro-F1 noise.
- **Leakage Prevention:** Group-aware split by Mapillary `sequence` identifier — **verified zero sequence overlap** across train/val/test.
- **Shard-0 Empirical Quality Metrics (Verified from `split_summary.json`):**
  - File size: **`340.28 MB`** (`data/train-00000-of-00003.parquet`)
  - Raw rows: **`3,403`** | Columns: **`18`**
  - Null values across all 17 non-image columns: **`0`**
  - Duplicate images (SHA-256) removed: **`0`** | Invalid images: **`0`** | Missing text/target: **`0`**
  - Clean paired subset used (deterministic cap, `seed=42`): **`2,400`** samples across **`1,826`** unique Mapillary `sequence` groups
  - Split counts: **Train = `1,682`** (`1,259` groups: `highway=120, rural=127, suburban=605, urban=830`) | **Val = `360`** (`284` groups: `highway=26, rural=27, suburban=124, urban=183`) | **Test = `358`** (`283` groups: `highway=27, rural=25, suburban=128, urban=178`)
