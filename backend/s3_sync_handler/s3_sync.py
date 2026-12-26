"""AWS Lambda handler for real-time versioned Amazon S3 state persistence."""

import json
import os
from datetime import datetime, timezone
from typing import Any, Dict

import boto3

AWS_REGION = os.environ.get("AWS_REGION_TARGET", "ap-south-1")
S3_BUCKET = os.environ.get("S3_STATE_BUCKET", "nammaneru-sustainability-2026-ap-south-1")

s3 = boto3.client("s3", region_name=AWS_REGION)


def lambda_handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    body = event.get("body", "{}")
    payload = json.loads(body) if isinstance(body, str) else body

    city = payload.get("city", "bengaluru")
    shock = payload.get("climate_shock", "baseline")
    trigger = str(payload.get("change_reason", "ui_mutation"))[:120]
    s3_key = f"state/{city}/{shock}/active_project_state.json"

    record = {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "change_reason": trigger,
        "city": city,
        "climate_shock": shock,
        "state": payload.get("payload", payload),
    }

    resp = s3.put_object(
        Bucket=S3_BUCKET,
        Key=s3_key,
        Body=json.dumps(record, indent=2).encode("utf-8"),
        ContentType="application/json",
        Metadata={"trigger": trigger},
    )

    return {
        "statusCode": 200,
        "headers": {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"},
        "body": json.dumps(
            {
                "status": "SYNCED_AWS_S3",
                "bucket": S3_BUCKET,
                "key": s3_key,
                "etag": resp.get("ETag"),
                "version_id": resp.get("VersionId"),
            }
        ),
    }
