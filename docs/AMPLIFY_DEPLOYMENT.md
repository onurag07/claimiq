# ClaimIQ Frontend — Local Dev & AWS Amplify Hosting Guide

The Next.js App Router frontend lives in `frontend/` and talks to the ClaimIQ FastAPI backend through server-side Route Handlers (`frontend/app/api/*`). That keeps `CLAIMIQ_API_KEY` and `CLAIMIQ_API_URL` out of the browser bundle and avoids CORS issues.

---

## 1. Run Locally (with Groq or Mock Backend)

### Terminal 1 — Start the FastAPI Backend
From `backend/`:
```bash
cd backend
source .venv/bin/activate
# Optional: copy .env.example to .env and configure GROQ_API_KEY
API_KEY=dev uvicorn app.api:app --reload --port 8000
```

### Terminal 2 — Start the Next.js Frontend
From `frontend/`:
```bash
cd frontend
cp .env.example .env.local
# .env.local defaults:
#   CLAIMIQ_API_URL=http://127.0.0.1:8000
#   CLAIMIQ_API_KEY=dev

npm install
npm run dev
```
Open **http://localhost:3000** in your browser.

What you can test locally:
- **Adjudicate Claim**: Run preset scenarios (`Standard Approval`, `Room Rent + Senior Co-pay`, `24-Month Specific Waiting Period`, `SHP-2026 Maternity Exclusion`, `Prompt Injection Guardrail`) or enter custom claim payloads.
- **Policy Q&A**: Query `RHP-2026` or `SHP-2026` with adjustable `top_k`.
- **Source Clause Verifier**: Click any `Clause X.Y` / `Verify Clause` button to inspect the canonical wording, page number, and SHA-256 fingerprint (`chunk_sha`).

---

## 2. Host on AWS Amplify

AWS Amplify Hosting detects Next.js SSR (`WEB_COMPUTE`) automatically and uses the monorepo configuration in root `amplify.yml` (`appRoot: frontend`).

### Step 1 — Ensure the ClaimIQ Backend is Reachable over HTTPS
Deploy the FastAPI backend to AWS (EC2 + Caddy/ALB or ECS Fargate + ALB) as documented in [`docs/AWS_DEPLOYMENT.md`](AWS_DEPLOYMENT.md), and note its public HTTPS URL (e.g., `https://api.claimiq.example.com`).

> **Important:** Amplify SSR compute runs in AWS and must reach `CLAIMIQ_API_URL` over the public internet (or via a public ALB). Use HTTPS so `x-api-key` is encrypted in transit.

### Step 2 — Connect Repository in AWS Amplify Console
1. Open **AWS Amplify** → **Create new app** → **Host web app**.
2. Connect your Git provider (GitHub / GitLab / Bitbucket) and select your branch (`main`).
3. Amplify will detect the monorepo `amplify.yml` at the repo root (`appRoot: frontend`). Confirm the build settings match `amplify.yml`.
4. Ensure the Node.js build image uses **Node 20+** (Amplify **Build settings → Build image settings → Live package updates** or `nvm use 20` if needed; Next.js 16 requires Node.js >= 20.9).

### Step 3 — Configure Amplify Environment Variables
In **Amplify Console → Hosting → Environment variables**, add:

| Key | Example Value | Purpose |
|---|---|---|
| `CLAIMIQ_API_URL` | `https://api.claimiq.example.com` | FastAPI backend base URL (server-side only) |
| `CLAIMIQ_API_KEY` | `<your-ssm-api-key>` | Matches `/claimiq/api_key` on the backend |

During build, `amplify.yml` writes `CLAIMIQ_API_URL` and `CLAIMIQ_API_KEY` into `frontend/.env.production` so Amplify's Next.js SSR runtime can read them in `frontend/app/api/*` Route Handlers.

### Step 4 — Deploy & Verify
Trigger a build in Amplify, then open the generated `https://<branch>.<app-id>.amplifyapp.com` URL:
1. Check the header status badge shows **ONLINE**, your backend LLM (`groq:...`, `bedrock:...`, or `mock-extractive`), and **54 clauses**.
2. Submit a claim in **Adjudicate Claim** and verify **Rule Engine** + **Verify Clause** drawer work end-to-end.
