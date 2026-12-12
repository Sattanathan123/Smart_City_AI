"""
UrbanPulse Phase 2C — Multilingual NLP Complaint Classifier Service
Loads the trained multilingual TF-IDF + LogisticRegression artifact from ML/models/nlp/,
detects Tamil / Tanglish / Tamil-English mixed / English input, and applies the
validation-calibrated confidence threshold for automatic vs manual category selection.
"""

from __future__ import annotations

import json
import logging
import os
import re
import unicodedata
from typing import Any, Dict, Optional

import joblib

logger = logging.getLogger("smart_city_ml.complaint_classifier")

SERVICE_DIR = os.path.dirname(os.path.abspath(__file__))
ML_DIR = os.path.abspath(os.path.join(SERVICE_DIR, ".."))
DEFAULT_NLP_DIR = os.path.abspath(os.path.join(ML_DIR, "models", "nlp"))
MAPPING_PATH = os.path.abspath(os.path.join(ML_DIR, "datasets", "metadata", "category_mapping.json"))

TANGLISH_HINTS = {
    "iruku", "irukku", "illai", "illa", "varala", "odanjiruku", "odanchu",
    "romba", "enga", "theriyala", "eppo", "sari", "pannunga", "valiyuthu",
    "kuppai", "thanni", "thanir", "saalai", "saalaiyil", "kuzhi", "eriyala",
    "vilakku", "sakadai", "oorudhu", "adhigam", "konjam", "inga",
}

_bundle: Dict[str, Any] = {
    "model": None,
    "vectorizer": None,
    "metadata": {},
    "loaded": False,
    "error": None,
}


def resolve_nlp_dir(explicit_dir: Optional[str] = None) -> str:
    raw = (explicit_dir or os.environ.get("NLP_MODEL_DIR", "").strip() or DEFAULT_NLP_DIR)
    if not os.path.isabs(raw):
        raw = os.path.abspath(os.path.join(ML_DIR, raw))
    return raw


def load_nlp_artifacts(nlp_dir: Optional[str] = None) -> Dict[str, Any]:
    target_dir = resolve_nlp_dir(nlp_dir)
    model_path = os.path.join(target_dir, "best_complaint_classifier.joblib")
    vec_path = os.path.join(target_dir, "multilingual_tfidf_vectorizer.joblib")
    meta_path = os.path.join(target_dir, "classifier_metadata.json")

    if not (os.path.isfile(model_path) and os.path.isfile(vec_path) and os.path.isfile(meta_path)):
        err = f"Trained NLP artifacts not found under {target_dir}. Run scripts/train_complaint_classifier.py first."
        _bundle.update({"model": None, "vectorizer": None, "metadata": {}, "loaded": False, "error": err})
        logger.warning(err)
        return get_classifier_status()

    try:
        model = joblib.load(model_path)
        vectorizer = joblib.load(vec_path)
        with open(meta_path, "r", encoding="utf-8") as fp:
            metadata = json.load(fp)
        _bundle.update({
            "model": model,
            "vectorizer": vectorizer,
            "metadata": metadata,
            "loaded": True,
            "error": None,
        })
        logger.info("Loaded multilingual NLP classifier '%s' from %s", metadata.get("selected_model"), target_dir)
    except Exception as exc:
        _bundle.update({"model": None, "vectorizer": None, "metadata": {}, "loaded": False, "error": str(exc)})
        logger.error("Failed to load NLP classifier artifacts: %s", exc)

    return get_classifier_status()


def get_classifier_status() -> Dict[str, Any]:
    meta = _bundle.get("metadata") or {}
    return {
        "nlpModelLoaded": bool(_bundle.get("loaded")),
        "selectedModel": meta.get("selected_model"),
        "modelVersion": meta.get("model_version", "urbanpulse-nlp-v1"),
        "confidenceThreshold": float(os.environ.get("NLP_CONFIDENCE_THRESHOLD") or meta.get("recommended_threshold", 0.50)),
        "categories": meta.get("classes", []),
        "error": _bundle.get("error"),
    }


def detect_complaint_language(text: str) -> str:
    if not text:
        return "unknown"
    has_tamil = bool(re.search(r"[\u0B80-\u0BFF]", text))
    words = set(re.findall(r"[a-zA-Z]+", text.lower()))
    has_tanglish = bool(words & TANGLISH_HINTS)
    has_latin = bool(words)
    if has_tamil and has_latin:
        return "tamil-en-mixed"
    if has_tamil:
        return "ta"
    if has_tanglish:
        return "tanglish"
    return "en"


