"""
Pure-NumPy Transformer, Vision Transformer (ViT), Early Fusion, Late Fusion,
and Proposed Gated Transformer Fusion architectures with exact analytical
backpropagation, AdamW optimization, and explicit missing-modality handling.

Why pure NumPy?
- Zero native DLL / WDAC blocking issues on Windows hosts.
- Deterministic, transparent, and self-contained across Python environments.
- Every primitive supports exact backward passes verified via finite differences.
"""

from __future__ import annotations

import math
from typing import Dict, List, Optional, Tuple

import numpy as np


# ---------------------------------------------------------------------------
# Tensor helpers & activations
# ---------------------------------------------------------------------------

def softmax(x: np.ndarray, axis: int = -1) -> np.ndarray:
    z = x - np.max(x, axis=axis, keepdims=True)
    ez = np.exp(z)
    return ez / np.sum(ez, axis=axis, keepdims=True)


def sigmoid(x: np.ndarray) -> np.ndarray:
    x_clip = np.clip(x, -30.0, 30.0)
    return 1.0 / (1.0 + np.exp(-x_clip))


def gelu(x: np.ndarray) -> np.ndarray:
    # Hendrycks & Gimpel tanh approximation
    c = math.sqrt(2.0 / math.pi)
    inner = c * (x + 0.044715 * (x ** 3))
    return 0.5 * x * (1.0 + np.tanh(inner))


def gelu_backward(x: np.ndarray, grad_out: np.ndarray) -> np.ndarray:
    c = math.sqrt(2.0 / math.pi)
    inner = c * (x + 0.044715 * (x ** 3))
    th = np.tanh(inner)
    sech2 = 1.0 - th * th
    d_inner = c * (1.0 + 3.0 * 0.044715 * (x ** 2))
    grad = 0.5 * (1.0 + th) + 0.5 * x * sech2 * d_inner
    return grad_out * grad


def cross_entropy_loss(
    logits: np.ndarray, y: np.ndarray, class_weights: Optional[np.ndarray] = None
) -> Tuple[float, np.ndarray]:
    """Cross-entropy loss + gradient w.r.t. logits. logits: (B, C), y: (B,)."""
    B = logits.shape[0]
    probs = softmax(logits, axis=-1)
    p_true = np.clip(probs[np.arange(B), y], 1e-12, 1.0)
    if class_weights is not None:
        w = class_weights[y]
        loss = float(-np.sum(w * np.log(p_true)) / np.sum(w))
        dlogits = probs.copy()
        dlogits[np.arange(B), y] -= 1.0
        dlogits *= (w[:, None] / np.sum(w))
    else:
        loss = float(-np.mean(np.log(p_true)))
        dlogits = probs.copy()
        dlogits[np.arange(B), y] -= 1.0
        dlogits /= float(B)
    return loss, dlogits


# ---------------------------------------------------------------------------
# Base Parameter Registry & AdamW Optimizer
# ---------------------------------------------------------------------------

class Module:
    def params_and_grads(self) -> List[Tuple[str, np.ndarray, np.ndarray]]:
        return []

    def zero_grad(self) -> None:
        for _, _, g in self.params_and_grads():
            g.fill(0.0)

    def num_parameters(self) -> int:
        return sum(int(p.size) for _, p, _ in self.params_and_grads())

    def state_dict(self) -> Dict[str, np.ndarray]:
        return {name: p.copy() for name, p, _ in self.params_and_grads()}

    def load_state_dict(self, state: Dict[str, np.ndarray]) -> None:
        for name, p, _ in self.params_and_grads():
            if name in state:
                p[...] = state[name]


