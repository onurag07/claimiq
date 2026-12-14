# ClaimIQ — AWS Deployment Guide

This document provides step-by-step instructions to deploy **ClaimIQ** to AWS using Docker, Amazon ECR, AWS SSM Parameter Store, S3, CloudWatch Logs, and the GitHub Actions CI/CD pipeline (`.github/workflows/ci-cd.yml`).

---

## 1. Architecture & Deployment Options

ClaimIQ is a stateless FastAPI container (`backend/Dockerfile`) that loads policy documents from `backend/data/policies/` at startup and writes audit events to `stdout` (CloudWatch Logs), local JSONL, and optionally S3.

### Compute Options
| Option | Best For | Pros | Cons |
|---|---|---|---|
| **Option A: EC2 + Docker + ECR** | PoC / Demo / Low cost | Uses `deploy/deploy.sh` & `deploy/ec2_bootstrap.sh`; single `t3.small` instance | Single point of failure; manual TLS proxy setup |
| **Option B: ECS Fargate + ALB + ACM** | Production | Managed containers, zero-downtime rolling deploys, HTTPS termination at ALB, auto-scaling | Higher baseline cost (ALB + NAT/public subnets) |

### LLM & Embedding Backends on AWS
| Backend Mode | Env Vars | Notes |
|---|---|---|
| **Amazon Bedrock (AWS-native)** | `LLM_BACKEND=bedrock`, `EMBED_BACKEND=bedrock`, `BEDROCK_MODEL_ID=...` | IAM role auth (no API keys); data stays in AWS region; Titan V2 semantic embeddings |
| **Groq API on AWS** | `LLM_BACKEND=groq`, `EMBED_BACKEND=local`, `GROQ_API_KEY=...` | Very fast inference; store `GROQ_API_KEY` in SSM Parameter Store (`/claimiq/groq_api_key`) |

---

## 2. Prerequisites

1. **AWS CLI v2** configured with permissions for ECR, IAM, SSM, S3, CloudWatch, and EC2 or ECS.
2. **Docker** (with `buildx` for `linux/amd64` if building from Apple Silicon / ARM).
3. **Target AWS Region** (examples below use `ap-south-1`; adjust `AWS_REGION` as needed).
4. **If using Bedrock**: Enable model access / complete use-case form in the Amazon Bedrock console and find your inference profile or model ID:
   ```bash
   aws bedrock list-inference-profiles --region ap-south-1
   ```

Set common shell variables for the commands below:
```bash
export AWS_REGION=ap-south-1
export AWS_ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
export ECR_REPO=claimiq
export AUDIT_BUCKET="claimiq-audit-${AWS_ACCOUNT_ID}-${AWS_REGION}"
```

---

## 3. Store Secrets in AWS SSM Parameter Store

Never bake API keys into Docker images or commit `.env` files.

```bash
# API key required by clients calling /claims/adjudicate, /policy/ask, /policies, /clauses/*
aws ssm put-parameter \
  --region "$AWS_REGION" \
  --name /claimiq/api_key \
  --type SecureString \
  --value "<replace-with-long-random-secret>" \
  --overwrite

# Only required if deploying with LLM_BACKEND=groq
aws ssm put-parameter \
  --region "$AWS_REGION" \
  --name /claimiq/groq_api_key \
  --type SecureString \
  --value "<replace-with-your-groq-api-key>" \
  --overwrite
```

---

## 4. Create the S3 Audit Bucket (Recommended)

```bash
aws s3api create-bucket \
  --bucket "$AUDIT_BUCKET" \
  --region "$AWS_REGION" \
  --create-bucket-configuration LocationConstraint="$AWS_REGION"

aws s3api put-bucket-versioning \
  --bucket "$AUDIT_BUCKET" \
  --versioning-configuration Status=Enabled

aws s3api put-public-access-block \
  --bucket "$AUDIT_BUCKET" \
  --public-access-block-configuration \
    BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true
```

---

## 5. Create IAM Roles & Policies

### 5.1 Application Runtime Role (EC2 Instance Role or ECS Task Role)
Update `deploy/iam-policy.json` (replace `YOUR-AUDIT-BUCKET` with `$AUDIT_BUCKET`) or create the policy inline:

```bash
sed "s/YOUR-AUDIT-BUCKET/${AUDIT_BUCKET}/g" deploy/iam-policy.json > /tmp/claimiq-iam-policy.json

aws iam create-policy \
  --policy-name ClaimIQRuntimePolicy \
  --policy-document file:///tmp/claimiq-iam-policy.json
```

