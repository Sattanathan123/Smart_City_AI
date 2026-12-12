"""
UrbanPulse Phase 2C: Voice Speech-to-Text (ASR) & NLP Complaint Classification
- Evaluates & integrates Python ASR backends (faster-whisper -> openai-whisper -> SpeechRecognition)
  configured for Indian English (en / en-IN) without fabricating fake transcripts offline.
- Validates uploaded audio size, format/magic headers, and non-silent PCM WAV audio.
- Trains & loads a calibrated TF-IDF + LogisticRegression NLP classifier mapped to the
  5 exact UrbanPulse complaint categories:
    Road Damage, Water Leakage, Street Light Failure, Garbage Issue, Drainage Problem.
"""

from __future__ import annotations

import io
import logging
import os
import re
import tempfile
import uuid
import wave
from typing import Any, Dict, List, Optional, Tuple

import joblib
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline

logger = logging.getLogger("smart_city_ml.voice_nlp")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(BASE_DIR, ".."))

COMPLAINT_CATEGORIES: List[str] = [
    "Road Damage",
    "Water Leakage",
    "Street Light Failure",
    "Garbage Issue",
    "Drainage Problem",
]

ALLOWED_AUDIO_EXTENSIONS = {".wav", ".webm", ".ogg", ".mp3", ".m4a"}
MAX_AUDIO_BYTES = int(os.environ.get("MAX_AUDIO_BYTES", str(15 * 1024 * 1024)))
DEFAULT_CONFIDENCE_THRESHOLD = float(os.environ.get("NLP_CONFIDENCE_THRESHOLD", "0.55"))
DEFAULT_ASR_MODEL = os.environ.get("ASR_MODEL_NAME", "small")
DEFAULT_ASR_LANGUAGE = os.environ.get("ASR_LANGUAGE", "en")

DEFAULT_NLP_MODEL_DIR = os.path.abspath(
    os.path.join(REPO_ROOT, "smart_city_models", "NLP_Complaint_Classifier")
)
NLP_MODEL_FILENAME = "complaint_nlp_classifier.pkl"
NLP_MODEL_VERSION = 3

