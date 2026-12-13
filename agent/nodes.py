import json

from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage
from langgraph.runtime import Runtime
from langgraph.types import interrupt

from agent.analysis import (
    analyze_postings,
    fallback_brief,
    salary_summary,
    select_top_postings,
)
from agent.adzuna import adzuna_enabled
from agent.adzuna import max_broaden_rounds as adzuna_max_broaden_rounds
from agent.adzuna import max_calls_per_run as adzuna_max_calls_per_run
from agent.llm import (
    build_llm,
    is_llm_configured,
    structured_invoke,
)
from agent.models import (
    ClarityAssessment,
    JobPosting,
    MarketAnalysis,
    MarketBrief,
    SearchPlan,
    UserPreferences,
)
from agent.prompts import (
    BRIEF_SYSTEM,
    CLARITY_SYSTEM,
    PLAN_SYSTEM,
    brief_user,
    clarity_user,
    plan_user,
)
from agent.render import render_brief
from agent.state import ScoutState
from agent.tools import search_jobs

MAX_CLARIFICATION_ROUNDS = 1
MAX_APPROVAL_ROUNDS = 2
MAX_BROADEN_ROUNDS = 2
MIN_POSTINGS = 5
MAX_TOOL_ROUNDS = 2
MAX_TOOL_CALLS = 4

BROAD_ROLES = {
    "engineer",
    "developer",
    "manager",
    "analyst",
    "designer",
    "scientist",
    "consultant",
}

CURRENCY_BY_COUNTRY = {
    "in": "INR",
    "us": "USD",
    "gb": "GBP",
    "au": "AUD",
    "ca": "CAD",
    "sg": "SGD",
}

COUNTRY_HINTS = {
    "us": (
        "united states",
        "usa",
        "u.s.",
        "texas",
        "california",
        "new york",
        "seattle",
        "boston",
        "chicago",
        "austin",
        "san francisco",
        "los angeles",
        "denver",
        "atlanta",
    ),
    "gb": (
        "united kingdom",
        "uk",
        "london",
        "manchester",
        "edinburgh",
        "england",
        "scotland",
    ),
    "in": (
        "india",
        "bangalore",
        "bengaluru",
        "mumbai",
        "delhi",
        "hyderabad",
        "pune",
        "chennai",
        "gurgaon",
        "noida",
    ),
    "au": ("australia", "sydney", "melbourne", "brisbane"),
    "ca": ("canada", "toronto", "vancouver", "montreal"),
    "sg": ("singapore",),
}


def _infer_country(*texts: str) -> str | None:
    text = " ".join(part for part in texts if part).lower()
    for code, hints in COUNTRY_HINTS.items():
        if any(hint in text for hint in hints):
            return code
    return None


def _split_request(request: str) -> tuple[str, str]:
    parts = [part.strip() for part in request.split(",")]
    role = parts[0] if parts else request.strip()
    location = parts[1] if len(parts) > 1 else ""
    return role, location


def _fallback_clarity(state: ScoutState) -> ClarityAssessment:
    request = state.get("request", "")
    preferences = state.get("preferences", {})
    role, location = _split_request(request)
    if not location:
        location = preferences.get("default_location", "")
    country = (
        _infer_country(request, location)
        or preferences.get("country", "in")
    )
    clear = role.lower() not in BROAD_ROLES and bool(location)

    questions: list[str] = []
    if role.lower() in BROAD_ROLES:
        questions.append(f"Which kind of {role} role do you mean?")
    if not location:
        questions.append("Which city or country should I search?")

    assumptions: list[str] = []
    if not location and preferences.get("default_location"):
        assumptions.append(
            f"Used saved default location: {preferences['default_location']}."
        )

    return ClarityAssessment(
        clear=clear,
        role=role,
        location=location,
        country=country,
        questions=questions[:3],
        assumptions=assumptions,
    )


