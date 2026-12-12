"""
UrbanPulse Phase 2C — Multilingual Speech Recognition Service (faster-whisper)
Supports Tamil ('ta') and English / South Asian English ('en') audio transcription
using locally cached pretrained faster-whisper weights (never trains/downloads on startup).
Validates audio formats, size limits, empty/silent audio, preserves original text,
and handles transcription errors cleanly without fabricating results.
"""

from __future__ import annotations

import io
import logging
import os
import re
import uuid
import wave
from typing import Any, Dict, Optional, Tuple

import numpy as np

logger = logging.getLogger("smart_city_ml.speech_service")

SERVICE_DIR = os.path.dirname(os.path.abspath(__file__))
ML_DIR = os.path.abspath(os.path.join(SERVICE_DIR, ".."))
REPO_ROOT = os.path.abspath(os.path.join(ML_DIR, ".."))

ALLOWED_AUDIO_EXTENSIONS = {".wav", ".webm", ".ogg", ".mp3", ".m4a", ".flac"}
MAX_AUDIO_BYTES = int(os.environ.get("MAX_AUDIO_BYTES", str(15 * 1024 * 1024)))
WHISPER_MODEL_SIZE = os.environ.get("WHISPER_MODEL_SIZE", "small")
SPEECH_MODEL_DIR = os.environ.get(
    "SPEECH_MODEL_DIR",
    os.path.abspath(os.path.join(ML_DIR, "models", "speech", f"faster-whisper-{WHISPER_MODEL_SIZE}")),
)

_whisper_state: Dict[str, Any] = {
    "model": None,
    "loaded": False,
    "modelSize": WHISPER_MODEL_SIZE,
    "modelDir": SPEECH_MODEL_DIR,
    "error": None,
}


def resolve_voice_storage_dir() -> str:
    env_dir = os.environ.get("VOICE_STORAGE_DIR", "").strip()
    if env_dir:
        path = env_dir if os.path.isabs(env_dir) else os.path.abspath(os.path.join(REPO_ROOT, env_dir))
    else:
        path = os.path.abspath(os.path.join(REPO_ROOT, "backend", "uploads", "complaints", "voice"))
    os.makedirs(path, exist_ok=True)
    return path


def load_whisper_model(model_dir: Optional[str] = None, allow_local_only: bool = True) -> Dict[str, Any]:
    target_dir = model_dir or os.environ.get("SPEECH_MODEL_DIR") or SPEECH_MODEL_DIR
    if not os.path.isabs(target_dir):
        target_dir = os.path.abspath(os.path.join(ML_DIR, target_dir))

    _whisper_state["modelDir"] = target_dir

    try:
        from faster_whisper import WhisperModel
    except Exception as exc:
        _whisper_state.update({"model": None, "loaded": False, "error": f"faster-whisper import error: {exc}"})
        return get_speech_status()

    model_bin = os.path.join(target_dir, "model.bin")
    model_source = target_dir if os.path.isfile(model_bin) else None
    if model_source is None and allow_local_only:
        err = (
            f"Local pretrained Whisper weights not found at {target_dir}. "
            "Run scripts/download_datasets.py --download-whisper to download weights once offline."
        )
        _whisper_state.update({"model": None, "loaded": False, "error": err})
        logger.warning(err)
        return get_speech_status()

    try:
        model = WhisperModel(
            model_source or WHISPER_MODEL_SIZE,
            device="cpu",
            compute_type=os.environ.get("WHISPER_COMPUTE_TYPE", "int8"),
            local_files_only=allow_local_only,
        )
        _whisper_state.update({"model": model, "loaded": True, "error": None})
        logger.info("Loaded faster-whisper (%s) from %s", WHISPER_MODEL_SIZE, model_source or WHISPER_MODEL_SIZE)
    except Exception as exc:
        _whisper_state.update({"model": None, "loaded": False, "error": f"Failed to load faster-whisper: {exc}"})
        logger.warning("faster-whisper load error: %s", exc)

    return get_speech_status()


def get_speech_status() -> Dict[str, Any]:
    return {
        "speechModelLoaded": bool(_whisper_state.get("loaded")),
        "asrEngine": f"faster-whisper-{WHISPER_MODEL_SIZE}" if _whisper_state.get("loaded") else None,
        "modelSize": _whisper_state.get("modelSize"),
        "modelDir": _whisper_state.get("modelDir"),
        "supportedLanguages": ["en", "ta"],
        "maxAudioBytes": MAX_AUDIO_BYTES,
        "error": _whisper_state.get("error"),
    }


