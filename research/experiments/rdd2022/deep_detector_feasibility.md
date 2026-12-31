# Deep Detector Feasibility Assessment — RDD2022

**Date:** 2026-12-27  
**Host Environment:** Windows 10/11 (build `26300`), Python `3.11.9`

---

## 1. Hardware & Runtime Check

| Resource | Measured Status | Impact |
| --- | --- | --- |
| **GPU (`nvidia-smi`)** | **None / Unavailable** | No CUDA acceleration for training YOLOv8 or Faster R-CNN. |
| **CPU** | `12` logical cores | Suitable for lightweight tabular/NumPy ML; impractical for full multi-national RDD2022 deep detector training. |
| **Free Disk (`D:`)** | `171.40 GB` | Ample for full RDD2022 archive and checkpoints. |
| **Deep-Learning Stack** | `torch=False, torchvision=False, ultralytics=False, cv2=False` | Not installed in `ML/.venv`. |
| **OS Security Policy** | **WDAC blocks unsigned native DLLs** (`OSError: [WinError 4551]` verified on `ortools`) | High risk of native-DLL load failures for third-party C++/CUDA wheels on this host. |

---

## 2. CPU Training Feasibility

Training **YOLOv8s** (`11.2M` params, `640×640`) or **Faster R-CNN R50-FPN** (`41.5M` params) on the full RDD2022 dataset (`~38,385` training images × `50` epochs) on a 12-core CPU takes **many days to weeks** and is impractical for iterative validation and hyperparameter tuning. On a free/cloud **NVIDIA T4 / P100 GPU** (Google Colab or Kaggle), YOLOv8s converges in **~45–90 minutes**.

---

## 3. Prepared Reproducible GPU Package (`READY_NOT_RUN`)

- **Config:** [yolov8_gpu_config.yaml](file:///d:/Desktop/smart_city_ai/research/experiments/rdd2022/yolov8_gpu_config.yaml)
- **Script:** [train_yolov8_gpu.py](file:///d:/Desktop/smart_city_ai/research/experiments/rdd2022/train_yolov8_gpu.py)
- **Dataset repo:** `dronefreak/RDD2022` (4-class YOLO export, `cc-by-sa-4.0`)

**Status:** **NOT EXECUTED.** No YOLO or Faster R-CNN metrics are reported or fabricated. Pretrained COCO weights must never be reported as RDD2022-trained performance.