def _fallback_plan(state: ScoutState) -> SearchPlan:
    clarity = state.get("clarity", {})
    preferences = state.get("preferences", {})
    role = clarity.get("role") or _split_request(state.get("request", ""))[0]
    location = (
        clarity.get("location")
        or preferences.get("default_location")
        or _split_request(state.get("request", ""))[1]
    )
    country = (
        _infer_country(state.get("request", ""), location)
        or clarity.get("country")
        or preferences.get("country", "in")
    )
    return SearchPlan(
        titles=[role or "jobs"],
        location=location or "remote",
        country=country,
        rationale="Fallback plan built from the request and saved preferences.",
    )


def intake(state: ScoutState, runtime: Runtime) -> dict:
    user_id = state.get("user_id") or "demo"
    preferences = UserPreferences()
    loaded = False
    errors: list[str] = []
    if runtime.store is not None:
        try:
            item = runtime.store.get(("scout", user_id), "preferences")
            if item:
                preferences = UserPreferences.model_validate(item.value)
                loaded = True
        except Exception as exc:
            errors.append(f"Could not load preferences: {type(exc).__name__}: {exc}")

    note = (
        "Loaded saved preferences from Store."
        if loaded
        else "No saved preferences; using defaults."
    )
    return {
        "user_id": user_id,
        "preferences": preferences.model_dump(),
        "run_notes": [note],
        "errors": errors,
        "status": "intake",
    }


def assess_clarity(state: ScoutState) -> dict:
    preferences = state.get("preferences", {})
    answers = state.get("answers", {})
    fallback = _fallback_clarity(state)
    if not is_llm_configured():
        return {
            "clarity": fallback.model_dump(),
            "run_notes": ["NIM_KEY missing; used rule-based clarity check."],
        }

    try:
        result = structured_invoke(
            ClarityAssessment,
            [
                ("system", CLARITY_SYSTEM),
                (
                    "human",
                    clarity_user(
                        state.get("request", ""),
                        preferences,
                        answers,
                    ),
                ),
            ],
            max_tokens=600,
        )
        data = result.model_dump()
        data["role"] = data.get("role") or fallback.role
        data["location"] = (
            data.get("location")
            or preferences.get("default_location")
            or fallback.location
        )
        data["country"] = data.get("country") or preferences.get("country", "in")
        inferred_country = _infer_country(
            state.get("request", ""),
            data.get("location", ""),
        )
        if inferred_country and (
            not data.get("country")
            or (data.get("country") == "in" and inferred_country != "in")
        ):
            data["country"] = inferred_country
        return {
            "clarity": data,
            "run_notes": [
                f"Clarity check: {'clear' if data.get('clear') else 'needs clarification'}."
            ],
        }
    except Exception as exc:
        return {
            "clarity": fallback.model_dump(),
            "errors": [f"Clarity model failed: {type(exc).__name__}: {exc}"],
            "run_notes": ["Used rule-based clarity fallback."],
        }


def route_after_assess(state: ScoutState) -> str:
    clarity = state.get("clarity", {})
    rounds = state.get("clarification_rounds", 0)
    if clarity.get("clear"):
        return "plan_search"
    if rounds >= MAX_CLARIFICATION_ROUNDS:
        return "plan_search"
    if clarity.get("questions"):
        return "clarify"
    return "plan_search"


def clarify(state: ScoutState) -> dict:
    questions = state.get("clarity", {}).get("questions") or [
        "What role and location should I search?"
    ]
    answer = interrupt(
        {
            "kind": "clarification",
            "request": state.get("request", ""),
            "questions": questions,
        }
    )
    if isinstance(answer, dict):
        new_answers = {
            str(key): str(value) for key, value in answer.items()
        }
    elif isinstance(answer, str):
        new_answers = {"note": answer}
    else:
        new_answers = {"note": str(answer)}

    merged = {**state.get("answers", {}), **new_answers}
    return {
        "answers": merged,
        "clarification_rounds": state.get("clarification_rounds", 0) + 1,
        "run_notes": ["Received clarification answers."],
    }


