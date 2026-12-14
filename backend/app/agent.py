"""Agentic RAG for claims: guard -> rules -> (retrieve -> generate -> validate)* -> decide.
LangGraph state machine. The LLM can only RECOMMEND a referral; money and rejections come from the rules engine."""

import datetime as dt
import hashlib
import json
from dataclasses import asdict
from typing import Any, Literal, TypedDict

from langgraph.graph import END, START, StateGraph

from . import audit
from .config import settings
from .embeddings import BedrockEmbedder, Embedder, LocalEmbedder
from .guardrails import injection_flag, redact
from .ingest import load_policies
from .llm import SYSTEM, BedrockLLM, GroqLLM, LLMClient, MockLLM, parse_json
from .models import Answer, Claim, Clause, Decision, Evidence
from .retriever import HybridRetriever
from .rules import RuleResult, evaluate
from .validator import grounding_errors


class UnknownPolicy(Exception):
    """Raised when a claim or question references an unloaded policy_id."""


class State(TypedDict, total=False):
    """LangGraph execution state for a single claim adjudication run."""

    claim: Claim
    summary: str
    injection: bool
    rules: list[RuleResult]
    payable: float
    hits: list[dict[str, Any]]
    out: dict[str, Any]
    errors: list[str]
    attempt: int
    llm_calls: int
    prompt_sha: str
    decision: Decision


def _sha(text: str) -> str:
    """Return a short SHA-256 fingerprint for prompt auditability."""
    return hashlib.sha256(text.encode()).hexdigest()[:16]


