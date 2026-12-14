import secrets

from fastapi import Depends, FastAPI, Header, HTTPException

from .agent import UnknownPolicy, build_agent
from .config import settings
from .models import Answer, Claim, Decision, Question

app = FastAPI(title="ClaimIQ - Retail Health Claims (agentic RAG + rules engine)", version="1.0")
agent = build_agent()


def auth(x_api_key: str = Header(default="")):
    if settings.api_key and not secrets.compare_digest(x_api_key, settings.api_key):
        raise HTTPException(401, "invalid API key")


@app.get("/health")
def health():
    return {"status": "ok", "llm": getattr(agent.llm, "name", "?"), "embedder": agent.r.emb.name, "clauses": len(agent.r.clauses)}


@app.get("/policies", dependencies=[Depends(auth)])
def policies():
    counts: dict[str, dict] = {}
    for c in agent.r.clauses:
        entry = counts.setdefault(c.policy_id, {"policy_id": c.policy_id, "version": c.version, "clauses": 0})
        entry["clauses"] += 1
    return list(counts.values())


@app.post("/claims/adjudicate", response_model=Decision, dependencies=[Depends(auth)])
def adjudicate(claim: Claim):
    try:
        return agent.adjudicate(claim)
    except UnknownPolicy as e:
        raise HTTPException(404, f"policy {e} not loaded")


@app.post("/policy/ask", response_model=Answer, dependencies=[Depends(auth)])
def ask(q: Question):
    try:
        return agent.ask(q.policy_id, q.question, q.top_k)
    except UnknownPolicy as e:
        raise HTTPException(404, f"policy {e} not loaded")


@app.get("/clauses/{policy_id}/{clause_id}", dependencies=[Depends(auth)])
def clause(policy_id: str, clause_id: str):
    c = agent.r.get(policy_id, clause_id)
    if not c:
        raise HTTPException(404, "clause not found")
    return {**c.model_dump(), "sha": c.sha}
