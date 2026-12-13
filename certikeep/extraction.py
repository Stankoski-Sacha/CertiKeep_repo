"""AI feature: read a certificate scan with Gemini and return structured fields.

The model only *suggests* values. They are validated in code (domain.validate) and
a person must confirm them before a certificate can turn green.
"""
from __future__ import annotations

import html
import json
import os
import re
import time
from dataclasses import dataclass, field

from .domain import CERT_TYPES, canonical_cert_type, parse_mrz, parse_printed_date

FIELDS = ["worker_name", "certificate_type", "issue_date", "expiry_date"]   # asked for every document
EXTRA_FIELDS = ["renewal_date"]           # certificates with a refresher section (not stored as a column)
ID_FIELDS = ["id_type", "id_number", "issuing_country", "issuing_country_code",
             "date_of_birth", "sex", "address"]                             # identity documents only
ALL_FIELDS = FIELDS + EXTRA_FIELDS + ID_FIELDS
DATE_FIELDS = {"issue_date", "expiry_date", "renewal_date", "date_of_birth"}
DOCUMENT_KINDS = ["certificate", "identity_document", "other"]
ID_TYPES = ["id_card", "passport", "residence_permit", "driving_licence", "other"]

PROMPT = """You are reading ONE document that a company uploaded about one of its workers: either a
certificate (training certificate, licence, medical fitness-for-work certificate) or an identity
document (ID card, passport, residence permit, driving licence).

Step 1 - set document_kind:
- "certificate": the document itself proves that a training was passed, a licence was granted, or a
  person was found fit for work.
- "identity_document": an ID card, passport, residence permit or driving licence.
- "other": everything else. Letters ABOUT a certificate or an exam are NOT certificates: appointment
  letters / convocations, exam requests, reminders, invoices, registration confirmations, cover letters.

Step 2 - extract these fields for EVERY document:
- worker_name: full name of the person the document is about (not the doctor, trainer, issuing
  authority or company). On identity documents write the given names first, then the surname.
- certificate_type: one of {types}. Use "other" if none fits, and always "other" for identity
  documents and for document_kind "other". The type is what the document itself certifies, NOT the
  person's job: a medical fitness certificate that names the job (e.g. crane operator, scaffolder) is
  "medical_fitness".
- issue_date: date of issue / exam / training.
- expiry_date: date the document stops being valid (expiry, "valid until", next exam due).
  It must be a full date printed on the document. A validity PERIOD is not an expiry date: if the
  document only says how long it is valid ("Validity: 3 years", "valable 5 ans", "Gültigkeit: 2 Jahre",
  "valid for 12 months"), expiry_date is null, even though you could work it out. Dates of birth, signing
  dates and dates of later refresher trainings or instructions ("Unterweisung am") are never the expiry date.
- renewal_date: ONLY for certificates with a refresher / re-instruction section ("Fortbildung/Unterweisung",
  "recyclage", "refresher"): the latest date filled in there. null if that section is empty
  or absent. This is never the issue date.
- handwritten: true if any of the dates you extracted is handwritten, false if all are printed or typed.

Step 3 - ONLY for document_kind "identity_document", also extract these (leave them out otherwise):
- id_type: id_card, passport, residence_permit, driving_licence or other.
- id_number: the document number, copied character by character. Letters and digits are easy to mix up
  (O/0, I/1, S/5, B/8). If the number is printed twice (in its field and in the machine-readable zone,
  the lines of "<" characters at the bottom) and the two disagree, give the printed field with confidence "low".
- issuing_country: English name of the country that issued the document.
- issuing_country_code: ISO 3166-1 alpha-3 code of that country (FIN, ESP, GRC...). Use the code printed
  on the document when there is one.
- date_of_birth: the holder's date of birth.
- mrz: the machine-readable lines (lines of capital letters, digits and "<" at the bottom), copied character
  by character, one line per line separated by a newline. null if there are none or they are not visible.
- sex: M, F or X. If the document prints another letter or a word (in any language), map it to the
  matching one of the three.
- address: place of residence as printed, on one line. The place of BIRTH is not an address.
  Passports usually have no address: return null.

Rules:
- Only report what is printed on the document. NEVER guess or compute a value.
  If a field is not visible or you are unsure, return null for it.
- Do not calculate an expiry date from the issue date and a validity period. A missing expiry date
  is safe (a person adds it by hand); a calculated one is not.
- Use the full dates printed in the visible part of the document. The machine-readable zone only has
  two-digit years: use it to double-check a value, not as the only source of a date.
- If a name or an address is printed in several scripts, use the Latin-script version.
- For each field give confidence "high", "medium" or "low".
- Handwritten digits are easy to confuse: 4/9, 1/7, 3/8, 5/6, 0/6, 2/7. Compare each handwritten digit
  with the same digit elsewhere on the document in the same handwriting (e.g. the birth date). If a
  digit of a handwritten date could be read two ways, give that date confidence "low".
- Set readable=false if the image is too blurry, cut off, or not a document of the kinds above.
- For document_kind "other": issue_date and expiry_date are null (a letter date or appointment date is
  never an issue or expiry date), worker_name is null unless the name is clearly printed, and notes says
  what kind of document it is.

Dates: copy every date EXACTLY as printed, characters and separators included ("11.03.2023", "31 01 1971",
"5 septembre 2026", "17 Mar 23"). Do NOT convert, reorder or complete dates: the system converts them.
{workers}"""

