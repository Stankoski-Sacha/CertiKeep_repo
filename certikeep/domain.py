"""Domain rules: certificate types, date/name normalisation, validation and status.

Kept free of Flask and Gemini so it can be unit-tested on its own.
"""
from __future__ import annotations

import calendar
import re
import unicodedata
from datetime import date, timedelta

CERT_TYPES: dict[str, str] = {
    "medical_fitness": "Medical fitness for work",
    "first_aid": "First aid",
    "working_at_height": "Working at height",
    "forklift": "Forklift",
    "electrical": "Electrical clearance",
    "scaffolding": "Scaffolding",
    "crane": "Crane operation",
    "asbestos": "Asbestos",
    "safety_training": "Safety training (VCA/SCC)",
    "other": "Other",
}

# Keywords (lower-case, no accents) to map free text from the model onto a type.
_TYPE_KEYWORDS = {
    "medical_fitness": ["medical", "fitness", "aptitude", "apte", "sante au travail", "arbeitsmedizin",
                        "tauglichkeit", "fit for work"],
    "first_aid": ["first aid", "premiers secours", "secourisme", "erste hilfe"],
    "working_at_height": ["height", "hauteur", "hohe"],
    "forklift": ["forklift", "chariot", "caces", "gabelstapler"],
    "electrical": ["electri", "elektro"],
    "scaffolding": ["scaffold", "echafaudage", "gerust"],
    "crane": ["crane", "grue", "kran"],
    "asbestos": ["asbestos", "amiante", "asbest"],
    "safety_training": ["vca", "scc", "safety"],
}

STATUS_LABELS = {
    "valid": "Valid",
    "expiring_60": "Expires ≤ 60 days",
    "expiring_30": "Expires ≤ 30 days",
    "expired": "Expired",
    "missing": "Missing",
    "needs_review": "Needs review",
}

MAX_VALIDITY_YEARS = 10

# Certificates that print NO expiry date but must be renewed by a rule. When nothing is printed, the app
# suggests expiry = (latest of training date and last refresher date) + months; a person confirms it.
# The AI never computes dates; this is a visible business rule, shown as such on the review screen.
#  forklift: German forklift cards (e.g. BG ETEM S271) have no expiry field, but drivers must be
#  instructed at least once a year (DGUV Vorschrift 1 §4; DGUV Grundsatz 308-001 for forklift drivers).
RENEWAL_RULES: dict[str, tuple[int, str]] = {
    "forklift": (12, "forklift drivers must be re-instructed every year (DGUV Vorschrift 1 §4, DGUV Grundsatz 308-001)"),
}
RULE_CONFIDENCE = "rule"   # confidence value stored for an expiry date that comes from RENEWAL_RULES
OLDEST_PLAUSIBLE_ISSUE = date(1980, 1, 1)


# --------------------------------------------------------------------------- normalisation
def strip_accents(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))


def name_key(name: str | None) -> str:
    """Order- and accent-insensitive key: 'NÉRÉ Mattéo' == 'Mattéo Néré', 'SPIESS' == 'Spieß'."""
    tokens = re.findall(r"[a-z]+", strip_accents(name or "").casefold())
    return " ".join(sorted(tokens))


def canonical_cert_type(text: str | None) -> str | None:
    if not text:
        return None
    t = strip_accents(text).lower().strip()
    if t in CERT_TYPES:
        return t
    for key, words in _TYPE_KEYWORDS.items():
        if any(w in t for w in words):
            return key
    return "other"


_ISO = re.compile(r"^\s*(\d{4})-(\d{1,2})-(\d{1,2})\s*$")
_DMY = re.compile(r"^\s*(\d{1,2})[./-](\d{1,2})[./-](\d{4})\s*$")


def parse_date(value: str | None) -> date | None:
    """Accept ISO (2027-03-14) or European day-first (14/03/2027). Anything else -> None."""
    if not value:
        return None
    m = _ISO.match(value) or _DMY.match(value)
    if not m:
        return None
    a, b, c = (int(x) for x in m.groups())
    y, mth, d = (a, b, c) if m.re is _ISO else (c, b, a)
    try:
        return date(y, mth, d)
    except ValueError:
        return None


def add_months(d: date, months: int) -> date:
    """Same day `months` later; the 31st becomes the last day of a shorter month."""
    y, m = divmod(d.month - 1 + months, 12)
    year, month = d.year + y, m + 1
    return date(year, month, min(d.day, calendar.monthrange(year, month)[1]))