def normalize_input_text(text: Any) -> str:
    if text is None:
        return ""
    s = unicodedata.normalize("NFC", str(text))
    return re.sub(r"\s+", " ", s).strip()


def predict_complaint_category(text: str, threshold: Optional[float] = None) -> Dict[str, Any]:
    if not _bundle.get("loaded"):
        load_nlp_artifacts()

    clean_text = normalize_input_text(text)
    meta = _bundle.get("metadata") or {}
    default_thr = float(os.environ.get("NLP_CONFIDENCE_THRESHOLD") or meta.get("recommended_threshold", 0.50))
    eff_thr = min(0.95, max(0.10, float(threshold) if threshold is not None else default_thr))
    language = detect_complaint_language(clean_text)
    model_version = meta.get("model_version", "urbanpulse-nlp-v1")

    if len(clean_text) < 3:
        return {
            "text": clean_text,
            "predicted_category": None,
            "predictedCategory": None,
            "suggested_category": None,
            "suggestedCategory": None,
            "confidence": 0.0,
            "threshold": eff_thr,
            "requires_manual_selection": True,
            "requiresManualSelection": True,
            "lowConfidence": True,
            "language": language,
            "model_version": model_version,
            "usingTrainedModel": bool(_bundle.get("loaded")),
            "probabilities": {},
            "processingStatus": "EMPTY_OR_TOO_SHORT",
            "message": "Complaint text is too short or empty. Please describe the issue or select category manually.",
        }

    if not _bundle.get("loaded") or _bundle.get("model") is None or _bundle.get("vectorizer") is None:
        return {
            "text": clean_text,
            "predicted_category": None,
            "predictedCategory": None,
            "suggested_category": None,
            "suggestedCategory": None,
            "confidence": 0.0,
            "threshold": eff_thr,
            "requires_manual_selection": True,
            "requiresManualSelection": True,
            "lowConfidence": True,
            "language": language,
            "model_version": model_version,
            "usingTrainedModel": False,
            "probabilities": {},
            "processingStatus": "NLP_MODEL_UNAVAILABLE",
            "message": "Trained NLP model is unavailable. Please select the complaint category manually.",
        }

    vectorizer = _bundle["vectorizer"]
    model = _bundle["model"]
    vec = vectorizer.transform([clean_text])
    nnz_terms = int(vec.nnz)

    probs = model.predict_proba(vec)[0]
    classes = list(model.classes_)
    prob_map = {
        cls_name: round(float(prob_val), 4)
        for cls_name, prob_val in sorted(zip(classes, probs), key=lambda kv: -kv[1])
    }
    best_cat, best_prob = next(iter(prob_map.items()))

    if nnz_terms <= 1 and best_prob < 0.70:
        # Very sparse out-of-vocabulary input should trigger manual confirmation
        best_prob = min(best_prob, eff_thr - 0.05)

    requires_manual = bool(nnz_terms == 0 or best_prob < eff_thr)
    predicted = None if requires_manual else best_cat

    return {
        "text": clean_text,
        "predicted_category": predicted,
        "predictedCategory": predicted,
        "suggested_category": None if nnz_terms == 0 else best_cat,
        "suggestedCategory": None if nnz_terms == 0 else best_cat,
        "confidence": round(float(best_prob), 4),
        "threshold": round(float(eff_thr), 4),
        "requires_manual_selection": requires_manual,
        "requiresManualSelection": requires_manual,
        "lowConfidence": requires_manual,
        "language": language,
        "model_version": model_version,
        "selectedModel": meta.get("selected_model"),
        "usingTrainedModel": True,
        "matchedFeatures": nnz_terms,
        "probabilities": prob_map,
        "processingStatus": "LOW_CONFIDENCE_MANUAL_REQUIRED" if requires_manual else "CLASSIFIED",
        "message": (
            f"Low confidence ({round(best_prob * 100, 1)}% < {round(eff_thr * 100, 1)}%). Please select category manually."
            if requires_manual
            else f"Classified as '{best_cat}' ({round(best_prob * 100, 1)}% confidence)."
        ),
    }


# Load pre-trained NLP artifacts at module import (never retrain on startup)
load_nlp_artifacts()