- **For EC2**: Create an IAM role `ClaimIQEC2Role` trusted by `ec2.amazonaws.com`, attach `ClaimIQRuntimePolicy`, `AmazonEC2ContainerRegistryReadOnly`, and `AmazonSSMManagedInstanceCore` (needed for SSM-based CI/CD deploys), and create an instance profile.
- **For ECS Fargate**:
  - **Task Execution Role** (`ecsTaskExecutionRole`): attach `AmazonECSTaskExecutionRolePolicy` + `ssm:GetParameters` on `arn:aws:ssm:${AWS_REGION}:${AWS_ACCOUNT_ID}:parameter/claimiq/*` (to inject SSM secrets into container env vars).
  - **Task Role**: attach `ClaimIQRuntimePolicy` (for `bedrock:InvokeModel` and `s3:PutObject`).

---

## 6. Build and Push the Docker Image to ECR

```bash
AWS_REGION="$AWS_REGION" ECR_REPO="$ECR_REPO" ./deploy/deploy.sh
```

This script:
1. Creates the ECR repository with `scanOnPush=true` if it does not exist.
2. Logs Docker into ECR.
3. Builds `linux/amd64` from `backend/Dockerfile` and pushes `${AWS_ACCOUNT_ID}.dkr.ecr.${AWS_REGION}.amazonaws.com/claimiq:latest`.

---

## 7. Option A — Deploy on EC2 (Fastest PoC)

1. **Launch an EC2 instance**:
   - AMI: **Amazon Linux 2023** (x86_64)
   - Instance type: `t3.small` (2 vCPU, 2 GB RAM)
   - IAM instance profile: `ClaimIQEC2Role`
   - Security Group inbound rules:
     - Port `443` (and `80` if terminating TLS via Caddy/Nginx) from allowed CIDRs
     - Port `22` (SSH) from **your IP only** (or omit port 22 and use AWS SSM Session Manager)

2. **Bootstrap the container on the EC2 instance**:

   - **With Amazon Bedrock**:
     ```bash
     export AWS_REGION=ap-south-1
     export LLM_BACKEND=bedrock
     export EMBED_BACKEND=bedrock
     export BEDROCK_MODEL_ID="<your-bedrock-model-or-inference-profile-id>"
     export AUDIT_BUCKET="<your-audit-bucket>"
     bash deploy/ec2_bootstrap.sh
     ```

   - **With Groq API**:
     ```bash
     export AWS_REGION=ap-south-1
     export LLM_BACKEND=groq
     export EMBED_BACKEND=local
     export GROQ_MODEL=llama-3.3-70b-versatile
     export AUDIT_BUCKET="<your-audit-bucket>"
     bash deploy/ec2_bootstrap.sh
     ```

3. **Enable HTTPS**: Place **Caddy**, **Nginx + Certbot**, or an **Application Load Balancer (ALB) + ACM certificate** in front of the container. Never transmit a production `x-api-key` over plain HTTP.

---

## 8. Option B — Deploy on ECS Fargate + ALB (Production)

1. **Create CloudWatch Log Group**:
   ```bash
   aws logs create-log-group --log-group-name /ecs/claimiq --region "$AWS_REGION"
   ```

2. **Register an ECS Task Definition** (`claimiq-task.json`):
   - `family`: `claimiq`
   - `networkMode`: `awsvpc`, `requiresCompatibilities`: `["FARGATE"]`, `cpu`: `"512"`, `memory`: `"1024"`
   - `containerDefinitions[0]`:
     - `image`: `${AWS_ACCOUNT_ID}.dkr.ecr.${AWS_REGION}.amazonaws.com/claimiq:latest`
     - `portMappings`: `[{"containerPort": 8000, "protocol": "tcp"}]`
     - `healthCheck`: `["CMD-SHELL", "python -c \"import urllib.request as u; u.urlopen('http://127.0.0.1:8000/health')\" || exit 1"]`
     - `environment`:
       - `LLM_BACKEND` (`bedrock` or `groq`)
       - `EMBED_BACKEND` (`bedrock` or `local`)
       - `AWS_REGION` (`ap-south-1`)
       - `BEDROCK_MODEL_ID` (if Bedrock)
       - `GROQ_MODEL` (if Groq, e.g. `llama-3.3-70b-versatile`)
       - `AUDIT_BUCKET` (`$AUDIT_BUCKET`)
     - `secrets`:
       - `API_KEY` -> `arn:aws:ssm:${AWS_REGION}:${AWS_ACCOUNT_ID}:parameter/claimiq/api_key`
       - `GROQ_API_KEY` -> `arn:aws:ssm:${AWS_REGION}:${AWS_ACCOUNT_ID}:parameter/claimiq/groq_api_key` (if Groq)

