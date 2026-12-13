#!/usr/bin/env python3
"""Compare Gemini and Tesseract outputs with the hand-written ground truth.

Usage:
    python experiments/evaluate.py                      # writes experiments/RESULTS.md
    python experiments/evaluate.py --save-run baseline  # also saves this run in experiments/runs/
                                                        # so later runs are compared with it (before/after)

Each extracted field is classified as:
    correct       value matches what is printed on the document
    abstained_ok  nothing printed and the method returned nothing
    missed        something printed, method returned nothing   (safe: goes to review)
    wrong         method returned a different value            (DANGEROUS)
    invented      nothing printed, method returned a value     (DANGEROUS)
"""
from __future__ import annotations

import argparse
import json
import re
from datetime import date
from pathlib import Path

from common import (EXPERIMENT_DIR, FIELDS, RESULTS_DIR, canonical_cert_type, load_ground_truth,
                    load_records, load_workers, name_key, normalize_date)
from validation import check_record

# "app" = the CertiKeep app's own extraction (run_app.py); the other two are the M2 comparison.
# "app-before" = the app before a change, run from a git worktree into results/app-before/ (before/after).
METHODS = ["app-before", "app", "gemini", "tesseract"]
METHOD_NAMES = {"app-before": "App before fixes", "app": "App (CertiKeep)", "gemini": "Gemini (M2 script)",
                "tesseract": "Tesseract"}
RUNS_DIR = EXPERIMENT_DIR / "runs"
UNREADABLE = "unreadable"
DANGEROUS = {"wrong", "invented"}
OK = {"correct", "abstained_ok"}
# Gemini 3.5 Flash-Lite, standard paid tier (https://ai.google.dev/gemini-api/docs/pricing, checked 05 Dec 2026)
PRICE_IN, PRICE_OUT = 0.30 / 1e6, 2.50 / 1e6
LABELS = {"worker_name": "Name", "certificate_type": "Type", "issue_date": "Issue date",
          "expiry_date": "Expiry date"}


def truth_value(field: str, raw: str):
    if not raw:
        return None
    if field.endswith("_date"):
        return normalize_date(raw)
    if field == "certificate_type":
        return canonical_cert_type(raw)
    return raw


def same(field: str, truth, pred) -> bool:
    if field == "worker_name":
        return name_key(truth) == name_key(pred)
    return truth == pred


def classify(field: str, truth, pred) -> str:
    if truth is None:
        return "abstained_ok" if pred is None else "invented"
    if pred is None:
        return "missed"
    return "correct" if same(field, truth, pred) else "wrong"


