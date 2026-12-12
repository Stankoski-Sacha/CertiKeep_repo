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

<!-- TODO: compare this table with the exact list in §6 of the project description. -->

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
| Synthetic certificates | 130 (96 scored after fixes) | known by construction (generator) | the BG ETEM form filled with 5 handwriting fonts + printed certificates in 3 layouts, 3 languages, 9 types; defects: blur, rotation, shadow, glare, low resolution, stamps, JPEG, photocopy streaks; distractor dates (birth, signing, extra training) |
| ID documents (MIDV-2020) | 100 | the dataset's own labels | 10 types (ID cards and passports from 10 countries), 5 phone photos + 5 scans each; glare, low light, distortion |

**No real certificate is in these sets yet** (see Limitations).

### Baselines

1. **Tesseract OCR + hand-written rules (no AI)**, `experiments/run_tesseract.py`, same documents.
2. **The app before the December fixes** (commit `f5064d3`), same documents.

### Changes measured (the "after")

1. Handwritten dates are never *high* confidence; the prompt names confusable digit pairs (4/9, 1/7).
2. Forklift cards: the model reads the latest refresher date; the app suggests a calculated expiry.
3. Dates are copied as printed and converted by code, day first.
4. ID documents: MRZ lines verified with ICAO check digits.

### Results

Model `gemini-3.5-flash-lite`, no fallback during experiments (so a run is never silently read by another model).

| Set | Method | Docs | Core fields correct | Wrong/invented expiry | Wrong/invented (all) | …of which not marked low confidence |
|---|---|---|---|---|---|---|
| Certificates | App before fixes | 15 | **58/60 (97 %)** | 0 | 2 | 2 |
| Certificates | Tesseract | 15 | 42/60 (70 %) | 1 | 2 | – |
| Synthetic | App before fixes | 96 | **378/384 (98 %)** | 3 | 6 | 6 |
| Synthetic | **App after fixes** | 96 | **371/384 (97 %)** | 3 | 11 | **3** |
| Synthetic | Tesseract | 96 | 143/384 (37 %) | 11 | 35 | – |
| ID documents | App before ID prompt (v2) | 100 | 287/390 (74 %) | 0 | 4 | 4 |
| ID documents | **App with ID prompt (v3)** | 100 | **380/390 (97 %)** | 1 | 8 | 7 |
| ID documents | Tesseract | 100 | 31/390 (8 %) | 1 | 2 | – |

Tesseract gives no comparable confidence, hence "–". On ID documents 7 of the 8 wrong values (v3) are names
(patronymics such as "OGLU" taken as part of the name, a dropped or misspelled letter) and one is an expiry date
with day and month swapped (Estonian 11.03.2023 read as 3 November, the case fix 3 addresses); 7 of the 8 were
reported with high confidence. <!-- TODO: the after-fix runs on the 15 certificates, the
remaining 34 synthetic documents and the 100 IDs were stopped by the Gemini free-tier daily limit; add the rows
if they are run before submission (python experiments/final_report.py regenerates the numbers). -->

Synthetic set by condition (core fields correct):

| | Docs | App before | App after | Tesseract |
|---|---|---|---|---|
| Handwritten dates | 72 | 284/288 (99 %), 4 wrong | 278/288 (97 %), 8 wrong | 102/288 (35 %) |
| Printed dates | 24 | 94/96 (98 %), 2 wrong | 93/96 (97 %), 3 wrong | 41/96 (43 %) |
| Blur | 14 | 53/56 (95 %) | 52/56 (93 %) | 12/56 (21 %) |
| Glare | 18 | 72/72 (100 %) | 69/72 (96 %) | 25/72 (35 %) |
| Photocopy | 16 | 64/64 (100 %) | 62/64 (97 %) | 11/64 (17 %) |

### What the results show

1. **The AI app is far more accurate than OCR without AI** on every set: 97–98 % of core fields against 8–70 %
   for Tesseract, and far fewer wrong expiry dates on the synthetic set (3 against 11).
2. **The ID prompt made ID documents usable:** 74 % → 97 % on 100 MIDV-2020 documents. Wrong values rose from 4 to
   8, because the old prompt mostly left ID fields empty.
