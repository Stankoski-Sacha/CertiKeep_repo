# CertiKeep — M4 summary 


**Team:** Sacha Stankoski · Luc Muller · Mattéo Nere
**Repository:** https://github.com/Stankoski-Sacha/CertiKeep_repo — tagged version **`m4`**: https://github.com/Stankoski-Sacha/CertiKeep_repo/tree/m4
**Demo video (narrated, unlisted):** [https://youtu.be/KNHEKr04hKQ]
**Run it:** README, 5 steps (unchanged since M3).

## What changed since M3

| M3 feedback | What we did | Status |
|---|---|---|
| All test documents were invented | Added the first real document (redacted) and two official forklift licence forms (BG ETEM), filled in by hand | Started: 1 real, 2 official forms; real training certificates still to come |
| No accuracy results | The experiment now runs the app's own extraction, reports fields correct per document type, and saves runs for before/after comparison (`experiments/RESULTS.md`) | Done; to re-run on real set |
| No business numbers | Measured cost per document, hosting estimate, price proposal (Costs and data protection) | Cost done; price and hosting to confirm |
| Gemini free tier and personal data | Plan with cited Google terms: paid tier, EU endpoint (Vertex AI), DPA, retention | Plan; not implemented |
| Thin team descriptions | Rewritten below with concrete files, features and decisions per person | Done |
| Video had no narration | Re-recorded with voice, following a scene-by-scene script (`docs/m4-video-script.md`) | In progress (Luc) |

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
| photo_bgetem_A_1 … A_3, photo_bgetem_B | Forklift licence (DE) | Same two forms, printed, filled in by hand on paper, photographed with a phone | Real form, invented content | A: three photos (rotated, folded open, skewed). B: upside down, crumpled, slightly blurred |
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

**Phone photos of the printed forms (30 Nov).** We printed the form, filled it in by pen and took four phone
photos: three of form A (rotated, folded open, skewed) and one of form B (upside down, crumpled, slightly blurred).

| Photo | App, `prompt-v2` (5 reads) | App, M3 prompt (5 reads) | Tesseract |
|---|---|---|---|
| A, photo 1 (rotated, flat) | 3/4: issue date **2025-03-09** instead of 2025-03-04, 5/5 times, confidence "high" | Issue date correct 5/5 | 0/3 read (all empty) |
| A, photo 2 (folded open) | 3/4: issue date **2025-03-09**, 5/5 times, confidence "high" | Issue date correct 5/5 | 0/3 read |
| A, photo 3 (skewed) | 4/4, 5/5 times | not tested | 0/3 read |
| B (upside down, crumpled) | 4/4, 5/5 times: found the training date among six dates | not tested | marked unreadable |

Run `prompt-v2-photos` (16 documents: 1 real, 6 forklift forms, 9 invented): app **62/64 (97%)**, Tesseract 41/64 (64%).

**What this shows: `prompt-v2` caused a regression.** On two photos the handwritten "04" was read as "09". We
first assumed photo quality was the cause. Re-running the same two photos with the M3 prompt gave the correct date
10/10 times, while `prompt-v2` gave the wrong date 10/10 times. So the prompt change that fixed the STM letter broke
these photos, most likely through the new date rule (its example date, `05.09.2026`, contains "09"; not yet proven).

| | STM letter (real) | Photos A1 + A2 |
|---|---|---|
| M3 prompt | read as medical certificate, letter date as issue date | correct |
| `prompt-v2` | `other`, no dates | issue date 2025-03-09 |

Neither prompt is right on both yet. Finding a prompt that is (re-run on the whole set, 5× on these three
documents) is the next step. We found the regression only because the photos were added to the set and every
change is re-run; the overall score (97%) hides it.

Why this error is dangerous: it is a wrong issue date with *high* confidence, every time, so neither a confidence
threshold nor running the AI twice would catch it. Validation did not catch it either: 9 March 2025 is a plausible
date. Here the document still went to *needs review*, but only because the form has no expiry date. On a
certificate with an expiry date, the reviewer comparing the field with the scan is the only safeguard.

Limits: one person's handwriting, one phone, one pen; four photos of two forms.

## Other findings

- **The backup model is less accurate on distractor dates.** When `gemini-3.5-flash-lite` was overloaded, the app
  fell back to `gemini-3.6-flash`, which took the signing date instead of the exam date on two specimens. On busy
  days accuracy can drop. The fallback stays, so uploads still work when the main model is busy, but it is not
  silent: the review page says which model read the document ("Suggested by …") and the audit trail records it.
- **Medical fitness certificates are health data** As of now we haven't managed to get hands on real medical certificates,
  so all results are based on specimens. 
- **Tesseract (M2 comparison)** on the same set: 34/40, with one invented expiry date (it took the STM appointment
  date). On the handwritten forms it fell to 3/8. This confirms the M2 choice of Gemini.
- **A valid forklift licence can never turn green.** German forklift licences have no expiry date; the driver stays
  authorised as long as they receive regular instruction ("Unterweisung").  CertiKeep needs an expiry date to show *valid*, so both forms correctly end up in *needs review* with
  "no expiry date found", but a company can't mark them valid either. This is a design gap, not an extraction error.
  Possible fix: certificate types whose validity is "last instruction within N months" instead of an expiry date.

## Costs and data protection

### Operational costs

> **Update 12 Dec 2026 (after M4):** the figure below was measured on 12 documents whose raw outputs were not
> committed. Re-measured with committed token counts on the app as it now ships: **≈ $0.0013 per document**
> (2,286 input + 258 output tokens on average, 96 documents). See [`final-results.md`](final-results.md).
> The conclusion is unchanged.


| Item | Cost | Source / how measured |
|---|---|---|
| Gemini extraction (`gemini-3.5-flash-lite`) | **≈ $0.00075 per document** (max $0.00086) | **Measured** on our 12 test documents: on average 1,310 input + 142 output tokens per document (max 1,783 in total). Price: $0.30 per 1M input tokens and $2.50 per 1M output tokens, paid standard tier ([Gemini API pricing](https://ai.google.dev/gemini-api/docs/pricing), checked 30 Nov 2026) |
| Hosting (app + database + file storage) | **≈ €7 per month** excl. VAT for one small server in Germany, with backups | **Proposal:** Hetzner CX23 (2 vCPU, 4 GB RAM, 40 GB disk): €5.49/month + €0.50 IPv4 since 15 June 2026 ([price tracker](https://trackvps.com/hetzner-cloud-pricing), [2026 price changes](https://agentdeals.dev/hetzner-pricing-2026), checked 30 Nov 2026), plus automatic backups (+20% of the server price ≈ €1.10). The CX23 is reported as sometimes sold out; the next plan up costs more. Prices have risen twice in 2026, so we budget €10/month |
Documents are sent as images or PDFs, so they are billed as image tokens. Our test documents are clean scans and
PDFs. Phone photos and multi-page documents may use more tokens; the 2-page STM letter used 1,752.

**Example (assumption, to confirm in interviews):** a construction company with 100 workers tracks about 300
certificates. Most are valid for 2 to 5 years, so it uploads roughly 60–150 documents a year. Even budgeting
$0.001 per document, including re-runs, that is **$0.06–0.15 a year** in AI costs. AI cost is negligible; hosting
and support are the real costs.

### Price (proposal, to validate in interviews)

| | |
|---|---|
| **Price** | €39/month for 10–49 workers, €79/month for 50–249. Based on interview A: 3.5 h/month of HR time ≈ €190 at Luxembourg labour cost, so the customer saves roughly 4–5× the price. To validate in the next interviews. |
| Cost per company per month | AI: < €0.02. Hosting: one server can serve many small customers, so with 10 customers ≈ €0.70–1.00 each |
| Margin | Almost all of the price, before support, development and sales time |
| Why customers would pay | One interviewed company (36 employees) spends about 10 minutes a day checking certificates and sending reminders by hand: about **3.5 hours a month** (10 min × 21 working days) |

### Personal data and GDPR

Worker certificates are personal data (name, date of birth, qualifications, dates). Medical fitness certificates
are **health data** (GDPR Art. 9), which has stricter rules.

**Roles.** The customer company is the **controller** of its workers' data. CertiKeep is the **processor** and
signs a data processing agreement with each customer. Google is our **sub-processor**, under Google's data
processing terms.

**Today (prototype).** The app uses the free Gemini tier. Google's terms say content sent to unpaid services is
used to improve Google's products, and human reviewers may read inputs and outputs
([Gemini API terms](https://ai.google.dev/gemini-api/terms), [pricing page](https://ai.google.dev/gemini-api/docs/pricing),
checked 30 Nov 2026). So we only use our own, consented or redacted documents, never real customer data. There is
no login yet: the reviewer types their name, so the audit trail records a name, not a verified identity.

**For production we would:**
- **use a paid account.** On the paid tier Google does not use prompts, files or responses to improve its
  products. They are still logged for a limited time for abuse detection
  ([Gemini API terms](https://ai.google.dev/gemini-api/terms), [data logging policy](https://ai.google.dev/gemini-api/docs/logs-policy));
- **process in the EU.** The standard Gemini API routes requests globally, with no data-residency guarantee.
  Google Cloud's Vertex AI offers an EU endpoint that keeps processing inside the EU
  ([data residency](https://docs.cloud.google.com/vertex-ai/generative-ai/docs/learn/data-residency)). Google's
  data-residency page lists Gemini 3.5 Flash-Lite for the EU multi-region endpoint (`aiplatform.eu.rep.googleapis.com`;
  not single regions such as `europe-west4`), so we would switch to it without changing model. The EU multi-region
  does not include the UK or Switzerland;
- for medical fitness, store only **fit / not fit and valid until**, never medical details;
- **retention (proposal):** keep a scan while the certificate is valid plus 12 months, so it can be shown in an
  inspection, then delete it and keep only the confirmed record and the audit trail;
- add **login and roles**, so only the company's reviewers see its workers' documents and the audit trail records
  verified users;
- encrypt files in transit (HTTPS) and at rest;
- inform workers that their certificates are processed, by whom, and how long they are kept.

How we handled test data: names replaced by pseudonyms, real files kept locally and not committed.

### What already exists

- Nothing turns green on the AI's word alone: a person checks every field next to the scan and confirms it.
- Every upload, AI answer, correction and confirmation is in the audit trail (time and name typed, CSV export).
- Impossible dates (expiry before issue, out of range) are flagged in code, and failed AI reads go to *needs review*
  with empty fields. A plausible wrong date is not caught in code (see the phone photos above).

## Known bugs and limitations

1. **Small, mostly invented test set** (1 real, 2 official forms with invented content as PDF and as 4 phone
   photos, 9 invented; 16 in total).
2. **The current prompt (`prompt-v2`) misreads a handwritten date on two phone photos** (04 → 09, 5/5 times,
   high confidence); the M3 prompt read them correctly but fails on the STM letter. Not fixed yet. Validation
   cannot catch a plausible wrong date; only the human check against the scan does.
3. **Non-certificates** are now recognised in our test, but only one such document was tested.
4. **Backup model** reads distractor dates less reliably (see above).
5. **No login**: the reviewer types their name (unchanged since M3).
6. **Certificates without a printed expiry date** stay *needs review* (unchanged since M3). The official German forklift
   licence has no expiry field at all, so this affects a whole certificate type (see Other findings).
7. **One certificate per file** (unchanged since M3).
8. **No email reminders** yet (unchanged since M3).
9. **Free-tier Gemini** in the current version: only for consented or redacted documents.

## Who did what since M3
| Person | Contribution (files, features, decisions) |
|---|---|
| Sacha | Gemini cost per document: first estimate (28 Nov), then updated with the token counts measured on our test documents and the price of the app's model (`gemini-3.5-flash-lite`) (Costs and data protection, operational costs) |
| Luc | Pricing: price proposal, cost per customer and margin, based on the time saved from interview A (Costs and data protection, price); new narrated demo video [https://youtu.be/KNHEKr04hKQ] |
| Matteo | Accuracy tests with documents: `experiments/run_app.py` (runs the app's own extraction), per-type results and saved before/after runs in `evaluate.py`; test set with the real redacted STM letter, the official BG ETEM forklift forms (iPad PDFs and phone photos); prompt fix `prompt-v2` (non-certificates, day-first dates) and its 5× repeat checks |
