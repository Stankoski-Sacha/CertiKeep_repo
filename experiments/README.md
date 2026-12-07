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
| `evaluate.py` | Compares every method with the ground truth and writes `RESULTS.md` (summary, accuracy per document type, before/after runs). Validation uses the app's own rules (`certikeep/domain.py`) |
| `runs/` | Saved scores of earlier runs (`evaluate.py --save-run LABEL`), used for the before/after table. No names or raw text. |
| `common.py` | Shared helpers: date parsing (FR/DE/EN) and file handling. Certificate types and name matching come from `certikeep/domain.py` |
| `ground_truth.csv` | What is printed on each document, typed by a person. `source` says where it comes from; anything marked `synthetic` / `specimen` counts as invented |
| `workers.csv` | Names of known workers (pseudonyms for real documents) |
| `synthetic/` | Generator for 100+ synthetic certificates and their defective copies, see [below](#synthetic-certificates-100-with-defects) |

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
behaves (backup included). The report warns when a run mixes models or prompts.

Each result stores a hash of the prompt. If the free-tier daily limit runs out, `run_app.py` stops
instead of failing every remaining document; run it again the next day with `--resume` to read only
the documents that have no result from the same model and prompt yet.

After a change to how the app *parses* the answer (`parse_response`), not to the prompt,
`run_app.py --reparse` applies the new code to the saved raw answers without calling Gemini.

`RESULTS.md` then shows both runs side by side, overall and per document type. Only compare runs
on the same set of documents (the table shows the dataset of each run). If every document in
`ground_truth.csv` is invented, the report says so at the top: those numbers only show that the
pipeline works, not how accurate it is on real certificates.

Real certificates: replace the name with a pseudonym (and add it to `workers.csv`), set `source`
to where it came from (e.g. `redacted, Company A, received 2026-12-03`), use a paid-tier Gemini key,
and do not commit the scan.

## Synthetic certificates (100+) with defects

Two scripts in `synthetic/` build a large test set with known answers, so nobody has to type
ground truth by hand:

| Script | What it does |
|---|---|
| `synthetic/generate.py` | Fills our own certificate templates (first aid, working at height, scaffolding, crane, electrical, medical fitness; EN / FR / DE; table or prose layout) and the BG ETEM S271 forklift form with random names (Faker) and random dates. Writes `scans/synth_*.png`, one `ground_truth.csv` row per file, and adds the fake company's workers to `workers.csv` |
| `synthetic/add_defects.py` | Makes copies of each `synth_*.png` with one defect each: `blur`, `rotation`, `shadow`, `glare`, `low_res`, `stamp`, `folded` (shadow uses Augraphy). Writes `scans/synth_*__<defect>.jpg` and a ground-truth row per copy, with `defect=<name>` at the start of `notes` |

```bash
pip install -r experiments/requirements.txt                # adds Faker, numpy, Augraphy
python experiments/synthetic/generate.py --count 120 --seed 2026
python experiments/synthetic/add_defects.py --per-doc 2 --seed 2026   # 2 random defects per document
python experiments/run_app.py --track-usage
python experiments/evaluate.py --save-run synthetic-v1 --note "120 synthetic + 240 with defects"
```

- **Same seed, same set.** Both scripts are deterministic, so the images do not need to be
  committed: `scans/synth_*` is git-ignored, and anyone can re-create the set from the two commands
  above. `synthetic/last_run.json` records the seed, the files and the worker list of the last run.
- **Re-running replaces the previous set.** `generate.py` first removes every `synth_*` file, its
  ground-truth rows and the workers it added last time; `add_defects.py` does the same for the
  defect copies. Hand-typed rows in `ground_truth.csv` are never touched.
- **Tricky cases on purpose**, listed in each row's `notes`: day ≤ 12 dates (04.03 vs 03.04),
  four date formats (`04.03.2026`, `04/03/2026`, `04-03-2026`, `4 March 2026`), birth and signing
  dates as distractors, the job title on medical certificates ("Crane operator" is not a crane
  certificate), no printed expiry date (about 12%; the ground truth leaves expiry empty, we never
  compute it), handwriting-style values, names printed as `SURNAME, Given`, and about 10% of
  documents for a person who is not in `workers.csv`.
- **BG ETEM form.** The blank form is not in the repo. Put the official blank
  BG ETEM S271 (07/23) PDF at `experiments/synthetic/bgetem_s271_blank.pdf` (or pass
  `--bgetem-form <path>`); about 20% of the documents then use it (`--bgetem-share`). Its page 2, the
  "Ausbildung" side, is filled (page 1 is the cover; change with `--bgetem-page`). The field
  positions were measured on our filled copies of the 07/23 version; check one output by eye if you
  use another version. Without the PDF the script says so and uses only our own templates. The
  form has no expiry field, so those rows have an empty expiry date.
- **Fonts.** On macOS the script finds Helvetica/Arial and Bradley Hand on its own. Elsewhere pass
  `--font`, `--bold-font` and `--hand-font` with paths to `.ttf` files.
- **Readability.** Defects are strong but every value stays readable for a person, so the ground
  truth keeps `readable = yes`. Look at a few copies after changing a strength in `add_defects.py`.
- **Results per defect.** The defect is in `notes`; `evaluate.py` currently groups by certificate
  type only.
- Every page carries a "SPECIMEN / MUSTER - synthetic test document" footer, and issuers are
  invented ("Example Safety Training Centre").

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