class AdamW:
    def __init__(
        self,
        params: List[Tuple[str, np.ndarray, np.ndarray]],
        lr: float = 3e-3,
        betas: Tuple[float, float] = (0.9, 0.999),
        eps: float = 1e-8,
        weight_decay: float = 1e-2,
        grad_clip: float = 1.0,
    ) -> None:
        self.params = params
        self.lr = lr
        self.b1, self.b2 = betas
        self.eps = eps
        self.wd = weight_decay
        self.grad_clip = grad_clip
        self.t = 0
        self.m = [np.zeros_like(p) for _, p, _ in params]
        self.v = [np.zeros_like(p) for _, p, _ in params]

    def step(self, lr_override: Optional[float] = None) -> None:
        self.t += 1
        lr = self.lr if lr_override is None else lr_override

        # Global gradient norm clipping
        sq_norm = 0.0
        for _, _, g in self.params:
            sq_norm += float(np.sum(g * g))
        norm = math.sqrt(sq_norm)
        scale = 1.0
        if self.grad_clip > 0.0 and norm > self.grad_clip:
            scale = self.grad_clip / (norm + 1e-12)

        b1_corr = 1.0 - (self.b1 ** self.t)
        b2_corr = 1.0 - (self.b2 ** self.t)

        for idx, (name, p, g) in enumerate(self.params):
            gg = g * scale
            # Decoupled weight decay (skip biases & norm weights)
            if self.wd > 0.0 and p.ndim >= 2 and not name.endswith(".b"):
                p *= (1.0 - lr * self.wd)
            self.m[idx] = self.b1 * self.m[idx] + (1.0 - self.b1) * gg
            self.v[idx] = self.b2 * self.v[idx] + (1.0 - self.b2) * (gg * gg)
            m_hat = self.m[idx] / b1_corr
            v_hat = self.v[idx] / b2_corr
            p -= lr * m_hat / (np.sqrt(v_hat) + self.eps)


# ---------------------------------------------------------------------------
# Primitive Layers
# ---------------------------------------------------------------------------

class Linear(Module):
    def __init__(self, in_dim: int, out_dim: int, rng: np.random.Generator, prefix: str) -> None:
        self.prefix = prefix
        limit = math.sqrt(2.0 / (in_dim + out_dim))  # Xavier normal
        self.W = rng.normal(0.0, limit, size=(in_dim, out_dim)).astype(np.float32)
        self.b = np.zeros((out_dim,), dtype=np.float32)
        self.dW = np.zeros_like(self.W)
        self.db = np.zeros_like(self.b)
        self._x: Optional[np.ndarray] = None

    def forward(self, x: np.ndarray) -> np.ndarray:
        self._x = x
        return x @ self.W + self.b

    def backward(self, grad_out: np.ndarray) -> np.ndarray:
        x = self._x
        assert x is not None
        x_2d = x.reshape(-1, x.shape[-1])
        g_2d = grad_out.reshape(-1, grad_out.shape[-1])
        self.dW += x_2d.T @ g_2d
        self.db += np.sum(g_2d, axis=0)
        return (g_2d @ self.W.T).reshape(x.shape)

    def params_and_grads(self) -> List[Tuple[str, np.ndarray, np.ndarray]]:
        return [
            (f"{self.prefix}.W", self.W, self.dW),
            (f"{self.prefix}.b", self.b, self.db),
        ]


class LayerNorm(Module):
    def __init__(self, dim: int, prefix: str, eps: float = 1e-5) -> None:
        self.prefix = prefix
        self.eps = eps
        self.gamma = np.ones((dim,), dtype=np.float32)
        self.beta = np.zeros((dim,), dtype=np.float32)
        self.dgamma = np.zeros_like(self.gamma)
        self.dbeta = np.zeros_like(self.beta)
        self._cache = None

    def forward(self, x: np.ndarray) -> np.ndarray:
        mean = np.mean(x, axis=-1, keepdims=True)
        var = np.var(x, axis=-1, keepdims=True)
        inv_std = 1.0 / np.sqrt(var + self.eps)
        x_hat = (x - mean) * inv_std
        self._cache = (x_hat, inv_std)
        return x_hat * self.gamma + self.beta

    def backward(self, grad_out: np.ndarray) -> np.ndarray:
        x_hat, inv_std = self._cache
        D = x_hat.shape[-1]
        axes = tuple(range(x_hat.ndim - 1))
        self.dgamma += np.sum(grad_out * x_hat, axis=axes)
        self.dbeta += np.sum(grad_out, axis=axes)
        dx_hat = grad_out * self.gamma
        mean_dxh = np.mean(dx_hat, axis=-1, keepdims=True)
        mean_dxh_xh = np.mean(dx_hat * x_hat, axis=-1, keepdims=True)
        return inv_std * (dx_hat - mean_dxh - x_hat * mean_dxh_xh)

    def params_and_grads(self) -> List[Tuple[str, np.ndarray, np.ndarray]]:
        return [
            (f"{self.prefix}.gamma", self.gamma, self.dgamma),
            (f"{self.prefix}.beta", self.beta, self.dbeta),
        ]