def evaluate(gt: dict, records: dict, workers: list[str]) -> dict:
    rows, per_field = [], {f: {} for f in FIELDS}
    per_type: dict[str, dict] = {}      # document type -> {"docs": n, "ok": {field: n}}
    unreadable_total = unreadable_flagged = 0
    dangerous_total = dangerous_caught = 0
    latencies = []
    usages = []        # token counts saved by run_app.py --track-usage
    models = set()
    for file, truth in gt.items():
        rec = records.get(file)
        if rec is None:
            continue
        latencies.append(rec.get("latency_s", 0))
        if rec.get("usage"):
            usages.append(rec["usage"])
        if rec.get("model"):
            models.add(rec["model"])
        truly_unreadable = truth.get("readable", "yes").lower() in {"no", "n", "false", "0"}
        doc_type = UNREADABLE if truly_unreadable else (canonical_cert_type(truth.get("certificate_type")) or "other")
        bucket = per_type.setdefault(doc_type, {"docs": 0, "ok": {f: 0 for f in FIELDS}})
        bucket["docs"] += 1
        if truly_unreadable:
            unreadable_total += 1
            nothing = all(v["value"] is None for v in rec["fields"].values())
            unreadable_flagged += int(not rec["readable"] or nothing)
        issues = check_record(rec, workers, today=date.today())
        doc_dangerous = False
        for f in FIELDS:
            t = None if truly_unreadable else truth_value(f, truth.get(f, ""))
            p = rec["fields"][f]["value"]
            outcome = classify(f, t, p)
            per_field[f][outcome] = per_field[f].get(outcome, 0) + 1
            bucket["ok"][f] += int(outcome in OK)
            rows.append({"file": file, "field": f, "truth": t, "pred": p, "outcome": outcome,
                         "confidence": rec["fields"][f].get("confidence")})
            if outcome in DANGEROUS:
                dangerous_total += 1
                doc_dangerous = True
                # A dangerous error is "caught" if validation flags the record for review.
                dangerous_caught += int(bool(issues))
        rec["_issues"] = issues
        rec["_has_dangerous"] = doc_dangerous

    n = len([r for r in rows if r["field"] == FIELDS[0]])
    acc = {f: sum(per_field[f].get(o, 0) for o in OK) / n if n else 0 for f in FIELDS}
    overall = sum(sum(per_field[f].get(o, 0) for o in OK) for f in FIELDS) / (n * len(FIELDS)) if n else 0
    return {
        "documents": n, "accuracy": acc, "overall": overall, "per_field": per_field, "rows": rows,
        "per_type": per_type, "models": sorted(models),
        "correct_fields": sum(sum(per_field[f].get(o, 0) for o in OK) for f in FIELDS),
        "total_fields": n * len(FIELDS),
        "dangerous": dangerous_total, "dangerous_caught": dangerous_caught,
        "expiry_dangerous": sum(per_field["expiry_date"].get(o, 0) for o in DANGEROUS),
        "unreadable_total": unreadable_total, "unreadable_flagged": unreadable_flagged,
        "avg_latency": sum(latencies) / len(latencies) if latencies else 0,
        "usage": usage_stats(usages),
    }


def usage_stats(usages: list[dict]) -> dict | None:
    """Sum Gemini's token counts and price them (output includes thinking tokens when reported)."""
    if not usages:
        return None
    ins = [u.get("prompt_token_count", 0) for u in usages]
    outs = [u.get("candidates_token_count", 0) + u.get("thoughts_token_count", 0) for u in usages]
    cost = sum(ins) * PRICE_IN + sum(outs) * PRICE_OUT
    return {"calls": len(usages), "input_tokens": sum(ins), "output_tokens": sum(outs),
            "mean_input": round(sum(ins) / len(ins), 1), "mean_output": round(sum(outs) / len(outs), 1),
            "max_total": max(i + o for i, o in zip(ins, outs)),
            "cost_usd": round(cost, 6), "cost_per_doc_usd": round(cost / len(usages), 6)}


def mask(field: str, value):
    """Names are shown as initials so RESULTS.md can be committed without personal data."""
    if value is None:
        return "–"
    if field == "worker_name":
        return " ".join(t[0].upper() + "." for t in str(value).split() if t)
    return str(value)


def pct(x: float) -> str:
    return f"{x * 100:.0f}%"


def mark(outcome: str) -> str:
    return {"correct": "✅", "abstained_ok": "✅ (none)", "missed": "⚠️ missed",
            "wrong": "❌ wrong", "invented": "❌ invented"}[outcome]


def is_invented(row: dict) -> bool:
    """A ground-truth row is invented unless its `source` says otherwise (e.g. 'redacted, Company A')."""
    src = row.get("source", "").lower()
    return not src or any(w in src for w in ("synthetic", "specimen", "invented", "team-made"))


def dataset_info(gt: dict) -> dict:
    invented = sum(is_invented(r) for r in gt.values())
    return {"documents": len(gt), "invented": invented, "real": len(gt) - invented}


def dataset_label(info: dict) -> str:
    if info["real"] == 0:
        return f"{info['documents']} invented"
    if info["invented"] == 0:
        return f"{info['documents']} real"
    return f"{info['real']} real + {info['invented']} invented"


def type_order(types) -> list[str]:
    return sorted(types, key=lambda t: (t == UNREADABLE, t))


def frac(ok: int, total: int) -> str:
    return f"{ok}/{total} ({pct(ok / total)})" if total else "–"


