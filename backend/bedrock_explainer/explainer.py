"""AWS Lambda handler using the 2026 Amazon Bedrock Converse API."""

import json
import os
from typing import Any, Dict

import boto3

AWS_REGION = os.environ.get("AWS_REGION_TARGET", "ap-south-1")
DEFAULT_MODEL = os.environ.get("BEDROCK_MODEL_ID", "apac.anthropic.claude-sonnet-4-6")

bedrock = boto3.client("bedrock-runtime", region_name=AWS_REGION)


def lambda_handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    body = event.get("body", "{}")
    portfolio = json.loads(body) if isinstance(body, str) else body
    model_id = portfolio.get("model_id", DEFAULT_MODEL)

    prompt = (
        f"You are the Principal Urban Climate Economist for {portfolio.get('city', 'Bengaluru')}.\n"
        f"Explain the constrained optimization allocation under shock {portfolio.get('shock_applied', 'baseline')}:\n"
        "1. Marginal abatement & resilience per Crore INR for funded interventions.\n"
        "2. Spatial & water trade-offs created (land ha vs. housing/roads, irrigation MLD vs. drinking supply).\n"
        "3. Regime shifts compared to the 2026 baseline."
    )

    response = bedrock.converse(
        modelId=model_id,
        messages=[{"role": "user", "content": [{"text": prompt}]}],
        inferenceConfig={"maxTokens": 1024, "temperature": 0.15},
    )
    text = response["output"]["message"]["content"][0]["text"]
    return {
        "statusCode": 200,
        "headers": {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"},
        "body": json.dumps({"model_id": model_id, "explanation": text}),
    }
