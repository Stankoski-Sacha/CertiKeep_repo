# M4 checklist

Built from the M3 feedback and the state of the repo on 2026-11-28 (local + GitHub branches `main` and `Matteo`).
Tick items as you go. Owner / due columns are for the team to fill.

## Already done

- [x] Experiment measures the app's own extraction (`experiments/run_app.py`), per document type, with saved before/after runs. On `Matteo` (576560f).
- [x] Baseline on the 9 invented specimens: app 36/36, Gemini M2 35/36, Tesseract 34/36 (pipeline check only, flagged as invented in `RESULTS.md`).
- [x] First cost estimate (Sacha, on `main`, 85cf4aa). Needs fixes, see section D.
- [x] App, tests (40 pass), human confirmation, audit trail, UX: praised in M3. Keep that standard.

## A. Interviews with construction companies (highest priority)

The grader: "without them the business case has no basis".

| | Task | Owner | Due |
|---|---|---|---|
| [ ] | 3–5 interviews with **construction** firms (A and B in `PROJECT_LOG.md` are not construction) | | |
| [ ] | Log each one in the `PROJECT_LOG.md` table: sector, size, role, how reached, format, date, interviewer | | |
| [ ] | Ask in each interview: how they track certificates today, time spent, what they would pay, whether they can share redacted certificates | | |
| [ ] | Fill the `[sector]` and `[date]` placeholders still open for interviews A and B | | |
| [ ] | Update "What we learned" with the new interviews | | |

## B. Real or redacted certificates

| | Task | Owner | Due |
|---|---|---|---|
| [ ] | Collect 10–20 real certificates (first aid, forklift, working at height…) from companies or a training provider | | |
| [ ] | Mix: phone photos, scans, PDFs, FR/DE/EN, at least one deliberately blurry | | |
| [ ] | Keep the permission email from each source (private, available on request) | | |
| [ ] | Replace names with pseudonyms, add them to `experiments/workers.csv` | | |
| [ ] | Ground truth typed **before** running the model; `source` column filled (e.g. `redacted, Company A, received 2026-12-03`) | | |
| [ ] | Make sure real scans are **not committed** (add a git-ignore rule for them; today all of `experiments/scans/` is tracked) | | |
| [ ] | Use a **paid-tier** Gemini key for real documents | | |
| [ ] | `specimen_blurry.png` is listed in `ground_truth.csv` but the file doesn't exist: add it or remove the row | | |

## C. Accuracy results (core of M4)

| | Task | Owner | Due |
|---|---|---|---|
| [ ] | `run_app.py` + `evaluate.py --save-run baseline-real` on the real set | | |
| [ ] | Look at the failures per document type and decide what to change (prompt, model, preprocessing) | | |
| [ ] | Make the change, re-run, `--save-run <name>` → before/after table in `RESULTS.md` | | |
| [ ] | Commit `experiments/RESULTS.md`, `experiments/runs/`, `experiments/results/summary.json` | | |
| [ ] | Fill the one-page (`docs/submission-one-page.md`): setup `[N]`, results table (still `[ ]`), decision, limitations. Add the per-type and before/after results, not only Gemini vs Tesseract | | |
| [ ] | Add a "Test data" section: source table per document, how the data was handled, "originals can be shown on request" | | |

## D. Business numbers

Sacha's estimate on `main` is a good start. To fix:

| | Task | Owner | Due |
|---|---|---|---|
| [ ] | Model: the estimate uses Gemini 3.6 Flash, but the app's default is `gemini-3.5-flash-lite` (3.6 Flash is only the fallback). Use the model actually used | | |
| [ ] | Tokens: 1700 in / 700 out are estimates. Measure them (Gemini returns `usage_metadata` per call) on the real set | | |
| [ ] | Prices: add the source link and the date checked | | |
| [ ] | Arithmetic: 4.08M × $0.75 = $3.06 and 1.68M × $3.75 = $6.30, so $9.36 (table shows rounded 4M / 1.6M) | | |
| [ ] | Volume: 200 certificates/month vs 160/year in the template. Base it on the interviews | | |
| [ ] | **Cost per document** (one line) | | |
| [ ] | **Hosting cost** (server, database, file storage, backups) | | |
| [ ] | **Price** per company per month, and the margin over cost | | |
| [ ] | Fill `Cost estimate — [date]` | | |

## E. Data protection (personal data)

| | Task | Owner | Due |
|---|---|---|---|
| [ ] | Short section: worker certificates are personal data (GDPR) | | |
| [ ] | Paid Gemini tier (inputs not used to improve Google's products), Google's data processing terms, EU data location if available | | |
| [ ] | Data processing agreement between CertiKeep and each customer | | |
| [ ] | Retention and deletion of scans; who can see them; informing workers | | |
| [ ] | How we handled the real test documents (pseudonyms, local only, deleted after grading) | | |

## F. Team

| | Task | Owner | Due |
|---|---|---|---|
| [ ] | Rewrite "Who did what" with concrete work: files, features, decisions (now e.g. "Made the architecture") | Each person | |
| [ ] | Fill the `[owner]` / `[date]` placeholders in the MVP plan of the one-page | | |
| [ ] | Code walkthrough: each person explains their part to the others, so anyone can answer on any part at the presentation | All | |

## G. Video

| | Task | Owner | Due |
|---|---|---|---|
| [ ] | Write a short script: one sentence per step on what happens and why | | |
| [ ] | Record the backup video with **screen + voice narration** | | |
| [ ] | Show real (pseudonymised) certificates, the review screen, a rejected wrong date, and the before/after results | | |
| [ ] | Upload (unlisted) and link it in the M4 summary | | |

## H. Repo housekeeping

| | Task | Owner | Due |
|---|---|---|---|
| [ ] | Merge `Matteo` (experiments) and `main` (cost estimate). They have diverged | | |
| [ ] | README: update the "M2 experiment" section for M4 (`run_app.py`, before/after) | | |
| [ ] | `PROJECT_LOG.md` TODO: exact STATEC numbers (Lustat DF_D1301) and reference year | | |
| [ ] | `docs/m3-summary.pdf` is untracked: commit it or delete it | | |
| [ ] | Write `docs/m4-summary.md` (+ PDF), run tests, tag `m4` | | |
| [ ] | Check the official M4 requirements and deadline for anything not covered here | | |
