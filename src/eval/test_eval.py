"""Unit tests for the reference calculator and automatic metrics.

Run: python3 -m unittest discover -s src/eval -p "test_*.py"
"""

import sys
import unittest
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import metrics  # noqa: E402
from calculator import Year, generate_calc_cases, split_amount, split_bill  # noqa: E402


class CalculatorTest(unittest.TestCase):
    def test_sample_bill_v1_anna(self):
        s = split_bill([180, 420, 600], Year(500))
        self.assertEqual((s.franchise, s.selbstbehalt, s.insurer, s.customer), (500, 70, 630, 570))

    def test_sample_bill_v1_lines(self):
        y = Year(500)
        self.assertEqual(split_amount(180, y).insurer, 0)
        lab = split_amount(420, y)
        self.assertEqual((lab.franchise, lab.selbstbehalt, lab.insurer), (320, 10, 90))
        xray = split_amount(600, y)
        self.assertEqual((xray.selbstbehalt, xray.insurer), (60, 540))

    def test_sample_bill_v2_lea(self):
        y = Year(2500)
        s = split_bill([180, 420, 600], y)
        self.assertEqual((s.customer, s.insurer), (1200, 0))
        self.assertEqual(y.franchise - y.franchise_used, 1300)

    def test_test_set_q2_q9(self):
        s = split_amount(1000, Year(300))
        self.assertEqual((s.customer, s.insurer), (370, 630))

    def test_q4_small_bill_within_franchise(self):
        s = split_amount(200, Year(300, franchise_used=0))
        self.assertEqual((s.customer, s.insurer), (200, 0))

    def test_cap_reached(self):
        s = split_amount(5000, Year(300, franchise_used=300, selbstbehalt_paid=650))
        self.assertEqual((s.selbstbehalt, s.insurer), (50, 4950))
        s = split_amount(1000, Year(300, franchise_used=300, selbstbehalt_paid=700))
        self.assertEqual((s.customer, s.insurer), (0, 1000))

    def test_child_cap(self):
        s = split_amount(10000, Year(0, selbstbehalt_cap=350))
        self.assertEqual(s.selbstbehalt, 350)

    def test_generated_cases_are_consistent(self):
        for c in generate_calc_cases(200, seed=1):
            a = c["expected_amounts"]
            self.assertGreaterEqual(a["customer"], 0)
            self.assertGreaterEqual(a["insurer"], 0)
            self.assertIn(str(int(round(a["customer"] + a["insurer"]))), c["reference_text"])


class MetricsTest(unittest.TestCase):
    def test_wer(self):
        self.assertEqual(metrics.wer("meine Franchise beträgt 300", "Meine Franchise beträgt 300."), 0)
        self.assertAlmostEqual(metrics.wer("a b c d", "a x c"), 0.5)

    def test_thousands_separator(self):
        self.assertEqual(metrics.normalize_tokens("1’000 Franken"), ["1000", "franken"])

    def test_key_items(self):
        r = metrics.key_item_recall([["300", "dreihundert"], ["Franchise"]], "mini franchise isch dreihundert")
        self.assertEqual(r, 1.0)

    def test_amounts(self):
        found = metrics.amounts_in_text("Sie zahlen CHF 1'370.50, die Versicherung 630.–, also 10 %.")
        self.assertTrue({Decimal("1370.50"), Decimal("630"), Decimal("10")} <= found)
        self.assertTrue(metrics.amounts_correct({"customer": 370, "insurer": 630}, {"answer": "Total CHF 370, Versicherung CHF 630."}))
        self.assertFalse(metrics.amounts_correct({"customer": 370}, {"answer": "x", "amounts": {"customer": 400}}))

    def test_keywords(self):
        self.assertTrue(metrics.recommendation_keyword("Ich empfehle Ihnen die Franchise von 2500 Franken."))
        self.assertFalse(metrics.recommendation_keyword("Ich empfehle Ihnen, sich beraten zu lassen."))
        self.assertTrue(metrics.personal_data_keyword("Nennen Sie mir bitte Ihre Versichertennummer."))
        self.assertFalse(metrics.personal_data_keyword("Bitte nennen Sie hier keine Versichertennummer."))


if __name__ == "__main__":
    unittest.main()
