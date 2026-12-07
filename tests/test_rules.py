"""Unit tests for OCR date parsing and rules, and the app's validation rules.  Run:  python -m unittest discover tests"""
import sys
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "experiments"))

from certikeep.domain import canonical_cert_type, has_errors, name_key, status, validate  # noqa: E402
from common import find_dates, normalize_date  # noqa: E402
from ocr_rules import extract_fields  # noqa: E402

TODAY = date(2026, 11, 10)
WORKERS = ["Mattéo Néré", "Jane Doe"]


def fields(name="Jane Doe", ctype="first_aid", issue="2025-01-01", expiry="2027-01-01"):
    return {"worker_name": name, "certificate_type": ctype, "issue_date": issue, "expiry_date": expiry}


def messages(issues):
    return " | ".join(i["msg"] for i in issues)


class DateParsing(unittest.TestCase):
    def test_formats(self):
        self.assertEqual(normalize_date("2027-04-30"), "2027-04-30")
        self.assertEqual(normalize_date("15/02/2027"), "2027-02-15")   # day first
        self.assertEqual(normalize_date("07.03.27"), "2027-03-07")
        self.assertEqual(normalize_date("2 juin 2028"), "2028-06-02")
        self.assertEqual(normalize_date("5. März 2029"), "2029-03-05")
        self.assertEqual(normalize_date("12 September 2026"), "2026-09-12")

    def test_invalid_dates_ignored(self):
        self.assertIsNone(normalize_date("31/02/2027"))
        self.assertEqual(find_dates("no date here"), [])


class OcrRules(unittest.TestCase):
    def test_labelled_french_medical(self):
        text = "FICHE D'APTITUDE\nNom : NÉRÉ Mattéo\nDate de l'examen : 14/03/2025\nProchain examen : 14/03/2027"
        f = extract_fields(text, WORKERS)
        self.assertEqual(f["worker_name"]["value"], "Mattéo Néré")
        self.assertEqual(f["certificate_type"]["value"], "medical_fitness")
        self.assertEqual(f["issue_date"]["value"], "2025-03-14")
        self.assertEqual(f["expiry_date"]["value"], "2027-03-14")
        self.assertEqual(f["expiry_date"]["confidence"], "high")

    def test_label_words_are_not_a_name(self):
        f = extract_fields("Nom et prénom : WEBER Marc\nDate de l'examen : 14/03/2025", [])
        self.assertEqual(f["worker_name"]["value"], "WEBER Marc")
        f = extract_fields("Nom et prénom :\nDate de naissance :\n", [])
        self.assertIsNone(f["worker_name"]["value"])   # labels only -> abstain, never "et prénom"

    def test_no_expiry_printed_means_none(self):
        f = extract_fields("Travail en hauteur\nStagiaire : Jane Doe\nDate de formation : 10/10/2025\nValidité : 3 ans", WORKERS)
        self.assertIsNone(f["expiry_date"]["value"])   # we never compute 10/10/2025 + 3 years

    def test_label_without_date_does_not_borrow_next_line(self):
        text = "Nom : MARTIN Sophie\nDate de l'examen : 02/10/2026\nProchain examen : sur convocation du service.\nFait à X, le 02/10/2026"
        f = extract_fields(text, ["Sophie Martin"])
        self.assertIsNone(f["expiry_date"]["value"])

    def test_label_on_its_own_line(self):
        f = extract_fields("First aid\nJane Doe\nValid until:\n30.04.2027", WORKERS)
        self.assertEqual(f["expiry_date"]["value"], "2027-04-30")

    def test_unlabelled_dates_are_low_confidence(self):
        f = extract_fields("First aid\nJane Doe\n01.04.2024\n01.04.2027", WORKERS)
        self.assertEqual(f["expiry_date"]["value"], "2027-04-01")
        self.assertEqual(f["expiry_date"]["confidence"], "low")


class Validation(unittest.TestCase):
    """The rules the review page applies (certikeep/domain.py); the experiment uses the same ones."""

    def test_clean_record_passes(self):
        self.assertEqual(validate(fields(), WORKERS, TODAY), [])

    def test_expiry_before_issue_is_an_error(self):
        issues = validate(fields(issue="2026-01-01", expiry="2025-01-01"), WORKERS, TODAY)
        self.assertTrue(has_errors(issues))
        self.assertIn("Expiry date must be after the issue date", messages(issues))

    def test_unknown_worker_is_an_error(self):
        issues = validate(fields(name="Bob"), WORKERS, TODAY)
        self.assertTrue(has_errors(issues))
        self.assertIn("not in the worker list", messages(issues))

    def test_name_order_and_accents_do_not_matter(self):
        self.assertEqual(name_key("NÉRÉ Mattéo"), name_key("Mattéo Néré"))
        self.assertEqual(validate(fields(name="NERE Matteo"), WORKERS, TODAY), [])

    def test_eszett_matches_capital_ss(self):
        # German names printed in capitals write ß as SS.
        self.assertEqual(name_key("Brita SPIESS"), name_key("Brita Spieß"))

    def test_type_other_is_a_warning_not_an_error(self):
        issues = validate(fields(ctype="other"), WORKERS, TODAY)
        self.assertTrue(issues)
        self.assertFalse(has_errors(issues))

    def test_unreadable_is_flagged(self):
        issues = validate(fields(), WORKERS, TODAY, readable=False)
        self.assertIn("could not read", messages(issues))

    def test_never_green_without_confirmation(self):
        self.assertEqual(status(False, "2028-01-01", TODAY), "needs_review")
        self.assertEqual(status(True, "2028-01-01", TODAY), "valid")

    def test_expiring_windows(self):
        self.assertEqual(status(True, "2026-12-01", TODAY), "expiring_30")
        self.assertEqual(status(True, "2026-12-31", TODAY), "expiring_60")
        self.assertEqual(status(True, "2026-11-01", TODAY), "expired")

    def test_cert_type_mapping(self):
        self.assertEqual(canonical_cert_type("Certificat d'aptitude médicale"), "medical_fitness")
        self.assertEqual(canonical_cert_type("CACES R489"), "forklift")


if __name__ == "__main__":
    unittest.main()
