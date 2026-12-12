#!/usr/bin/env python3
"""Build the MIDV-2020 sample and its ground truth from the dataset's own labels.

MIDV-2020 labels every text field of every document in templates.tar (annotations/<type>.json).
Document NN is the same document (same values) in the templates, the photos and the scans, so the
template labels are the ground truth for the photo and the scan of that document.

    bash experiments/midv/download.sh        # once: images + annotations -> experiments/midv/data/
    python experiments/midv/sample.py        # -> experiments/midv/ground_truth.csv  (committed)
                                             #    experiments/midv/data/sample/      (links to the images)
                                             #    experiments/midv/data/srb100/      (first 100-ID run)

Sets (column `set`):
  sample  10 types x (5 photos + 5 scans) = 100 documents, 100 different people
  srb100  srb_passport photos 00-99: the 100 IDs of the first run (ID_SCAN_ANALYSIS.md)

Ground truth columns: one value per field, ISO dates. Empty = nothing printed (a method that returns
a value there "invented" it). `unscored` lists fields that are not compared for that document.
"""
from __future__ import annotations

import csv
import json
import re
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
GROUND_TRUTH = HERE / "ground_truth.csv"

TYPES = ["alb_id", "aze_passport", "esp_id", "est_id", "fin_id", "grc_passport", "lva_passport",
         "rus_internalpassport", "srb_passport", "svk_id"]
PHOTO_IDS = ["03", "24", "46", "62", "81"]     # keep in sync with download.sh
SCAN_IDS = ["10", "30", "50", "70", "90"]
PHOTO_CONDITIONS = {  # from the MIDV-2020 readme (photo number -> capture condition)
    range(0, 10): "projective distortion (iPhone XR)", range(10, 20): "projective distortion (Samsung S10)",
    range(20, 25): "text documents in background (iPhone XR)", range(25, 30): "text documents in background (Samsung S10)",
    range(30, 35): "keyboard in background (iPhone XR)", range(35, 40): "keyboard in background (Samsung S10)",
    range(40, 45): "outdoors (iPhone XR)", range(45, 50): "outdoors (Samsung S10)",
    range(50, 55): "table in background (iPhone XR)", range(55, 60): "table in background (Samsung S10)",
    range(60, 65): "highlight (iPhone XR)", range(65, 70): "highlight (Samsung S10)",
    range(70, 80): "low light (iPhone XR)", range(80, 90): "low light (Samsung S10)",
    range(90, 95): "cloth in background (iPhone XR)", range(95, 100): "cloth in background (Samsung S10)",
}
# Fields printed on the document but not usable as ground truth:
#  esp_id issue_date: only a 6-digit code (e.g. 201019) in the hologram area, not a labelled date.
UNSCORED = {"esp_id": ["issue_date"]}
# Types that print NO issue / expiry date on the labelled page: empty is the correct answer.
#  est_id: no issue date on the front.  rus_internalpassport: photo page only, no dates but birth.
COLUMNS = ["file", "set", "doc_type", "capture", "doc_no", "worker_name", "name_variants", "issue_date",
           "expiry_date", "date_of_birth", "id_number", "personal_number", "sex", "unscored", "notes"]

MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct",
                                      "nov", "dec"], 1)}
MONTHS["okt"] = 10   # Greek passports print "Okt"


def iso(value: str | None, kind: str) -> str:
    """Parse every MIDV date format into YYYY-MM-DD. kind = 'birth' or 'doc' (century pivot)."""
    if not value:
        return ""
    v = value.strip().rstrip(".")
    m = re.fullmatch(r"(\d{1,2})[.\- ]+\s*(\d{1,2})[.\- ]+\s*(\d{4})", v)   # 20-11-1991, 01. 04. 1981
    if m:
        return date(int(m[3]), int(m[2]), int(m[1])).isoformat()
    m = re.fullmatch(r"(\d{1,2}) ([A-Za-z]{3}) (\d{2})", v)                 # 17 Mar 23 (Greece)
    if m:
        yy = int(m[3])
        year = 2000 + yy if kind == "doc" or yy <= 10 else 1900 + yy
        return date(year, MONTHS[m[2].lower()], int(m[1])).isoformat()
    m = re.fullmatch(r"(\d{2})(\d{2})(\d{2})", v)                           # 140915 (Spain, DDMMYY)
    if m:
        return date(2000 + int(m[3]), int(m[2]), int(m[1])).isoformat()
    raise ValueError(f"unknown date format: {value!r}")


