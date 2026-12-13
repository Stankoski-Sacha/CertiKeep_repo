#!/usr/bin/env python3
"""Generate synthetic certificates with known answers, then damage them like real scans and phone photos.

    python experiments/synthetic/generate.py            # -> experiments/synthetic/out/*.jpg (git-ignored)
                                                        #    experiments/synthetic/ground_truth.csv (committed)
    python experiments/synthetic/generate.py --count-forms 60 --count-templates 70 --seed 2026

Needs Pillow, numpy, opencv and Augraphy (https://github.com/sparkfish/augraphy). Augraphy has no wheels for
Python 3.15 yet; use a 3.12 environment:  uv venv -p 3.12 .venv-synth && uv pip install augraphy pillow

Two kinds of document:
  bgetem_*   the official blank BG ETEM forklift card (S271, Stand 07/23, downloaded on first run), filled in with
             handwriting fonts: name, birth date (distractor), training place/duration, training date (= issue
             date), sometimes refresher dates ("Fortbildung/Unterweisung", = renewal_date) and an additional
             training. The card prints NO expiry date: the correct expiry answer is empty.
  cert_*     printed certificates from three layouts (classic, form table, wallet card) in EN/FR/DE, nine
             certificate types, varied date formats, distractor dates (birth, signing), sometimes no expiry,
             sometimes handwritten dates. Issuers are invented.

Defects (column `defects`, 0-3 per document, ~15% stay clean): blur, rotation (skew, 90°, 180°), shadow, glare,
low resolution, stamp over the dates or name, JPEG compression, photocopy noise. The same --seed gives the same
documents with the same Augraphy version (recorded in ground_truth.csv's header comment... see README).
"""
from __future__ import annotations

import argparse
import csv
import random
import subprocess
import urllib.request
from datetime import date, timedelta
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = Path(__file__).resolve().parent
OUT = HERE / "out"
FONTS = HERE / "fonts"
FORMS = HERE / "forms"
GROUND_TRUTH = HERE / "ground_truth.csv"
S271_URL = "https://medien.bgetem.de/medienportal/artikel/UzI3MQ--/@@download/download"
DPI = 200
PT = DPI / 72                      # PDF points -> pixels
HAND_FONTS = ["Caveat.ttf", "Kalam.ttf", "IndieFlower.ttf", "ShadowsIntoLight.ttf", "NothingYouCouldDo.ttf"]


def _liberation(family: str, name: str) -> str:
    """Liberation font from the system (Linux), else the copy in fonts/ (macOS, Windows)."""
    system = Path(f"/usr/share/fonts/liberation-{family}-fonts/{name}")
    return str(system if system.exists() else FONTS / name)


SANS = _liberation("sans", "LiberationSans-Regular.ttf")
SANS_BOLD = _liberation("sans", "LiberationSans-Bold.ttf")
SERIF = _liberation("serif", "LiberationSerif-Regular.ttf")
SERIF_BOLD = _liberation("serif", "LiberationSerif-Bold.ttf")

COLUMNS = ["file", "worker_name", "certificate_type", "issue_date", "expiry_date", "renewal_date", "readable",
           "source", "kind", "language", "layout", "handwritten_dates", "defects", "notes"]

FIRST = ["Marc", "Sophie", "Jonas", "Lea", "Luca", "Emma", "Noah", "Mia", "Paul", "Laura", "Tom", "Julie", "Ana",
         "Pedro", "Inês", "Karim", "Yasmin", "Jan", "Petra", "Mehmet", "Elif", "Lukas", "Chloé", "Hugo", "Nina",
         "Felix", "Sara", "Tiago", "Olga", "Igor", "Marta", "Jakub", "Zoé", "Rui", "Lena", "Max", "Clara", "David"]
LAST = ["Weber", "Martin", "Schmit", "Muller", "Hoffmann", "Dubois", "Lambert", "Silva", "Ferreira", "Costa",
        "Kowalski", "Nowak", "Yilmaz", "Demir", "Rossi", "Bianchi", "Becker", "Wagner", "Klein", "Thill", "Reuter",
        "Faber", "Kremer", "Schneider", "Fischer", "Bernard", "Petit", "Moreau", "Santos", "Pereira", "Novak",
        "Horvat", "Jansen", "Peeters", "Meyer", "Wolff", "Schroeder", "Leclerc"]
