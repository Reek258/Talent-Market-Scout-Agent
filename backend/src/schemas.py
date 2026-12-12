"""Pydantic schemas."""
from __future__ import annotations

from typing import Literal, Optional
from pydantic import BaseModel, Field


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