def per_type_section(results: dict, methods: list[str]) -> list[str]:
    out = ["## Accuracy per document type", "",
           "Fields extracted correctly, per certificate type (an empty field counts as correct when nothing "
           "is printed). `unreadable` = documents that should be flagged instead of read.", ""]
    for m in methods:
        r = results[m]
        out += [f"### {METHOD_NAMES[m]}", "",
                "| Document type | Docs | " + " | ".join(LABELS[f] for f in FIELDS) + " | All fields |",
                "|---|---|" + "---|" * (len(FIELDS) + 1)]
        for t in type_order(r["per_type"]):
            b = r["per_type"][t]
            ok_all = sum(b["ok"].values())
            out.append(f"| {t} | {b['docs']} | " + " | ".join(frac(b["ok"][f], b["docs"]) for f in FIELDS)
                       + f" | **{frac(ok_all, b['docs'] * len(FIELDS))}** |")
        out.append("")
    return out


def load_runs() -> list[dict]:
    if not RUNS_DIR.exists():
        return []
    runs = [json.loads(p.read_text(encoding="utf-8")) for p in RUNS_DIR.glob("*.json")]
    return sorted(runs, key=lambda r: (r["date"], r.get("saved_at", ""), r["label"]))


def runs_section(runs: list[dict]) -> list[str]:
    out = ["## Before / after (saved runs)", ""]
    if not runs:
        return out + ["No saved runs yet. Save one with `python experiments/evaluate.py --save-run baseline`, "
                      "change the extraction, re-run, and save again with a new label.", ""]
    out += ["Each row is a run saved with `--save-run`. Only compare rows on the same dataset.", "",
            "| Run | Date | Dataset | Method | Model | Fields correct | Wrong/invented expiry | Note |",
            "|---|---|---|---|---|---|---|---|"]
    for run in runs:
        for m, s in run["methods"].items():
            out.append(f"| {run['label']} | {run['date']} | {dataset_label(run['dataset'])} | {METHOD_NAMES.get(m, m)} | "
                       f"{', '.join(s.get('models', [])) or '–'} | {frac(s['correct_fields'], s['total_fields'])} | "
                       f"{s['expiry_dangerous']} | {run.get('note', '')} |")
    out.append("")
    # Per-type comparison for the product itself (app), or the first method if the app was not run.
    method = next((m for m in METHODS if any(m in run["methods"] for run in runs)), None)
    with_m = [run for run in runs if method in run["methods"]]
    types = type_order({t for run in with_m for t in run["methods"][method]["per_type"]})
    out += [f"All-fields accuracy per document type — {METHOD_NAMES.get(method, method)}:", "",
            "| Document type | " + " | ".join(run["label"] for run in with_m) + " |",
            "|---|" + "---|" * len(with_m)]
    for t in types:
        cells = []
        for run in with_m:
            b = run["methods"][method]["per_type"].get(t)
            cells.append(frac(sum(b["ok"].values()), b["docs"] * len(FIELDS)) if b else "–")
        out.append(f"| {t} | " + " | ".join(cells) + " |")
    out.append("")
    return out


GROUP_COLUMNS = {"kind": "Kind of document", "defects": "Defect", "handwritten_dates": "Handwritten dates",
                 "language": "Language"}


def group_sections(gt: dict, results: dict, methods: list[str]) -> list[str]:
    """Accuracy per value of extra ground-truth columns (synthetic set: defect, kind, handwriting...).
    A document with several defects counts once in each of its defects' rows."""
    out = []
    for col, title in GROUP_COLUMNS.items():
        if not any(row.get(col) for row in gt.values()):
            continue
        groups: dict[str, set] = {}
        for file, row in gt.items():
            for v in (row.get(col) or "–").split():
                groups.setdefault(v, set()).add(file)
        out += [f"## Accuracy per {title.lower()}", "",
                "| " + title + " | Docs | " + " | ".join(f"{METHOD_NAMES[m]}: fields correct | {METHOD_NAMES[m]}: wrong/invented"
                                                     for m in methods) + " |",
                "|---|---|" + "---|---|" * len(methods)]
        for v in sorted(groups):
            cells = []
            for m in methods:
                rows = [r for r in results[m]["rows"] if r["file"] in groups[v]]
                ok = sum(r["outcome"] in OK for r in rows)
                bad = sum(r["outcome"] in DANGEROUS for r in rows)
                cells += [frac(ok, len(rows)), str(bad)]
            out.append(f"| {v} | {len(groups[v])} | " + " | ".join(cells) + " |")
        out.append("")
    return out