PLACES = ["Luxembourg", "Esch-sur-Alzette", "Bettembourg", "Differdange", "Ettelbruck", "Trier", "Saarbrücken",
          "Metz", "Thionville", "Arlon", "Mersch", "Wiltz"]
FORKLIFTS = [("Linde", "H25"), ("Jungheinrich", "EFG 216"), ("Still", "RX 20"), ("Toyota", "8FBE15"),
             ("Hyster", "H3.0FT"), ("Crown", "FC 5200")]

# Certificate types with their titles, training wording and usual validity in years (None = no expiry printed).
TYPES = {
    "first_aid": {"en": "First Aid Certificate", "fr": "Certificat de Secourisme", "de": "Erste-Hilfe-Bescheinigung",
                  "years": [2, 3]},
    "working_at_height": {"en": "Working at Height", "fr": "Travail en Hauteur", "de": "Arbeiten in der Höhe",
                          "years": [3]},
    "scaffolding": {"en": "Scaffolding Inspection", "fr": "Montage d'Échafaudages", "de": "Gerüstbau-Befähigung",
                    "years": [3, 5]},
    "crane": {"en": "Crane Operator Licence", "fr": "Conduite de Grue", "de": "Kranführerschein", "years": [5]},
    "electrical": {"en": "Electrical Safety Clearance", "fr": "Habilitation Électrique",
                   "de": "Elektrotechnisch unterwiesene Person", "years": [3]},
    "asbestos": {"en": "Asbestos Awareness", "fr": "Sensibilisation Amiante", "de": "Asbest-Sachkunde",
                 "years": [1, 3]},
    "safety_training": {"en": "VCA Basic Safety", "fr": "VCA Sécurité de Base", "de": "SCC Sicherheitsschulung",
                        "years": [10]},
    "medical_fitness": {"en": "Medical Fitness for Work", "fr": "Certificat d'Aptitude Médicale",
                        "de": "Arbeitsmedizinische Tauglichkeit", "years": [1, 2]},
    "forklift": {"en": "Forklift Operator Training", "fr": "CACES R489 Chariot Élévateur",
                 "de": "Gabelstaplerfahrer-Ausbildung", "years": [5]},
}
ISSUERS = {"en": ["Northgate Safety Academy", "Riverside Training Centre", "Atlas Work Safety Ltd"],
           "fr": ["Centre de Formation Alzette", "Institut Sécurité Moselle", "Formapro Sud"],
           "de": ["Sicherheitsschule Mosel", "Bildungszentrum Saar-West", "Arbeitsschutz Akademie Trier"]}
WORDS = {
    "en": {"certify": "This is to certify that", "born": "born on", "completed": "has successfully completed the training",
           "fit": "has been examined and found fit for work as", "issue": "Date of training", "expiry": "Valid until",
           "next": "Next examination", "place": "Issued in", "on": "on", "name": "Name", "type": "Training",
           "sign": "Trainer", "doctor": "Occupational physician"},
    "fr": {"certify": "Nous certifions que", "born": "né(e) le", "completed": "a suivi avec succès la formation",
           "fit": "a été examiné(e) et déclaré(e) apte au poste de", "issue": "Date de formation",
           "expiry": "Valable jusqu'au", "next": "Prochaine visite", "place": "Fait à", "on": "le", "name": "Nom",
           "type": "Formation", "sign": "Formateur", "doctor": "Médecin du travail"},
    "de": {"certify": "Hiermit wird bescheinigt, dass", "born": "geboren am", "completed": "die Schulung erfolgreich abgeschlossen hat",
           "fit": "untersucht wurde und tauglich ist als", "issue": "Schulungsdatum", "expiry": "Gültig bis",
           "next": "Nächste Untersuchung", "place": "Ausgestellt in", "on": "am", "name": "Name", "type": "Schulung",
           "sign": "Ausbilder", "doctor": "Betriebsarzt"},
}
MONTHS = {"en": ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
                 "November", "December"],
          "fr": ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
                 "novembre", "décembre"],
          "de": ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober",
                 "November", "Dezember"]}
JOBS = {"en": "crane operator", "fr": "grutier", "de": "Kranführer"}


# --------------------------------------------------------------------------- helpers
def font(path: str | Path, size_px: float) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(path), int(size_px))


def rand_date(rng: random.Random, start: date, end: date) -> date:
    return start + timedelta(days=rng.randint(0, (end - start).days))


