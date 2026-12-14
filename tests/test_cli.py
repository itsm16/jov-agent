import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from agent.nodes import fetch_postings, route_after_fetch
from agent.tools import fake_search_jobs
from cli.log import RunLog
from cli.main import _save_run_artifacts


def _state(target: int) -> dict:
    return {
        "request": "Data Analyst, Bangalore",
        "target_postings": target,
        "plan": {
            "titles": ["Data Analyst"],
            "location": "Bangalore",
            "country": "in",
            "max_days_old": 30,
            "results_per_page": 20,
        },
    }


class PostingTargetTests(unittest.TestCase):
    def test_fake_target_20_uses_one_page(self):
        with patch.dict(
            os.environ,
            {"NIM_KEY": "", "JOBS_SOURCE": "fake"},
            clear=False,
        ):
            result = fetch_postings(_state(20))
        self.assertEqual(len(result["postings"]), 20)
        self.assertEqual(len(result["attempts"]), 1)
        self.assertEqual(result["attempts"][0]["args"]["page"], 1)
        self.assertEqual(result["attempts"][0]["args"]["results_per_page"], 20)

    def test_fake_target_200_uses_four_pages(self):
        with patch.dict(
            os.environ,
            {"NIM_KEY": "", "JOBS_SOURCE": "fake"},
            clear=False,
        ):
            result = fetch_postings(_state(200))
        self.assertEqual(len(result["postings"]), 200)
        self.assertEqual(len(result["attempts"]), 4)
        self.assertEqual(
            [item["args"]["page"] for item in result["attempts"]],
            [1, 2, 3, 4],
        )
        self.assertTrue(
            all(
                item["args"]["results_per_page"] == 50
                for item in result["attempts"]
            )
        )

    def test_adzuna_target_200_increases_call_cap(self):
        def fake_adzuna(**kwargs):
            return fake_search_jobs(
                kwargs["what"],
                kwargs["where"],
                kwargs["country"],
                kwargs.get("max_days_old", 30),
                kwargs.get("results_per_page", 20),
                kwargs.get("page", 1),
            )

        with patch.dict(
            os.environ,
            {
                "NIM_KEY": "",
                "JOBS_SOURCE": "adzuna",
                "ADZUNA_MAX_CALLS_PER_RUN": "2",
            },
            clear=False,
        ), patch(
            "agent.tools.adzuna_search_jobs",
            side_effect=fake_adzuna,
        ) as adzuna_mock:
            result = fetch_postings(_state(200))

        self.assertEqual(len(result["postings"]), 200)
        self.assertEqual(len(result["attempts"]), 4)
        self.assertEqual(adzuna_mock.call_count, 4)
        self.assertEqual(
            [item["args"]["page"] for item in result["attempts"]],
            [1, 2, 3, 4],
        )

    def test_large_target_skips_broaden(self):
        self.assertEqual(
            route_after_fetch(
                {
                    "postings": [],
                    "broaden_rounds": 0,
                    "target_postings": 200,
                }
            ),
            "analyze_postings",
        )


class RunLogTests(unittest.TestCase):
    def test_save_run_artifacts(self):
        result = {
            "answers": {"Which role?": "Data Analyst"},
            "plan": {"titles": ["Data Analyst"]},
            "brief": {"title": "Brief"},
            "brief_markdown": "# Brief\n",
            "attempts": [{"tool": "search_jobs"}],
            "postings": [
                {
                    "id": "1",
                    "title": "Data Analyst",
                    "company": "Example",
                    "location": "Bangalore",
                }
            ],
            "broaden_rounds": 0,
            "run_notes": ["done"],
            "errors": [],
        }
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "sample"
            with redirect_stdout(io.StringIO()):
                _save_run_artifacts(
                    str(target),
                    request="Data Analyst, Bangalore",
                    result=result,
                    thread_id="test-thread",
                    target_postings=20,
                    auto_approve=True,
                    log=RunLog(None),
                )
            self.assertTrue((target / "request.txt").exists())
            self.assertTrue((target / "questions.json").exists())
            self.assertTrue((target / "plan.json").exists())
            self.assertTrue((target / "brief.json").exists())
            self.assertTrue((target / "brief.md").exists())
            self.assertTrue((target / "postings.json").exists())
            self.assertTrue((target / "meta.json").exists())
            questions = (target / "questions.json").read_text(encoding="utf-8")
            self.assertIn("Which role?", questions)
            postings = json.loads(
                (target / "postings.json").read_text(encoding="utf-8")
            )
            self.assertEqual(postings[0]["id"], "1")
            self.assertEqual(postings[0]["title"], "Data Analyst")
            brief_markdown = (target / "brief.md").read_text(encoding="utf-8")
            self.assertTrue(brief_markdown.startswith("# All 1 openings"))
            self.assertIn("# Brief", brief_markdown)

    def test_log_file_creates_parents_and_appends(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "nested" / "run.log"
            with redirect_stdout(io.StringIO()):
                log = RunLog(str(path))
                log.echo("first run")
                log.close()

                log = RunLog(str(path))
                log.echo("second run")
                log.close()

            text = path.read_text(encoding="utf-8")
            self.assertIn("first run", text)
            self.assertIn("second run", text)
            self.assertGreaterEqual(text.count("===== RUN"), 2)

    def test_log_redacts_secrets(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "run.log"
            with patch.dict(
                os.environ,
                {"NIM_KEY": "super-secret-key"},
                clear=False,
            ), redirect_stdout(io.StringIO()):
                log = RunLog(str(path))
                log.echo("key=super-secret-key")
                log.event("secret", {"value": "super-secret-key"})
                log.close()

            text = path.read_text(encoding="utf-8")
            self.assertNotIn("super-secret-key", text)
            self.assertIn("[REDACTED]", text)

    def test_log_is_opt_in(self):
        with redirect_stdout(io.StringIO()):
            log = RunLog(None)
            log.echo("terminal only")
        self.assertFalse(log.enabled)


if __name__ == "__main__":
    unittest.main()
