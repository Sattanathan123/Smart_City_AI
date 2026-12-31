# Final Research-Integrity & Reproducibility Audit — Gated Transformer Fusion

**Audit Date:** 2026-12-27  
**Audited Directory:** `d:\Desktop\smart_city_ai\research\experiments\gated_transformer\`  
**Scope:** Read-only verification of F1–F5 outputs, splits, missing/noisy modality inference, statistical claims, and provenance. Zero production code or saved model checkpoints were modified.

---

## Executive Audit Status

| Section | Status | Key Finding |
| --- | --- | --- |
| **1. Experimental Consistency** | **PASS** | `fusion_comparison.csv` matches all 5 `*_results.json` seed runs exactly (`early_fusion` 3-seed mean = `(0.8212 + 0.8087 + 0.7595)/3 = 0.7965`). Std in CSV uses `ddof=0`; sample std (`ddof=1`) is also reported in `statistical_comparison.md`. Zero sequence leakage across splits. |
| **2. Missing & Noisy Modalities** | **PASS (with methodological caveat)** | Inference masks, imputation, and image corruption **are genuinely active** (`max |ΔLogit| = 0.7247` missing image, `0.3267` degraded image, `13.1841` missing text). Zero argmax flips occur for image perturbations because the clean margin (`4.4089`) is `63×–557×` larger than the image-induced logit shift. Caveat: training lacked modality dropout, so `m_v: 1→0` alone produces only `max |ΔLogit| = 0.0304`, and `mean=0` after z-score standardization is equivalent to zero imputation in standardized space. |
| **3. Statistical Analysis** | **PASS** | Paired McNemar's tests (`seed=42, n=358`) show **no statistically significant accuracy difference** among F1, F3, F4, and F5 (`p = 0.4011` to `1.0000`). Do **not** claim superiority from single-seed results. |
| **4. Dataset & Provenance** | **PASS** | Verified `Reubencf/streetview-global` shard 0 (`cc-by-sa-4.0`, `3,403` raw rows → `2,400` paired samples, `1,826` unique Mapillary `sequence` groups, `0` duplicates, `0` cross-split overlap). Clearly disclosed as **VLM-generated (`google/gemma-4-31B-it`) descriptions and labels**, NOT human citizen complaints. |
| **5. Research Claims Scope** | **PASS (guarded by checklist)** | See `manuscript_claims_checklist.md`. Task is strictly **4-class multimodal urban-scene classification**, NOT road damage detection, citizen complaint triage, urgency prediction, or speech recognition. |

---

## 1. Experimental Consistency Verification

### 1.1 Resolution of F3 (`early_fusion`) Seed-42 vs 3-Seed Mean
There is **no discrepancy or bug**:
- **Seed 42:** `0.8212`
- **Seed 123:** `0.8087`
- **Seed 2026:** `0.7595`
- **Arithmetic mean:** `(0.8212 + 0.8087 + 0.7595) / 3 = 0.796467` → **`0.7965`** (exact match with `fusion_comparison.csv`).

### 1.2 Full Verification Against Individual `*_results.json` Files
| Model | Seed-42 F1 | Seed-123 F1 | Seed-2026 F1 | Mean (CSV) | Std `ddof=0` (CSV) | Sample Std `ddof=1` |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `text_only` | 0.7793 | 0.6867 | 0.7563 | **0.7408** | 0.0394 | 0.0482 |
| `image_only` | 0.3856 | 0.2775 | 0.3580 | **0.3404** | 0.0459 | 0.0562 |
| `early_fusion` | 0.8212 | 0.8087 | 0.7595 | **0.7965** | 0.0266 | 0.0326 |
| `late_fusion` | 0.7588 | 0.8116 | 0.8131 | **0.7945** | 0.0253 | 0.0309 |
| `gated_transformer` | 0.7682 | 0.7817 | 0.7814 | **0.7771** | 0.0063 | 0.0077 |

*Because `fusion_comparison.csv` matches every single JSON mean and `ddof=0` std to 4 decimal places, no `corrected_fusion_comparison.csv` overwrite is required.*

### 1.3 Split & Anti-Leakage Verification (`dataset_manifest.csv`)
- `train ∩ val` sequence groups: **`0`**
- `train ∩ test` sequence groups: **`0`**
- `val ∩ test` sequence groups: **`0`**
- Duplicate `id`: **`0`** | Duplicate `image_sha256`: **`0`**
- All 5 seed-42 prediction CSVs share exact identical `y_true` (`n = 358`).
- TF-IDF, `TruncatedSVD`, standardization stats, and balanced class weights were fit **on `train` only**; early stopping selected checkpoints on **`val` Macro-F1 only**; `test` was touched once at final evaluation.

---

## 2. Missing & Noisy Modality Audit (Logit-Level Verification)

Directly reloaded saved checkpoint `checkpoints/gated_transformer_seed42.npz` and compared raw logits across all `n = 358` test samples against `clean_both`:

| Comparison | `max |ΔLogit|` | `mean |ΔLogit|` | Argmax Flips (of 358) | Gate `g_t` | Gate `g_v` |
| --- | ---: | ---: | ---: | ---: | ---: |
| `clean_both` (baseline) | 0.0000 | 0.0000 | 0 | 0.5877 | 0.5449 |
| `missing_image_mean_impute` (`m_v=0`) | **0.7247** | **0.0701** | **0** | 0.5910 | **0.5283** |
| `degraded_image_gauss_noise` (`m_v=1`) | **0.3267** | **0.0079** | **0** | 0.5875 | 0.5447 |
| `clean (m_v=1)` vs `clean (m_v=0 only)` | **0.0304** | — | **0** | — | — |
| `missing_text_mean_impute` (`m_t=0`) | **13.1841** | **2.2544** | **223** | 0.5968 | 0.5580 |

**Root-cause explanation for identical `0.8017` accuracy:**
1. The image mask, mean imputation, and Gaussian noise **did execute properly** and measurably perturbed logits and gates (`g_v: 0.5449 → 0.5283`).
2. However, the model's **mean predicted class margin is `4.4089`**, which is **`63×`** larger than `mean |ΔLogit|` under `missing_image` (`0.0701`) and **`557×`** larger than under `degraded_image` (`0.0079`) — so **zero argmax flips** occurred.
3. **Methodological caveats to report transparently in the paper:**
   - No modality dropout was used during training (`m_t = m_v = 1` for every training batch), limiting how strongly the gate reacts to `m_v = 0` alone (`max |ΔLogit| = 0.0304`).
   - Because features were z-score standardized on the training split, train-mean imputation evaluates numerically to `~0.0` (`tx_imp max_abs = 5.8e-6`, `ix_imp max_abs = 2.3e-5`).
   - `LayerNorm` inside `img_enc` re-normalizes even near-constant imputed patch projections (`output std = 0.9972` vs `0.9974` clean).

*Because the inference code faithfully executed the documented evaluation protocol without bugs, `missing_modality_results.json` does not need to be overwritten.*

---

## 3. Dataset & Provenance Verification

- **Source:** `Reubencf/streetview-global` (`data/train-00000-of-00003.parquet`, `340.28 MB`)
- **License:** `cc-by-sa-4.0`
- **Row count:** `3,403` raw shard rows → `2,400` clean paired samples across `1,826` unique Mapillary `sequence` groups (4 major classes: `highway=173, rural=179, suburban=857, urban=1,191`; rare tail classes `forest, mountain, coastal, desert, unknown` excluded).
- **Split distribution (verified):**
  - **Train:** `highway=120, rural=127, suburban=605, urban=830` (total `1,682`)
  - **Val:** `highway=26, rural=27, suburban=124, urban=183` (total `360`)
  - **Test:** `highway=27, rural=25, suburban=128, urban=178` (total `358`)
- **Label & text provenance:** Photographs are **real Mapillary street-view images**. Both `scene_description` texts and `setting` labels are **original dataset fields generated by `google/gemma-4-31B-it`** (VLM-generated, **not** independent human annotations or citizen complaints).
