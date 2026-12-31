# YOLOv8s Training Log — RDD2022 (UrbanPulse Phase II)

**Date:** 2026-12-27  
**Status:** **`COMPLETED_LOCAL_CPU`**  
**Checkpoint:** `yolov8_runs/train_stratified/weights/best.pt` (**`21.44 MB`**, `11,137,148` parameters)  
**Pretrained Provenance:** Official COCO-pretrained `yolov8s.pt` fine-tuned **strictly on the RDD2022 `country_stratified` train split** (`180` images, `313` boxes).

---

## 1. Training Configuration & Environment
- **Device:** CPU (`8` threads, `13th Gen Intel Core i5-1335U`)
- **Versions:** Python `3.11.9`, `torch==2.16.0+cpu`, `torchvision==0.29.2+cpu`, `ultralytics==8.3.55`
- **Hyperparameters:** `epochs=10`, `batch=8`, `imgsz=416`, `optimizer=AdamW`, `lr0=0.001`, `patience=6`, `seed=42`, `deterministic=True`, `workers=0`
- **Total Training Time:** **`884.71 s`** (`14.7 min`)
- **Compat Patches Applied:** `torch.load(..., weights_only=False)` (PyTorch 2.6+ default compatibility) and `np.trapz = np.trapezoid` (NumPy 2.4 compatibility).

---

## 2. Real Per-Epoch Validation Curve (`results.csv`, `n = 60` Val Images, `97` Boxes)

| Epoch | Time (s) | Train Box | Train Cls | Train DFL | Val P | Val R | **Val mAP@0.5** | **Val mAP@0.5:0.95** | Val Cls |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 74.7 | 2.6739 | 4.7944 | 2.3313 | 0.0028 | 0.2502 | 0.0025 | 0.0008 | 12.7554 |
| 2 | 177.3 | 2.3502 | 3.5622 | 2.0709 | 0.0382 | 0.1496 | 0.0199 | 0.0068 | 5.6190 |
| 3 | 327.3 | 2.3785 | 3.3003 | 2.0617 | 0.1436 | 0.0910 | 0.0636 | 0.0210 | 3.5520 |
| 4 | 422.1 | 2.3159 | 3.1486 | 1.9749 | 0.2860 | 0.0607 | 0.0853 | 0.0455 | 3.7988 |
| 5 | 496.6 | 2.2009 | 3.0214 | 1.8100 | 0.0841 | 0.2506 | 0.0877 | 0.0331 | 4.1198 |
| 6 | 570.2 | 2.1972 | 2.9156 | 1.8823 | 0.0994 | 0.2124 | 0.0861 | 0.0326 | 3.7407 |
| 7 | 645.8 | 2.0889 | 2.8175 | 1.8830 | 0.4450 | 0.2139 | 0.1484 | 0.0701 | 3.4608 |
| 8 | 719.5 | 2.0921 | 2.7346 | 1.8603 | 0.4354 | 0.2094 | 0.1512 | 0.0692 | 3.0824 |
| 9 | 792.7 | 2.0140 | 2.6373 | 1.8351 | 0.2643 | 0.2287 | 0.1887 | 0.0832 | 2.9406 |
| **10** | **866.9** | **1.9833** | **2.4994** | **1.8053** | **0.3256** | **0.2293** | **0.1931** | **0.0841** | **2.9543** |
