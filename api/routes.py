import uuid
from typing import Any, Sequence

from fastapi import APIRouter, HTTPException
from langgraph.types import Command

from agent.adzuna import is_adzuna_configured, jobs_source
from agent.llm import is_llm_configured
from api.runtime import get_graph
from api.schemas import (
    HealthResponse,
    ResumeRunRequest,
    RunResponse,
    StartRunRequest,
)

router = APIRouter(prefix="/api", tags=["runs"])


def _config(thread_id: str) -> dict:
    return {"configurable": {"thread_id": thread_id}}


def _interrupt_value(interrupts: Sequence[Any]) -> dict[str, Any] | None:
    if not interrupts:
        return None
    value = getattr(interrupts[0], "value", interrupts[0])
    if isinstance(value, dict):
        return value
    return {"value": value}


def _stats(values: dict) -> dict[str, int]:
    return {
        "tool_calls": len(values.get("attempts", [])),
        "unique_postings": len(values.get("postings", [])),
        "broaden_rounds": int(values.get("broaden_rounds", 0)),
    }


POSTING_FIELDS = (
    "id",
    "title",
    "company",
    "location",
    "salary_min",
    "salary_max",
    "currency",
    "salary_is_predicted",
    "created",
    "redirect_url",
    "contract_type",
    "source",
)


def _postings(values: dict) -> list[dict[str, Any]]:
    return [
        {key: posting.get(key) for key in POSTING_FIELDS}
        for posting in values.get("postings", [])
    ]


def _result(values: dict) -> dict[str, Any]:
    return {
        "brief_markdown": values.get("brief_markdown", ""),
        "brief": values.get("brief", {}),
        "analysis": values.get("analysis", {}),
        "stats": _stats(values),
        "postings": _postings(values),
    }


def _response(
    thread_id: str,
    values: dict,
    *,
    interrupt: dict[str, Any] | None = None,
) -> RunResponse:
    if interrupt is not None:
        status = "paused"
    elif values.get("brief_markdown"):
        status = "complete"
    else:
        status = str(values.get("status") or "unknown")

    return RunResponse(
        thread_id=thread_id,
        status=status,
        interrupt=interrupt,
        plan=values.get("plan"),
        result=_result(values) if status == "complete" else None,
        run_notes=list(values.get("run_notes", [])),
        errors=list(values.get("errors", [])),
    )


@router.post("/runs", response_model=RunResponse)
def start_run(payload: StartRunRequest) -> RunResponse:
    thread_id = f"run-{uuid.uuid4().hex}"
    state = {
        "request": payload.request,
        "user_id": payload.user_id,
        "auto_approve": payload.auto_approve,
        "clarification_rounds": 0,
        "approval_rounds": 0,
        "broaden_rounds": 0,
        "status": "starting",
    }
    try:
        result = get_graph().invoke(state, _config(thread_id))
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Agent run failed: {type(exc).__name__}",
        ) from exc

    return _response(
        thread_id,
        result,
        interrupt=_interrupt_value(result.get("__interrupt__", ())),
    )


@router.post("/runs/{thread_id}/resume", response_model=RunResponse)
def resume_run(
    thread_id: str,
    payload: ResumeRunRequest,
) -> RunResponse:
    graph = get_graph()
    config = _config(thread_id)
    snapshot = graph.get_state(config)
    if not snapshot.values:
        raise HTTPException(status_code=404, detail="Unknown thread_id.")
    if not snapshot.interrupts:
        raise HTTPException(status_code=409, detail="Run is not paused.")

    try:
        result = graph.invoke(Command(resume=payload.resume), config)
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Resume failed: {type(exc).__name__}",
        ) from exc

    return _response(
        thread_id,
        result,
        interrupt=_interrupt_value(result.get("__interrupt__", ())),
    )


@router.get("/runs/{thread_id}", response_model=RunResponse)
def get_run(thread_id: str) -> RunResponse:
    snapshot = get_graph().get_state(_config(thread_id))
    if not snapshot.values:
        raise HTTPException(status_code=404, detail="Unknown thread_id.")
    return _response(
        thread_id,
        snapshot.values,
        interrupt=_interrupt_value(snapshot.interrupts),
    )


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(
        status="ok",
        model_configured=is_llm_configured(),
        jobs_mode=jobs_source(),
        adzuna_configured=is_adzuna_configured(),
    )