3. **The fixes did not raise raw accuracy (98 % → 97 %, wrong values 6 → 11), but they halved the wrong values
   presented as certain (6 → 3).** Before, none of the 4 wrong handwritten dates was flagged; after, all 8 are.
   Most extra errors are misread handwritten dates on the forklift forms. The model does not answer identically
   twice, so part of the difference is run-to-run noise. In short, the fixes made the app **safer, not more
   accurate**.
4. **The 3 wrong values still presented as certain** are the same case: the issue date taken from the signing line
   (failure case 2). None of them touches the expiry date.

### Failure cases (verbatim model output)

**Failure 1 — handwritten "04" read as "09", high confidence** (team phone photo `photo_bgetem_A_1.jpg`, app
before fixes). The form says training date 04.03.2025. Gemini answered:

```json
"issue_date": { "value": "2025-03-09", "confidence": "high" },
"expiry_date": { "value": null, "confidence": "high" }
```

Same answer 5 times out of 5. Validation cannot catch it: 9 March 2025 is a plausible date. **Fix:** the model
now reports handwriting (`"handwritten": true`) and code never keeps a handwritten date as high confidence, so the
reviewer is warned. The team photos themselves were not re-run after the fix (daily API limit).

**Failure 2 — signing date taken as issue date, still presented as certain** (synthetic `cert_012.jpg`, German
printed certificate, no defects, app after fixes). Training date 12.09.2021; the signing line below it says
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
blur + skew, both before and after fixes). The form has **no expiry field**; 13.02.2025 is the "extra training"
date. Gemini answered:

```json
"handwritten": true,
"issue_date": { "value": "26.06.2023", "confidence": "high" },
"expiry_date": { "value": "13/02/2025", "confidence": "high" },
"renewal_date": { "value": "06.07.2024", "confidence": "high" }
```

This is the most dangerous kind of error, an invented expiry date. After the fixes, code downgrades it to low
confidence (handwritten), so the review screen warns; before the fixes it was presented as certain.

**Failure 4 — expiry month misread under blur and a stamp** (synthetic `cert_006.jpg`, app before and after fixes).
Printed expiry 21.05.2025; Gemini answered `"expiry_date": { "value": "21.06.2025", "confidence": "high" }`. A
worker would look valid one month too long. After the fixes it is flagged low confidence.

## 5. Business case

<!-- TODO: check this section against the exact 11 points in §6 of the project description and rename/reorder
the headings to match. Figures marked "assumption" must be validated. -->

### 5.1 Customer segment and market size

Construction firms in Luxembourg with 10+ employees: **≈ 1,100 firms** (4,496 × 24 %). Target: **5 % in three
years ≈ 55 firms** (assumption). Next: the Greater Region.

### 5.2 Problem and cost of the status quo

Interview A: 10 minutes a day × 21 working days ≈ **3.5 h/month** of HR time for 36 employees, ≈ **€190/month**
at Luxembourg labour cost (≈ €54/h, assumption). Not counted: a worker sent home from a site or a delayed job
because a certificate expired.

### 5.3 Value proposition

Certificates read from scans and phone photos instead of typed; expiries flagged 60 and 30 days ahead; audit
trail ready for inspections; a person always confirms.

### 5.4 Competition and alternatives

| Alternative | Strength | Weakness |
|---|---|---|
| Excel + calendar reminders | Free, familiar | Every date typed and checked by hand; no audit trail |
| Full HR/HSE compliance suites | Many features | Expensive and complex for a 10–50 person firm |
| Paper folders / nothing until an audit | No effort upfront | Expired or missing documents found when needed most |

### 5.5 Pricing and who pays

The **company** pays (owner or operations lead decides), as a monthly subscription:

| Plan | Workers | Price (excl. VAT) |
|---|---|---|
| Small | 10–49 | **€39/month** |
| Medium | 50–249 | **€79/month** |

For the interviewed company (36 workers), €39 against ≈ €190 of saved HR time: the customer saves ≈ **4.9×** the
price. Proposal; to be validated in more interviews.

### 5.6 Cost per document (measured)

From the token counts Gemini returns for every call (committed in `experiments/*/results/`), app as it ships,
96 documents: **2,286 input + 258 output tokens** on average. Price: $0.30 per 1M input, $2.50 per 1M output
tokens (Gemini 3.5 Flash-Lite, paid tier, checked 5 Dec 2026):

