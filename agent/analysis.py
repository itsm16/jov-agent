import re
import statistics
from collections import Counter

from agent.models import (
    MarketAnalysis,
    MarketBrief,
    SalaryBand,
    SkillCount,
)

CURRENCY_SYMBOLS = {
    "INR": "₹",
    "USD": "$",
    "GBP": "£",
    "EUR": "€",
    "AUD": "A$",
    "CAD": "C$",
    "SGD": "S$",
}

SKILL_ALIASES = {
    "Python": ["python"],
    "SQL": ["sql"],
    "Excel": ["excel"],
    "Power BI": ["power bi", "powerbi"],
    "Tableau": ["tableau"],
    "Looker": ["looker"],
    "dbt": ["dbt"],
    "Airflow": ["airflow"],
    "Pandas": ["pandas"],
    "NumPy": ["numpy"],
    "Machine Learning": ["machine learning", "ml"],
    "NLP": ["nlp", "natural language processing"],
    "LLM": ["llm", "large language model"],
    "LangChain": ["langchain"],
    "RAG": ["rag", "retrieval augmented generation"],
    "PyTorch": ["pytorch"],
    "TensorFlow": ["tensorflow"],
    "Transformers": ["transformers"],
    "AWS": ["aws", "amazon web services"],
    "GCP": ["gcp", "google cloud"],
    "Azure": ["azure"],
    "Docker": ["docker"],
    "Kubernetes": ["kubernetes", "k8s"],
    "Terraform": ["terraform"],
    "React": ["react"],
    "TypeScript": ["typescript"],
    "JavaScript": ["javascript"],
    "Node.js": ["node.js", "nodejs"],
    "Next.js": ["next.js", "nextjs"],
    "Java": ["java"],
    "Spring": ["spring"],
    "FastAPI": ["fastapi"],
    "PostgreSQL": ["postgresql", "postgres"],
    "REST APIs": ["rest api", "rest apis", "apis"],
    "Figma": ["figma"],
    "UX Research": ["ux research", "user research"],
    "User Testing": ["user testing", "usability testing"],
    "Analytics": ["analytics"],
    "SEO": ["seo"],
    "Content": ["content"],
    "Agile": ["agile"],
    "Stakeholders": ["stakeholders", "stakeholder"],
}


def _text(posting: dict) -> str:
    return f"{posting.get('title', '')} {posting.get('description', '')}".lower()


def _contains(text: str, alias: str) -> bool:
    pattern = rf"(?<![a-z0-9]){re.escape(alias.lower())}(?![a-z0-9])"
    return re.search(pattern, text) is not None


def format_money(amount: float | None, currency: str) -> str:
    if amount is None:
        return "n/a"
    symbol = CURRENCY_SYMBOLS.get(currency, currency + " ")
    if currency == "INR":
        return f"{symbol}{amount / 100_000:.1f}L"
    return f"{symbol}{amount:,.0f}"


def _salary_band(postings: list[dict]) -> SalaryBand:
    currencies = Counter(
        posting.get("currency")
        for posting in postings
        if posting.get("currency")
    )
    currency = currencies.most_common(1)[0][0] if currencies else "UNKNOWN"
    values: list[float] = []
    predicted = 0
    for posting in postings:
        if posting.get("salary_is_predicted"):
            predicted += 1
            continue
        if posting.get("currency") and posting.get("currency") != currency:
            continue
        low = posting.get("salary_min")
        high = posting.get("salary_max")
        if low is None and high is None:
            continue
        if low is not None and high is not None:
            values.append((float(low) + float(high)) / 2)
        else:
            values.append(float(low if low is not None else high))

    if not values:
        return SalaryBand(
            currency=currency,
            predicted_excluded=predicted,
            note="No non-predicted salary data was available.",
        )

    return SalaryBand(
        currency=currency,
        min=min(values),
        median=statistics.median(values),
        max=max(values),
        sample_size=len(values),
        predicted_excluded=predicted,
        note=(
            f"Annual pay from {len(values)} non-predicted postings; "
            f"median {format_money(statistics.median(values), currency)}."
        ),
    )


def _skill_counts(postings: list[dict]) -> list[SkillCount]:
    counts: Counter[str] = Counter()
    for posting in postings:
        text = _text(posting)
        for skill, aliases in SKILL_ALIASES.items():
            if any(_contains(text, alias) for alias in aliases):
                counts[skill] += 1
    return [
        SkillCount(skill=skill, count=count)
        for skill, count in counts.most_common(12)
    ]


def _seniority_counts(postings: list[dict]) -> dict[str, int]:
    counts: Counter[str] = Counter()
    for posting in postings:
        title = posting.get("title", "").lower()
        if "principal" in title or "lead" in title:
            label = "Lead/Principal"
        elif "senior" in title or "sr." in title:
            label = "Senior"
        elif "junior" in title or "jr." in title or "intern" in title:
            label = "Junior"
        elif "manager" in title or "head" in title or "director" in title:
            label = "Manager"
        else:
            label = "Mid/Unspecified"
        counts[label] += 1
    return dict(counts)


