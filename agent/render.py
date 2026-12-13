from agent.analysis import format_money, salary_summary
from agent.models import MarketAnalysis, MarketBrief


def _cell(value: object) -> str:
    return str(value or "").replace("|", "/").replace("\n", " ").strip()


def _posting_salary(posting: dict) -> str:
    low = posting.get("salary_min")
    high = posting.get("salary_max")
    currency = posting.get("currency") or "UNKNOWN"
    if low is None and high is None:
        return "not listed"
    if posting.get("salary_is_predicted"):
        return "predicted only"
    if low is not None and high is not None:
        return f"{format_money(low, currency)}–{format_money(high, currency)}"
    return format_money(low if low is not None else high, currency)


def render_brief(
    brief: MarketBrief,
    analysis: MarketAnalysis,
    postings: list[dict],
) -> str:
    by_id = {posting.get("id"): posting for posting in postings}
    caveats = list(dict.fromkeys([*brief.caveats, *analysis.caveats]))
    evidence = []
    for posting_id in brief.evidence:
        posting = by_id.get(posting_id)
        if posting:
            evidence.append(
                f"{posting_id} — {posting.get('title', 'Untitled')} "
                f"at {posting.get('company', 'Unknown')}"
            )
        elif posting_id:
            evidence.append(posting_id)

    lines = [
        f"# {brief.title}",
        "",
        brief.summary,
        "",
        "## Snapshot",
        "",
        f"- Postings analysed: **{analysis.unique_postings}**",
        f"- Salary: **{salary_summary(analysis.salary)}**",
        f"- Demand: **{analysis.demand}**",
        f"- Confidence: **{analysis.confidence}**",
        f"- Outlook: **{analysis.outlook}**",
        "",
        "## Salary",
        "",
        brief.salary,
        "",
        "## Skills",
        "",
    ]
    if brief.skills:
        lines.extend(f"- {skill}" for skill in brief.skills)
    else:
        lines.append("- No recurring skills detected.")

    lines.extend(["", "## Recommendations", ""])
    lines.extend(f"- {item}" for item in brief.recommendations)

    lines.extend(["", "## Caveats", ""])
    lines.extend(f"- {item}" for item in caveats)

    listed = min(8, len(postings))
    heading = (
        f"## Top {listed} of {len(postings)} postings" if postings else "## Top postings"
    )
    lines.extend(
        [
            "",
            heading,
            "",
            "| Title | Company | Location | Salary |",
            "|---|---|---|---|",
        ]
    )
    for posting in postings[:listed]:
        lines.append(
            "| "
            + " | ".join(
                [
                    _cell(posting.get("title")),
                    _cell(posting.get("company")),
                    _cell(posting.get("location")),
                    _cell(_posting_salary(posting)),
                ]
            )
            + " |"
        )
    if not postings:
        lines.append("| No postings found | - | - | - |")

    lines.extend(["", "## Evidence", ""])
    if evidence:
        lines.extend(f"- {item}" for item in evidence)
    else:
        lines.append("- No evidence postings available.")

    return "\n".join(lines).strip() + "\n"
