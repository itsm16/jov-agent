import os
import unittest

from fastapi.testclient import TestClient

os.environ["NIM_KEY"] = ""
os.environ["JOBS_SOURCE"] = "fake"
os.environ["ADZUNA_APP_ID"] = ""
os.environ["ADZUNA_APP_KEY"] = ""
os.environ.pop("ADZUNA_KEY", None)

from main import app  # noqa: E402


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.user_id = f"test-{self._testMethodName}"

    def _start(self, request: str, *, auto_approve: bool):
        return self.client.post(
            "/api/runs",
            json={
                "user_id": self.user_id,
                "request": request,
                "auto_approve": auto_approve,
            },
        )

    def test_clear_request_completes(self):
        response = self._start(
            "Data Analyst, Bangalore",
            auto_approve=True,
        )
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["status"], "complete")
        self.assertTrue(body["result"]["brief_markdown"])
        self.assertNotIn("| # | Title", body["result"]["brief_markdown"])
        self.assertGreater(body["result"]["stats"]["unique_postings"], 0)
        postings = body["result"]["postings"]
        self.assertEqual(len(postings), body["result"]["stats"]["unique_postings"])
        self.assertTrue(all(posting["id"] for posting in postings))
        self.assertTrue(all(posting["title"] for posting in postings))
        self.assertTrue(all(posting["redirect_url"] for posting in postings))
        self.assertEqual(body["errors"], [])

    def test_vague_request_pauses_for_clarification(self):
        response = self._start("engineer", auto_approve=True)
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["status"], "paused")
        self.assertEqual(body["interrupt"]["kind"], "clarification")
        self.assertTrue(body["interrupt"]["questions"])

    def test_plan_approval_and_resume(self):
        response = self._start(
            "Data Analyst, Bangalore",
            auto_approve=False,
        )
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["status"], "paused")
        self.assertEqual(body["interrupt"]["kind"], "plan_approval")
        thread_id = body["thread_id"]

        resumed = self.client.post(
            f"/api/runs/{thread_id}/resume",
            json={"resume": {"approved": True, "feedback": ""}},
        )
        self.assertEqual(resumed.status_code, 200)
        resumed_body = resumed.json()
        self.assertEqual(resumed_body["status"], "complete")
        self.assertTrue(resumed_body["result"]["brief_markdown"])

    def test_plan_rejection_replans_then_approves(self):
        response = self._start(
            "Data Analyst, Bangalore",
            auto_approve=False,
        )
        thread_id = response.json()["thread_id"]

        rejected = self.client.post(
            f"/api/runs/{thread_id}/resume",
            json={
                "resume": {
                    "approved": False,
                    "feedback": "Use a wider date window.",
                }
            },
        )
        self.assertEqual(rejected.status_code, 200)
        rejected_body = rejected.json()
        self.assertEqual(rejected_body["status"], "paused")
        self.assertEqual(rejected_body["interrupt"]["kind"], "plan_approval")

        approved = self.client.post(
            f"/api/runs/{thread_id}/resume",
            json={"resume": {"approved": True, "feedback": ""}},
        )
        self.assertEqual(approved.status_code, 200)
        self.assertEqual(approved.json()["status"], "complete")

    def test_get_paused_run(self):
        response = self._start("engineer", auto_approve=True)
        thread_id = response.json()["thread_id"]
        fetched = self.client.get(f"/api/runs/{thread_id}")
        self.assertEqual(fetched.status_code, 200)
        self.assertEqual(fetched.json()["status"], "paused")
        self.assertEqual(
            fetched.json()["interrupt"]["kind"],
            "clarification",
        )

    def test_get_completed_run(self):
        response = self._start(
            "Data Analyst, Bangalore",
            auto_approve=True,
        )
        thread_id = response.json()["thread_id"]
        fetched = self.client.get(f"/api/runs/{thread_id}")
        self.assertEqual(fetched.status_code, 200)
        self.assertEqual(fetched.json()["status"], "complete")
        self.assertTrue(fetched.json()["result"]["brief_markdown"])

    def test_unknown_thread_returns_404(self):
        fetched = self.client.get("/api/runs/does-not-exist")
        self.assertEqual(fetched.status_code, 404)

        resumed = self.client.post(
            "/api/runs/does-not-exist/resume",
            json={"resume": {"approved": True}},
        )
        self.assertEqual(resumed.status_code, 404)

    def test_completed_thread_cannot_resume(self):
        response = self._start(
            "Data Analyst, Bangalore",
            auto_approve=True,
        )
        thread_id = response.json()["thread_id"]
        resumed = self.client.post(
            f"/api/runs/{thread_id}/resume",
            json={"resume": {"approved": True}},
        )
        self.assertEqual(resumed.status_code, 409)

    def test_health_reports_configuration(self):
        response = self.client.get("/api/health")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["status"], "ok")
        self.assertFalse(body["model_configured"])
        self.assertEqual(body["jobs_mode"], "fake")
        self.assertFalse(body["adzuna_configured"])

    def test_invalid_request_is_rejected(self):
        response = self.client.post(
            "/api/runs",
            json={"request": "x"},
        )
        self.assertEqual(response.status_code, 422)

    def test_secrets_are_not_returned(self):
        response = self._start(
            "Data Analyst, Bangalore",
            auto_approve=True,
        )
        text = response.text.lower()
        self.assertNotIn("app_key", text)
        self.assertNotIn("nim_key=", text)


if __name__ == "__main__":
    unittest.main()
