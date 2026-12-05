from pydantic import BaseModel, Field


class Evidence(BaseModel):
    evidence_id: str
    name: str = ""
    source: str = ""
    quote: str = ""


class ScoreRequest(BaseModel):
    dimension: str
    idea_name: str
    idea_text: str
    evidence: list[Evidence] = []
    profile: str = "Student profile: 10 hours/week for 12 weeks, team of 2, laptop only, goal portfolio."


class RawScore(BaseModel):
    score: float = Field(ge=0, le=5)
    confidence: float = Field(ge=0, le=1)
    evidence_ids: list[str]
    reason: str
