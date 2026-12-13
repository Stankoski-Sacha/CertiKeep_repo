# CertiKeep

AI-assisted tracking of worker certificates for construction firms in Luxembourg.

Full write-up: [`docs/final-report.md`](docs/final-report.md) · Extraction results:
[`docs/final-results.md`](docs/final-results.md) · Demo video: https://www.youtube.com/watch?v=KNHEKr04hKQ

## 1. What it does

A site manager uploads a certificate as a scan, phone photo or PDF. **Gemini reads the worker's name, the
certificate type, the issue date and the expiry date**, with a confidence for each. Code checks the values (expiry
after issue, plausible dates, known worker). **A person confirms them next to the scan**; only then does the
certificate count. The status table shows every worker × required certificate as *valid*, *expires in ≤ 60 / ≤ 30
days*, *expired*, *missing* or *needs review*. Every upload, AI answer, correction and confirmation is kept in an
audit trail with CSV export.

## 2. Users and value proposition

- **Users:** site and operations managers, HR and HSE staff. **Buyer:** the owner or operations lead.
- **Segment:** construction firms in Luxembourg with 10+ employees, about 1,100 firms (STATEC 2024, Luxinnovation
  2025).
- **Value proposition:** for site and operations managers at construction firms with 10+ employees, CertiKeep reads
  each certificate from a scan or phone photo, shows who is valid, expiring, expired or missing, and keeps an audit
  trail of who confirmed what, unlike a spreadsheet where someone types every date and has to look at the sheet.
- **Evidence:** one interviewed firm (36 employees) spends about 10 minutes a day, 3.5 hours a month, checking
  certificates and sending reminders by hand.

## 3. How to run it (5 steps)

You need **Python 3.10+** and a free **Gemini API key** from https://aistudio.google.com/apikey.

```bash
# 1. Get the code
git clone --branch final-submission https://github.com/Stankoski-Sacha/CertiKeep_repo.git && cd CertiKeep_repo

# 2. Create a virtual environment
python3 -m venv .venv && source .venv/bin/activate        # Windows: py -m venv .venv && .venv\Scripts\activate

# 3. Install
pip install -r requirements.txt

# 4. Add your Gemini key: copy the example file, then paste the key after GEMINI_API_KEY=
cp .env.example .env                                       # Windows: copy .env.example .env

# 5. Start, then open http://127.0.0.1:8000
python app.py
```

**Example scenario:** Workers → *Add the 4 example workers* → Upload → pick a page from
[`experiments/specimens/certikeep_specimen_certificates.pdf`](experiments/specimens/) (PDF or a phone photo of it)
→ check the fields next to the scan → Confirm → Status. More example documents: `experiments/scans/` (team-made
specimens).

Data (database and uploaded files) is stored locally in `instance/` and is not committed.

**Tests:** `python -m unittest discover tests`. They replace Gemini with a fixed answer so the flow can be
checked offline; the running app always calls Gemini.

<details>
<summary>Troubleshooting</summary>

- **"GEMINI_API_KEY is not set"**: the `.env` file is missing or the key is empty (step 4).
- **"Gemini model not found"**: Google retired the model; set `GEMINI_MODEL=` in `.env` to a current one from AI Studio.
- **"free-tier limit reached"**: wait a minute and press *Run AI again*, or enter the fields by hand.
- **"Gemini is overloaded or too slow"**: each call is cut off after 30 s and a second model is tried
  (`GEMINI_FALLBACK_MODEL=` in `.env`, default `gemini-3.6-flash`; leave it empty to switch this off). If both
  fail, the read stops after about 100 s: press *Run AI again* later, or enter the fields by hand.
- **Port already in use**: `PORT=8001 python app.py` (Windows PowerShell: `$env:PORT=8001; python app.py`).

</details>

## 4. Architecture

![CertiKeep architecture](docs/architecture.png)

A Flask app (`certikeep/`) serves five pages: Status, Upload, Review, Workers, Audit. An upload is stored in
`instance/uploads/`, and a background thread sends the file, the prompt and the known worker names to the Gemini
API, the only data that leaves our system. Gemini returns JSON; code converts the dates (day first), checks the
values and flags uncertain ones. The reviewer confirms each field next to the scan. Workers, documents and the
audit log live in SQLite (`instance/certikeep.db`). The API key is read from the git-ignored `.env`;
`.env.example` has no key. Details and failure handling: [`docs/architecture.md`](docs/architecture.md).

## 5. AI components

| What | Where |
|---|---|
| Model | Google Gemini API: `gemini-3.5-flash-lite` (main), `gemini-3.6-flash` (fallback when the main model is overloaded), via the `google-genai` SDK |
| Prompt and JSON schema | `PROMPT` and `RESPONSE_SCHEMA` in `certikeep/extraction.py` |
| Model configuration | `GEMINI_MODEL`, `GEMINI_FALLBACK_MODEL` in `.env` (defaults in `certikeep/extraction.py`); 30 s per call, about 100 s in total |
| Checks after the model | `certikeep/domain.py`: day-first date conversion, validation rules, forklift renewal rule, ID check digits |
| Baseline without AI | Tesseract OCR + rules (`experiments/run_tesseract.py`, `experiments/ocr_rules.py`) |