# Curated Indian-English civic grievance training corpus covering regional phrasing
TRAINING_SAMPLES: List[Tuple[str, str]] = [
    # Road Damage
    ("Huge pothole on main road near bus stand causing bike accidents", "Road Damage"),
    ("Asphalt road surface completely damaged and broken after rain", "Road Damage"),
    ("Deep crater in road carriageway vehicles getting stuck daily", "Road Damage"),
    ("Tar road peeling off and gravel scattered near signal junction", "Road Damage"),
    ("Broken footpath slab and damaged road shoulder outside school gate", "Road Damage"),
    ("Road caved in near flyover exit ramp heavy traffic jam", "Road Damage"),
    ("Uncovered manhole frame jutting out on arterial road dangerous for two wheelers", "Road Damage"),
    ("Speed breaker damaged with sharp concrete rods exposed on 2nd main road", "Road Damage"),
    ("Road widening trench left unfilled causing dust and bumpy ride", "Road Damage"),
    ("Cracks and severe road damage at market cross street", "Road Damage"),
    ("Patched road washed away creating muddy pits on street", "Road Damage"),
    ("Road median kerbs broken and highway approach road uneven near bus stand", "Road Damage"),
    ("Potholes filled with stones making main road risky during night", "Road Damage"),
    ("Concrete road slab settled and cracked near railway crossing", "Road Damage"),
    ("Road surface crater full of mud and gravel damaging scooters", "Road Damage"),

    # Water Leakage
    ("Main drinking water pipeline burst flooding the street since morning", "Water Leakage"),
    ("Metro water pipe leaking continuously near bus stand wasting thousands of litres", "Water Leakage"),
    ("Underground water supply valve leaking near house number 42", "Water Leakage"),
    ("Tap water pipe joint broken and clean water gushing onto footpath", "Water Leakage"),
    ("Municipal overhead water tank overflowing nonstop whole night", "Water Leakage"),
    ("Contaminated muddy drinking water coming through leaking service pipe", "Water Leakage"),
    ("Low water pressure because feeder water main is leaking at 2nd cross street", "Water Leakage"),
    ("Public water fountain tap broken water flowing continuously", "Water Leakage"),
    ("Distribution water pipeline crack near temple street causing water wastage", "Water Leakage"),
    ("Water board main line leakage forming pond outside gate", "Water Leakage"),
    ("Service line water leak spraying near electric meter box", "Water Leakage"),
    ("Broken sluice valve in water chamber wasting potable water", "Water Leakage"),
    ("Water supply pipe ruptured during digging work street flooded with clean water", "Water Leakage"),
    ("Continuous dripping and leakage from street water hydrant pipe", "Water Leakage"),
    ("Drinking water pipeline broken and leaking heavily near bus stand since morning", "Water Leakage"),

    # Street Light Failure
    ("Street lights not glowing in our entire colony for three days", "Street Light Failure"),
    ("Multiple LED street light poles fused near sector 4 park total darkness", "Street Light Failure"),
    ("High mast lamp at junction is switched off creating dark blind spot", "Street Light Failure"),
    ("Street lamp flickering and electric pole sparks during evening rain", "Street Light Failure"),
    ("Broken street light bracket hanging dangerously on feeder road", "Street Light Failure"),
    ("Timer switch failure street lights staying off all night on 5th cross street", "Street Light Failure"),
    ("Dark stretch near women hostel no street lighting working", "Street Light Failure"),
    ("Solar street light battery dead lamp not turning on after sunset", "Street Light Failure"),
    ("Streetlight bulb dead outside hospital entrance very unsafe at night", "Street Light Failure"),
    ("Overhead street lighting cable snapped leaving avenue completely dark", "Street Light Failure"),
    ("Five consecutive LED street lamps dead on ring road service lane", "Street Light Failure"),
    ("Street light pole wiring short circuit and tripping every evening", "Street Light Failure"),
    ("Lamp post light is dim and dead near bus stop shelter", "Street Light Failure"),
    ("Automatic street light feeder pillar box faulty lights not glowing", "Street Light Failure"),

    # Garbage Issue
    ("Garbage bin overflowing near commercial market foul smell spreading", "Garbage Issue"),
    ("Municipal garbage lorry has not collected trash for four days", "Garbage Issue"),
    ("Huge pile of uncollected household waste dumped at street corner", "Garbage Issue"),
    ("Stray dogs tearing plastic garbage bags scattered all over lane", "Garbage Issue"),
    ("Dustbin broken and overflowing solid waste attracting flies and mosquitoes", "Garbage Issue"),
    ("Rotting vegetable and food waste dumped outside apartment gate", "Garbage Issue"),
    ("Conservancy workers did not clear rubbish heap near temple road", "Garbage Issue"),
    ("Dry and wet waste bins overflowing foul odour unbearable for residents", "Garbage Issue"),
    ("Illegal construction debris and plastic trash dumped on vacant plot", "Garbage Issue"),
    ("Open garbage dump burning toxic smoke irritating neighborhood", "Garbage Issue"),
    ("Compactor bin overflowing on main bazaar road needs immediate clearance", "Garbage Issue"),
    ("Door to door waste collection missed for a week bins full", "Garbage Issue"),
    ("Litter and municipal rubbish piled near school boundary wall", "Garbage Issue"),
    ("Overflowing trash container stinking badly near bus stand", "Garbage Issue"),

    # Drainage Problem
    ("Stormwater drain clogged with silt rainwater stagnating on road", "Drainage Problem"),
    ("Open sewage gutter overflowing foul black water entering houses", "Drainage Problem"),
    ("Underground sewer line blocked and sewage backing up in bathroom", "Drainage Problem"),
    ("Drainage manhole overflowing dirty drain water flooding street", "Drainage Problem"),
    ("Choked culvert drain causing knee deep waterlogging after short rain", "Drainage Problem"),
    ("Broken drainage slab and clogged storm water channel near bus depot", "Drainage Problem"),
    ("Septic sewage water stagnant in side lane breeding mosquitoes", "Drainage Problem"),
    ("Rainwater drain blocked with plastic waste water cannot flow", "Drainage Problem"),
    ("Drainage chamber choked emitting severe sewer stench across colony", "Drainage Problem"),
    ("Desilting not done storm drain overflowing during monsoon shower", "Drainage Problem"),
    ("Sewage drain pipe leaking dirty grey water across pedestrian crossing", "Drainage Problem"),
    ("Blocked underground UGD drainage line spilling raw sewage onto road", "Drainage Problem"),
    ("Roadside open drain choked and overflowing near vegetable market", "Drainage Problem"),
    ("Flooded junction due to clogged stormwater drainage grille", "Drainage Problem"),
]