def add_years(d: date, years: int) -> date:
    try:
        return d.replace(year=d.year + years)
    except ValueError:                       # 29 February
        return d.replace(year=d.year + years, day=28)


def fmt_date(d: date, lang: str, rng: random.Random, numeric_only: bool = False) -> str:
    """A date the way it is written in that language: always day first."""
    styles = ["dot", "slash", "dash"] if numeric_only else ["dot", "slash", "dash", "words", "words"]
    style = rng.choice(styles)
    if style == "dot":
        return d.strftime("%d.%m.%Y")
    if style == "slash":
        return d.strftime("%d/%m/%Y")
    if style == "dash":
        return d.strftime("%d-%m-%Y")
    month = MONTHS[lang][d.month - 1]
    return {"en": f"{d.day} {month} {d.year}", "fr": f"{d.day} {month} {d.year}",
            "de": f"{d.day}. {month} {d.year}"}[lang]


def hand(draw: ImageDraw.ImageDraw, xy, text: str, fnt, rng: random.Random, color=None) -> None:
    """Write text like a pen: blue/black ink, slight jitter per character."""
    ink = color or rng.choice([(20, 30, 120), (25, 25, 30), (10, 50, 140)])
    x, y = xy
    for ch in text:
        draw.text((x, y + rng.uniform(-1.5, 1.5)), ch, font=fnt, fill=ink)
        x += draw.textlength(ch, font=fnt) * rng.uniform(0.97, 1.05)


def text_width(draw, text, fnt) -> float:
    return draw.textlength(text, font=fnt)


def footer(img: Image.Image) -> None:
    d = ImageDraw.Draw(img)
    f = font(SANS, 16)
    d.text((20, img.height - 26), "Synthetic test document - CertiKeep experiment - not a real certificate",
           font=f, fill=(150, 150, 150))


def person(rng: random.Random) -> tuple[str, date]:
    name = f"{rng.choice(FIRST)} {rng.choice(LAST)}"
    birth = rand_date(rng, date(1960, 1, 1), date(2004, 12, 31))
    return name, birth


# --------------------------------------------------------------------------- BG ETEM S271 forms
def blank_s271() -> Image.Image:
    png = FORMS / "s271_p2.png"
    if not png.exists():
        FORMS.mkdir(parents=True, exist_ok=True)
        pdf = FORMS / "s271_blank.pdf"
        if not pdf.exists():
            urllib.request.urlretrieve(S271_URL, pdf)
        subprocess.run(["pdftoppm", "-r", str(DPI), "-png", "-f", "2", "-l", "2", "-singlefile", str(pdf),
                        str(png.with_suffix(""))], check=True)
    return Image.open(png).convert("RGB")


