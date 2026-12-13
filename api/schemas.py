from typing import Any

from pydantic import BaseModel, Field


class StartRunRequest(BaseModel):
    user_id: str = "demo"
    request: str = Field(min_length=2)
    auto_approve: bool = False


class ResumeRunRequest(BaseModel):
    resume: dict[str, Any] | bool | str


class RunResponse(BaseModel):
    thread_id: str
    status: str
    interrupt: dict[str, Any] | None = None
    plan: dict[str, Any] | None = None
    result: dict[str, Any] | None = None
    run_notes: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)


class HealthResponse(BaseModel):
    status: str
    model_configured: bool
    jobs_mode: str
    adzuna_configured: bool