def plan_search(state: ScoutState) -> dict:
    fallback = _fallback_plan(state)
    if not is_llm_configured():
        return {
            "plan": fallback.model_dump(),
            "run_notes": ["NIM_KEY missing; used fallback search plan."],
        }

    try:
        result = structured_invoke(
            SearchPlan,
            [
                ("system", PLAN_SYSTEM),
                (
                    "human",
                    plan_user(
                        state.get("request", ""),
                        state.get("clarity", {}),
                        state.get("answers", {}),
                        state.get("preferences", {}),
                        state.get("plan_feedback", ""),
                    ),
                ),
            ],
            max_tokens=600,
        )
        data = result.model_dump()
        country_hint = (
            _infer_country(state.get("request", ""), data.get("location", ""))
            or state.get("clarity", {}).get("country")
        )
        if country_hint and (
            not data.get("country")
            or (data.get("country") == "in" and country_hint != "in")
        ):
            data["country"] = country_hint
        return {
            "plan": data,
            "run_notes": [f"Planned search: {result.rationale}"],
        }
    except Exception as exc:
        return {
            "plan": fallback.model_dump(),
            "errors": [f"Plan model failed: {type(exc).__name__}: {exc}"],
            "run_notes": ["Used fallback search plan."],
        }


def route_after_plan(state: ScoutState) -> str:
    if state.get("auto_approve"):
        return "fetch_postings"
    return "approve_plan"


def approve_plan(state: ScoutState) -> dict:
    decision = interrupt(
        {
            "kind": "plan_approval",
            "plan": state.get("plan", {}),
        }
    )
    if isinstance(decision, bool):
        approved = decision
        feedback = ""
    elif isinstance(decision, dict):
        approved = bool(decision.get("approved"))
        feedback = str(decision.get("feedback", ""))
    else:
        approved = False
        feedback = str(decision)

    return {
        "plan_approved": approved,
        "plan_feedback": feedback,
        "approval_rounds": state.get("approval_rounds", 0) + 1,
        "run_notes": [
            f"Plan {'approved' if approved else 'rejected'} by user."
        ],
    }


def route_after_approval(state: ScoutState) -> str:
    if state.get("plan_approved"):
        return "fetch_postings"
    if state.get("approval_rounds", 0) >= MAX_APPROVAL_ROUNDS:
        return "fetch_postings"
    return "plan_search"


def _normalize_tool_args(
    args: dict,
    *,
    title: str,
    location: str,
    country: str,
    max_days_old: int,
    results_per_page: int,
) -> dict:
    data = dict(args or {})
    aliases = {
        "query": "what",
        "role": "what",
        "title": "what",
        "location": "where",
        "city": "where",
        "country_code": "country",
    }
    for old, new in aliases.items():
        if old in data and new not in data:
            data[new] = data.pop(old)

    data.setdefault("what", title)
    data.setdefault("where", location)
    data.setdefault("country", country)
    data.setdefault("max_days_old", max_days_old)
    data.setdefault("results_per_page", results_per_page)
    data.setdefault("page", 1)

    allowed = {
        "what",
        "where",
        "country",
        "max_days_old",
        "results_per_page",
        "page",
    }
    return {key: value for key, value in data.items() if key in allowed}


def _parse_tool_result(raw: object) -> list[dict]:
    data = json.loads(raw) if isinstance(raw, str) else raw
    if isinstance(data, dict):
        data = data.get("results", [])
    if not isinstance(data, list):
        return []
    return [item for item in data if isinstance(item, dict)]


def _validate_postings(raw_items: list[dict]) -> tuple[list[dict], list[str]]:
    postings: list[dict] = []
    errors: list[str] = []
    for item in raw_items:
        try:
            postings.append(JobPosting.model_validate(item).model_dump())
        except Exception as exc:
            errors.append(f"Invalid posting skipped: {type(exc).__name__}: {exc}")
    return postings, errors