class MultiHeadSelfAttention(Module):
    def __init__(self, d_model: int, n_heads: int, rng: np.random.Generator, prefix: str) -> None:
        assert d_model % n_heads == 0
        self.d_model = d_model
        self.n_heads = n_heads
        self.d_head = d_model // n_heads
        self.scale = 1.0 / math.sqrt(self.d_head)
        self.qkv = Linear(d_model, 3 * d_model, rng, f"{prefix}.qkv")
        self.out = Linear(d_model, d_model, rng, f"{prefix}.out")
        self._cache = None

    def forward(self, x: np.ndarray) -> np.ndarray:
        # x: (B, T, D)
        B, T, D = x.shape
        qkv = self.qkv.forward(x).reshape(B, T, 3, self.n_heads, self.d_head)
        q = np.transpose(qkv[:, :, 0], (0, 2, 1, 3))  # (B, H, T, Dh)
        k = np.transpose(qkv[:, :, 1], (0, 2, 1, 3))
        v = np.transpose(qkv[:, :, 2], (0, 2, 1, 3))
        scores = np.matmul(q, np.transpose(k, (0, 1, 3, 2))) * self.scale  # (B, H, T, T)
        attn = softmax(scores, axis=-1)
        ctx = np.matmul(attn, v)  # (B, H, T, Dh)
        ctx_cat = np.transpose(ctx, (0, 2, 1, 3)).reshape(B, T, D)
        self._cache = (q, k, v, attn, B, T, D)
        return self.out.forward(ctx_cat)

    def backward(self, grad_out: np.ndarray) -> np.ndarray:
        q, k, v, attn, B, T, D = self._cache
        dctx_cat = self.out.backward(grad_out)
        dctx = np.transpose(dctx_cat.reshape(B, T, self.n_heads, self.d_head), (0, 2, 1, 3))
        dattn = np.matmul(dctx, np.transpose(v, (0, 1, 3, 2)))
        dv = np.matmul(np.transpose(attn, (0, 1, 3, 2)), dctx)
        # Softmax backward
        dot = np.sum(dattn * attn, axis=-1, keepdims=True)
        dscores = attn * (dattn - dot) * self.scale
        dq = np.matmul(dscores, k)
        dk = np.matmul(np.transpose(dscores, (0, 1, 3, 2)), q)
        dqkv = np.stack(
            [
                np.transpose(dq, (0, 2, 1, 3)),
                np.transpose(dk, (0, 2, 1, 3)),
                np.transpose(dv, (0, 2, 1, 3)),
            ],
            axis=2,
        ).reshape(B, T, 3 * D)
        return self.qkv.backward(dqkv)

    def params_and_grads(self) -> List[Tuple[str, np.ndarray, np.ndarray]]:
        return self.qkv.params_and_grads() + self.out.params_and_grads()


class TransformerEncoderBlock(Module):
    """Pre-Norm Transformer Encoder Block: LN -> MHSA -> Add -> LN -> FFN(GELU) -> Add."""

    def __init__(
        self, d_model: int, n_heads: int, d_ff: int, rng: np.random.Generator, prefix: str
    ) -> None:
        self.ln1 = LayerNorm(d_model, f"{prefix}.ln1")
        self.attn = MultiHeadSelfAttention(d_model, n_heads, rng, f"{prefix}.attn")
        self.ln2 = LayerNorm(d_model, f"{prefix}.ln2")
        self.fc1 = Linear(d_model, d_ff, rng, f"{prefix}.fc1")
        self.fc2 = Linear(d_ff, d_model, rng, f"{prefix}.fc2")
        self._ff_pre: Optional[np.ndarray] = None

    def forward(self, x: np.ndarray) -> np.ndarray:
        h = self.ln1.forward(x)
        x = x + self.attn.forward(h)
        h2 = self.ln2.forward(x)
        pre = self.fc1.forward(h2)
        self._ff_pre = pre
        x = x + self.fc2.forward(gelu(pre))
        return x

    def backward(self, grad_out: np.ndarray) -> np.ndarray:
        d_ff_out = self.fc2.backward(grad_out)
        d_pre = gelu_backward(self._ff_pre, d_ff_out)
        d_h2 = self.fc1.backward(d_pre)
        dx = grad_out + self.ln2.backward(d_h2)
        d_attn = self.attn.backward(dx)
        return dx + self.ln1.backward(d_attn)

    def params_and_grads(self) -> List[Tuple[str, np.ndarray, np.ndarray]]:
        return (
            self.ln1.params_and_grads()
            + self.attn.params_and_grads()
            + self.ln2.params_and_grads()
            + self.fc1.params_and_grads()
            + self.fc2.params_and_grads()
        )


