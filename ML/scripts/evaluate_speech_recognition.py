"""
UrbanPulse Phase 2C — Speech Recognition Evaluation Script
Evaluates pretrained faster-whisper (multilingual small model) separately on:
  - Common Voice Tamil (ML/datasets/raw/common_voice_tamil/)
  - Common Voice South Asian English (ML/datasets/raw/common_voice_south_asian_english/)

Never mixes Tamil and English WER into a single metric, and never fabricates Common Voice files
or WER numbers if the Mozilla Data Collective archives are not yet downloaded locally.
"""

from __future__ import annotations

import csv
import json
import os
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ML_DIR = os.path.abspath(os.path.join(SCRIPT_DIR, ".."))
if ML_DIR not in sys.path:
    sys.path.insert(0, ML_DIR)

from services.speech_service import load_whisper_model, transcribe_file

RAW_DIR = os.path.join(ML_DIR, "datasets", "raw")
META_DIR = os.path.join(ML_DIR, "datasets", "metadata")


def _find_cv_split(base_dir: str) -> tuple[str | None, str | None]:
    for root, _, files in os.walk(base_dir):
        for target_tsv in ("test.tsv", "validated.tsv"):
            if target_tsv in files:
                clips_dir = os.path.join(root, "clips")
                if os.path.isdir(clips_dir):
                    return os.path.join(root, target_tsv), clips_dir
    return None, None


def evaluate_common_voice_subset(subset_name: str, folder: str, language: str, max_samples: int = 100) -> dict:
    base_dir = os.path.join(RAW_DIR, folder)
    tsv_path, clips_dir = _find_cv_split(base_dir)
    if not tsv_path or not clips_dir:
        return {
            "subset": subset_name,
            "language": language,
            "status": "DATASET_NOT_AVAILABLE",
            "evaluated_samples": 0,
            "failed_transcriptions": 0,
            "wer": None,
            "reason": (
                f"No Common Voice test.tsv / validated.tsv + clips/ directory found under {base_dir}. "
                "Mozilla Data Collective requires authenticated manual browser download."
            ),
        }

    from jiwer import wer as compute_wer

    refs: list[str] = []
    hyps: list[str] = []
    failed = 0
    evaluated = 0

    with open(tsv_path, "r", encoding="utf-8") as fp:
        reader = csv.DictReader(fp, delimiter="\t")
        for row in reader:
            if evaluated + failed >= max_samples:
                break
            clip_name = row.get("path")
            sentence = (row.get("sentence") or "").strip()
            if not clip_name or not sentence:
                continue
            clip_path = os.path.join(clips_dir, clip_name)
            if not os.path.isfile(clip_path):
                continue

            res = transcribe_file(clip_path, language=language)
            if res.get("processingStatus") == "COMPLETED" and res.get("transcription"):
                refs.append(sentence.lower())
                hyps.append(res["transcription"].strip().lower())
                evaluated += 1
            else:
                failed += 1

    wer_score = round(float(compute_wer(refs, hyps)), 4) if refs else None
    return {
        "subset": subset_name,
        "language": language,
        "status": "EVALUATED" if refs else "NO_VALID_SAMPLES",
        "tsv_used": tsv_path,
        "evaluated_samples": evaluated,
        "failed_transcriptions": failed,
        "wer": wer_score,
    }


def main():
    model_status = load_whisper_model()
    tamil_eval = evaluate_common_voice_subset("Common Voice Tamil", "common_voice_tamil", "ta")
    english_eval = evaluate_common_voice_subset("Common Voice South Asian English", "common_voice_south_asian_english", "en")

    report = {
        "speech_model": model_status,
        "tamil_evaluation": tamil_eval,
        "south_asian_english_evaluation": english_eval,
    }
    os.makedirs(META_DIR, exist_ok=True)
    out_path = os.path.join(META_DIR, "speech_evaluation_report.json")
    with open(out_path, "w", encoding="utf-8") as fp:
        json.dump(report, fp, indent=2)
    print(f"[evaluate_speech_recognition] Saved -> {out_path}")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
