"""Agentic RAG for claims: guard -> rules -> (retrieve -> generate -> validate)* -> decide.
LangGraph state machine. The LLM can only RECOMMEND a referral; money and rejections come from the rules engine."""
import datetime as dt
import hashlib
import json
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from . import audit
from .config import settings
from .embeddings import BedrockEmbedder, LocalEmbedder
from .guardrails import injection_flag, redact
from .ingest import load_policies
from .llm import SYSTEM, BedrockLLM, GroqLLM, MockLLM, parse_json
from .models import Answer, Claim, Decision, Evidence
from .retriever import HybridRetriever
from .rules import RuleResult, evaluate
from .validator import grounding_errors


class UnknownPolicy(Exception):
    pass


class State(TypedDict, total=False):
    claim: Claim
    summary: str
    injection: bool
    rules: list
    payable: float
    hits: list
    out: dict
    errors: list
    attempt: int
    llm_calls: int
    prompt_sha: str
    decision: Decision


def _sha(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()[:16]


class ClaimAgent:
    def __init__(self, retriever: HybridRetriever, llm):
        self.r, self.llm = retriever, llm
        self.graph = self._build()

    # ---------- shared helpers ----------
    def _clauses_payload(self, hits):
        return [{"clause_id": h["clause"].clause_id, "title": h["clause"].title, "kind": h["clause"].kind, "text": h["clause"].text} for h in hits]

    def _llm_json(self, payload: dict) -> tuple[dict, str]:
        user = "<payload>" + json.dumps(payload, ensure_ascii=False) + "</payload>"
        try:
            return parse_json(self.llm.complete(SYSTEM, user)), _sha(user)
        except Exception:  # malformed output is treated as a failed generation, then validated/retried
            return {}, _sha(user)

    def _ev(self, source: str, clause, quote: str, rule: RuleResult | None = None) -> Evidence:
        return Evidence(source=source, rule_id=rule.rule_id if rule else None, outcome=rule.outcome if rule else None,
                        policy_id=clause.policy_id, version=clause.version, clause_id=clause.clause_id,
                        section=clause.section, page=clause.page, source_uri=clause.source_uri,
                        quote=quote, chunk_sha=clause.sha)

    def _retrieval_log(self, hits):
        return [{"clause_id": h["clause"].clause_id, "rrf": h["rrf"], "dense": h["dense"], "bm25": h["bm25"], "ranks": h["ranks"]} for h in hits]

    # ---------- graph nodes ----------
    def n_guard(self, s: State):
        c = s["claim"]
        flagged = injection_flag(f"{c.diagnosis} {c.procedure} {c.discharge_summary}")
        return {"injection": flagged, "summary": redact(c.discharge_summary), "attempt": 0, "llm_calls": 0, "errors": []}

    def n_rules(self, s: State):
        rules, payable = evaluate(s["claim"])
        return {"rules": rules, "payable": payable}

    def after_rules(self, s: State):  # deterministic reject / suspicious text => skip the LLM entirely
        return "decide" if s["injection"] or any(r.outcome == "REJECT" for r in s["rules"]) else "retrieve"

    def n_retrieve(self, s: State):
        c, a = s["claim"], s["attempt"]
        base = f"{c.diagnosis} {c.procedure}".strip()
        query = f"exclusion or not covered: {base}" if a == 0 else base  # retry = rewritten query + larger K
        return {"hits": self.r.search(query, c.policy_id, settings.top_k + 3 * a, settings.k_candidates)}

    def n_generate(self, s: State):
        c = s["claim"]
        payload = {
            "task": "exclusion_check",
            "question": f"Does any exclusion clause apply to: {c.diagnosis} / {c.procedure}?",
            "claim_data": {"diagnosis": c.diagnosis, "procedure": c.procedure, "is_accident": c.is_accident, "summary": s["summary"][:1500]},
            "rule_findings": [{"rule": r.rule_id, "clause": r.clause_id, "outcome": r.outcome, "detail": r.detail} for r in s["rules"]],
            "clauses": self._clauses_payload(s["hits"]),
        }
        out, sha = self._llm_json(payload)
        return {"out": out, "prompt_sha": sha, "llm_calls": s["llm_calls"] + 1}

    def n_validate(self, s: State):
        clauses = {h["clause"].clause_id: h["clause"] for h in s["hits"]}
        extra = " ".join(r.detail for r in s["rules"]) + " " + json.dumps(s["claim"].model_dump(mode="json"))
        errs = grounding_errors(s["out"], clauses, extra, "exclusion_check")
        return {"errors": errs, "attempt": s["attempt"] + (1 if errs else 0)}

    def after_validate(self, s: State):  # self-correction loop
        return "retrieve" if s["errors"] and s["attempt"] <= settings.max_retries else "decide"

    def n_decide(self, s: State):
        c, rules, out, errs = s["claim"], s["rules"], s.get("out"), s.get("errors", [])
        rejects = [r for r in rules if r.outcome == "REJECT"]
        evidence = [self._ev("rule", cl, cl.text, r) for r in rules if (cl := self.r.get(c.policy_id, r.clause_id))]
        if rejects:
            dec, amount, why = "REJECT", 0.0, [r.detail for r in rejects]
        elif s["injection"]:
            dec, amount, why = "REFER_TO_HUMAN", 0.0, ["Possible prompt-injection text in claim documents; routed to an adjudicator."]
        elif out is None or errs:
            dec, amount, why = "REFER_TO_HUMAN", 0.0, ["No grounded answer after retries: " + "; ".join(errs)]
        elif out["exclusion_applies"]:
            dec, amount, why = "REFER_TO_HUMAN", 0.0, [f"Possible exclusion flagged for adjudicator review. {out['answer']}"]
            for cit in out["citations"]:
                cl = self.r.get(c.policy_id, str(cit["clause_id"]))
                evidence.append(self._ev("rag", cl, cit["quote"]))
        else:
            dec, amount = "APPROVE", s["payable"]
            why = ["No applicable exclusion found in the retrieved clauses."] + [r.detail for r in rules if r.outcome == "ADJUST"]
        hits = s.get("hits", [])
        decision = Decision(
            claim_id=c.claim_id, decision=dec, payable_amount=amount,
            requires_human_signoff=dec != "APPROVE" or amount > settings.signoff_above,
            reasons=why, evidence=evidence,
            rule_results=[r.__dict__ for r in rules], retrieval=self._retrieval_log(hits),
            audit={"ts": dt.datetime.now(dt.timezone.utc).isoformat(), "llm": getattr(self.llm, "name", "?"),
                   "embedder": self.r.emb.name, "top_k": settings.top_k, "k_candidates": settings.k_candidates,
                   "llm_calls": s["llm_calls"], "prompt_sha256": s.get("prompt_sha"), "policy_version": evidence[0].version if evidence else None},
        )
        audit.write({"type": "adjudication", **decision.model_dump(mode="json")})
        return {"decision": decision}

    def _build(self):
        g = StateGraph(State)
        for name, fn in (("guard", self.n_guard), ("rules", self.n_rules), ("retrieve", self.n_retrieve),
                         ("generate", self.n_generate), ("validate", self.n_validate), ("decide", self.n_decide)):
            g.add_node(name, fn)
        g.add_edge(START, "guard")
        g.add_edge("guard", "rules")
        g.add_conditional_edges("rules", self.after_rules, {"decide": "decide", "retrieve": "retrieve"})
        g.add_edge("retrieve", "generate")
        g.add_edge("generate", "validate")
        g.add_conditional_edges("validate", self.after_validate, {"retrieve": "retrieve", "decide": "decide"})
        g.add_edge("decide", END)
        return g.compile()

    # ---------- public API ----------
    def adjudicate(self, claim: Claim) -> Decision:
        if not self.r.has_policy(claim.policy_id):
            raise UnknownPolicy(claim.policy_id)
        return self.graph.invoke({"claim": claim})["decision"]

    def ask(self, policy_id: str, question: str, top_k: int | None = None) -> Answer:
        """Plain grounded Q&A over the policy (the RAG PoC), with the same validator and an abstain path."""
        if not self.r.has_policy(policy_id):
            raise UnknownPolicy(policy_id)
        errs: list[str] = []
        for attempt in range(settings.max_retries + 1):
            hits = self.r.search(question, policy_id, (top_k or settings.top_k) + 3 * attempt, settings.k_candidates)
            if not self.r.has_evidence(hits):
                ans = Answer(answerable=False, answer="Not found in the policy wording. Refer to an adjudicator.", citations=[], retrieval=self._retrieval_log(hits))
                break
            out, _ = self._llm_json({"task": "qa", "question": question, "clauses": self._clauses_payload(hits)})
            errs = grounding_errors(out, {h["clause"].clause_id: h["clause"] for h in hits}, "", "qa")
            if not errs:
                cites = [self._ev("rag", self.r.get(policy_id, str(c["clause_id"])), c["quote"]) for c in out["citations"]]
                ans = Answer(answerable=bool(out["answerable"]), answer=out["answer"] if out["answerable"] else "Not found in the policy wording. Refer to an adjudicator.",
                             citations=cites, retrieval=self._retrieval_log(hits))
                break
        else:
            ans = Answer(answerable=False, answer="Could not produce a grounded answer. Refer to an adjudicator.", citations=[],
                         retrieval=self._retrieval_log(hits), errors=errs)
        audit.write({"type": "qa", "claim_id": "qa", "question": question, "answerable": ans.answerable,
                     "cited": [c.clause_id for c in ans.citations], "errors": ans.errors})
        return ans


def build_agent() -> ClaimAgent:
    emb = BedrockEmbedder() if settings.embed_backend == "bedrock" else LocalEmbedder()
    backends = {"mock": MockLLM, "bedrock": BedrockLLM, "groq": GroqLLM}
    if settings.llm_backend not in backends:
        raise ValueError(f"Unsupported LLM_BACKEND={settings.llm_backend!r}; expected one of {sorted(backends)}")
    llm = backends[settings.llm_backend]()
    return ClaimAgent(HybridRetriever(load_policies(settings.policy_dir), emb), llm)