def usage_section(results: dict, methods: list[str]) -> list[str]:
    with_usage = [m for m in methods if results[m].get("usage")]
    if not with_usage:
        return []
    out = ["## Token counts and cost", "",
           "Summed from the `usage` block saved in every raw result (`run_app.py --track-usage`, Gemini's "
           "`usage_metadata`); the raw results are committed in `experiments/results/app/`. "
           f"Price: ${PRICE_IN * 1e6:.2f} per 1M input and ${PRICE_OUT * 1e6:.2f} per 1M output tokens "
           "(Gemini 3.5 Flash-Lite, standard paid tier, [pricing](https://ai.google.dev/gemini-api/docs/pricing), "
           "checked 05 Dec 2026). The runs used the free tier (actual charge $0).", "",
           "| Method | Calls | Input tokens | Output tokens | Mean in / out per doc | Max per doc | Cost | Cost per doc |",
           "|---|---|---|---|---|---|---|---|"]
    for m in with_usage:
        u = results[m]["usage"]
        out.append(f"| {METHOD_NAMES[m]} | {u['calls']} | {u['input_tokens']:,} | {u['output_tokens']:,} | "
                   f"{u['mean_input']:,.0f} / {u['mean_output']:,.0f} | {u['max_total']:,} | "
                   f"${u['cost_usd']:.4f} | ${u['cost_per_doc_usd']:.5f} |")
    return out + [""]


