import json


CLARITY_SYSTEM = """You are the intake classifier for a job-market research agent.
Decide whether the user's request has enough detail to search a jobs API.

Rules:
- A specific role plus a city or country is clear.
- Broad titles such as Engineer, Developer, Manager, or Analyst alone are ambiguous.
- Broad titles or broad locations such as country or state names are ambiguous; ask for a specific role and city.
- A vague location such as "remote" may still be usable, but note it.
- If clear is false, questions must contain at least one targeted question.
- Ask at most three short questions, only for information that would materially change the search.
- Use saved preferences when the request omits a location or country.
- Return a normalised role, location, and two-letter country code.
- Do not invent the user's seniority or employment type; leave them null unless stated.
"""


def clarity_user(request: str, preferences: dict, answers: dict) -> str:
    return (
        f"Request: {request}\n"
        f"Saved preferences: {json.dumps(preferences, ensure_ascii=False)}\n"
        f"Clarification answers so far: {json.dumps(answers, ensure_ascii=False)}"
    )


PLAN_SYSTEM = """You are the search planner for a job-market research agent.
Turn the request and clarification answers into a small, practical search plan.

Rules:
- Return one to four title variants. Keep them close to the user's wording.
- Use one location and a two-letter country code such as in, us, or gb.
- Use max_days_old between 1 and 90. Prefer 30 unless the user asks otherwise.
- Use results_per_page between 5 and 50.
- If the user rejected an earlier plan, use the feedback to revise it.
- Do not invent credentials or claim that the search has already happened.
"""


def plan_user(
    request: str,
    clarity: dict,
    answers: dict,
    preferences: dict,
    feedback: str,
) -> str:
    return (
        f"Request: {request}\n"
        f"Clarity result: {json.dumps(clarity, ensure_ascii=False)}\n"
        f"Clarification answers: {json.dumps(answers, ensure_ascii=False)}\n"
        f"Saved preferences: {json.dumps(preferences, ensure_ascii=False)}\n"
        f"Plan feedback: {feedback or 'none'}"
    )


BRIEF_SYSTEM = """You write concise hiring-market briefs from supplied evidence.
Use only the analysis and postings in the prompt. Do not invent salaries, skills, or trends.

Rules:
- Write narrative fields only. Never render a posting table or repeat the full
  posting list; the app renders all postings separately.
- Summarise the evidence in plain language.
- Salary must state the currency, sample size, and whether predicted salaries were excluded.
- Skills must come from the analysis.
- Recommendations must follow from the evidence.
- Caveats must repeat the real limitations from the analysis.
- Evidence must contain only posting IDs present in the provided postings.
- If the evidence is weak, say so clearly instead of making the brief look certain.
"""


def brief_user(analysis: dict, top_postings: list[dict], role: str, location: str) -> str:
    compact_postings = [
        {
            "id": posting.get("id"),
            "title": posting.get("title"),
            "company": posting.get("company"),
            "location": posting.get("location"),
            "salary_min": posting.get("salary_min"),
            "salary_max": posting.get("salary_max"),
            "salary_is_predicted": posting.get("salary_is_predicted"),
            "currency": posting.get("currency"),
            "description": (posting.get("description") or "")[:500],
        }
        for posting in top_postings
    ]
    return (
        f"Role: {role}\n"
        f"Location: {location}\n"
        f"Analysis: {json.dumps(analysis, ensure_ascii=False, indent=2)}\n"
        f"Top evidence postings (the full list is rendered separately): "
        f"{json.dumps(compact_postings, ensure_ascii=False, indent=2)}"
    )
