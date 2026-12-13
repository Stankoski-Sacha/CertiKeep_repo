"""End-to-end tests of the web app flow.  Run:  python -m unittest discover tests

The real app always calls Gemini. Only these tests replace the extractor with a fixed
answer, so the flow (validation, review, confirmation, status, audit) can be tested
offline and without spending API quota.
"""
import io
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from certikeep import create_app  # noqa: E402
from certikeep.domain import (add_months, mrz_check_digit, name_key, parse_mrz, parse_printed_date, status,  # noqa: E402
                              suggested_expiry, validate)
from certikeep import extraction  # noqa: E402
from certikeep.extraction import Extraction, parse_response  # noqa: E402

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 64
FUTURE = (date.today() + timedelta(days=400)).isoformat()
SOON = (date.today() + timedelta(days=20)).isoformat()


def fake(fields, readable=True, conf="high"):
    def _extract(_bytes, _mime, _workers):
        ex = Extraction(readable=readable, model="fake-for-tests")
        ex.fields.update(fields)
        ex.confidences = {k: conf for k in ex.fields}
        return ex
    return _extract


class AppFlow(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        os.environ.pop("GEMINI_API_KEY", None)
        # AI_BACKGROUND off: the read runs inside the request, so each test sees the result at once.
        self.app = create_app({"TESTING": True, "DATABASE": os.path.join(self.tmp.name, "t.db"),
                               "UPLOAD_DIR": os.path.join(self.tmp.name, "up"), "AI_BACKGROUND": False})
        self.c = self.app.test_client()
        self.c.post("/workers/demo")

    def tearDown(self):
        self.tmp.cleanup()

    def wait_until_read(self, doc, seconds=5):
        deadline = time.time() + seconds
        while self.c.get(f"/documents/{doc}/status").get_json()["pending"]:
            self.assertLess(time.time(), deadline, "the AI read never finished")
            time.sleep(0.02)

    def upload(self, extractor, name="cert.png"):
        self.app.config["EXTRACT"] = extractor
        r = self.c.post("/upload", data={"user": "Mattéo", "file": (io.BytesIO(PNG), name)},
                        content_type="multipart/form-data")
        self.assertEqual(r.status_code, 302)
        return int(r.headers["Location"].rstrip("/").split("/")[-1])

    def worker_id(self, name):
        with self.app.app_context():
            from certikeep.db import get_db
            return get_db().execute("SELECT id FROM workers WHERE name = ?", (name,)).fetchone()["id"]

    def test_dashboard_starts_with_missing(self):
        html = self.c.get("/").get_data(as_text=True)
        self.assertIn("Marc Weber", html)
        self.assertIn("Missing", html)

    def test_ai_suggestion_is_not_valid_until_confirmed(self):
        doc = self.upload(fake({"worker_name": "WEBER Marc", "certificate_type": "medical_fitness",
                                "issue_date": "2025-03-14", "expiry_date": FUTURE}))
        page = self.c.get(f"/documents/{doc}").get_data(as_text=True)
        self.assertIn("Needs review", page)
        self.assertIn("Waiting for review", self.c.get("/").get_data(as_text=True))

        r = self.c.post(f"/documents/{doc}/confirm", data={
            "worker_id": self.worker_id("Marc Weber"), "certificate_type": "medical_fitness",
            "issue_date": "2025-03-14", "expiry_date": FUTURE, "user": "Mattéo"})
        self.assertEqual(r.status_code, 302)
        self.assertIn("Valid", self.c.get(f"/documents/{doc}").get_data(as_text=True))
        audit = self.c.get("/audit.csv").get_data(as_text=True)
        self.assertIn("confirmed", audit)
        self.assertIn("Mattéo", audit)

    def test_forklift_card_without_expiry_gets_a_calculated_expiry(self):
        trained = (date.today() - timedelta(days=30)).isoformat()
        doc = self.upload(fake({"worker_name": "Marc Weber", "certificate_type": "forklift",
                                "issue_date": trained, "expiry_date": None}))
        page = self.c.get(f"/documents/{doc}").get_data(as_text=True)
        expected = add_months(date.fromisoformat(trained), 12).isoformat()
        self.assertIn(f'value="{expected}"', page)
        self.assertIn("calculated", page)
        self.assertIn("No expiry date is printed", page)
        self.assertIn("Needs review", page)                # still needs a person to confirm
        audit = self.c.get("/audit.csv").get_data(as_text=True)
        self.assertIn("expiry_from_rule", audit)
        ai_row = next(line for line in audit.splitlines() if "ai_extracted" in line)
        self.assertNotIn(expected, ai_row)                 # the AI's own answer stays as the AI gave it

    def test_printed_expiry_is_never_replaced_by_the_rule(self):
        doc = self.upload(fake({"worker_name": "Marc Weber", "certificate_type": "forklift",
                                "issue_date": "2025-03-04", "expiry_date": FUTURE}))
        self.assertIn(f'value="{FUTURE}"', self.c.get(f"/documents/{doc}").get_data(as_text=True))
        self.assertNotIn("expiry_from_rule", self.c.get("/audit.csv").get_data(as_text=True))

    def test_identity_fields_never_reach_the_audit_trail(self):
        doc = self.upload(fake({"worker_name": "Jane Doe", "certificate_type": "other",
                                "issue_date": "2020-01-01", "expiry_date": FUTURE,
                                "id_number": "011946553", "date_of_birth": "1990-05-05",
                                "address": "1 Main Street"}))
        audit = self.c.get("/audit.csv").get_data(as_text=True)
        self.assertIn("ai_extracted", audit)
        for leaked in ("011946553", "1990-05-05", "1 Main Street", "id_number", "date_of_birth", "address"):
            self.assertNotIn(leaked, audit)
        self.assertNotIn("id type", self.c.get(f"/documents/{doc}").get_data(as_text=True))

    def test_unreadable_document_needs_values_by_hand(self):
        doc = self.upload(fake({}, readable=False, conf="low"))
        page = self.c.get(f"/documents/{doc}").get_data(as_text=True)
        self.assertIn("unreadable", page)
        r = self.c.post(f"/documents/{doc}/confirm", data={
            "worker_id": self.worker_id("Jane Doe"), "certificate_type": "first_aid",
            "issue_date": "", "expiry_date": "", "user": "Mattéo"})
        self.assertEqual(r.status_code, 422)          # no expiry -> cannot be confirmed
        self.assertIn("No expiry date", r.get_data(as_text=True))

    def test_expiry_before_issue_blocks_confirmation(self):
        doc = self.upload(fake({"worker_name": "Jane Doe", "certificate_type": "first_aid",
                                "issue_date": "2026-01-01", "expiry_date": "2025-01-01"}))
        r = self.c.post(f"/documents/{doc}/confirm", data={
            "worker_id": self.worker_id("Jane Doe"), "certificate_type": "first_aid",
            "issue_date": "2026-01-01", "expiry_date": "2025-01-01", "user": "Mattéo"})
        self.assertEqual(r.status_code, 422)
        self.assertIn("Expiry date must be after the issue date", r.get_data(as_text=True))

    def test_corrections_are_logged(self):
        doc = self.upload(fake({"worker_name": "John Smith", "certificate_type": "crane",
                                "issue_date": "2025-09-05", "expiry_date": "2029-05-09"}))
        self.c.post(f"/documents/{doc}/confirm", data={
            "worker_id": self.worker_id("John Smith"), "certificate_type": "crane",
            "issue_date": "2025-09-05", "expiry_date": SOON, "user": "Luc"})
        audit = self.c.get("/audit.csv").get_data(as_text=True)
        self.assertIn("corrected", audit)
        self.assertIn("2029-05-09", audit)            # the AI's wrong value is kept for the record
        self.assertIn("Expires ≤ 30 days", self.c.get("/").get_data(as_text=True))

    def test_unknown_name_is_not_linked_to_a_worker(self):
        doc = self.upload(fake({"worker_name": "Someone Else", "certificate_type": "first_aid",
                                "issue_date": "2025-01-01", "expiry_date": FUTURE}))
        page = self.c.get(f"/documents/{doc}").get_data(as_text=True)
        self.assertIn("not in the worker list", page)

    def test_missing_api_key_goes_to_review_instead_of_crashing(self):
        from certikeep.extraction import extract
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": ""}):   # ignore a real key from .env
            doc = self.upload(extract)
        page = self.c.get(f"/documents/{doc}").get_data(as_text=True)
        self.assertIn("GEMINI_API_KEY is not set", page)

    def test_rejects_wrong_file_type(self):
        r = self.c.post("/upload", data={"user": "M", "file": (io.BytesIO(b"x"), "virus.exe")},
                        content_type="multipart/form-data", follow_redirects=True)
        self.assertIn("Only JPG, PNG, WEBP or PDF", r.get_data(as_text=True))


    # ---- the AI read runs in the background: the upload must never wait for Gemini
    def test_upload_answers_before_the_ai_has_finished(self):
        self.app.config["AI_BACKGROUND"] = True
        release = threading.Event()

        def slow(_bytes, _mime, _workers):
            release.wait(5)
            return fake({"worker_name": "Jane Doe", "certificate_type": "first_aid",
                         "issue_date": "2025-01-01", "expiry_date": FUTURE})(_bytes, _mime, _workers)

        doc = self.upload(slow)                       # returns although the "AI" is still busy
        self.assertTrue(self.c.get(f"/documents/{doc}/status").get_json()["pending"])
        page = self.c.get(f"/documents/{doc}").get_data(as_text=True)
        self.assertIn("Reading the document", page)
        self.assertNotIn("No expiry date", page)      # empty fields are not errors while it is reading
        self.assertIn("AI reading", self.c.get("/").get_data(as_text=True))
        release.set()
        self.wait_until_read(doc)
        page = self.c.get(f"/documents/{doc}").get_data(as_text=True)
        self.assertNotIn("Reading the document", page)
        self.assertIn("Suggested by fake-for-tests", page)

    def test_confirming_while_the_ai_reads_is_not_overwritten(self):
        self.app.config["AI_BACKGROUND"] = True
        release = threading.Event()

        def slow(_bytes, _mime, _workers):
            release.wait(5)
            return fake({"worker_name": "John Smith", "certificate_type": "crane",
                         "issue_date": "2020-01-01", "expiry_date": "2021-01-01"})(_bytes, _mime, _workers)

        doc = self.upload(slow)
        r = self.c.post(f"/documents/{doc}/confirm", data={
            "worker_id": self.worker_id("Jane Doe"), "certificate_type": "first_aid",
            "issue_date": "2025-01-01", "expiry_date": FUTURE, "user": "Luc"})
        self.assertEqual(r.status_code, 302)
        release.set()
        self.wait_until_read(doc)
        with self.app.app_context():
            from certikeep.db import get_db
            row = get_db().execute("SELECT * FROM documents WHERE id = ?", (doc,)).fetchone()
        self.assertEqual((row["worker_name"], row["expiry_date"]), ("Jane Doe", FUTURE))   # the person's values
        self.assertEqual(row["ai_model"], "fake-for-tests")                                 # AI answer still recorded

    def test_crashing_ai_step_releases_the_page(self):
        self.app.config["AI_BACKGROUND"] = True

        def broken(_bytes, _mime, _workers):
            raise ModuleNotFoundError("No module named 'google'")

        doc = self.upload(broken)
        self.wait_until_read(doc)
        self.assertIn("stopped unexpectedly", self.c.get(f"/documents/{doc}").get_data(as_text=True))

    def test_read_that_never_ends_is_declared_failed(self):
        self.app.config.update(AI_BACKGROUND=True, AI_STALE_S=0)
        release = threading.Event()
        doc = self.upload(lambda *_: release.wait(5) and Extraction())
        time.sleep(1.1)                               # started_at has one-second resolution
        self.assertFalse(self.c.get(f"/documents/{doc}/status").get_json()["pending"])
        self.assertIn("did not finish", self.c.get(f"/documents/{doc}").get_data(as_text=True))
        release.set()
        time.sleep(0.2)                               # let the thread end before the temp folder goes

    def test_restart_releases_documents_left_pending(self):
        doc = self.upload(fake({}))
        with self.app.app_context():
            from certikeep.db import get_db
            get_db().execute("UPDATE documents SET ai_status = 'pending' WHERE id = ?", (doc,))
            get_db().commit()
        again = create_app({"TESTING": True, "DATABASE": self.app.config["DATABASE"],
                            "UPLOAD_DIR": self.app.config["UPLOAD_DIR"]})
        page = again.test_client().get(f"/documents/{doc}").get_data(as_text=True)
        self.assertNotIn("Reading the document", page)
        self.assertIn("interrupted", page)


class GeminiCalls(unittest.TestCase):
    """extract() with the network call replaced: timeouts, overload and fallback, without real requests."""
    GOOD = json.dumps({"readable": True, **{f: {"value": None, "confidence": "low"} for f in extraction.FIELDS}})

    def setUp(self):
        self.env = dict(os.environ)
        os.environ.update(GEMINI_MODEL="main-model", GEMINI_FALLBACK_MODEL="backup-model")
        self._sleep, extraction.time.sleep = extraction.time.sleep, lambda _s: None
        extraction._busy_until.clear()

    def tearDown(self):
        extraction.time.sleep = self._sleep
        os.environ.clear()
        os.environ.update(self.env)

    def run_with(self, answers):
        """answers: model -> list of results in call order; an Exception instance is raised."""
        calls = []

        def generate(model, timeout_s):
            calls.append((model, timeout_s))
            result = answers[model].pop(0)
            if isinstance(result, Exception):
                raise result
            return result
        return extraction.extract(b"x", "image/png", [], generate=generate), calls

    def test_every_call_has_a_timeout(self):
        ex, calls = self.run_with({"main-model": [self.GOOD]})
        self.assertEqual(ex.model, "main-model")
        self.assertTrue(0 < calls[0][1] <= extraction.ATTEMPT_TIMEOUT_S)

    def test_overloaded_model_falls_back_to_the_backup(self):
        ex, calls = self.run_with({"main-model": [RuntimeError("503 UNAVAILABLE high demand")],
                                   "backup-model": [self.GOOD]})
        self.assertEqual([m for m, _ in calls], ["main-model", "backup-model"])
        self.assertEqual(ex.model, "backup-model")
        self.assertIsNone(ex.error)

    def test_busy_model_is_tried_last_on_the_next_upload(self):
        self.run_with({"main-model": [RuntimeError("503 UNAVAILABLE")], "backup-model": [self.GOOD]})
        ex, calls = self.run_with({"backup-model": [self.GOOD]})
        self.assertEqual([m for m, _ in calls], ["backup-model"])   # no second wait for the busy model
        self.assertEqual(ex.model, "backup-model")

    def test_gives_up_with_a_clear_message_when_all_models_are_busy(self):
        busy = lambda: RuntimeError("504 DEADLINE_EXCEEDED")   # noqa: E731
        ex, calls = self.run_with({"main-model": [busy(), busy()], "backup-model": [busy(), busy()]})
        self.assertEqual(len(calls), 4)               # two rounds, then stop: never an endless wait
        self.assertIn("overloaded or too slow", ex.error)

    def test_rejected_key_stops_at_once(self):
        ex, calls = self.run_with({"main-model": [RuntimeError("400 API key not valid. API_KEY_INVALID")]})
        self.assertEqual(len(calls), 1)
        self.assertIn("rejected the API key", ex.error)

    def test_retired_model_uses_the_backup(self):
        ex, _ = self.run_with({"main-model": [RuntimeError("404 NOT_FOUND")], "backup-model": [self.GOOD]})
        self.assertEqual(ex.model, "backup-model")


class Domain(unittest.TestCase):
    def test_parse_model_json(self):
        raw = json.dumps({"readable": True,
                          "worker_name": {"value": "Jane Doe", "confidence": "high"},
                          "certificate_type": {"value": "Certificat d'aptitude médicale", "confidence": "high"},
                          "issue_date": {"value": "14/03/2025", "confidence": "medium"},
                          "expiry_date": {"value": "not visible", "confidence": "low"}})
        ex = parse_response(raw)
        self.assertEqual(ex.fields["certificate_type"], "medical_fitness")
        self.assertEqual(ex.fields["issue_date"], "2025-03-14")
        self.assertIsNone(ex.fields["expiry_date"])   # garbage date -> None, never a guess

    def test_html_entities_are_decoded(self):
        raw = json.dumps({"readable": True,
                          "worker_name": {"value": "Th&#233;r&egrave;se Perrin", "confidence": "high"}})
        self.assertEqual(parse_response(raw).fields["worker_name"], "Thérèse Perrin")

    def test_eszett_matches_capital_ss(self):
        # German names printed in capitals write ß as SS.
        self.assertEqual(name_key("Brita SPIESS"), name_key("Brita Spieß"))

    def test_garbage_response_is_unreadable(self):
        ex = parse_response("sorry, I cannot help")
        self.assertFalse(ex.readable)
        self.assertTrue(ex.error)

    def test_handwritten_dates_are_never_high_confidence(self):
        answer = {"readable": True, "document_kind": "certificate", "handwritten": True,
                  "worker_name": {"value": "Marc Weber", "confidence": "high"},
                  "certificate_type": {"value": "forklift", "confidence": "high"},
                  "issue_date": {"value": "09.03.2025", "confidence": "high"},
                  "expiry_date": {"value": None, "confidence": "high"}}
        ex = parse_response(json.dumps(answer))
        self.assertEqual(ex.confidences["issue_date"], "low")      # a 4 read as 9 is flagged for review
        self.assertEqual(ex.confidences["worker_name"], "high")
        printed = parse_response(json.dumps({**answer, "handwritten": False}))
        self.assertEqual(printed.confidences["issue_date"], "high")

    def test_renewal_rule_for_forklift_only(self):
        self.assertEqual(suggested_expiry("forklift", "2025-03-04"), date(2026, 3, 4))
        # the latest refresher counts, not the first training
        self.assertEqual(suggested_expiry("forklift", "2024-06-12", "2026-05-07"), date(2027, 5, 7))
        self.assertIsNone(suggested_expiry("first_aid", "2025-03-04"))
        self.assertIsNone(suggested_expiry("forklift", None))
        self.assertEqual(add_months(date(2024, 1, 31), 1), date(2024, 2, 29))

    def test_calculated_expiry_is_a_warning(self):
        issues = validate({"worker_name": "Jane Doe", "certificate_type": "forklift", "issue_date": "2025-03-04",
                           "expiry_date": "2026-03-04"}, ["Jane Doe"], today=date(2025, 6, 1),
                          confidences={"expiry_date": "rule"})
        self.assertEqual([i["level"] for i in issues], ["warning"])
        self.assertIn("calculated", issues[0]["msg"])

    def test_dates_are_converted_day_first_by_code(self):
        self.assertEqual(parse_printed_date("11.03.2023"), date(2023, 3, 11))     # model once said 3 Nov
        self.assertEqual(parse_printed_date("31 01 1971"), date(1971, 1, 31))
        self.assertEqual(parse_printed_date("01. 04. 1981"), date(1981, 4, 1))
        self.assertEqual(parse_printed_date("5 septembre 2026"), date(2026, 9, 5))
        self.assertEqual(parse_printed_date("17 Mar 23"), date(2023, 3, 17))
        self.assertEqual(parse_printed_date("28/JAN/2023"), date(2023, 1, 28))    # IELTS form; once dropped
        self.assertEqual(parse_printed_date("5-Sep-26"), date(2026, 9, 5))
        self.assertEqual(parse_printed_date("02 Okt 87", birth=True), date(1987, 10, 2))
        self.assertIsNone(parse_printed_date("not visible"))

    def test_mrz_check_digits(self):
        self.assertEqual(mrz_check_digit("L898902C3"), "6")                       # ICAO 9303 example
        mrz = "P<SRBVELIMIROVIC<<KRSTO<<<<<<<<<<<<<<<<<<<<<\n3913471833SRB7408155M25081201508974903784<52"
        self.assertEqual(parse_mrz(mrz), {"id_number": "391347183", "date_of_birth": "1974-08-15",
                                          "expiry_date": "2025-08-12", "sex": "M"})
        broken = mrz.replace("2508120", "2503200")                                 # misread, check digit fails
        self.assertNotIn("expiry_date", parse_mrz(broken))

    def test_wrong_printed_expiry_is_corrected_from_a_verified_mrz(self):
        answer = {"readable": True, "document_kind": "identity_document",
                  "worker_name": {"value": "Krsto Velimirovic", "confidence": "high"},
                  "certificate_type": {"value": "other", "confidence": "high"},
                  "issue_date": {"value": "12.08.2015", "confidence": "high"},
                  "expiry_date": {"value": "20.03.2025", "confidence": "high"},        # misread under glare
                  "date_of_birth": {"value": "15.08.1974", "confidence": "high"},
                  "mrz": "P<SRBVELIMIROVIC<<KRSTO<<<<<<<<<<<<<<<<<<<<<\n3913471833SRB7408155M25081201508974903784<52"}
        ex = parse_response(json.dumps(answer))
        self.assertEqual(ex.fields["expiry_date"], "2025-08-12")
        self.assertEqual(ex.confidences["expiry_date"], "low")                     # a person checks it
        self.assertEqual(ex.mrz_checks["expiry_date"], "corrected")
        self.assertEqual(ex.mrz_checks["date_of_birth"], "match")
        self.assertEqual(ex.confidences["date_of_birth"], "high")

    def test_status_requires_confirmation(self):
        self.assertEqual(status(False, FUTURE), "needs_review")
        self.assertEqual(status(True, FUTURE), "valid")
        self.assertEqual(status(True, "2020-01-01"), "expired")

    def test_low_confidence_is_a_warning(self):
        issues = validate({"worker_name": "Jane Doe", "certificate_type": "first_aid", "issue_date": "2025-01-01",
                           "expiry_date": FUTURE}, ["Jane Doe"], confidences={"expiry_date": "low"})
        self.assertEqual([i["level"] for i in issues], ["warning"])


if __name__ == "__main__":
    unittest.main()