def bgetem_form(rng: random.Random, idx: int) -> tuple[Image.Image, dict]:
    img = blank_s271()
    # Leave room around the card so rotations and photos look like paper on a table.
    canvas = Image.new("RGB", (img.width + 120, img.height + 160), (255, 255, 255))
    canvas.paste(img, (60, 60))
    ox, oy = 60, 60
    d = ImageDraw.Draw(canvas)
    hf = FONTS / rng.choice(HAND_FONTS)
    size = rng.uniform(17, 22) * PT
    fnt = font(hf, size)
    ink = rng.choice([(20, 30, 120), (25, 25, 30), (10, 50, 140)])

    def at(x_pt, baseline_pt, text, scale=1.0, max_pt=None):
        """Write on a form line; shrink to fit when the line is max_pt points long."""
        f = font(hf, size * scale)
        if max_pt and text_width(d, text, f) > max_pt * PT:
            f = font(hf, size * scale * max_pt * PT / text_width(d, text, f) * 0.95)
        hand(d, (ox + x_pt * PT, oy + baseline_pt * PT - f.size * 0.95), text, f, rng, ink)

    name, birth = person(rng)
    trained = rand_date(rng, date(2019, 1, 1), date(2026, 10, 31))
    dur_days = rng.choice([1, 2, 3, 5])
    place = rng.choice(PLACES)
    maker, model = rng.choice(FORKLIFTS)
    numeric = lambda dd: fmt_date(dd, "de", rng, numeric_only=True)  # noqa: E731
    # left column: holder
    nm_w = text_width(d, name, fnt) / PT
    at(105 - nm_w / 2, 203, name)
    b = numeric(birth)
    at(105 - text_width(d, b, fnt) / PT / 2, 239, b)
    at(rng.uniform(40, 90), 275, name.split()[0][0] + ". " + name.split()[1], 0.9)       # holder's signature
    # Ausbildung
    at(262, 43, name, max_pt=152)
    at(262, 107, maker, 0.95, max_pt=64)
    at(350, 107, model, 0.95, max_pt=64)
    at(245, 178, place, max_pt=168)
    dur = f"{dur_days} Tage" if dur_days > 1 else "1 Tag"
    if rng.random() < 0.3 and dur_days > 1:
        dur = f"{numeric(trained - timedelta(days=dur_days - 1))} - {numeric(trained)}"   # period as distractor
    at(292, 205, dur, 0.9, max_pt=122)
    issue_txt = numeric(trained)
    at(rng.uniform(228, 245), 274, issue_txt)
    at(rng.uniform(345, 370), 274, rng.choice(["K. Becker", "M. Schuler", "P. Thill", "A. Roth"]), 0.85)
    notes = ["handwritten (" + hf.stem + ")", f"birth {birth.isoformat()} as distractor"]
    # Zusatzausbildung (distractor date)
    if rng.random() < 0.35:
        extra = rand_date(rng, trained + timedelta(days=30), min(trained + timedelta(days=700), date(2026, 11, 30)))
        at(470, 43, rng.choice(["Schubmaststapler", "Seitenstapler", "Teleskopstapler"]), 0.9, max_pt=150)
        at(440, 132, numeric(extra), 0.95)
        notes.append(f"extra training {extra.isoformat()} as distractor")
    # Fortbildung/Unterweisung (renewal dates)
    renewals = []
    r = trained
    for baseline in (75, 142, 206, 273):
        r = r + timedelta(days=rng.randint(330, 400))
        if r > date(2026, 11, 30) or rng.random() < 0.35:
            break
        renewals.append(r)
        at(rng.uniform(660, 690), baseline, numeric(r), 0.95)
    if renewals:
        notes.append("refresher dates " + ", ".join(x.isoformat() for x in renewals))
    footer(canvas)
    truth = {"file": f"bgetem_{idx:03d}.jpg", "worker_name": name, "certificate_type": "forklift",
             "issue_date": trained.isoformat(), "expiry_date": "",
             "renewal_date": renewals[-1].isoformat() if renewals else "", "readable": "yes",
             "source": "synthetic: official blank form BG ETEM S271 (07/23) filled by script",
             "kind": "bgetem_form", "language": "de", "layout": "s271", "handwritten_dates": "yes",
             "notes": "; ".join(notes) + "; no expiry field on this form"}
    return canvas, truth