class SequenceTransformerEncoder(Module):
    """[CLS] + projected token sequence + learned pos embedding -> N Transformer blocks."""

    def __init__(
        self,
        in_dim: int,
        seq_len: int,
        d_model: int,
        n_heads: int,
        d_ff: int,
        n_layers: int,
        rng: np.random.Generator,
        prefix: str,
    ) -> None:
        self.prefix = prefix
        self.proj = Linear(in_dim, d_model, rng, f"{prefix}.proj")
        self.cls_tok = rng.normal(0.0, 0.02, size=(1, 1, d_model)).astype(np.float32)
        self.pos_emb = rng.normal(0.0, 0.02, size=(1, seq_len + 1, d_model)).astype(np.float32)
        self.dcls = np.zeros_like(self.cls_tok)
        self.dpos = np.zeros_like(self.pos_emb)
        self.blocks = [
            TransformerEncoderBlock(d_model, n_heads, d_ff, rng, f"{prefix}.blk{i}")
            for i in range(n_layers)
        ]
        self.ln_out = LayerNorm(d_model, f"{prefix}.ln_out")

    def forward(self, x: np.ndarray) -> np.ndarray:
        # x: (B, T, in_dim) -> returns pooled CLS (B, d_model)
        B = x.shape[0]
        h = self.proj.forward(x)
        cls = np.broadcast_to(self.cls_tok, (B, 1, h.shape[-1])).copy()
        seq = np.concatenate([cls, h], axis=1) + self.pos_emb
        for blk in self.blocks:
            seq = blk.forward(seq)
        seq = self.ln_out.forward(seq)
        return seq[:, 0, :]

    def backward(self, grad_cls: np.ndarray) -> np.ndarray:
        B, T_plus, D = grad_cls.shape[0], self.pos_emb.shape[1], grad_cls.shape[1]
        dseq = np.zeros((B, T_plus, D), dtype=np.float32)
        dseq[:, 0, :] = grad_cls
        dseq = self.ln_out.backward(dseq)
        for blk in reversed(self.blocks):
            dseq = blk.backward(dseq)
        self.dpos += np.sum(dseq, axis=0, keepdims=True)
        self.dcls += np.sum(dseq[:, 0:1, :], axis=0, keepdims=True)
        return self.proj.backward(dseq[:, 1:, :])

    def params_and_grads(self) -> List[Tuple[str, np.ndarray, np.ndarray]]:
        out = self.proj.params_and_grads() + [
            (f"{self.prefix}.cls", self.cls_tok, self.dcls),
            (f"{self.prefix}.pos", self.pos_emb, self.dpos),
        ]
        for blk in self.blocks:
            out.extend(blk.params_and_grads())
        out.extend(self.ln_out.params_and_grads())
        return out


# ---------------------------------------------------------------------------
# F1-F5 + Ablation Models
# ---------------------------------------------------------------------------

class TextOnlyTransformer(Module):
    """F1: Text-only Transformer."""

    def __init__(self, text_dim: int, text_len: int, n_classes: int, seed: int = 42,
                 d_model: int = 64, n_heads: int = 4, d_ff: int = 128, n_layers: int = 2) -> None:
        rng = np.random.default_rng(seed)
        self.enc = SequenceTransformerEncoder(text_dim, text_len, d_model, n_heads, d_ff, n_layers, rng, "f1.txt")
        self.head = Linear(d_model, n_classes, rng, "f1.head")

    def forward(self, text_x: np.ndarray, img_x: Optional[np.ndarray] = None,
                m_text: Optional[np.ndarray] = None, m_img: Optional[np.ndarray] = None) -> np.ndarray:
        return self.head.forward(self.enc.forward(text_x))

    def backward(self, dlogits: np.ndarray) -> None:
        self.enc.backward(self.head.backward(dlogits))

    def params_and_grads(self):
        return self.enc.params_and_grads() + self.head.params_and_grads()