def _work_mode_counts(postings: list[dict]) -> dict[str, int]:
    counts: Counter[str] = Counter()
    for posting in postings:
        text = _text(posting)
        if "remote" in text:
            label = "Remote"
        elif "hybrid" in text:
            label = "Hybrid"
        elif "on-site" in text or "onsite" in text:
            label = "On-site"
        else:
            label = "Unspecified"
        counts[label] += 1
    return dict(counts)


def analyze_postings(
    postings: list[dict],
    *,
    broadened: bool,
    errors: list[str],
) -> MarketAnalysis:
    unique = len(postings)
    salary = _salary_band(postings)
    skills = _skill_counts(postings)
    seniority = _seniority_counts(postings)
    work_modes = _work_mode_counts(postings)

    if unique >= 12:
        demand = "High"
    elif unique >= 5:
        demand = "Moderate"
    else:
        demand = "Low"

    coverage = salary.sample_size / unique if unique else 0
    if unique >= 12 and coverage >= 0.5 and not errors:
        confidence = "High"
    elif unique >= 5 and salary.sample_size > 0:
        confidence = "Medium"
    else:
        confidence = "Low"

    if demand == "High" and salary.sample_size > 0:
        outlook = "Positive"
    elif demand == "Low":
        outlook = "Cautious"
    else:
        outlook = "Mixed"

    caveats: list[str] = []
    if unique == 0:
        caveats.append("No postings were found; this brief is based on search limitations.")
    if salary.sample_size == 0 and unique:
        caveats.append("No non-predicted salary data was available.")
    if salary.predicted_excluded:
        caveats.append(
            f"{salary.predicted_excluded} predicted salary value(s) were excluded from the band."
        )
    if unique and salary.sample_size < unique:
        caveats.append(
            f"Only {salary.sample_size} of {unique} postings supplied usable salary data."
        )
    currencies = {
        posting.get("currency")
        for posting in postings
        if posting.get("currency")
    }
    if len(currencies) > 1:
        caveats.append("Postings use more than one currency; the band uses the most common one.")
    if broadened:
        caveats.append("The search was broadened after the first fetch returned too few postings.")
    if 0 < unique < 5:
        caveats.append("The sample is small, so treat the market signal as directional.")
    if errors:
        caveats.append(f"{len(errors)} model or tool error(s) occurred during the run.")

    return MarketAnalysis(
        total_postings=unique,
        unique_postings=unique,
        salary=salary,
        top_skills=skills,
        seniority=seniority,
        work_modes=work_modes,
        demand=demand,
        confidence=confidence,
        outlook=outlook,
        caveats=caveats,
    )


def select_top_postings(postings: list[dict], limit: int = 8) -> list[dict]:
    ranked = sorted(
        postings,
        key=lambda posting: (
            posting.get("salary_max") or 0,
            posting.get("salary_min") or 0,
        ),
        reverse=True,
    )
    return ranked[:limit]


def salary_summary(salary: SalaryBand) -> str:
    if salary.sample_size == 0:
        return f"No usable salary band in {salary.currency}."
    return (
        f"{format_money(salary.min, salary.currency)} to "
        f"{format_money(salary.max, salary.currency)}, "
        f"median {format_money(salary.median, salary.currency)} "
        f"(n={salary.sample_size}, {salary.currency})."
    )


def fallback_brief(
    analysis: MarketAnalysis,
    top_postings: list[dict],
    role: str,
    location: str,
) -> MarketBrief:
    skill_text = ", ".join(
        f"{item.skill} ({item.count})" for item in analysis.top_skills[:6]
    ) or "no recurring skills detected"
    salary_text = salary_summary(analysis.salary)
    if analysis.salary.predicted_excluded:
        salary_text += (
            f" Excluded {analysis.salary.predicted_excluded} predicted salary value(s)."
        )
    summary = (
        f"Analysed {analysis.unique_postings} unique postings for {role} in {location}. "
        f"Demand is {analysis.demand.lower()} and the outlook is {analysis.outlook.lower()}. "
        f"The strongest recurring skills are {skill_text}."
    )
    recommendations: list[str] = []
    if analysis.top_skills:
        recommendations.append(
            f"Lead with {analysis.top_skills[0].skill} and the other recurring skills in applications."
        )
    if analysis.salary.sample_size:
        recommendations.append(
            "Use the reported salary band as a negotiation anchor, not as a guaranteed offer."
        )
    else:
        recommendations.append(
            "Run a broader search or ask for salary ranges before relying on pay conclusions."
        )
    if analysis.unique_postings < 5:
        recommendations.append(
            "Check more sources or widen the location because the sample is small."
        )
    recommendations.append(
        "Open the top postings directly to verify requirements and recency."
    )

    return MarketBrief(
        title=f"{role} in {location}: market brief",
        summary=summary,
        salary=salary_text,
        skills=[item.skill for item in analysis.top_skills[:8]],
        demand=analysis.demand,
        outlook=analysis.outlook,
        recommendations=recommendations,
        caveats=analysis.caveats or ["No material caveats identified."],
        evidence=[posting.get("id", "") for posting in top_postings[:3]],
    )