def fetch_postings(state: ScoutState) -> dict:
    plan = state.get("plan", {})
    titles = plan.get("titles") or [state.get("request", "jobs")]
    location = plan.get("location") or state.get("preferences", {}).get(
        "default_location", ""
    )
    country = (
        _infer_country(state.get("request", ""), location)
        or plan.get("country")
        or state.get("preferences", {}).get("country", "in")
    )
    max_days_old = int(plan.get("max_days_old", 30))
    target_postings = max(
        1,
        min(200, int(state.get("target_postings", 20))),
    )
    adzuna_mode = adzuna_enabled()
    results_per_page = min(50, target_postings)
    pages_needed = (target_postings + results_per_page - 1) // results_per_page

    postings: list[dict] = []
    attempts: list[dict] = []
    errors: list[str] = []
    notes: list[str] = []
    tool_calls = 0
    used_model = False
    max_tool_calls = (
        1 if adzuna_mode or pages_needed > 1 else MAX_TOOL_CALLS
    )
    max_fetch_calls = (
        max(adzuna_max_calls_per_run(), pages_needed)
        if adzuna_mode
        else max(MAX_TOOL_CALLS, pages_needed)
    )
    adzuna_failed = False
    jobs_source = "adzuna" if adzuna_mode else "fake"

    if is_llm_configured():
        prompt = (
            f"Search for these roles: {titles}. "
            f"Location: {location}. Country: {country}. "
            f"Maximum posting age: {max_days_old} days. "
            f"Target {target_postings} postings; request {results_per_page} "
            f"results per search. "
            f"Use the search_jobs tool. Make at most {max_tool_calls} tool calls."
        )
        messages = [
            SystemMessage(
                content=(
                    "You are a job search assistant. Call search_jobs with concrete "
                    "arguments. Do not answer from memory and do not invent postings."
                )
            ),
            HumanMessage(content=prompt),
        ]
        try:
            model = build_llm(max_tokens=512).bind_tools([search_jobs])
            response = model.invoke(messages)
            used_model = True
            for _ in range(MAX_TOOL_ROUNDS):
                if not response.tool_calls:
                    break
                messages.append(response)
                for call in response.tool_calls:
                    if tool_calls >= max_tool_calls:
                        break
                    tool_calls += 1
                    call_id = call.get("id") or f"call-{tool_calls}"
                    args = _normalize_tool_args(
                        call.get("args", {}),
                        title=titles[0],
                        location=location,
                        country=country,
                        max_days_old=max_days_old,
                        results_per_page=results_per_page,
                    )
                    args["page"] = 1
                    args["results_per_page"] = results_per_page
                    try:
                        raw = search_jobs.invoke(args)
                        items = _parse_tool_result(raw)
                        valid, invalid_errors = _validate_postings(items)
                        postings.extend(valid)
                        errors.extend(invalid_errors)
                        attempts.append(
                            {
                                "tool": "search_jobs",
                                "args": args,
                                "count": len(valid),
                                "source": "model",
                                "jobs_source": jobs_source,
                            }
                        )
                        messages.append(
                            ToolMessage(content=str(raw), tool_call_id=call_id)
                        )
                    except Exception as exc:
                        errors.append(
                            f"Tool call failed: {type(exc).__name__}: {exc}"
                        )
                        if adzuna_mode:
                            adzuna_failed = True
                            break
                        messages.append(
                            ToolMessage(
                                content=f"Tool error: {exc}",
                                tool_call_id=call_id,
                            )
                        )
                if adzuna_failed or tool_calls >= max_tool_calls:
                    break
                response = model.invoke(messages)
        except Exception as exc:
            errors.append(
                f"Tool-calling model failed: {type(exc).__name__}: {exc}"
            )
            notes.append("Used deterministic tool fallback after model failure.")

    if (
        not postings
        and not adzuna_failed
        and not (adzuna_mode and tool_calls > 0)
    ):
        fallback_titles = (
            titles[:1] if adzuna_mode or pages_needed > 1 else titles[:3]
        )
        for title in fallback_titles:
            args = _normalize_tool_args(
                {},
                title=title,
                location=location,
                country=country,
                max_days_old=max_days_old,
                results_per_page=results_per_page,
            )
            args["page"] = 1
            args["results_per_page"] = results_per_page
            try:
                raw = search_jobs.invoke(args)
                items = _parse_tool_result(raw)
                valid, invalid_errors = _validate_postings(items)
                postings.extend(valid)
                errors.extend(invalid_errors)
                tool_calls += 1
                attempts.append(
                    {
                        "tool": "search_jobs",
                        "args": args,
                        "count": len(valid),
                        "source": "fallback",
                        "jobs_source": jobs_source,
                    }
                )
            except Exception as exc:
                errors.append(
                    f"Fallback tool call failed: {type(exc).__name__}: {exc}"
                )
                if adzuna_mode:
                    adzuna_failed = True
                    break
        if not used_model or not postings:
            notes.append("Used deterministic tool fallback.")
    elif postings:
        notes.append(
            f"Model selected {tool_calls} tool call(s) and returned {len(postings)} postings."
        )

    first_page_short = 0 < len(postings) < results_per_page
    if (
        pages_needed > 1
        and postings
        and not first_page_short
        and not adzuna_failed
    ):
        for page in range(2, pages_needed + 1):
            if len(postings) >= target_postings or tool_calls >= max_fetch_calls:
                break
            args = _normalize_tool_args(
                {},
                title=titles[0],
                location=location,
                country=country,
                max_days_old=max_days_old,
                results_per_page=results_per_page,
            )
            args["page"] = page
            args["results_per_page"] = results_per_page
            try:
                raw = search_jobs.invoke(args)
                items = _parse_tool_result(raw)
                valid, invalid_errors = _validate_postings(items)
                postings.extend(valid)
                errors.extend(invalid_errors)
                tool_calls += 1
                attempts.append(
                    {
                        "tool": "search_jobs",
                        "args": args,
                        "count": len(valid),
                        "source": "pagination",
                        "jobs_source": jobs_source,
                    }
                )
                if not valid or len(valid) < results_per_page:
                    break
            except Exception as exc:
                errors.append(
                    f"Pagination call failed: {type(exc).__name__}: {exc}"
                )
                if adzuna_mode:
                    adzuna_failed = True
                break
        notes.append(
            f"Fetched {len(postings)} posting(s) across {tool_calls} "
            f"call(s) for target {target_postings}."
        )

    return {
        "postings": postings[:target_postings],
        "attempts": attempts,
        "errors": errors,
        "run_notes": notes,
        "jobs_unavailable": adzuna_failed,
        "status": "fetching",
    }


