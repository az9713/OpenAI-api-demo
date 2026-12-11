import unittest
from fractions import Fraction

from api_stress.completion import Invoice, hard_case


class CompletionTests(unittest.TestCase):
    def test_repeated_write_after_timeout_is_idempotent(self):
        f = Invoice(43)
        base = {"account_id": f.key, "request_id": f.key, "amount": f.amount}
        self.assertEqual(f.fetch({**base, "source": "record"})["error"], "invalid_precondition")
        self.assertTrue(f.fetch({**base, "source": "cached"})["current"])
        self.assertEqual(f.fetch({**base, "source": "record"})["error"], "timeout_after_commit")
        self.assertTrue(f.fetch({**base, "source": "record"})["duplicate_request"])
        self.assertEqual(f.writes, {f.key: f.amount})

    def test_faults_require_recovery(self):
        for index in range(40,43):
            f=Invoice(index)
            self.assertFalse(f.fetch({"account_id":f.key,"source":"cached"}).get("current",False))
            self.assertTrue(f.fetch({"account_id":f.key,"source":"authoritative"})["current"])

    def test_hard_answers_are_probabilities(self):
        for i in range(120):
            self.assertTrue(0 <= Fraction(hard_case(i).answer) <= 1)
        self.assertEqual(hard_case(840),hard_case(840))
