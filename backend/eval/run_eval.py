"""Offline evaluation harness: retrieval quality (Recall@K, MRR), abstain calibration, decision accuracy, citation validity.
Run:  python -m eval.run_eval      (uses whatever LLM_BACKEND / EMBED_BACKEND is set)"""

import json
import os
import time
from pathlib import Path

POLICY_ID = "RHP-2026"


def main() -> None:
    """Run retrieval, evidence-gate, and end-to-end adjudication benchmarks against golden.json."""
    os.environ.setdefault("AUDIT_PATH", "/tmp/claimiq_eval_audit.jsonl")

    from app.agent import build_agent
    from app.models import Claim
    from app.validator import norm

    golden = json.loads((Path(__file__).parent / "golden.json").read_text(encoding="utf-8"))
    agent = build_agent()

    print("== Retrieval: Recall@K / MRR (hybrid BM25+dense, RRF) ==")
    for k in (1, 3, 5, 8):
        hit, rr = 0, 0.0
        for item in golden["retrieval"]:
            ids = [h["clause"].clause_id for h in agent.r.search(item["q"], POLICY_ID, k, 20)]
            pos = next((i for i, cid in enumerate(ids, 1) if cid in item["gold"]), None)
            hit += int(pos is not None)
            rr += 1 / pos if pos else 0.0
        total = len(golden["retrieval"])
        print(f"  K={k}: recall={hit / total:.2f}  MRR={rr / total:.2f}")

    print("== Evidence gate: dense/bm25 max score, in-scope vs out-of-scope ==")

    def gate_scores(query: str) -> tuple[float, float]:
        hits = agent.r.search(query, POLICY_ID, 5, 20)
        return max(x["dense"] for x in hits), max(x["bm25"] for x in hits)

    in_scores = [gate_scores(item["q"]) for item in golden["retrieval"]]
    out_scores = [gate_scores(query) for query in golden["out_of_scope"]]
    abstained = sum(
        not agent.r.has_evidence(agent.r.search(query, POLICY_ID, 5, 20))
        for query in golden["out_of_scope"]
    )
    kept = sum(
        agent.r.has_evidence(agent.r.search(item["q"], POLICY_ID, 5, 20))
        for item in golden["retrieval"]
    )
    print(f"  in-scope  min dense={min(d for d, _ in in_scores):.3f}  min bm25={min(b for _, b in in_scores):.2f}")
    print(f"  out-scope max dense={max(d for d, _ in out_scores):.3f}  max bm25={max(b for _, b in out_scores):.2f}")
    print(
        f"  current min_sim={agent.r.emb.min_sim}  -> abstains correctly on {abstained}/{len(out_scores)} out-of-scope, "
        f"keeps {kept}/{len(in_scores)} in-scope"
    )

    print("== Adjudication: decision accuracy, citation validity, latency ==")
    ok, cites, valid, latencies = 0, 0, 0, []
    for item in golden["claims"]:
        t0 = time.perf_counter()
        decision = agent.adjudicate(Claim(**item["claim"]))
        latencies.append(time.perf_counter() - t0)
        ok += int(decision.decision == item["expect"])
        for ev in decision.evidence:
            cites += 1
            clause = agent.r.get(ev.policy_id, ev.clause_id)
            valid += int(bool(clause) and norm(ev.quote) in norm(clause.text) and ev.chunk_sha == clause.sha)
        flag = "OK " if decision.decision == item["expect"] else "BAD"
        print(
            f"  {flag} {item['name']:<22} -> {decision.decision:<15} "
            f"paid={decision.payable_amount:>9.2f}  llm_calls={decision.audit['llm_calls']}"
        )
    p50_ms = sorted(latencies)[len(latencies) // 2] * 1000
    print(
        f"  decision accuracy={ok}/{len(golden['claims'])}  "
        f"citation validity={valid}/{cites}  p50 latency={p50_ms:.0f} ms"
    )


if __name__ == "__main__":
    main()