def route_after_fetch(state: ScoutState) -> str:
    if state.get("jobs_unavailable"):
        return "analyze_postings"
    if int(state.get("target_postings", 20)) > 50:
        return "analyze_postings"
    if len(state.get("postings", [])) >= MIN_POSTINGS:
        return "analyze_postings"
    max_broaden = (
        min(MAX_BROADEN_ROUNDS, adzuna_max_broaden_rounds())
        if adzuna_enabled()
        else MAX_BROADEN_ROUNDS
    )
    if state.get("broaden_rounds", 0) >= max_broaden:
        return "analyze_postings"
    return "broaden"


def broaden(state: ScoutState) -> dict:
    plan = dict(state.get("plan", {}))
    clarity = state.get("clarity", {})
    titles = list(plan.get("titles", []))
    base_role = clarity.get("role")
    if base_role and base_role not in titles and len(titles) < 4:
        titles.append(base_role)
    plan["titles"] = titles or [state.get("request", "jobs")]
    plan["max_days_old"] = min(90, int(plan.get("max_days_old", 30)) + 30)
    plan["results_per_page"] = min(
        50, int(plan.get("results_per_page", 20)) + 10
    )
    plan["rationale"] = (
        f"{plan.get('rationale', 'Search plan')} Broadened because the first fetch "
        "returned too few postings."
    )
    return {
        "plan": plan,
        "broaden_rounds": state.get("broaden_rounds", 0) + 1,
        "run_notes": [
            "Broadened the search with a wider date window and more results."
        ],
    }


def analyze_postings_node(state: ScoutState) -> dict:
    analysis = analyze_postings(
        state.get("postings", []),
        broadened=state.get("broaden_rounds", 0) > 0,
        errors=state.get("errors", []),
    )
    return {
        "analysis": analysis.model_dump(),
        "run_notes": [
            f"Analysed {analysis.unique_postings} unique postings; "
            f"confidence is {analysis.confidence}."
        ],
        "status": "analysing",
    }


