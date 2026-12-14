"""Runtime configuration loaded from environment variables and optional .env files."""

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

_BACKEND_DIR = Path(__file__).resolve().parent.parent


def _load_dotenv() -> None:
    """Load key=value pairs from .env without overriding already-exported env vars."""
    for candidate in (Path.cwd() / ".env", _BACKEND_DIR / ".env", _BACKEND_DIR.parent / ".env"):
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


def _resolve_default(rel: str) -> str:
    """Resolve a data/audit path relative to CWD when present, else backend root."""
    cwd_path = Path.cwd() / rel
    if cwd_path.exists():
        return rel
    return str(_BACKEND_DIR / rel)


_load_dotenv()


@dataclass(frozen=True)
class Settings:
    """Immutable application settings resolved from environment variables."""

    llm_backend: str = os.getenv("LLM_BACKEND", "mock")        # mock | bedrock | groq
    embed_backend: str = os.getenv("EMBED_BACKEND", "local")    # local | bedrock
    aws_region: str = os.getenv("AWS_REGION", "ap-south-1")
    bedrock_model_id: str = os.getenv("BEDROCK_MODEL_ID", "")   # inference-profile / model id from Bedrock console
    bedrock_embed_id: str = os.getenv("BEDROCK_EMBED_ID", "amazon.titan-embed-text-v2:0")
    groq_api_key: str = os.getenv("GROQ_API_KEY", "")
    groq_model: str = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
    groq_base_url: str = os.getenv("GROQ_BASE_URL", "https://api.groq.com/openai/v1")
    policy_dir: str = os.getenv("POLICY_DIR") or _resolve_default("data/policies")
    audit_path: str = os.getenv("AUDIT_PATH") or _resolve_default("audit/audit.jsonl")
    audit_bucket: str = os.getenv("AUDIT_BUCKET", "")           # optional S3 bucket for immutable audit copies
    api_key: str = os.getenv("API_KEY", "")
    k_candidates: int = int(os.getenv("K_CANDIDATES", "20"))    # per retriever, before fusion
    top_k: int = int(os.getenv("TOP_K", "5"))                   # clauses sent to the LLM
    max_retries: int = int(os.getenv("MAX_RETRIES", "1"))       # self-correction loops
    signoff_above: float = float(os.getenv("SIGNOFF_ABOVE", "200000"))


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the cached singleton settings instance."""
    return Settings()


settings: Settings = get_settings()
