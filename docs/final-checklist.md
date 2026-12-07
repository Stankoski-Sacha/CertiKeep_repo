# Final submission checklist

Hard deadline: **Sunday 13 December 2026, 23:59**. Whatever is tagged `final-submission` and submitted as two PDFs by then is what gets graded.
Presentation: Wednesday 16 December (not part of the deadline, but the slides PDF is).

Built from the M4 feedback, the final-submission brief and the repo state on 2026-12-05.
Owner / due columns are for the team to fill.

## Suggested timeline

| Days | Focus |
|---|---|
| Sat 5 – Sun 6 | Collect real certificates (A), write the synthetic generator (B), start app fixes (D) |
| Mon 7 – Tue 8 | Generate 100+ synthetic docs, add defects, optional MIDV-2020; type ground truth for real docs |
| Wed 9 | Full run: before / after / Tesseract, per document type; save raw outputs + tokens (E) |
| Thu 10 | Report draft: all sections (G) |
| Fri 11 | Slides (H), README check, final numbers in the report |
| Sat 12 | Proofread both PDFs **opened**, fresh-clone test of the README |
| Sun 13 | Tag `final-submission`, push tag, lead submits the two PDFs. Aim for done by the afternoon, not 23:58 |

## A. Real certificates (feedback point 1)

None of the 16 current documents is a real certificate. This is the biggest gap.

| | Task | Owner | Due |
|---|---|---|---|
| [ ] | Each member collects real certificates of any kind from themselves, family, friends: school diplomas, first-aid, driving licences, language/course certificates, work-safety training | Everyone | |
| [ ] | Target: at least 10–20 real documents, mixed scans / phone photos / PDFs, FR / DE / EN | | |
| [ ] | Black out personal data before they leave the owner's phone (or pseudonymise name; keep dates if the owner agrees) | | |
| [ ] | Ask consent from each owner; keep the message privately (show on request) | | |
| [ ] | Type ground truth **before** running the model; fill the `source` column | | |
| [ ] | Keep real files out of git (`experiments/scans/real_*` is ignored: use that prefix for all of them) | | |
| [ ] | Add a document-type value for the new kinds (diploma, driving licence, language…) in `ground_truth.csv` and the per-type report | | |

## B. Synthetic certificates, 100+ (feedback point 2)

| | Task | Owner | Due |
|---|---|---|---|
| [ ] | Script that fills the blank BG ETEM S271 form and our own templates (first aid, height, scaffolding, crane, electrical, medical) with random names (Faker) and random dates, and writes `ground_truth.csv` rows automatically | | |
| [ ] | Include tricky cases on purpose: day ≤ 12 dates (04.03 vs 03.04), several dates per page, no expiry, distractor birth/signing dates | | |
| [ ] | Handwritten-looking digits (handwriting font) on part of the set | | |
| [ ] | Defects by script (Augraphy and/or OpenCV/PIL): blur, rotation, shadows, glare, low resolution, stamp over text, crumpled/folded | | |
| [ ] | Store the seed and the generator in the repo so the set can be re-created; record which defect each file got | | |
| [ ] | Decide: commit the generated images, or only the script + seed (size); say which in `experiments/README.md` | | |

## C. MIDV-2020 (feedback point 3, optional if A is thin)

| | Task | Owner | Due |
|---|---|---|---|
| [ ] | Download a subset of MIDV-2020 (scans + phone photos), convert its labels to our ground-truth format (name, issue date, expiry date) | | |
| [ ] | Report it as its own document type ("ID document"), not mixed with certificates | | |

## D. App fixes (the feedback says only one commit changed the app)

| | Task | Owner | Due |
|---|---|---|---|
| [ ] | Fix the handwritten "04" → "09" regression from `prompt-v2` without breaking the STM letter (try a date-rule example without "09", or two-step read). Re-run whole set + 5× on A1, A2, STM letter | | |
| [ ] | Forklift licences: certificate types whose validity is "last instruction within N months" instead of an expiry date, so a valid licence can turn green | | |
| [ ] | Add / update tests in `tests/` for both fixes; all tests pass | | |
| [ ] | One commit per fix, with the before/after numbers in the message | | |