def suggested_expiry(cert_type: str | None, issue_date: str | None,
                     renewal_date: str | None = None) -> date | None:
    """Expiry date from RENEWAL_RULES for a certificate that prints none, or None if no rule applies."""
    rule = RENEWAL_RULES.get(cert_type or "")
    dates = [d for d in (parse_date(issue_date), parse_date(renewal_date)) if d]
    if not rule or not dates:
        return None
    return add_months(max(dates), rule[0])


# --------------------------------------------------------------------------- dates as printed
# The model copies dates as printed; this code converts them, always DAY first, so a 11.03.2023 can never
# become 3 November (the model itself swapped day and month on an Estonian ID card).
_MONTHS = {
    # English
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3, "apr": 4, "april": 4, "may": 5,
    "jun": 6, "june": 6, "jul": 7, "july": 7, "aug": 8, "august": 8, "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12,
    # French (accents removed)
    "janv": 1, "janvier": 1, "fevr": 2, "fevrier": 2, "mars": 3, "avr": 4, "avril": 4, "mai": 5, "juin": 6,
    "juil": 7, "juillet": 7, "aout": 8, "septembre": 9, "octobre": 10, "novembre": 11, "decembre": 12,
    # German (umlauts removed)
    "januar": 1, "februar": 2, "marz": 3, "maerz": 3, "juni": 6, "juli": 7, "okt": 10, "oktober": 10,
    "dez": 12, "dezember": 12,
}
_PRINTED_NUMERIC = re.compile(r"(\d{1,2})\s*[./\- ]\s*(\d{1,2})\s*[./\- ]\s*(\d{4}|\d{2})\.?")
# Day, month name and year may be separated by spaces, dots, slashes or dashes ("28/JAN/2023", "5-Sep-26").
_PRINTED_WORDS = re.compile(r"(\d{1,2})(?:er|st|nd|rd|th)?[\s./\-]*([a-z]{3,9})\.?(?:\s*/\s*[a-z]{3,9}\.?)?[\s./\-]*(\d{4}|\d{2})")


def _year(yy: str, birth: bool, today: date) -> int:
    if len(yy) == 4:
        return int(yy)
    y = int(yy)
    if birth:                                   # a birth date is in the past
        return 2000 + y if 2000 + y <= today.year else 1900 + y
    return 2000 + y                             # issue / expiry dates on current documents


def parse_printed_date(value: str | None, birth: bool = False, today: date | None = None) -> date | None:
    """Convert a date copied as printed ('11.03.2023', '31 01 1971', '5 septembre 2026', '17 Mar 23') to a
    date, day first. ISO dates (2023-03-11) are accepted too. Anything else -> None (never a guess)."""
    if not value:
        return None
    today = today or date.today()
    text = strip_accents(value).lower().strip()
    iso = _ISO.match(text)
    if iso:
        return parse_date(text)
    m = _PRINTED_NUMERIC.fullmatch(text)
    if m:
        d, mth, y = int(m[1]), int(m[2]), _year(m[3], birth, today)
    else:
        m = _PRINTED_WORDS.fullmatch(text)
        if not m or m[2] not in _MONTHS:
            return None
        d, mth, y = int(m[1]), _MONTHS[m[2]], _year(m[3], birth, today)
    try:
        return date(y, mth, d)
    except ValueError:
        return None


# --------------------------------------------------------------------------- machine-readable zone (MRZ)
_MRZ_WEIGHTS = (7, 3, 1)


def mrz_check_digit(data: str) -> str:
    """ICAO 9303 check digit: digits as is, A-Z = 10-35, '<' = 0, weights 7-3-1."""
    total = 0
    for i, c in enumerate(data):
        v = int(c) if c.isdigit() else (ord(c) - 55 if c.isalpha() else 0)
        total += v * _MRZ_WEIGHTS[i % 3]
    return str(total % 10)


def _mrz_date(yymmdd: str, birth: bool, today: date) -> date | None:
    try:
        return date(_year(yymmdd[:2], birth, today), int(yymmdd[2:4]), int(yymmdd[4:6]))
    except ValueError:
        return None