class ImageOnlyViT(Module):
    """F2: Image-only Vision Transformer (patch tokens)."""

    def __init__(self, img_dim: int, img_len: int, n_classes: int, seed: int = 42,
                 d_model: int = 64, n_heads: int = 4, d_ff: int = 128, n_layers: int = 2) -> None:
        rng = np.random.default_rng(seed)
        self.enc = SequenceTransformerEncoder(img_dim, img_len, d_model, n_heads, d_ff, n_layers, rng, "f2.img")
        self.head = Linear(d_model, n_classes, rng, "f2.head")

    def forward(self, text_x: Optional[np.ndarray], img_x: np.ndarray,
                m_text: Optional[np.ndarray] = None, m_img: Optional[np.ndarray] = None) -> np.ndarray:
        return self.head.forward(self.enc.forward(img_x))

    def backward(self, dlogits: np.ndarray) -> None:
        self.enc.backward(self.head.backward(dlogits))

    def params_and_grads(self):
        return self.enc.params_and_grads() + self.head.params_and_grads()


class EarlyFusionTransformer(Module):
    """F3: Early fusion — concatenated text & visual token sequence into one Transformer."""

    def __init__(self, text_dim: int, text_len: int, img_dim: int, img_len: int, n_classes: int,
                 seed: int = 42, d_model: int = 64, n_heads: int = 4, d_ff: int = 128, n_layers: int = 2) -> None:
        rng = np.random.default_rng(seed)
        self.t_len = text_len
        self.txt_proj = Linear(text_dim, d_model, rng, "f3.tproj")
        self.img_proj = Linear(img_dim, d_model, rng, "f3.iproj")
        self.cls_tok = rng.normal(0.0, 0.02, size=(1, 1, d_model)).astype(np.float32)
        self.mod_t = rng.normal(0.0, 0.02, size=(1, 1, d_model)).astype(np.float32)
        self.mod_v = rng.normal(0.0, 0.02, size=(1, 1, d_model)).astype(np.float32)
        self.pos_emb = rng.normal(0.0, 0.02, size=(1, 1 + text_len + img_len, d_model)).astype(np.float32)
        self.dcls = np.zeros_like(self.cls_tok)
        self.dmt = np.zeros_like(self.mod_t)
        self.dmv = np.zeros_like(self.mod_v)
        self.dpos = np.zeros_like(self.pos_emb)
        self.blocks = [TransformerEncoderBlock(d_model, n_heads, d_ff, rng, f"f3.blk{i}") for i in range(n_layers)]
        self.ln_out = LayerNorm(d_model, "f3.ln_out")
        self.head = Linear(d_model, n_classes, rng, "f3.head")

    def forward(self, text_x: np.ndarray, img_x: np.ndarray,
                m_text: Optional[np.ndarray] = None, m_img: Optional[np.ndarray] = None) -> np.ndarray:
        B = text_x.shape[0]
        ht = self.txt_proj.forward(text_x) + self.mod_t
        hv = self.img_proj.forward(img_x) + self.mod_v
        cls = np.broadcast_to(self.cls_tok, (B, 1, ht.shape[-1])).copy()
        seq = np.concatenate([cls, ht, hv], axis=1) + self.pos_emb
        for blk in self.blocks:
            seq = blk.forward(seq)
        seq = self.ln_out.forward(seq)
        return self.head.forward(seq[:, 0, :])

    def backward(self, dlogits: np.ndarray) -> None:
        dcls = self.head.backward(dlogits)
        B, T_all, D = dcls.shape[0], self.pos_emb.shape[1], dcls.shape[1]
        dseq = np.zeros((B, T_all, D), dtype=np.float32)
        dseq[:, 0, :] = dcls
        dseq = self.ln_out.backward(dseq)
        for blk in reversed(self.blocks):
            dseq = blk.backward(dseq)
        self.dpos += np.sum(dseq, axis=0, keepdims=True)
        self.dcls += np.sum(dseq[:, 0:1, :], axis=0, keepdims=True)
        dht = dseq[:, 1 : 1 + self.t_len, :]
        dhv = dseq[:, 1 + self.t_len :, :]
        self.dmt += np.sum(dht, axis=(0, 1), keepdims=True)
        self.dmv += np.sum(dhv, axis=(0, 1), keepdims=True)
        self.txt_proj.backward(dht)
        self.img_proj.backward(dhv)

    def params_and_grads(self):
        out = self.txt_proj.params_and_grads() + self.img_proj.params_and_grads() + [
            ("f3.cls", self.cls_tok, self.dcls),
            ("f3.mt", self.mod_t, self.dmt),
            ("f3.mv", self.mod_v, self.dmv),
            ("f3.pos", self.pos_emb, self.dpos),
        ]
        for blk in self.blocks:
            out.extend(blk.params_and_grads())
        out.extend(self.ln_out.params_and_grads())
        out.extend(self.head.params_and_grads())
        return out


