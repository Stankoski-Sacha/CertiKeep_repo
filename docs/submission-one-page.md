# CertiKeep — technical choice and first MVP plan
**Updated [date] | Initial market: construction firms in Luxembourg with 10+ employees**

**Problem.** Site managers and HSE officers receive certificates (training certificates, licences, medical fitness-for-work certificates) as PDFs, scans and phone photos. CertiKeep extracts the worker name, certificate type and dates, flags missing or expiring certificates and keeps an audit trail. Extracted values are suggestions: a person confirms each one before it counts.

## Two candidate approaches

| Dimension | A. Hosted vision AI (Gemini) | B. Local OCR + rules (Tesseract) |
|---|---|---|
| Output quality | Measured in our experiment (see below) | Measured in our experiment (see below) |
| Cost per unit | Free tier for testing; paid per token in production | No per-request fee; compute and maintenance |
| Latency | Network + model processing | Local processing |
| Data needed | Image + prompt with a fixed JSON schema | Image + language packs + hand-written rules |
| Failure modes | Plausible-looking wrong or invented values; API outage; data leaves our servers | OCR errors on photos; rules miss unseen layouts |
| Vendor lock-in | Medium, reduced by a provider-neutral extraction interface | Low |

## Experiment

**Question:** which approach reads real certificates more reliably?

**Setup.** [N] real or redacted certificates ([describe mix: e.g. 3 medical fitness, 2 first aid, 1 forklift; 4 phone photos, 3 scans, 1 PDF; 1 deliberately blurry]). A person typed what is printed on each document into `experiments/ground_truth.csv` before running the models. Both approaches received the same images. Code: `experiments/` (instructions in `experiments/README.md`).

**Results** (full table in [`experiments/RESULTS.md`](../experiments/RESULTS.md)):

| Metric | Gemini | Tesseract |
|---|---|---|
| Name accuracy | [ ] | [ ] |
| Type accuracy | [ ] | [ ] |
| Issue date accuracy | [ ] | [ ] |
| Expiry date accuracy | [ ] | [ ] |
| **Wrong or invented expiry dates** | [ ] | [ ] |
| Unreadable photo flagged instead of guessed | [ ] | [ ] |
| Average time per document | [ ] | [ ] |

**Decision.** We choose **[Gemini / Tesseract]** because [main reason from the table, e.g. "it read 9/10 expiry dates correctly against 5/10, and the one error was caught by our validation rules"]. [One sentence on what the other approach is still used for, e.g. "Tesseract stays as an offline fallback" or "not used".]

**What the experiment does not show.** [N] documents is a small sample; one document can change the result. We tested only the layouts we had access to.

## Cost estimate — 30 Nov 2026
Experiment: €0 (Gemini free tier, Tesseract is open source, Apache-2.0: https://github.com/tesseract-ocr/tesseract/blob/main/LICENSE).

**Per document (measured).** We measured the tokens Gemini reports for every call on our 12 test documents, with
the app's model `gemini-3.5-flash-lite` and the app's prompt: on average **1,310 input and 142 output tokens** per
document (max 1,783 in total; the 2-page letter used 1,752). At the paid-tier price of $0.30 per 1M input and
$2.50 per 1M output tokens ([Gemini API pricing](https://ai.google.dev/gemini-api/docs/pricing), checked 30 Nov 2026):

- 1,310 × $0.30 / 1M = $0.00039 input + 142 × $2.50 / 1M = $0.00036 output → **≈ $0.00075 per document** (max $0.00086)

**Per company per year.** A company with 100 workers tracks about 300 certificates; most are valid 2–5 years,
so it uploads roughly 60–150 documents a year (assumption, to confirm in interviews). The last row is a heavy case
(200 documents a month).

| Documents | Input tokens | Output tokens | Cost per year |
|---|---:|---:|---:|
| 60 / year | 78,600 | 8,520 | $0.05 |
| 150 / year | 196,500 | 21,300 | $0.11 |
| 2,400 / year (200 / month) | 3,144,000 | 340,800 | $1.80 |

AI cost is negligible. Hosting (≈ €7/month for one small server with backups, shared by many customers) and support
are the real costs. Full costs, price and data protection: [`docs/m4-summary.md`](m4-summary.md).

Earlier version (28 Nov): 1,700 input / 700 output tokens were estimated, with the price of Gemini 3.6 Flash (the
app's backup model). Measured output is 5× smaller and the main model is cheaper, so the cost per document dropped
about 5×; the conclusion (AI cost is negligible) is unchanged.

## Architecture

```mermaid
flowchart TD
    U[Manager uploads PDF/photo] --> V[File validation]
    V --> P[Page/image preprocessing]
    P --> E[Extraction adapter: chosen approach]
    E --> N[Normalize to schema]
    N --> C{Validation in code<br/>expiry after issue, plausible range,<br/>known worker, confidence}
    C -->|unreadable / fails a check / low confidence| R[Needs review]
    C -->|passes| R2[Waiting for confirmation]
    R --> H[Person checks fields next to the scan]
    R2 --> H
    H -->|confirm or correct| DB[(Certificate record<br/>+ confirmed_by, confirmed_at)]
    DB --> T[Workers × certificates table:<br/>valid / expiring 30 or 60 days / expired / missing / needs review]
    DB --> X[Reminders + audit export]
```

Rules implemented in `certikeep/domain.py` (the experiment uses the same code): a certificate never turns green on the model's word alone; it needs no validation issues **and** a person's confirmation, which is recorded with name and time.

## Limitations and when we would switch
1. Small sample of real documents; layouts from other training providers may behave differently.
2. A correct date can be attached to the wrong field (issue vs expiry). Validation rules catch some of these, human confirmation catches the rest.
3. Extraction cannot establish legal or site compliance; the required certificates per role are configured by the company.

We would switch approach if, on a larger set (≥ 30 documents), the other approach produces fewer wrong or invented expiry dates at an acceptable cost.

## MVP plan

| Task | Owner | Due |
|---|---|---|
| Collect and redact scans, write ground truth | Mattéo | [date] |
| Run Gemini pipeline, tune prompt | Luc | [date] |
| Run Tesseract pipeline, evaluate, write RESULTS.md | Sacha | [date] |
| Two interviews with construction firms each | Sacha, Luc, Mattéo | [date] |
| Exact market numbers from STATEC (Lustat D1301) | Mattéo | [date] |
| Decision + cost estimate in this document | Luc | [date] |
| Review screen: scan next to extracted fields, confirm button (M3) | [owner] | [date] |
| Workers × certificates status table + reminders (M3) | [owner] | [date] |
| Audit export with confirmed_by / confirmed_at (M3) | [owner] | [date] |
| Made costs approximations for regular company usage | Sacha | |
| Made the ID scans with 100 ids from the MIDV-2020 dataset | Sacha | |
