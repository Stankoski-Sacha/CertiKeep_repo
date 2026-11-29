# CertiKeep — M4 summary (DRAFT)


**Team:** Sacha Stankoski · Luc Muller · Mattéo Nere
**Repository:** https://github.com/Stankoski-Sacha/CertiKeep_repo — tagged version **`m4`**: [link after tagging]
**Demo video (narrated, unlisted):** [link]
**Run it:** README, 5 steps (unchanged since M3).

## What changed since M3

| M3 feedback | What we did | Status |
|---|---|---|
| All test documents were invented | Added the first real document (redacted) and two official forklift licence forms (BG ETEM), filled in by hand | Started: 1 real, 2 official forms; real training certificates still to come |
| No accuracy results | The experiment now runs the app's own extraction, reports fields correct per document type, and saves runs for before/after comparison (`experiments/RESULTS.md`) | Done; to re-run on real set |
| No business numbers | [price, cost per document, hosting] | [to do] |
| Gemini free tier and personal data | Data protection plan below | Draft |
| Thin team descriptions | Rewritten below | [each person] |
| Video had no narration | [re-recorded with voice] | [to do] |

## Accuracy: how we measure it

`experiments/run_app.py` sends every document in `experiments/scans/` through the **same extraction code the app
uses** (`certikeep/extraction.py`: same prompt, model and parsing). `experiments/evaluate.py` compares each of the
four fields (worker name, certificate type, issue date, expiry date) with what a person typed from the document
(`ground_truth.csv`) before running the model. An empty answer counts as correct when nothing is printed.

Every field ends up in one of five outcomes: correct, correctly empty, **missed** (safe: the document goes to
review), **wrong** or **invented** (dangerous: a wrong expiry date could show an expired worker as valid).

To keep runs comparable:
- the app's backup model is switched off during experiments. On 28 Nov the main model was overloaded and five
  documents were silently read by the backup model, which made that run useless for comparison;
- every run is saved with a label, the model used and the dataset (`experiments/runs/`).

## Test set

| ID | Type | Source | Real? | Notes |
|---|---|---|---|---|
| real_stm_appointment_letter_FR_DE | STM appointment letter (not a certificate) | Real, employer and signatory blacked out | Trap document: two dates, no fit/unfit, no expiry |
| form_bgetem_A, form_bgetem_B | Forklift licence (DE) | Official blank form BG ETEM S271 (07/23), filled in by hand by the team | Real form, invented content | Handwritten (iPad, PDF export). No expiry field. B has six dates: birth date, training period, training date, extra training, two instructions |
| specimen-1 … specimen-4 | Medical fitness (FR, EN, DE, FR) | Made by the team | Invented | Birth date / signing date as distractors; one without expiry |
| specimen_05 … specimen_09 | First aid, working at height, scaffolding, crane, electrical (EN/FR/DE) | Made by the team | Invented | |

Real documents are kept on one team laptop, never committed (`experiments/scans/real_*` is git-ignored), and
can be shown in person.

## Results: before and after

Model: `gemini-3.5-flash-lite`, no fallback. Dataset: 1 real + 9 invented documents, 40 fields.

| Run | Change | Fields correct | Wrong / invented values | Wrong expiry dates |
|---|---|---|---|---|
| `baseline-v1` | M3 prompt | 38/40 (95%) | 2 (both caught by validation) | 0 |
| `prompt-v2` | Non-certificates → `other`; explicit day-first date rule | **40/40 (100%)** | 0 | 0 |

Per document type (all four fields):

| Document type | Docs | `baseline-v1` | `prompt-v2` |
|---|---|---|---|
| Medical fitness | 4 (invented) | 16/16 | 16/16 |
| First aid | 1 (invented) | 4/4 | 4/4 |
| Working at height | 1 (invented) | 4/4 | 4/4 |
| Scaffolding | 1 (invented) | 4/4 | 4/4 |
| Crane | 1 (invented) | 4/4 | 4/4 |
| Electrical | 1 (invented) | 4/4 | 4/4 |
| Not a certificate (STM letter) | 1 (real) | 2/4 | 4/4 |

**What went wrong in the baseline.** The real STM appointment letter was read as a *medical fitness certificate*
with high confidence, and its letter date (29/01/2026) became the issue date. The model's own note said
"appointment letter … not a final certificate", but the fields didn't follow it. Validation flagged the document
(no expiry, no worker name), so it went to *needs review* and could not turn green. The safety net worked; the
extraction didn't.

**What we changed, and the attempt that failed.**
1. *First attempt:* we added a rule that letters about a certificate or an exam (appointment letters,
   convocations, invoices) are not certificates: type `other`, no dates. The STM letter was fixed, but a German
   medical specimen started reading "Gültig bis: 05.09.2026" as **9 May 2026** instead of 5 September. That is
   a wrong expiry date, the most dangerous error, and validation did not catch it. Running the same file 5
   times with each prompt: old prompt correct 5/5, new prompt wrong 5/5. The change caused it.