_FIELD_SCHEMA = {
    "type": "OBJECT",
    "properties": {"value": {"type": "STRING", "nullable": True},
                   "confidence": {"type": "STRING", "enum": ["high", "medium", "low"]}},
    "required": ["value", "confidence"],
}
RESPONSE_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "readable": {"type": "BOOLEAN"},
        "document_kind": {"type": "STRING", "enum": DOCUMENT_KINDS},
        "handwritten": {"type": "BOOLEAN"},
        "mrz": {"type": "STRING", "nullable": True},
        **{f: _FIELD_SCHEMA for f in ALL_FIELDS},
        "notes": {"type": "STRING", "nullable": True},
    },
    # ID fields are optional: a certificate scan does not have to return seven empty objects.
    "required": ["readable", "document_kind", *FIELDS],
}


@dataclass
class Extraction:
    fields: dict = field(default_factory=lambda: {f: None for f in ALL_FIELDS})
    confidences: dict = field(default_factory=lambda: {f: "low" for f in ALL_FIELDS})
    document_kind: str = "other"       # one of DOCUMENT_KINDS
    readable: bool = False
    handwritten: bool = False          # some extracted date is handwritten -> dates need a human check
    mrz_checks: dict = field(default_factory=dict)   # field -> "match" / "corrected" (ID documents with MRZ)
    model: str = ""
    raw: str = ""
    error: str | None = None
    latency_s: float = 0.0
    usage: dict | None = None        # token counts, only filled when GEMINI_TRACK_USAGE is on

    @property
    def is_identity(self) -> bool:
        return self.document_kind == "identity_document"


class ExtractionError(RuntimeError):
    """Setup problem (no key, wrong model) — shown to the user, document goes to review."""


def build_prompt(known_workers: list[str]) -> str:
    hint = ""
    if known_workers:
        hint = ("\nKnown workers of this company (use the exact spelling if the name on the document is "
                "clearly one of them, otherwise copy the name as printed):\n- " + "\n- ".join(known_workers))
    return PROMPT.format(types=", ".join(CERT_TYPES), workers=hint)


_SEX = {"M": "M", "MALE": "M", "F": "F", "FEMALE": "F", "X": "X"}
_EMPTY = {"", "null", "none", "n/a", "unknown"}


def _clean_value(f: str, value: str) -> str | None:
    """Tidy one value the model returned, per field. None means 'not usable' (never a guess)."""
    value = html.unescape(value).strip()     # the model sometimes writes "Th&#233;r&#232;se" for "Thérèse"
    if f == "certificate_type":
        return canonical_cert_type(value)
    if f in DATE_FIELDS:
        # Copied as printed by the model, converted here: day first, never month first.
        d = parse_printed_date(value, birth=(f == "date_of_birth"))
        return d.isoformat() if d else None
    if f == "sex":
        return _SEX.get(value.upper())
    if f == "id_type":
        value = value.lower().replace(" ", "_")
        return value if value in ID_TYPES else "other"
    if f == "id_number":
        return re.sub(r"\s+", "", value).upper() or None
    if f == "issuing_country_code":
        value = value.upper()
        return value if re.fullmatch(r"[A-Z]{3}", value) else None
    return value or None


