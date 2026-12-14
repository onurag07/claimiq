import datetime as dt
import json
import os
import sys
import time

from .config import settings


def write(record: dict) -> None:
    """Append-only audit trail: stdout (-> CloudWatch), local JSONL, and optional S3 copy. No raw PII is logged."""
    line = json.dumps(record, ensure_ascii=False, default=str)
    print(line, file=sys.stdout, flush=True)
    os.makedirs(os.path.dirname(settings.audit_path) or ".", exist_ok=True)
    with open(settings.audit_path, "a", encoding="utf-8") as f:
        f.write(line + "\n")
    if settings.audit_bucket:
        import boto3
        key = f"audit/{dt.date.today()}/{record.get('claim_id', 'qa')}-{int(time.time() * 1000)}.json"
        boto3.client("s3").put_object(Bucket=settings.audit_bucket, Key=key, Body=line.encode())
