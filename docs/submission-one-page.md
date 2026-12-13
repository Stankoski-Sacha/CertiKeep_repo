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

## Cost estimate — updated 12 Dec 2026
Experiment: €0 (Gemini free tier, Tesseract is open source, Apache-2.0: https://github.com/tesseract-ocr/tesseract/blob/main/LICENSE).

**Per document (measured, checkable).** Every Gemini call saves the token counts Gemini reports (`usage` in each raw
result, committed in `experiments/*/results/`). The app as it ships (model `gemini-3.5-flash-lite`, prompt with
the December fixes) used on average **2,286 input and 258 output tokens** per document over 96 synthetic
certificates (max 2,679 in total). At the paid-tier price of $0.30 per 1M input and $2.50 per 1M output tokens
([Gemini API pricing](https://ai.google.dev/gemini-api/docs/pricing), checked 05 Dec 2026):

- 2,286 × $0.30 / 1M = $0.00069 input + 258 × $2.50 / 1M = $0.00065 output → **≈ $0.0013 per document**

Other runs, same price: team certificates $0.0010, ID documents $0.0015 per document. All figures are computed
from the raw outputs by `experiments/final_report.py`; see [`docs/final-results.md`](final-results.md).

**Per company per year.** A company with 100 workers tracks about 300 certificates; most are valid 2–5 years,
so it uploads roughly 60–150 documents a year (assumption, to confirm in interviews). The last row is a heavy case
(200 documents a month).

| Documents | Input tokens | Output tokens | Cost per year |
|---|---:|---:|---:|
| 60 / year | 137,160 | 15,480 | $0.08 |
| 150 / year | 342,900 | 38,700 | $0.20 |
| 2,400 / year (200 / month) | 5,486,400 | 619,200 | $3.19 |

AI cost is negligible. Hosting (≈ €7/month for one small server with backups, shared by many customers) and support
are the real costs. Full costs, price and data protection: [`docs/m4-summary.md`](m4-summary.md).

History: 28 Nov estimate 1,700 / 700 tokens (backup model's price); 30 Nov measurement 1,310 / 142 tokens on 12
documents (raw data not committed). The prompt has grown since (ID documents, handwriting, refresher dates), so a
document now costs about 1.8× the 30 Nov figure; the conclusion (AI cost is negligible) is unchanged.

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

Rules implemented in `experiments/validation.py`: a certificate never turns green on the model's word alone; it needs no validation issues **and** a person's confirmation, which is recorded with name and time.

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