def parse_mrz(text: str | None, today: date | None = None) -> dict:
    """Read the machine-readable lines of a passport (2x44), visa/ID (2x36) or ID card (3x30).
    Returns only the values whose ICAO check digit is correct: id_number, date_of_birth, expiry_date, sex.
    A value that fails its check digit is left out (the lines were misread, so they prove nothing)."""
    today = today or date.today()
    lines = [re.sub(r"\s+", "", ln).upper().replace("«", "<") for ln in (text or "").splitlines()]
    lines = [ln for ln in lines if len(ln) >= 28 and set(ln) <= set("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789<")]
    out: dict = {}

    def take(field, value, check, conv):
        if value and check and mrz_check_digit(value) == check:
            converted = conv(value)
            if converted:
                out[field] = converted

    if len(lines) >= 3 and all(len(ln) == 30 for ln in lines[:3]):          # TD1: ID cards
        l1, l2 = lines[0], lines[1]
        number, number_cd = l1[5:14], l1[14]
        if number_cd == "<":                                                 # long number continues
            extra = l1[15:30].split("<")[0]
            number, number_cd = number + extra[:-1], extra[-1:] if extra else ""
        birth, birth_cd, sex, exp, exp_cd = l2[0:6], l2[6], l2[7], l2[8:14], l2[14]
    elif lines and len(lines[-1]) in (44, 36):                               # TD3 / TD2: passports
        # Only the last (data) line is used and must have the exact length; the name line above it is often
        # copied with a wrong number of "<" fillers, which does not matter since it carries no check digit.
        l2 = lines[-1]
        number, number_cd = l2[0:9], l2[9]
        birth, birth_cd, sex, exp, exp_cd = l2[13:19], l2[19], l2[20], l2[21:27], l2[27]
    else:
        return out
    take("id_number", number, number_cd, lambda v: v.replace("<", "") or None)
    take("date_of_birth", birth, birth_cd, lambda v: (d := _mrz_date(v, True, today)) and d.isoformat())
    take("expiry_date", exp, exp_cd, lambda v: (d := _mrz_date(v, False, today)) and d.isoformat())
    if sex in ("M", "F"):
        out["sex"] = sex
    return out


# --------------------------------------------------------------------------- validation
def validate(fields: dict, known_workers: list[str], today: date | None = None,
             confidences: dict | None = None, readable: bool = True) -> list[dict]:
    """Return a list of {"level": "error"|"warning", "msg": ...}.

    errors   block confirmation (the person must correct the value first)
    warnings must be looked at, but a person may confirm anyway
    """
    today = today or date.today()
    out: list[dict] = []
    err = lambda m: out.append({"level": "error", "msg": m})      # noqa: E731
    warn = lambda m: out.append({"level": "warning", "msg": m})   # noqa: E731

    if not readable:
        warn("The AI could not read this document. Enter the values by hand from the scan.")

    issue, expiry = parse_date(fields.get("issue_date")), parse_date(fields.get("expiry_date"))
    if fields.get("issue_date") and issue is None:
        err("Issue date is not a valid date.")
    if fields.get("expiry_date") and expiry is None:
        err("Expiry date is not a valid date.")
    if expiry is None and not fields.get("expiry_date"):
        err("No expiry date. Enter it from the document; if none is printed, the certificate cannot be marked valid.")
    if issue and expiry and expiry <= issue:
        err("Expiry date must be after the issue date.")
    if issue and issue > today:
        err("Issue date is in the future.")
    if issue and issue < OLDEST_PLAUSIBLE_ISSUE:
        err("Issue date is implausibly old.")
    if issue and expiry and expiry > issue + timedelta(days=365 * MAX_VALIDITY_YEARS + 3):
        warn(f"Validity is longer than {MAX_VALIDITY_YEARS} years. Check the dates.")
    if expiry and expiry > today + timedelta(days=365 * MAX_VALIDITY_YEARS + 3):
        err("Expiry date is implausibly far in the future.")

    name = fields.get("worker_name")
    if not name:
        err("No worker selected.")
    elif known_workers and name_key(name) not in {name_key(w) for w in known_workers}:
        err(f"'{name}' is not in the worker list. Pick the right worker or add them first.")

    ctype = fields.get("certificate_type")
    if not ctype:
        err("No certificate type.")
    elif ctype == "other":
        warn("Certificate type 'Other' does not count towards any requirement.")

    if (confidences or {}).get("expiry_date") == RULE_CONFIDENCE and fields.get("expiry_date"):
        rule = RENEWAL_RULES.get(ctype or "")
        why = f": {rule[1]}" if rule else ""
        warn(f"No expiry date is printed on this document. The expiry date was calculated{why}. "
             "Check it against your company's rules.")
    low = [k.replace("_", " ") for k, c in (confidences or {}).items() if c == "low" and fields.get(k)]
    if low:
        warn("The AI was not sure about: " + ", ".join(low) + ". Compare with the scan.")
    return out


def has_errors(issues: list[dict]) -> bool:
    return any(i["level"] == "error" for i in issues)


def status(confirmed: bool, expiry_date: str | None, today: date | None = None) -> str:
    """A certificate is only green after a person confirmed it."""
    today = today or date.today()
    expiry = parse_date(expiry_date)
    if not confirmed or expiry is None:
        return "needs_review"
    days = (expiry - today).days
    if days < 0:
        return "expired"
    if days <= 30:
        return "expiring_30"
    if days <= 60:
        return "expiring_60"
    return "valid"
