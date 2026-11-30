from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field, model_validator


class CouncilClaim(BaseModel):
    statement: str = Field(min_length=1, max_length=4000)
    kind: Literal["fact", "inference", "risk", "assumption"]
    evidence_ids: list[str] = Field(default_factory=list, max_length=20)
    confidence: Literal["high", "medium", "low"] = "low"


class AgentPosition(BaseModel):
    agent_key: str
    position: str = Field(min_length=1, max_length=4000)
    claims: list[CouncilClaim] = Field(default_factory=list, max_length=12)
    recommended_next_step: str = Field(min_length=1, max_length=1000)
    open_questions: list[str] = Field(default_factory=list, max_length=5)

    @model_validator(mode="after")
    def facts_must_be_cited(self):
        for claim in self.claims:
            if claim.kind == "fact" and not claim.evidence_ids:
                raise ValueError("Fact claim must cite case evidence")
        return self
