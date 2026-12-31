"""
Zero-dependency publication-quality PNG plotting helpers using Pillow (PIL).
Generates:
  1. Confusion matrix heatmaps
  2. Training loss / validation Macro-F1 curves
  3. F5 Proposed Gated Transformer Fusion architecture diagram
"""

from __future__ import annotations

from pathlib import Path
from typing import List, Sequence, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFont


def _font(size: int = 14) -> ImageFont.ImageFont:
    for candidate in (
        r"C:\Windows\Fonts\segoeui.ttf",
        r"C:\Windows\Fonts\arial.ttf",
        r"C:\Windows\Fonts\calibri.ttf",
    ):
        if Path(candidate).exists():
            try:
                return ImageFont.truetype(candidate, size)
            except Exception:
                pass
    return ImageFont.load_default()


def _bold_font(size: int = 14) -> ImageFont.ImageFont:
    for candidate in (
        r"C:\Windows\Fonts\segoeuib.ttf",
        r"C:\Windows\Fonts\arialbd.ttf",
        r"C:\Windows\Fonts\calibrib.ttf",
    ):
        if Path(candidate).exists():
            try:
                return ImageFont.truetype(candidate, size)
            except Exception:
                pass
    return _font(size)


def _blue_cmap(val: float) -> Tuple[int, int, int]:
    """Smooth light-to-deep blue color map for val in [0, 1]."""
    v = float(np.clip(val, 0.0, 1.0))
    r = int(242 - v * 212)
    g = int(246 - v * 176)
    b = int(252 - v * 87)
    return (r, g, b)