def sex(value: str | None) -> str:
    if not value:
        return ""
    v = value.split("/")[-1].strip().upper().rstrip(".")       # 'K/M' -> M, 'Ž / F' -> F
    return {"МУЖ": "M", "ЖЕН": "F"}.get(v, v)


def load_labels(doc_type: str) -> dict[str, dict]:
    meta = json.loads((DATA / "templates" / "annotations" / f"{doc_type}.json").read_text(encoding="utf-8"))
    out = {}
    for entry in meta["_via_img_metadata"].values():
        fields = {r["region_attributes"].get("field_name"): r["region_attributes"].get("value")
                  for r in entry["regions"]}
        out[Path(entry["filename"]).stem] = {k: (v or "").strip() for k, v in fields.items() if k}
    return out


def names(doc_type: str, f: dict) -> tuple[str, list[str]]:
    """Main name (given names + surname) and other accepted spellings (native script, English line)."""
    given, surname = f.get("name", ""), f.get("surname", "")
    if doc_type == "esp_id":
        surname = f"{surname} {f.get('surname_second', '')}".strip()
    variants = []
    if doc_type in ("aze_passport", "grc_passport"):
        # Native line + Latin line both printed; the Latin line is the main answer.
        variants.append(f"{given} {surname}")
        given = f.get("name_eng") or given
        surname = f.get("surname_eng") or surname
    if doc_type == "rus_internalpassport" and f.get("patronymic"):
        variants.append(f"{given} {f['patronymic']} {surname}")
    return f"{given} {surname}".strip(), variants


def row(set_name: str, doc_type: str, capture: str, no: str, f: dict) -> dict:
    main, variants = names(doc_type, f)
    # Document number = the number of the document itself (the one in the MRZ document-number field).
    # On the Spanish ID that is the IDESP (MIDV "id_number"); "DNI NÚM" (MIDV "number") is the personal number.
    doc_number_field, personal_field = ("id_number", "number") if doc_type == "esp_id" else ("number", "id_number")
    notes = photo_condition(no) if capture == "photo" else "upright flatbed scan"
    return {
        "file": f"{capture}_{doc_type}_{no}.jpg", "set": set_name, "doc_type": doc_type, "capture": capture,
        "doc_no": no, "worker_name": main, "name_variants": "|".join(variants),
        "issue_date": iso(f.get("issue_date"), "doc"), "expiry_date": iso(f.get("expiry_date"), "doc"),
        "date_of_birth": iso(f.get("birth_date"), "birth"),
        "id_number": re.sub(r"\s+", "", f.get(doc_number_field, "")),
        "personal_number": re.sub(r"\s+", "", f.get(personal_field, "")),
        "sex": sex(f.get("gender")), "unscored": " ".join(UNSCORED.get(doc_type, [])), "notes": notes,
    }


def photo_condition(no: str) -> str:
    return next(c for r, c in PHOTO_CONDITIONS.items() if int(no) in r)


def link(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.is_symlink() or dst.exists():
        dst.unlink()
    dst.symlink_to(src)


def main() -> None:
    rows = []
    for t in TYPES:
        labels = load_labels(t)
        for capture, ids in (("photo", PHOTO_IDS), ("scan", SCAN_IDS)):
            folder = "photo" if capture == "photo" else "scan_upright"
            for no in ids:
                r = row("sample", t, capture, no, labels[no])
                rows.append(r)
                link(DATA / folder / "images" / t / f"{no}.jpg", DATA / "sample" / r["file"])
    srb = load_labels("srb_passport")
    for i in range(100):
        no = f"{i:02d}"
        r = row("srb100", "srb_passport", "photo", no, srb[no])
        r["file"] = f"srb100_{no}.jpg"
        rows.append(r)
        link(DATA / "photo" / "images" / "srb_passport" / f"{no}.jpg", DATA / "srb100" / r["file"])
    with GROUND_TRUTH.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=COLUMNS)
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} rows -> {GROUND_TRUTH.relative_to(HERE.parents[1])}")


if __name__ == "__main__":
    main()