def _check_magic_header(raw_bytes: bytes, ext: str) -> Tuple[bool, str]:
    if not raw_bytes or len(raw_bytes) < 12:
        return False, "Audio payload is empty or truncated."
    if ext == ".wav":
        return (raw_bytes[:4] == b"RIFF" and raw_bytes[8:12] == b"WAVE"), "Invalid WAV audio header."
    if ext == ".webm":
        return raw_bytes.startswith(b"\x1a\x45\xdf\xa3"), "Invalid WebM container header."
    if ext == ".ogg":
        return raw_bytes.startswith(b"OggS"), "Invalid Ogg container header."
    if ext == ".flac":
        return raw_bytes.startswith(b"fLaC"), "Invalid FLAC container header."
    if ext == ".mp3":
        return (raw_bytes.startswith(b"ID3") or (raw_bytes[0] == 0xFF and (raw_bytes[1] & 0xE0) == 0xE0)), "Invalid MP3 audio header."
    if ext == ".m4a":
        return (len(raw_bytes) >= 12 and raw_bytes[4:8] == b"ftyp"), "Invalid M4A/MP4 audio header."
    return False, f"Unsupported audio format '{ext}'."


def validate_audio_bytes(raw_bytes: bytes, filename: str) -> Dict[str, Any]:
    safe_name = os.path.basename(str(filename or "").strip())
    ext = os.path.splitext(safe_name)[1].lower()
    if ext not in ALLOWED_AUDIO_EXTENSIONS:
        return {
            "valid": False,
            "status": "UNSUPPORTED_FORMAT",
            "error": f"Unsupported audio format '{ext or 'unknown'}'. Allowed: {', '.join(sorted(ALLOWED_AUDIO_EXTENSIONS))}.",
        }
    if not raw_bytes:
        return {
            "valid": False,
            "status": "EMPTY_AUDIO",
            "error": "Uploaded audio file is empty (0 bytes).",
        }
    if len(raw_bytes) > MAX_AUDIO_BYTES:
        return {
            "valid": False,
            "status": "FILE_TOO_LARGE",
            "error": f"Audio file exceeds {MAX_AUDIO_BYTES // (1024 * 1024)} MB maximum limit.",
        }

    ok, msg = _check_magic_header(raw_bytes, ext)
    if not ok:
        return {"valid": False, "status": "INVALID_AUDIO", "error": msg}

    duration_sec = None
    if ext == ".wav":
        try:
            with wave.open(io.BytesIO(raw_bytes), "rb") as wf:
                frames = wf.getnframes()
                rate = wf.getframerate()
                sw = wf.getsampwidth()
                if frames <= 0 or rate <= 0:
                    return {"valid": False, "status": "EMPTY_AUDIO", "error": "WAV file has 0 audio frames."}
                duration_sec = round(frames / float(rate), 2)
                if duration_sec < 0.2:
                    return {"valid": False, "status": "EMPTY_AUDIO", "error": "Audio recording is shorter than 0.2s."}
                pcm = wf.readframes(frames)
                if sw == 2:
                    samples = np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768.0
                    if samples.size > 0 and float(np.sqrt(np.mean(samples ** 2))) < 1e-4:
                        return {"valid": False, "status": "SILENT_AUDIO", "error": "No acoustic energy detected in WAV recording."}
        except wave.Error as exc:
            return {"valid": False, "status": "INVALID_AUDIO", "error": f"Corrupt WAV file: {exc}"}

    return {"valid": True, "status": "VALID", "extension": ext, "sizeBytes": len(raw_bytes), "durationSeconds": duration_sec}


def _decode_wav_mono16k(file_path: str) -> Optional[np.ndarray]:
    """Fast in-process decode for 16 kHz mono 16-bit PCM WAV streams (skips PyAV overhead for live chunks)."""
    try:
        with wave.open(file_path, "rb") as wf:
            if wf.getnchannels() == 1 and wf.getsampwidth() == 2 and wf.getframerate() == 16000:
                pcm = wf.readframes(wf.getnframes())
                if pcm:
                    return np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768.0
    except Exception:
        return None
    return None


