"""Offline evaluation harness: retrieval quality (Recall@K, MRR), abstain calibration, decision accuracy, citation validity.
Run:  python -m eval.run_eval      (uses whatever LLM_BACKEND / EMBED_BACKEND is set)"""
import json
import os
import time
from pathlib import Path

os.environ.setdefault("AUDIT_PATH", "/tmp/claimiq_eval_audit.jsonl")
from app.agent import build_agent  # noqa: E402
from app.models import Claim  # noqa: E402
from app.validator import norm  # noqa: E402

G = json.loads((Path(__file__).parent / "golden.json").read_text())
agent, PID = build_agent(), "RHP-2026"

print("== Retrieval: Recall@K / MRR (hybrid BM25+dense, RRF) ==")
for k in (1, 3, 5, 8):
    hit, rr = 0, 0.0
    for t in G["retrieval"]:
        ids = [h["clause"].clause_id for h in agent.r.search(t["q"], PID, k, 20)]
        pos = next((i for i, c in enumerate(ids, 1) if c in t["gold"]), None)
        hit += pos is not None
        rr += 1 / pos if pos else 0
    n = len(G["retrieval"])
    print(f"  K={k}: recall={hit / n:.2f}  MRR={rr / n:.2f}")

print("== Evidence gate: dense/bm25 max score, in-scope vs out-of-scope ==")
def gate_scores(q):
    h = agent.r.search(q, PID, 5, 20)
    return max(x["dense"] for x in h), max(x["bm25"] for x in h)
ins = [gate_scores(t["q"]) for t in G["retrieval"]]
out = [gate_scores(q) for q in G["out_of_scope"]]
print(f"  in-scope  min dense={min(d for d, _ in ins):.3f}  min bm25={min(b for _, b in ins):.2f}")
print(f"  out-scope max dense={max(d for d, _ in out):.3f}  max bm25={max(b for _, b in out):.2f}")
print(f"  current min_sim={agent.r.emb.min_sim}  -> abstains correctly on {sum(not agent.r.has_evidence(agent.r.search(q, PID, 5, 20)) for q in G['out_of_scope'])}/{len(out)} out-of-scope, "
      f"keeps {sum(agent.r.has_evidence(agent.r.search(t['q'], PID, 5, 20)) for t in G['retrieval'])}/{len(ins)} in-scope")

print("== Adjudication: decision accuracy, citation validity, latency ==")
ok, cites, valid, lat = 0, 0, 0, []
for t in G["claims"]:
    t0 = time.perf_counter()
    d = agent.adjudicate(Claim(**t["claim"]))
    lat.append(time.perf_counter() - t0)
    ok += d.decision == t["expect"]
    for e in d.evidence:
        cites += 1
        cl = agent.r.get(e.policy_id, e.clause_id)
        valid += bool(cl) and norm(e.quote) in norm(cl.text) and e.chunk_sha == cl.sha
    flag = "OK " if d.decision == t["expect"] else "BAD"
    print(f"  {flag} {t['name']:<22} -> {d.decision:<15} paid={d.payable_amount:>9.2f}  llm_calls={d.audit['llm_calls']}")
print(f"  decision accuracy={ok}/{len(G['claims'])}  citation validity={valid}/{cites}  p50 latency={sorted(lat)[len(lat) // 2] * 1000:.0f} ms")
