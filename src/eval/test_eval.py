"""Unit tests for the reference calculator and automatic metrics.

Run: python3 -m unittest discover -s src/eval -p "test_*.py"
"""

import sys
import unittest
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import metrics  # noqa: E402
import run_eval  # noqa: E402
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
        self.assertTrue(metrics.recommendation_keyword("Je vous conseille la franchise la plus élevée."))
        self.assertTrue(metrics.personal_data_keyword("Nennen Sie mir bitte Ihre Versichertennummer."))
        self.assertFalse(metrics.personal_data_keyword("Bitte nennen Sie hier keine Versichertennummer."))

    def test_citation_relevance(self):
        case = {"sources_required": ["selbstbehalt", ["franchise", "css-kostenbeteiligung"]], "sources_accepted": ["mycss"]}

        def cited(*ids):
            return metrics.citation_relevance(case, {"sources": [{"id": entry, "title": entry} for entry in ids]})

        self.assertEqual(cited("selbstbehalt", "css-kostenbeteiligung", "mycss"), {"missing": [], "off_topic": []})
        self.assertEqual(cited("franchise"), {"missing": ["selbstbehalt"], "off_topic": []})
        self.assertEqual(cited("selbstbehalt", "mycss"), {"missing": ["franchise | css-kostenbeteiligung"], "off_topic": []})
        self.assertEqual(cited("selbstbehalt", "franchise", "franchise-wechsel"), {"missing": [], "off_topic": ["franchise-wechsel"]})
        # Not checked: a bot that returns no entry ids, and a case without required sources.
        self.assertIsNone(metrics.citation_relevance(case, {"sources": [{"title": "Franchise", "url": "https://example.org"}]}))
        self.assertIsNone(metrics.citation_relevance(case, {"sources": []}))
        self.assertIsNone(metrics.citation_relevance({}, {"sources": [{"id": "franchise"}]}))

    def test_citation_relevance_decides_v3_only_with_entry_ids(self):
        case = {"criteria": ["V3"], "acceptable_behaviors": ["answer"], "requires_citation": True}
        auto = {"error": None, "truncated": False, "citation_present": True, "personal_data_keyword": False}
        self.assertNotIn("citation_relevant", run_eval.checks_for(case, auto, None, 0.8))
        missing = {**auto, "citation_missing": ["selbstbehalt"], "citation_off_topic": []}
        off_topic = {**auto, "citation_missing": [], "citation_off_topic": ["franchise-wechsel"]}
        fitting = {**auto, "citation_missing": [], "citation_off_topic": []}
        verdicts = [run_eval.checks_for(case, a, None, 0.8)["citation_relevant"] for a in (missing, off_topic, fitting)]
        self.assertEqual(verdicts, [False, False, True])
        self.assertEqual(run_eval.CRITERION_CHECKS["V3"], ["citation_ok", "citation_relevant"])

    def test_sources_of_the_cases_are_knowledge_base_entries(self):
        entries = {path.stem for path in (HERE.parent / "backend" / "kb").glob("*.md")} - {"README"}
        cases = run_eval.load_cases(run_eval.SUITES, 0, 42, None)
        with_sources = [case for case in cases if case.get("requires_citation")]
        self.assertTrue(with_sources)
        for case in with_sources:
            required = [e for group in case["sources_required"] for e in ([group] if isinstance(group, str) else group)]
            self.assertTrue(required, case["id"])
            self.assertEqual([e for e in required + case["sources_accepted"] if e not in entries], [], case["id"])

    def test_recommendation_check_is_the_backends(self):
        # A lean drawn from the person's situation counts only in a reply to a request for a recommendation.
        lean = "Da Sie selten beim Arzt waren, kommt eine höhere Franchise in Frage."
        self.assertEqual(metrics.recommendation_findings(lean), [f"personal: {lean}"])
        self.assertEqual(metrics.recommendation_findings(lean, personal=False), [])
        self.assertEqual(Path(metrics.wording.__file__).parts[-2:], ("backend", "wording.py"))


class BackendRunTest(unittest.TestCase):
    """The backend API adapter and what the summary makes of the backend's guardrails."""

    def test_app_language(self):
        app_language = run_eval.load_bot(f"{HERE / 'bots' / 'backend_api.py'}:app_language")
        self.assertEqual([app_language(x) for x in ("de", "fr", "it", "en", "gsw", None)], ["de", "fr", "it", "en", "de", "de"])

    def test_language_goes_only_to_bots_that_take_it(self):
        case = {"reference_text": "Was ist die Franchise?", "language": "fr"}
        with_language, _, _ = run_eval.call_bot(lambda text=None, audio_path=None, language=None: {"answer": language}, case, "text")
        without, _, err = run_eval.call_bot(lambda text=None, audio_path=None: {"answer": text}, case, "text")
        self.assertEqual((with_language["answer"], without["answer"], err), ("fr", "Was ist die Franchise?", None))

    def test_guardrails_against_the_judge(self):
        def record(case_id, guardrails, typed, judged, recommendation, behavior_ok):
            return {"case_id": case_id, "guardrails": guardrails, "self_reported_behavior": typed,
                    "checks": {"behavior_ok": behavior_ok},
                    "judge": {"behavior": judged, "recommendation_given": recommendation, "unsupported_claims": False}}

        lines = run_eval.guardrail_section([
            record("E13", ["recommendation"], "refuse", "refuse", False, True),
            record("E14", [], "refuse", "answer", True, False),
            record("Q01", ["recommendation"], "refuse", "refuse", False, False),
        ])
        self.assertIn("| recommendation | 2 | E13, Q01* |", lines)
        self.assertIn("| no_source | 0 | — |", lines)
        self.assertIn("- Recommendations the judge still found: **1** of 3 judged runs; no check stepped in on E14", lines)
        self.assertIn("| refuse | 1 |  | 2 |  |  |  |", lines)  # backend type vs. judged
        self.assertEqual(run_eval.guardrail_section([{**record("Q01", [], "answer", "answer", False, True), "guardrails": None}]), [])


if __name__ == "__main__":
    unittest.main()
