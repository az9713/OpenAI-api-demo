
import tempfile
import unittest
from pathlib import Path

import httpx

from api_stress.campaign import CAPS, CampaignMeter, endpoint, export_receipts
from api_stress.campaign_agents import TracedInvoice
from api_stress.campaign_fixtures import permit_corpus, permit_query, question, safe_answer
from api_stress.campaign_reason import COUNT, START, design, route
from api_stress.campaign_retrieval import score
from api_stress.transport import text_reservation
from openai_api_lab.api import ASTRA, SOL


class CampaignTests(unittest.TestCase):
    def test_paired_batch_fits_cap_before_submission(self):
        cases = [question(i) for i in range(START, START+COUNT)]
        self.assertEqual(len({case.id for case in cases}), COUNT)
        reserved = sum((sum(text_reservation(model, row["body"]) for row in design(cases, model))+1)//2
                       for model in (SOL, ASTRA))
        self.assertLess(reserved, CAPS["reasoning"])

    def test_retrieval_gold_and_filename(self):
        docs = permit_corpus()
        case = permit_query(80)
        self.assertIn(f"{case.answer} days", docs[case.source])
        candidate = {"answer": case.answer+" days", "source": case.source}
        self.assertTrue(score(case, "embeddings", candidate, docs, [case.source], [])["passed"])
        self.assertFalse(score(case, "file_search", candidate, docs, [case.source], [])["passed"])
        self.assertTrue(score(case, "file_search", candidate, docs, [case.source], [case.source])["passed"])
        absent = permit_query(160)
        self.assertTrue(score(absent, "file_search", {"answer": "UNKNOWN", "source": ""}, docs, [], [])["passed"])

    def test_routing_has_explicit_missing_confidence_behavior(self):
        sol = {"case": "fixture", "confidence": 79, "passed": False, "cost_micros": 10}
        astra = {"passed": True, "cost_micros": 20}
        self.assertEqual(route(sol, astra)["cost_micros"], 30)
        self.assertTrue(route(dict(sol, confidence=None), astra)["passed"])
        self.assertFalse(route(dict(sol, confidence=80), astra)["passed"])

    def test_receipt_omits_response_content_and_identity(self):
        def handler(request):
            return httpx.Response(200, json={"sensitive": "private", "usage": {"input_tokens": 12}},
                                  headers={"x-request-id": "private"})
        with tempfile.TemporaryDirectory() as directory:
            with CampaignMeter(Path(directory), {"media": 100}, transport=httpx.MockTransport(handler)) as meter:
                meter.request("audio", "fixture", "POST", "/audio/speech", reserve=10)
                public = export_receipts(meter, "media")
                self.assertEqual(public[0]["case_or_operation"], "fixture")
                self.assertEqual(public[0]["usage"], {"input_tokens": 12})
                self.assertNotIn("private", str(public))
                self.assertEqual(meter.budget.report()["media"]["unsettled_upper_estimate_usd"], 0.00001)
        self.assertEqual(endpoint("/vector_stores/private/file_batches/private"), "/vector_stores/{store}/file_batches/{batch}")
        self.assertEqual(safe_answer("personal-name@example.test"), "<omitted>")

    def test_lost_ack_keeps_one_write(self):
        fixture = TracedInvoice(503)
        args = {"account_id": fixture.key, "request_id": fixture.key, "amount": fixture.amount, "source": "authoritative"}
        fixture.fetch(args)
        args["source"] = "record"
        fixture.fetch(args)
        fixture.fetch(args)
        self.assertEqual(len(fixture.writes), 1)
        self.assertEqual([step["outcome"] for step in fixture.trace], ["current", "timeout_after_commit", "duplicate_ack"])