class LateFusionModel(Module):
    """F4: Decision-level late fusion of independent Text Transformer + Image ViT logits."""

    def __init__(self, text_dim: int, text_len: int, img_dim: int, img_len: int, n_classes: int,
                 seed: int = 42, d_model: int = 64, n_heads: int = 4, d_ff: int = 128, n_layers: int = 2) -> None:
        rng = np.random.default_rng(seed)
        self.txt_enc = SequenceTransformerEncoder(text_dim, text_len, d_model, n_heads, d_ff, n_layers, rng, "f4.txt")
        self.img_enc = SequenceTransformerEncoder(img_dim, img_len, d_model, n_heads, d_ff, n_layers, rng, "f4.img")
        self.txt_head = Linear(d_model, n_classes, rng, "f4.thead")
        self.img_head = Linear(d_model, n_classes, rng, "f4.ihead")
        self.alpha_logit = np.array([0.0], dtype=np.float32)  # sigmoid(0) = 0.5 initial equal weight
        self.dalpha = np.zeros_like(self.alpha_logit)
        self._cache = None

    def forward(self, text_x: np.ndarray, img_x: np.ndarray,
                m_text: Optional[np.ndarray] = None, m_img: Optional[np.ndarray] = None) -> np.ndarray:
        zt = self.txt_head.forward(self.txt_enc.forward(text_x))
        zv = self.img_head.forward(self.img_enc.forward(img_x))
        a = float(sigmoid(self.alpha_logit)[0])
        self._cache = (zt, zv, a)
        return a * zt + (1.0 - a) * zv

    def backward(self, dlogits: np.ndarray) -> None:
        zt, zv, a = self._cache
        self.dalpha += np.array([np.sum(dlogits * (zt - zv)) * a * (1.0 - a)], dtype=np.float32)
        self.txt_enc.backward(self.txt_head.backward(dlogits * a))
        self.img_enc.backward(self.img_head.backward(dlogits * (1.0 - a)))

    def params_and_grads(self):
        return (
            self.txt_enc.params_and_grads()
            + self.img_enc.params_and_grads()
            + self.txt_head.params_and_grads()
            + self.img_head.params_and_grads()
            + [("f4.alpha_logit", self.alpha_logit, self.dalpha)]
        )