_asr_model_cache: Dict[str, Any] = {}
_nlp_pipeline: Optional[Pipeline] = None
_nlp_status: Dict[str, Any] = {
    "nlpClassifierLoaded": False,
    "nlpModelPath": None,
    "categories": list(COMPLAINT_CATEGORIES),
    "confidenceThreshold": DEFAULT_CONFIDENCE_THRESHOLD,
}


def resolve_voice_storage_dir() -> str:
    env_dir = os.environ.get("VOICE_STORAGE_DIR", "").strip()
    if env_dir:
        path = env_dir if os.path.isabs(env_dir) else os.path.abspath(os.path.join(REPO_ROOT, env_dir))
    else:
        path = os.path.abspath(os.path.join(REPO_ROOT, "backend", "uploads", "complaints", "voice"))
    os.makedirs(path, exist_ok=True)
    return path


def resolve_nlp_model_path(model_dir: Optional[str] = None) -> str:
    target_dir = (
        model_dir
        or os.environ.get("NLP_MODEL_DIR", "").strip()
        or DEFAULT_NLP_MODEL_DIR
    )
    if not os.path.isabs(target_dir):
        target_dir = os.path.abspath(os.path.join(REPO_ROOT, target_dir))
    return os.path.join(target_dir, NLP_MODEL_FILENAME)


def detect_asr_capability() -> Dict[str, Any]:
    for module_name in ("faster_whisper", "whisper", "speech_recognition"):
        try:
            __import__(module_name)
            return {
                "available": True,
                "engine": module_name,
                "language": DEFAULT_ASR_LANGUAGE,
            }
        except ImportError:
            continue
    return {
        "available": False,
        "engine": None,
        "language": DEFAULT_ASR_LANGUAGE,
        "reason": "No offline ASR engine (faster-whisper / openai-whisper / speech_recognition) is installed in the Python environment.",
    }


def train_complaint_nlp_pipeline() -> Pipeline:
    texts = [text for text, _ in TRAINING_SAMPLES]
    labels = [label for _, label in TRAINING_SAMPLES]
    pipeline = Pipeline([
        (
            "tfidf",
            TfidfVectorizer(
                lowercase=True,
                stop_words="english",
                ngram_range=(1, 2),
                sublinear_tf=True,
                token_pattern=r"(?u)\b[a-zA-Z0-9]{2,}\b",
            ),
        ),
        (
            "clf",
            LogisticRegression(
                max_iter=1000,
                C=20.0,
                class_weight="balanced",
                random_state=42,
            ),
        ),
    ])
    pipeline.fit(texts, labels)
    return pipeline