# --------------------------------------------------------------------------- printed templates
def cert_template(rng: random.Random, idx: int) -> tuple[Image.Image, dict]:
    lang = rng.choice(["en", "fr", "de"])
    ctype = rng.choice(list(TYPES))
    layout = rng.choice(["classic", "table", "card"])
    w = WORDS[lang]
    name, birth = person(rng)
    issue = rand_date(rng, date(2018, 1, 1), date(2026, 11, 30))
    years = rng.choice(TYPES[ctype]["years"])
    has_expiry = rng.random() > 0.15
    expiry = add_years(issue, years) if has_expiry else None
    handwritten = rng.random() < 0.25
    signed = issue + timedelta(days=rng.randint(0, 20))
    issuer = rng.choice(ISSUERS[lang])
    title = TYPES[ctype][lang]
    hf = FONTS / rng.choice(HAND_FONTS)

    landscape = layout == "card" or (layout == "classic" and rng.random() < 0.4)
    W, H = (2339, 1654) if landscape else (1654, 2339)
    img = Image.new("RGB", (W, H), (255, 255, 255))
    d = ImageDraw.Draw(img)
    accent = rng.choice([(20, 60, 120), (120, 30, 30), (20, 100, 60), (60, 60, 60)])
    issue_txt = fmt_date(issue, lang, rng, numeric_only=handwritten)
    expiry_txt = fmt_date(expiry, lang, rng, numeric_only=handwritten) if expiry else ""
    birth_txt = fmt_date(birth, lang, rng)
    signed_txt = fmt_date(signed, lang, rng)
    medical = ctype == "medical_fitness"
    expiry_label = w["next"] if medical else w["expiry"]

    def value(x, y, txt, size, bold=False):
        """Print a date value, or write it by hand if this document has handwritten dates."""
        if handwritten:
            hand(d, (x, y - size * 0.15), txt, font(hf, size * 1.35), rng)
        else:
            d.text((x, y), txt, font=font(SANS_BOLD if bold else SANS, size), fill=(20, 20, 20))

    if layout == "classic":
        d.rectangle([40, 40, W - 40, H - 40], outline=accent, width=10)
        d.rectangle([62, 62, W - 62, H - 62], outline=accent, width=2)
        y = 150
        d.text((W / 2, y), issuer, font=font(SANS_BOLD, 46), fill=accent, anchor="mm")
        y += 150
        d.text((W / 2, y), title.upper(), font=font(SERIF_BOLD, 84 if not landscape else 90), fill=(20, 20, 20),
               anchor="mm")
        y += 170
        d.text((W / 2, y), w["certify"], font=font(SERIF, 46), fill=(40, 40, 40), anchor="mm")
        y += 120
        d.text((W / 2, y), name, font=font(SERIF_BOLD, 80), fill=(10, 10, 10), anchor="mm")
        y += 95
        d.text((W / 2, y), f"{w['born']} {birth_txt}", font=font(SERIF, 38), fill=(60, 60, 60), anchor="mm")
        y += 110
        line = f"{w['fit']} {JOBS[lang]}" if medical else w["completed"]
        d.text((W / 2, y), line, font=font(SERIF, 44), fill=(40, 40, 40), anchor="mm")
        y += 70
        if not medical:
            d.text((W / 2, y), f"« {title} »" if lang == "fr" else f"“{title}”", font=font(SERIF, 44),
                   fill=(40, 40, 40), anchor="mm")
        y += 140
        lx = W / 2 - 520
        d.text((lx, y), f"{w['issue']}:", font=font(SANS, 42), fill=(40, 40, 40))
        value(lx + 520, y, issue_txt, 42, bold=True)
        if expiry:
            y += 80
            d.text((lx, y), f"{expiry_label}:", font=font(SANS, 42), fill=(40, 40, 40))
            value(lx + 520, y, expiry_txt, 42, bold=True)
        sy = H - 300
        d.text((140, sy), f"{w['place']} {rng.choice(PLACES)}, {w['on']} {signed_txt}", font=font(SANS, 36),
               fill=(60, 60, 60))
        d.line([W - 700, sy + 60, W - 160, sy + 60], fill=(80, 80, 80), width=2)
        d.text((W - 700, sy + 72), w["doctor"] if medical else w["sign"], font=font(SANS, 30), fill=(90, 90, 90))
        hand(d, (W - 660, sy - 40), rng.choice(LAST), font(FONTS / rng.choice(HAND_FONTS), 80), rng)
    elif layout == "table":
        d.rectangle([0, 0, W, 190], fill=accent)
        d.text((80, 95), issuer, font=font(SANS_BOLD, 52), fill=(255, 255, 255), anchor="lm")
        d.text((80, 300), title, font=font(SANS_BOLD, 72), fill=(20, 20, 20))
        rows = [(w["name"], name, False), (w["born"].capitalize(), birth_txt, False), (w["type"], title, False),
                (w["issue"], issue_txt, True)]
        if expiry:
            rows.append((expiry_label, expiry_txt, True))
        rows.append((w["place"], f"{rng.choice(PLACES)}, {signed_txt}", False))
        y = 480
        for label, val, is_date in rows:
            d.rectangle([80, y, W - 80, y + 110], outline=(150, 150, 150), width=2)
            d.line([620, y, 620, y + 110], fill=(150, 150, 150), width=2)
            d.text((110, y + 35), label, font=font(SANS, 40), fill=(70, 70, 70))
            if is_date:
                value(650, y + 32, val, 44, bold=True)
            else:
                d.text((650, y + 32), val, font=font(SANS_BOLD, 44), fill=(20, 20, 20))
            y += 110
        hand(d, (W - 700, y + 140), rng.choice(LAST), font(FONTS / rng.choice(HAND_FONTS), 80), rng)
        d.text((W - 700, y + 260), w["doctor"] if medical else w["sign"], font=font(SANS, 30), fill=(90, 90, 90))
    else:  # wallet card printed in the middle of a landscape page, as when a card is scanned on A4
        cx, cy, cw, ch = 520, 380, 1300, 820
        d.rounded_rectangle([cx, cy, cx + cw, cy + ch], radius=40, outline=accent, width=6, fill=(250, 250, 245))
        d.rectangle([cx + 6, cy + 6, cx + cw - 6, cy + 130], fill=accent)
        d.text((cx + 40, cy + 68), issuer, font=font(SANS_BOLD, 44), fill=(255, 255, 255), anchor="lm")
        d.rectangle([cx + 50, cy + 180, cx + 330, cy + 540], outline=(160, 160, 160), width=3)
        d.text((cx + 190, cy + 360), "PHOTO", font=font(SANS, 34), fill=(180, 180, 180), anchor="mm")
        tx = cx + 380
        d.text((tx, cy + 170), title, font=font(SANS_BOLD, 50), fill=(20, 20, 20))
        d.text((tx, cy + 260), name.upper(), font=font(SANS_BOLD, 54), fill=(10, 10, 10))
        d.text((tx, cy + 340), f"{w['born']} {birth_txt}", font=font(SANS, 34), fill=(60, 60, 60))
        d.text((tx, cy + 430), f"{w['issue']}:", font=font(SANS, 36), fill=(60, 60, 60))
        value(tx + 400, cy + 430, issue_txt, 38, bold=True)
        if expiry:
            d.text((tx, cy + 500), f"{expiry_label}:", font=font(SANS, 36), fill=(60, 60, 60))
            value(tx + 400, cy + 500, expiry_txt, 38, bold=True)
        d.text((tx, cy + 640), f"N° {rng.randint(100000, 999999)}", font=font(SANS, 32), fill=(90, 90, 90))
    footer(img)
    notes = [f"{lang.upper()} {layout}", f"birth {birth.isoformat()} and signing {signed.isoformat()} as distractors"]
    if not expiry:
        notes.append("no expiry printed - correct answer is empty")
    truth = {"file": f"cert_{idx:03d}.jpg", "worker_name": name, "certificate_type": ctype,
             "issue_date": issue.isoformat(), "expiry_date": expiry.isoformat() if expiry else "",
             "renewal_date": "", "readable": "yes", "source": "synthetic: CertiKeep template filled by script",
             "kind": "template", "language": lang, "layout": layout,
             "handwritten_dates": "yes" if handwritten else "no", "notes": "; ".join(notes)}
    return img, truth


