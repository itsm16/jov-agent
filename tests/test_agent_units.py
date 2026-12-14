import unittest
from unittest.mock import patch

from agent.analysis import (
    analyze_postings,
    fallback_brief,
    select_top_postings,
)
from agent.models import ClarityAssessment
from agent.nodes import (
    _fallback_clarity,
    assess_clarity,
    clarify,
    route_after_assess,
)
from agent.render import compose_postings_brief, render_brief, render_postings
from agent.state import merge_postings
from agent.tools import fake_search_jobs


class MergePostingsTests(unittest.TestCase):
    def test_deduplicates_by_id(self):
        left = [{"id": "1", "title": "Data Analyst"}]
        right = [{"id": "1", "title": "Data Analyst"}, {"id": "2", "title": "BI Analyst"}]
        self.assertEqual(len(merge_postings(left, right)), 2)

    def test_deduplicates_by_fingerprint(self):
        left = [{"title": "Data Analyst", "company": "A", "location": "X"}]
        right = [{"title": "data analyst", "company": "a", "location": "x"}]
        self.assertEqual(len(merge_postings(left, right)), 1)


class AnalysisTests(unittest.TestCase):
    def setUp(self):
        self.postings = [
            {
                "id": "1",
                "title": "Senior Data Analyst",
                "company": "A",
                "location": "Bangalore",
                "description": "SQL Python Tableau",
                "salary_min": 1_000_000,
                "salary_max": 1_400_000,
                "salary_is_predicted": False,
                "currency": "INR",
            },
            {
                "id": "2",
                "title": "Data Analyst",
                "company": "B",
                "location": "Bangalore",
                "description": "SQL Excel Power BI",
                "salary_min": 800_000,
                "salary_max": 1_000_000,
                "salary_is_predicted": False,
                "currency": "INR",
            },
            {
                "id": "3",
                "title": "Junior Data Analyst",
                "company": "C",
                "location": "Bangalore",
                "description": "Excel SQL",
                "salary_min": None,
                "salary_max": None,
                "salary_is_predicted": False,
                "currency": None,
            },
            {
                "id": "4",
                "title": "BI Analyst",
                "company": "D",
                "location": "Bangalore",
                "description": "SQL Power BI",
                "salary_min": 900_000,
                "salary_max": 1_100_000,
                "salary_is_predicted": True,
                "currency": "INR",
            },
            {
                "id": "5",
                "title": "Analytics Engineer",
                "company": "E",
                "location": "Bangalore",
                "description": "SQL Python dbt Airflow",
                "salary_min": 1_200_000,
                "salary_max": 1_600_000,
                "salary_is_predicted": False,
                "currency": "INR",
            },
        ]

    def test_salary_excludes_predicted(self):
        analysis = analyze_postings(self.postings, broadened=False, errors=[])
        self.assertEqual(analysis.salary.sample_size, 3)
        self.assertEqual(analysis.salary.predicted_excluded, 1)
        self.assertEqual(analysis.salary.currency, "INR")
        self.assertAlmostEqual(analysis.salary.median, 1_200_000)

    def test_skills_are_counted_once_per_posting(self):
        analysis = analyze_postings(self.postings, broadened=False, errors=[])
        skills = {item.skill: item.count for item in analysis.top_skills}
        self.assertEqual(skills["SQL"], 5)
        self.assertEqual(skills["Excel"], 2)

    def test_demand_and_caveats(self):
        analysis = analyze_postings(self.postings, broadened=True, errors=[])
        self.assertEqual(analysis.demand, "Moderate")
        self.assertEqual(analysis.confidence, "Medium")
        joined = " ".join(analysis.caveats).lower()
        self.assertIn("predicted salary", joined)
        self.assertIn("broadened", joined)


class BriefTests(unittest.TestCase):
    def test_fallback_brief_uses_analysis(self):
        postings = fake_search_jobs("Data Analyst", "Bangalore", "in")
        analysis = analyze_postings(postings, broadened=False, errors=[])
        top = select_top_postings(postings)
        brief = fallback_brief(analysis, top, "Data Analyst", "Bangalore")
        self.assertIn("Data Analyst", brief.title)
        self.assertTrue(brief.evidence)
        rendered = render_brief(brief, analysis, postings)
        self.assertIn("## Salary", rendered)
        self.assertNotIn("| # | Title", rendered)
        self.assertNotIn("All 20 openings", rendered)

        postings_markdown = render_postings(postings)
        self.assertIn(f"# All {len(postings)} openings", postings_markdown)
        self.assertEqual(
            postings_markdown.count("](https://example.com/jobs/"),
            len(postings) * 2,
        )

        combined = compose_postings_brief(postings, rendered)
        self.assertTrue(combined.startswith(f"# All {len(postings)} openings"))
        self.assertIn("---", combined)
        self.assertIn("## Salary", combined)


class ClarityTests(unittest.TestCase):
    def test_offline_fallback_asks_for_missing_location(self):
        clarity = _fallback_clarity(
            {"request": "Engineer", "preferences": {}}
        )
        self.assertFalse(clarity.clear)
        self.assertTrue(clarity.questions)

    def test_offline_fallback_uses_saved_preferences(self):
        clarity = _fallback_clarity(
            {
                "request": "Engineer, Texas",
                "preferences": {"country": "us"},
            }
        )
        self.assertTrue(clarity.clear)
        self.assertEqual(clarity.country, "us")

    def test_model_decision_routes_to_clarify_even_without_questions(self):
        model_result = ClarityAssessment(
            clear=False,
            role="Engineer",
            location="Texas",
            country="us",
            questions=[],
        )
        with patch("agent.nodes.is_llm_configured", return_value=True), patch(
            "agent.nodes.structured_invoke",
            return_value=model_result,
        ):
            result = assess_clarity(
                {"request": "Engineer, Texas", "preferences": {}}
            )
        clarity = result["clarity"]
        self.assertFalse(clarity["clear"])
        self.assertEqual(clarity["questions"], [])
        self.assertEqual(
            route_after_assess({"clarity": clarity, "clarification_rounds": 0}),
            "clarify",
        )

    def test_clarify_uses_generic_question_when_model_gives_none(self):
        with patch("agent.nodes.interrupt") as interrupt:
            interrupt.return_value = {"note": "answer"}
            result = clarify(
                {
                    "request": "Engineer, Texas",
                    "clarity": {"clear": False, "questions": []},
                }
            )
        payload = interrupt.call_args.args[0]
        self.assertTrue(payload["questions"])
        self.assertIn("Which specific role", payload["questions"][0])
        self.assertEqual(result["clarification_rounds"], 1)

    def test_answers_can_make_broad_request_clear(self):
        model_result = ClarityAssessment(
            clear=True,
            role="Software Engineer",
            location="Austin",
            country="us",
            questions=[],
        )
        with patch("agent.nodes.is_llm_configured", return_value=True), patch(
            "agent.nodes.structured_invoke",
            return_value=model_result,
        ):
            result = assess_clarity(
                {
                    "request": "Engineer, Texas",
                    "preferences": {},
                    "answers": {"Which role?": "Software Engineer"},
                }
            )
        self.assertTrue(result["clarity"]["clear"])
        self.assertEqual(result["clarity"]["questions"], [])


if __name__ == "__main__":
    unittest.main()
