# CertiKeep — Final report

<!-- ============================ COVER PAGE ============================ -->

**Product:** CertiKeep — AI-assisted tracking of worker certificates

**Team:** CertiKeep Team

**Members:** Sacha Stankoski · Luc Muller · Mattéo Nere

**Repository:** https://github.com/Stankoski-Sacha/CertiKeep_repo

**Final-submission tag:** https://github.com/Stankoski-Sacha/CertiKeep_repo/tree/final-submission <!-- TODO: the tag does not exist yet; create and push it, then check the link -->

**Demo video:** https://www.youtube.com/watch?v=KNHEKr04hKQ

**Date:** 13 December 2026

<div style="page-break-after: always;"></div>

## 1. Problem, customer and value proposition

### Problem

Construction companies must know at any moment whether every worker's safety training, first-aid certificate,
forklift licence, medical fitness certificate and other credentials are still valid. In small firms this
information sits in a spreadsheet, in e-mail attachments, in paper folders or in someone's memory. Someone has to
check dates, chase workers for missing documents and organise refresher training. Certificates expire throughout
the year, so this is a recurring job, not a yearly one. A missed expiry can keep a worker off a site, delay a job
or cause problems during an inspection.

Certificates arrive as PDFs, scans and phone photos, in many layouts and languages (FR, DE, EN in Luxembourg),
sometimes filled in by hand. Copying names and dates from them into a spreadsheet is slow and error-prone.

### Customer

- **Users:** site or operations managers, HSE officers and HR staff, who upload documents and confirm them.
- **Buyer:** the owner or operations lead, especially in firms without a dedicated HR/HSE team.
- **First segment:** construction firms in Luxembourg with 10 or more employees: about **1,100 firms**
  (4,496 active construction enterprises, STATEC Lustat D1300 × ≈ 24 % with more than 10 employees,
  Luxinnovation 2025). Next step: the Greater Region (Lorraine, Saarland, Rhineland-Palatinate, Wallonia).

### What the interviews told us

| | Interview A | Interview B |
|---|---|---|
| Company | 36 employees, HR person | One-person business, owner |
| Today | Excel sheet with employees, certificates, expiry dates | No system |
| Pain | Checks expiries and sends reminders by hand, about **10 minutes a day (≈ 3.5 h/month)**; last-minute stress before renewals | None at this size; "spreadsheets are enough until roughly 100 employees" |
| Wanted | Automatic reminder e-mails, one central platform | Ease of use; would compare custom build (from ≈ €30,000) and subscription |

What we learned: the pain is real at 36 employees and absent in micro-businesses, so we target 10+ employees.
Current tooling costs almost nothing (Excel / Office 365), so the price must be low and the time saved obvious.
**Gap:** neither interviewee is a construction firm, and two interviews are not enough to validate the price.

### Value proposition

For site and operations managers at small construction firms who need to keep workers qualified without chasing
paperwork, CertiKeep reads certificates from scans and phone photos, flags missing and expiring certificates
early and keeps an audit-ready record of who confirmed what, unlike spreadsheets and calendar reminders, where
every date is typed and checked by hand.

The AI only **suggests** values. A person checks them next to the scan and confirms; nothing turns green on the
AI's word alone.

## 2. The product

A manager uploads a certificate (JPG, PNG, WEBP or PDF). Gemini reads the worker name, certificate type, issue
date and expiry date, with a confidence per field. Code checks the values (expiry after issue, plausible dates,
known worker, handwritten dates, machine-readable lines on ID documents). The reviewer sees the scan next to the
fields, corrects them if needed and confirms with their name. The status table then shows every worker × required
certificate as *valid*, *expires within 60 / 30 days*, *expired*, *missing* or *needs review*. Every upload, AI
answer, correction and confirmation is in the audit trail (CSV export).

Main features:

- **Upload and AI extraction** in the background; the upload never waits for the AI.
- **Review screen:** scan and fields side by side; warnings such as *"The AI was not sure about … Compare with the
  scan."*; errors (no expiry, expiry before issue, unknown worker) block confirmation.
- **Forklift cards without expiry:** German forklift licences have no expiry field. The app reads the latest
  refresher date and suggests *expiry = latest training/refresher + 12 months* (yearly instruction, DGUV
  Vorschrift 1 §4 / DGUV Grundsatz 308-001), labelled *calculated*, for a person to confirm. A printed expiry
  always wins.
- **ID documents** (identity cards, passports, residence permits): document number, country, date of birth,
  expiry; the machine-readable zone (MRZ) is verified with ICAO check digits.
- **Status table and audit trail.**

