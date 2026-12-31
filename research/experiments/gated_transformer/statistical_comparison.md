# Statistical Comparison — F1–F5 Urban-Scene Classification

**Test set:** `n = 358` held-out paired samples (zero Mapillary `sequence` overlap with train/val).  
**Seeds:** `[42, 123, 2026]`.  
**Important note:** With only `n = 3` random seeds, seed-level hypothesis tests have very low power; we therefore report **both** multi-seed dispersion (`ddof=0` and sample `ddof=1`) **and** paired bootstrap 95% CIs + exact McNemar's test on the `seed = 42` test predictions (`n = 358`).

---

## 1. Multi-Seed Summary (3 Seeds)

| Model | Macro-F1 Mean | Std (`ddof=0`) | Sample Std (`ddof=1`) | Accuracy Mean | Std (`ddof=0`) | Sample Std (`ddof=1`) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| F1: `text_only` | 0.7408 | 0.0394 | 0.0482 | 0.7775 | 0.0303 | 0.0371 |
| F2: `image_only` | 0.3404 | 0.0459 | 0.0562 | 0.4665 | 0.0376 | 0.0460 |
| F3: `early_fusion` | **0.7965** | 0.0266 | 0.0326 | 0.8054 | 0.0125 | 0.0154 |
| F4: `late_fusion` | 0.7945 | 0.0253 | 0.0309 | **0.8222** | 0.0184 | 0.0226 |
| F5: `gated_transformer` | 0.7771 | **0.0063** | **0.0077** | 0.8036 | **0.0013** | **0.0016** |

### Paired 3-Seed Mean Differences
- `F3 (early_fusion) − F4 (late_fusion)`: **`+0.0020`** Macro-F1 (`-0.0168` Accuracy)
- `F3 (early_fusion) − F5 (gated_transformer)`: **`+0.0194`** Macro-F1 (`+0.0018` Accuracy)
- `F4 (late_fusion) − F5 (gated_transformer)`: **`+0.0174`** Macro-F1 (`+0.0186` Accuracy)
- `F5 (gated_transformer) − F1 (text_only)`: **`+0.0363`** Macro-F1 (`+0.0261` Accuracy)

---

## 2. Bootstrap 95% Confidence Intervals (`seed = 42`, `2,000` Resamples, `n = 358`)

| Model | Seed-42 Macro-F1 | 95% Bootstrap CI | Seed-42 Accuracy |
| --- | ---: | ---: | ---: |
| F1: `text_only` | 0.7793 | `[0.7129, 0.8310]` | 0.7989 |
| F2: `image_only` | 0.3856 | `[0.3294, 0.4400]` | 0.5196 |
| F3: `early_fusion` | 0.8212 | `[0.7689, 0.8643]` | 0.8156 |
| F4: `late_fusion` | 0.7588 | `[0.6900, 0.8140]` | 0.7961 |
| F5: `gated_transformer` | 0.7682 | `[0.7032, 0.8238]` | 0.8017 |

---

## 3. Paired Comparisons (`seed = 42`, Bootstrap ΔMacro-F1 & Exact McNemar's Test on Accuracy)

| Pair (`A − B`) | ΔMacro-F1 (seed 42) | 95% Paired Bootstrap CI | McNemar `n10` | McNemar `n01` | Exact McNemar `p` | Statistically Significant? |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| `early_fusion − late_fusion` | +0.0624 | `[+0.0099, +0.1183]` | 29 | 22 | `0.4011` | **No** (accuracy `p=0.40`; reverses/ties over 3 seeds) |
| `early_fusion − gated_transformer` | +0.0530 | `[+0.0040, +0.1059]` | 30 | 25 | `0.5901` | **No** (accuracy `p=0.59`; shrinks to `+0.0194` over 3 seeds) |
| `late_fusion − gated_transformer` | -0.0094 | `[-0.0602, +0.0398]` | 21 | 23 | `0.8804` | **No** |
| `gated_transformer − text_only` | -0.0111 | `[-0.0556, +0.0337]` | 23 | 22 | `1.0000` | **No** (3-seed mean is `+0.0363` in favor of F5) |
| `early_fusion − text_only` | +0.0419 | `[-0.0061, +0.0954]` | 28 | 22 | `0.4799` | **No** |

**Interpretation rule for the manuscript:** Do **not** claim statistically significant superiority among F3, F4, and F5. Instead, report that all three multimodal fusion models outperform both unimodal baselines in 3-seed mean Macro-F1, with **F5 showing the lowest run-to-run variance** (`sample std = 0.0077` vs `0.0309–0.0562`).
