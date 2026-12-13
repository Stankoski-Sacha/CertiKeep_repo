# MIDV-2020 Fake ID Extraction — Results Analysis

**Run date:** 05 Dec 2026  
**Dataset:** 100 fake identity documents from MIDV-2020 (`instance/ids/00.jpg`–`99.jpg`)  
**Model:** `gemini-3.5-flash-lite`  
**Pipeline:** CertiKeep `certikeep/extraction.py` (ID-aware prompt + schema)  
**Run mode:** no fallback model, 7 s pause between requests, 3 retries  
**Token tracking:** enabled with `GEMINI_TRACK_USAGE=1` / `--track-usage`

> **Update 12 Dec 2026: scored against the MIDV-2020 labels.** MIDV-2020 does label every field (in
> `templates.tar`, document NN is the same document in every set). Scored against those labels
> (`experiments/midv/`, set `srb100`), this run has **13 wrong values, not 1**: 2 wrong expiry dates
> (64, 66), 1 wrong issue date, 2 wrong names (19: surname taken from the address line; 65), 2 document
> numbers (61: invented where glare hides the number; 67: extra digit), 6 birth dates. The consistency
> checks below confirmed only one of them (64). See
> [`experiments/midv/RESULTS.md`](experiments/midv/RESULTS.md) for this run and for a 100-document
> sample of all 10 document types, before/after and against Tesseract.

> These are synthetic MIDV-2020 documents, not real people. The analysis measures extraction completeness, internal consistency and cost; it does **not** claim accuracy against a ground-truth annotation set.

## At a glance

| Metric | Result |
|---|---:|
| Images processed | **100/100** |
| Readable | **100/100** |
| Classified as identity documents | **100/100** |
| Passports | **100/100** |
| Non-null field values extracted | **1,000** |
| Non-null values with high confidence | **999/1,000** (99.9%) |
| Distinct names / ID numbers | **100 / 100** |
| Confirmed extraction error in targeted checks | **1** (`64.jpg` expiry) |
| Total tokens | **244,576** |
| Paid-tier equivalent | **$0.15384** |

**Key findings**

- All 100 images were read successfully and classified as identity documents. All were Serbian passports.
- 10 of the 11 target fields were present for every document; `address` was null for all 100, which is expected for passports.
- 999 of the 1,000 non-null values were high confidence (99.9%). The only low-confidence value is the name on `65.jpg`.
- 99/100 passports have a validity period of 10 years (±1 day). `64.jpg` is the sole outlier: its expiry date was misread.
- The run used 244,576 tokens. At standard paid-tier rates this is **$0.15384** for all 100 IDs, about **$0.00154 per ID**.
- On the free tier the actual charge is **$0.00**; the dollar figure is the equivalent paid-tier value.

## 1. Method

- Every image in `instance/ids/` was sent through the same extraction function the CertiKeep app uses in production.
- The prompt was extended to recognise identity documents and return an additional set of ID fields.
- Gemini returned structured JSON; code normalised dates, sex, country codes and ID numbers.
- Token usage was captured from the SDK's `usage_metadata` for every call.
- Raw results are in `experiments/results/app/<file>.json`; a flat export is in `instance/ids_results.csv`.

## 2. Extraction coverage and confidence

| Field | Present | High | Medium | Low |
|---|---:|---:|---:|---:|
| `worker_name` | 100/100 | 99 | 0 | 1 |
| `certificate_type` | 100/100 | 100 | 0 | 0 |
| `issue_date` | 100/100 | 100 | 0 | 0 |
| `expiry_date` | 100/100 | 100 | 0 | 0 |
| `id_type` | 100/100 | 100 | 0 | 0 |
| `id_number` | 100/100 | 100 | 0 | 0 |
| `issuing_country` | 100/100 | 100 | 0 | 0 |
| `issuing_country_code` | 100/100 | 100 | 0 | 0 |
| `date_of_birth` | 100/100 | 100 | 0 | 0 |
| `sex` | 100/100 | 100 | 0 | 0 |
| `address` | 0/100 | 0 | 0 | 0 |

