#!/usr/bin/env python3
"""Score the MIDV-2020 runs against the dataset's labels and write experiments/midv/RESULTS.md.

    python experiments/midv/evaluate.py

Runs (folders in experiments/midv/results/, raw outputs, committed):
  app-v2      the app at commit 26cdbe4 (prompt-v2), before the ID changes   -> set "sample"
  app-v3      the app now (prompt-v3-ids, eb565ca + 2982dc6)                  -> set "sample"
  tesseract   Tesseract + rules, no AI (experiments/run_tesseract.py)         -> set "sample"
  srb100-v3   first ID run, 100 Serbian passport photos (ID_SCAN_ANALYSIS.md) -> set "srb100"

Outcomes per field, as in experiments/evaluate.py:
  correct / abstained_ok   right value, or nothing printed and nothing returned
  missed                   printed but not returned            (safe: goes to manual review)
  wrong / invented         a different value, or a value where nothing is printed   (DANGEROUS)
  not asked                the version did not extract this field (ID fields before prompt-v3)
"""
from __future__ import annotations

import csv
import difflib
import json
import re
import sys
import unicodedata
from collections import defaultdict
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from common import normalize_date  # noqa: E402

RESULTS = HERE / "results"
GROUND_TRUTH = HERE / "ground_truth.csv"
REPORT = HERE / "RESULTS.md"
SUMMARY = HERE / "summary.json"

RUNS = {  # folder -> (label, ground-truth set)
    "app-v2": ("App before (prompt-v2, 26cdbe4)", "sample"),
    "app-v3": ("App after (prompt-v3-ids, 2982dc6)", "sample"),
    "app-v4": ("App with fixes (handwriting rule, renewal date)", "sample"),
    "tesseract": ("Tesseract (no AI)", "sample"),
    "srb100-v3": ("App, first ID run (prompt-v3-ids)", "srb100"),
}
CORE = ["worker_name", "certificate_type", "issue_date", "expiry_date"]
ID_FIELDS = ["date_of_birth", "id_number", "sex"]
FIELDS = CORE + ID_FIELDS
LABELS = {"worker_name": "Name", "certificate_type": "Type", "issue_date": "Issue", "expiry_date": "Expiry",
          "date_of_birth": "Birth", "id_number": "Doc no.", "sex": "Sex"}
OK = {"correct", "abstained_ok"}
DANGEROUS = {"wrong", "invented"}
# Cards that print two numbers with equal prominence: either one counts as the document number.
#  esp_id: "DNI NÚM" (personal number) and "IDESP" (card number, the one in the MRZ). The app returns
#  one or the other depending on the card; the report counts how often it took each.
TWO_NUMBER_TYPES = {"esp_id"}
# Gemini 3.5 Flash-Lite, standard paid tier (https://ai.google.dev/gemini-api/docs/pricing, checked 05 Dec 2026)
PRICE_IN, PRICE_OUT = 0.30 / 1e6, 2.50 / 1e6

CYRILLIC = dict(zip("абвгдезийклмнопрстуфыэ", "abvgdeziiklmnoprstufye")) | {
    "ё": "e", "ж": "zh", "х": "kh", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "shch", "ъ": "ie", "ь": "",
    "ю": "iu", "я": "ia"}
GREEK = dict(zip("αβγδεζηικλμνξοπρστυφω", "avgdeziiklmnxoprstyfo")) | {
    "θ": "th", "χ": "ch", "ψ": "ps", "ς": "s"}
OTHER = {"ə": "e", "ı": "i", "ø": "o", "æ": "ae", "ß": "ss", "đ": "d", "ł": "l"}


