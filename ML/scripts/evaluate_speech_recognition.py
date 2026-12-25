"""
UrbanPulse Phase 2C — Speech Recognition Evaluation Script
Evaluates pretrained faster-whisper (multilingual small model) separately on:
  1. Tamil ASR Corpus under ML/datasets/raw/tamil_asr/ (IISc-MILE SLR127 format:
     test/audio_files/*.wav + test/trans_files/*.txt, Parquet test shard, or Common Voice TSV).
     Falls back cleanly to Common Voice Tamil only if explicitly present under common_voice_tamil/.
  2. Common Voice South Asian English under ML/datasets/raw/common_voice_south_asian_english/.

Calculates both Tamil WER and Tamil CER via jiwer, keeps English evaluation completely separate,
and never fabricates transcripts, audio clips, or WER/CER metrics.
"""

from __future__ import annotations

import argparse
import csv
import glob
import io
import json
import os
import re
import sys
import unicodedata
import wave
from datetime import datetime, timezone

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ML_DIR = os.path.abspath(os.path.join(SCRIPT_DIR, ".."))
if ML_DIR not in sys.path:
    sys.path.insert(0, ML_DIR)

from services.speech_service import load_whisper_model, transcribe_file

RAW_DIR = os.path.join(ML_DIR, "datasets", "raw")
META_DIR = os.path.join(ML_DIR, "datasets", "metadata")


def normalize_for_eval(text: str) -> str:
    """Normalize NFC Unicode and remove punctuation while preserving Tamil script letters/vowel marks."""
    s = unicodedata.normalize("NFC", str(text or ""))
    # Replace punctuation/symbols with space while keeping word chars, digits, Tamil block (\u0B80-\u0BFF), and spaces
    s = re.sub(r"[^\w\u0b80-\u0bff\s]", " ", s)
    s = re.sub(r"\s+", " ", s).strip().lower()
    return s


def _find_cv_split(base_dir: str) -> tuple[str | None, str | None]:
    if not os.path.isdir(base_dir):
        return None, None
    for root, _, files in os.walk(base_dir):
        for target_tsv in ("test.tsv", "validated.tsv"):
            if target_tsv in files:
                clips_dir = os.path.join(root, "clips")
                if os.path.isdir(clips_dir):
                    return os.path.join(root, target_tsv), clips_dir
    return None, None


def _write_audio_as_wav_or_native(audio_entry: dict, utt_id: str, audio_dir: str) -> tuple[str | None, int | None, float | None, int]:
    audio_bytes = audio_entry.get("bytes") if isinstance(audio_entry, dict) else None
    if not audio_bytes:
        return None, None, None, 0
    if audio_bytes[:4] == b"RIFF" and audio_bytes[8:12] == b"WAVE":
        out_path = os.path.join(audio_dir, f"{utt_id}.wav")
        with open(out_path, "wb") as fp:
            fp.write(audio_bytes)
        with wave.open(io.BytesIO(audio_bytes), "rb") as wf:
            sr = wf.getframerate()
            dur = round(wf.getnframes() / float(sr), 3) if sr > 0 else None
        return out_path, sr, dur, len(audio_bytes)

    ext = ".flac" if audio_bytes.startswith(b"fLaC") else (".ogg" if audio_bytes.startswith(b"OggS") else ".mp3")
    out_path = os.path.join(audio_dir, f"{utt_id}{ext}")
    with open(out_path, "wb") as fp:
        fp.write(audio_bytes)
    return out_path, None, None, len(audio_bytes)


