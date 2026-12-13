# Certification and Compliance Tracker

**Product working name:** CertiKeep  
**Initial market:** Construction firms in Luxembourg with 10+ employees  

## 1. Problem statement

Small construction companies need to know whether every worker's safety training, first-aid certificate, forklift licence and other required credentials are still valid. In many small teams, the information sits in a spreadsheet, email attachments, paper folders or someone's memory. Someone has to check dates, chase workers for missing documents and arrange refresher training. Because certificates expire throughout the year, this is a recurring job rather than a once-a-year task. A missed expiry can keep a worker off a site, delay a job or create problems during an inspection.

## 2. Users and customers

Daily users are site or operations managers and HSE (health, safety and environment) officers; employees may upload certificates and receive renewal reminders. The buyer would usually be the owner or operations lead, especially in a company without a dedicated HR team. The first segment is construction businesses in Luxembourg with at least 10 employees, where training records and site-access checks matter.

**Market size.** We start with construction firms in Luxembourg that have at least 10 employees. Our interviews suggest that very small firms do not feel the problem yet: a one-person business owner told us spreadsheets would be enough for years, while a 36-employee company spends about 10 minutes every day checking certificates and sending reminders by hand.

| Step | Number | Source |
|---|---|---|
| Active construction enterprises in Luxembourg (NACE F) | 4,496 | STATEC, Lustat D1300 |
| Share with more than 10 employees | ≈ 24% | Luxinnovation (75.6% have 1–10 employees) |
| **Serviceable market: construction firms with 10+ employees** | **≈ 1,100** | 4,496 × 24% |
| **Target: 5% within three years** | **≈ 55 firms** | our assumption |

Firms of this size have enough workers and certificates that manual tracking becomes a recurring cost, but usually no dedicated HR or HSE software. Once we have customers in Luxembourg, the next step is the Greater Region (Lorraine, Saarland, Rhineland-Palatinate, Wallonia), where many construction firms work across the same borders.


## 3. Interviews

| # | Company type | Size | Interviewee role | How we reached them | Format | Date | Interviewer(s) |
|---|---|---|---|---|---|---|---|
| A | Manages certificates for various types of companies across Luxembourg | 36 employees | HR | Family connection of a team member | Phone, ~10 min | 29 October 2026 | Sacha |
| B | Start-up business, Luxembourg | 1 person (owner) | Owner | Prior acquaintance; first contacted via Discord | Phone, ~15 min | 29 October 2026 | Luc, Sacha |

Names and contact details are kept in a private team file and can be shown on request.

### Interview A: HR, 36-person company
- Tracks employees, certificates and expiry dates in an Excel sheet.
- Main pain: expiries are checked by hand and reminders are sent by hand.
- No missed work so far because of expired certificates, but some last-minute stress and extra work to get renewals done in time.
- Spends about 10 minutes a day checking certificates for 36 employees (~3.5 h/month).
- Most wanted features: automatic reminder emails and one central platform.
- Current cost: only the Office 365 subscription they already pay for.

### Interview B: owner, one-person business
- No employees yet; expects 2–3 within 3–5 years and more paperwork as the company grows.
- Has no system for certifications; would give the task to an employee later.
- Thinks spreadsheets are enough until roughly 100 employees; sees no benefit from CertiKeep at his current size.
- No preference between a custom build and a subscription; would decide on architecture, UI and ease of use. Expects a custom solution to cost from about €30,000.

### What we learned
- The pain is real at 36 employees: manual checks, manual reminders, last-minute renewals.
- Micro-businesses don't feel it. Our segment should be firms with 10+ employees.
- Their current tooling costs almost nothing (Excel/Office 365), so pricing has to be low and saved time has to be obvious.
- Gap: neither interviewee is a construction firm.

## 4. Existing alternatives

