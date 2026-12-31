# UrbanPulse — Gated Transformer Fusion: Final Experimental Report

**Date:** 2026-12-27  
**Experiment Directory:** `d:\Desktop\smart_city_ai\research\experiments\gated_transformer\`  
**Integrity Note:** Every metric in this report was measured directly on a held-out, zero-leakage test split (`n = 358`) from `Reubencf/streetview-global` shard 0. Production models (`smart_city_models/`, `ML/models/`) and previously completed experiment outputs were left untouched.

---

## 1. Dataset Provenance & Sample Counts

- **Primary candidate checked:** RoadBench (`arXiv:2507.17353`, RoadBench-100K) — **not publicly downloadable** without request-based author access. (Hugging Face search returned only `tsinghua-fib-lab/RoadBench`, a different spatial-reasoning paper `arXiv:2511.18011`.)
- **Selected open dataset:** **`Reubencf/streetview-global`** (shard 0: `data/train-00000-of-00003.parquet`, **`340.28 MB`**, license **`cc-by-sa-4.0`**).
- **Full audit:** [dataset_audit.md](file:///d:/Desktop/smart_city_ai/research/experiments/gated_transformer/dataset_audit.md) | **Manifest:** [dataset_manifest.csv](file:///d:/Desktop/smart_city_ai/research/experiments/gated_transformer/dataset_manifest.csv) | **Split stats:** [split_summary.json](file:///d:/Desktop/smart_city_ai/research/experiments/gated_transformer/split_summary.json)

> [!WARNING]
> **Critical Provenance Disclosure:** While images are **real Mapillary street-view photographs**, the `scene_description` texts and structured tags (including the supervised target `setting`) were **VLM-generated with `google/gemma-4-31B-it`**. They are **NOT** independent human-authored citizen complaints. This benchmark evaluates multimodal fusion architecture behavior under genuinely paired image–text data, not real-world complaint triage.

| Split | Samples | Unique `sequence` Groups | `highway` | `rural` | `suburban` | `urban` |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **Train** (70%) | 1,682 | 1,259 | 120 | 127 | 605 | 830 |
| **Val** (15%) | 360 | 284 | 26 | 27 | 124 | 183 |
| **Test** (15%) | 358 | 283 | 27 | 25 | 128 | 178 |
| **Total** | **2,400** | **1,826** | **173** | **179** | **857** | **1,191** |

- **Raw shard rows:** `3,403` | **Duplicates (SHA-256):** `0` | **Invalid images / missing text / nulls:** `0` | **Excluded rare tail classes:** `forest (29), mountain (25), coastal (23), desert (6), unknown (1)` | **Cross-split `sequence` leakage:** **Verified `0`**.

---

## 2. Exact Model Architectures

Implemented in pure NumPy with exact analytical backpropagation (finite-difference gradient verified) in [fusion_models.py](file:///d:/Desktop/smart_city_ai/research/experiments/gated_transformer/fusion_models.py) (avoiding Windows Application Control DLL blocks on native deep-learning runtimes).  
Architecture diagram: [fusion_architecture.png](file:///d:/Desktop/smart_city_ai/research/experiments/gated_transformer/fusion_architecture.png)

- **Text inputs:** `scene_description` split into `8` contiguous chunks → train-fit `TF-IDF (4,000, 1–2 grams)` + `TruncatedSVD(64)` → standardized `(B, 8, 64)`.
- **Image inputs:** Mapillary RGB JPEG resized `64×64` → `4×4` non-overlapping `16×16×3` patches → standardized `(B, 16, 768)`.
- **F1 — Text-only Transformer (`72,132` params):** `[CLS] + 8` tokens → `2`-layer Pre-Norm Transformer (`d=64, h=4, d_ff=128`) → Linear(4).
- **F2 — Image-only ViT (`117,700` params):** `[CLS] + 16` patches → `2`-layer Pre-Norm Transformer (`d=64, h=4, d_ff=128`) → Linear(4).
- **F3 — Early Fusion (`122,500` params):** Projected text + modality emb + projected image + modality emb concatenated (`[CLS] + 8 + 16 = 25` tokens) → `2`-layer Transformer → Linear(4).
- **F4 — Late Fusion (`189,833` params):** Independent Text Transformer and Image ViT logits combined via a learnable scalar gate `α = σ(logit)`.
- **F5 — Proposed Gated Transformer Fusion (`214,980` params):**
  1. `1`-layer Text Transformer + `1`-layer Image ViT → `h_t, h_v ∈ ℝ⁶⁴`
  2. Linear alignment projections `p_t, p_v`
  3. Learnable modality gates conditioned on both embeddings **and explicit missing-modality flags** `[m_t, m_v]`: `g_t = σ(W_t [h_t; h_v; m_t; m_v])`, `g_v = σ(W_v [h_t; h_v; m_t; m_v])`
  4. Element-wise gating `z_t = g_t ⊙ h_t`, `z_v = g_v ⊙ h_v`
  5. `2`-layer Fusion Transformer over `[[CLS], z_t + e_t, z_v + e_v]` → Linear(4).

---

## 3. Training Configuration

Saved verbatim in [training_config.json](file:///d:/Desktop/smart_city_ai/research/experiments/gated_transformer/training_config.json):
- **Optimizer:** AdamW (`lr=2.5e-3`, cosine decay to `0.1×`, `weight_decay=1e-2`, `grad_clip=1.0`)
- **Loss:** Balanced class-weighted cross-entropy (weights computed on **train split only**)
- **Batch size:** `32` | **Max epochs:** `18` | **Early stopping:** patience `5` on **validation Macro-F1**
- **Seeds:** **`[42, 123, 2026]`** (identical splits across all models)
- **Missing-modality handling:** Explicit binary indicator flags `[m_text, m_image]` + **train-split mean-token imputation** (no silent zero-vector masking).
- **Environment:** Python `3.11`, NumPy `2.4.6`, pandas `3.1.2`, scikit-learn `1.9.0`, Pillow `12.x`, Windows CPU.

---

## 4. Model Comparison Results (3 Seeds: Mean ± Std)

Full table CSV: [fusion_comparison.csv](file:///d:/Desktop/smart_city_ai/research/experiments/gated_transformer/fusion_comparison.csv) | Per-class CSV: [per_class_results.csv](file:///d:/Desktop/smart_city_ai/research/experiments/gated_transformer/per_class_results.csv)

| Model | Params | Accuracy (mean ± std) | Macro-Precision | Macro-Recall | **Macro-F1 (mean ± std)** | Weighted-F1 | Train (s) | Latency (ms/sample) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **F1: Text-only** | 72,132 | 0.7775 ± 0.0303 | 0.7318 ± 0.0526 | 0.7724 ± 0.0079 | **0.7408 ± 0.0394** | 0.7823 ± 0.0258 | 9.07 | 0.1051 |
| **F2: Image-only ViT** | 117,700 | 0.4665 ± 0.0376 | 0.3844 ± 0.0118 | 0.3739 ± 0.0427 | **0.3404 ± 0.0459** | 0.4643 ± 0.0480 | 30.55 | 0.2572 |
| **F3: Early Fusion** | 122,500 | 0.8054 ± 0.0125 | 0.8116 ± 0.0154 | 0.7962 ± 0.0240 | **0.7965 ± 0.0266** | 0.8057 ± 0.0132 | 43.72 | 0.3973 |
| **F4: Late Fusion** | 189,833 | **0.8222 ± 0.0184** | **0.8181 ± 0.0150** | 0.7784 ± 0.0395 | **0.7945 ± 0.0253** | **0.8219 ± 0.0200** | 43.50 | 0.4443 |
| **F5: Gated Transformer** | 214,980 | 0.8036 ± **0.0013** | 0.7592 ± 0.0089 | **0.8043 ± 0.0290** | **0.7771 ± 0.0063** | 0.8053 ± **0.0023** | 27.57 | 0.3538 |

**Key honest finding:**
- **Every multimodal fusion model (F3, F4, F5) substantially outperforms both unimodal baselines** (`+0.0363` to `+0.0557` Macro-F1 over `text_only`, and `+0.4367` to `+0.4561` over `image_only`).
- **F3 (Early Fusion)** achieves the highest mean Macro-F1 (`0.7965`), and **F4 (Late Fusion)** achieves the highest Accuracy (`0.8222`) and Weighted-F1 (`0.8219`).
- **F5 (Gated Transformer)** achieves the **lowest variance across seeds** (`Macro-F1 std = 0.0063` vs `0.0253–0.0459`, **4×–7× more stable**), the **highest Macro-Recall (`0.8043`)**, and trains **37% faster** than F3/F4 (`27.6s` vs `43.5–43.7s`). We **do not** claim F5 beats F3/F4 on mean Macro-F1 at this small training scale (`n=1,682`).

---

## 5. Ablation Studies (`seed = 42`)

Full JSON: [ablation_results.json](file:///d:/Desktop/smart_city_ai/research/experiments/gated_transformer/ablation_results.json)

| Variant | Params | Accuracy | Macro-Precision | Macro-Recall | **Macro-F1** | Weighted-F1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Text-only alone (F1) | 72,132 | 0.7989 | 0.7822 | 0.7786 | **0.7793** | 0.8001 |
| Image-only alone (F2) | 117,700 | 0.5196 | 0.4004 | 0.4140 | **0.3856** | 0.5193 |
| Both modalities — **no gates** (Ungated Fusion Transformer) | 198,212 | 0.7849 | 0.7813 | 0.7670 | **0.7661** | 0.7861 |
| Both modalities — **gates + Pooling MLP** (no fusion Transformer) | 147,972 | 0.7765 | 0.7567 | 0.7353 | **0.7378** | 0.7784 |
| **Full Gated Transformer (F5)** | 214,980 | **0.8017** | 0.7675 | 0.7694 | **0.7682** | **0.8023** |

Adding the **Fusion Transformer** on top of gated representations yields **`+0.0304` Macro-F1** (`0.7378 → 0.7682`), and adding **learned modality gates** yields **`+0.0021` Macro-F1** and **`+0.0168` Accuracy** (`0.7849 → 0.8017`) over the ungated Fusion Transformer.

---

## 6. Missing & Noisy Modality Robustness (F5, `seed = 42`)

Full JSON: [missing_modality_results.json](file:///d:/Desktop/smart_city_ai/research/experiments/gated_transformer/missing_modality_results.json)

| Condition | Accuracy | Macro-F1 | Weighted-F1 | Gate `g_t` | Gate `g_v` |
| --- | ---: | ---: | ---: | ---: | ---: |
| `clean_both` | 0.8017 | **0.7682** | 0.8023 | 0.5770 | 0.5449 |
| `missing_image_mean_impute` (`m_v=0`) | 0.8017 | **0.7682** | 0.8023 | 0.5838 | 0.5270 |
| `degraded_image_gauss_noise` | 0.8017 | **0.7682** | 0.8023 | 0.5773 | 0.5449 |
| `noisy_text_40pct_drop` | 0.6704 | **0.6188** | 0.6719 | 0.5775 | 0.5459 |
| `missing_text_mean_impute` (`m_t=0`) | 0.3575 | **0.1317** | 0.1883 | 0.5945 | 0.5564 |

**Diagnostic insight:** Because `scene_description` is much stronger than raw `64×64` image patches (from scratch) and training did **not** apply modality dropout, F5 relies overwhelmingly on the text branch: missing or noisy images cause **zero** degradation (`0.7682`), whereas removing text causes collapse to predicting `suburban` (`0.1317`). Adding **modality dropout during training** and **pretrained vision backbones** are the top two improvements needed for true cross-modal resilience.

---

## 7. Confusion Matrices & Training Curves (`seed = 42`)

Saved PNG heatmaps & curves:
- Confusion matrices: [text_only](file:///d:/Desktop/smart_city_ai/research/experiments/gated_transformer/confusion_matrices/text_only_seed42.png) | [image_only](file:///d:/Desktop/smart_city_ai/research/experiments/gated_transformer/confusion_matrices/image_only_seed42.png) | [early_fusion](file:///d:/Desktop/smart_city_ai/research/experiments/gated_transformer/confusion_matrices/early_fusion_seed42.png) | [late_fusion](file:///d:/Desktop/smart_city_ai/research/experiments/gated_transformer/confusion_matrices/late_fusion_seed42.png) | [gated_transformer](file:///d:/Desktop/smart_city_ai/research/experiments/gated_transformer/confusion_matrices/gated_transformer_seed42.png)
- Training curves: [text_only](file:///d:/Desktop/smart_city_ai/research/experiments/gated_transformer/training_curves/text_only_seed42.png) | [image_only](file:///d:/Desktop/smart_city_ai/research/experiments/gated_transformer/training_curves/image_only_seed42.png) | [early_fusion](file:///d:/Desktop/smart_city_ai/research/experiments/gated_transformer/training_curves/early_fusion_seed42.png) | [late_fusion](file:///d:/Desktop/smart_city_ai/research/experiments/gated_transformer/training_curves/late_fusion_seed42.png) | [gated_transformer](file:///d:/Desktop/smart_city_ai/research/experiments/gated_transformer/training_curves/gated_transformer_seed42.png)
- Checkpoints: `checkpoints/*_seed42.npz` | Test predictions: `predictions/*_seed42_test_preds.csv`

**F5 (`gated_transformer`, `seed=42`) Test Confusion Matrix** (`[highway, rural, suburban, urban]`):
```
[[ 22,   2,   1,   2],   # highway (F1=0.8148, n=27)
 [  1,  16,   6,   2],   # rural   (F1=0.6400, n=25)
 [  1,   5, 102,  20],   # suburban(F1=0.7757, n=128)
 [  3,   2,  26, 147]]   # urban   (F1=0.8424, n=178)
```

---

## 8. Limitations

1. **VLM-generated text & labels:** `scene_description` and `setting` come from `google/gemma-4-31B-it` rather than human-authored citizen complaints.
2. **Modality imbalance without pretrained encoders:** Training a `64×64` patch ViT from scratch yields weak visual signal (`Macro-F1 = 0.3404`), causing the fusion model to lean heavily on text unless modality dropout and pretrained vision/text encoders (e.g., DINOv2 / CLIP / BERT on GPU) are used.
3. **Single shard subset:** `2,400` of `3,403` shard-0 samples across the 4 major classes (`highway`, `rural`, `suburban`, `urban`) were evaluated.

---

## 9. Reproducibility Instructions

```powershell
$env:PYTHONPATH='d:\Desktop\smart_city_ai\ML\.venv\Lib\site-packages'
C:\Users\HP\AppData\Local\Programs\Python\Python311\python.exe -u d:\Desktop\smart_city_ai\research\experiments\gated_transformer\run_gated_transformer_experiments.py
```

---

## 10. Manuscript-Ready Results Table

| Model | Dataset | Macro-F1 (mean ± std, 3 seeds) | Accuracy | Weighted-F1 | Params |
| --- | --- | ---: | ---: | ---: | ---: |
| F1: Text-only Transformer | StreetView Global (shard 0, `n=2,400`) | 0.7408 ± 0.0394 | 0.7775 ± 0.0303 | 0.7823 ± 0.0258 | 72,132 |
| F2: Image-only ViT | StreetView Global (shard 0, `n=2,400`) | 0.3404 ± 0.0459 | 0.4665 ± 0.0376 | 0.4643 ± 0.0480 | 117,700 |
| F3: Early Fusion | StreetView Global (shard 0, `n=2,400`) | **0.7965 ± 0.0266** | 0.8054 ± 0.0125 | 0.8057 ± 0.0132 | 122,500 |
| F4: Late Fusion | StreetView Global (shard 0, `n=2,400`) | 0.7945 ± 0.0253 | **0.8222 ± 0.0184** | **0.8219 ± 0.0200** | 189,833 |
| F5: Gated Transformer | StreetView Global (shard 0, `n=2,400`) | 0.7771 ± **0.0063** | 0.8036 ± **0.0013** | 0.8053 ± **0.0023** | 214,980 |
