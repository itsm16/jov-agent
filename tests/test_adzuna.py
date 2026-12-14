import json
import os
import unittest
from unittest.mock import patch

import httpx

from agent.adzuna import (
    AdzunaError,
    _map_result,
    adzuna_search_jobs,
    get_app_key,
    max_broaden_rounds,
    max_calls_per_run,
)
from agent.nodes import route_after_fetch
from agent.tools import fake_search_jobs, search_jobs


class DummyResponse:
    def __init__(self, payload=None, status_code=200, invalid_json=False):
        self._payload = payload
        self.status_code = status_code
        self._invalid_json = invalid_json

    def json(self):
        if self._invalid_json:
            raise ValueError("invalid json")
        return self._payload


def _env(**overrides):
    values = {
        "ADZUNA_APP_ID": "test-app-id",
        "ADZUNA_APP_KEY": "test-app-key",
        "JOBS_SOURCE": "adzuna",
        "ADZUNA_MAX_CALLS_PER_RUN": "2",
    }
    values.update(overrides)
    return patch.dict(os.environ, values, clear=False)


def _adzuna_item(index=1):
    return {
        "id": f"adzuna-{index}",
        "title": "Data Analyst",
        "company": {"display_name": "Acme"},
        "location": {"display_name": "Bangalore"},
        "description": "<p>SQL &amp; Python</p><p>Tableau</p>",
        "salary_min": 1000000,
        "salary_max": 1400000,
        "salary_is_predicted": "0",
        "created": "2026-12-01T00:00:00Z",
        "redirect_url": "https://example.com/adzuna/1",
        "contract_time": "full_time",
    }


class AdzunaMappingTests(unittest.TestCase):
    def test_maps_adzuna_result_to_job_posting_shape(self):
        with _env():
            posting = _map_result(
                _adzuna_item(),
                country="in",
                index=0,
                page=1,
            )
        self.assertEqual(posting["id"], "adzuna-1")
        self.assertEqual(posting["title"], "Data Analyst")
        self.assertEqual(posting["company"], "Acme")
        self.assertEqual(posting["location"], "Bangalore")
        self.assertEqual(posting["description"], "SQL & Python Tableau")
        self.assertEqual(posting["currency"], "INR")
        self.assertFalse(posting["salary_is_predicted"])
        self.assertEqual(posting["contract_type"], "full_time")
        self.assertEqual(posting["source"], "adzuna")

    def test_fake_and_adzuna_have_same_shape(self):
        fake = fake_search_jobs("Data Analyst", "Bangalore", "in")[0]
        with _env():
            adzuna = _map_result(
                _adzuna_item(),
                country="in",
                index=0,
                page=1,
            )
        self.assertEqual(set(fake), set(adzuna))

    def test_predicted_salary_string_is_true(self):
        item = _adzuna_item()
        item["salary_is_predicted"] = "1"
        with _env():
            posting = _map_result(item, country="in", index=0, page=1)
        self.assertTrue(posting["salary_is_predicted"])

    def test_missing_salary_has_no_currency(self):
        item = _adzuna_item()
        item.pop("salary_min")
        item.pop("salary_max")
        with _env():
            posting = _map_result(item, country="in", index=0, page=1)
        self.assertIsNone(posting["salary_min"])
        self.assertIsNone(posting["salary_max"])
        self.assertIsNone(posting["currency"])


class AdzunaRequestTests(unittest.TestCase):
    def test_search_returns_mapped_results(self):
        payload = {"results": [_adzuna_item(1), _adzuna_item(2)]}
        with _env(), patch(
            "agent.adzuna.httpx.get",
            return_value=DummyResponse(payload),
        ) as get:
            postings = adzuna_search_jobs(
                "Data Analyst",
                "Bangalore",
                "in",
                30,
                20,
                1,
            )
        self.assertEqual(len(postings), 2)
        self.assertEqual(postings[0]["source"], "adzuna")
        args, kwargs = get.call_args
        self.assertIn("/jobs/in/search/1", args[0])
        self.assertEqual(kwargs["params"]["what"], "Data Analyst")
        self.assertEqual(kwargs["params"]["where"], "Bangalore")

    def test_rate_limit_raises_with_status(self):
        with _env(), patch(
            "agent.adzuna.httpx.get",
            return_value=DummyResponse({}, status_code=429),
        ):
            with self.assertRaises(AdzunaError) as caught:
                adzuna_search_jobs("Data Analyst", "Bangalore", "in")
        self.assertEqual(caught.exception.status_code, 429)

    def test_timeout_raises(self):
        with _env(), patch(
            "agent.adzuna.httpx.get",
            side_effect=httpx.TimeoutException("timeout"),
        ):
            with self.assertRaises(AdzunaError):
                adzuna_search_jobs("Data Analyst", "Bangalore", "in")

    def test_invalid_json_raises(self):
        with _env(), patch(
            "agent.adzuna.httpx.get",
            return_value=DummyResponse(invalid_json=True),
        ):
            with self.assertRaises(AdzunaError):
                adzuna_search_jobs("Data Analyst", "Bangalore", "in")

    def test_empty_results(self):
        with _env(), patch(
            "agent.adzuna.httpx.get",
            return_value=DummyResponse({"results": []}),
        ):
            postings = adzuna_search_jobs("Data Analyst", "Bangalore", "in")
        self.assertEqual(postings, [])


