import json
from datetime import datetime, timedelta, timezone

from langchain_core.tools import tool

from agent.adzuna import adzuna_search_jobs, jobs_source

SALARY_PROFILES = {
    "in": {"base": 1_200_000, "currency": "INR", "location": "Bengaluru"},
    "us": {"base": 110_000, "currency": "USD", "location": "Austin, TX"},
    "gb": {"base": 65_000, "currency": "GBP", "location": "London"},
    "au": {"base": 105_000, "currency": "AUD", "location": "Sydney"},
    "ca": {"base": 95_000, "currency": "CAD", "location": "Toronto"},
    "sg": {"base": 105_000, "currency": "SGD", "location": "Singapore"},
}


TEMPLATES = [
    {"id": "fake-001", "family": "data", "title": "Senior Data Analyst", "company": "Northstar Retail", "level": 0.6, "skills": ["SQL", "Python", "Tableau", "Excel"], "mode": "hybrid", "days": 2, "contract": "full_time"},
    {"id": "fake-002", "family": "data", "title": "Data Analyst", "company": "BrightCart", "level": 0.3, "skills": ["SQL", "Excel", "Power BI"], "mode": "on-site", "days": 5, "contract": "full_time"},
    {"id": "fake-003", "family": "data", "title": "Business Intelligence Analyst", "company": "FinPeak", "level": 0.4, "skills": ["SQL", "Power BI", "Looker"], "mode": "hybrid", "days": 8, "contract": "full_time"},
    {"id": "fake-004", "family": "data", "title": "Analytics Engineer", "company": "DataForge", "level": 0.6, "skills": ["SQL", "dbt", "Python", "Airflow"], "mode": "remote", "days": 11, "contract": "full_time", "salary": False},
    {"id": "fake-005", "family": "data", "title": "Data Scientist", "company": "Atlas Labs", "level": 0.7, "skills": ["Python", "Machine Learning", "Pandas", "SQL"], "mode": "hybrid", "days": 4, "contract": "full_time"},
    {"id": "fake-006", "family": "data", "title": "Junior Data Analyst", "company": "GreenKart", "level": 0.1, "skills": ["Excel", "SQL", "Power BI"], "mode": "on-site", "days": 13, "contract": "full_time", "predicted": True},
    {"id": "fake-007", "family": "ml", "title": "Machine Learning Engineer", "company": "VectorWorks", "level": 0.7, "skills": ["Python", "PyTorch", "Machine Learning", "AWS"], "mode": "remote", "days": 3, "contract": "full_time"},
    {"id": "fake-008", "family": "ml", "title": "AI Engineer", "company": "NeuronStack", "level": 0.6, "skills": ["Python", "LLM", "LangChain", "RAG"], "mode": "hybrid", "days": 6, "contract": "full_time"},
    {"id": "fake-009", "family": "ml", "title": "Senior ML Engineer", "company": "DeepOrbit", "level": 0.8, "skills": ["Python", "TensorFlow", "Kubernetes", "Machine Learning"], "mode": "remote", "days": 9, "contract": "full_time"},
    {"id": "fake-010", "family": "ml", "title": "NLP Data Scientist", "company": "Helix AI", "level": 0.5, "skills": ["Python", "NLP", "SQL", "Transformers"], "mode": "hybrid", "days": 15, "contract": "full_time"},
    {"id": "fake-011", "family": "software", "title": "Backend Engineer", "company": "CloudMint", "level": 0.5, "skills": ["Python", "FastAPI", "PostgreSQL", "AWS"], "mode": "remote", "days": 1, "contract": "full_time"},
    {"id": "fake-012", "family": "software", "title": "Senior Software Engineer", "company": "Stackline", "level": 0.7, "skills": ["TypeScript", "React", "Node.js"], "mode": "hybrid", "days": 7, "contract": "full_time"},
    {"id": "fake-013", "family": "software", "title": "Platform Engineer", "company": "Runway Systems", "level": 0.6, "skills": ["Kubernetes", "Docker", "AWS", "Terraform"], "mode": "remote", "days": 10, "contract": "full_time"},
    {"id": "fake-014", "family": "software", "title": "Full Stack Developer", "company": "Bluebird", "level": 0.4, "skills": ["React", "TypeScript", "Python"], "mode": "on-site", "days": 14, "contract": "full_time", "predicted": True},
    {"id": "fake-015", "family": "software", "title": "Backend Developer", "company": "Northstar Retail", "level": 0.4, "skills": ["Java", "Spring", "SQL"], "mode": "hybrid", "days": 18, "contract": "full_time"},
    {"id": "fake-016", "family": "software", "title": "Senior Frontend Engineer", "company": "BrightCart", "level": 0.7, "skills": ["React", "TypeScript", "Next.js"], "mode": "remote", "days": 21, "contract": "full_time"},
    {"id": "fake-017", "family": "software", "title": "DevOps Engineer", "company": "FinPeak", "level": 0.5, "skills": ["AWS", "Docker", "Kubernetes", "Linux"], "mode": "on-site", "days": 25, "contract": "contract", "salary": False},
    {"id": "fake-018", "family": "product", "title": "Product Manager", "company": "Northstar Retail", "level": 0.5, "skills": ["Roadmap", "Analytics", "SQL"], "mode": "hybrid", "days": 4, "contract": "full_time"},
    {"id": "fake-019", "family": "product", "title": "Senior Product Manager", "company": "FinPeak", "level": 0.7, "skills": ["Strategy", "Analytics", "Stakeholders"], "mode": "on-site", "days": 12, "contract": "full_time"},
    {"id": "fake-020", "family": "product", "title": "Product Analyst", "company": "BrightCart", "level": 0.3, "skills": ["SQL", "Analytics", "Experimentation"], "mode": "remote", "days": 16, "contract": "full_time"},
    {"id": "fake-021", "family": "product", "title": "Technical Product Manager", "company": "CloudMint", "level": 0.6, "skills": ["APIs", "Roadmap", "Analytics"], "mode": "hybrid", "days": 22, "contract": "full_time"},
    {"id": "fake-022", "family": "product", "title": "Product Owner", "company": "Stackline", "level": 0.4, "skills": ["Agile", "Backlog", "Stakeholders"], "mode": "on-site", "days": 30, "contract": "full_time", "predicted": True},
    {"id": "fake-023", "family": "marketing", "title": "Marketing Manager", "company": "BrightCart", "level": 0.5, "skills": ["SEO", "Analytics", "Content"], "mode": "hybrid", "days": 6, "contract": "full_time"},
    {"id": "fake-024", "family": "marketing", "title": "Growth Marketing Analyst", "company": "GreenKart", "level": 0.3, "skills": ["SQL", "Excel", "Paid Media"], "mode": "remote", "days": 9, "contract": "full_time"},
    {"id": "fake-025", "family": "marketing", "title": "Marketing Analyst", "company": "Atlas Labs", "level": 0.4, "skills": ["SQL", "Tableau", "Campaigns"], "mode": "hybrid", "days": 17, "contract": "full_time"},
    {"id": "fake-026", "family": "marketing", "title": "SEO Specialist", "company": "Northstar Retail", "level": 0.3, "skills": ["SEO", "Content", "Analytics"], "mode": "remote", "days": 24, "contract": "full_time"},
    {"id": "fake-027", "family": "design", "title": "Product Designer", "company": "Atlas Labs", "level": 0.4, "skills": ["Figma", "UX Research", "Prototyping"], "mode": "remote", "days": 5, "contract": "full_time"},
    {"id": "fake-028", "family": "design", "title": "UX Designer", "company": "CloudMint", "level": 0.3, "skills": ["Figma", "User Testing"], "mode": "hybrid", "days": 11, "contract": "full_time"},
    {"id": "fake-029", "family": "design", "title": "Senior Product Designer", "company": "FinPeak", "level": 0.7, "skills": ["Figma", "Design Systems", "UX Research"], "mode": "remote", "days": 19, "contract": "full_time"},
    {"id": "fake-030", "family": "design", "title": "UX Researcher", "company": "BrightCart", "level": 0.4, "skills": ["User Testing", "Interviews", "Analytics"], "mode": "hybrid", "days": 28, "contract": "full_time"},
    {"id": "fake-031", "family": "finance", "title": "Financial Analyst", "company": "FinPeak", "level": 0.3, "skills": ["Excel", "SQL", "Forecasting"], "mode": "on-site", "days": 3, "contract": "full_time"},
    {"id": "fake-032", "family": "finance", "title": "Senior Finance Analyst", "company": "Northstar Retail", "level": 0.6, "skills": ["Excel", "Power BI", "Budgeting"], "mode": "hybrid", "days": 10, "contract": "full_time"},
    {"id": "fake-033", "family": "finance", "title": "FP&A Analyst", "company": "Stackline", "level": 0.4, "skills": ["Excel", "Forecasting", "SQL"], "mode": "hybrid", "days": 20, "contract": "full_time"},
    {"id": "fake-034", "family": "finance", "title": "Finance Business Partner", "company": "CloudMint", "level": 0.7, "skills": ["Budgeting", "Stakeholders", "Excel"], "mode": "on-site", "days": 27, "contract": "full_time"},
    {"id": "fake-035", "family": "generic", "title": "Operations Analyst", "company": "BrightCart", "level": 0.2, "skills": ["Excel", "SQL", "Process Improvement"], "mode": "on-site", "days": 8, "contract": "full_time"},
    {"id": "fake-036", "family": "generic", "title": "Project Manager", "company": "Stackline", "level": 0.4, "skills": ["Planning", "Stakeholders", "Agile"], "mode": "hybrid", "days": 23, "contract": "full_time", "salary": False},
]


