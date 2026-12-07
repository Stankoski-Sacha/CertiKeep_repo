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

Each result records the model and a hash of the prompt. When the daily free-tier limit runs out,
the run stops; `--resume` the next day reads only the documents that do not yet have a result
from the same model and prompt.

GEMINI_API_KEY is read from the environment or the repo's .env file.
Only send real certificates through a paid-tier key (free-tier inputs may be used by Google).
"""
from __future__ import annotations

import argparse
import json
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
    ap.add_argument("--resume", action="store_true",
                    help="skip documents that already have a result from the same model and prompt "
                         "(to finish a run that stopped at the daily limit)")
    ap.add_argument("--reparse", action="store_true",
                    help="no Gemini calls: re-read the saved raw answers with the current parsing code "
                         "(after a change to parse_response, not to the prompt)")
    ap.add_argument("--track-usage", action="store_true",
                    help="also save Gemini's token counts (usage_metadata) in each result")
    args = ap.parse_args()

    if args.reparse:
        reparse()
        return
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
    from certikeep.extraction import PROMPT_VERSION, ExtractionError, extract, model_chain
    chain = model_chain()
    print(f"[app] models: {' -> '.join(chain)}" + ("" if args.with_fallback else " (no fallback)"))

    workers = load_workers()
    files = list_scans(Path(args.scans))
    if not files:
        raise SystemExit(f"No scans found in {args.scans}")

    if args.resume:
        def done(f: Path) -> bool:
            out = RESULTS_DIR / "app" / f"{f.name}.json"
            if not out.exists():
                return False
            rec = json.loads(out.read_text(encoding="utf-8"))
            return rec.get("model") == chain[0] and rec.get("prompt") == PROMPT_VERSION
        before = len(files)
        files = [f for f in files if not done(f)]
        print(f"[app] --resume: {before - len(files)} already read with this model and prompt, {len(files)} to go")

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
        if ex.error and "limit reached" in ex.error:
            # Still over quota after minutes of retries: it is the daily limit, so every later
            # document would fail too. Stop and keep the results of the documents not read yet.
            raise SystemExit(f"[app] stopped at {f.name}: Gemini quota still exhausted after {args.retries} "
                             f"retries (probably the daily free-tier limit). {i} document(s) read this time. "
                             "Run again later with --resume to read the rest.")
        if ex.error:
            # Do not save: an API failure is not an extraction result and would distort accuracy.
            # Remove an older result too, so evaluate.py never mixes in a stale run.
            (RESULTS_DIR / "app" / f"{f.name}.json").unlink(missing_ok=True)
            print(f"[app] {f.name}: FAILED, not saved ({ex.error})")
            failed.append(f.name)
            continue
        record = {
            "file": f.name, "method": "app", "model": ex.model, "prompt": PROMPT_VERSION, "readable": ex.readable,
            "document_kind": ex.document_kind,
            "fields": {k: {"value": v, "confidence": ex.confidences[k]} for k, v in ex.fields.items()},
            "latency_s": ex.latency_s, "usage": ex.usage, "raw": ex.raw,
        }
        save_record(record, "app")
        summary = ", ".join(f"{k}={v['value']}" for k, v in record["fields"].items())
        tokens = f" | tokens={ex.usage}" if ex.usage else ""
        print(f"[app] {f.name} ({ex.model}, {ex.latency_s}s): readable={ex.readable} | {summary}{tokens}")
        if i < len(files) - 1:
            time.sleep(args.pause)
    if failed:
        print(f"\n{len(failed)} document(s) failed and were not saved: {', '.join(failed)}. Run again later.")


def reparse() -> None:
    """Apply the current parse_response to every saved answer. Model, prompt and timing stay as they were."""
    from certikeep.extraction import parse_response
    changed = 0
    for out in sorted((RESULTS_DIR / "app").glob("*.json")):
        rec = json.loads(out.read_text(encoding="utf-8"))
        ex = parse_response(rec.get("raw") or "")
        if ex.error:
            print(f"[app] {rec['file']}: saved answer could not be parsed, left as it was")
            continue
        fields = {k: {"value": v, "confidence": ex.confidences[k]} for k, v in ex.fields.items()}
        if (fields, ex.readable, ex.document_kind) != (rec["fields"], rec["readable"], rec.get("document_kind")):
            for k, v in fields.items():
                if v != rec["fields"].get(k):
                    print(f"[app] {rec['file']}: {k} {rec['fields'].get(k, {}).get('value')!r} -> {v['value']!r}")
            rec.update(fields=fields, readable=ex.readable, document_kind=ex.document_kind)
            save_record(rec, "app")
            changed += 1
    print(f"[app] re-parsed the saved answers, {changed} result(s) changed")


if __name__ == "__main__":
    main()