- **Excel and calendar reminders:** cheap and familiar, but someone still has to enter dates, chase missing files and keep records up to date.
- **Full HR/HSE compliance software:** may offer more controls, but can be expensive or too complex for a small firm that just needs reliable certificate tracking.
- **Paper folders or doing nothing until an audit:** requires last-minute searching and can leave managers discovering expired or missing documents when they are needed most.

## 5. Value proposition

For site and operations managers at small construction firms who need to keep workers qualified without chasing paperwork, CertiKeep is an AI-assisted certification tracker that flags expiries early, organises renewals and keeps audit-ready records, unlike spreadsheets and calendar reminders.

## 6. Why AI

Certificates arrive as scans, phone photos and PDFs in different layouts, so copying every name, certificate type and expiry date into a spreadsheet is slow and error-prone. AI-based document reading can extract the likely details and match them to a worker's record, while confidence checks send unclear cases to a person. It can also pre-fill renewal paperwork. A manager should still verify extracted dates and any role-specific legal requirements; AI should support compliance decisions, not make them unchecked.

## 7. Milestone log

Dates are taken from the git history. Full details: `docs/submission-one-page.md` (M2), `docs/m3-summary.md`,
`docs/m4-summary.md` and `docs/final-report.md`.

### M1–M2 (27 Oct 2026): problem, market and technical choice
- Repository created; problem statement, users, market size (STATEC, Luxinnovation) and alternatives written.
- Two candidate approaches compared on our first documents: Gemini (AI) and Tesseract OCR with rules (no AI).
  Decision: Gemini, with a person confirming every value. Architecture diagram added.

### Interviews (10 Nov 2026)
- Interview A (HR, 36-person company) and interview B (owner, one-person business) added to this log (section 3).
- Result: the segment is firms with 10+ employees; micro-businesses do not feel the problem.

### M3 (16 Nov 2026): working MVP
- 13 Nov: first website with Gemini extraction (Sacha).
- 15–16 Nov: UI changes, lighter default model, backup model when the main one is overloaded, timeouts (Mattéo);
  updated architecture diagram (Luc); README with run instructions, limitations and contributions.
- Tag `m3`, M3 summary and video.

### M4 (30 Nov 2026): measured and fixed
- 28 Nov: experiment framework (`run_app.py`, `evaluate.py`); cost estimate for regular company use (Sacha).
- 29 Nov: extraction prompt fixed and measured before/after; BG ETEM forklift forms filled in by hand.
- 30 Nov: phone-photo test, costs and data protection; tag `m4`, M4 summary and narrated video.

### Final (13 Dec 2026)
- 5 Dec: 100 mock ID documents from MIDV-2020 tested (Sacha).
- 6–7 Dec: app measured on 376 synthetic certificates; fixes from what it found (Mattéo).
- 12 Dec: MIDV-2020 scored against its labels; extraction fixes; 130 synthetic certificates with handwriting and
  defects; final results, costs and report draft (Sacha).
- 13 Dec: team branches merged; 5 real documents of the team collected, redacted and tested before/after and with
  Tesseract (app 18/20 → 19/20 core fields, Tesseract 5/20); date-converter bug (`28/JAN/2023` dropped) and the
  audit-trail bug fixed; business case rewritten to the brief's 11 points; privacy and EU AI Act section;
  README rewritten (Mattéo).
- 13 Dec: final app run on all sets: team certificates 58/60 → 60/60, synthetic 98 % → 98 % with wrong values
  presented as certain 6 → 2, ID documents 380/390 unchanged. Generator and MIDV download fixed to run on macOS.
- Final results: `docs/final-results.md`. Tag `final-submission`.

## Sources

- STATEC, *Le Luxembourg en chiffres 2024*, active enterprises by economic activity (Lustat D1300): https://statistiques.public.lu/dam-assets/catalogue-publications/luxembourg-en-chiffres/2024/luxembourg-en-chiffres-2024.pdf
- Luxinnovation, *Panorama of Luxembourg's construction ecosystem* (2025): https://luxinnovation.lu/resources/construction-ecosystem-facts-figures