![Figure 1 — Review screen. A synthetic handwritten forklift card (official BG ETEM form): the expiry date is *calculated* from the refresher date because none is printed, and the handwritten issue date is marked *AI: low*. Nothing counts until a person confirms. (The date fields follow the browser's language, here MM/DD/YYYY: known limitation 10.)](screenshots/review.png)

![Figure 2 — Status table: every worker × required certificate as valid, expiring, expired, missing or needs review; documents waiting for a person are listed first.](screenshots/status.png)

![Figure 3 — Audit trail: the AI's answer (with the model and its confidences), the expiry calculated by rule, the upload and each confirmation, with who and when.](screenshots/audit.png)

*Screenshots taken from the running app on invented data (specimen certificates and one synthetic forklift card).
For Figure 1 the AI step returned Gemini's recorded answer for this image from our experiment run
(`experiments/synthetic/results/app/bgetem_006.jpg.json`) instead of calling the API again.*

## 3. Architecture and how it works

![Figure 4 — CertiKeep architecture](architecture.png)

### One certificate, step by step

1. **Upload** (`certikeep/__init__.py`, Flask). The file is stored in `instance/uploads/` and a document row is
   created (who uploaded, when).
2. **AI extraction** (`certikeep/extraction.py`). In a background thread (30 s limit per call), the file is sent
   to the **Google Gemini API** (`gemini-3.5-flash-lite`, fallback `gemini-3.6-flash`, via the `google-genai`
   SDK) together with the prompt, a fixed JSON response schema and the list of known worker names. Gemini returns
   the fields, a confidence per field, whether the document is readable, whether the dates are handwritten and,
   for ID documents, the MRZ lines. The model is told never to guess or compute a value.
3. **Normalise in code.** Dates are copied as printed and converted by code, always day first. Anything that is
   not a valid date becomes empty. Handwritten dates are never kept as *high* confidence. On ID documents a value
   verified by MRZ check digits replaces a disagreeing printed field and is marked low confidence.
4. **Validate in code** (`certikeep/domain.py`). Errors block confirmation; warnings must be looked at.
5. **Human review** (`templates/review.html`). The reviewer corrects and confirms with their name.
6. **Status and audit** (SQLite in `instance/certikeep.db`). Green only after confirmation. The AI answer is stored
   unchanged next to every correction.

### What the diagram shows

| Required | Where |
|---|---|
| User-facing parts, our services, data stores | Browser pages (Status, Upload, Review, Workers, Audit); Flask app steps 1–6; `instance/` (SQLite + files) |
| External API and model by name and version | Google Gemini API: `gemini-3.5-flash-lite`, fallback `gemini-3.6-flash`, via `google-genai` |
| Where prompts and model configuration live | `PROMPT` and `RESPONSE_SCHEMA` in `certikeep/extraction.py`; model names in `.env` (defaults in `extraction.py`) |
| Direction of data flow | Arrows |
| Boundary: which data leaves the system, to whom | Red dashed box: certificate image/PDF, prompt and worker names go to Google |
| Secrets | `GEMINI_API_KEY` only in the git-ignored `.env`; `.env.example` is committed without a key |


### Failure handling

| Failure | What the user sees |
|---|---|
| Blurry photo, unknown layout | Marked unreadable → empty fields, *needs review*, banner asking to type the values |
| Gemini error, rate limit, no key | Document saved, banner with the reason, *Run AI again*, manual entry possible |
| Gemini overloaded or slow | Upload not blocked; second model tried; after ≈ 100 s the read stops with a banner |
| Impossible date (expiry before issue, out of range) | Validation error; cannot be confirmed until corrected |
| Name not in the worker list | Not linked; the reviewer picks the worker |

## 4. Evaluation

### Task and metric

**Task:** from one document image, extract four *core fields*: worker name, certificate type, issue date and
expiry date (for ID documents also document number, country, date of birth).

**Metric.** Each field is compared with the correct answer typed or generated *before* the model runs. Every
field ends in one of five outcomes: correct, correctly empty, **missed** (safe: the document goes to review),
**wrong** or **invented** (dangerous: a wrong expiry date can show an expired worker as valid). We report:

- core fields correct (%);
- wrong or invented expiry dates (the most dangerous error);
- wrong or invented values in all fields, and **how many of them were not marked low confidence**: those are the
  values the app presents as certain, so nothing on the review screen asks the person to look twice.

**Code:** `experiments/run_app.py` runs **the same extraction code as the app** on every document and saves the raw
output with the token counts; `experiments/evaluate.py` scores it; `experiments/final_report.py` recomputes every
number in this section from the committed raw outputs.

### Cases (test sets)

| Set | Docs | Correct answers from | Content |
|---|---|---|---|
| Team certificates | 15 | typed by a person from each document | official blank BG ETEM S271 forklift form filled in by hand (2 PDFs + 4 phone photos: rotated, folded, skewed, upside down and crumpled), 9 specimen certificates (medical fitness, first aid, working at height, scaffolding, crane, electrical; EN/FR/DE) |
| Synthetic certificates | 130 (96 scored, the documents every run has) | known by construction (generator) | the BG ETEM form filled with 5 handwriting fonts + printed certificates in 3 layouts, 3 languages, 9 types; defects: blur, rotation, shadow, glare, low resolution, stamps, JPEG, photocopy streaks; distractor dates (birth, signing, extra training) |
| ID documents (MIDV-2020) | 100 | the dataset's own labels | 10 types (ID cards and passports from 10 countries), 5 phone photos + 5 scans each; glare, low light, distortion |
| **Real documents** | 5 | typed by a person from each document, before the run | the team's own, redacted (names, photos, signatures, birth data blacked out) and used with the owners' consent: Cambridge English B2 certificate (phone photo, finger in frame), IELTS test report (scan), University of Luxembourg registration certificate (PDF, FR/EN/DE), Luxembourg driving licence (phone photo, glare), and the STM appointment letter (not a certificate, a trap) |

The real documents are kept on one laptop and never committed (`real_*` is git-ignored); their raw outputs are not
committed either, because they contain personal data. The 6 BG ETEM forms the team filled in are not committed
either: the form belongs to BG ETEM and we have no permission to redistribute it. Their correct answers and the
model's raw outputs are committed, so their scores can still be checked. None of them is a construction training certificate: we
could not get one in time, so they test real layouts, photos and scans, not our target document types.

### Baselines

1. **Tesseract OCR + hand-written rules (no AI)**, `experiments/run_tesseract.py`, same documents.
2. **The app before the December fixes** (commit `f5064d3`), same documents. For the real documents, "before"
   is the app as of commit `949481b` (fixes 1–4 below already in) and "after" adds fixes 5–6.

The **final** app (all six changes below, 13 Dec) was run on every set. On the synthetic set there is also an
intermediate run with fixes 1–4 only (12 Dec), stopped after 96 of 130 documents by the Gemini free-tier daily limit;
all synthetic comparisons use those 96 documents.

### Changes measured (the "after")

1. Handwritten dates are never *high* confidence; the prompt names confusable digit pairs (4/9, 1/7).
2. Forklift cards: the model reads the latest refresher date; the app suggests a calculated expiry.
3. Dates are copied as printed and converted by code, day first.
4. ID documents: MRZ lines verified with ICAO check digits.
5. Expiry rule in the prompt: a validity *period* ("valid 2 years", "valable 5 ans") is not an expiry date, and
   refresher or instruction dates are never the expiry. Measured on an earlier 376-document synthetic set (run
   `synthetic-v1` → `prompt-v4-expiry`, `experiments/runs/`): wrong expiry dates 45 → 7.
6. Dates written with a month name and slashes or dashes ("28/JAN/2023") are converted instead of dropped (found
   on the real IELTS form, failure 5).

### Results

Model `gemini-3.5-flash-lite`, no fallback during experiments (so a run is never silently read by another model).

| Set | Method | Docs | Core fields correct | Wrong/invented expiry | Wrong/invented (all) | …of which not marked low confidence |
|---|---|---|---|---|---|---|
| Certificates | App before fixes | 15 | 58/60 (97 %) | 0 | 2 | 2 |
| Certificates | **App final** | 15 | **60/60 (100 %)** | 0 | 0 | **0** |
| Certificates | Tesseract | 15 | 42/60 (70 %) | 1 | 2 | – |
| Synthetic | App before fixes | 96 | 378/384 (98 %) | 3 | 6 | 6 |
| Synthetic | App after fixes 1–4 (12 Dec) | 96 | 371/384 (97 %) | 3 | 11 | 3 |
| Synthetic | **App final** | 96 | **375/384 (98 %)** | 2 | 7 | **2** |
| Synthetic | Tesseract | 96 | 143/384 (37 %) | 11 | 35 | – |
| ID documents | App before ID prompt (v2) | 100 | 287/390 (74 %) | 0 | 4 | 4 |
| ID documents | App with ID prompt (v3) | 100 | 380/390 (97 %) | 1 | 8 | 7 |
| ID documents | **App final** | 100 | **380/390 (97 %)** | 1 | 9 | 8 |
| ID documents | Tesseract | 100 | 31/390 (8 %) | 1 | 2 | – |
| Real documents | App before (`949481b`) | 5 | **18/20 (90 %)** | 0 | 0 | 0 |
| Real documents | **App after (fixes 5–6)** | 5 | **19/20 (95 %)** | 0 | 0 | 0 |
| Real documents | Tesseract | 5 | 5/20 (25 %) | 3 | 9 | – |

Tesseract gives no comparable confidence, hence "–". The final app on all 130 synthetic documents: 509/520 (98 %)
core fields, 9 wrong values, 3 of them not marked low confidence.

On ID documents most wrong values are names (patronymics such as "OGLU" taken as part of the name, a misspelled
letter). With prompt v3 one expiry date had day and month swapped (Estonian 11.03.2023 read as 3 November); the
final app reads it right (fix 3). In the final run the dangerous ID values are an expiry misread under glare
(Spanish ID, 21.05.2029 read as 2032, high confidence) and two issue dates invented on Estonian ID cards, which print
none on the front. Same accuracy, different errors: this is within what one run to the next can change.

Real documents, one by one (core fields correct; 5 documents are too few for percentages to mean much):

| Document | App before | App after | Tesseract |
|---|---|---|---|
| STM appointment letter (not a certificate) | 4/4 | 4/4 | 0/4, expiry invented |
| Cambridge English B2 (phone photo) | 4/4 | 4/4 | 2/4 |
| IELTS test report (scan) | 3/4, issue date missed | **4/4** | 0/4, expiry invented |
| Registration certificate (PDF, 3 languages) | 3/4, issue date missed | 3/4, issue date missed | 0/4, expiry invented |
| Driving licence (phone photo, glare) | 4/4 | 4/4 | 2/4 |

On the driving licence both dates (`04.07.2025`, `04.07.2035`) were read day first, as July and not April, and the
birth date was ignored. No version of the app produced a wrong or invented value on a real document in these runs.
Cost on the real documents, from the token counts: 2,502 input + 198 output tokens on average, **$0.0013 per
document**, the same as on the synthetic set.

Synthetic set by condition (core fields correct):

| | Docs | App before | App after 1–4 | App final | Tesseract |
|---|---|---|---|---|---|
| Handwritten dates | 72 | 284/288 (99 %), 4 wrong | 278/288 (97 %), 8 wrong | 281/288 (98 %), 5 wrong | 102/288 (35 %) |
| Printed dates | 24 | 94/96 (98 %), 2 wrong | 93/96 (97 %), 3 wrong | 94/96 (98 %), 2 wrong | 41/96 (43 %) |
| Blur | 14 | 53/56 (95 %) | 52/56 (93 %) | 52/56 (93 %) | 12/56 (21 %) |
| Glare | 18 | 72/72 (100 %) | 69/72 (96 %) | 72/72 (100 %) | 25/72 (35 %) |
| Photocopy | 16 | 64/64 (100 %) | 62/64 (97 %) | 63/64 (98 %) | 11/64 (17 %) |

### What the results show

1. **The AI app is far more accurate than OCR without AI** on every set: 95–100 % of core fields against 8–70 %
   for Tesseract, and far fewer wrong expiry dates on the synthetic set (2 against 11).
2. **The ID prompt made ID documents usable:** 74 % → 97 % on 100 MIDV-2020 documents. Wrong values rose from 4 to
   8, because the old prompt mostly left ID fields empty.
3. **The fixes made the app safer without costing accuracy.** Synthetic: 98 % before and after, wrong values 6 → 7,
   but wrong values presented as certain 6 → 2; all 5 wrong handwritten dates are now flagged for review (before:
   none of 4). Team certificates: 58/60 → 60/60, the two misread handwritten dates are gone. The intermediate run
   with fixes 1–4 only was less accurate (371/384); the model does not answer identically twice, so differences of a
   few fields are partly run-to-run noise.
4. **The 2 wrong values still presented as certain** on the synthetic set are the same case: the issue date taken
   from the signing line (failure case 2). Neither touches the expiry date.

### Failure cases (verbatim model output)

**Failure 1 — handwritten "04" read as "09", high confidence** (team phone photo `photo_bgetem_A_1.jpg`, app
before fixes). The form says training date 04.03.2025. Gemini answered:

```json
"issue_date": { "value": "2025-03-09", "confidence": "high" },
"expiry_date": { "value": null, "confidence": "high" }
```

Same answer 5 times out of 5. Validation cannot catch it: 9 March 2025 is a plausible date. **Fix:** the model
now reports handwriting (`"handwritten": true`) and code never keeps a handwritten date as high confidence, so the
reviewer is warned. In the final run both photos are read correctly (`2025-03-04`, low confidence because
handwritten).

**Failure 2 — signing date taken as issue date, still presented as certain** (synthetic `cert_012.jpg`, German
printed certificate, no defects, app after fixes and final app). Training date 12.09.2021; the signing line below it says
*Ausgestellt in …, am 24.09.2021*. Gemini answered:

```json
"handwritten": false,
"issue_date": { "value": "24-09-2021", "confidence": "high" },
"expiry_date": { "value": null, "confidence": "high" }
```

Printed, high confidence: nothing flags it. The prompt defines the issue date as "date of issue / exam /
training", so the signing date is arguably a correct reading of an ambiguous document. It cannot make a worker
look valid (expiry is untouched), but it is the remaining case that only the human check catches.

**Failure 3 — a later training date invented as expiry date** (synthetic `bgetem_037.jpg`, forklift form, shadow +
blur + skew, before, after and in the final run). The form has **no expiry field**; 13.02.2025 is the "extra training"
date. Gemini answered:

```json
"handwritten": true,
"issue_date": { "value": "26.06.2023", "confidence": "high" },
"expiry_date": { "value": "13/02/2025", "confidence": "high" },
"renewal_date": { "value": "06.07.2024", "confidence": "high" }
```

This is the most dangerous kind of error, an invented expiry date. After the fixes, code downgrades it to low
confidence (handwritten), so the review screen warns; before the fixes it was presented as certain. The final
app still invents it (`2025-02-13`, low confidence): the expiry rule (fix 5) did not stop it on this form.

**Failure 4 — expiry month misread under blur and a stamp** (synthetic `cert_006.jpg`, app before and after fixes).
Printed expiry 21.05.2025; Gemini answered `"expiry_date": { "value": "21.06.2025", "confidence": "high" }`. A
worker would look valid one month too long. After the fixes it is flagged low confidence; the final app leaves
both dates empty, which is safe (the reviewer types them).

**Failure 5 — a correct date thrown away by our own code** (real IELTS test report, app before fix 6). The form
prints the test date as `28/JAN/2023`. Gemini answered:

```json
"document_kind": "certificate",
"issue_date": { "value": "28/JAN/2023", "confidence": "high" },
"expiry_date": { "value": null, "confidence": "high" }
```

The model was right; our date converter (fix 3) accepted "28 Jan 2023" but not slashes around a month name, so it
returned nothing and the field was scored *missed*. Safe (the reviewer types it), but a bug in our code, not the
AI's. Fixed (fix 6) and covered by a unit test; the re-run reads `2023-01-28`. One caveat: in an intermediate run
of the same file, Gemini also answered `"expiry_date": { "value": "28/JAN/2025", "confidence": "medium" }`, two
years after the test, computed from the printed advice to re-assess "after two years". The bug hid that invented
expiry; the final run returned `null`. With the fix, such an answer would reach the review screen (medium
confidence, not flagged as low), so it is exactly the kind of value only the reviewer catches.

**Failure 6 — a real certificate classified as "not a certificate"** (real University of Luxembourg registration
certificate, before and after). Issued "Esch-sur-Alzette, le 13/12/2026". Gemini answered:

```json
"document_kind": "other",
"issue_date": { "value": null, "confidence": "high" },
"expiry_date": { "value": null, "confidence": "high" },
"notes": "University registration certificate / student enrollment certificate"
```

The prompt tells the model to return no dates for documents of kind *other*, the rule that stops it from reading
an appointment letter's date as an issue date (the STM letter). Here the same rule drops a real issue date. It is a
safe miss, and arguably the right call for a tool that tracks training certificates, but it shows the rule is
blunt: anything the model does not see as a certificate loses its dates.

## 5. Business case

Numbered as the eleven points the course brief asks for. Figures marked *assumption* are ours and not yet validated.

### 5.1 Customer and user

- **Users:** site managers, operations managers and HR or HSE staff, who upload certificates, confirm the fields and
  check the status table.
- **Payer and decider:** the company, through its owner or operations lead. Firms of 10–50 people rarely have a
  dedicated HR or HSE team, so the person who decides is often the one who feels the problem.

### 5.2 Segment and size

Construction firms in Luxembourg with 10+ employees: 4,496 active construction enterprises (STATEC, *Le Luxembourg
en chiffres 2024*, Lustat D1300) × ≈ 24 % with more than 10 employees (Luxinnovation, *Panorama of Luxembourg's
construction ecosystem*, 2025) = **≈ 1,100 firms**. Target: **5 % in three years ≈ 55 firms** (assumption). Next:
the Greater Region (Lorraine, Saarland, Rhineland-Palatinate, Wallonia).

### 5.3 Business model

Monthly **subscription per company**, tiered by the number of workers tracked, billed monthly by card. No per-user
or per-document fee: the AI cost per document is too small to bill (5.5).

| Plan | Workers | Price (excl. VAT) |
|---|---|---|
| Small | 10–49 | **€39/month** |
| Medium | 50–249 | **€79/month** |

### 5.4 Price and evidence

- **Time saved:** interview A spends 10 minutes a day × 21 working days ≈ **3.5 h/month** checking certificates and
  sending reminders for 36 employees, ≈ **€190/month** at Luxembourg labour cost (€55.2/h, Eurostat 2024 average for enterprises with 10+
  employees; an HR employee's real cost may differ). €39
  against €190: the customer saves ≈ **4.9×** the price.
- **Market prices** (5.8): dedicated certificate trackers cost $29–$79 a month for a firm of this size
  (CertTracker $29 for up to 25 employees and $79 for up to 1,000; TeamCerts $29 for up to 50). €39 for up to 49
  workers is in that range: it must be justified by reading the certificates instead of typing them.
- The current alternative costs interview A nothing extra (Excel inside Office 365), so the price must stay low and
  the time saved obvious. Not yet validated with a construction firm.

### 5.5 Unit economics

**Unit: one customer on the Small plan for one month** (36 workers, as in interview A).

AI cost per document, from the token counts Gemini returns for every call (committed in
`experiments/*/results/`), final app, 96 synthetic documents: **2,416 input + 231 output tokens** on average. Price:
$0.30 per 1M input and $2.50 per 1M output tokens (Gemini 3.5 Flash-Lite, paid tier, checked 5 Dec 2026):

- 2,416 × $0.30 / 1,000,000 = **$0.00072**
- 231 × $2.50 / 1,000,000 = **$0.00058**
- **Total ≈ $0.0013 per document** (ID documents $0.0018; the 5 real documents $0.0013; all 211 final-run documents $0.0015)

| Item | Arithmetic | € per month |
|---|---|---|
| Price | Small plan | **39.00** |
| AI | 36 workers × ≈ 3 certificates, valid 2–5 years → ≈ 22–54 uploads/year; × 2 for re-runs → ≤ 110 × $0.0013 ≈ $0.14/year | 0.01 |
| Hosting and storage | €10/month server budget (Hetzner CX23 €5.49 + IPv4 €0.50 + backups ≈ €1.10, rounded up) shared by 10 customers | 1.00 |
| Payment fees | ≈ 1.5 % + €0.25 per card payment (assumption, typical EU card fee) | 0.84 |
| Human in the loop | the customer's own reviewer confirms each document; no cost to us | 0.00 |
| **Total variable cost** | 0.01 + 1.00 + 0.84 | **1.85** |
| **Contribution margin** | 39.00 − 1.85 | **≈ 37.15 (95 %)** |

On the Medium plan: 79.00 − 0.01 − 1.00 − 1.44 (fees) ≈ **€76.55 (97 %)**. The AI is not the cost driver: even
200 documents a month cost ≈ $3.12 a year. Acquiring and setting up customers, support and our own time are (5.9).

### 5.6 Fixed costs and break-even

| Fixed cost per month (assumptions) | € |
|---|---|
| Larger server for ~50 customers + EU AI endpoint setup | 30 |
| Domain, e-mail sending (reminders), tools | 20 |
| Accounting, insurance | 150 |
| **Total without salaries** | **200** |

- **Break-even on running costs:** €200 / €37.15 ≈ **6 customers**.
- **Break-even including one part-time founder** (assumption: €2,500/month): €2,700 / €37.15 ≈ **73 customers**.
- **At the 3-year target** of 55 customers with an average price of €50 (mix of Small and Medium):
  55 × €50 = €2,750/month ≈ **€33,000/year**. This covers the running costs but not one full salary: a sustainable
  business needs the Greater Region, larger firms or more features to sell (e.g. reminders sent to workers,
  training booking).

### 5.7 Cold start

CertiKeep is useless until three things are in place:

1. **The firm's own data:** its workers, which certificates each role needs, and its backlog of existing
   certificates (≈ 3 per worker, so ≈ 110 documents for a 36-person firm; AI cost ≈ 110 × $0.0013 ≈ $0.15). Until
   the backlog is uploaded, the status table shows everyone as *missing*.
2. **Trust in the extraction** on the firm's real certificates, which we have not yet measured (Section 4).
3. **A first reference customer** in construction to show to the next ones.

How we get there: a **free trial period** (e.g. one month) during which an engineer sets the firm up on site and
uploads the backlog with them (5.9). Trial firms are asked, with the workers' consent, to let us measure accuracy
on their real certificates through the paid EU endpoint; this gives us the real-world test set we lack. With 2–3
users per firm (HR plus site managers), the **first hundred users** means roughly 35–50 firms; the first 5–10 come
from personal networks, the Chambre des Métiers and the construction federation.

### 5.8 Competition

| Alternative | What it offers | Price | Our differentiation |
|---|---|---|---|
| **Excel + calendar reminders** (status quo, interview A) | Familiar, already paid for | €0 extra (Office 365) | Nobody types dates; expiring certificates are flagged automatically; audit trail |
| **CertTracker** | Certification tracking with expiry reminders | $29/month up to 25 employees, $79/month up to 1,000 | Cheaper than us below 26 workers. Our edge: certificates read from scans and phone photos in FR/DE/EN instead of typed, Luxembourg construction certificate types |
| **TeamCerts** | Employee certification tracking with expiry alerts | $29/month up to 50 employees, $49 Standard | Same edge as above |
| **SafetyCulture** | Full safety platform: inspections, training, recurring certifications | Free for 1–10 users; $24 per seat/month billed yearly or $29 monthly; custom price for enterprises | A large platform to set up for a firm that only needs certificate tracking; per-seat pricing grows with every site manager |

CertTracker and SafetyCulture prices checked by the team on the vendors' websites, 13 Dec 2026; TeamCerts from a
software-comparison listing (Software Finder), same date. We did not test whether these tools read dates from
scans. Their strength over us today: reminder e-mails, which CertiKeep does not send yet.

### 5.9 Go-to-market

A free trial with an on-site setup day for every firm would cost ≈ €1,000 per paying customer (9 h × €55.2 per
trial firm, half of trials converting) and take over two years to pay back on the Small plan. So the setup day is
not the default; the plan is to show many firms at once and set them up remotely:

1. **Demo to groups, not one firm at a time:** sessions with the Chambre des Métiers, the construction federation
   and the training providers that issue certificates (they meet every firm). One engineer, ≈ 3 h including
   preparation, ≈ 6 firms per session → 3 h × €55.2 / 6 ≈ **€28 per firm**.
2. **Free 30-day trial with remote setup:** a 1-hour video call to enter the workers and required certificates;
   the firm uploads its backlog itself, which is what the AI makes fast → **€55 per firm**.
3. **Card at signup**, so the trial continues as a subscription unless the firm cancels. ChartMogul's SaaS
   conversion report finds that trials requiring a card convert at ≈ 30 %, more than five times those that do
   not. We assume **30 %**.
4. **The on-site setup day is a paid option:** €450 (8 h × €55.2 ≈ €440), included for firms that take the Medium
   plan for a year.

**Cost of acquiring one customer** (assumptions): (€28 + €55) per trial firm / 30 % ≈ **€280 per paying
customer**, paid back after 280 / 37.15 ≈ **8 months** on the Small plan, or 280 / 76.55 ≈ **4 months** on the
Medium plan.

### 5.10 Risks

- **Model price or availability:** Google can change Gemini's price, retire a model (it already happened once:
  the app has a fallback model) or be overloaded. AI cost could rise a hundredfold before it mattered next to
  hosting, and switching provider touches only `certikeep/extraction.py`. Without AI (Tesseract), accuracy drops to
  25–70 % (Section 4).
- **Rights to our data:** customers own their workers' documents; we process them only under a data processing
  agreement. Our test data is our own (synthetic and team-made), MIDV-2020 is a public research dataset
  (CC BY-SA 2.5), and the BG ETEM form is downloaded from the publisher and never redistributed: neither the blank
  form nor the copies we filled in are in the repository. Our code is under the MIT licence.
- **Regulation:** GDPR, including health data on medical certificates; the EU AI Act (Section 6).
- **Single dependency:** Google Gemini for extraction. Mitigation above; a second provider would need its own
  evaluation run.
- **Market:** the price is not validated with a construction firm, and switching from Excel costs a customer
  nothing, so CertiKeep must be clearly easier.

### 5.11 Next steps: three months and €50,000

| Item | € |
|---|---|
| One developer for 3 months: login and roles, e-mail reminders, paid EU Gemini endpoint (Vertex AI) | 30,000 |
| Legal and GDPR: data processing agreement template, EU AI Act check | 5,000 |
| Pilots and sales: free trials and setup days at 5 construction firms, one trade fair | 10,000 |
| Hosting, tools and reserve | 5,000 |
| **Total** | **50,000** |

At the end of the three months: a product with the feature interview A asked for most (reminders), five
construction firms using it on their real certificates, accuracy measured on those, and a validated price.

**Sources:** STATEC, *Le Luxembourg en chiffres 2024*, https://statistiques.public.lu/dam-assets/catalogue-publications/luxembourg-en-chiffres/2024/luxembourg-en-chiffres-2024.pdf ·
Luxinnovation, *Panorama of Luxembourg's construction ecosystem* (2025), https://luxinnovation.lu/resources/construction-ecosystem-facts-figures ·
Eurostat, *EU hourly labour costs ranged from €11 to €55 in 2024*, https://ec.europa.eu/eurostat/web/products-eurostat-news/w/ddn-20250328-1 ·
ChartMogul, *The SaaS Conversion Report*, https://chartmogul.com/reports/saas-conversion-report/ ·
TeamCerts, https://softwarefinder.com/lms/teamcerts · CertTracker and SafetyCulture: vendors' pricing pages
(all checked 13 Dec 2026).

## 6. Privacy, risk and ethics

**Data.** Certificates hold names, birth dates and qualifications; medical fitness certificates are health data
(GDPR Art. 9), so we would store only *fit / not fit* and the validity date. The customer firm is the controller,
CertiKeep the processor under a data processing agreement, Google a sub-processor.

**Where it goes, how long.** Files and records stay on our server; only the document image, the prompt and worker
names go to the Gemini API. On the free tier Google may use inputs and human reviewers may read them, so we sent
only invented documents and the team's own five real ones, redacted and used with consent. In production: paid tier through Vertex AI's EU endpoint, scans deleted 12 months after expiry, login,
encryption.

**Interviews.** Both interviewees agreed to their answers being used; their names stay in a private team file.

**Bias and harm.** Accuracy may differ by language, script and handwriting. A wrong expiry date can let an
unqualified worker onto a site, so the AI only suggests: a named person confirms every field next to the scan, and
every change is logged.

**EU AI Act.** In our reading CertiKeep is not high-risk. Annex III lists employment uses (recruitment, decisions
on work relationships, monitoring and evaluating workers), but CertiKeep only copies dates from a document for a
person to confirm: a narrow, preparatory task that does not replace human assessment (Art. 6(3)). We would check
this with a lawyer before launch and train users (AI literacy, Art. 4).

## 7. Limitations and known bugs

1. **Few real documents, and no real construction certificate.** Only 5 real documents (language certificates,
   a registration certificate, a driving licence, an appointment letter), all the team's own. The construction
   certificates are team-made or generated and the MIDV-2020 IDs are mock documents. The synthetic layouts are ours,
   and a model can do better on them than on unknown real layouts.
2. **One run per version.** The model does not answer identically twice; differences of a few fields between
   versions are partly noise. The intermediate run with fixes 1–4 stopped at 96 of 130 synthetic documents (free-tier
   daily limit).
3. **Wrong values presented as certain remain** (signing date as issue date, failure 2). Only the reviewer catches
   them.
4. **Handwritten dates are still misread** (5 wrong on 72 documents in the final run), though now all flagged.
5. **No login.** The reviewer types a name; the audit trail records a name, not a verified identity.
6. **Free-tier Gemini**: only for invented, consented or redacted documents.
7. **Dependence on Google capacity.** When models are overloaded (503/504) a read can take up to ≈ 100 s before
   failing to *needs review*; the fallback model reads distractor dates less reliably.
8. **One certificate per file.** A PDF with several certificates or workers creates one record.
9. **No e-mail reminders yet**, although interview A asked for them first.
10. **Date fields follow the browser's language** (MM/DD/YYYY in an English browser).
11. **Certificates valid "until further notice"** other than forklift cards still cannot turn green.
12. **The model does not answer identically twice**, even at temperature 0, so small before/after differences are
    partly noise.

## 8. AI tools used

| Tool | Used for |
|---|---|
| Google Gemini API (`gemini-3.5-flash-lite`, `gemini-3.6-flash`) | The product's extraction feature (in the app and in all experiments) |
| Claude Code (Anthropic) | Writing and fixing code (Flask app, extraction, tests, experiment and report scripts, synthetic generator), drafting and editing documentation and this report |

Not AI, but used: Tesseract OCR (baseline), Augraphy (document defects for the synthetic set).
Every AI-written text and code change was reviewed by a team member; all numbers come from committed raw outputs.

## 9. Who did what

| Member | Contribution |
|---|---|
| **Sacha Stankoski** | First website design and Gemini integration (M2–M3); M3 demo video; interview A, co-ran interview B; Gemini cost estimate and per-document cost from measured token counts; ID documents: 100 MIDV-2020 IDs, ID prompt (v3), scoring against the dataset's labels; December extraction fixes (handwritten dates, forklift renewal rule, dates converted by code, MRZ check digits); synthetic generator (130 documents); final results and cost report (`experiments/final_report.py`) |
| **Luc Muller** | Architecture diagram; interview B; pricing proposal, cost per customer and margin; narrated M4 demo video, initial interviews,    |
| **Mattéo Nere** | Website improvements and model fallback handling; experiment framework (`run_app.py`, `evaluate.py`, saved before/after runs); test set with the real redacted STM letter, the official BG ETEM forklift forms and phone photos; prompt v2 and its 5× repeat checks; M3/M4 documents; synthetic set of 376 certificates on the `Matteo` branch. Final phase: merged the team branches; collected and redacted the real test documents (IELTS, registration certificate, driving licence, with Sacha's Cambridge certificate), typed their ground truth and ran them before/after/Tesseract; found and fixed the date-converter bug (`28/JAN/2023` dropped); brought over the validity-period expiry rule, HTML-entity decoding and ß/SS name matching; fixed the audit trail recording a calculated expiry as the AI's answer; rewrote the business case to the brief's 11 points (competitors, cold start, go-to-market cost, €50,000 plan) and the privacy section (EU AI Act); README and project log |
| Everyone | Interviews, project log, final report and slides |