- 2,286 × $0.30 / 1,000,000 = **$0.00069**
- 258 × $2.50 / 1,000,000 = **$0.00065**
- **Total ≈ $0.0013 per document** (ID documents: $0.0015)

### 5.7 Unit economics per customer (Small plan, 36 workers)

| Item | Arithmetic | € per month |
|---|---|---|
| Revenue | | **39.00** |
| AI | 36 workers × ≈ 3 certificates, valid 2–5 years → ≈ 22–54 uploads/year; ×2 for re-runs → ≤ 110 × $0.0013 ≈ $0.14/year | 0.01 |
| Hosting | €10/month server budget (Hetzner CX23 €5.49 + IPv4 €0.50 + backups ≈ €1.10, rounded up) shared by 10 customers | 1.00 |
| Payment fees | ≈ 1.5 % + €0.25 per card payment (assumption, typical EU card fee) | 0.84 |
| **Contribution margin** | 39.00 − 0.01 − 1.00 − 0.84 | **≈ 37.15 (95 %)** |

The AI is not the cost driver: even the heavy case (200 documents a month) costs ≈ $3.19 a year. Hosting,
support and our own time are.

### 5.8 Fixed costs and break-even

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
  business needs the Greater Region, larger firms or an additional plan (e.g. reminders sent to workers, training
  booking).

### 5.9 Go-to-market

Direct sales to construction firms through interviews and personal networks; the Chambre des Métiers and
construction federations; training providers that issue certificates (they meet every customer). First customers
with a free pilot, in exchange for real (consented) documents to measure accuracy.

### 5.10 Risks

Price not yet validated (two interviews, no construction firm); dependency on one AI provider (reduced by a
provider-neutral extraction interface and the Tesseract baseline); GDPR and health data (Section 6); low switching
cost from Excel means the product must be clearly easier.

### 5.11 Next steps

Interview at least five construction firms; collect real redacted certificates and measure accuracy on them;
switch to a paid, EU-hosted model endpoint; add login, roles and e-mail reminders (the feature interview A asked
for most).

## 6. Privacy, risk and ethics

Certificates are personal data (name, date of birth, qualifications); medical fitness certificates are **health
data** (GDPR Art. 9). The customer company is the **controller**, CertiKeep the **processor** under a data
processing agreement, and Google a **sub-processor**.

**Today** the prototype uses the free Gemini tier, where Google may use inputs to improve its products and human
reviewers may read them. We therefore use only invented, consented or redacted documents; real files stay on one
laptop and are never committed (`real_*` is git-ignored).

**For production:** a paid tier (inputs not used for training), the Vertex AI EU endpoint (processing stays in
the EU), for medical certificates only *fit / not fit* and *valid until*, deletion of scans 12 months after
expiry, login and roles, encryption in transit and at rest, and informing workers.

**Risk of harm.** A wrong expiry date can let an unqualified worker onto a site. Mitigation: the AI only suggests;
a named person confirms every field next to the scan; code blocks impossible dates and flags uncertain and
handwritten ones; every change is logged. Remaining risk: a plausible wrong value presented as certain (3 of 384
fields in our synthetic test), caught only by the reviewer.

**Fairness.** Accuracy may differ by language, script or handwriting style; ID documents in non-Latin scripts were
tested only on mock documents.

## 7. Limitations and known bugs

1. **No real certificate in the test sets.** All certificates are team-made or generated; the MIDV-2020 IDs are
   mock documents. The synthetic layouts are ours, and a model can do better on them than on unknown real layouts.
2. **After-fix runs incomplete.** The Gemini free-tier daily limit (500 requests) stopped them: 96 of 130 synthetic
   documents measured; the 15 team certificates and 100 IDs not re-run after the fixes. Fixes 3 and 4 were checked
   on two IDs and by unit tests only.
3. **Wrong values presented as certain remain** (signing date as issue date, failure 2). Only the reviewer catches
   them.
4. **Handwritten dates are more often wrong after the fixes** (4 → 8 on 72 documents), though now all flagged.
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
| **Mattéo Nere** | Website improvements and model fallback handling; experiment framework (`run_app.py`, `evaluate.py`, saved before/after runs); test set with the real redacted STM letter, the official BG ETEM forklift forms and phone photos; prompt v2 and its 5× repeat checks; M3/M4 documents; synthetic set of 376 certificates on the `Matteo` branch |
| Everyone | Interviews, project log, final report and slides |