**Interpretation**

- `address` is 0/100 by design: Serbian passports do not print a residence address. This is not a failure.
- `certificate_type` is always `other` because these are identity documents, not worker certificates.
- The only low-confidence value in the whole run is `worker_name` on `65.jpg` (`SONJA SRELAHOVIC`); the printed name likely carries a diacritic that the model could not resolve confidently.

## 3. Document profile

| Property | Distribution |
|---|---|
| Document type | passport: 100 |
| Issuing country | Serbia: 95, Republic of Serbia: 5 |
| Country code | SRB: 100 |
| Sex | M: 50, F: 50 |
| Issue years | 2011: 14, 2012: 6, 2013: 10, 2014: 20, 2015: 9, 2016: 11, 2017: 8, 2018: 11, 2019: 11 |
| Expiry years | 2021: 14, 2022: 6, 2023: 10, 2024: 20, 2025: 9, 2026: 11, 2027: 8, 2028: 11, 2029: 11 |
| Age at issue | 40–49: 24, 18–29: 30, 30–39: 25, 0–17: 9, 50–59: 8, 60+: 4 |
| Expired as of 05 Dec 2026 | **69/100** |
| Still valid as of 05 Dec 2026 | **31/100** |

The 50/50 sex split and the tidy issue-year spread are consistent with a balanced synthetic dataset rather than a random sample. The expiry-year distribution is simply the issue-year distribution shifted by ten years.

## 4. Data quality and consistency

### Names

- 100/100 unique names, no duplicates.
- 74 names contain non-ASCII characters (e.g. `Ć`, `Š`, `Ž`), and all but one were extracted with high confidence.
- `65.jpg` is the only low-confidence name. The MRZ suggests `SONJA SRELAHOVIC` / `SRELAHOVIĆ`; this is a good candidate for manual spot-checking.

### ID numbers

- 100/100 unique numbers; no duplicate identifiers.
- Length: 9 digits: 99, 10 digits: 1.
- All numbers are numeric and contain no whitespace after normalisation.
- Leading zeros are preserved on **9** IDs (for example `011946553, 071184832, 066254666, 018722869, 069383636, 034392108, 053968171, 056989387, 093450855`). This matters because identifiers must never be treated as integers.
- `67.jpg` has a 10-digit number (`4830130436`) while every other document has 9 digits. The MRZ on the image also reads `4830130436`, so this appears to be a property of the synthetic document, not an extraction error.

### Dates

- Issue dates range from **2011-01-03** to **2019-12-10**.
- Expiry dates range from **2021-01-03** to **2029-12-10**.
- Dates of birth range from **1950-03-19** to **2002-01-15**.
- Every document satisfies `date_of_birth < issue_date < expiry_date`.
- **99/100** documents have a validity of 10 years ±1 day (3,651–3,653 days). The remaining document is `64.jpg` at **9.57 years**.
- `64.jpg` is a confirmed extraction error: the model returned `expiry_date = 2024-03-20`, but the printed date / MRZ indicates **2024-08-26**. Correcting it makes the validity exactly ten years.
- Nine documents had an age under 18 at issue. Their validity is still ten years. That is worth a policy check for the synthetic dataset, but it is not necessarily an extraction error.

## 5. Anomalies and follow-ups

| File | Observation | Assessment |
|---|---|---|
| `64.jpg` | Expiry `2024-03-20`; printed/MRZ expiry is `2024-08-26` | **Clear extraction error.** Only date-consistency outlier. |
| `67.jpg` | 10-digit ID number vs 9 digits for the other 99 | MRZ matches 10 digits; likely a dataset/document anomaly, not an OCR error. |
| `65.jpg` | Name confidence `low`; diacritic may be missing | Verify manually against the printed name. |
| `02`, `28`, `29`, `49`, `68` | `issuing_country` = `Republic of Serbia` instead of `Serbia` | Naming inconsistency; normalise to `Serbia` / `SRB` downstream. |
| `11`, `18`, `20`, `31`, `37`, `42`, `43`, `57`, `58` | Holder was under 18 at issue (youngest 11.4 years) | Plausibility check, not proven error. |