def write_report(gt: dict, results: dict, runs: list[dict]) -> str:
    methods = [m for m in METHODS if m in results]
    info = dataset_info(gt)
    out = [
        "# Extraction experiment",
        "",
        f"_Generated by `experiments/evaluate.py` on {date.today().isoformat()}. "
        f"Dataset: {dataset_label(info)} documents in `ground_truth.csv`._",
        "",
    ]
    if info["real"] == 0:
        out += ["> ⚠️ **All documents are invented specimens made by the team.** These numbers show that the "
                "pipeline works end to end; they are **not** a measure of accuracy on real certificates.", ""]
    elif info["invented"]:
        out += [f"> ℹ️ {info['invented']} of {info['documents']} documents are invented specimens. "
                "See `source` in `ground_truth.csv`.", ""]
    out += [
        "Each field is compared with what is actually printed on the certificate. "
        "**Wrong** and **invented** values are dangerous (a wrong expiry date could mark an expired "
        "worker as valid). **Missed** values are safe failures: they go to manual review.",
        "",
        "Methods: **App** = the CertiKeep app's own extraction (`run_app.py`, same code as the product); "
        "**Gemini (M2 script)** and **Tesseract** = the M2 comparison (`run_gemini.py`, `run_tesseract.py`).",
        "",
        "## Summary",
        "",
        "| Metric | " + " | ".join(METHOD_NAMES[m] for m in methods) + " |",
        "|---|" + "---|" * len(methods),
    ]

    def line(label, fn):
        out.append(f"| {label} | " + " | ".join(fn(results[m]) for m in methods) + " |")

    line("Documents evaluated", lambda r: str(r["documents"]))
    line("Model", lambda r: ", ".join(r["models"]) or "–")
    for f in FIELDS:
        line(f"{LABELS[f]} accuracy", lambda r, f=f: pct(r["accuracy"][f]))
    line("**All fields correct**", lambda r: f"**{frac(r['correct_fields'], r['total_fields'])}**")
    line("**Wrong/invented expiry dates**", lambda r: f"**{r['expiry_dangerous']}**")
    line("Wrong/invented values (all fields)", lambda r: str(r["dangerous"]))
    line("…of which caught by validation rules",
         lambda r: f"{r['dangerous_caught']}/{r['dangerous']}" if r["dangerous"] else "–")
    line("Unreadable docs correctly flagged",
         lambda r: f"{r['unreadable_flagged']}/{r['unreadable_total']}" if r["unreadable_total"] else "–")
    line("Average time per document", lambda r: f"{r['avg_latency']:.1f} s")
    out.append("")
    for m in methods:
        if len(results[m]["models"]) > 1:
            out += [f"> ⚠️ **{METHOD_NAMES[m]}: documents were read by different models** "
                    f"({', '.join(results[m]['models'])}), because the backup model took over when the main one "
                    "was busy. Don't compare this run with others; re-run with `run_app.py` (no fallback by default).", ""]

    out += per_type_section(results, methods)
    out += group_sections(gt, results, methods)
    out += runs_section(runs)
    out += usage_section(results, methods)

    # M2 decision (Gemini vs Tesseract). The team still writes the final decision in docs/.
    if "gemini" in results and "tesseract" in results:
        pair = ["gemini", "tesseract"]
        key = lambda m: (results[m]["expiry_dangerous"], results[m]["dangerous"] - results[m]["dangerous_caught"],
                         -results[m]["overall"])
        best = min(pair, key=key)
        out += ["## Suggested choice (Gemini vs Tesseract)", "",
                f"Ranking rule: fewest wrong/invented expiry dates, then fewest dangerous errors that "
                f"validation would NOT catch, then highest overall accuracy → **{best}**.",
                "Check the per-document table before deciding; with 5–10 documents, one document can "
                "change the result.", ""]

    out += ["## Per-document results", ""]
    header = "| File | Field | On the document | " + " | ".join(METHOD_NAMES[m] for m in methods) + " |"
    out += [header, "|---|---|---|" + "---|" * len(methods)]
    by_key = {m: {(r["file"], r["field"]): r for r in results[m]["rows"]} for m in methods}
    for file in gt:
        for f in FIELDS:
            cells = []
            truth = None
            for m in methods:
                r = by_key[m].get((file, f))
                if r is None:
                    cells.append("–")
                    continue
                truth = r["truth"]
                cells.append(f"{mask(f, r['pred'])} {mark(r['outcome'])}")
            if all(c == "–" for c in cells):
                continue
            out.append(f"| {file} | {LABELS[f]} | {mask(f, truth)} | " + " | ".join(cells) + " |")
    out.append("")

    out += ["## Validation flags per document", "",
            "Issues found by `validation.py` (any issue → status *needs review*).", "",
            "| File | " + " | ".join(METHOD_NAMES[m] for m in methods) + " |",
            "|---|" + "---|" * len(methods)]
    for file in gt:
        cells = []
        for m in methods:
            rec = results[m].get("records", {}).get(file)
            cells.append("; ".join(rec["_issues"]) if rec and rec["_issues"] else "none")
        out.append(f"| {file} | " + " | ".join(cells) + " |")
    out.append("")
    return "\n".join(out)


def api_error(rec: dict) -> bool:
    """run_gemini.py stores {"error": ...} as raw output when the call itself failed."""
    try:
        data = json.loads(rec.get("raw") or "")
    except (TypeError, ValueError):
        return False
    return isinstance(data, dict) and set(data) == {"error"}