def unpack_parquet_asr_subset(target_dir: str, split_name: str = "test", max_extract: int = 250) -> dict | None:
    """Unpack ASR Parquet shard rows (IISc-MILE or Svarah format) into <split>/audio_files/ and <split>/trans_files/."""
    audio_dir = os.path.join(target_dir, split_name, "audio_files")
    trans_dir = os.path.join(target_dir, split_name, "trans_files")
    meta_csv = os.path.join(target_dir, split_name, "metadata.csv")

    existing_audio = sorted(glob.glob(os.path.join(audio_dir, "*.*")))
    if existing_audio and os.path.isfile(meta_csv):
        return {"extracted_clips": len(existing_audio), "audio_dir": audio_dir, "trans_dir": trans_dir}

    parquet_files = sorted(glob.glob(os.path.join(target_dir, "*.parquet")))
    if not parquet_files:
        return None

    import pyarrow.parquet as pq

    os.makedirs(audio_dir, exist_ok=True)
    os.makedirs(trans_dir, exist_ok=True)

    extracted = 0
    rows_meta: list[dict] = []
    pf = pq.ParquetFile(parquet_files[0])
    for batch in pf.iter_batches(batch_size=min(100, max_extract)):
        data = batch.to_pydict()
        text_col = "transcription" if "transcription" in data else ("text" if "text" in data else None)
        if not text_col or "audio" not in data:
            break
        ids = data.get("id")
        durations = data.get("duration")
        n = len(data[text_col])
        for i in range(n):
            if extracted >= max_extract:
                break
            raw_id = ids[i] if ids else f"utt_{extracted:05d}"
            utt_id = re.sub(r"[^A-Za-z0-9_\-]", "_", str(raw_id))
            transcript = str(data[text_col][i] or "").strip()
            audio_entry = data["audio"][i] or {}
            duration = durations[i] if durations else None
            if not utt_id or not transcript:
                continue

            audio_path, sr, wav_dur, size_bytes = _write_audio_as_wav_or_native(audio_entry, utt_id, audio_dir)
            if not audio_path:
                continue

            txt_path = os.path.join(trans_dir, f"{utt_id}.txt")
            with open(txt_path, "w", encoding="utf-8") as fp:
                fp.write(transcript + "\n")

            rows_meta.append({
                "id": utt_id,
                "split": split_name,
                "audio_relpath": os.path.relpath(audio_path, target_dir),
                "trans_relpath": os.path.join(split_name, "trans_files", f"{utt_id}.txt"),
                "sample_rate": sr or "",
                "duration_sec": wav_dur if wav_dur is not None else duration,
                "bytes": size_bytes,
                "transcription": transcript,
            })
            extracted += 1
        if extracted >= max_extract:
            break

    with open(meta_csv, "w", encoding="utf-8", newline="") as fp:
        writer = csv.DictWriter(
            fp,
            fieldnames=["id", "split", "audio_relpath", "trans_relpath", "sample_rate", "duration_sec", "bytes", "transcription"],
        )
        writer.writeheader()
        writer.writerows(rows_meta)

    return {"extracted_clips": extracted, "audio_dir": audio_dir, "trans_dir": trans_dir, "metadata_csv": meta_csv}


def _collect_audio_pairs(target_dir: str) -> tuple[list[tuple[str, str, str]], str]:
    """Discover real audio+transcript pairs under an ASR dataset folder."""
    unpack_parquet_asr_subset(target_dir)

    for base in (os.path.join(target_dir, "test"), target_dir):
        audio_dir = os.path.join(base, "audio_files")
        trans_dir = os.path.join(base, "trans_files")
        if os.path.isdir(audio_dir) and os.path.isdir(trans_dir):
            pairs: list[tuple[str, str, str]] = []
            for audio_path in sorted(glob.glob(os.path.join(audio_dir, "*.*"))):
                utt_id = os.path.splitext(os.path.basename(audio_path))[0]
                txt_path = os.path.join(trans_dir, f"{utt_id}.txt")
                if os.path.isfile(txt_path):
                    with open(txt_path, "r", encoding="utf-8") as tfp:
                        ref_text = tfp.read().strip()
                    if ref_text:
                        pairs.append((utt_id, audio_path, ref_text))
            if pairs:
                return pairs, "audio_trans_files"

    tsv_path, clips_dir = _find_cv_split(target_dir)
    if tsv_path and clips_dir:
        pairs = []
        with open(tsv_path, "r", encoding="utf-8") as fp:
            for row in csv.DictReader(fp, delimiter="\t"):
                clip_name = row.get("path")
                sentence = (row.get("sentence") or "").strip()
                if clip_name and sentence:
                    clip_path = os.path.join(clips_dir, clip_name)
                    if os.path.isfile(clip_path):
                        pairs.append((clip_name, clip_path, sentence))
        if pairs:
            return pairs, "common_voice_tsv"

    return [], "none"


def _run_asr_eval_loop(pairs: list[tuple[str, str, str]], language: str, max_samples: int, label: str) -> dict:
    from jiwer import cer as compute_cer, wer as compute_wer

    refs: list[str] = []
    hyps: list[str] = []
    failed = 0
    evaluated = 0
    samples_preview: list[dict] = []

    selected_pairs = pairs[:max_samples]
    total_to_eval = len(selected_pairs)
    for idx, (utt_id, clip_path, ref_raw) in enumerate(selected_pairs, start=1):
        ref_norm = normalize_for_eval(ref_raw)
        if not ref_norm:
            continue
        res = transcribe_file(clip_path, language=language)
        if res.get("processingStatus") == "COMPLETED" and res.get("transcription"):
            hyp_raw = res["transcription"].strip()
            hyp_norm = normalize_for_eval(hyp_raw)
            refs.append(ref_norm)
            hyps.append(hyp_norm)
            evaluated += 1
            if len(samples_preview) < 5:
                samples_preview.append({
                    "id": utt_id,
                    "reference": ref_raw,
                    "hypothesis": hyp_raw,
                })
        else:
            failed += 1
        if idx % 5 == 0 or idx == total_to_eval:
            print(f"[evaluate_speech_recognition] {label} sample {idx}/{total_to_eval} (evaluated={evaluated}, failed={failed})", flush=True)

    wer_score = round(float(compute_wer(refs, hyps)), 4) if refs else None
    cer_score = round(float(compute_cer(refs, hyps)), 4) if refs else None
    return {
        "evaluated_samples": evaluated,
        "failed_transcriptions": failed,
        "wer": wer_score,
        "cer": cer_score,
        "sample_predictions": samples_preview,
    }