## E. Evaluation runs (feedback points 4 and 5)

| | Task | Owner | Due |
|---|---|---|---|
| [ ] | Run the **full** set (real + synthetic + specimens [+ MIDV]) with the app **before** the D fixes (`--save-run before-final`) | | |
| [ ] | Run it **after** the D fixes (`--save-run after-final`) | | |
| [ ] | Run Tesseract on the same full set | | |
| [ ] | Results table **per document type** (real / synthetic clean / synthetic with defects / per defect kind / MIDV): before, after, Tesseract | | |
| [ ] | Keep the 5-outcome split (correct, empty, missed, wrong, invented) and count wrong expiry dates separately | | |
| [ ] | Commit raw model outputs per document and per-call token counts (`usage_metadata`) into `experiments/runs/` | | |
| [ ] | Recompute cost per document from those committed token counts; the report cites the file | | |
| [ ] | Pick at least three failure cases and quote them verbatim (model output vs ground truth) | | |
| [ ] | Update `experiments/RESULTS.md` | | |

## F. Repository

| | Task | Owner | Due |
|---|---|---|---|
| [ ] | README: stranger can set up and run in ≤ 5 steps; test it on a fresh clone on another laptop | | |
| [ ] | `.env.example` present and current; example data (a few sample certificates + workers CSV) referenced in the README | | |
| [ ] | No secrets committed (`.env` ignored), no real personal documents committed | | |
| [ ] | Commit the open changes (`PROJECT_LOG.md`, `docs/m4-summary.md`, `docs/m4-checklist.md`, video script) or drop them | | |
| [ ] | Tag `final-submission` on the last commit and **push the tag** (`git push origin final-submission`) | | |

## G. Report PDF (10–15 pages, in this order)

| | Section | Owner | Due |
|---|---|---|---|
| [ ] | Cover: product name, team, members, repo link, link to the `final-submission` tag, backup demo video link | | |
| [ ] | Problem, customer, value proposition (with the real interview quote / number) | | |
| [ ] | The product: what it does, 2–3 screenshots | | |
| [ ] | Architecture diagram (update `docs/architecture.png`, check it shows what §6 asks) + how it works, models and APIs named | | |
| [ ] | Evaluation: task, cases, metric, baseline, before/after table, ≥ 3 failure cases verbatim | | |
| [ ] | Business case: the 11 points of §6, with unit-economics arithmetic written out (price, cost per document, hosting, margin, break-even, who pays) | | |
| [ ] | Privacy, risk and ethics, **max 250 words** (reuse the GDPR section, shortened) | | |
| [ ] | Limitations and known bugs (incl. whatever of D is not fixed) | | |
| [ ] | AI tools used: which tool, for what | | |
| [ ] | Who did what: table by member | | |
| [ ] | Open the PDF: tables not broken, images present, no leftover placeholders (`[ ]`, `⏳`, `TODO`), no unedited AI text | | |

## H. Slides PDF (8–10 slides, numbers not paragraphs)

| | Slide | Owner | Due |
|---|---|---|---|
| [ ] | Problem + one real quote or number from interviews | | |
| [ ] | Demo scenario (one slide as a fallback outline) | | |
| [ ] | Architecture diagram, models and APIs named | | |
| [ ] | Evaluation: before/after table + one failure case | | |
| [ ] | Business case: price, cost per unit, margin, break-even, who pays | | |
| [ ] | Next steps | | |
| [ ] | Assign a part to every member | | |
| [ ] | Export to PDF and open it | | |

## I. Submission and presentation prep

| | Task | Owner | Due |
|---|---|---|---|
| [ ] | Backup demo video link works (unlisted, plays without login) and matches the final app | | |
| [ ] | Team lead (or any member) submits both PDFs before Sun 13 Dec 23:59 | | |
| [ ] | After the deadline: rehearse the 15-minute talk, test the demo on the presentation laptop and network, have the video offline | | |
| [ ] | Every member able to explain / change any part of the code | | |

## Open questions

- Interviews: still only two, neither in construction. Not in this feedback, but the report's problem and business sections lean on them. Add more if anyone can get one this week.
- The exact "11 points" and the architecture-diagram requirements are in §6 of the project description: check the report against that list.