def load_or_train_nlp_classifier(model_dir: Optional[str] = None, force_retrain: bool = False) -> Dict[str, Any]:
    global _nlp_pipeline, _nlp_status
    model_path = resolve_nlp_model_path(model_dir)
    os.makedirs(os.path.dirname(model_path), exist_ok=True)

    loaded_from_disk = False
    error = None

    if not force_retrain and os.path.isfile(model_path):
        try:
            loaded_obj = joblib.load(model_path)
            if isinstance(loaded_obj, dict) and loaded_obj.get("version") == NLP_MODEL_VERSION:
                candidate = loaded_obj.get("pipeline")
            else:
                candidate = None
            if candidate is not None and hasattr(candidate, "predict_proba") and list(candidate.classes_) == sorted(COMPLAINT_CATEGORIES):
                _nlp_pipeline = candidate
                loaded_from_disk = True
        except Exception as exc:
            error = f"Failed to load persisted NLP model: {exc}"

    if _nlp_pipeline is None or force_retrain:
        _nlp_pipeline = train_complaint_nlp_pipeline()
        joblib.dump({"version": NLP_MODEL_VERSION, "pipeline": _nlp_pipeline}, model_path)
        logger.info("Trained and persisted TF-IDF complaint NLP classifier (v%d) to %s", NLP_MODEL_VERSION, model_path)
    else:
        logger.info("Loaded persisted TF-IDF complaint NLP classifier (v%d) from %s", NLP_MODEL_VERSION, model_path)

    _nlp_status = {
        "nlpClassifierLoaded": _nlp_pipeline is not None,
        "nlpModelPath": model_path,
        "nlpLoadedFromDisk": loaded_from_disk,
        "categories": list(COMPLAINT_CATEGORIES),
        "confidenceThreshold": DEFAULT_CONFIDENCE_THRESHOLD,
        "error": error,
    }
    return dict(_nlp_status)


def get_voice_nlp_health() -> Dict[str, Any]:
    asr = detect_asr_capability()
    return {
        **_nlp_status,
        "asrAvailable": asr["available"],
        "asrEngine": asr.get("engine"),
        "asrLanguage": asr.get("language"),
        "maxAudioBytes": MAX_AUDIO_BYTES,
    }


def classify_complaint_text(text: str, threshold: Optional[float] = None) -> Dict[str, Any]:
    global _nlp_pipeline
    if _nlp_pipeline is None:
        load_or_train_nlp_classifier()

    clean_text = re.sub(r"\s+", " ", str(text or "")).strip()
    conf_threshold = (
        float(threshold)
        if threshold is not None
        else DEFAULT_CONFIDENCE_THRESHOLD
    )
    conf_threshold = min(0.95, max(0.1, conf_threshold))

    if len(clean_text) < 4:
        return {
            "text": clean_text,
            "predictedCategory": None,
            "suggestedCategory": None,
            "confidence": 0.0,
            "threshold": conf_threshold,
            "lowConfidence": True,
            "requiresManualSelection": True,
            "processingStatus": "EMPTY_OR_TOO_SHORT",
            "probabilities": {cat: 0.0 for cat in COMPLAINT_CATEGORIES},
            "usingTrainedModel": True,
            "algorithm": "TFIDF_LOGISTIC_REGRESSION",
            "message": "Complaint text is too short to classify automatically. Please describe the issue or select a category manually.",
        }

    # Verify at least one domain-relevant alphanumeric token exists beyond stopwords
    vectorizer = _nlp_pipeline.named_steps["tfidf"]
    tfidf_vec = vectorizer.transform([clean_text])
    vocab_hits = int(tfidf_vec.nnz)

    probs_arr = _nlp_pipeline.predict_proba([clean_text])[0]
    classes = list(_nlp_pipeline.classes_)
    prob_map = {
        cls_name: round(float(prob_val), 4)
        for cls_name, prob_val in sorted(zip(classes, probs_arr), key=lambda kv: -kv[1])
    }
    best_cat, best_prob = next(iter(prob_map.items()))

    # If no known vocabulary token matched, force zero-confidence manual selection
    if vocab_hits == 0:
        best_prob = 0.0

    low_confidence = bool(best_prob < conf_threshold or vocab_hits == 0)
    return {
        "text": clean_text,
        "predictedCategory": None if low_confidence else best_cat,
        "suggestedCategory": None if vocab_hits == 0 else best_cat,
        "confidence": round(float(best_prob), 4),
        "threshold": round(conf_threshold, 4),
        "lowConfidence": low_confidence,
        "requiresManualSelection": low_confidence,
        "matchedVocabularyTerms": vocab_hits,
        "processingStatus": "LOW_CONFIDENCE_MANUAL_REQUIRED" if low_confidence else "CLASSIFIED",
        "probabilities": prob_map,
        "usingTrainedModel": True,
        "algorithm": "TFIDF_LOGISTIC_REGRESSION",
        "message": (
            f"Low confidence ({round(best_prob * 100, 1)}% < {round(conf_threshold * 100, 1)}%). Please select the category manually."
            if low_confidence
            else f"Classified as '{best_cat}' with {round(best_prob * 100, 1)}% confidence."
        ),
    }