def _family(what: str) -> str | None:
    text = what.lower()
    if any(term in text for term in ("machine learning", " ml ", "ai ", "nlp", "data scientist")):
        return "ml"
    if any(term in text for term in ("data", "analyst", "analytics", "business intelligence", " bi ")):
        return "data"
    if any(term in text for term in ("software", "backend", "frontend", "full stack", "engineer", "developer", "platform", "devops")):
        return "software"
    if "product" in text:
        return "product"
    if any(term in text for term in ("marketing", "growth", "seo")):
        return "marketing"
    if any(term in text for term in ("design", "ux", "ui ")):
        return "design"
    if any(term in text for term in ("finance", "financial", "account", "fp&a")):
        return "finance"
    return None


def _salary(template: dict, profile: dict) -> tuple[float, float]:
    scale = 0.8 + template["level"] * 0.7
    low = profile["base"] * scale
    high = low * (1.18 + template["level"] * 0.15)
    rounding = 1_000 if profile["currency"] == "INR" else 500
    return (
        round(low / rounding) * rounding,
        round(high / rounding) * rounding,
    )


def fake_search_jobs(
    what: str,
    where: str = "",
    country: str = "in",
    max_days_old: int = 30,
    results_per_page: int = 20,
    page: int = 1,
) -> list[dict]:
    page_number = max(1, int(page))
    per_page = max(1, int(results_per_page))

    country = (country or "in").lower()
    profile = SALARY_PROFILES.get(country, SALARY_PROFILES["us"])
    location = (where or profile["location"]).strip()
    family = _family(what)
    selected = [item for item in TEMPLATES if item["family"] == family]
    if family is None:
        selected = [item for item in TEMPLATES if item["family"] == "generic"]
    if family not in {"data", "software", "product", "marketing", "design", "finance", "generic"}:
        selected = selected + [item for item in TEMPLATES if item["family"] == "generic"]
    if not selected:
        selected = [item for item in TEMPLATES if item["family"] == "generic"]

    now = datetime.now(timezone.utc)
    postings: list[dict] = []
    for template in selected:
        if template["days"] > max_days_old:
            continue
        amount_min, amount_max = _salary(template, profile)
        has_salary = template.get("salary", True)
        posting = {
            "id": template["id"],
            "title": template["title"],
            "company": template["company"],
            "location": location,
            "description": (
                f"{template['title']} role using {', '.join(template['skills'])}. "
                f"Work mode: {template['mode']}. "
                f"Experience level: {template['level']:.1f}. "
                f"Source: fake Adzuna-shaped data."
            ),
            "salary_min": amount_min if has_salary else None,
            "salary_max": amount_max if has_salary else None,
            "salary_is_predicted": bool(template.get("predicted", False)),
            "currency": profile["currency"] if has_salary else None,
            "created": (now - timedelta(days=template["days"])).isoformat(),
            "redirect_url": f"https://example.com/jobs/{template['id']}",
            "contract_type": template["contract"],
            "source": "fake",
        }
        postings.append(posting)

    if not postings:
        return []

    generated: list[dict] = []
    for offset in range(per_page):
        source = postings[offset % len(postings)]
        posting = dict(source)
        posting_id = (
            source["id"]
            if page_number == 1 and offset < len(postings)
            else f"{source['id']}-p{page_number}-{offset}"
        )
        posting["id"] = posting_id
        posting["redirect_url"] = f"https://example.com/jobs/{posting_id}"
        generated.append(posting)

    return generated


@tool
def search_jobs(
    what: str,
    where: str = "",
    country: str = "in",
    max_days_old: int = 30,
    results_per_page: int = 20,
    page: int = 1,
) -> str:
    """Search job postings for a role and location.

    Args:
        what: Job title or role to search for.
        where: City or region to search in.
        country: Two-letter Adzuna country code such as in, us, or gb.
        max_days_old: Maximum age of postings in days.
        results_per_page: Number of results to return.
        page: Result page number, starting at 1.
    """
    source = jobs_source()
    if source == "adzuna":
        postings = adzuna_search_jobs(
            what=what,
            where=where,
            country=country,
            max_days_old=max_days_old,
            results_per_page=results_per_page,
            page=page,
        )
    elif source == "fake":
        postings = fake_search_jobs(
            what=what,
            where=where,
            country=country,
            max_days_old=max_days_old,
            results_per_page=results_per_page,
            page=page,
        )
    else:
        raise RuntimeError("JOBS_SOURCE must be 'fake' or 'adzuna'.")

    return json.dumps(postings, ensure_ascii=False)