def transcribe_file(file_path: str, language: Optional[str] = None, realtime: bool = False) -> Dict[str, Any]:
    model = _whisper_state.get("model")
    if model is None:
        load_whisper_model()
        model = _whisper_state.get("model")
    if model is None:
        return {
            "transcription": "",
            "detectedLanguage": None,
            "processingStatus": "ASR_UNAVAILABLE",
            "error": _whisper_state.get("error") or "Whisper speech model is not loaded.",
        }

    lang_arg = None
    if language:
        low = str(language).strip().lower()
        if low.startswith("ta"):
            lang_arg = "ta"
        elif low.startswith("en"):
            lang_arg = "en"

    try:
        audio_input: Any = _decode_wav_mono16k(file_path) if realtime else None
        if audio_input is None:
            audio_input = file_path
        segments, info = model.transcribe(
            audio_input,
            language=lang_arg,
            beam_size=1 if realtime else 5,
            condition_on_previous_text=not realtime,
            vad_filter=True,
        )
        transcript = " ".join(seg.text.strip() for seg in segments if getattr(seg, "text", "").strip()).strip()
        detected = getattr(info, "language", None) or lang_arg
        lang_prob = round(float(getattr(info, "language_probability", 0.0)), 4)
        return {
            "transcription": transcript,
            "detectedLanguage": detected,
            "languageConfidence": lang_prob,
            "asrEngine": f"faster-whisper-{WHISPER_MODEL_SIZE}",
            "realtime": bool(realtime),
            "processingStatus": "COMPLETED" if transcript else "NO_SPEECH_DETECTED",
            "error": None if transcript else "No intelligible speech detected in audio.",
        }
    except Exception as exc:
        logger.warning("Whisper transcription failed for %s: %s", os.path.basename(file_path), exc)
        return {
            "transcription": "",
            "detectedLanguage": None,
            "processingStatus": "TRANSCRIPTION_FAILED",
            "error": f"Speech recognition failed: {exc}",
        }


def transcribe_audio_bytes(
    raw_bytes: bytes,
    filename: str,
    existing_text: str = "",
    language: Optional[str] = None,
    transcriber_fn=None,
    realtime: bool = False,
) -> Dict[str, Any]:
    existing_clean = str(existing_text or "").strip()
    validation = validate_audio_bytes(raw_bytes, filename)
    if not validation["valid"]:
        return {
            "transcription": "",
            "combinedText": existing_clean,
            "originalTextPreserved": True,
            "processingStatus": validation["status"],
            "detectedLanguage": None,
            "asrEngine": None,
            "durationSeconds": None,
            "error": validation["error"],
        }

    ext = validation["extension"]
    voice_dir = resolve_voice_storage_dir()
    controlled_name = f"voice_{uuid.uuid4().hex}{ext}"
    controlled_path = os.path.abspath(os.path.join(voice_dir, controlled_name))
    if not controlled_path.startswith(os.path.abspath(voice_dir) + os.sep):
        return {
            "transcription": "",
            "combinedText": existing_clean,
            "originalTextPreserved": True,
            "processingStatus": "STORAGE_ERROR",
            "error": "Invalid storage path.",
        }

    try:
        with open(controlled_path, "wb") as fp:
            fp.write(raw_bytes)
        if transcriber_fn:
            res = transcriber_fn(controlled_path, language)
        else:
            res = transcribe_file(controlled_path, language, realtime=realtime)
    finally:
        if os.environ.get("RETAIN_TRANSCRIBED_AUDIO", "false").lower() != "true":
            try:
                if os.path.exists(controlled_path):
                    os.remove(controlled_path)
            except OSError:
                pass

    transcript = re.sub(r"\s+", " ", str(res.get("transcription") or "")).strip()
    if res.get("processingStatus") != "COMPLETED" or not transcript:
        return {
            "transcription": "",
            "combinedText": existing_clean,
            "originalTextPreserved": True,
            "processingStatus": res.get("processingStatus", "TRANSCRIPTION_FAILED"),
            "detectedLanguage": res.get("detectedLanguage"),
            "asrEngine": res.get("asrEngine"),
            "durationSeconds": validation.get("durationSeconds"),
            "error": res.get("error") or "Transcription produced empty text.",
        }

    combined = (
        f"{existing_clean}\n{transcript}".strip()
        if existing_clean and transcript.lower() not in existing_clean.lower()
        else (existing_clean or transcript)
    )
    return {
        "transcription": transcript,
        "combinedText": combined,
        "originalTextPreserved": True,
        "processingStatus": "COMPLETED",
        "detectedLanguage": res.get("detectedLanguage"),
        "languageConfidence": res.get("languageConfidence"),
        "asrEngine": res.get("asrEngine"),
        "realtime": bool(realtime),
        "durationSeconds": validation.get("durationSeconds"),
        "error": None,
    }


# Load cached local weights on startup without network download
load_whisper_model(allow_local_only=True)