# --------------------------------------------------------------------------- comparison
def latin(text: str) -> str:
    """Lower-case, accents removed, Cyrillic/Greek transliterated, only letters and spaces."""
    t = unicodedata.normalize("NFKD", text.lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = "".join(CYRILLIC.get(c) or GREEK.get(c) or OTHER.get(c) or c for c in t)
    return re.sub(r"[^a-z ]+", " ", t)


def tokens(name: str) -> list[str]:
    return latin(name).split()


def name_ok(truth: str, variants: list[str], pred: str) -> bool:
    """Right if the prediction has the same name tokens (any order) as the main name or a printed
    variant, or contains the surname(s) and the first given name of one of them (extra tokens such as
    a patronymic or a second surname are allowed)."""
    p = tokens(pred)
    for cand in [truth, *variants]:
        c = tokens(cand)
        if sorted(c) == sorted(p):
            return True
        if "".join(c) in ("".join(p), "".join(p[1:] + p[:1]), "".join(p[-1:] + p[:-1])):
            return True                     # same letters, different spacing (label typo "DOROTEALALIĆ")
        if c and c[0] in p and c[-1] in p and len(p) <= len(c) + 2:
            return True
    return False


def name_close(truth: str, variants: list[str], pred: str) -> bool:
    """Wrong but at most a letter or two off (transliteration, one misread letter)."""
    p = " ".join(sorted(tokens(pred)))
    return any(difflib.SequenceMatcher(None, " ".join(sorted(tokens(c))), p).ratio() >= 0.85
               for c in [truth, *variants])


def number_key(v: str | None) -> str:
    return re.sub(r"[^A-Z0-9]", "", (v or "").upper())


def truth_of(row: dict, field: str):
    if field == "certificate_type":
        return "other"                      # identity documents are always "other" in the app
    return row.get(field) or None


def pred_of(rec: dict, field: str):
    f = rec.get("fields", {}).get(field)
    if f is None:
        return "__not_asked__"
    v = f.get("value")
    if v in (None, ""):
        return None
    if field.endswith("_date") or field == "date_of_birth":
        return normalize_date(v) or v
    return str(v).strip()


def same(row: dict, field: str, truth: str, pred: str) -> bool:
    if field == "worker_name":
        return name_ok(truth, [v for v in row["name_variants"].split("|") if v], pred)
    if field == "id_number":
        ok = {number_key(truth)}
        if row["doc_type"] in TWO_NUMBER_TYPES:
            ok.add(number_key(row["personal_number"]))
        return number_key(pred) in ok
    if field == "sex":
        return pred.upper()[:1] == truth
    return pred == truth


def classify(row: dict, field: str, rec: dict) -> str:
    if field in row["unscored"].split():
        return "unscored"
    truth, pred = truth_of(row, field), pred_of(rec, field)
    if pred == "__not_asked__":
        return "not_asked"
    if truth is None:
        return "abstained_ok" if pred is None else "invented"
    if pred is None:
        return "missed"
    return "correct" if same(row, field, truth, pred) else "wrong"


# --------------------------------------------------------------------------- loading
def load_truth() -> dict[str, dict]:
    with GROUND_TRUTH.open(newline="", encoding="utf-8") as fh:
        return {r["file"]: r for r in csv.DictReader(fh)}


def load_run(folder: str) -> dict[str, dict]:
    d = RESULTS / folder
    if not d.exists():
        return {}
    recs = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(d.glob("*.json"))]
    return {r["file"]: r for r in recs}


def score(truth: dict, recs: dict, set_name: str) -> dict:
    rows = [r for r in truth.values() if r["set"] == set_name]
    out = {"docs": 0, "missing": [], "cells": [], "usage": [], "latency": [], "models": set()}
    for row in rows:
        rec = recs.get(row["file"])
        if rec is None:
            out["missing"].append(row["file"])
            continue
        out["docs"] += 1
        out["latency"].append(rec.get("latency_s") or 0)
        if rec.get("model"):
            out["models"].add(rec["model"])
        if rec.get("usage"):
            out["usage"].append(rec["usage"])
        for f in FIELDS:
            o = classify(row, f, rec)
            pred = pred_of(rec, f)
            out["cells"].append({"file": row["file"], "doc_type": row["doc_type"], "capture": row["capture"],
                                 "field": f, "outcome": o, "truth": truth_of(row, f),
                                 "pred": None if pred == "__not_asked__" else pred,
                                 "close": f == "worker_name" and o == "wrong" and name_close(
                                     row["worker_name"], [v for v in row["name_variants"].split("|") if v], pred)})
    return out


# --------------------------------------------------------------------------- formatting
def tally(cells, field=None, **where):
    cs = [c for c in cells if (field is None or c["field"] == field)
          and all(c[k] == v for k, v in where.items()) and c["outcome"] not in ("unscored", "not_asked")]
    ok = sum(c["outcome"] in OK for c in cs)
    bad = sum(c["outcome"] in DANGEROUS for c in cs)
    return ok, len(cs), bad


def frac(ok, n):
    return f"{ok}/{n} ({ok / n * 100:.0f}%)" if n else "–"


def cell(cells, field=None, **where):
    ok, n, _ = tally(cells, field, **where)
    if n == 0:
        asked = [c for c in cells if (field is None or c["field"] == field)
                 and all(c[k] == v for k, v in where.items())]
        return "not asked" if asked and all(c["outcome"] == "not_asked" for c in asked) else "–"
    return frac(ok, n)


def usage_stats(usages: list[dict]) -> dict | None:
    if not usages:
        return None
    ins = [u.get("prompt_token_count", 0) for u in usages]
    outs = [u.get("candidates_token_count", 0) + u.get("thoughts_token_count", 0) for u in usages]
    cost = sum(ins) * PRICE_IN + sum(outs) * PRICE_OUT
    return {"calls": len(usages), "input": sum(ins), "output": sum(outs), "mean_input": sum(ins) / len(ins),
            "mean_output": sum(outs) / len(outs), "max_total": max(i + o for i, o in zip(ins, outs)),
            "cost": cost, "cost_per_doc": cost / len(usages)}


