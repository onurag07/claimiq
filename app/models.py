import hashlib
from datetime import date
from typing import Literal, Optional

from pydantic import BaseModel, Field

Kind = Literal["coverage", "waiting", "limit", "exclusion", "procedure", "definition"]


class Clause(BaseModel):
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
    def header(self) -> str:  # contextual header is embedded WITH the text -> better retrieval
        return f"[{self.policy_id} v{self.version} | {self.section} | Clause {self.clause_id} {self.title}]"

    @property
    def sha(self) -> str:  # tamper-evident fingerprint of the exact text the model saw
        return hashlib.sha256(self.text.encode()).hexdigest()[:16]


class Claim(BaseModel):
    claim_id: str
    policy_id: str = "RHP-2026"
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


class Evidence(BaseModel):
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
    claim_id: str
    decision: Literal["APPROVE", "REJECT", "REFER_TO_HUMAN"]
    payable_amount: float
    requires_human_signoff: bool
    reasons: list[str]
    evidence: list[Evidence]
    rule_results: list[dict]
    retrieval: list[dict]
    audit: dict


class Question(BaseModel):
    policy_id: str = "RHP-2026"
    question: str = Field(min_length=3, max_length=500)
    top_k: Optional[int] = Field(default=None, ge=1, le=15)


class Answer(BaseModel):
    answerable: bool
    answer: str
    citations: list[Evidence]
    retrieval: list[dict]
    errors: list[str] = []
