# ClaimIQ — Retail Health Insurance Claims (Agentic RAG + Rules Engine)

Python PoC: deterministic rules engine decides money and rejections, hybrid RAG finds and explains policy clauses,
a validator blocks ungrounded LLM output, and every decision carries clause-level evidence + an audit record.
The sample policies in `backend/data/policies/rhp_2026.txt` and `backend/data/policies/shp_2026.txt` are **synthetic** (not any real insurer's wording).

## Architecture
```
Claim JSON -> [guard: PII redact + injection screen] -> [rules engine: waiting periods, room rent, co-pay, SI cap]
   rule REJECT or injection flag ----------------------------------------------------> [decide]
   otherwise -> [retrieve: policy filter -> BM25 + dense -> RRF -> Top-K] -> [generate: JSON + clause_id + verbatim quote]
             -> [validate: 5 grounding gates] --fail & retries left--> back to retrieve (rewritten query, K+3)
                                              --pass or retries over--> [decide] -> Decision + evidence[] + audit log
```
Decisions: `APPROVE` (rules pass + no exclusion found), `REJECT` (deterministic rule only), `REFER_TO_HUMAN`
(possible exclusion, injection, or no grounded answer). The LLM can never deny a claim on its own.

## Run locally

### Option 1: Offline test doubles (no API key or AWS needed)
```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
python -m pytest                 # offline tests incl. hallucination-blocking tests
python -m eval.run_eval          # Recall@K, evidence-gate calibration, decision accuracy, citation validity
API_KEY=dev uvicorn app.api:app --reload
curl -s localhost:8000/policy/ask -H 'x-api-key: dev' -H 'content-type: application/json' \
  -d '{"question":"Is IVF treatment payable?"}'
```

### Option 2: Run locally with Groq API key
```bash
cd backend
cp .env.example .env
# Edit backend/.env and set:
#   LLM_BACKEND=groq
#   EMBED_BACKEND=local
#   GROQ_API_KEY=gsk_...
#   GROQ_MODEL=llama-3.3-70b-versatile
#   API_KEY=dev

source .venv/bin/activate
pip install -r requirements-dev.txt
uvicorn app.api:app --reload
```
Test with the loaded policies (`RHP-2026` and `SHP-2026`):
```bash
curl -s localhost:8000/health
curl -s localhost:8000/policies -H 'x-api-key: dev'
curl -s localhost:8000/policy/ask -H 'x-api-key: dev' -H 'content-type: application/json' \
  -d '{"policy_id":"SHP-2026","question":"Are robotic surgeries covered?"}'
```
`LLM_BACKEND=mock` and `EMBED_BACKEND=local` are offline test doubles. Real semantic retrieval quality on AWS uses `EMBED_BACKEND=bedrock`.

## Next.js Frontend (Local & AWS Amplify)
The Next.js App Router UI lives in `frontend/` and proxies requests server-side to the FastAPI backend (`CLAIMIQ_API_URL`, `CLAIMIQ_API_KEY`):
```bash
# Terminal 1: backend
cd backend && API_KEY=dev uvicorn app.api:app --reload

# Terminal 2: frontend
cd frontend && cp .env.example .env.local && npm install && npm run dev
```
Open http://localhost:3000. Root `amplify.yml` configures AWS Amplify Hosting (`appRoot: frontend`); see [docs/AMPLIFY_DEPLOYMENT.md](docs/AMPLIFY_DEPLOYMENT.md).

## CI/CD & Deploy on AWS
- **CI/CD pipeline**: [.github/workflows/ci-cd.yml](.github/workflows/ci-cd.yml) runs `pytest`, `eval.run_eval`, and a Docker container smoke check on every push/PR, and deploys to ECR + ECS/EC2 via AWS OIDC when enabled.
- **Full AWS deployment guide**: see [docs/AWS_DEPLOYMENT.md](docs/AWS_DEPLOYMENT.md).

Quick EC2 + ECR deployment summary:
1. **Bedrock access**: in the Bedrock console, complete model access / use-case form for your Claude model. Find the id:
   `aws bedrock list-inference-profiles --region ap-south-1` (or `list-foundation-models`). Titan embeddings id: `amazon.titan-embed-text-v2:0`.
2. **Secrets**: `aws ssm put-parameter --name /claimiq/api_key --type SecureString --value '<long-random>'`
3. **Audit bucket** (optional): `aws s3 mb s3://<bucket>`; enable versioning (and Object Lock if you want WORM).
4. **IAM role for EC2**: create a role from `deploy/iam-policy.json` + `AmazonEC2ContainerRegistryReadOnly`; attach as instance profile.
5. **Push image**: `AWS_REGION=ap-south-1 ./deploy/deploy.sh`
6. **Launch EC2**: Amazon Linux 2023, t3.small, the role above, security group: 80/443 from anywhere, 22 from *your IP only*.
7. **On the instance**: `export BEDROCK_MODEL_ID=<id> AUDIT_BUCKET=<bucket>; bash deploy/ec2_bootstrap.sh`
8. **Test**: `curl http://<public-ip>/health` then the `/policy/ask` and `/claims/adjudicate` calls with `x-api-key`.
9. **HTTPS**: put Caddy/nginx (Let's Encrypt) or an ALB + ACM certificate in front; never expose port 80 with a real API key.
10. **Cost control**: AWS Budgets alert, stop the instance when not demoing. Bedrock bills per token.
Scale-up path: ECS Fargate behind an ALB, policies in S3, vectors in RDS Postgres + pgvector (or OpenSearch), async intake via SQS.

## Files
`backend/app/rules.py` deterministic rules (each mapped to a clause) · `backend/app/retriever.py` hybrid BM25+dense+RRF ·
`backend/app/agent.py` LangGraph agent + validator loop · `backend/app/validator.py` grounding gates · `backend/app/guardrails.py` PII/injection ·
`backend/app/audit.py` stdout/JSONL/S3 audit · `backend/eval/` golden set + harness · `backend/tests/` · `frontend/` Next.js App Router UI · `deploy/` ECR/EC2/IAM.

## Production hardening checklist (not in the PoC)
Presidio for PII, Textract/OCR for bills and discharge summaries, reranker (cross-encoder) after RRF, Bedrock Guardrails
contextual-grounding check as an extra layer, rate limiting, per-tenant auth (JWT/OAuth2), pgvector persistence instead of
re-embedding at startup, long-clause sub-splitting, policy version effective-date filtering, human-review UI.
Convert real PDFs with `pdftotext -layout` (poppler-utils), then adapt the regexes in `backend/app/ingest.py`.