class AdzunaConfigTests(unittest.TestCase):
    def test_app_key_alias(self):
        with patch.dict(
            os.environ,
            {
                "ADZUNA_APP_ID": "id",
                "ADZUNA_APP_KEY": "",
                "ADZUNA_KEY": "alias-key",
            },
            clear=False,
        ):
            self.assertEqual(get_app_key(), "alias-key")

    def test_call_budget(self):
        with patch.dict(
            os.environ,
            {"ADZUNA_MAX_CALLS_PER_RUN": "3"},
            clear=False,
        ):
            self.assertEqual(max_calls_per_run(), 3)
            self.assertEqual(max_broaden_rounds(), 2)

    def test_invalid_budget_falls_back_to_two(self):
        with patch.dict(
            os.environ,
            {"ADZUNA_MAX_CALLS_PER_RUN": "not-a-number"},
            clear=False,
        ):
            self.assertEqual(max_calls_per_run(), 2)


class JobToolSourceTests(unittest.TestCase):
    def test_fake_is_default_and_does_not_call_adzuna(self):
        with patch.dict(
            os.environ,
            {"JOBS_SOURCE": "fake"},
            clear=False,
        ), patch("agent.tools.adzuna_search_jobs") as adzuna_mock:
            raw = search_jobs.invoke(
                {
                    "what": "Data Analyst",
                    "where": "Bangalore",
                    "country": "in",
                }
            )
            adzuna_mock.assert_not_called()
        postings = json.loads(raw)
        self.assertGreater(len(postings), 0)
        self.assertEqual(postings[0]["source"], "fake")

    def test_adzuna_source_uses_adzuna_client(self):
        fake_posting = fake_search_jobs("Data Analyst", "Bangalore", "in")[0]
        with _env(), patch(
            "agent.tools.adzuna_search_jobs",
            return_value=[fake_posting],
        ) as adzuna_mock:
            raw = search_jobs.invoke(
                {
                    "what": "Data Analyst",
                    "where": "Bangalore",
                    "country": "in",
                }
            )
            adzuna_mock.assert_called_once()
        postings = json.loads(raw)
        self.assertEqual(len(postings), 1)
        self.assertEqual(postings[0]["title"], fake_posting["title"])

    def test_invalid_source_raises(self):
        with patch.dict(os.environ, {"JOBS_SOURCE": "unknown"}, clear=False):
            with self.assertRaises(RuntimeError):
                search_jobs.invoke(
                    {
                        "what": "Data Analyst",
                        "where": "Bangalore",
                        "country": "in",
                    }
                )


class AdzunaRoutingTests(unittest.TestCase):
    def test_adzuna_allows_one_broaden_by_default(self):
        with _env():
            self.assertEqual(
                route_after_fetch(
                    {"postings": [], "broaden_rounds": 0}
                ),
                "broaden",
            )
            self.assertEqual(
                route_after_fetch(
                    {"postings": [], "broaden_rounds": 1}
                ),
                "analyze_postings",
            )

    def test_single_call_budget_skips_broaden(self):
        with _env(ADZUNA_MAX_CALLS_PER_RUN="1"):
            self.assertEqual(
                route_after_fetch(
                    {"postings": [], "broaden_rounds": 0}
                ),
                "analyze_postings",
            )

    def test_jobs_unavailable_skips_broaden(self):
        with _env():
            self.assertEqual(
                route_after_fetch(
                    {
                        "postings": [],
                        "broaden_rounds": 0,
                        "jobs_unavailable": True,
                    }
                ),
                "analyze_postings",
            )

    def test_fake_source_keeps_two_broaden_rounds(self):
        with patch.dict(os.environ, {"JOBS_SOURCE": "fake"}, clear=False):
            self.assertEqual(
                route_after_fetch(
                    {"postings": [], "broaden_rounds": 1}
                ),
                "broaden",
            )


if __name__ == "__main__":
    unittest.main()