3. **Create ALB + Target Group + ECS Service**:
   - Target Group: IP target type, HTTP port `8000`, health check path `/health`.
   - ALB Listener: HTTPS `:443` with ACM TLS certificate forwarding to the Target Group (optional `:80` -> `:443` redirect).
   - ECS Service: Fargate launch type, `desiredCount: 2` across 2 Availability Zones, security group allowing port `8000` only from the ALB security group.

---

## 9. Configure the GitHub Actions CI/CD Pipeline

The workflow in `.github/workflows/ci-cd.yml` runs tests, offline evals, and a Docker smoke test on every push/PR, and deploys to AWS on `main` (when enabled) or manual `workflow_dispatch`.

### 9.1 Create an OIDC Role for GitHub Actions
1. In IAM -> **Identity providers**, add `https://token.actions.githubusercontent.com` (audience: `sts.amazonaws.com`).
2. Create role `ClaimIQGitHubDeployRole` trusting your `repo:<OWNER>/<REPO>:ref:refs/heads/main`.
3. Grant permissions for:
   - `ecr:GetAuthorizationToken`, `ecr:BatchCheckLayerAvailability`, `ecr:CompleteLayerUpload`, `ecr:InitiateLayerUpload`, `ecr:PutImage`, `ecr:UploadLayerPart`, `ecr:CreateRepository`, `ecr:DescribeRepositories`
   - For ECS deploys: `ecs:UpdateService`, `ecs:DescribeServices`
   - For EC2 SSM deploys: `ssm:SendCommand`, `ssm:GetCommandInvocation`

### 9.2 Set GitHub Repository Variables
In GitHub -> **Settings -> Secrets and variables -> Actions -> Variables**:

| Variable | Example | Purpose |
|---|---|---|
| `AWS_DEPLOY_ENABLED` | `true` | Enables auto-deploy on push to `main` |
| `AWS_ROLE_ARN` | `arn:aws:iam::123456789012:role/ClaimIQGitHubDeployRole` | OIDC IAM role |
| `AWS_REGION` | `ap-south-1` | Target AWS region |
| `ECR_REPO` | `claimiq` | ECR repository name |
| `ECS_CLUSTER` | `claimiq-cluster` | *(ECS option)* ECS cluster name |
| `ECS_SERVICE` | `claimiq-service` | *(ECS option)* ECS service name |
| `EC2_INSTANCE_ID` | `i-0abc123456789def0` | *(EC2 option)* Used if ECS vars are unset |

---

## 10. Post-Deployment Verification

Replace `<BASE_URL>` with `https://your-domain` (ALB) or `http://<EC2-IP>`:

```bash
# 1. Health check (unauthenticated)
curl -fsS <BASE_URL>/health

# 2. List loaded policies (RHP-2026 and SHP-2026)
curl -fsS <BASE_URL>/policies -H "x-api-key: <YOUR_API_KEY>"

# 3. Ask a policy question against SHP-2026
curl -fsS <BASE_URL>/policy/ask \
  -H "x-api-key: <YOUR_API_KEY>" \
  -H "content-type: application/json" \
  -d '{"policy_id":"SHP-2026","question":"Are robotic surgeries covered?"}'

# 4. Adjudicate a claim
curl -fsS <BASE_URL>/claims/adjudicate \
  -H "x-api-key: <YOUR_API_KEY>" \
  -H "content-type: application/json" \
  -d '{
    "claim_id": "CLM-1001",
    "policy_id": "SHP-2026",
    "policy_start": "2023-01-01",
    "admission_date": "2026-06-01",
    "insured_age": 42,
    "diagnosis": "Maternity delivery",
    "procedure": "Caesarean section",
    "billed_amount": 85000,
    "sum_insured": 500000,
    "room_rent_per_day": 4500
  }'
```

---

## 11. Monitoring & Cost Control

- **Logs**: View structured JSON audit records in CloudWatch Logs (`/claimiq` for EC2 or `/ecs/claimiq` for ECS) and S3 (`s3://<AUDIT_BUCKET>/audit/`).
- **Budgets**: Set an AWS Budgets monthly cost alert before running Bedrock or ECS workloads.
- **Teardown**: Stop the EC2 instance or scale the ECS service `desiredCount` to `0` when idle, and delete unused ECR images via an ECR lifecycle policy.