class GatedTransformerFusion(Module):
    """
    F5 (Proposed): Gated Transformer Fusion.
    Also supports exact ablation modes:
      - use_gates=True,  use_fusion_transformer=True  -> Full F5 Gated Transformer
      - use_gates=False, use_fusion_transformer=True  -> Ablation: Ungated Fusion Transformer
      - use_gates=True,  use_fusion_transformer=False -> Ablation: Gated Pooling MLP (no fusion Transformer)
    """

    def __init__(
        self,
        text_dim: int,
        text_len: int,
        img_dim: int,
        img_len: int,
        n_classes: int,
        seed: int = 42,
        d_model: int = 64,
        n_heads: int = 4,
        d_ff: int = 128,
        enc_layers: int = 1,
        fusion_layers: int = 2,
        use_gates: bool = True,
        use_fusion_transformer: bool = True,
    ) -> None:
        self.d_model = d_model
        self.use_gates = use_gates
        self.use_fusion_transformer = use_fusion_transformer
        rng = np.random.default_rng(seed)

        self.txt_enc = SequenceTransformerEncoder(text_dim, text_len, d_model, n_heads, d_ff, enc_layers, rng, "f5.txt")
        self.img_enc = SequenceTransformerEncoder(img_dim, img_len, d_model, n_heads, d_ff, enc_layers, rng, "f5.img")

        # Cross-modal alignment projections
        self.proj_t = Linear(d_model, d_model, rng, "f5.pt")
        self.proj_v = Linear(d_model, d_model, rng, "f5.pv")

        # Learnable modality gates receive [h_t, h_v, missing_flag_t, missing_flag_v]
        if use_gates:
            self.gate_t = Linear(2 * d_model + 2, d_model, rng, "f5.gt")
            self.gate_v = Linear(2 * d_model + 2, d_model, rng, "f5.gv")
            # Initialize bias slightly positive so gates start open (~0.62)
            self.gate_t.b.fill(0.5)
            self.gate_v.b.fill(0.5)

        if use_fusion_transformer:
            self.cls_tok = rng.normal(0.0, 0.02, size=(1, 1, d_model)).astype(np.float32)
            self.mod_t = rng.normal(0.0, 0.02, size=(1, 1, d_model)).astype(np.float32)
            self.mod_v = rng.normal(0.0, 0.02, size=(1, 1, d_model)).astype(np.float32)
            self.dcls = np.zeros_like(self.cls_tok)
            self.dmt = np.zeros_like(self.mod_t)
            self.dmv = np.zeros_like(self.mod_v)
            self.fusion_blocks = [
                TransformerEncoderBlock(d_model, n_heads, d_ff, rng, f"f5.fus{i}")
                for i in range(fusion_layers)
            ]
            self.ln_fus = LayerNorm(d_model, "f5.ln_fus")
            self.head = Linear(d_model, n_classes, rng, "f5.head")
        else:
            self.head = Linear(2 * d_model, n_classes, rng, "f5.head")

        self.last_gate_stats: Optional[Dict[str, float]] = None
        self._cache = None

    def forward(
        self,
        text_x: np.ndarray,
        img_x: np.ndarray,
        m_text: Optional[np.ndarray] = None,
        m_img: Optional[np.ndarray] = None,
    ) -> np.ndarray:
        B = text_x.shape[0]
        if m_text is None:
            m_text = np.ones((B, 1), dtype=np.float32)
        if m_img is None:
            m_img = np.ones((B, 1), dtype=np.float32)

        ht_raw = self.txt_enc.forward(text_x)
        hv_raw = self.img_enc.forward(img_x)
        ht = self.proj_t.forward(ht_raw)
        hv = self.proj_v.forward(hv_raw)

        if self.use_gates:
            g_in = np.concatenate([ht, hv, m_text, m_img], axis=-1)
            gt_pre = self.gate_t.forward(g_in)
            gv_pre = self.gate_v.forward(g_in)
            gt = sigmoid(gt_pre)
            gv = sigmoid(gv_pre)
            zt = gt * ht
            zv = gv * hv
            self.last_gate_stats = {
                "mean_gate_text": float(np.mean(gt)),
                "mean_gate_image": float(np.mean(gv)),
            }
        else:
            gt = np.ones_like(ht)
            gv = np.ones_like(hv)
            zt = ht
            zv = hv
            self.last_gate_stats = {"mean_gate_text": 1.0, "mean_gate_image": 1.0}

        if self.use_fusion_transformer:
            cls = np.broadcast_to(self.cls_tok, (B, 1, self.d_model)).copy()
            tok_t = zt[:, None, :] + self.mod_t
            tok_v = zv[:, None, :] + self.mod_v
            seq = np.concatenate([cls, tok_t, tok_v], axis=1)
            for blk in self.fusion_blocks:
                seq = blk.forward(seq)
            seq = self.ln_fus.forward(seq)
            logits = self.head.forward(seq[:, 0, :])
        else:
            fused = np.concatenate([zt, zv], axis=-1)
            logits = self.head.forward(fused)

        self._cache = (ht, hv, gt, gv, B)
        return logits

    def backward(self, dlogits: np.ndarray) -> None:
        ht, hv, gt, gv, B = self._cache
        if self.use_fusion_transformer:
            dcls = self.head.backward(dlogits)
            dseq = np.zeros((B, 3, self.d_model), dtype=np.float32)
            dseq[:, 0, :] = dcls
            dseq = self.ln_fus.backward(dseq)
            for blk in reversed(self.fusion_blocks):
                dseq = blk.backward(dseq)
            self.dcls += np.sum(dseq[:, 0:1, :], axis=0, keepdims=True)
            dzt = dseq[:, 1, :]
            dzv = dseq[:, 2, :]
            self.dmt += np.sum(dzt, axis=0, keepdims=True)[:, None, :]
            self.dmv += np.sum(dzv, axis=0, keepdims=True)[:, None, :]
        else:
            dfused = self.head.backward(dlogits)
            dzt = dfused[:, : self.d_model]
            dzv = dfused[:, self.d_model :]

        if self.use_gates:
            dht = dzt * gt
            dhv = dzv * gv
            dgt = dzt * ht * gt * (1.0 - gt)
            dgv = dzv * hv * gv * (1.0 - gv)
            dg_in = self.gate_t.backward(dgt) + self.gate_v.backward(dgv)
            dht += dg_in[:, : self.d_model]
            dhv += dg_in[:, self.d_model : 2 * self.d_model]
        else:
            dht = dzt
            dhv = dzv

        self.txt_enc.backward(self.proj_t.backward(dht))
        self.img_enc.backward(self.proj_v.backward(dhv))

    def params_and_grads(self):
        out = (
            self.txt_enc.params_and_grads()
            + self.img_enc.params_and_grads()
            + self.proj_t.params_and_grads()
            + self.proj_v.params_and_grads()
        )
        if self.use_gates:
            out += self.gate_t.params_and_grads() + self.gate_v.params_and_grads()
        if self.use_fusion_transformer:
            out += [
                ("f5.cls", self.cls_tok, self.dcls),
                ("f5.mt", self.mod_t, self.dmt),
                ("f5.mv", self.mod_v, self.dmv),
            ]
            for blk in self.fusion_blocks:
                out.extend(blk.params_and_grads())
            out.extend(self.ln_fus.params_and_grads())
        out.extend(self.head.params_and_grads())
        return out


