import operator
from typing import Annotated, TypedDict


def _fingerprint(posting: dict) -> str:
    return "|".join(
        str(posting.get(key, "")).strip().lower()
        for key in ("title", "company", "location")
    )


def merge_postings(left: list[dict] | None, right: list[dict] | None) -> list[dict]:
    merged = list(left or [])
    seen = {
        posting.get("id") or _fingerprint(posting)
        for posting in merged
    }
    for posting in right or []:
        key = posting.get("id") or _fingerprint(posting)
        if key in seen:
            continue
        seen.add(key)
        merged.append(posting)
    return merged


class ScoutState(TypedDict, total=False):
    user_id: str
    request: str
    auto_approve: bool
    target_postings: int
    preferences: dict
    clarity: dict
    answers: dict
    clarification_rounds: int
    plan: dict
    plan_feedback: str
    plan_approved: bool
    approval_rounds: int
    broaden_rounds: int
    jobs_unavailable: bool
    postings: Annotated[list[dict], merge_postings]
    attempts: Annotated[list[dict], operator.add]
    errors: Annotated[list[str], operator.add]
    run_notes: Annotated[list[str], operator.add]
    analysis: dict
    brief: dict
    brief_markdown: str
    status: str
