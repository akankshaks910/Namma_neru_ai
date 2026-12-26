#!/usr/bin/env bash
set -euo pipefail

echo "Installing dependencies..."
python3 -m pip install -r requirements.txt

export AWS_DEFAULT_REGION="${AWS_DEFAULT_REGION:-ap-south-1}"
export BEDROCK_MODEL_ID="${BEDROCK_MODEL_ID:-apac.anthropic.claude-sonnet-4-6}"
export S3_STATE_BUCKET="${S3_STATE_BUCKET:-nammaneru-sustainability-2026-ap-south-1}"

echo "Starting NammaNeru AI at http://localhost:8000 ..."
cd backend
exec python3 -m uvicorn server:app --reload --host 127.0.0.1 --port 8000