# ---------------------------------------------------------------------------
# Quick sanity & gradient check when run directly
# ---------------------------------------------------------------------------

def _finite_diff_check() -> None:
    rng = np.random.default_rng(0)
    model = GatedTransformerFusion(
        text_dim=8, text_len=3, img_dim=8, img_len=4, n_classes=3,
        seed=0, d_model=8, n_heads=2, d_ff=16, enc_layers=1, fusion_layers=1,
    )
    tx = rng.normal(size=(2, 3, 8)).astype(np.float32)
    ix = rng.normal(size=(2, 4, 8)).astype(np.float32)
    y = np.array([0, 2], dtype=np.int64)

    model.zero_grad()
    logits = model.forward(tx, ix)
    loss, dlogits = cross_entropy_loss(logits, y)
    model.backward(dlogits)

    eps = 1e-3
    checked = 0
    max_rel = 0.0
    for name, p, g in model.params_and_grads():
        if name not in ("f5.pt.W", "f5.gt.W", "f5.head.W", "f5.fus0.attn.qkv.W", "f5.txt.pos"):
            continue
        idx = tuple(0 for _ in p.shape)
        orig = float(p[idx])
        p[idx] = orig + eps
        l1, _ = cross_entropy_loss(model.forward(tx, ix), y)
        p[idx] = orig - eps
        l2, _ = cross_entropy_loss(model.forward(tx, ix), y)
        p[idx] = orig
        num_g = (l1 - l2) / (2.0 * eps)
        ana_g = float(g[idx])
        rel = abs(num_g - ana_g) / max(1e-5, abs(num_g) + abs(ana_g))
        max_rel = max(max_rel, rel)
        checked += 1
        print(f"grad_check {name}{idx}: analytical={ana_g:.6f} numerical={num_g:.6f} rel_err={rel:.2e}")
    print(f"Checked {checked} parameters; max_rel_err={max_rel:.2e}")


if __name__ == "__main__":
    _finite_diff_check()
