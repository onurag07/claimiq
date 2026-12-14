"""FastAPI HTTP interface for ClaimIQ adjudication, policy Q&A, and clause inspection."""

import secrets
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from functools import lru_cache
from typing import Annotated, Any

from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse

from .agent import ClaimAgent, UnknownPolicy, build_agent
from .config import Settings, get_settings
from .models import Answer, Claim, Decision, Question


@lru_cache(maxsize=1)
def get_agent() -> ClaimAgent:
    """Return the cached singleton ClaimAgent instance."""
    return build_agent()


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Pre-warm the retrieval index and agent graph during application startup."""
    get_agent()
    yield


AgentDep = Annotated[ClaimAgent, Depends(get_agent)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


def require_api_key(settings: SettingsDep, x_api_key: str = Header(default="")) -> None:
    """Enforce constant-time X-API-Key verification when API_KEY is configured."""
    if settings.api_key and not secrets.compare_digest(x_api_key, settings.api_key):
        raise HTTPException(status_code=401, detail="invalid API key")


app = FastAPI(
    title="ClaimIQ - Retail Health Claims (agentic RAG + rules engine)",
    version="1.0",
    lifespan=lifespan,
)
protected = APIRouter(dependencies=[Depends(require_api_key)])


@app.exception_handler(UnknownPolicy)
async def unknown_policy_handler(_request: Request, exc: UnknownPolicy) -> JSONResponse:
    """Translate UnknownPolicy domain errors into uniform HTTP 404 responses."""
    return JSONResponse(status_code=404, content={"detail": f"policy {exc} not loaded"})


@app.get("/health")
def health(agent: AgentDep) -> dict[str, Any]:
    """Return unauthenticated service health and loaded model/corpus metadata."""
    return {
        "status": "ok",
        "llm": getattr(agent.llm, "name", "?"),
        "embedder": agent.r.emb.name,
        "clauses": len(agent.r.clauses),
    }


@protected.get("/policies")
def policies(agent: AgentDep) -> list[dict[str, Any]]:
    """List loaded policies with versions and clause counts."""
    counts: dict[str, dict[str, Any]] = {}
    for clause in agent.r.clauses:
        entry = counts.setdefault(
            clause.policy_id,
            {"policy_id": clause.policy_id, "version": clause.version, "clauses": 0},
        )
        entry["clauses"] += 1
    return list(counts.values())


@protected.post("/claims/adjudicate", response_model=Decision)
def adjudicate(claim: Claim, agent: AgentDep) -> Decision:
    """Adjudicate a claim via deterministic rules and grounded exclusion checks."""
    return agent.adjudicate(claim)


@protected.post("/policy/ask", response_model=Answer)
def ask(question: Question, agent: AgentDep) -> Answer:
    """Answer a policy question with verbatim clause citations or abstain."""
    return agent.ask(question.policy_id, question.question, question.top_k)


@protected.get("/clauses/{policy_id}/{clause_id}")
def get_clause(policy_id: str, clause_id: str, agent: AgentDep) -> dict[str, Any]:
    """Return full text, metadata, and SHA-256 fingerprint for a single clause."""
    clause = agent.r.get(policy_id, clause_id)
    if clause is None:
        raise HTTPException(status_code=404, detail="clause not found")
    return {**clause.model_dump(), "sha": clause.sha}


app.include_router(protected)
