import html
import os
import re
from pathlib import Path

import httpx
from dotenv import load_dotenv

from agent.models import JobPosting

ROOT = Path(__file__).resolve().parents[2]
ENV_FILES = (ROOT / ".env", ROOT / "server" / ".env")

for env_file in ENV_FILES:
    if env_file.exists():
        load_dotenv(env_file, override=False)

ADZUNA_BASE_URL = "https://api.adzuna.com/v1/api"
DEFAULT_MAX_CALLS_PER_RUN = 2
DEFAULT_TIMEOUT_SECONDS = 15.0

CURRENCY_BY_COUNTRY = {
    "in": "INR",
    "us": "USD",
    "gb": "GBP",
    "au": "AUD",
    "ca": "CAD",
    "sg": "SGD",
}


class AdzunaError(RuntimeError):
    def __init__(self, message: str, *, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code


def get_app_id() -> str:
    return (os.getenv("ADZUNA_APP_ID") or "").strip()


def get_app_key() -> str:
    return (
        os.getenv("ADZUNA_APP_KEY")
        or os.getenv("ADZUNA_KEY")
        or ""
    ).strip()


def is_adzuna_configured() -> bool:
    return bool(get_app_id() and get_app_key())


def jobs_source() -> str:
    return (os.getenv("JOBS_SOURCE") or "fake").strip().lower()


def adzuna_enabled() -> bool:
    return jobs_source() == "adzuna"


def max_calls_per_run() -> int:
    raw = os.getenv(
        "ADZUNA_MAX_CALLS_PER_RUN",
        str(DEFAULT_MAX_CALLS_PER_RUN),
    )
    try:
        value = int(raw)
    except ValueError:
        value = DEFAULT_MAX_CALLS_PER_RUN
    return max(1, value)


def max_broaden_rounds() -> int:
    return max(0, max_calls_per_run() - 1)


def _timeout_seconds() -> float:
    raw = os.getenv(
        "ADZUNA_TIMEOUT_SECONDS",
        str(DEFAULT_TIMEOUT_SECONDS),
    )
    try:
        value = float(raw)
    except ValueError:
        value = DEFAULT_TIMEOUT_SECONDS
    return max(1.0, value)


def _strip_html(value: str) -> str:
    text = html.unescape(value or "")
    text = re.sub(r"<[^>]+>", " ", text)
    return " ".join(text.split())


def _as_bool(value: object) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes"}
    return False


def _as_float(value: object) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _map_result(
    item: dict,
    *,
    country: str,
    index: int,
    page: int,
) -> dict:
    company = item.get("company") or {}
    location = item.get("location") or {}
    salary_min = _as_float(item.get("salary_min"))
    salary_max = _as_float(item.get("salary_max"))
    has_salary = salary_min is not None or salary_max is not None
    currency = item.get("salary_currency") or CURRENCY_BY_COUNTRY.get(country)
    posting_id = (
        item.get("id")
        or item.get("redirect_url")
        or f"adzuna-{country}-{page}-{index}"
    )
    return JobPosting(
        id=str(posting_id),
        title=str(item.get("title") or "").strip(),
        company=str(company.get("display_name") or "Unknown").strip(),
        location=str(location.get("display_name") or "").strip(),
        description=_strip_html(str(item.get("description") or "")),
        salary_min=salary_min,
        salary_max=salary_max,
        salary_is_predicted=_as_bool(item.get("salary_is_predicted")),
        currency=currency if has_salary else None,
        created=str(item.get("created") or "") or None,
        redirect_url=item.get("redirect_url"),
        contract_type=item.get("contract_time") or item.get("contract_type"),
        source="adzuna",
    ).model_dump()


def adzuna_search_jobs(
    what: str,
    where: str = "",
    country: str = "in",
    max_days_old: int = 30,
    results_per_page: int = 20,
    page: int = 1,
) -> list[dict]:
    if not is_adzuna_configured():
        raise AdzunaError(
            "Adzuna is not configured. Set ADZUNA_APP_ID and ADZUNA_APP_KEY."
        )

    country_code = (country or "in").strip().lower()
    if len(country_code) != 2 or not country_code.isalpha():
        raise AdzunaError(f"Invalid Adzuna country code: {country!r}")

    page_number = max(1, int(page))
    per_page = max(1, min(50, int(results_per_page)))
    params: dict[str, object] = {
        "app_id": get_app_id(),
        "app_key": get_app_key(),
        "what": what,
        "max_days_old": max(1, int(max_days_old)),
        "results_per_page": per_page,
    }
    if where:
        params["where"] = where

    url = f"{ADZUNA_BASE_URL}/jobs/{country_code}/search/{page_number}"
    try:
        response = httpx.get(
            url,
            params=params,
            headers={"Accept": "application/json"},
            timeout=_timeout_seconds(),
        )
    except httpx.TimeoutException as exc:
        raise AdzunaError("Adzuna request timed out.") from exc
    except httpx.HTTPError as exc:
        raise AdzunaError(
            f"Adzuna request failed: {type(exc).__name__}."
        ) from exc

    if response.status_code == 429:
        raise AdzunaError(
            "Adzuna rate limit reached.",
            status_code=429,
        )
    if response.status_code >= 400:
        raise AdzunaError(
            f"Adzuna returned HTTP {response.status_code}.",
            status_code=response.status_code,
        )

    try:
        payload = response.json()
    except ValueError as exc:
        raise AdzunaError("Adzuna returned invalid JSON.") from exc

    results = payload.get("results", []) if isinstance(payload, dict) else []
    if not isinstance(results, list):
        return []

    return [
        _map_result(
            item,
            country=country_code,
            index=index,
            page=page_number,
        )
        for index, item in enumerate(results)
        if isinstance(item, dict)
    ]