def save_run(label: str, note: str, gt: dict, results: dict) -> None:
    """Store this run's scores (no names, no raw text) so later runs can be compared with it."""
    if not re.fullmatch(r"[A-Za-z0-9._-]+", label):
        raise SystemExit("--save-run label may only contain letters, digits, '.', '_' and '-'")
    keep = ("documents", "models", "accuracy", "overall", "correct_fields", "total_fields", "per_type",
            "expiry_dangerous", "dangerous", "dangerous_caught", "unreadable_total", "unreadable_flagged",
            "avg_latency", "usage")
    from datetime import datetime
    run = {"label": label, "date": date.today().isoformat(), "saved_at": datetime.now().isoformat(timespec="seconds"),
           "note": note, "dataset": dataset_info(gt),
           "methods": {m: {k: r[k] for k in keep if k in r} for m, r in results.items()}}
    for m, r in results.items():
        if len(r["models"]) > 1:
            print(f"warning: {m} mixes models ({', '.join(r['models'])}) — this run is not comparable with others")
    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    path = RUNS_DIR / f"{label}.json"
    if path.exists():
        print(f"(overwriting existing run {path.name})")
    path.write_text(json.dumps(run, indent=2), encoding="utf-8")
    print(f"Saved run '{label}' to {path}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--save-run", metavar="LABEL",
                    help="save this run's scores in experiments/runs/LABEL.json for before/after comparison")
    ap.add_argument("--note", default="", help="short note stored with --save-run (what changed)")
    ap.add_argument("--dataset", metavar="DIR",
                    help="evaluate another document set laid out as DIR/ground_truth.csv, DIR/out/ (documents), "
                         "DIR/results/<method>/, DIR/runs/ -> DIR/RESULTS.md (e.g. experiments/synthetic)")
    ap.add_argument("--common", action="store_true",
                    help="score only documents that every method has a result for (fair before/after when a run "
                         "was cut short, e.g. by the daily API limit)")
    args = ap.parse_args()
    global RUNS_DIR, RESULTS_DIR
    report_path = EXPERIMENT_DIR / "RESULTS.md"
    if args.dataset:
        import common
        base = Path(args.dataset).resolve()
        common.GROUND_TRUTH, common.SCANS_DIR = base / "ground_truth.csv", base / "out"
        common.RESULTS_DIR = RESULTS_DIR = base / "results"
        RUNS_DIR, report_path = base / "runs", base / "RESULTS.md"
    from common import GROUND_TRUTH
    if not GROUND_TRUTH.exists():
        raise SystemExit("Create experiments/ground_truth.csv first (copy ground_truth.example.csv)")
    gt = load_ground_truth(GROUND_TRUTH)
    if not gt:
        raise SystemExit("ground_truth.csv has no rows (rows starting with # are ignored). Add one row per scan.")
    from common import SCANS_DIR
    # A document is scored when it has a scan or a committed result (the BG ETEM forms are not committed).
    have_result = set().union(*(set(load_records(m)) for m in METHODS))
    absent = [f for f in gt if not (SCANS_DIR / f).exists() and f not in have_result]
    if absent:
        print(f"warning: no scan file and no result for {', '.join(absent)} — left out of the evaluation")
        gt = {f: row for f, row in gt.items() if f not in absent}
    workers = load_workers()
    if args.common:
        have = [set(load_records(m)) for m in METHODS if load_records(m)]
        keep = set.intersection(*have) if have else set()
        dropped = [f for f in gt if f not in keep]
        if dropped:
            print(f"--common: {len(dropped)} document(s) left out because a method has no result for them")
        gt = {f: row for f, row in gt.items() if f in keep}
    results = {}
    for m in METHODS:
        records = load_records(m)
        # An API/network failure is not an extraction result: leave it out instead of scoring it as wrong.
        errored = [f for f, rec in records.items() if api_error(rec)]
        if errored:
            print(f"warning: {m} failed (API/network error) on {', '.join(errored)} — left out; re-run that file")
            records = {f: rec for f, rec in records.items() if f not in errored}
        if not records:
            if m != "app-before":
                print(f"(no results for {m} — run run_{m}.py first)")
            continue
        missing = [f for f in gt if f not in records]
        if missing:
            print(f"warning: {m} has no result for {', '.join(missing)}")
        if len(missing) == len(gt):
            print(f"  -> none of the file names in ground_truth.csv match the {m} results "
                  f"({', '.join(sorted(records)[:4])} ...). Check the 'file' column.")
            continue
        r = evaluate(gt, records, workers)
        r["records"] = records
        results[m] = r
        print(f"{m:10s} overall {pct(r['overall'])}, wrong/invented expiry dates: {r['expiry_dangerous']}, "
              f"dangerous caught by validation: {r['dangerous_caught']}/{r['dangerous']}")
    if not results:
        raise SystemExit("Nothing to evaluate.")

    if args.save_run:
        save_run(args.save_run, args.note, gt, results)
    report = write_report(gt, results, load_runs())
    report_path.write_text(report, encoding="utf-8")
    summary = {m: {k: v for k, v in r.items() if k not in {"rows", "records"}} for m, r in results.items()}
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    (RESULTS_DIR / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"Wrote {report_path} and {RESULTS_DIR / 'summary.json'}")


if __name__ == "__main__":
    main()