def save_confusion_matrix_png(
    cm: np.ndarray,
    labels: Sequence[str],
    title: str,
    out_path: Path,
) -> None:
    n = len(labels)
    cell = 92
    left_pad = 155
    top_pad = 78
    right_pad = 36
    bottom_pad = 115
    w = left_pad + n * cell + right_pad
    h = top_pad + n * cell + bottom_pad

    img = Image.new("RGB", (w, h), (255, 255, 255))
    draw = ImageDraw.Draw(img)
    f_title = _bold_font(18)
    f_lbl = _font(13)
    f_bold = _bold_font(14)
    f_small = _font(11)

    draw.text((left_pad, 20), title, fill=(17, 24, 39), font=f_title)
    draw.text((left_pad, 46), "Rows: Actual | Columns: Predicted (counts & row %)", fill=(75, 85, 99), font=f_small)

    row_sums = np.maximum(cm.sum(axis=1, keepdims=True), 1)
    norm = cm / row_sums

    for i in range(n):
        # Row label
        rl = labels[i][:18]
        draw.text((16, top_pad + i * cell + cell // 2 - 8), rl, fill=(31, 41, 55), font=f_lbl)
        for j in range(n):
            x0 = left_pad + j * cell
            y0 = top_pad + i * cell
            v = float(norm[i, j])
            draw.rectangle([x0, y0, x0 + cell - 2, y0 + cell - 2], fill=_blue_cmap(v), outline=(226, 232, 240))
            txt_color = (255, 255, 255) if v > 0.55 else (17, 24, 39)
            cnt_txt = str(int(cm[i, j]))
            pct_txt = f"{v * 100:.1f}%"
            draw.text((x0 + cell // 2 - 12, y0 + cell // 2 - 16), cnt_txt, fill=txt_color, font=f_bold)
            draw.text((x0 + cell // 2 - 20, y0 + cell // 2 + 5), pct_txt, fill=txt_color, font=f_small)

    # Column labels
    for j in range(n):
        cl = labels[j][:12]
        x0 = left_pad + j * cell + 10
        y0 = top_pad + n * cell + 14
        draw.text((x0, y0), cl, fill=(31, 41, 55), font=f_lbl)

    draw.text((left_pad + (n * cell) // 2 - 55, h - 38), "Predicted Class", fill=(55, 65, 81), font=f_bold)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path)


def save_training_curve_png(
    epochs: Sequence[int],
    train_losses: Sequence[float],
    val_f1s: Sequence[float],
    title: str,
    out_path: Path,
) -> None:
    w, h = 760, 400
    pad_l, pad_r, pad_t, pad_b = 70, 70, 62, 58
    pw = w - pad_l - pad_r
    ph = h - pad_t - pad_b

    img = Image.new("RGB", (w, h), (255, 255, 255))
    draw = ImageDraw.Draw(img)
    f_title = _bold_font(17)
    f_lbl = _font(12)
    f_bold = _bold_font(12)

    draw.text((pad_l, 18), title, fill=(17, 24, 39), font=f_title)

    # Grid lines
    for k in range(5):
        gy = pad_t + int(ph * k / 4)
        draw.line([(pad_l, gy), (pad_l + pw, gy)], fill=(229, 231, 235), width=1)
    draw.rectangle([pad_l, pad_t, pad_l + pw, pad_t + ph], outline=(156, 163, 175), width=1)

    n = max(len(epochs), 1)
    max_loss = max(float(max(train_losses)), 1e-6)
    min_loss = min(float(min(train_losses)), 0.0)
    span_loss = max(max_loss - min_loss, 1e-6)

    def px(idx: int) -> int:
        if n == 1:
            return pad_l + pw // 2
        return pad_l + int(pw * idx / (n - 1))

    # Plot train loss (left axis, red/orange)
    loss_pts = []
    for idx, lv in enumerate(train_losses):
        y = pad_t + ph - int(ph * ((lv - min_loss) / span_loss))
        loss_pts.append((px(idx), y))
    if len(loss_pts) >= 2:
        draw.line(loss_pts, fill=(220, 38, 38), width=3)

    # Plot val Macro-F1 (right axis, 0..1, blue)
    f1_pts = []
    for idx, fv in enumerate(val_f1s):
        y = pad_t + ph - int(ph * float(np.clip(fv, 0.0, 1.0)))
        f1_pts.append((px(idx), y))
    if len(f1_pts) >= 2:
        draw.line(f1_pts, fill=(37, 99, 235), width=3)

    # Axis ticks
    for k in range(5):
        frac = 1.0 - k / 4.0
        gy = pad_t + int(ph * k / 4)
        draw.text((12, gy - 7), f"{min_loss + frac * span_loss:.2f}", fill=(185, 28, 28), font=f_lbl)
        draw.text((pad_l + pw + 8, gy - 7), f"{frac:.2f}", fill=(29, 78, 216), font=f_lbl)

    draw.text((pad_l, pad_t + ph + 14), f"Epoch {epochs[0]}", fill=(75, 85, 99), font=f_lbl)
    draw.text((pad_l + pw - 58, pad_t + ph + 14), f"Epoch {epochs[-1]}", fill=(75, 85, 99), font=f_lbl)

    # Legend
    draw.line([(pad_l, h - 22), (pad_l + 28, h - 22)], fill=(220, 38, 38), width=3)
    draw.text((pad_l + 34, h - 30), "Train Loss (left axis)", fill=(55, 65, 81), font=f_bold)
    draw.line([(pad_l + 220, h - 22), (pad_l + 248, h - 22)], fill=(37, 99, 235), width=3)
    draw.text((pad_l + 254, h - 30), "Val Macro-F1 (right axis)", fill=(55, 65, 81), font=f_bold)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path)


def save_architecture_diagram(out_path: Path) -> None:
    w, h = 1120, 560
    img = Image.new("RGB", (w, h), (248, 250, 252))
    draw = ImageDraw.Draw(img)
    f_title = _bold_font(22)
    f_sub = _font(13)
    f_box_t = _bold_font(14)
    f_box_s = _font(12)

    draw.text((40, 22), "F5: Proposed Gated Transformer Fusion Architecture (UrbanPulse)", fill=(15, 23, 42), font=f_title)
    draw.text(
        (40, 52),
        "Dual-encoder unimodal Transformers -> Cross-modal projection -> Learnable modality gates (with missing flags) -> 2-layer Fusion Transformer",
        fill=(71, 85, 105),
        font=f_sub,
    )

    def box(xy: Tuple[int, int, int, int], fill: Tuple[int, int, int], outline: Tuple[int, int, int],
            title: str, subtitle: str = "") -> None:
        draw.rounded_rectangle(xy, radius=10, fill=fill, outline=outline, width=2)
        x0, y0, x1, y1 = xy
        cy = (y0 + y1) // 2
        if subtitle:
            draw.text((x0 + 12, cy - 18), title, fill=(15, 23, 42), font=f_box_t)
            draw.text((x0 + 12, cy + 4), subtitle, fill=(51, 65, 85), font=f_box_s)
        else:
            draw.text((x0 + 12, cy - 8), title, fill=(15, 23, 42), font=f_box_t)

    def arrow(p1: Tuple[int, int], p2: Tuple[int, int], color: Tuple[int, int, int] = (71, 85, 105)) -> None:
        draw.line([p1, p2], fill=color, width=3)
        x2, y2 = p2
        x1, y1 = p1
        if abs(x2 - x1) >= abs(y2 - y1):
            s = 1 if x2 > x1 else -1
            draw.polygon([(x2, y2), (x2 - 9 * s, y2 - 6), (x2 - 9 * s, y2 + 6)], fill=color)
        else:
            s = 1 if y2 > y1 else -1
            draw.polygon([(x2, y2), (x2 - 6, y2 - 9 * s), (x2 + 6, y2 - 9 * s)], fill=color)

    # Text stream (top)
    box((36, 128, 224, 212), (219, 234, 254), (37, 99, 235), "Text Modality", "8 TF-IDF/SVD tokens x 64")
    box((264, 128, 464, 212), (191, 219, 254), (37, 99, 235), "Text Transformer", "1 layer, 4 heads, d=64")
    box((504, 128, 636, 212), (224, 242, 254), (2, 132, 199), "Proj + Gate g_t", "sigmoid(W_t[h_t;h_v;m])")

    # Image stream (bottom)
    box((36, 336, 224, 420), (220, 252, 231), (22, 163, 74), "Image Modality", "4x4 RGB patches (16 x 768)")
    box((264, 336, 464, 420), (187, 247, 208), (22, 163, 74), "Vision Transformer", "1 layer, 4 heads, d=64")
    box((504, 336, 636, 420), (209, 250, 229), (5, 150, 105), "Proj + Gate g_v", "sigmoid(W_v[h_t;h_v;m])")

    # Missing flag badge
    box((486, 242, 654, 304), (254, 243, 199), (217, 119, 6), "Missing Flags [m_t, m_v]", "Explicit indicator inputs")

    # Fusion + head
    box((688, 198, 888, 350), (237, 233, 254), (124, 58, 237), "Gated Fusion", "[[CLS], z_t, z_v]\n2-layer Transformer\n4 heads, d=64, d_ff=128")
    box((932, 228, 1084, 320), (254, 226, 226), (220, 38, 38), "Classifier Head", "Linear(64 -> C)\nSoftmax logits")

    # Arrows
    arrow((224, 170), (264, 170))
    arrow((464, 170), (504, 170))
    arrow((224, 378), (264, 378))
    arrow((464, 378), (504, 378))
    arrow((570, 242), (570, 212), (217, 119, 6))
    arrow((570, 304), (570, 336), (217, 119, 6))
    arrow((636, 170), (688, 245))
    arrow((636, 378), (688, 305))
    arrow((888, 274), (932, 274))

    # Footer note
    draw.text(
        (40, 496),
        "Ablation variants: (a) F1 Text-only | (b) F2 Image-only | (c) Ungated Fusion Transformer (g_t=g_v=1) | (d) Gated Pooling MLP (no fusion Transformer) | (e) Full F5",
        fill=(71, 85, 105),
        font=f_sub,
    )
    draw.text(
        (40, 520),
        "Missing-modality handling: explicit binary flags [m_t, m_v] + train-split mean-token imputation (no silent zero-vector masking).",
        fill=(100, 116, 139),
        font=f_box_s,
    )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path)