def _check_audio_magic_bytes(raw_bytes: bytes, ext: str) -> Tuple[bool, str]:
    if not raw_bytes:
        return False, "Audio recording is empty (0 bytes)."
    if len(raw_bytes) < 16:
        return False, "Audio payload is too small or truncated to be a valid recording."

    if ext == ".wav":
        if not (raw_bytes[:4] == b"RIFF" and raw_bytes[8:12] == b"WAVE"):
            return False, "Invalid WAV audio header."
        return True, "ok"
    if ext == ".webm":
        if not raw_bytes.startswith(b"\x1a\x45\xdf\xa3"):
            return False, "Invalid WebM audio container header."
        return True, "ok"
    if ext == ".ogg":
        if not raw_bytes.startswith(b"OggS"):
            return False, "Invalid Ogg audio container header."
        return True, "ok"
    if ext == ".mp3":
        if not (raw_bytes.startswith(b"ID3") or (raw_bytes[0] == 0xFF and (raw_bytes[1] & 0xE0) == 0xE0)):
            return False, "Invalid MP3 audio header."
        return True, "ok"
    if ext == ".m4a":
        if len(raw_bytes) < 12 or raw_bytes[4:8] != b"ftyp":
            return False, "Invalid M4A/MP4 audio container header."
        return True, "ok"
    return False, f"Unsupported audio format '{ext}'."