## 6. Token usage, latency and cost

### Token usage

| Metric | Input | Output | Total |
|---|---:|---:|---:|
| Sum | 208,000 | 36,576 | **244,576** |
| Mean per ID | 2,080.0 | 365.8 | **2,445.8** |
| Median | 2,080 | 367 | **2,447** |
| Minimum | 2,080 | 359 | **2,439** |
| Maximum | 2,080 | 374 | **2,454** |

- Input tokens were constant at **2,080** per call: the prompt and image size are effectively fixed.
- Output tokens varied from **359** to **374**, a spread of only 15 tokens.
- Output/input ratio: **17.6%**.

### Latency

| Metric | Seconds |
|---|---:|
| Mean | 3.97 |
| Median | 3.80 |
| Minimum | 1.89 |
| Maximum | 9.59 |
| Total API time | 396.9 |

The runner waits 7 s between files, so the estimated wall-clock time for 100 files was about **18.2 minutes**.

### Price equivalent

Rates used: **$0.30 per 1M input tokens** and **$2.50 per 1M output tokens** for Gemini 3.5 Flash-Lite on the standard paid tier. Source: [Google AI Studio — Gemini Developer API pricing](https://ai.google.dev/gemini-api/docs/pricing), checked 05 Dec 2026.

| Item | Rate | Tokens | Cost |
|---|---:|---:|---:|
| Input | $0.30 / 1M | 208,000 | $0.06240 |
| Output | $2.50 / 1M | 36,576 | $0.09144 |
| **Total** | | **244,576** | **$0.15384** |

| Scale | Estimated paid-tier cost |
|---|---:|
| 1 ID | $0.00154 |
| 100 IDs (this run) | $0.15384 |
| 1,000 IDs | $1.5384 |
| 10,000 IDs | $15.384 |
| 100,000 IDs | $153.84 |

The actual run was on the free tier, so the real charge was **$0.00**. The figures above are the equivalent cost if the same run were billed at standard paid-tier rates.

## 7. Caveats

- **No ground-truth annotations were available in the repository.** This report measures completeness, plausibility, internal consistency and cost; it is not a field-level accuracy benchmark.
- The `64.jpg` error was found by checking outliers and manually inspecting the image. Other subtle errors may remain in documents that passed the consistency checks.
- The documents are synthetic MIDV-2020 samples. Names and identifiers should not be treated as real personal data.
- Price estimates exclude taxes and assume standard paid-tier rates. Free-tier terms, caching, batch/flex discounts and future price changes are not included.
- `address` being empty is expected for Serbian passports, not an extraction failure.

## Appendix — all 100 results

| File | Name | Sex | Date of birth | ID number | Issued | Expires | Validity | Tokens | Latency | Flags |
|---|---|:---:|---|---|---|---|---:|---:|---:|---|
| `00.jpg` | VELIMIROVIĆ KRSTO | M | 1974-08-15 | `391347183` | 2015-08-12 | 2025-08-12 | 10.0y | 2,453 | 4.19s | — |
| `01.jpg` | Pribislav Popadić | M | 1970-11-22 | `283430483` | 2011-01-03 | 2021-01-03 | 10.0y | 2,447 | 1.97s | — |
| `02.jpg` | Ratimir Tanacković | M | 1988-12-13 | `350096319` | 2014-10-02 | 2024-10-02 | 10.0y | 2,442 | 2.54s | country label variant |
| `03.jpg` | ZIVORAD NESTOROVSKI | M | 1980-01-15 | `011946553` | 2014-01-27 | 2024-01-27 | 10.0y | 2,444 | 2.62s | — |
| `04.jpg` | Ilija Nešić | M | 1993-06-23 | `710147339` | 2016-08-09 | 2026-08-09 | 10.0y | 2,446 | 3.84s | — |
| `05.jpg` | SANDRA NOVAKOVIC | F | 1995-01-30 | `847370975` | 2015-09-17 | 2025-09-17 | 10.0y | 2,441 | 2.52s | — |
| `06.jpg` | HANA BORISOV | F | 1991-12-29 | `817222170` | 2014-08-11 | 2024-08-11 | 10.0y | 2,440 | 1.94s | — |
| `07.jpg` | ĐURICA ZEBIĆ | F | 1993-10-02 | `196918486` | 2015-02-08 | 2025-02-08 | 10.0y | 2,447 | 3.81s | — |
| `08.jpg` | DOBRICA HRISTOV | F | 1982-02-24 | `898549962` | 2016-01-27 | 2026-01-27 | 10.0y | 2,441 | 2.42s | — |
| `09.jpg` | MIRA KOSTIĆ | F | 1996-10-19 | `459606607` | 2015-05-11 | 2025-05-11 | 10.0y | 2,446 | 2.13s | — |
| `10.jpg` | VIDAK KRSMANOVIĆ | M | 1983-01-29 | `113039951` | 2019-07-13 | 2029-07-13 | 10.0y | 2,448 | 2.40s | — |
| `11.jpg` | ZVONIMIR JELIĆ | M | 2001-12-22 | `252513747` | 2017-06-21 | 2027-06-21 | 10.0y | 2,448 | 3.20s | minor at issue |
| `12.jpg` | KUZMAN RISTOVSKI | M | 1992-09-19 | `338452342` | 2014-09-30 | 2024-09-30 | 10.0y | 2,443 | 2.45s | — |
| `13.jpg` | Ljubisav Cvetkovic | M | 1994-07-08 | `219771747` | 2017-09-20 | 2027-09-20 | 10.0y | 2,442 | 2.98s | — |
| `14.jpg` | SIMO DAPČEVIĆ | M | 1993-08-07 | `616342968` | 2018-12-09 | 2028-12-09 | 10.0y | 2,448 | 2.76s | — |
| `15.jpg` | AMINA RISTIĆ | F | 1970-12-27 | `327316027` | 2019-09-22 | 2029-09-22 | 10.0y | 2,447 | 2.18s | — |
| `16.jpg` | LIDIJA NIKOLIĆ | F | 1993-01-17 | `976600073` | 2011-08-06 | 2021-08-06 | 10.0y | 2,448 | 5.29s | — |
| `17.jpg` | VERA SAPONJIC | F | 1980-01-25 | `223458741` | 2019-12-10 | 2029-12-10 | 10.0y | 2,447 | 1.89s | — |
| `18.jpg` | Dorotea Lalic Cvetkovic | F | 2000-08-13 | `800238078` | 2011-12-25 | 2021-12-25 | 10.0y | 2,442 | 3.13s | minor at issue |
| `19.jpg` | ZORA SIME MARKOVICA | F | 1989-04-02 | `180674119` | 2014-09-29 | 2024-09-29 | 10.0y | 2,448 | 4.88s | — |
| `20.jpg` | PAVLE JOCIĆ | M | 2002-01-15 | `294272908` | 2018-07-31 | 2028-07-31 | 10.0y | 2,446 | 6.14s | minor at issue |
| `21.jpg` | SIMO NASTASIC | M | 1975-12-19 | `189185833` | 2016-01-13 | 2026-01-13 | 10.0y | 2,447 | 2.32s | — |
| `22.jpg` | JANKO TADIĆ | M | 1976-01-21 | `831196930` | 2018-03-06 | 2028-03-06 | 10.0y | 2,447 | 2.95s | — |
| `23.jpg` | SINIŠA STEFANOVIĆ | M | 1978-09-04 | `832001695` | 2016-10-03 | 2026-10-03 | 10.0y | 2,449 | 2.83s | — |
| `24.jpg` | MILORAD GIŠIĆ | M | 1983-09-26 | `071184832` | 2018-03-01 | 2028-03-01 | 10.0y | 2,442 | 3.49s | — |
| `25.jpg` | TAMARA VLADIĆ | F | 1992-08-03 | `128331467` | 2013-12-11 | 2023-12-11 | 10.0y | 2,446 | 2.91s | — |
| `26.jpg` | BORKA PETROVIĆ | F | 1986-05-05 | `066254666` | 2019-05-06 | 2029-05-06 | 10.0y | 2,442 | 3.15s | — |
| `27.jpg` | LJUBA UROŠEVIĆ | F | 1999-09-17 | `249813905` | 2017-10-28 | 2027-10-28 | 10.0y | 2,443 | 1.96s | — |
| `28.jpg` | JANA VUKOMANOVIĆ | F | 1979-09-27 | `190612451` | 2019-11-28 | 2029-11-28 | 10.0y | 2,450 | 3.62s | country label variant |
| `29.jpg` | LJUBICA VELIMIROVIĆ | F | 1995-03-15 | `624861682` | 2013-12-26 | 2023-12-26 | 10.0y | 2,451 | 2.79s | country label variant |
| `30.jpg` | MILOS VASILJEVIC | M | 1978-03-12 | `238215797` | 2014-03-07 | 2024-03-07 | 10.0y | 2,448 | 1.97s | — |
| `31.jpg` | RADIĆ ŽIVIĆ | M | 1998-12-20 | `537268942` | 2011-03-07 | 2021-03-07 | 10.0y | 2,440 | 4.57s | minor at issue |
| `32.jpg` | FILIP RAJKOVIĆ | M | 1975-03-19 | `871212036` | 2017-11-05 | 2027-11-05 | 10.0y | 2,453 | 3.67s | — |
| `33.jpg` | BRACO ZORIĆ | M | 1989-12-01 | `956945162` | 2015-07-01 | 2025-07-01 | 10.0y | 2,440 | 4.02s | — |
| `34.jpg` | VLADAN ARSIC | M | 1989-01-17 | `907969784` | 2017-12-01 | 2027-12-01 | 10.0y | 2,439 | 3.67s | — |
| `35.jpg` | Branka Lazarević | F | 1981-07-25 | `350341095` | 2014-02-23 | 2024-02-23 | 10.0y | 2,440 | 4.40s | — |
| `36.jpg` | RADINA FILIPOVIĆ | F | 1971-11-14 | `619383573` | 2018-07-03 | 2028-07-03 | 10.0y | 2,441 | 4.31s | — |
| `37.jpg` | KSENIJA GOJKOVIĆ | F | 1998-12-10 | `018722869` | 2011-12-04 | 2021-12-04 | 10.0y | 2,450 | 9.59s | minor at issue |
| `38.jpg` | AMINA TANACKOVIĆ | F | 1981-10-14 | `125711118` | 2013-04-07 | 2023-04-07 | 10.0y | 2,448 | 3.87s | — |
| `39.jpg` | ALEKSANDRA VUJIĆ | F | 1970-02-13 | `819839600` | 2017-03-20 | 2027-03-20 | 10.0y | 2,448 | 5.55s | — |
| `40.jpg` | Dabiziv Simic | M | 1993-08-31 | `863294855` | 2014-06-18 | 2024-06-18 | 10.0y | 2,447 | 4.02s | — |
| `41.jpg` | RADOMAN JOVANOVIĆ | M | 1984-11-04 | `686563772` | 2014-10-27 | 2024-10-27 | 10.0y | 2,449 | 4.58s | — |
| `42.jpg` | BOZA NIKOLIĆ | M | 1996-09-19 | `847014659` | 2014-02-21 | 2024-02-21 | 10.0y | 2,447 | 3.59s | minor at issue |
| `43.jpg` | SLAVEN KARANOVIĆ | M | 1996-09-01 | `774937117` | 2012-02-17 | 2022-02-17 | 10.0y | 2,448 | 6.43s | minor at issue |
| `44.jpg` | MIRKO PEJIĆ | M | 1978-12-06 | `639671489` | 2011-07-22 | 2021-07-22 | 10.0y | 2,440 | 3.72s | — |
| `45.jpg` | MIRA RAKOČEVIĆ | F | 1975-03-21 | `335403448` | 2013-03-22 | 2023-03-22 | 10.0y | 2,450 | 3.30s | — |
| `46.jpg` | SANJA BORISAVLJEVIĆ | F | 1986-09-05 | `340451152` | 2011-02-23 | 2021-02-23 | 10.0y | 2,449 | 9.16s | — |
| `47.jpg` | MINA TANACKOVIĆ | F | 1975-05-17 | `151880249` | 2011-08-04 | 2021-08-04 | 10.0y | 2,442 | 3.36s | — |
| `48.jpg` | MARINA TASIĆ | F | 1983-02-15 | `069383636` | 2012-07-15 | 2022-07-15 | 10.0y | 2,440 | 4.39s | — |
| `49.jpg` | KSENIJA ALEKSIĆ | F | 1979-02-19 | `473054026` | 2017-11-16 | 2027-11-16 | 10.0y | 2,444 | 3.23s | country label variant |
| `50.jpg` | BOŽIDAR TAŠIĆ | M | 1988-05-04 | `998599667` | 2014-05-23 | 2024-05-23 | 10.0y | 2,449 | 6.05s | — |
| `51.jpg` | BOŠKO MARINKOVIĆ | M | 1984-02-15 | `413202991` | 2016-11-22 | 2026-11-22 | 10.0y | 2,449 | 5.21s | — |
| `52.jpg` | NENAD GRGUROVIĆ | M | 1987-10-06 | `393334087` | 2019-03-16 | 2029-03-16 | 10.0y | 2,449 | 3.09s | — |
| `53.jpg` | Miodrag Vladić | M | 1971-06-15 | `629235455` | 2014-11-11 | 2024-11-11 | 10.0y | 2,441 | 4.97s | — |
| `54.jpg` | ADAM CVETKOVIĆ | M | 1975-03-19 | `384099295` | 2017-03-13 | 2027-03-13 | 10.0y | 2,442 | 7.59s | — |
| `55.jpg` | RENJA UGLJANIN | F | 1974-11-25 | `250647033` | 2011-12-16 | 2021-12-16 | 10.0y | 2,447 | 5.66s | — |
| `56.jpg` | DAMJANKA ĆARAPIĆ | F | 1997-08-12 | `149208784` | 2016-03-26 | 2026-03-26 | 10.0y | 2,449 | 4.39s | — |
| `57.jpg` | ANDREA RISTOVSKI | F | 2001-02-01 | `924851473` | 2014-08-06 | 2024-08-06 | 10.0y | 2,448 | 4.18s | minor at issue |
| `58.jpg` | DANA UROŠEVIĆ | F | 1999-04-01 | `487344410` | 2013-07-29 | 2023-07-29 | 10.0y | 2,448 | 5.26s | minor at issue |
| `59.jpg` | SARA SANDIĆ | F | 1988-06-02 | `312063323` | 2012-04-07 | 2022-04-07 | 10.0y | 2,446 | 2.86s | — |
| `60.jpg` | Goran Jankovic | M | 1979-02-07 | `034392108` | 2013-03-17 | 2023-03-17 | 10.0y | 2,445 | 3.36s | — |
| `61.jpg` | MIRAN GOJKOVIĆ | M | 1973-10-23 | `205974737` | 2011-01-13 | 2021-01-13 | 10.0y | 2,448 | 3.80s | — |
| `62.jpg` | OGNJEN VASILJEVIC | M | 1970-03-03 | `564532463` | 2016-04-24 | 2026-04-24 | 10.0y | 2,449 | 5.48s | — |
| `63.jpg` | RADIŠA NASTASIĆ | M | 1972-10-09 | `325058668` | 2012-09-22 | 2022-09-22 | 10.0y | 2,448 | 3.07s | — |
| `64.jpg` | VUK KUZMANOVIĆ | M | 1996-08-24 | `711683595` | 2014-08-26 | 2024-03-20 | 9.6y | 2,449 | 4.19s | expiry mismatch |
| `65.jpg` | SONJA SRELAHOVIC | F | 1977-12-25 | `260796693` | 2015-12-20 | 2025-12-20 | 10.0y | 2,448 | 2.92s | low-confidence field |
| `66.jpg` | MINNA GAVRILOVIC | F | 1992-01-17 | `363939579` | 2016-02-09 | 2026-02-08 | 10.0y | 2,448 | 2.98s | — |
| `67.jpg` | NATAŠA LAZAREVIĆ | F | 1979-05-17 | `4830130436` | 2011-07-18 | 2021-07-18 | 10.0y | 2,451 | 4.69s | 10-digit ID |
| `68.jpg` | ANA ANTIĆ | F | 1999-05-22 | `816252718` | 2019-03-22 | 2029-03-21 | 10.0y | 2,440 | 5.36s | country label variant |
| `69.jpg` | BOSILJKA NIKOLIĆ | F | 1976-03-03 | `128994807` | 2019-10-23 | 2029-10-23 | 10.0y | 2,444 | 4.19s | — |
| `70.jpg` | GORDAN PAVLOVIĆ | M | 1980-08-12 | `688210784` | 2018-03-03 | 2028-03-03 | 10.0y | 2,447 | 3.89s | — |
| `71.jpg` | OBRAD FILIPOVIĆ | M | 1995-05-12 | `625813267` | 2013-12-17 | 2023-12-17 | 10.0y | 2,445 | 3.68s | — |
| `72.jpg` | SLAVOLJUB BLAGOJEVIĆ | M | 1992-01-13 | `920585576` | 2014-03-10 | 2024-03-10 | 10.0y | 2,451 | 4.62s | — |
| `73.jpg` | SLAVEN PEJIĆ | M | 1977-04-03 | `666784327` | 2011-12-14 | 2021-12-14 | 10.0y | 2,447 | 4.45s | — |
| `74.jpg` | VISESLAV VUJIC | M | 1971-09-08 | `559391501` | 2012-05-14 | 2022-05-14 | 10.0y | 2,448 | 3.59s | — |
| `75.jpg` | AMINA BORISAVLJEVIĆ | F | 1995-04-07 | `307585989` | 2014-11-21 | 2024-11-21 | 10.0y | 2,443 | 3.72s | — |
| `76.jpg` | Ivana Saponjic | F | 1974-08-11 | `443082652` | 2018-02-20 | 2028-02-20 | 10.0y | 2,447 | 3.96s | — |
| `77.jpg` | SOFIJA JOCIC | F | 1975-05-11 | `053968171` | 2013-08-01 | 2023-08-01 | 10.0y | 2,447 | 4.06s | — |
| `78.jpg` | VLATKA FILIPOVIĆ | F | 1973-04-09 | `251220393` | 2015-05-19 | 2025-05-19 | 10.0y | 2,442 | 3.34s | — |
| `79.jpg` | PETRA BOJEVIĆ | F | 1992-10-08 | `809723866` | 2016-09-27 | 2026-09-27 | 10.0y | 2,447 | 4.00s | — |
| `80.jpg` | DUŠAN JOVANOVIĆ | M | 1967-12-01 | `056989387` | 2014-11-06 | 2024-11-06 | 10.0y | 2,449 | 3.46s | — |
| `81.jpg` | Radivoje Ristovski | M | 1969-10-29 | `457195261` | 2016-12-12 | 2026-12-12 | 10.0y | 2,441 | 4.67s | — |
| `82.jpg` | BORIS JANKOVIĆ | M | 1962-07-29 | `239003579` | 2018-06-19 | 2028-06-19 | 10.0y | 2,448 | 4.08s | — |
| `83.jpg` | PERA POPOVIĆ | M | 1961-09-06 | `482759604` | 2019-06-15 | 2029-06-15 | 10.0y | 2,447 | 3.24s | — |
| `84.jpg` | MIJAT LAZIĆ | M | 1957-11-06 | `264159206` | 2018-08-18 | 2028-08-18 | 10.0y | 2,447 | 3.94s | — |
| `85.jpg` | SANDRA SANDIĆ | F | 1964-04-08 | `656462763` | 2015-08-20 | 2025-08-20 | 10.0y | 2,440 | 4.46s | — |
| `86.jpg` | SLADANA RISTIC | F | 1953-10-11 | `994429250` | 2012-08-17 | 2022-08-17 | 10.0y | 2,446 | 4.57s | — |
| `87.jpg` | SLOBODANKA KOSTIĆ | F | 1956-06-04 | `849664298` | 2016-10-07 | 2026-10-07 | 10.0y | 2,454 | 3.45s | — |
| `88.jpg` | JELENA MANDIĆ | F | 1965-08-01 | `155001129` | 2014-11-07 | 2024-11-07 | 10.0y | 2,441 | 3.75s | — |
| `89.jpg` | NATALIJA ARSIC | F | 1966-03-25 | `955426242` | 2011-06-17 | 2021-06-17 | 10.0y | 2,440 | 3.69s | — |
| `90.jpg` | KOSTA ANDRIĆ | M | 1950-03-19 | `963267336` | 2019-06-26 | 2029-06-26 | 10.0y | 2,440 | 3.61s | — |
| `91.jpg` | FILOTIJE JOCIĆ | M | 1970-09-16 | `130930820` | 2015-06-15 | 2025-06-15 | 10.0y | 2,442 | 5.27s | — |
| `92.jpg` | VLATKO TADIĆ | M | 1959-11-26 | `777863095` | 2018-11-14 | 2028-11-14 | 10.0y | 2,447 | 3.53s | — |
| `93.jpg` | Miljan Borisov | M | 1951-09-24 | `547978623` | 2013-02-16 | 2023-02-16 | 10.0y | 2,445 | 4.43s | — |
| `94.jpg` | MOJSIJE VUJIĆ | M | 1969-10-28 | `314307330` | 2018-05-06 | 2028-05-06 | 10.0y | 2,448 | 3.81s | — |
| `95.jpg` | MIRKA IGNJATOVIĆ | F | 1956-06-12 | `159869146` | 2014-09-29 | 2024-09-29 | 10.0y | 2,448 | 4.18s | — |
| `96.jpg` | DAMJANKA KRSMANOVIĆ | F | 1962-11-29 | `507797779` | 2014-07-26 | 2024-07-26 | 10.0y | 2,444 | 4.27s | — |
| `97.jpg` | DUBRAVKA VLAHOVIĆ | F | 1969-05-04 | `830381638` | 2013-03-04 | 2023-03-04 | 10.0y | 2,445 | 7.34s | — |
| `98.jpg` | MALINA BOJEVIĆ | F | 1963-10-07 | `093450855` | 2019-08-20 | 2029-08-20 | 10.0y | 2,441 | 4.88s | — |
| `99.jpg` | MINA KARANOVIĆ | F | 1970-11-21 | `559936271` | 2011-02-02 | 2021-02-02 | 10.0y | 2,447 | 4.94s | — |

---

Generated from `experiments/results/app/*.json` (100 records) with token tracking enabled. Flat data: `instance/ids_results.csv`.
