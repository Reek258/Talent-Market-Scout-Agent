"""Pydantic schemas."""
from __future__ import annotations

from typing import Literal, Optional
from pydantic import BaseModel, Field

ConfidenceLevel = Literal["High", "Medium", "Low"]
OutlookValue = Literal["Favourable", "Competitive", "Hard to fill"]
SalaryStatus = Literal["ok", "insufficient_data"]


class Posting(BaseModel):
    id: str
    title: str
    company: str = ""
    location: str = ""
    description: str = ""
    created: str = ""
    salary_min: Optional[float] = None
    salary_max: Optional[float] = None
    salary_is_predicted: Optional[int] = None
    url: str = ""
    currency: str = ""


class SearchResult(BaseModel):
    postings: list[Posting] = Field(default_factory=list)
    total_available: int = 0
    page: int = 1


class EmployerCount(BaseModel):
    name: str
    count: int


class DemandSection(BaseModel):
    relevant_postings: int = 0
    total_available: int = 0
    posted_last_7_days: int = 0
    posted_last_30_days: int = 0
    unique_employers: int = 0
    top_employers: list[EmployerCount] = Field(default_factory=list)
    confidence: ConfidenceLevel = "Low"


class SalaryBand(BaseModel):
    low: float
    high: float
    currency: str
    basis: str = "annual"


class CompensationSection(BaseModel):
    status: SalaryStatus = "insufficient_data"
    currency: str = ""
    median: Optional[float] = None
    p25: Optional[float] = None
    p75: Optional[float] = None
    sample_size: int = 0
    disclosure_rate: float = 0.0
    band: Optional[SalaryBand] = None
    confidence: ConfidenceLevel = "Low"
    note: str = ""


class SkillItem(BaseModel):
    name: str
    count: int
    share: float


class SkillsSection(BaseModel):
    total_postings_analysed: int = 0
    top_skills: list[SkillItem] = Field(default_factory=list)
    confidence: ConfidenceLevel = "Low"


class Insight(BaseModel):
    finding: str
    confidence: ConfidenceLevel = "Low"
    evidence_count: int = 0
    posting_ids: list[str] = Field(default_factory=list)


class Recommendation(BaseModel):
    job_title: str = ""
    salary_band: Optional[SalaryBand] = None
    top_skills: list[str] = Field(default_factory=list)


class HiringOutlook(BaseModel):
    value: OutlookValue = "Favourable"
    reason: str = ""
    rule: str = ""


class QAPair(BaseModel):
    question: str = ""
    answer: str = ""


class RunNotes(BaseModel):
    questions_and_answers: list[QAPair] = Field(default_factory=list)
    postings_analysed: int = 0
    retries: int = 0
    assumptions: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    model: str = ""
    generated_at: str = ""


class Brief(BaseModel):
    role: str = ""
    location: str = ""
    summary: str = ""
    demand: DemandSection = Field(default_factory=DemandSection)
    compensation: CompensationSection = Field(default_factory=CompensationSection)
    skills: SkillsSection = Field(default_factory=SkillsSection)
    insights: list[Insight] = Field(default_factory=list)
    recommendation: Recommendation = Field(default_factory=Recommendation)
    hiring_outlook: HiringOutlook = Field(default_factory=HiringOutlook)
    run_notes: RunNotes = Field(default_factory=RunNotes)
