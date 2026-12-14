# Interview answers (say these only for what you actually built and ran)

## How did you prevent hallucination?
I used layers, so no single failure can cause a wrong payout.
1. **Keep the LLM away from the risky parts.** Waiting periods, room-rent proportion, co-pay and sum-insured cap are in a deterministic rules engine. The LLM never calculates money or dates.
2. **Narrow retrieval.** One clause = one chunk with metadata. I filter by policy id before ranking, run BM25 + dense search, fuse with RRF, and send only Top-5 clauses. If nothing is close enough, the system abstains.
3. **Constrained generation.** Closed-book prompt, temperature 0, JSON only. Every assertion must carry a clause_id and a verbatim quote.
4. **Validator after generation.** It rejects phantom clause ids, quotes that are not exact text of the clause, assertions with no citation, a denial that does not cite an exclusion clause, and numbers that are not in the clauses, rules or claim. On failure: one retry with a rewritten query and larger K, then escalate to a human.
5. **Asymmetric autonomy.** The LLM can only flag a possible exclusion. Deterministic rejects are automatic; interpretive denials go to an adjudicator.
6. **Input safety.** PII is redacted before the LLM call; claim text is treated as data and screened for prompt injection.
7. **Proof.** A golden set plus tests with fake LLMs that invent clause ids and quotes, to show the validator blocks them.

## How did you provide source-clause traceability?
- Ingestion keeps `policy_id, version, clause_id, section, page, source_uri` and a SHA-256 fingerprint for every clause.
- Every rule is mapped to a clause id, so even rule-based decisions point to policy wording.
- Each decision returns `evidence[]`: clause id, page, version, exact quote, chunk hash, and whether it came from a rule or from RAG. RAG quotes are checked as exact substrings.
- `GET /clauses/{policy}/{clause}` opens the source clause.
- Each decision writes an audit record: retrieved clause ids with scores, prompt hash, model id, embedder, policy version, timestamp. It goes to CloudWatch and optionally S3 (versioned / Object Lock), so an auditor can replay it.

## RAG vs Rules Engine for health claims?
| | Rules engine | RAG (LLM + retrieval) |
|---|---|---|
| Best at | Structured, numeric checks: waiting periods, sub-limits, co-pay, sum insured | Free text: matching a diagnosis or discharge note to exclusion wording, explaining clauses, policy Q&A |
| Output | Exact, repeatable, easy to audit | Probabilistic, needs validation |
| Change | Code/config change per product or regulation change | Re-ingest the new policy document |
| Weakness | Brittle for new wording and edge cases | Hallucination, non-determinism, token cost and latency |
**My answer: hybrid. Rules decide, RAG explains and flags.** Money and hard rejections come from rules; RAG handles wording and gives cited explanations; anything uncertain goes to a human.

## What is Top-K and how did you choose it?
Retrieve 20 candidates from each retriever, fuse with RRF, send the best K=5 to the LLM. Small K risks missing an exclusion clause; large K adds noise, cost and "lost in the middle" errors. I tuned it with Recall@K and MRR on a golden question set (`eval/run_eval.py`), and the retry loop widens K by 3 when the validator fails. For claims I favour recall, because the validator and the human step handle the extra noise.

## What makes your RAG "agentic" (aRAG)?
A single-pass RAG retrieves once and answers. Mine is a LangGraph state machine that (1) routes: a deterministic reject skips retrieval and the LLM, (2) uses tools: the rules engine and the retriever, (3) checks itself: the validator can send it back to retrieve with a rewritten query, (4) knows when to stop: it abstains or escalates instead of guessing.

## Be honest about the numbers
The PoC runs on a small synthetic policy with offline test doubles. Do not quote its Recall/accuracy figures as results.
Run `eval/run_eval.py` with `bedrock` backends on real public policy wordings, then quote your own measured numbers.
