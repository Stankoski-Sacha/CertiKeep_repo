#!/usr/bin/env python3
"""Generate synthetic certificates with known answers for the extraction experiment.

Fills our own certificate templates (6 types x EN/FR/DE, two layouts) and, if the blank
BG ETEM S271 form is present, that form too, with random names (Faker) and random dates.
Every file gets a row in ground_truth.csv, so evaluate.py can score it.

    python experiments/synthetic/generate.py                 # 120 documents, seed 2026
    python experiments/synthetic/generate.py --count 200 --seed 7

Re-running with the same seed gives the same files. A new run first removes the files and
ground-truth rows of the previous run (everything named synth_*).

Tricky cases are mixed in on purpose and listed in each row's `notes`:
day <= 12 dates (04.03 vs 03.04), several date formats, a birth date and a signing date as
distractors, the job title as a distractor on medical certificates, no printed expiry date,
handwriting-style values, and names in "SURNAME, Given" order.
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

from faker import Faker
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
EXPERIMENTS = HERE.parent
SCANS = EXPERIMENTS / "scans"
GROUND_TRUTH = EXPERIMENTS / "ground_truth.csv"
WORKERS = EXPERIMENTS / "workers.csv"
LAST_RUN = HERE / "last_run.json"
BGETEM_BLANK = HERE / "bgetem_s271_blank.pdf"

PREFIX = "synth_"
GT_COLUMNS = ["file", "worker_name", "certificate_type", "issue_date", "expiry_date", "readable", "source", "notes"]
PAGE = (1240, 1754)          # A4 at 150 dpi
TODAY = date(2026, 12, 1)    # fixed, so a seed always gives the same dates

LOCALES = {"en": "en_GB", "fr": "fr_FR", "de": "de_DE"}

TYPES = {   # title per language, validity periods in years
    "first_aid": ({"en": "First Aid Certificate",
                   "fr": "Attestation de formation aux premiers secours",
                   "de": "Bescheinigung Erste-Hilfe-Ausbildung"}, [2]),
    "working_at_height": ({"en": "Working at Height - Training Certificate",
                           "fr": "Attestation de formation - Travail en hauteur",
                           "de": "Schulungsnachweis Arbeiten in der Höhe"}, [1, 3]),
    "scaffolding": ({"en": "Scaffold Erection - Training Certificate",
                     "fr": "Attestation de formation - Montage d'échafaudages",
                     "de": "Befähigungsnachweis Gerüstbau"}, [3]),
    "crane": ({"en": "Crane Operator Certificate",
               "fr": "Certificat de conducteur de grue",
               "de": "Befähigungsnachweis Kranführer"}, [5]),
    "electrical": ({"en": "Electrical Safety Clearance",
                    "fr": "Titre d'habilitation électrique",
                    "de": "Nachweis Elektrotechnische Unterweisung"}, [1, 3]),
    "medical_fitness": ({"en": "Medical Fitness for Work Certificate",
                         "fr": "Fiche d'aptitude médicale",
                         "de": "Arbeitsmedizinische Bescheinigung"}, [1, 2, 3]),
}

JOBS = {"en": ["Crane operator", "Scaffolder", "Site electrician", "Mason", "Forklift driver"],
        "fr": ["Grutier", "Échafaudeur", "Électricien de chantier", "Maçon", "Cariste"],
        "de": ["Kranführer", "Gerüstbauer", "Baustellenelektriker", "Maurer", "Staplerfahrer"]}

L = {   # labels and sentences per language
    "en": {"name": "Name", "birth": "Date of birth", "employer": "Employer", "job": "Job",
           "issue": "Date of training", "issue_med": "Date of examination", "expiry": "Valid until",
           "expiry_med": "Next examination due", "result": "RESULT",
           "passed": "The participant successfully completed the training and the final test.",
           "fit": "No health concerns for the job named above.",
           "no_expiry": "Validity: {years} years from the date of training.",
           "no_expiry_med": "Next examination: on invitation by the occupational health service.",
           "prose": "This is to certify that {name}, born on {birth}, successfully completed the training "
                    "\"{title}\" on {issue}.",
           "prose_med": "{name}, born on {birth}, was examined on {issue} and found fit for the job "
                        "of {job}.",
           "prose_expiry": "This certificate is valid until {expiry}.",
           "prose_expiry_med": "The next examination is due on {expiry}.",
           "place": "{city}, {date}", "signature": "Signature and stamp",
           "issuer": "Example Safety Training Centre", "issuer_med": "Example Occupational Health Centre",
           "footer": "SPECIMEN - synthetic test document generated for the CertiKeep project, no legal validity",
           "months": ["January", "February", "March", "April", "May", "June", "July", "August",
                      "September", "October", "November", "December"], "long": "{d} {m} {y}"},
    "fr": {"name": "Nom et prénom", "birth": "Date de naissance", "employer": "Employeur", "job": "Poste",
           "issue": "Date de la formation", "issue_med": "Date de l'examen", "expiry": "Valable jusqu'au",
           "expiry_med": "Prochain examen", "result": "RÉSULTAT",
           "passed": "Le stagiaire a suivi la formation avec succès et réussi l'évaluation finale.",
           "fit": "Apte au poste de travail mentionné ci-dessus.",
           "no_expiry": "Durée de validité : {years} ans à compter de la date de formation.",
           "no_expiry_med": "Prochain examen : sur convocation du service de santé au travail.",
           "prose": "Nous certifions que {name}, né(e) le {birth}, a suivi avec succès la formation "
                    "« {title} » le {issue}.",
           "prose_med": "{name}, né(e) le {birth}, a été examiné(e) le {issue} et déclaré(e) apte au poste "
                        "de {job}.",
           "prose_expiry": "La présente attestation est valable jusqu'au {expiry}.",
           "prose_expiry_med": "Le prochain examen est prévu le {expiry}.",
           "place": "Fait à {city}, le {date}", "signature": "Signature et cachet",
           "issuer": "Centre de Formation Sécurité Exemple", "issuer_med": "Service de Santé au Travail Exemple",
           "footer": "SPÉCIMEN - document de test synthétique créé pour le projet CertiKeep, sans valeur légale",
           "months": ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
                      "septembre", "octobre", "novembre", "décembre"], "long": "{d} {m} {y}"},
    "de": {"name": "Name, Vorname", "birth": "Geburtsdatum", "employer": "Arbeitgeber", "job": "Tätigkeit",
           "issue": "Datum der Schulung", "issue_med": "Datum der Untersuchung", "expiry": "Gültig bis",
           "expiry_med": "Nächste Untersuchung", "result": "ERGEBNIS",
           "passed": "Die Schulung und die Abschlussprüfung wurden erfolgreich abgeschlossen.",
           "fit": "Keine gesundheitlichen Bedenken für die genannte Tätigkeit.",
           "no_expiry": "Gültigkeit: {years} Jahre ab dem Schulungsdatum.",
           "no_expiry_med": "Nächste Untersuchung: nach Aufforderung durch den Betriebsarzt.",
           "prose": "Hiermit wird bescheinigt, dass {name}, geboren am {birth}, am {issue} die Schulung "
                    "„{title}“ erfolgreich abgeschlossen hat.",
           "prose_med": "{name}, geboren am {birth}, wurde am {issue} untersucht. Für die Tätigkeit als "
                        "{job} bestehen keine gesundheitlichen Bedenken.",
           "prose_expiry": "Diese Bescheinigung ist gültig bis {expiry}.",
           "prose_expiry_med": "Die nächste Untersuchung ist fällig am {expiry}.",
           "place": "{city}, den {date}", "signature": "Unterschrift und Stempel",
           "issuer": "Beispiel Sicherheitsschulungszentrum", "issuer_med": "Arbeitsmedizinisches Beispielzentrum",
           "footer": "MUSTER - synthetisches Testdokument für das Projekt CertiKeep, ohne rechtliche Gültigkeit",
           "months": ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August",
                      "September", "Oktober", "November", "Dezember"], "long": "{d}. {m} {y}"},
}

# Fonts: first one found is used. Pass --font / --hand-font to use others.
REGULAR_FONTS = ["/System/Library/Fonts/Helvetica.ttc", "/System/Library/Fonts/Supplemental/Arial.ttf",
                 "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "C:/Windows/Fonts/arial.ttf"]
BOLD_FONTS = ["/System/Library/Fonts/Supplemental/Arial Bold.ttf",
              "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "C:/Windows/Fonts/arialbd.ttf"]
HAND_FONTS = ["/System/Library/Fonts/Supplemental/Bradley Hand Bold.ttf",
              "/System/Library/Fonts/Supplemental/Chalkboard.ttc", "C:/Windows/Fonts/segoepr.ttf",
              "/usr/share/fonts/truetype/comic-neue/ComicNeue-Regular.ttf"]

# BG ETEM S271 (07/23) field positions as fractions of the page (x, text baseline y), measured
# on the form. Only the left part ("Ausbildung") is filled; the right part stays empty except
# for later instruction dates ("Fortbildung/Unterweisung am:"), which are distractors.
BGETEM_FIELDS = {
    "holder_name": (0.034, 0.686), "birth": (0.034, 0.797), "holder_signature": (0.051, 0.925),
    "frau_herr": (0.303, 0.140), "hersteller": (0.316, 0.353), "typ": (0.423, 0.353),
    "ort": (0.295, 0.592), "dauer": (0.363, 0.688), "datum": (0.282, 0.918), "ausbilder": (0.389, 0.918),
}
BGETEM_INSTRUCTION_DATES = [(0.782, 0.239), (0.782, 0.473), (0.782, 0.708), (0.782, 0.940)]
FORKLIFT_MAKERS = [("Linde", ["H25", "E20", "T16"]), ("Jungheinrich", ["EFG 216", "ETV 214"]),
                   ("Still", ["RX 20", "FM-X 14"]), ("Toyota", ["8FBE15", "Traigo 48"])]


# --------------------------------------------------------------------------- fonts
def find_font(candidates: list[str], override: str | None) -> str | None:
    for path in ([override] if override else []) + candidates:
        if path and Path(path).exists():
            return path
    return None


class Fonts:
    def __init__(self, regular: str | None, bold: str | None, hand: str | None):
        self.regular = find_font(REGULAR_FONTS, regular)
        if not self.regular:
            raise SystemExit("No TrueType font found. Pass one with --font /path/to/font.ttf")
        self.bold = find_font(BOLD_FONTS, bold) or self.regular
        self.hand = find_font(HAND_FONTS, hand)
        self._cache: dict = {}

    def get(self, kind: str, size: int) -> ImageFont.FreeTypeFont:
        path = {"regular": self.regular, "bold": self.bold, "hand": self.hand or self.regular}[kind]
        if (path, size) not in self._cache:
            self._cache[(path, size)] = ImageFont.truetype(path, size)
        return self._cache[(path, size)]


# --------------------------------------------------------------------------- dates
def add_years(d: date, years: int) -> date:
    try:
        return d.replace(year=d.year + years)
    except ValueError:            # 29 February
        return d.replace(year=d.year + years, day=28)


def random_date(rng: random.Random, start: date, end: date, ambiguous: bool) -> date:
    """A date between start and end; ambiguous=True picks one whose day is <= 12 (03.04 vs 04.03)."""
    for _ in range(200):
        d = start + timedelta(days=rng.randrange((end - start).days + 1))
        if not ambiguous or (d.day <= 12 and d.day != d.month):
            return d
    return d


def fmt_date(d: date, style: str, lang: str) -> str:
    if style == "dot":
        return d.strftime("%d.%m.%Y")
    if style == "slash":
        return d.strftime("%d/%m/%Y")
    if style == "dash":
        return d.strftime("%d-%m-%Y")
    return L[lang]["long"].format(d=d.day, m=L[lang]["months"][d.month - 1], y=d.year)


# --------------------------------------------------------------------------- one document
@dataclass
class Doc:
    file: str
    template: str            # "table" | "prose" | "bgetem"
    lang: str
    ctype: str
    name: str                # canonical "Given Surname", as in workers.csv
    printed_name: str
    birth: date
    issue: date
    expiry: date | None      # None: no expiry printed
    hand: bool
    notes: list[str] = field(default_factory=list)

    def gt_row(self, seed: int) -> dict:
        return {"file": self.file, "worker_name": self.name, "certificate_type": self.ctype,
                "issue_date": self.issue.isoformat(), "expiry_date": self.expiry.isoformat() if self.expiry else "",
                "readable": "yes",
                "source": f"synthetic (experiments/synthetic/generate.py, seed {seed}, template {self.template}, {self.lang})",
                "notes": "; ".join(self.notes)}


def printed_name(rng: random.Random, given: str, surname: str, notes: list[str]) -> str:
    style = rng.choice(["given_surname", "SURNAME_given", "SURNAME, Given", "Given SURNAME"])
    if style != "given_surname":
        notes.append(f"name printed as '{style}'")
    return {"given_surname": f"{given} {surname}", "SURNAME_given": f"{surname.upper()} {given}",
            "SURNAME, Given": f"{surname.upper()}, {given}", "Given SURNAME": f"{given} {surname.upper()}"}[style]


def wrap(draw: ImageDraw.ImageDraw, text: str, font, width: int) -> list[str]:
    lines, line = [], ""
    for word in text.split():
        trial = f"{line} {word}".strip()
        if draw.textlength(trial, font=font) <= width:
            line = trial
        else:
            lines.append(line)
            line = word
    return lines + [line]


def render_own(doc: Doc, rng: random.Random, fonts: Fonts, extra: dict) -> Image.Image:
    lang, t = doc.lang, L[doc.lang]
    med = doc.ctype == "medical_fitness"
    title = TYPES[doc.ctype][0][lang]
    style = extra["date_style"]
    issue_s, birth_s = fmt_date(doc.issue, style, lang), fmt_date(doc.birth, style, lang)
    expiry_s = fmt_date(doc.expiry, style, lang) if doc.expiry else None

    img = Image.new("RGB", PAGE, "white")
    d = ImageDraw.Draw(img)
    ink, grey, blue = (25, 25, 25), (110, 110, 110), (25, 45, 120)
    x0, x1 = 140, PAGE[0] - 140

    d.text((x0, 130), t["issuer_med"] if med else t["issuer"], font=fonts.get("bold", 40), fill=ink)
    d.text((x0, 190), f"{extra['street']}, {extra['city']}", font=fonts.get("regular", 22), fill=grey)
    d.line([(x0, 250), (x1, 250)], fill=ink, width=3)
    y = 310
    for line in wrap(d, title.upper(), fonts.get("bold", 36), x1 - x0):
        d.text(((PAGE[0] - d.textlength(line, font=fonts.get("bold", 36))) / 2, y), line,
               font=fonts.get("bold", 36), fill=ink)
        y += 50
    y += 60

    if doc.template == "table":
        rows = [(t["name"], doc.printed_name)]
        if extra["birth_shown"]:
            rows.append((t["birth"], birth_s))
        rows.append((t["employer"], extra["employer"]))
        if med:
            rows.append((t["job"], extra["job"]))
        rows.append((t["issue_med"] if med else t["issue"], issue_s))
        if expiry_s:
            rows.append((t["expiry_med"] if med else t["expiry"], expiry_s))
        for label, value in rows:
            d.text((x0, y), f"{label}:", font=fonts.get("regular", 26), fill=grey)
            if doc.hand:
                d.text((x0 + 430, y - 12), value, font=fonts.get("hand", 36), fill=blue)
            else:
                d.text((x0 + 430, y), value, font=fonts.get("bold", 26), fill=ink)
            d.line([(x0 + 430, y + 38), (x1, y + 38)], fill=(200, 200, 200), width=2)
            y += 75
        y += 30
        d.text((x0, y), t["result"], font=fonts.get("bold", 24), fill=ink)
        y += 45
        box_top = y
        text = t["fit"] if med else t["passed"]
        if not expiry_s:
            text += " " + (t["no_expiry_med"] if med else t["no_expiry"].format(years=extra["years"]))
        y += 25
        for line in wrap(d, text, fonts.get("regular", 26), x1 - x0 - 50):
            d.text((x0 + 25, y), line, font=fonts.get("regular", 26), fill=ink)
            y += 40
        d.rounded_rectangle([(x0, box_top), (x1, y + 20)], radius=12, outline=(200, 200, 200), width=2)
        y += 80
    else:
        sentence = (t["prose_med"] if med else t["prose"]).format(
            name=doc.printed_name, birth=birth_s, title=title, issue=issue_s, job=extra["job"])
        if expiry_s:
            sentence += " " + (t["prose_expiry_med"] if med else t["prose_expiry"]).format(expiry=expiry_s)
        else:
            sentence += " " + (t["no_expiry_med"] if med else t["no_expiry"].format(years=extra["years"]))
        for line in wrap(d, sentence, fonts.get("regular", 30), x1 - x0):
            d.text((x0, y), line, font=fonts.get("regular", 30), fill=ink)
            y += 50
        y += 80

    signed = fmt_date(extra["signed"], style, lang)
    d.text((x0, y), t["place"].format(city=extra["city"], date=signed), font=fonts.get("regular", 26), fill=ink)
    d.line([(x1 - 420, y + 140), (x1, y + 140)], fill=ink, width=2)
    d.text((x1 - 420, y + 150), extra["signer"], font=fonts.get("hand", 30), fill=blue)
    d.text((x1 - 420, y + 195), t["signature"], font=fonts.get("regular", 20), fill=grey)
    d.text((x0, PAGE[1] - 110), t["footer"], font=fonts.get("regular", 18), fill=grey)
    return img


def render_bgetem(doc: Doc, rng: random.Random, fonts: Fonts, blank: Image.Image, extra: dict) -> Image.Image:
    img = blank.copy()
    d = ImageDraw.Draw(img)
    w, h = img.size
    size = int(h * 0.042)
    hand, blue = fonts.get("hand", size), (25, 40, 110)

    def put(pos, text):
        x, y = pos
        d.text((x * w + rng.randint(-4, 4), y * h - size + rng.randint(-3, 2)), text, font=hand, fill=blue)

    maker, models = extra["maker"]
    values = {"holder_name": doc.printed_name, "birth": doc.birth.strftime("%d.%m.%Y"),
              "holder_signature": doc.name.split()[-1], "frau_herr": doc.printed_name,
              "hersteller": maker, "typ": rng.choice(models), "ort": extra["city"],
              "dauer": (lambda n: f"{n} Tag" if n == 1 else f"{n} Tage")(rng.choice([1, 2, 3, 5])), "datum": doc.issue.strftime("%d.%m.%Y"),
              "ausbilder": extra["signer"].split()[-1]}
    for key, text in values.items():
        put(BGETEM_FIELDS[key], text)
    for pos, when in zip(BGETEM_INSTRUCTION_DATES, extra["instructions"]):
        put(pos, when.strftime("%d.%m.%Y"))
    return img


def load_bgetem_blank(path: Path, page: int) -> Image.Image | None:
    if not path.exists():
        return None
    if not shutil.which("pdftoppm"):
        raise SystemExit("pdftoppm (poppler) is needed to read the BG ETEM form; install poppler or drop the form")
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "blank"
        subprocess.run(["pdftoppm", "-r", "200", "-png", "-singlefile", "-f", str(page), "-l", str(page),
                        str(path), str(out)],
                       check=True)
        return Image.open(out.with_suffix(".png")).convert("RGB")


# --------------------------------------------------------------------------- ground truth / workers
def read_gt(path: Path = GROUND_TRUTH) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def drop_gt_rows(drop, path: Path = GROUND_TRUTH) -> None:
    """Remove the rows whose file name matches drop(file). Other lines are kept byte for byte."""
    lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
    path.write_text("".join(lines[:1] + [ln for ln in lines[1:] if not drop(ln.split(",", 1)[0])]),
                    encoding="utf-8")


def append_gt_rows(rows: list[dict], path: Path = GROUND_TRUTH) -> None:
    text = path.read_text(encoding="utf-8")
    with path.open("a", newline="", encoding="utf-8") as f:
        if text and not text.endswith("\n"):
            f.write("\n")
        csv.DictWriter(f, fieldnames=GT_COLUMNS, extrasaction="ignore", lineterminator="\n").writerows(rows)


def update_workers(pool: list[str], previous: list[str]) -> None:
    with WORKERS.open(newline="", encoding="utf-8") as f:
        names = [r["worker_name"] for r in csv.DictReader(f) if r.get("worker_name")]
    kept = [n for n in names if n not in previous]
    names = kept + [n for n in pool if n not in kept]
    with WORKERS.open("w", newline="", encoding="utf-8") as f:
        f.write("worker_name\n" + "".join(f"{n}\n" for n in names))


def clean_previous_run() -> list[str]:
    """Remove synth_* scans and ground-truth rows; return the worker names the last run added."""
    for p in SCANS.glob(f"{PREFIX}*"):
        p.unlink()
    drop_gt_rows(lambda file: file.startswith(PREFIX))
    if LAST_RUN.exists():
        return json.loads(LAST_RUN.read_text(encoding="utf-8")).get("worker_pool", [])
    return []


# --------------------------------------------------------------------------- main
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--count", type=int, default=120, help="number of documents (default 120)")
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--pool", type=int, default=20, help="size of the fake company's worker list (default 20)")
    ap.add_argument("--bgetem-share", type=float, default=0.2,
                    help="share of documents on the BG ETEM form, if the blank form is present (default 0.2)")
    ap.add_argument("--hand-share", type=float, default=0.4,
                    help="share of table-layout documents with handwriting-style values (default 0.4)")
    ap.add_argument("--bgetem-form", default=str(BGETEM_BLANK), help="blank BG ETEM S271 PDF")
    ap.add_argument("--bgetem-page", type=int, default=2,
                    help="page of that PDF with the 'Ausbildung' side (default 2; page 1 is the cover)")
    ap.add_argument("--font", help="regular TrueType font")
    ap.add_argument("--bold-font", help="bold TrueType font")
    ap.add_argument("--hand-font", help="handwriting-style TrueType font")
    args = ap.parse_args()

    rng = random.Random(args.seed)
    Faker.seed(args.seed)
    fakers = {lang: Faker(loc) for lang, loc in LOCALES.items()}
    fonts = Fonts(args.font, args.bold_font, args.hand_font)
    if not fonts.hand:
        print("warning: no handwriting font found (--hand-font); handwriting-style values use the regular font")
    blank = load_bgetem_blank(Path(args.bgetem_form), args.bgetem_page)
    if blank is None:
        print(f"note: {args.bgetem_form} not found, so no BG ETEM forms are generated (see experiments/README.md)")

    previous_pool = clean_previous_run()

    # The fake company: a fixed list of workers. ~10% of documents name someone outside it.
    pool, people = [], {}
    while len(pool) < args.pool:
        lang = rng.choice(list(LOCALES))
        given, surname = fakers[lang].first_name(), fakers[lang].last_name()
        name = f"{given} {surname}"
        if name not in people:
            pool.append(name)
            people[name] = (given, surname, lang)

    rows, docs = [], []
    for i in range(1, args.count + 1):
        notes: list[str] = []
        if rng.random() < 0.1:
            lang = rng.choice(list(LOCALES))
            given, surname = fakers[lang].first_name(), fakers[lang].last_name()
            notes.append("worker not in workers.csv")
        else:
            given, surname, lang = people[rng.choice(pool)]
        name = f"{given} {surname}"
        lang = lang if rng.random() < 0.7 else rng.choice(list(LOCALES))   # mostly the worker's language
        use_bgetem = blank is not None and rng.random() < args.bgetem_share
        ctype = "forklift" if use_bgetem else rng.choice(list(TYPES))
        ambiguous = rng.random() < 0.4
        if ambiguous:
            notes.append("day <= 12 dates")
        birth = random_date(rng, date(1962, 1, 1), date(2004, 12, 31), ambiguous=False)
        issue = random_date(rng, TODAY - timedelta(days=4 * 365), TODAY - timedelta(days=5), ambiguous)
        years = rng.choice(TYPES[ctype][1]) if ctype in TYPES else 0
        no_expiry = use_bgetem or rng.random() < 0.12
        expiry = None if no_expiry else add_years(issue, years)
        if no_expiry:
            notes.append("no expiry date printed" + ("" if use_bgetem else f" (validity {years} years in text)"))
        template = "bgetem" if use_bgetem else rng.choice(["table", "prose"])
        hand = use_bgetem or (template == "table" and rng.random() < args.hand_share)
        if hand:
            notes.append("handwriting-style values")
        shown = printed_name(rng, given, surname, notes)
        file = f"{PREFIX}{i:03d}_{ctype}_{'de' if use_bgetem else lang}.png"
        doc = Doc(file, template, "de" if use_bgetem else lang, ctype, name, shown, birth, issue, expiry,
                  hand, notes)

        signer = fakers[lang].name()
        if use_bgetem:
            instructions = sorted({add_years(issue, k) for k in range(1, 4) if add_years(issue, k) < TODAY})
            if instructions:
                notes.append("later instruction dates as distractors")
            notes.append("birth date as distractor")
            img = render_bgetem(doc, rng, fonts, blank, {"maker": rng.choice(FORKLIFT_MAKERS),
                                                         "city": fakers["de"].city(), "signer": signer,
                                                         "instructions": instructions})
        else:
            birth_shown = template == "prose" or rng.random() < 0.6
            if birth_shown:
                notes.append("birth date as distractor")
            signed = issue + timedelta(days=rng.choice([0, 0, 1, 2, 3, 7]))
            if signed != issue:
                notes.append("signing date differs from issue date")
            job = rng.choice(JOBS[lang])
            if ctype == "medical_fitness":
                notes.append(f"job '{job}' printed (not the certificate type)")
            img = render_own(doc, rng, fonts, {
                "date_style": rng.choice(["dot", "slash", "dash", "long"]), "birth_shown": birth_shown,
                "employer": fakers[lang].company(), "job": job, "city": fakers[lang].city(),
                "street": fakers[lang].street_address(), "signed": min(signed, TODAY), "signer": signer,
                "years": years})
        img.save(SCANS / file)
        rows.append(doc.gt_row(args.seed))
        docs.append(doc)

    append_gt_rows(rows)
    update_workers(pool, previous_pool)
    LAST_RUN.write_text(json.dumps({"seed": args.seed, "count": args.count, "worker_pool": pool,
                                    "bgetem": blank is not None, "files": [d.file for d in docs]},
                                   indent=2, ensure_ascii=False), encoding="utf-8")
    by_type: dict[str, int] = {}
    for doc in docs:
        by_type[doc.ctype] = by_type.get(doc.ctype, 0) + 1
    print(f"Wrote {len(docs)} documents to {SCANS} (seed {args.seed}): "
          + ", ".join(f"{k} {v}" for k, v in sorted(by_type.items())))
    print(f"Added {len(rows)} rows to {GROUND_TRUTH.name} and {len(pool)} workers to {WORKERS.name}.")


if __name__ == "__main__":
    sys.exit(main())