def validate_audio_bytes(raw_bytes: bytes, filename: str) -> Dict[str, Any]:
    safe_name = os.path.basename(str(filename or "").strip())
    ext = os.path.splitext(safe_name)[1].lower()
    if ext not in ALLOWED_AUDIO_EXTENSIONS:
        return {
            "valid": False,
            "status": "UNSUPPORTED_FORMAT",
            "error": f"Unsupported audio format '{ext or 'unknown'}'. Allowed formats: {', '.join(sorted(ALLOWED_AUDIO_EXTENSIONS))}.",
        }

    if raw_bytes is None or len(raw_bytes) == 0:
        return {
            "valid": False,
            "status": "EMPTY_AUDIO",
            "error": "Recorded audio file is empty. Please record your complaint before transcribing.",
        }

    if len(raw_bytes) > MAX_AUDIO_BYTES:
        return {
            "valid": False,
            "status": "FILE_TOO_LARGE",
            "error": f"Audio file exceeds maximum allowed size ({MAX_AUDIO_BYTES // (1024 * 1024)} MB).",
        }

    magic_ok, magic_msg = _check_audio_magic_bytes(raw_bytes, ext)
    if not magic_ok:
        return {
            "valid": False,
            "status": "INVALID_AUDIO",
            "error": magic_msg,
        }

    duration_seconds = None
    if ext == ".wav":
        try:
            with wave.open(io.BytesIO(raw_bytes), "rb") as wf:
                frames = wf.getnframes()
                rate = wf.getframerate()
                channels = wf.getnchannels()
                sampwidth = wf.getsampwidth()
                if frames <= 0 or rate <= 0:
                    return {
                        "valid": False,
                        "status": "EMPTY_AUDIO",
                        "error": "WAV recording contains zero audio frames.",
                    }
                duration_seconds = round(frames / float(rate), 2)
                if duration_seconds < 0.2:
                    return {
                        "valid": False,
                        "status": "EMPTY_AUDIO",
                        "error": "Recording is too short (< 0.2s). Please speak clearly and record again.",
                    }
                pcm_bytes = wf.readframes(frames)
                if sampwidth == 2:
                    samples = np.frombuffer(pcm_bytes, dtype=np.int16).astype(np.float32) / 32768.0
                elif sampwidth == 1:
                    samples = (np.frombuffer(pcm_bytes, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
                elif sampwidth == 4:
                    samples = np.frombuffer(pcm_bytes, dtype=np.int32).astype(np.float32) / 2147483648.0
                else:
                    samples = None
                if samples is not None and channels > 0 and samples.size > 0:
                    rms = float(np.sqrt(np.mean(samples ** 2)))
                    if rms < 1e-4:
                        return {
                            "valid": False,
                            "status": "SILENT_AUDIO",
                            "error": "No speech or sound energy detected in recording (silent audio). Please check your microphone.",
                        }
        except wave.Error as exc:
            return {
                "valid": False,
                "status": "INVALID_AUDIO",
                "error": f"Corrupt WAV recording: {exc}",
            }

    return {
        "valid": True,
        "status": "VALID",
        "extension": ext,
        "sizeBytes": len(raw_bytes),
        "durationSeconds": duration_seconds,
    }


def _transcribe_with_installed_asr(file_path: str, language: str = DEFAULT_ASR_LANGUAGE) -> Tuple[Optional[str], Optional[str], Optional[str]]:
    """
    Runs the best installed Python ASR backend.
    Priority: faster-whisper -> openai-whisper -> speech_recognition.
    Returns (transcription, engine_name, error_message).
    """
    lang_code = "en" if str(language).lower().startswith("en") else str(language or "en")

    # 1. faster-whisper (recommended offline/Indian English CTranslate2 backend)
    try:
        from faster_whisper import WhisperModel
        model = _asr_model_cache.get("faster_whisper")
        if model is None:
            model = WhisperModel(DEFAULT_ASR_MODEL, device="cpu", compute_type="int8")
            _asr_model_cache["faster_whisper"] = model
        segments, _info = model.transcribe(file_path, language=lang_code, vad_filter=True)
        transcript = " ".join(seg.text.strip() for seg in segments if getattr(seg, "text", "").strip()).strip()
        return transcript, f"faster-whisper ({DEFAULT_ASR_MODEL}, {language})", None
    except ImportError:
        pass
    except Exception as exc:
        return None, "faster-whisper", f"faster-whisper transcription failed: {exc}"

    # 2. openai-whisper
    try:
        import whisper
        model = _asr_model_cache.get("openai_whisper")
        if model is None:
            model = whisper.load_model(DEFAULT_ASR_MODEL)
            _asr_model_cache["openai_whisper"] = model
        result = model.transcribe(file_path, language=lang_code, fp16=False)
        transcript = str(result.get("text", "")).strip()
        return transcript, f"openai-whisper ({DEFAULT_ASR_MODEL}, {language})", None
    except ImportError:
        pass
    except Exception as exc:
        return None, "openai-whisper", f"openai-whisper transcription failed: {exc}"

    # 3. SpeechRecognition (for PCM WAV)
    try:
        import speech_recognition as sr
        recognizer = sr.Recognizer()
        with sr.AudioFile(file_path) as source:
            audio_data = recognizer.record(source)
        # Prefer offline PocketSphinx if installed, otherwise recognize_google en-IN
        if hasattr(recognizer, "recognize_sphinx"):
            try:
                transcript = recognizer.recognize_sphinx(audio_data)
                return transcript.strip(), "speech_recognition (pocketsphinx)", None
            except Exception:
                pass
        transcript = recognizer.recognize_google(audio_data, language="en-IN")
        return transcript.strip(), "speech_recognition (google en-IN)", None
    except ImportError:
        pass
    except Exception as exc:
        return None, "speech_recognition", f"SpeechRecognition transcription failed: {exc}"

    return (
        None,
        None,
        "No Python ASR backend (faster-whisper / openai-whisper / speech_recognition) is installed on this server.",
    )


def transcribe_audio_bytes(
    raw_bytes: bytes,
    filename: str,
    existing_text: str = "",
    language: str = "en-IN",
    transcribe_fn=None,
) -> Dict[str, Any]:
    existing_clean = str(existing_text or "").strip()
    validation = validate_audio_bytes(raw_bytes, filename)
    if not validation["valid"]:
        return {
            "transcription": "",
            "combinedText": existing_clean,
            "originalTextPreserved": True,
            "processingStatus": validation["status"],
            "asrEngine": None,
            "language": language,
            "durationSeconds": None,
            "error": validation["error"],
            "classification": None,
        }

    ext = validation["extension"]
    voice_dir = resolve_voice_storage_dir()
    controlled_name = f"voice_{uuid.uuid4().hex}{ext}"
    controlled_path = os.path.abspath(os.path.join(voice_dir, controlled_name))
    # Defense-in-depth path containment check
    if not controlled_path.startswith(os.path.abspath(voice_dir) + os.sep):
        return {
            "transcription": "",
            "combinedText": existing_clean,
            "originalTextPreserved": True,
            "processingStatus": "STORAGE_ERROR",
            "error": "Invalid storage path.",
            "classification": None,
        }

    engine_fn = transcribe_fn or _transcribe_with_installed_asr
    transcript = None
    asr_engine = None
    asr_error = None

    try:
        with open(controlled_path, "wb") as fp:
            fp.write(raw_bytes)
        transcript, asr_engine, asr_error = engine_fn(controlled_path, language)
    except Exception as exc:
        asr_error = f"Audio transcription error: {exc}"
    finally:
        # Remove transient staged audio immediately unless configured to retain
        if os.environ.get("RETAIN_TRANSCRIBED_AUDIO", "false").lower() != "true":
            try:
                if os.path.exists(controlled_path):
                    os.remove(controlled_path)
            except OSError:
                pass

    if asr_error or transcript is None:
        status = "ASR_UNAVAILABLE" if asr_engine is None else "TRANSCRIPTION_FAILED"
        return {
            "transcription": "",
            "combinedText": existing_clean,
            "originalTextPreserved": True,
            "processingStatus": status,
            "asrEngine": asr_engine,
            "language": language,
            "durationSeconds": validation.get("durationSeconds"),
            "error": asr_error or "Transcription returned no result.",
            "classification": classify_complaint_text(existing_clean) if existing_clean else None,
        }

    clean_transcript = re.sub(r"\s+", " ", str(transcript)).strip()
    if not clean_transcript:
        return {
            "transcription": "",
            "combinedText": existing_clean,
            "originalTextPreserved": True,
            "processingStatus": "NO_SPEECH_DETECTED",
            "asrEngine": asr_engine,
            "language": language,
            "durationSeconds": validation.get("durationSeconds"),
            "error": "Speech-to-text could not detect intelligible words in the recording. Please review or type your complaint manually.",
            "classification": classify_complaint_text(existing_clean) if existing_clean else None,
        }

    combined = (
        f"{existing_clean}\n{clean_transcript}".strip()
        if existing_clean and clean_transcript.lower() not in existing_clean.lower()
        else (existing_clean or clean_transcript)
    )
    classification = classify_complaint_text(combined)

    return {
        "transcription": clean_transcript,
        "combinedText": combined,
        "originalTextPreserved": True,
        "processingStatus": "COMPLETED",
        "asrEngine": asr_engine,
        "language": language,
        "durationSeconds": validation.get("durationSeconds"),
        "error": None,
        "classification": classification,
    }


# Initialize NLP classifier cleanly on module import
load_or_train_nlp_classifier()