def _role_and_location(state: ScoutState) -> tuple[str, str]:
    clarity = state.get("clarity", {})
    plan = state.get("plan", {})
    role = clarity.get("role") or (plan.get("titles") or ["role"])[0]
    location = plan.get("location") or clarity.get("location") or "the selected market"
    return role, location


def write_brief(state: ScoutState) -> dict:
    analysis = MarketAnalysis.model_validate(state.get("analysis", {}))
    postings = state.get("postings", [])
    top_postings = select_top_postings(postings)
    role, location = _role_and_location(state)
    fallback = fallback_brief(analysis, top_postings, role, location)

    if is_llm_configured():
        try:
            result = structured_invoke(
                MarketBrief,
                [
                    ("system", BRIEF_SYSTEM),
                    (
                        "human",
                        brief_user(
                            analysis.model_dump(),
                            top_postings,
                            role,
                            location,
                        ),
                    ),
                ],
                max_tokens=1200,
            )
            valid_ids = {posting.get("id") for posting in postings}
            evidence = [
                posting_id
                for posting_id in result.evidence
                if posting_id in valid_ids
            ]
            if not evidence:
                evidence = [
                    posting.get("id", "")
                    for posting in top_postings[:3]
                    if posting.get("id")
                ]
            salary_text = salary_summary(analysis.salary)
            if analysis.salary.predicted_excluded:
                salary_text += (
                    f" Excluded {analysis.salary.predicted_excluded} "
                    "predicted salary value(s)."
                )
            result = result.model_copy(
                update={
                    "evidence": evidence,
                    "salary": salary_text,
                    "skills": [
                        item.skill for item in analysis.top_skills[:8]
                    ]
                    or result.skills,
                    "demand": analysis.demand,
                    "outlook": analysis.outlook,
                    "caveats": list(
                        dict.fromkeys(
                            [*result.caveats, *analysis.caveats]
                        )
                    ),
                }
            )
            return {
                "brief": result.model_dump(),
                "brief_markdown": render_brief(result, analysis, postings),
                "run_notes": ["Wrote the market brief with the model."],
                "status": "writing_brief",
            }
        except Exception as exc:
            return {
                "brief": fallback.model_dump(),
                "brief_markdown": render_brief(fallback, analysis, postings),
                "errors": [f"Brief model failed: {type(exc).__name__}: {exc}"],
                "run_notes": ["Used deterministic brief fallback."],
                "status": "writing_brief",
            }

    return {
        "brief": fallback.model_dump(),
        "brief_markdown": render_brief(fallback, analysis, postings),
        "run_notes": ["NIM_KEY missing; used deterministic brief."],
        "status": "writing_brief",
    }


def finalize(state: ScoutState, runtime: Runtime) -> dict:
    analysis = state.get("analysis", {})
    plan = state.get("plan", {})
    clarity = state.get("clarity", {})
    preferences = state.get("preferences", {})
    user_id = state.get("user_id") or "demo"
    country = (
        _infer_country(
            state.get("request", ""),
            plan.get("location", ""),
            clarity.get("location", ""),
        )
        or plan.get("country")
        or clarity.get("country")
        or preferences.get("country", "in")
    )
    currency = (
        analysis.get("salary", {}).get("currency")
        or CURRENCY_BY_COUNTRY.get(country, "USD")
    )
    if currency == "UNKNOWN":
        currency = CURRENCY_BY_COUNTRY.get(country, "USD")
    saved = UserPreferences(
        currency=currency,
        country=country,
        default_location=(
            plan.get("location")
            or clarity.get("location")
            or preferences.get("default_location", "")
        ),
        seniority=clarity.get("seniority") or preferences.get("seniority"),
    )

    notes = ["Run complete."]
    errors: list[str] = []
    if runtime.store is not None:
        try:
            runtime.store.put(
                ("scout", user_id),
                "preferences",
                saved.model_dump(),
            )
            notes.append("Saved preferences to Store for the next run.")
        except Exception as exc:
            errors.append(
                f"Could not save preferences: {type(exc).__name__}: {exc}"
            )

    return {
        "preferences": saved.model_dump(),
        "run_notes": notes,
        "errors": errors,
        "status": "complete",
    }