def evaluate_tamil_asr(max_samples: int = 100) -> dict:
    tamil_dir = os.path.join(RAW_DIR, "tamil_asr")
    pairs, fmt = _collect_audio_pairs(tamil_dir)
    if not pairs:
        return evaluate_common_voice_subset("Common Voice Tamil", "common_voice_tamil", "ta", max_samples=max_samples)

    metrics = _run_asr_eval_loop(pairs, language="ta", max_samples=max_samples, label="Tamil")
    return {
        "subset": "IISc-MILE Tamil ASR Corpus (OpenSLR SLR127 Test Split)",
        "dataset_format": "iisc_mile_slr127" if fmt == "audio_trans_files" else fmt,
        "source_url": "https://openslr.trmal.net/127/",
        "mirror_url": "https://huggingface.co/datasets/deepdml/iisc-mile-tamil-asr",
        "license": "CC BY 2.0 (https://creativecommons.org/licenses/by/2.0/)",
        "split": "test",
        "language": "ta",
        "status": "EVALUATED" if metrics["evaluated_samples"] > 0 else "NO_VALID_SAMPLES",
        "dataset_dir": tamil_dir,
        "available_clips_on_disk": len(pairs),
        **metrics,
    }


def evaluate_english_asr(max_samples: int = 100) -> dict:
    en_dir = os.path.join(RAW_DIR, "indian_english_asr")
    pairs, fmt = _collect_audio_pairs(en_dir)
    if pairs:
        metrics = _run_asr_eval_loop(pairs, language="en", max_samples=max_samples, label="IndianEnglish")
        return {
            "subset": "AI4Bharat Svarah Indian English ASR Benchmark (Mirror Subset)",
            "dataset_format": "svarah_parquet_subset" if fmt == "audio_trans_files" else fmt,
            "source_url": "https://huggingface.co/datasets/ai4bharat/Svarah",
            "mirror_url": "https://huggingface.co/datasets/Bhargav0044/svarah1",
            "license": "See AI4Bharat Svarah dataset card (Open Public Research / arXiv:2408.11440)",
            "split": "test",
            "language": "en",
            "status": "EVALUATED" if metrics["evaluated_samples"] > 0 else "NO_VALID_SAMPLES",
            "dataset_dir": en_dir,
            "available_clips_on_disk": len(pairs),
            **metrics,
        }
    return evaluate_common_voice_subset("Common Voice South Asian English", "common_voice_south_asian_english", "en", max_samples=max_samples)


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
            "cer": None,
            "reason": (
                f"No Common Voice test.tsv / validated.tsv + clips/ directory found under {base_dir}. "
                "Mozilla Data Collective requires authenticated manual browser download."
            ),
        }

    from jiwer import cer as compute_cer, wer as compute_wer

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
                refs.append(normalize_for_eval(sentence))
                hyps.append(normalize_for_eval(res["transcription"]))
                evaluated += 1
            else:
                failed += 1

    wer_score = round(float(compute_wer(refs, hyps)), 4) if refs else None
    cer_score = round(float(compute_cer(refs, hyps)), 4) if refs else None
    return {
        "subset": subset_name,
        "language": language,
        "status": "EVALUATED" if refs else "NO_VALID_SAMPLES",
        "tsv_used": tsv_path,
        "evaluated_samples": evaluated,
        "failed_transcriptions": failed,
        "wer": wer_score,
        "cer": cer_score,
    }


def main():
    parser = argparse.ArgumentParser(description="Evaluate offline Tamil and English ASR separately.")
    parser.add_argument("--max-samples", type=int, default=100, help="Max test clips to evaluate per language subset.")
    parser.add_argument("--only-english", action="store_true", help="Evaluate English only and preserve existing Tamil report if present.")
    args = parser.parse_args()

    out_path = os.path.join(META_DIR, "speech_evaluation_report.json")
    model_status = load_whisper_model()

    tamil_eval = None
    if args.only_english and os.path.isfile(out_path):
        with open(out_path, "r", encoding="utf-8") as fp:
            tamil_eval = json.load(fp).get("tamil_evaluation")
    if tamil_eval is None:
        tamil_eval = evaluate_tamil_asr(max_samples=args.max_samples)

    english_eval = evaluate_english_asr(max_samples=args.max_samples)

    report = {
        "evaluated_at": datetime.now(timezone.utc).isoformat(),
        "speech_model": model_status,
        "tamil_evaluation": tamil_eval,
        "south_asian_english_evaluation": english_eval,
    }
    os.makedirs(META_DIR, exist_ok=True)
    out_path = os.path.join(META_DIR, "speech_evaluation_report.json")
    with open(out_path, "w", encoding="utf-8") as fp:
        json.dump(report, fp, indent=2, ensure_ascii=False)
    print(f"[evaluate_speech_recognition] Saved -> {out_path}")
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
