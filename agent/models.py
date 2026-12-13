from pydantic import BaseModel, Field


class ClarityAssessment(BaseModel):
    clear: bool = Field(
        description="True only when the role and location are specific enough to search."
    )
    role: str = Field(description="The role the user wants to search for.")
    location: str = Field(description="The city or region to search in.")
    country: str = Field(
        default="in",
        description="Two-letter Adzuna country code, such as in, us, or gb.",
    )
    seniority: str | None = Field(
        default=None,
        description="Seniority level if the request states one.",
    )
    employment_type: str | None = Field(
        default=None,
        description="Employment type if stated, such as full-time or contract.",
    )
    questions: list[str] = Field(
        default_factory=list,
        max_length=3,
        description="One to three targeted questions when the request is not clear.",
    )
    assumptions: list[str] = Field(
        default_factory=list,
        max_length=3,
        description="Any assumptions made while normalising the request.",
    )


class SearchPlan(BaseModel):
    titles: list[str] = Field(
        min_length=1,
        max_length=4,
        description="One to four job title variants to search for.",
    )
    location: str = Field(description="The location to search in.")
    country: str = Field(
        default="in",
        description="Two-letter Adzuna country code, such as in, us, or gb.",
    )
    max_days_old: int = Field(
        default=30,
        ge=1,
        le=90,
        description="Only return postings up to this many days old.",
    )
    results_per_page: int = Field(
        default=20,
        ge=5,
        le=50,
        description="Number of results requested per search.",
    )
    rationale: str = Field(description="One-line reason for this search plan.")


class JobPosting(BaseModel):
    id: str
    title: str
    company: str = "Unknown"
    location: str = ""
    description: str = ""
    salary_min: float | None = None
    salary_max: float | None = None
    salary_is_predicted: bool = False
    currency: str | None = None
    created: str | None = None
    redirect_url: str | None = None
    contract_type: str | None = None
    source: str = "fake"


class SalaryBand(BaseModel):
    currency: str
    min: float | None = None
    median: float | None = None
    max: float | None = None
    sample_size: int = 0
    predicted_excluded: int = 0
    note: str = ""


class SkillCount(BaseModel):
    skill: str
    count: int


class MarketAnalysis(BaseModel):
    total_postings: int
    unique_postings: int
    salary: SalaryBand
    top_skills: list[SkillCount]
    seniority: dict[str, int]
    work_modes: dict[str, int]
    demand: str
    confidence: str
    outlook: str
    caveats: list[str]


class MarketBrief(BaseModel):
    title: str
    summary: str
    salary: str
    skills: list[str]
    demand: str
    outlook: str
    recommendations: list[str]
    caveats: list[str]
    evidence: list[str]


class UserPreferences(BaseModel):
    currency: str = "INR"
    country: str = "in"
    default_location: str = ""
    seniority: str | None = None