**Data sources.** Team-made specimen certificates; the official blank BG ETEM S271 forklift form, filled in by hand
by the team (6 documents) and by the generator (60 synthetic ones); 130 generated synthetic certificates; 100 mock ID
documents from MIDV-2020 ([arXiv:2107.00396](https://arxiv.org/abs/2107.00396)); 5 real documents of the team,
redacted and used with consent. What may be published is listed under *Data and licences* below.

**Data and licences.** Our code and documents are under the [MIT licence](LICENSE).

| Data | In the repository? | Why |
|---|---|---|
| Specimen certificates, synthetic generator, ground truth, raw outputs | Yes | Made by the team (MIT) |
| BG ETEM S271 forklift form (blank, and the copies the team filled in) | **No** | The form belongs to BG ETEM and we have no permission to redistribute it. The generator downloads the blank form from the publisher at run time; the team's filled-in copies stay on our laptops. Their correct answers and the model's raw outputs are committed, so every score can still be checked. |
| Synthetic images | No | Regenerated by `experiments/synthetic/generate.py` (seed 2026) |
| MIDV-2020 mock IDs | Images no; labels and outputs yes | CC BY-SA 2.5: the images are downloaded by `experiments/midv/download.sh`; our files derived from the labels are shared under the same licence |
| Handwriting and Liberation fonts | Yes | SIL Open Font License 1.1 (`experiments/synthetic/fonts/`) |
| Real documents of the team | **Never** | Personal data (`real_*` is git-ignored, files and outputs) |

## 6. Evaluation

**Method.** `experiments/run_app.py` runs the app's own extraction code on every document; each field is compared
with the correct answer typed or generated before the run. A field is correct, correctly empty, *missed* (safe:
it goes to review), *wrong* or *invented* (dangerous). Baselines: Tesseract (no AI) and the app before our changes.
All numbers are recomputed from the committed raw outputs by `experiments/final_report.py`.

**Results** (core fields correct; details per set, document type and defect in
[`docs/final-results.md`](docs/final-results.md)):

| Set | Docs | App before fixes | App final | Tesseract (no AI) |
|---|---|---|---|---|
| Team certificates (forms, phone photos, specimens) | 15 | 58/60 (97 %) | **60/60 (100 %)** | 42/60 (70 %) |
| Synthetic certificates (handwriting, defects) | 96 | 378/384 (98 %) | **375/384 (98 %)** | 143/384 (37 %) |
| ID documents (MIDV-2020) | 100 | 380/390 (97 %) | **380/390 (97 %)** | 31/390 (8 %) |
| Real documents (redacted) | 5 | 18/20 (90 %) | **19/20 (95 %)** | 5/20 (25 %) |

The fixes made the app safer without costing accuracy: on the synthetic set, wrong values presented as certain fell
from 6 to 2, and every misread handwritten date is now flagged for review. Cost: **≈ $0.0013 per document** on
certificates (2,416 input + 231 output tokens at the paid-tier price), $0.0018 on ID documents.

**Failure cases** (quoted in full in the report, section 4): a handwritten "04" read as "09" with high
confidence; a signing date taken as the issue date; an expiry date invented on a forklift form that has none; a
correct date `28/JAN/2023` thrown away by our own date converter (fixed); a real registration certificate
classified as "not a certificate", so its date was dropped; on an ID card, an expiry year misread under glare.

## 7. Limitations, risks, privacy and ethics

- Only 5 real documents and no real construction certificate; synthetic layouts are ours.
- Wrong values presented as certain remain; only the reviewer catches them, so a person confirms every field.
- No login yet (the reviewer types a name); no reminder e-mails yet; one certificate per file.
- The prototype uses the free Gemini tier, where Google may use inputs; production would use a paid tier through
  the Vertex AI EU endpoint. Medical certificates are health data: only *fit / not fit* and the validity date would
  be stored. Scans deleted 12 months after expiry.
- EU AI Act: in our reading not high-risk (a narrow, preparatory task confirmed by a person), to be checked with a
  lawyer before launch.

Full list: report sections 6 and 7.

## 8. Business case

Monthly subscription per company: **€39** (10–49 workers) or **€79** (50–249). Per customer on the €39 plan,
variable costs are ≈ €1.85 a month (AI €0.01, hosting €1.00, payment fees €0.84), a contribution margin of
**≈ €37 (95 %)**. Running costs of ≈ €200 a month break even at 6 customers. Acquisition through group demos and a
free trial with remote setup: ≈ €280 per paying customer, paid back in ≈ 8 months. Competitors: Excel, CertTracker,
TeamCerts, SafetyCulture. Full case (all 11 points, with the arithmetic): report section 5.

## 9. AI tools the team used

| Tool | Used for |
|---|---|
| Google Gemini API | The product's extraction feature, in the app and in all experiments |
| Claude Code (Anthropic) | Writing and fixing code (app, extraction, tests, experiment and report scripts, synthetic generator), drafting and editing documentation |

Every AI-written change was reviewed by a team member.

## 10. Who did what

| Member | Main contributions |
|---|---|
| Sacha Stankoski | First website and Gemini integration (MVP); M3 video; interviews A and B; cost per document; MIDV-2020 ID experiment and ID prompt; December extraction fixes; synthetic generator; final report draft |
| Luc Müller | Architecture diagram; interview B; price proposal, cost per customer and margin; narrated M4 video |
| Mattéo Néré | UI and AI fixes (model choice, fallback, timeouts); experiment framework and before/after runs; BG ETEM forms and phone photos (kept local); real-document test set; merge of the team branches; business case and privacy sections; README and project log |

Details: report section 9 and [`PROJECT_LOG.md`](PROJECT_LOG.md).