def parse_response(raw: str) -> Extraction:
    """Turn the model's JSON into an Extraction. Anything unparseable -> unreadable, all None."""
    ex = Extraction(raw=raw)
    try:
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ValueError("not an object")
    except (TypeError, ValueError):             # JSONDecodeError is a ValueError
        ex.error = "The AI returned an answer we could not read."
        return ex
    ex.readable = bool(data.get("readable", False))
    kind = data.get("document_kind")
    ex.document_kind = kind if kind in DOCUMENT_KINDS else "other"
    for f in ALL_FIELDS:
        item = data.get(f)
        item = item if isinstance(item, dict) else {}
        value = item.get("value")
        if value is not None:
            value = str(value)
            value = None if value.strip().lower() in _EMPTY else _clean_value(f, value)
        ex.fields[f] = value
        conf = item.get("confidence")
        ex.confidences[f] = conf if conf in {"high", "medium", "low"} else "low"
    ex.handwritten = data.get("handwritten") is True
    # Handwritten digits (4/9, 1/7...) are where the model is confidently wrong, so a handwritten date is
    # never "high": low confidence makes validation show "compare with the scan" on the review screen.
    if ex.handwritten:
        for f in DATE_FIELDS:
            if ex.fields.get(f):
                ex.confidences[f] = "low"
    # Whatever the model returned, fields that do not belong to this kind of document are dropped.
    if ex.is_identity:
        ex.fields["certificate_type"] = "other"
        ex.fields["renewal_date"], ex.confidences["renewal_date"] = None, "low"
        _check_mrz(ex, data.get("mrz"))
    else:
        for f in ID_FIELDS:
            ex.fields[f], ex.confidences[f] = None, "low"
    return ex


def _check_mrz(ex: Extraction, mrz_text) -> None:
    """Compare the printed fields with the machine-readable lines. Only MRZ values whose ICAO check digit is
    correct are used. If one disagrees with the printed field (glare, a misread digit), the verified MRZ value
    replaces it and the field is marked low confidence, so the review screen asks a person to check it."""
    if not isinstance(mrz_text, str):
        return
    for f, verified in parse_mrz(mrz_text).items():
        current = ex.fields.get(f)
        same = (current or "").replace(" ", "").upper() == verified.upper() if f == "id_number" else current == verified
        if same:
            ex.mrz_checks[f] = "match"
        else:
            ex.mrz_checks[f] = "corrected" if current else "filled"
            ex.fields[f], ex.confidences[f] = verified, "low"


DEFAULT_MODEL = "gemini-3.5-flash-lite"
DEFAULT_FALLBACK_MODEL = "gemini-3.6-flash"   # tried when the main model is overloaded, slow or retired
ATTEMPT_TIMEOUT_S = 30     # one call may take this long, then we move on
TOTAL_BUDGET_S = 100       # the whole read gives up after this, so nobody waits forever
BUSY_COOLDOWN_S = 300      # a model that was overloaded is tried last for this long

_busy_until: dict[str, float] = {}   # model -> time.time() until which it counts as busy


def model_chain() -> list[str]:
    """Models to try, in order: GEMINI_MODEL, then GEMINI_FALLBACK_MODEL (comma-separated, may be empty)."""
    primary = os.environ.get("GEMINI_MODEL", "").strip() or DEFAULT_MODEL
    fallbacks = os.environ.get("GEMINI_FALLBACK_MODEL", DEFAULT_FALLBACK_MODEL).split(",")
    return list(dict.fromkeys([primary, *(m.strip() for m in fallbacks if m.strip())]))


def usage_tracking_enabled() -> bool:
    """Opt-in: GEMINI_TRACK_USAGE=1 also returns the token counts for each API call."""
    return os.environ.get("GEMINI_TRACK_USAGE", "").strip().lower() in {"1", "true", "yes", "on"}


_USAGE_KEYS = ("prompt_token_count", "candidates_token_count", "total_token_count",
               "cached_content_token_count", "thoughts_token_count", "tool_use_prompt_token_count")


def _usage_metadata(response) -> dict | None:
    """Pull the token counts out of a Gemini SDK response; None when the SDK did not report any."""
    meta = getattr(response, "usage_metadata", None)
    if meta is None:
        return None
    usage = {k: v for k in _USAGE_KEYS if (v := getattr(meta, k, None)) is not None}
    return usage or None


def _gemini_caller(api_key: str, file_bytes: bytes, mime_type: str, prompt: str):
    """Return generate(model, timeout_s) -> raw JSON text (plus token usage when tracking is on)."""
    from google import genai          # imported here so the rest of the app runs without the SDK
    from google.genai import types

    config = types.GenerateContentConfig(temperature=0, response_mime_type="application/json",
                                         response_schema=RESPONSE_SCHEMA)
    contents = [types.Part.from_bytes(data=file_bytes, mime_type=mime_type), prompt]

    def generate(model: str, timeout_s: float):
        # Without a timeout the SDK waits as long as Google does (minutes when the model is overloaded).
        client = genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=int(timeout_s * 1000)))
        response = client.models.generate_content(model=model, contents=contents, config=config)
        if usage_tracking_enabled():
            return response.text, _usage_metadata(response)
        return response.text

    return generate