def main() -> None:
    truth = load_truth()
    types = sorted({r["doc_type"] for r in truth.values() if r["set"] == "sample"})
    scored = {k: score(truth, load_run(k), s) for k, (_, s) in RUNS.items()}
    present = [k for k in RUNS if scored[k]["docs"]]
    sample_runs = [k for k in present if RUNS[k][1] == "sample"]

    L = ["# ID documents experiment (MIDV-2020)", "",
         f"_Generated by `experiments/midv/evaluate.py` on {date.today().isoformat()}._", "",
         "**Dataset.** [MIDV-2020](https://arxiv.org/abs/2107.00396) (CC BY-SA 2.5): 1,000 mock identity "
         "documents of 10 types, with every text field labelled by the authors. The ground truth "
         "(`ground_truth.csv`) is built **from those labels by script** (`sample.py`), not typed by us.",
         "",
         "- **`sample` set (100 documents):** all 10 types × 5 phone photos + 5 flatbed scans, 100 different "
         "people. The photos cover the dataset's hard conditions: projective distortion, low light, highlight/glare, "
         "outdoors, cluttered background.",
         "- **`srb100` set (100 documents):** the 100 Serbian passport photos of the first ID run "
         "(`ID_SCAN_ANALYSIS.md`), now scored against the labels.", "",
         "Runs: " + "; ".join(f"**{RUNS[k][0]}** = `results/{k}/`" for k in present) + ". "
         "Raw outputs (one JSON per document, with the model's raw answer and token counts) are committed "
         "in those folders. Images: `bash experiments/midv/download.sh` then `python experiments/midv/sample.py`.",
         "",
         "**Wrong / invented** values are dangerous (a wrong expiry date could mark an expired document as valid); "
         "**missed** values are safe (they go to manual review). Empty in the ground truth = nothing printed "
         "(Estonian IDs print no issue date; Russian internal passports print no issue or expiry date on the "
         "photo page). Not scored: the Spanish ID issue date (only a 6-digit code in the hologram).", "",
         "Names: accents ignored, Cyrillic/Greek transliterated, any order; a patronymic or second surname "
         "may be added. *Close* = wrong but ≥ 85% similar (usually a transliteration variant).", ""]

    # ---- summary
    L += ["## Summary", "", "| Metric | " + " | ".join(RUNS[k][0] for k in present) + " |",
          "|---|" + "---|" * len(present)]

    def srow(label, fn):
        L.append(f"| {label} | " + " | ".join(fn(scored[k]) for k in present) + " |")

    srow("Set", lambda s: next(RUNS[k][1] for k in present if scored[k] is s))
    srow("Documents scored", lambda s: str(s["docs"]))
    srow("Model", lambda s: ", ".join(sorted(s["models"])) or "–")
    for f in FIELDS:
        srow(f"{LABELS[f]} correct", lambda s, f=f: cell(s["cells"], f))
    srow("**Core fields correct** (name, type, issue, expiry)",
         lambda s: "**" + frac(*[sum(x) for x in zip(*[tally(s["cells"], f)[:2] for f in CORE])]) + "**")
    srow("**Wrong/invented expiry dates**", lambda s: f"**{tally(s['cells'], 'expiry_date')[2]}**")
    srow("Wrong/invented values, all fields", lambda s: str(sum(c["outcome"] in DANGEROUS for c in s["cells"])))
    srow("…of which names only ≥ 85% similar (close)", lambda s: str(sum(c["close"] for c in s["cells"])))
    srow("Missed values (safe)", lambda s: str(sum(c["outcome"] == "missed" for c in s["cells"])))
    srow("Average time per document",
         lambda s: f"{sum(s['latency']) / len(s['latency']):.1f} s" if s["latency"] else "–")
    L.append("")

    # ---- per type, per run
    L += ["## Accuracy per document type", "",
          "Fields correct per type (an empty field counts as correct when nothing is printed).", ""]
    for k in sample_runs:
        cs = scored[k]["cells"]
        L += [f"### {RUNS[k][0]}", "", "| Type | Docs | " + " | ".join(LABELS[f] for f in FIELDS)
              + " | Core fields | Wrong/invented |", "|---|---|" + "---|" * (len(FIELDS) + 2)]
        for t in types:
            docs = len({c["file"] for c in cs if c["doc_type"] == t})
            core = [sum(x) for x in zip(*[tally(cs, f, doc_type=t)[:2] for f in CORE])]
            bad = sum(c["outcome"] in DANGEROUS for c in cs if c["doc_type"] == t)
            L.append(f"| {t} | {docs} | " + " | ".join(cell(cs, f, doc_type=t) for f in FIELDS)
                     + f" | **{frac(*core)}** | {bad} |")
        L.append("")

    # ---- before / after per type
    if len(sample_runs) > 1:
        L += ["## Before / after per document type", "",
              "Core fields correct (name, type, issue, expiry), same 100 documents. ID-only fields "
              "(birth, document number, sex) are in the tables above; prompt-v2 did not extract them.", "",
              "| Type | " + " | ".join(RUNS[k][0] for k in sample_runs) + " |", "|---|" + "---|" * len(sample_runs)]
        for t in types + [None]:
            vals = []
            for k in sample_runs:
                w = {"doc_type": t} if t else {}
                core = [sum(x) for x in zip(*[tally(scored[k]["cells"], f, **w)[:2] for f in CORE])]
                bad = sum(tally(scored[k]["cells"], f, **w)[2] for f in CORE)
                vals.append(f"{frac(*core)}, {bad} dangerous")
            L.append(f"| {t or '**all**'} | " + " | ".join(vals) + " |")
        L.append("")

    # ---- capture
    L += ["## Photos vs scans", "", "| Run | Capture | Docs | Core fields | All asked fields | Wrong/invented |",
          "|---|---|---|---|---|---|"]
    for k in sample_runs:
        cs = scored[k]["cells"]
        for cap in ("photo", "scan"):
            docs = len({c["file"] for c in cs if c["capture"] == cap})
            core = [sum(x) for x in zip(*[tally(cs, f, capture=cap)[:2] for f in CORE])]
            ok, n, bad = tally(cs, None, capture=cap)
            L.append(f"| {RUNS[k][0]} | {cap} | {docs} | {frac(*core)} | {frac(ok, n)} | {bad} |")
    L.append("")

    # ---- tokens and cost
    L += ["## Token counts and cost", "",
          "Summed from the `usage` block saved with every result (`--track-usage`, Gemini's `usage_metadata`). "
          f"Price: ${PRICE_IN * 1e6:.2f} per 1M input and ${PRICE_OUT * 1e6:.2f} per 1M output tokens "
          "(Gemini 3.5 Flash-Lite, standard paid tier, "
          "[pricing](https://ai.google.dev/gemini-api/docs/pricing), checked 05 Dec 2026). Output includes "
          "thinking tokens when reported. Runs were on the free tier (actual charge $0).", "",
          "| Run | Calls with counts | Input tokens | Output tokens | Mean in / out per doc | Max per doc | Cost | Cost per doc |",
          "|---|---|---|---|---|---|---|---|"]
    for k in present:
        u = usage_stats(scored[k]["usage"])
        if u:
            L.append(f"| {RUNS[k][0]} | {u['calls']} | {u['input']:,} | {u['output']:,} | "
                     f"{u['mean_input']:,.0f} / {u['mean_output']:,.0f} | {u['max_total']:,} | ${u['cost']:.4f} | "
                     f"${u['cost_per_doc']:.5f} |")
        else:
            L.append(f"| {RUNS[k][0]} | 0 | – | – | – | – | – | – (version had no token tracking) |")
    L.append("")

    # ---- every error
    L += ["## Every wrong, invented or missed value", "",
          "Names here are the dataset's invented people, not real persons.", ""]
    for k in present:
        errs = [c for c in scored[k]["cells"] if c["outcome"] in DANGEROUS | {"missed"}]
        L += [f"### {RUNS[k][0]} ({len(errs)})", ""]
        if not errs:
            L += ["None.", ""]
            continue
        L += ["| File | Field | On the document | Extracted | Outcome |", "|---|---|---|---|---|"]
        for c in errs:
            o = c["outcome"] + (" (close)" if c["close"] else "")
            L.append(f"| {c['file']} | {LABELS[c['field']]} | {c['truth'] or '–'} | {c['pred'] or '–'} | {o} |")
        L.append("")
        if scored[k]["missing"]:
            L += [f"Not run / failed ({len(scored[k]['missing'])}): " + ", ".join(scored[k]["missing"]), ""]

    REPORT.write_text("\n".join(L), encoding="utf-8")
    summary = {}
    for k in present:
        s = scored[k]
        summary[k] = {
            "label": RUNS[k][0], "set": RUNS[k][1], "documents": s["docs"], "models": sorted(s["models"]),
            "per_field": {f: dict(zip(("ok", "scored", "dangerous"), tally(s["cells"], f))) for f in FIELDS},
            "per_type": {t: {f: dict(zip(("ok", "scored", "dangerous"), tally(s["cells"], f, doc_type=t)))
                             for f in FIELDS} for t in sorted({c["doc_type"] for c in s["cells"]})},
            "usage": usage_stats(s["usage"]),
        }
    SUMMARY.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"wrote {REPORT.relative_to(HERE.parents[1])} ({', '.join(present)})")


if __name__ == "__main__":
    main()
