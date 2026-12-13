# M2 experiment: Gemini (vision AI) vs Tesseract (local OCR + rules)

**Question:** which approach reads worker certificates more reliably — names, certificate
types, issue dates and expiry dates — on real scans and phone photos?

Both approaches get exactly the same images. Their output is compared field by field with
what is actually printed on each document (`ground_truth.csv`). Wrong or invented expiry
dates count as the most serious error, because they could mark an expired worker as valid.

## Files

| File | What it does |
|---|---|
| `run_app.py` | **M4:** runs the CertiKeep app's own extraction (`certikeep/extraction.py`) on every scan — measures exactly what the product does |
| `run_gemini.py` | Approach A (M2): sends each image to Gemini and asks for JSON |
| `run_tesseract.py` | Approach B (M2): Tesseract OCR + transparent rules (`ocr_rules.py`) |
| `evaluate.py` | Compares every method with the ground truth and writes `RESULTS.md` (summary, accuracy per document type, before/after runs) |
| `runs/` | Saved scores of earlier runs (`evaluate.py --save-run LABEL`), used for the before/after table. No names or raw text. |
| `validation.py` | Checks in code (expiry after issue, plausible range, known worker, low confidence) + status rules |
| `common.py` | Shared helpers: date parsing (FR/DE/EN), certificate types, file handling |
| `ground_truth.csv` | What is printed on each document, typed by a person. `source` says where it comes from; anything marked `synthetic` / `specimen` counts as invented |
| `workers.csv` | Names of known workers (pseudonyms for real documents) |

## M4: measuring the app before and after a change

```bash
python experiments/run_app.py                                   # app's extraction on every scan
python experiments/evaluate.py --save-run baseline --note "M3 prompt, gemini-3.5-flash-lite"
# ... change certikeep/extraction.py (prompt, model, preprocessing) ...
python experiments/run_app.py
python experiments/evaluate.py --save-run prompt-v2 --note "what changed"
```

`run_app.py` switches off the app's backup model by default: if the main model is busy, the
document is retried and, if it still fails, left out — never read by another model. Otherwise one run
can silently mix two models and before/after comparisons mean nothing. Options:
`--model <name>` to measure another model, `--with-fallback` to measure the product exactly as it
behaves (backup included). The report warns when a run mixes models.

`RESULTS.md` then shows both runs side by side, overall and per document type. Only compare runs
on the same set of documents (the table shows the dataset of each run). If every document in
`ground_truth.csv` is invented, the report says so at the top: those numbers only show that the
pipeline works, not how accurate it is on real certificates.

Real certificates: replace the name with a pseudonym (and add it to `workers.csv`), set `source`
to where it came from (e.g. `redacted, Company A, received 2026-12-03`), use a paid-tier Gemini key,
and do not commit the scan.

## Steps

### 1. Install (once)

```bash
pip install -r experiments/requirements.txt
```

Tesseract itself is a separate program:
- **Windows:** installer from https://github.com/UB-Mannheim/tesseract/wiki (tick French + German), then add it to PATH
- **macOS:** `brew install tesseract tesseract-lang`
- **Linux:** `sudo apt install tesseract-ocr tesseract-ocr-fra tesseract-ocr-deu`

For PDF scans you also need `pdftoppm` (poppler): `brew install poppler` / `sudo apt install poppler-utils` /
on Windows the poppler release from https://github.com/oschwartz10612/poppler-windows.

### 2. Add the scans

Put 5–10 certificates in `experiments/scans/` (jpg, png or pdf). Aim for a mix:
a clean PDF, a flatbed scan, a phone photo, one in French, one in German, and **one deliberately
blurry photo** (to check that it ends up as "needs review" instead of a guess).

Use your own certificates or ones from people who agreed. Black out ID numbers, addresses and
any medical details before running anything — the Gemini free tier may use inputs to improve
Google's products.

### 3. Write the ground truth

```bash
cp experiments/ground_truth.example.csv experiments/ground_truth.csv
cp experiments/workers.example.csv experiments/workers.csv
```

In `ground_truth.csv`, one row per scan, typed by a person looking at the document:

- `file`: file name in `scans/`
- `worker_name`, `issue_date`, `expiry_date` (YYYY-MM-DD) exactly as printed. **Leave empty if it is not printed** (e.g. only "valid 3 years").
- `certificate_type`: one of `medical_fitness, first_aid, working_at_height, forklift, electrical, scaffolding, crane, asbestos, safety_training, other`
- `readable`: `no` for the deliberately unreadable photo
- `source`: where the scan comes from (e.g. "own certificate, Luc") — this makes it traceable

In `workers.csv`, list the names of the people whose certificates you use (this is the
"known workers" list the validation checks names against).

Do this **before** looking at any model output, so the ground truth isn't influenced by it.

### 4. Run both approaches

```bash
python experiments/run_tesseract.py
export GEMINI_API_KEY=...            # free key: https://aistudio.google.com/apikey
python experiments/run_gemini.py     # waits a few seconds between files (free-tier limit)
```

Optional: `--model <name>` to try another Gemini model (default `gemini-3.8-flash`; check AI Studio for which models are on the free tier).

### 5. Evaluate

```bash
python experiments/evaluate.py
```

This writes `experiments/RESULTS.md` (names shown as initials only) and `results/summary.json`.
Commit those two files, then write the decision in `docs/submission-one-page.md`.

## Privacy

`scans/`, `ground_truth.csv`, `workers.csv` and the raw outputs in `results/gemini/` and
`results/tesseract/` are git-ignored because they contain names. Keep them in the team's private
drive so we can show them if the teaching team asks.

## Tests

```bash
python -m unittest discover tests
```

## ID documents (MIDV-2020)

Accuracy on identity documents, scored against the MIDV-2020 dataset's own labels, before/after the ID
prompt and against Tesseract: see [`midv/README.md`](midv/README.md) and [`midv/RESULTS.md`](midv/RESULTS.md).

## Raw outputs and token counts

Every result file in `results/<method>/` (and `midv/results/<run>/`) is committed: extracted values, the
model's raw answer and, with `run_app.py --track-usage`, Gemini's token counts. `RESULTS.md` sums them into
the cost per document. Results of real documents (`real_*`) are never committed.