# --------------------------------------------------------------------------- defects
def stamp(img: Image.Image, rng: random.Random) -> Image.Image:
    """Round ink stamp, half transparent, placed over the middle-lower part where dates and names are."""
    over = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(over)
    r = int(min(img.size) * rng.uniform(0.10, 0.16))
    cx = int(img.width * rng.uniform(0.3, 0.7))
    cy = int(img.height * rng.uniform(0.45, 0.8))
    col = rng.choice([(180, 30, 40), (30, 50, 160), (90, 30, 140)])
    a = rng.randint(120, 190)
    for k in (0, int(r * 0.12)):
        d.ellipse([cx - r + k, cy - r + k, cx + r - k, cy + r - k], outline=col + (a,), width=max(4, r // 18))
    d.text((cx, cy), rng.choice(["GEPRÜFT", "APPROVED", "VALIDÉ", "ORIGINAL"]), font=font(SANS_BOLD, r * 0.32),
           fill=col + (a,), anchor="mm")
    over = over.rotate(rng.uniform(-30, 30), center=(cx, cy))
    return Image.alpha_composite(img.convert("RGBA"), over).convert("RGB")


def glare(img: Image.Image, rng: random.Random) -> Image.Image:
    """A bright elliptical highlight, like a lamp reflected on glossy paper."""
    arr = np.asarray(img).astype(np.float32)
    h, w = arr.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w]
    cx, cy = rng.uniform(0.25, 0.75) * w, rng.uniform(0.3, 0.7) * h
    sx, sy = rng.uniform(0.08, 0.2) * w, rng.uniform(0.06, 0.15) * h
    g = np.exp(-(((xx - cx) / sx) ** 2 + ((yy - cy) / sy) ** 2))[..., None]
    arr = arr + (255 - arr) * g * rng.uniform(0.75, 0.95)
    return Image.fromarray(arr.clip(0, 255).astype(np.uint8))


def augraphy_aug(img: Image.Image, name: str) -> Image.Image:
    import augraphy as ag
    aug = {"shadow": lambda: ag.ShadowCast(shadow_side="random", shadow_opacity_range=(0.4, 0.7), p=1),
           # BadPhotoCopy crashes inside numba for some random settings; DirtyDrum = photocopier drum streaks.
           "photocopy": lambda: ag.DirtyDrum(p=1),
           "lighting": lambda: ag.LightingGradient(p=1)}[name]()
    arr = np.asarray(img)[..., ::-1].copy()            # RGB -> BGR for Augraphy/OpenCV
    try:
        out = aug(arr)
    except Exception:                                  # noqa: BLE001 - fall back to plain paper noise
        out = ag.NoiseTexturize(p=1)(arr)
    if isinstance(out, tuple):
        out = out[0]
    if out.ndim == 2:
        out = np.stack([out] * 3, axis=-1)
    return Image.fromarray(np.ascontiguousarray(out[..., ::-1]))


def apply_defects(img: Image.Image, rng: random.Random) -> tuple[Image.Image, list[str], int]:
    """Return damaged image, the list of defects and the JPEG quality to save with."""
    pool = ["blur", "rotation", "shadow", "glare", "low_resolution", "stamp", "jpeg", "photocopy"]
    n = 0 if rng.random() < 0.15 else rng.choice([1, 1, 2, 2, 3])
    chosen = rng.sample(pool, n)
    quality = 90
    order = ["stamp", "photocopy", "shadow", "glare", "blur", "low_resolution", "rotation", "jpeg"]
    applied = []
    for name in sorted(chosen, key=order.index):
        if name == "stamp":
            img = stamp(img, rng)
        elif name == "photocopy":
            img = augraphy_aug(img, "photocopy")
        elif name == "shadow":
            img = augraphy_aug(img, "shadow")
        elif name == "glare":
            img = glare(img, rng)
        elif name == "blur":
            img = img.filter(ImageFilter.GaussianBlur(rng.uniform(1.5, 3.5)))
        elif name == "low_resolution":
            f = rng.uniform(0.25, 0.4)                 # 200 dpi -> 50-80 dpi
            small = img.resize((int(img.width * f), int(img.height * f)), Image.BILINEAR)
            img = small
        elif name == "rotation":
            kind = rng.choice(["skew", "skew", "90", "180"])
            if kind == "skew":
                img = img.rotate(rng.uniform(-6, 6), expand=True, fillcolor=(60, 60, 65), resample=Image.BICUBIC)
            else:
                img = img.rotate(int(kind) * rng.choice([1, -1]) if kind == "90" else 180, expand=True)
            name = f"rotation_{kind}"
        elif name == "jpeg":
            quality = rng.randint(12, 25)
        applied.append(name)
    return img, applied, quality


# --------------------------------------------------------------------------- main
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--count-forms", type=int, default=60)
    ap.add_argument("--count-templates", type=int, default=70)
    ap.add_argument("--seed", type=int, default=2026)
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    rows = []
    jobs = [("form", i) for i in range(1, args.count_forms + 1)] + \
           [("cert", i) for i in range(1, args.count_templates + 1)]
    for kind, i in jobs:
        # One generator per document: changing one document never changes the others.
        rng = random.Random(f"{args.seed}-{kind}-{i}")
        np.random.seed(rng.randint(0, 2**31 - 1))
        random.seed(rng.randint(0, 2**31 - 1))         # Augraphy uses the global generators
        img, truth = bgetem_form(rng, i) if kind == "form" else cert_template(rng, i)
        img, defects, quality = apply_defects(img, rng)
        truth["defects"] = " ".join(defects) or "none"
        img.save(OUT / truth["file"], quality=quality)
        rows.append(truth)
        print(f"{truth['file']}: {truth['certificate_type']}, defects={truth['defects']}")
    with GROUND_TRUTH.open("w", newline="", encoding="utf-8") as fh:
        wr = csv.DictWriter(fh, fieldnames=COLUMNS)
        wr.writeheader()
        wr.writerows(rows)
    print(f"{len(rows)} documents -> {OUT.relative_to(HERE.parents[1])}, ground truth -> "
          f"{GROUND_TRUTH.relative_to(HERE.parents[1])}")


if __name__ == "__main__":
    main()
