"""Pydantic domain and API contracts for policies, claims, evidence, and decisions."""

import hashlib
from datetime import date
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field, field_validator

Kind = Literal["coverage", "waiting", "limit", "exclusion", "procedure", "definition"]


class Clause(BaseModel):
    """Single policy clause chunk with provenance metadata."""

    policy_id: str
    version: str
    clause_id: str
    section: str
    title: str
    text: str
    page: int
    source_uri: str
    kind: Kind

    @property
    def header(self) -> str:
        """Contextual header embedded alongside clause text to improve retrieval."""
        return f"[{self.policy_id} v{self.version} | {self.section} | Clause {self.clause_id} {self.title}]"

    @property
    def sha(self) -> str:
        """Tamper-evident SHA-256 prefix of the exact clause text seen by the model."""
        return hashlib.sha256(self.text.encode()).hexdigest()[:16]


class Claim(BaseModel):
    """Inbound retail health claim payload submitted for adjudication."""

    claim_id: str = Field(min_length=1, max_length=100)
    policy_id: str = Field(default="RHP-2026", min_length=1, max_length=64)
    policy_start: date
    admission_date: date
    insured_age: int = Field(ge=0, le=120)
    diagnosis: str = Field(min_length=2, max_length=300)
    procedure: str = Field(default="", max_length=300)
    is_accident: bool = False
    pre_existing_declared: bool = False
    room_rent_per_day: float = Field(default=0, ge=0)
    billed_amount: float = Field(ge=0)
    sum_insured: float = Field(gt=0)
    claimed_so_far: float = Field(default=0, ge=0)
    discharge_summary: str = Field(default="", max_length=5000)

    @field_validator("claim_id", "policy_id", "diagnosis", "procedure", mode="before")
    @classmethod
    def _strip_text(cls, value: Any) -> Any:
        """Normalize leading and trailing whitespace on string claim inputs."""
        return value.strip() if isinstance(value, str) else value


class Evidence(BaseModel):
    """Clause-level citation backing either a deterministic rule or RAG finding."""

    source: Literal["rule", "rag"]
    rule_id: Optional[str] = None
    outcome: Optional[str] = None
    policy_id: str
    version: str
    clause_id: str
    section: str
    page: int
    source_uri: str
    quote: str
    chunk_sha: str


class Decision(BaseModel):
    """Final claim adjudication decision with payout, evidence, and audit trace."""

    claim_id: str
    decision: Literal["APPROVE", "REJECT", "REFER_TO_HUMAN"]
    payable_amount: float
    requires_human_signoff: bool
    reasons: list[str]
    evidence: list[Evidence]
    rule_results: list[dict[str, Any]]
    retrieval: list[dict[str, Any]]
    audit: dict[str, Any]


class Question(BaseModel):
    """Policy-scoped natural language question for grounded RAG Q&A."""

    policy_id: str = Field(default="RHP-2026", min_length=1, max_length=64)
    question: str = Field(min_length=3, max_length=500)
    top_k: Optional[int] = Field(default=None, ge=1, le=15)

    @field_validator("policy_id", "question", mode="before")
    @classmethod
    def _strip_text(cls, value: Any) -> Any:
        """Normalize leading and trailing whitespace on policy Q&A inputs."""
        return value.strip() if isinstance(value, str) else value


class Answer(BaseModel):
    """Grounded policy Q&A response with citations and validation diagnostics."""

    answerable: bool
    answer: str
    citations: list[Evidence]
    retrieval: list[dict[str, Any]]
    errors: list[str] = Field(default_factory=list)
