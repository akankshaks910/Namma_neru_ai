# NammaNeru AI — Urban Sustainability Decision Engine (AWS 2026)

A full-stack, AI-powered **Urban Sustainability Decision Engine** built on AWS (`ap-south-1` Mumbai & `ap-south-2` Hyderabad) for **Bengaluru, Karnataka** and eight other Indian metropolitan cities (Mumbai, Chennai, Delhi NCR, Hyderabad, Pune, Kochi, Ahmedabad, and Kolkata).

Built by **Team INSIGHT X** (Coorg Institute of Technology) for **IMPULSE '26**.

## Key Features

- **Constrained Multi-Objective Optimizer**: Evaluates 12 real-world interventions (Rajakaluve naturalization, cascading lake revival, Jakkur-model tertiary STPs, cool roofs, deep aquifer recharge wells, Miyawaki canopy, smart NRW leak detection, rooftop solar microgrids, e-buses, detention vaults, agro-forestry, and district cooling) under hard CAPEX (₹ Cr), municipal land (ha), maintenance water (MLD), and execution horizon (months) limits.
- **Spatial Digital Twin & NEXTMap 3D DEM**: Interactive Leaflet map with basemap switching (CARTO Dark Vector, OpenTopoMap / NEXTMap 3D DEM Contours, Satellite DSM, OSM Hydrological Channels), elevation contours (`m ASL`), overland flood flow vectors, project asset pins, and live browser GPS coordinate matching.
- **Climate Shock Regime Shift Lab**: Stress-tests portfolios across 5 scenarios (`Baseline`, `Extreme Cloudburst`, `Severe El Niño Drought`, `42.5°C Heat Dome`, and `Compound Crisis`).
- **Amazon Bedrock 2026 Converse API**: Explains marginal ROI, resource trade-offs, and regime shifts using `apac.anthropic.claude-sonnet-4-6`, `global.anthropic.claude-opus-4-7`, and `apac.amazon.nova-premier-v1:0`.
- **Real-Time Amazon S3 Auto-Sync**: Every UI change automatically commits a versioned JSON snapshot (`s3:PutObject`) with ETag tracking, live object inspection, and one-click version rollback (with automatic local `./s3_local_mirror/` fallback when running offline).

## Repository Structure

```text
namma-neru-ai/
├── frontend/
│   └── index.html                  # Full 5-tab interactive WebApp (Leaflet, NEXTMap, Chart.js, S3 Console)
├── backend/
│   ├── server.py                   # FastAPI + Uvicorn + Bedrock 2026 + Amazon S3 auto-sync server
│   ├── optimizer_lambda/app.py     # AWS Lambda (Graviton4 Python 3.13) optimizer
│   ├── bedrock_explainer/explainer.py  # AWS Lambda Bedrock Converse API explainer
│   └── s3_sync_handler/s3_sync.py  # AWS Lambda versioned S3 persistence handler
├── infrastructure/
│   └── template.yaml               # AWS SAM template (HTTP API, Lambdas, Versioned S3, DynamoDB)
├── data/
│   ├── cities.json                 # 9 Indian metro digital twin presets
│   └── interventions.json          # 12 urban sustainability interventions & trade-offs
├── requirements.txt
├── .env.example
├── .gitignore
├── run_localhost.sh                # macOS / Linux 1-step launch script
├── run_localhost.bat               # Windows 1-step launch script
├── LICENSE
└── README.md
```

## Quick Start (Localhost)

### Option 1: One-step script
```bash
# macOS / Linux
chmod +x run_localhost.sh && ./run_localhost.sh

# Windows
run_localhost.bat
```

### Option 2: Manual launch
```bash
pip install -r requirements.txt
cp .env.example .env
cd backend
uvicorn server:app --reload --port 8000
```
Open **http://localhost:8000** in your browser.

### Option 3: Static preview (no Python required)
Open `frontend/index.html` directly in any modern browser. The embedded optimizer, NEXTMap layers, and S3 Versioned State Console work immediately in-browser.

## Deploy to AWS (SAM)

```bash
cd infrastructure
sam build
sam deploy --guided --region ap-south-1
```

## Push This Project to GitHub

```bash
git init
git add .
git commit -m "Initial commit: NammaNeru AI Urban Sustainability Decision Engine (AWS 2026)"
git branch -M main
git remote add origin https://github.com/<your-username>/namma-neru-ai.git
git push -u origin main
```

## License

MIT License — Team INSIGHT X, Coorg Institute of Technology (2026).
