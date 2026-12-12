"""
UrbanPulse Phase 2C — Official Public Dataset Downloader
Downloads and verifies:
  1. CivicDex (HuggingFace: JadeSamLee/civicdex) -> ML/datasets/raw/civicdex/
  2. NYC 311 Service Requests sample (up to 20,000 relevant records via Socrata official API) -> ML/datasets/raw/nyc_311/
  3. Checks Mozilla Data Collective / Common Voice Tamil & South Asian English availability/access -> ML/datasets/raw/common_voice_*/

Note: Does not fabricate missing files or fake downloads. Records exact download metadata.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ML_DIR = os.path.abspath(os.path.join(SCRIPT_DIR, ".."))
RAW_DIR = os.path.join(ML_DIR, "datasets", "raw")
META_DIR = os.path.join(ML_DIR, "datasets", "metadata")


def download_civicdex() -> dict:
    out_dir = os.path.join(RAW_DIR, "civicdex")
    os.makedirs(out_dir, exist_ok=True)
    info: dict = {
        "name": "JadeSamLee/civicdex",
        "source_url": "https://huggingface.co/datasets/JadeSamLee/civicdex",
        "status": "FAILED",
        "splits": {},
        "downloaded_at": datetime.now(timezone.utc).isoformat(),
    }
    try:
        from datasets import load_dataset
    except ImportError as exc:
        info["error"] = f"Hugging Face 'datasets' library not installed: {exc}"
        return info

    try:
        ds_dict = load_dataset("JadeSamLee/civicdex")
        total_rows = 0
        total_bytes = 0
        schema_cols = None
        for split_name, ds in ds_dict.items():
            csv_path = os.path.join(out_dir, f"{split_name}.csv")
            ds.to_csv(csv_path, index=False)
            size_bytes = os.path.getsize(csv_path)
            total_rows += len(ds)
            total_bytes += size_bytes
            schema_cols = list(ds.column_names)
            info["splits"][split_name] = {
                "file": csv_path,
                "rows": len(ds),
                "bytes": size_bytes,
                "columns": schema_cols,
            }
        # Capture dataset card/builder metadata if exposed
        first_split = next(iter(ds_dict.values()))
        ds_info = getattr(first_split, "info", None)
        info["license"] = getattr(ds_info, "license", None) or "See Hugging Face dataset card (JadeSamLee/civicdex)"
        info["version"] = str(getattr(ds_info, "version", "main"))
        info["total_rows"] = total_rows
        info["total_bytes"] = total_bytes
        info["columns"] = schema_cols or []
        info["status"] = "DOWNLOADED"
        print(f"[CivicDex] Downloaded {total_rows} rows across splits {list(info['splits'].keys())} ({total_bytes} bytes)")
    except Exception as exc:
        info["error"] = str(exc)
        print(f"[CivicDex] Download failed: {exc}", file=sys.stderr)
    return info


def download_nyc311(limit: int = 20000) -> dict:
    out_dir = os.path.join(RAW_DIR, "nyc_311")
    os.makedirs(out_dir, exist_ok=True)
    csv_path = os.path.join(out_dir, "nyc_311_sample.csv")
    info: dict = {
        "name": "NYC 311 Service Requests (2020-Present Filtered Sample)",
        "source_url": "https://data.cityofnewyork.us/Social-Services/311-Service-Requests-from-2020-to-Present/erm2-nwe9",
        "status": "FAILED",
        "downloaded_at": datetime.now(timezone.utc).isoformat(),
    }

    relevant_types = (
        "'Street Condition','Street Light Condition','Water System','Water Leak',"
        "'Sewer','Sanitation Condition','Dirty Condition','Missed Collection',"
        "'Missed Collection (All Materials)','Sidewalk Condition','Highway Condition',"
        "'Catch Basin','Broken Muni Meter','Root/Sewer/Sidewalk Condition',"
        "'Damaged Tree','Overflowing Litter Baskets','Illegal Dumping','Litter Basket / Request'"
    )
    where_clause = f"descriptor IS NOT NULL AND complaint_type IN ({relevant_types})"
    params = urllib.parse.urlencode({
        "$select": "unique_key,created_date,agency,agency_name,complaint_type,descriptor,incident_zip,borough,status",
        "$where": where_clause,
        "$order": "created_date DESC",
        "$limit": str(limit),
    })
    url = f"https://data.cityofnewyork.us/resource/erm2-nwe9.csv?{params}"

    try:
        req = urllib.request.Request(url, headers={"User-Agent": "UrbanPulse-Research-Client/1.0"})
        with urllib.request.urlopen(req, timeout=60) as resp:
            raw_bytes = resp.read()
        with open(csv_path, "wb") as fp:
            fp.write(raw_bytes)
        with open(csv_path, "r", encoding="utf-8", errors="replace", newline="") as fp:
            reader = csv.reader(fp)
            rows = list(reader)
        header = rows[0] if rows else []
        data_rows = max(0, len(rows) - 1)
        info.update({
            "status": "DOWNLOADED" if data_rows > 0 else "EMPTY",
            "file": csv_path,
            "rows": data_rows,
            "bytes": len(raw_bytes),
            "columns": header,
            "license": "NYC Open Data Terms of Use (Public)",
            "version": "erm2-nwe9-socrata-sample",
        })
        print(f"[NYC 311] Downloaded {data_rows} filtered records ({len(raw_bytes)} bytes) -> {csv_path}")
    except Exception as exc:
        info["error"] = str(exc)
        print(f"[NYC 311] Download failed: {exc}", file=sys.stderr)
    return info


def download_nyc311_sewer_water(limit: int = 3000) -> dict:
    out_dir = os.path.join(RAW_DIR, "nyc_311")
    os.makedirs(out_dir, exist_ok=True)
    csv_path = os.path.join(out_dir, "nyc_311_sewer_water.csv")
    info: dict = {
        "name": "NYC 311 Sewer & Water System Sample",
        "source_url": "https://data.cityofnewyork.us/Social-Services/311-Service-Requests-from-2020-to-Present/erm2-nwe9",
        "status": "FAILED",
        "downloaded_at": datetime.now(timezone.utc).isoformat(),
    }
    params = urllib.parse.urlencode({
        "$select": "unique_key,created_date,agency,agency_name,complaint_type,descriptor,incident_zip,borough,status",
        "$where": "descriptor IS NOT NULL AND complaint_type IN ('Sewer','Water System')",
        "$order": "created_date DESC",
        "$limit": str(limit),
    })
    url = f"https://data.cityofnewyork.us/resource/erm2-nwe9.csv?{params}"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "UrbanPulse-Research-Client/1.0"})
        with urllib.request.urlopen(req, timeout=60) as resp:
            raw_bytes = resp.read()
        with open(csv_path, "wb") as fp:
            fp.write(raw_bytes)
        with open(csv_path, "r", encoding="utf-8", errors="replace", newline="") as fp:
            rows = list(csv.reader(fp))
        data_rows = max(0, len(rows) - 1)
        info.update({
            "status": "DOWNLOADED" if data_rows > 0 else "EMPTY",
            "file": csv_path,
            "rows": data_rows,
            "bytes": len(raw_bytes),
        })
        print(f"[NYC 311 Sewer/Water] Downloaded {data_rows} records ({len(raw_bytes)} bytes) -> {csv_path}")
    except Exception as exc:
        info["error"] = str(exc)
        print(f"[NYC 311 Sewer/Water] Download failed: {exc}", file=sys.stderr)
    return info


def download_whisper_model(model_size: str = "small") -> dict:
    speech_dir = os.path.join(ML_DIR, "models", "speech", f"faster-whisper-{model_size}")
    os.makedirs(speech_dir, exist_ok=True)
    info = {
        "name": f"Systran/faster-whisper-{model_size}",
        "source_url": f"https://huggingface.co/Systran/faster-whisper-{model_size}",
        "target_dir": speech_dir,
        "status": "FAILED",
        "downloaded_at": datetime.now(timezone.utc).isoformat(),
    }
    try:
        from faster_whisper import download_model
        resolved_path = download_model(model_size, output_dir=speech_dir)
        files = [os.path.join(root, f) for root, _, fs in os.walk(resolved_path) for f in fs]
        total_bytes = sum(os.path.getsize(p) for p in files if os.path.isfile(p))
        info["status"] = "DOWNLOADED"
        info["resolved_path"] = resolved_path
        info["total_bytes"] = total_bytes
        print(f"[Whisper] Model faster-whisper-{model_size} ready at {resolved_path} ({total_bytes} bytes)")
    except Exception as exc:
        info["error"] = str(exc)
        print(f"[Whisper] Download failed: {exc}", file=sys.stderr)
    return info


def check_common_voice_source(name: str, folder: str, url: str) -> dict:
    target_dir = os.path.join(RAW_DIR, folder)
    os.makedirs(target_dir, exist_ok=True)
    existing_files = [
        os.path.join(root, f)
        for root, _, files in os.walk(target_dir)
        for f in files
        if not f.startswith(".")
    ]
    info: dict = {
        "name": name,
        "source_url": url,
        "target_dir": target_dir,
        "checked_at": datetime.now(timezone.utc).isoformat(),
    }
    if existing_files:
        total_bytes = sum(os.path.getsize(p) for p in existing_files if os.path.isfile(p))
        info["status"] = "AVAILABLE_LOCAL"
        info["files_count"] = len(existing_files)
        info["total_bytes"] = total_bytes
        return info

    # Probe Mozilla Data Collective / HuggingFace Common Voice mirrors transparently
    try:
        req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "UrbanPulse-Research-Client/1.0"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            ctype = resp.headers.get("Content-Type", "")
            info["http_status"] = resp.status
            info["content_type"] = ctype
    except Exception as exc:
        info["probe_note"] = str(exc)

    info["status"] = "REQUIRES_MANUAL_AUTH_OR_DOWNLOAD"
    info["error"] = (
        "Mozilla Data Collective hosts Common Voice tar.gz archives via browser download / signed token consent. "
        "Automated unauthenticated scripted download is not supported without a Mozilla Data Collective session."
    )
    info["manual_steps"] = [
        f"1. Open {url} in your browser and accept Mozilla Common Voice dataset terms.",
        f"2. Download the archive (.tar.gz) and extract its contents (tsv + clips/) into: {target_dir}",
        "3. Re-run ML/scripts/evaluate_speech_recognition.py to compute Tamil & South Asian English WER.",
    ]
    return info


def main():
    parser = argparse.ArgumentParser(description="Download UrbanPulse Phase 2C public datasets.")
    parser.add_argument("--skip-nyc311", action="store_true", help="Skip optional NYC 311 sample.")
    parser.add_argument("--nyc-limit", type=int, default=20000, help="Max NYC 311 records to fetch (default 20000).")
    parser.add_argument("--download-whisper", action="store_true", help="Pre-download faster-whisper multilingual model.")
    parser.add_argument("--whisper-size", default="small", help="Whisper model size (default small).")
    args = parser.parse_args()

    os.makedirs(META_DIR, exist_ok=True)
    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "civicdex": download_civicdex(),
        "common_voice_tamil": check_common_voice_source(
            "Common Voice Tamil",
            "common_voice_tamil",
            "https://mozilladatacollective.com/datasets/cmu5x7cbc00dqo1071wdidlpf",
        ),
        "common_voice_south_asian_english": check_common_voice_source(
            "Common Voice South Asian English",
            "common_voice_south_asian_english",
            "https://mozilladatacollective.com/datasets?q=Common+Voice+Corpus",
        ),
    }
    if not args.skip_nyc311:
        report["nyc_311"] = download_nyc311(limit=args.nyc_limit)
        report["nyc_311_sewer_water"] = download_nyc311_sewer_water(limit=3000)
    if args.download_whisper:
        report["whisper_model"] = download_whisper_model(args.whisper_size)

    manifest_path = os.path.join(META_DIR, "download_manifest.json")
    with open(manifest_path, "w", encoding="utf-8") as fp:
        json.dump(report, fp, indent=2)
    print(f"Saved download manifest to {manifest_path}")


if __name__ == "__main__":
    main()
