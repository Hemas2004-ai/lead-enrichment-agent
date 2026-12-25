"""Pydantic schemas. No defaults and no extra keys, as strict structured output requires."""
from pydantic import BaseModel, ConfigDict, Field


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Person(Strict):
    name: str
    role: str
    linkedin_url: str | None


class CompanyIntel(Strict):
    company_overview: str = Field(description="Exactly two sentences on what the company does")
    target_audience: str = Field(description="Who the product is built for")
    contact_emails: list[str]
    leadership: list[Person]
    data_confidence_score: float = Field(description="0.0 to 1.0, completeness and quality")
