#!/usr/bin/env bash
# Run ON the EC2 instance (Amazon Linux 2023). The instance role must allow ECR pull, bedrock:InvokeModel,
# CloudWatch Logs and ssm:GetParameter (see deploy/iam-policy.json).
set -euo pipefail
REGION="${AWS_REGION:-ap-south-1}"; REPO="${ECR_REPO:-claimiq}"
LLM_BACKEND="${LLM_BACKEND:-bedrock}"
EMBED_BACKEND="${EMBED_BACKEND:-bedrock}"
ACCOUNT="$(aws sts get-caller-identity --query Account --output text)"
IMAGE="${ACCOUNT}.dkr.ecr.${REGION}.amazonaws.com/${REPO}:latest"

sudo dnf install -y docker && sudo systemctl enable --now docker
aws ecr get-login-password --region "$REGION" | sudo docker login --username AWS --password-stdin "${ACCOUNT}.dkr.ecr.${REGION}.amazonaws.com"

API_KEY="$(aws ssm get-parameter --name /claimiq/api_key --with-decryption --query Parameter.Value --output text --region "$REGION")"
GROQ_API_KEY_VAL="${GROQ_API_KEY:-}"
if [[ "$LLM_BACKEND" == "groq" && -z "$GROQ_API_KEY_VAL" ]]; then
  GROQ_API_KEY_VAL="$(aws ssm get-parameter --name /claimiq/groq_api_key --with-decryption --query Parameter.Value --output text --region "$REGION")"
fi
if [[ "$LLM_BACKEND" == "bedrock" ]]; then
  : "${BEDROCK_MODEL_ID:?export BEDROCK_MODEL_ID first}"
fi

sudo tee /etc/claimiq.env >/dev/null <<ENV
LLM_BACKEND=${LLM_BACKEND}
EMBED_BACKEND=${EMBED_BACKEND}
AWS_REGION=${REGION}
BEDROCK_MODEL_ID=${BEDROCK_MODEL_ID:-}
GROQ_API_KEY=${GROQ_API_KEY_VAL}
GROQ_MODEL=${GROQ_MODEL:-llama-3.3-70b-versatile}
API_KEY=${API_KEY}
AUDIT_BUCKET=${AUDIT_BUCKET:-}
ENV
sudo chmod 600 /etc/claimiq.env

sudo docker pull "$IMAGE"
sudo docker rm -f claimiq 2>/dev/null || true
sudo docker run -d --name claimiq --restart unless-stopped -p 80:8000 --env-file /etc/claimiq.env \
  --log-driver=awslogs --log-opt awslogs-region="$REGION" --log-opt awslogs-group=/claimiq --log-opt awslogs-create-group=true \
  "$IMAGE"
sleep 5 && curl -s localhost/health
