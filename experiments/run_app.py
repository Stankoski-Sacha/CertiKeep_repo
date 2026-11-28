#!/usr/bin/env python3
"""Run the CertiKeep app's own extraction (certikeep/extraction.py) on every scan.

This measures exactly what the product does (same prompt, same model chain, same
parsing), so any change to the app's extraction can be measured before/after:

    python experiments/run_app.py
    python experiments/evaluate.py --save-run baseline      # before the change
    ... change certikeep/extraction.py ...
    python experiments/run_app.py
    python experiments/evaluate.py --save-run after-prompt-v2

GEMINI_API_KEY is read from the environment or the repo's .env file.
Only send real certificates through a paid-tier key (free-tier inputs may be used by Google).
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from common import FIELDS, RESULTS_DIR, SCANS_DIR, list_scans, load_workers, mime_type, save_record  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--scans", default=str(SCANS_DIR))
    ap.add_argument("--pause", type=float, default=7.0, help="seconds between documents (free tier is rate-limited)")
    ap.add_argument("--retries", type=int, default=3, help="retries when Gemini is busy or over quota")
    args = ap.parse_args()

    try:
        from dotenv import load_dotenv
        load_dotenv(REPO / ".env")
    except ImportError:
        pass
    from certikeep.extraction import ExtractionError, extract

    workers = load_workers()
    files = list_scans(Path(args.scans))
    if not files:
        raise SystemExit(f"No scans found in {args.scans}")

    failed = []
    for i, f in enumerate(files):
        ex = None
        for attempt in range(args.retries + 1):
            try:
                ex = extract(f.read_bytes(), mime_type(f), workers)
            except ExtractionError as exc:
                raise SystemExit(f"[app] stopped: {exc}")
            if not ex.error:
                break
            if "API key" in ex.error or "not found" in ex.error:
                raise SystemExit(f"[app] stopped: {ex.error}")
            wait = 30 * (attempt + 1)
            print(f"[app] {f.name}: {ex.error} — retrying in {wait}s")
            time.sleep(wait)
        if ex.error:
            # Do not save: an API failure is not an extraction result and would distort accuracy.
            # Remove an older result too, so evaluate.py never mixes in a stale run.
            (RESULTS_DIR / "app" / f"{f.name}.json").unlink(missing_ok=True)
            print(f"[app] {f.name}: FAILED, not saved ({ex.error})")
            failed.append(f.name)
            continue
        record = {
            "file": f.name, "method": "app", "model": ex.model, "readable": ex.readable,
            "fields": {k: {"value": ex.fields[k], "confidence": ex.confidences[k]} for k in FIELDS},
            "latency_s": ex.latency_s, "raw": ex.raw,
        }
        save_record(record, "app")
        summary = ", ".join(f"{k}={v['value']}" for k, v in record["fields"].items())
        print(f"[app] {f.name} ({ex.model}, {ex.latency_s}s): readable={ex.readable} | {summary}")
        if i < len(files) - 1:
            time.sleep(args.pause)
    if failed:
        print(f"\n{len(failed)} document(s) failed and were not saved: {', '.join(failed)}. Run again later.")


if __name__ == "__main__":
    main()