class ClaimAgent:
    """Orchestrates deterministic rules, hybrid RAG retrieval, grounding gates, and audit logging."""

    def __init__(self, retriever: HybridRetriever, llm: LLMClient) -> None:
        self.r = retriever
        self.llm = llm
        self.graph = self._build()

    # ---------- shared helpers ----------
    @staticmethod
    def _clauses_payload(hits: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Serialize retrieved clause hits for the LLM JSON prompt."""
        return [
            {
                "clause_id": hit["clause"].clause_id,
                "title": hit["clause"].title,
                "kind": hit["clause"].kind,
                "text": hit["clause"].text,
            }
            for hit in hits
        ]

    def _llm_json(self, payload: dict[str, Any]) -> tuple[dict[str, Any], str]:
        """Invoke the LLM and parse JSON output; malformed responses fail closed into validation."""
        user = "<payload>" + json.dumps(payload, ensure_ascii=False) + "</payload>"
        prompt_sha = _sha(user)
        try:
            return parse_json(self.llm.complete(SYSTEM, user)), prompt_sha
        except Exception:  # malformed output is treated as a failed generation, then validated/retried
            return {}, prompt_sha

    @staticmethod
    def _ev(
        source: Literal["rule", "rag"],
        clause: Clause,
        quote: str,
        rule: RuleResult | None = None,
    ) -> Evidence:
        """Build a clause-level Evidence record from a rule result or RAG citation."""
        return Evidence(
            source=source,
            rule_id=rule.rule_id if rule else None,
            outcome=rule.outcome if rule else None,
            policy_id=clause.policy_id,
            version=clause.version,
            clause_id=clause.clause_id,
            section=clause.section,
            page=clause.page,
            source_uri=clause.source_uri,
            quote=quote,
            chunk_sha=clause.sha,
        )

    @staticmethod
    def _retrieval_log(hits: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Summarize retrieval scores and rank positions for telemetry and audit."""
        return [
            {
                "clause_id": hit["clause"].clause_id,
                "rrf": hit["rrf"],
                "dense": hit["dense"],
                "bm25": hit["bm25"],
                "ranks": hit["ranks"],
            }
            for hit in hits
        ]

    # ---------- graph nodes ----------
    @staticmethod
    def n_guard(s: State) -> dict[str, Any]:
        """Screen claim text for prompt injection and redact PII before any LLM call."""
        c = s["claim"]
        flagged = injection_flag(f"{c.diagnosis} {c.procedure} {c.discharge_summary}")
        return {
            "injection": flagged,
            "summary": redact(c.discharge_summary),
            "attempt": 0,
            "llm_calls": 0,
            "errors": [],
        }

    @staticmethod
    def n_rules(s: State) -> dict[str, Any]:
        """Run deterministic policy rules and compute payable payout."""
        rules, payable = evaluate(s["claim"])
        return {"rules": rules, "payable": payable}

    @staticmethod
    def after_rules(s: State) -> Literal["decide", "retrieve"]:
        """Skip LLM retrieval entirely on deterministic rejections or suspected injection."""
        return "decide" if s["injection"] or any(r.outcome == "REJECT" for r in s["rules"]) else "retrieve"

    def n_retrieve(self, s: State) -> dict[str, Any]:
        """Retrieve policy-isolated candidate clauses with query relaxation on retries."""
        c, attempt = s["claim"], s["attempt"]
        base = f"{c.diagnosis} {c.procedure}".strip()
        query = f"exclusion or not covered: {base}" if attempt == 0 else base  # retry = rewritten query + larger K
        return {"hits": self.r.search(query, c.policy_id, settings.top_k + 3 * attempt, settings.k_candidates)}

    def n_generate(self, s: State) -> dict[str, Any]:
        """Ask the LLM whether any retrieved exclusion clause applies."""
        c = s["claim"]
        payload = {
            "task": "exclusion_check",
            "question": f"Does any exclusion clause apply to: {c.diagnosis} / {c.procedure}?",
            "claim_data": {
                "diagnosis": c.diagnosis,
                "procedure": c.procedure,
                "is_accident": c.is_accident,
                "summary": s["summary"][:1500],
            },
            "rule_findings": [
                {"rule": r.rule_id, "clause": r.clause_id, "outcome": r.outcome, "detail": r.detail}
                for r in s["rules"]
            ],
            "clauses": self._clauses_payload(s["hits"]),
        }
        out, sha = self._llm_json(payload)
        return {"out": out, "prompt_sha": sha, "llm_calls": s["llm_calls"] + 1}

    @staticmethod
    def n_validate(s: State) -> dict[str, Any]:
        """Enforce the 5 grounding gates against the retrieved clauses and rule findings."""
        clauses = {hit["clause"].clause_id: hit["clause"] for hit in s["hits"]}
        extra = " ".join(r.detail for r in s["rules"]) + " " + json.dumps(s["claim"].model_dump(mode="json"))
        errs = grounding_errors(s["out"], clauses, extra, "exclusion_check")
        return {"errors": errs, "attempt": s["attempt"] + (1 if errs else 0)}

    @staticmethod
    def after_validate(s: State) -> Literal["retrieve", "decide"]:
        """Retry retrieval/generation up to max_retries when grounding fails."""
        return "retrieve" if s["errors"] and s["attempt"] <= settings.max_retries else "decide"

    def n_decide(self, s: State) -> dict[str, Any]:
        """Assemble the final Decision, Evidence list, and append-only audit entry."""
        c, rules, out, errs = s["claim"], s["rules"], s.get("out"), s.get("errors", [])
        rejects = [r for r in rules if r.outcome == "REJECT"]
        evidence = [self._ev("rule", cl, cl.text, r) for r in rules if (cl := self.r.get(c.policy_id, r.clause_id))]
        dec: Literal["APPROVE", "REJECT", "REFER_TO_HUMAN"]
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
                if cl is not None:
                    evidence.append(self._ev("rag", cl, cit["quote"]))
        else:
            dec, amount = "APPROVE", s["payable"]
            why = ["No applicable exclusion found in the retrieved clauses."] + [r.detail for r in rules if r.outcome == "ADJUST"]

        hits = s.get("hits", [])
        decision = Decision(
            claim_id=c.claim_id,
            decision=dec,
            payable_amount=amount,
            requires_human_signoff=dec != "APPROVE" or amount > settings.signoff_above,
            reasons=why,
            evidence=evidence,
            rule_results=[asdict(r) for r in rules],
            retrieval=self._retrieval_log(hits),
            audit={
                "ts": dt.datetime.now(dt.timezone.utc).isoformat(),
                "llm": getattr(self.llm, "name", "?"),
                "embedder": self.r.emb.name,
                "top_k": settings.top_k,
                "k_candidates": settings.k_candidates,
                "llm_calls": s["llm_calls"],
                "prompt_sha256": s.get("prompt_sha"),
                "policy_version": evidence[0].version if evidence else None,
            },
        )
        audit.write({"type": "adjudication", **decision.model_dump(mode="json")})
        return {"decision": decision}

    def _build(self) -> Any:
        """Compile the LangGraph adjudication state machine."""
        graph = StateGraph(State)
        for name, fn in (
            ("guard", self.n_guard),
            ("rules", self.n_rules),
            ("retrieve", self.n_retrieve),
            ("generate", self.n_generate),
            ("validate", self.n_validate),
            ("decide", self.n_decide),
        ):
            graph.add_node(name, fn)
        graph.add_edge(START, "guard")
        graph.add_edge("guard", "rules")
        graph.add_conditional_edges("rules", self.after_rules, {"decide": "decide", "retrieve": "retrieve"})
        graph.add_edge("retrieve", "generate")
        graph.add_edge("generate", "validate")
        graph.add_conditional_edges("validate", self.after_validate, {"retrieve": "retrieve", "decide": "decide"})
        graph.add_edge("decide", END)
        return graph.compile()

    def _require_policy(self, policy_id: str) -> None:
        """Raise UnknownPolicy if the requested policy is not loaded."""
        if not self.r.has_policy(policy_id):
            raise UnknownPolicy(policy_id)

    # ---------- public API ----------
    def adjudicate(self, claim: Claim) -> Decision:
        """Adjudicate a claim using deterministic rules and grounded exclusion checks."""
        self._require_policy(claim.policy_id)
        return self.graph.invoke({"claim": claim})["decision"]

    def ask(self, policy_id: str, question: str, top_k: int | None = None) -> Answer:
        """Plain grounded Q&A over the policy (the RAG PoC), with the same validator and an abstain path."""
        self._require_policy(policy_id)
        errs: list[str] = []
        hits: list[dict[str, Any]] = []
        for attempt in range(settings.max_retries + 1):
            hits = self.r.search(question, policy_id, (top_k or settings.top_k) + 3 * attempt, settings.k_candidates)
            if not self.r.has_evidence(hits):
                ans = Answer(
                    answerable=False,
                    answer="Not found in the policy wording. Refer to an adjudicator.",
                    citations=[],
                    retrieval=self._retrieval_log(hits),
                )
                break
            out, _ = self._llm_json({"task": "qa", "question": question, "clauses": self._clauses_payload(hits)})
            errs = grounding_errors(out, {hit["clause"].clause_id: hit["clause"] for hit in hits}, "", "qa")
            if not errs:
                cites: list[Evidence] = []
                for cit in out["citations"]:
                    cl = self.r.get(policy_id, str(cit["clause_id"]))
                    if cl is not None:
                        cites.append(self._ev("rag", cl, cit["quote"]))
                ans = Answer(
                    answerable=bool(out["answerable"]),
                    answer=out["answer"] if out["answerable"] else "Not found in the policy wording. Refer to an adjudicator.",
                    citations=cites,
                    retrieval=self._retrieval_log(hits),
                )
                break
        else:
            ans = Answer(
                answerable=False,
                answer="Could not produce a grounded answer. Refer to an adjudicator.",
                citations=[],
                retrieval=self._retrieval_log(hits),
                errors=errs,
            )
        audit.write(
            {
                "type": "qa",
                "claim_id": "qa",
                "question": question,
                "answerable": ans.answerable,
                "cited": [c.clause_id for c in ans.citations],
                "errors": ans.errors,
            }
        )
        return ans


def build_agent() -> ClaimAgent:
    """Instantiate the configured embedder, LLM client, retriever, and ClaimAgent."""
    embedders: dict[str, type[Embedder]] = {"local": LocalEmbedder, "bedrock": BedrockEmbedder}
    if settings.embed_backend not in embedders:
        raise ValueError(f"Unsupported EMBED_BACKEND={settings.embed_backend!r}; expected one of {sorted(embedders)}")
    emb = embedders[settings.embed_backend]()

    backends: dict[str, type[LLMClient]] = {"mock": MockLLM, "bedrock": BedrockLLM, "groq": GroqLLM}
    if settings.llm_backend not in backends:
        raise ValueError(f"Unsupported LLM_BACKEND={settings.llm_backend!r}; expected one of {sorted(backends)}")
    llm = backends[settings.llm_backend]()
    return ClaimAgent(HybridRetriever(load_policies(settings.policy_dir), emb), llm)
