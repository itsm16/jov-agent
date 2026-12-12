from pydantic import BaseModel, Field


class ClarityAssessment(BaseModel):
    """Structured answer from the model about whether intake can proceed."""

    clear: bool = Field(
        description="True only when the role and location are specific enough to search."
    )
    questions: list[str] = Field(
        default_factory=list,
        max_length=3,
        description="One to three targeted questions when the request is not clear.",
    )


class SearchPlan(BaseModel):
    """Small search plan used by the HITL experiment."""

    titles: list[str] = Field(min_length=1, max_length=5)
    location: str
    rationale: str
