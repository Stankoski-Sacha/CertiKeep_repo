#!/usr/bin/env python3
"""Run the CertiKeep app's own extraction (certikeep/extraction.py) on every scan.

This measures exactly what the product does (same prompt, same model chain, same
parsing), so any change to the app's extraction can be measured before/after:

    python experiments/run_app.py
    python experiments/evaluate.py --save-run baseline      # before the change
    ... change certikeep/extraction.py ...
    python experiments/run_app.py
    python experiments/evaluate.py --save-run after-prompt-v2

By default the app's backup model is switched off, so a busy main model is retried
instead of silently replaced (a run that mixes models can't be compared with another run).
Use --with-fallback to measure the product exactly as it behaves, backup model included.

GEMINI_API_KEY is read from the environment or the repo's .env file.
Only send real certificates through a paid-tier key (free-tier inputs may be used by Google).
"""
from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from common import RESULTS_DIR, SCANS_DIR, list_scans, load_workers, mime_type, save_record  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--scans", default=str(SCANS_DIR))
    ap.add_argument("--pause", type=float, default=7.0, help="seconds between documents (free tier is rate-limited)")
    ap.add_argument("--retries", type=int, default=3, help="retries when Gemini is busy or over quota")
    ap.add_argument("--model", help="model to measure (default: the app's GEMINI_MODEL / default model)")
    ap.add_argument("--with-fallback", action="store_true",
                    help="allow the app's backup model when the main one is busy, as in the product. Off by default "
                         "so every document in a run is read by the same model and runs stay comparable")
    ap.add_argument("--track-usage", action="store_true",
                    help="also save Gemini's token counts (usage_metadata) in each result")
    ap.add_argument("--out", help="folder for the results (default: experiments/results/app)")
    ap.add_argument("--skip-existing", action="store_true",
                    help="only read documents without a result yet (resume a run stopped by the daily API limit)")
    args = ap.parse_args()
    out_dir = Path(args.out) if args.out else RESULTS_DIR / "app"

    try:
        from dotenv import load_dotenv
        load_dotenv(REPO / ".env")
    except ImportError:
        pass
    # extraction.model_chain() reads these at call time.
    if args.model:
        os.environ["GEMINI_MODEL"] = args.model
    if not args.with_fallback:
        os.environ["GEMINI_FALLBACK_MODEL"] = ""
    if args.track_usage:
        os.environ["GEMINI_TRACK_USAGE"] = "1"
    from certikeep.extraction import ExtractionError, extract, model_chain
    chain = model_chain()
    print(f"[app] models: {' -> '.join(chain)}" + ("" if args.with_fallback else " (no fallback)"))

    workers = load_workers()
    files = list_scans(Path(args.scans))
    if not files:
        raise SystemExit(f"No scans found in {args.scans}")
    if args.skip_existing:
        done = [f for f in files if (out_dir / f"{f.name}.json").exists()]
        files = [f for f in files if f not in done]
        print(f"[app] {len(done)} already done, {len(files)} to read")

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
            (out_dir / f"{f.name}.json").unlink(missing_ok=True)
            print(f"[app] {f.name}: FAILED, not saved ({ex.error})")
            failed.append(f.name)
            continue
        record = {
            "file": f.name, "method": "app", "model": ex.model, "readable": ex.readable,
            "document_kind": ex.document_kind, "handwritten": getattr(ex, "handwritten", None),
            "mrz_checks": getattr(ex, "mrz_checks", None),
            "fields": {k: {"value": v, "confidence": ex.confidences[k]} for k, v in ex.fields.items()},
            "latency_s": ex.latency_s, "usage": ex.usage, "raw": ex.raw,
        }
        save_record(record, "app", out_dir)
        summary = ", ".join(f"{k}={v['value']}" for k, v in record["fields"].items())
        tokens = f" | tokens={ex.usage}" if ex.usage else ""
        print(f"[app] {f.name} ({ex.model}, {ex.latency_s}s): readable={ex.readable} | {summary}{tokens}")
        if i < len(files) - 1:
            time.sleep(args.pause)
    if failed:
        print(f"\n{len(failed)} document(s) failed and were not saved: {', '.join(failed)}. Run again later.")


if __name__ == "__main__":
    main()
