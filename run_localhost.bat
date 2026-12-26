@echo off
echo Installing dependencies...
python -m pip install -r requirements.txt

if "%AWS_DEFAULT_REGION%"=="" set AWS_DEFAULT_REGION=ap-south-1
if "%BEDROCK_MODEL_ID%"=="" set BEDROCK_MODEL_ID=apac.anthropic.claude-sonnet-4-6
if "%S3_STATE_BUCKET%"=="" set S3_STATE_BUCKET=nammaneru-sustainability-2026-ap-south-1

echo Starting NammaNeru AI at http://localhost:8000 ...
cd backend
python -m uvicorn server:app --reload --host 127.0.0.1 --port 8000