2. *Second attempt (`prompt-v2`):* we added an explicit date rule at the end of the prompt (day first whatever
   the separator, `05.09.2026` → `2026-09-05`). Both documents were then correct 5/5, and the full run scored 40/40.

**Lesson.** A fix for one document can break another, so every prompt change is re-run on the whole set, and
documents that changed are repeated 5 times. Answers are not always identical between runs, even at temperature 0.

**What these results do not show.** 9 of the 10 documents are invented and clean; 100% on them says little about
real scans and phone photos.

### Handwritten forklift licences (official form)

To get closer to real documents without personal data, we downloaded the official blank German forklift licence
form (BG ETEM, order no. S271, version 07/23) and filled in two copies by hand with pseudonyms:
- **A:** training only (date `04.03.2025`, which reads as 3 April if read month first).
- **B:** training plus extra training and two instruction dates: six dates on one page, only one of them the
  issue date (the training date, 12.06.2024).

The correct expiry is **empty**: the form has no expiry field.

| | App (`prompt-v2`) | Tesseract |
|---|---|---|
| Form A | 4/4 | 2/4 (name and date missed) |
| Form B | 4/4 | 1/4: issue date read as **2014**-10-09, and the training date taken as an expiry date |
| Repeated 5 times | Same answer 5/5 on both | – |

Run `prompt-v2-forms-pdf` (12 documents: 1 real, 2 official forms, 9 invented): app **48/48**, Tesseract 37/48
with 2 invented expiry dates, both flagged by validation.

Limits: these are clean PDF exports with neat handwriting. Photos of the printed forms are still to be tested.

## Other findings

- **The backup model is less accurate on distractor dates.** When `gemini-3.5-flash-lite` was overloaded, the app
  fell back to `gemini-3.6-flash`, which took the signing date instead of the exam date on two specimens. On busy
  days accuracy can drop without anyone noticing. [Decision: keep fallback / show which model read the document / …]
- **Medical fitness certificates are health data** As of now we haven't managed to get hands on real medical certificates,
  so all results are based on specimens. 
- **Tesseract (M2 comparison)** on the same set: 34/40, with one invented expiry date (it took the STM appointment
  date). On the handwritten forms it fell to 3/8. This confirms the M2 choice of Gemini.
- **A valid forklift licence can never turn green.** German forklift licences have no expiry date; the driver stays
  authorised as long as they receive regular instruction ("Unterweisung").  CertiKeep needs an expiry date to show *valid*, so both forms correctly end up in *needs review* with
  "no expiry date found", but a company can't mark them valid either. This is a design gap, not an extraction error.
  Possible fix: certificate types whose validity is "last instruction within N months" instead of an expiry date.

## Business numbers

| Item | Value | Source / how measured |
|---|---|---|
| Gemini cost per document | [€ …] | [tokens measured per call × price for `gemini-3.5-flash-lite`, link, date checked] |
| Documents per company per month | [N] | [from interviews] |
| Gemini cost per company per month | [€ …] | |
| Hosting (server, database, storage, backups) | [€ … / month] | [provider, plan] |
| **Price** | [€ … per company per month] | [reasoning: time saved from interviews, competitors] |
| Margin | [ … ] | |

Note: the cost estimate on `main` (Sacha, 28 Nov) uses Gemini 3.6 Flash and estimated tokens. The app's main
model is `gemini-3.5-flash-lite`, so it has to be redone with measured tokens and that model's price.

## Data protection for real customers

Worker certificates are personal data; medical fitness certificates are health data. For real customers we would:
- **Use the paid Gemini API**, not the free tier. [Check and cite Google's current terms: on the paid tier, prompts
  and responses are not used to improve Google's products. Link + date checked.]
- **Sign a data processing agreement** with each customer company (CertiKeep processes data on their behalf), and
  accept Google's data processing terms as our sub-processor. [EU data location: check what Google offers.]
- **Store only what is needed.** For medical fitness: fit / not fit and valid until, never medical details.
- **Retention:** [delete scans after confirmation / after N months; keep the confirmed record and audit trail].
- **Access:** login per user (today there is none, see limitations), so only the company's reviewers see its
  workers' documents.
- **Inform workers** that their certificates are processed and by whom.

How we handled test data: names replaced by pseudonyms, real files kept locally and not committed.


## Known bugs and limitations

1. **Small, mostly invented test set** (1 real, 2 official forms with invented content, 9 invented; 12 in total).
2. **Non-certificates** are now recognised in our test, but only one such document was tested.
3. **Backup model** reads distractor dates less reliably (see above).
4. **No login**: the reviewer types their name (unchanged since M3).
5. **Certificates without a printed expiry date** stay *needs review* (unchanged since M3). The official German forklift
   licence has no expiry field at all, so this affects a whole certificate type (see Other findings).
6. **One certificate per file** (unchanged since M3).
7. **No email reminders** yet (unchanged since M3).
8. **Free-tier Gemini** in the current version: only for consented or redacted documents.

## Who did what since M3
| Person | Contribution (files, features, decisions) |
|---|---|
| Sacha | |
| Luc |  |
| Mattéo |  |