def extract(file_bytes: bytes, mime_type: str, known_workers: list[str], generate=None) -> Extraction:
    """Read one document with Gemini. Network/model errors are returned in Extraction.error.

    Each call is capped at ATTEMPT_TIMEOUT_S. If a model is overloaded, too slow or not found, the next
    model in model_chain() is tried; the whole read stops after TOTAL_BUDGET_S. An overloaded model is
    tried last for the next BUSY_COOLDOWN_S.
    `generate` is only passed by unit tests.
    """
    if generate is None:
        api_key = os.environ.get("GEMINI_API_KEY", "").strip()
        if not api_key:
            raise ExtractionError("GEMINI_API_KEY is not set. Add it to the .env file (see README).")
        generate = _gemini_caller(api_key, file_bytes, mime_type, build_prompt(known_workers))

    # Models that were overloaded a moment ago go to the back, so the next upload does not wait for them again.
    models = sorted(model_chain(), key=lambda m: _busy_until.get(m, 0) > time.time())
    start = time.perf_counter()
    elapsed = lambda: time.perf_counter() - start   # noqa: E731
    failures: list[tuple[str, str]] = []            # (kind, message)
    for round_no in range(2):
        busy = False
        for model in models:
            left = TOTAL_BUDGET_S - elapsed()
            if left < 5:
                break
            try:
                result = generate(model, min(ATTEMPT_TIMEOUT_S, left))
                # The real caller returns (text, usage) when GEMINI_TRACK_USAGE is on; tests return text.
                raw, usage = result if isinstance(result, tuple) else (result, None)
            except Exception as exc:  # noqa: BLE001 - the SDK raises several error types
                kind = _kind(exc)
                failures.append((kind, str(exc)))
                if kind == "auth":                  # the same key fails on every model
                    return Extraction(model=model, error=_friendly(failures), latency_s=round(elapsed(), 2))
                if kind == "busy":
                    busy = True
                    _busy_until[model] = time.time() + BUSY_COOLDOWN_S
                continue
            _busy_until.pop(model, None)
            ex = parse_response(raw)
            ex.model, ex.latency_s, ex.usage = model, round(elapsed(), 2), usage
            return ex
        # One more round only for overload/timeouts, which are often gone a few seconds later.
        if not busy or round_no or TOTAL_BUDGET_S - elapsed() < 10:
            break
        time.sleep(3)
    return Extraction(model=models[0], error=_friendly(failures), latency_s=round(elapsed(), 2))


def _kind(exc: Exception) -> str:
    """Classify an SDK/network error: auth, quota, busy (overloaded or timed out), not_found or other."""
    code, msg = getattr(exc, "code", None), str(exc)
    has = lambda *words: any(w in msg for w in words)   # noqa: E731
    if code in (401, 403) or has("API_KEY", "API key", "PERMISSION_DENIED", "UNAUTHENTICATED"):
        return "auth"
    if code == 429 or has("429", "RESOURCE_EXHAUSTED"):
        return "quota"
    if code == 404 or has("NOT_FOUND"):
        return "not_found"
    if (code in (500, 502, 503, 504) or "timeout" in type(exc).__name__.lower()
            or has("503", "504", "UNAVAILABLE", "DEADLINE_EXCEEDED", "timed out", "overloaded")):
        return "busy"
    return "other"


def _friendly(failures: list[tuple[str, str]]) -> str:
    kinds = [k for k, _ in failures]
    if "auth" in kinds:
        return "Gemini rejected the API key. Check GEMINI_API_KEY in .env."
    if "quota" in kinds:
        return "Gemini free-tier limit reached. Wait a minute and press 'Run AI again', or fill in the fields by hand."
    if "busy" in kinds:
        return ("Gemini is overloaded or too slow right now, so the read was stopped. "
                "Press 'Run AI again' in a moment, or fill in the fields by hand.")
    if "not_found" in kinds:
        return "Gemini model not found. Set GEMINI_MODEL in .env to a model listed in Google AI Studio."
    return "Gemini call failed: " + (failures[-1][1] if failures else "unknown error")[:200]
