import os
from dataclasses import dataclass
from pathlib import Path


def _load_dotenv() -> None:
    """Load key=value pairs from .env without overriding already-exported env vars."""
    for candidate in (Path.cwd() / ".env", Path(__file__).resolve().parent.parent / ".env"):
        if not candidate.is_file():
            continue
        for raw in candidate.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            key, val = key.strip(), val.strip()
            if len(val) >= 2 and val[0] == val[-1] and val[0] in ('"', "'"):
                val = val[1:-1]
            if key:
                os.environ.setdefault(key, val)
        break


_load_dotenv()


@dataclass(frozen=True)
class Settings:
    llm_backend: str = os.getenv("LLM_BACKEND", "mock")        # mock | bedrock | groq
    embed_backend: str = os.getenv("EMBED_BACKEND", "local")    # local | bedrock
    aws_region: str = os.getenv("AWS_REGION", "ap-south-1")
    bedrock_model_id: str = os.getenv("BEDROCK_MODEL_ID", "")   # inference-profile / model id from Bedrock console
    bedrock_embed_id: str = os.getenv("BEDROCK_EMBED_ID", "amazon.titan-embed-text-v2:0")
    groq_api_key: str = os.getenv("GROQ_API_KEY", "")
    groq_model: str = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
    groq_base_url: str = os.getenv("GROQ_BASE_URL", "https://api.groq.com/openai/v1")
    policy_dir: str = os.getenv("POLICY_DIR", "data/policies")
    audit_path: str = os.getenv("AUDIT_PATH", "audit/audit.jsonl")
    audit_bucket: str = os.getenv("AUDIT_BUCKET", "")           # optional S3 bucket for immutable audit copies
    api_key: str = os.getenv("API_KEY", "")
    k_candidates: int = int(os.getenv("K_CANDIDATES", "20"))    # per retriever, before fusion
    top_k: int = int(os.getenv("TOP_K", "5"))                   # clauses sent to the LLM
    max_retries: int = int(os.getenv("MAX_RETRIES", "1"))       # self-correction loops
    signoff_above: float = float(os.getenv("SIGNOFF_ABOVE", "200000"))


settings = Settings()
