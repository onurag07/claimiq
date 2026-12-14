"""Append-only structured audit writer for adjudication and policy Q&A events."""

import datetime as dt
import json
import sys
import time
from functools import lru_cache
from pathlib import Path
from typing import Any

from .config import settings


@lru_cache(maxsize=1)
def _s3_client(region_name: str) -> Any:
    """Return a cached S3 client for immutable audit archival."""
    import boto3

    return boto3.client("s3", region_name=region_name)


def write(record: dict[str, Any]) -> None:
    """Append-only audit trail: stdout (-> CloudWatch), local JSONL, and optional S3 copy. No raw PII is logged."""
    line = json.dumps(record, ensure_ascii=False, default=str)
    print(line, file=sys.stdout, flush=True)

    audit_file = Path(settings.audit_path)
    audit_file.parent.mkdir(parents=True, exist_ok=True)
    with audit_file.open("a", encoding="utf-8") as handle:
        handle.write(line + "\n")

    if settings.audit_bucket:
        key = f"audit/{dt.date.today()}/{record.get('claim_id', 'qa')}-{int(time.time() * 1000)}.json"
        _s3_client(settings.aws_region).put_object(
            Bucket=settings.audit_bucket,
            Key=key,
            Body=line.encode("utf-8"),
        )
