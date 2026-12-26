"""
NammaNeru AI — Urban Sustainability Decision Engine (FastAPI + AWS 2026 Backend)

Run locally:
    pip install -r ../requirements.txt
    uvicorn server:app --reload --port 8000

Then open: http://localhost:8000
"""

from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import boto3
from botocore.exceptions import BotoCoreError, ClientError, NoCredentialsError
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

BASE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BASE_DIR.parent
FRONTEND_INDEX = PROJECT_ROOT / "frontend" / "index.html"
DATA_DIR = PROJECT_ROOT / "data"
S3_LOCAL_MIRROR = PROJECT_ROOT / "s3_local_mirror"

AWS_REGION = os.getenv("AWS_DEFAULT_REGION", "ap-south-1")
DEFAULT_MODEL_ID = os.getenv("BEDROCK_MODEL_ID", "apac.anthropic.claude-sonnet-4-6")
S3_BUCKET = os.getenv("S3_STATE_BUCKET", "nammaneru-sustainability-2026-ap-south-1")

app = FastAPI(
    title="NammaNeru AI — Urban Sustainability Decision Engine",
    version="2026.1.0",
    description=(
        "Multi-city constrained urban sustainability optimizer powered by "
        "Amazon Bedrock (2026 Converse API), Amazon S3 versioned state sync, "
        "and Intermap NEXTMap 3D DEM terrain routing."
    ),
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _load_json_data(filename: str, fallback: Any) -> Any:
    path = DATA_DIR / filename
    if path.exists():
        with path.open("r", encoding="utf-8") as f:
            return json.load(f)
    return fallback


SHOCK_PROFILES: Dict[str, Dict[str, Any]] = {
    "baseline": {
        "code": "BASELINE-2026",
        "name": "2026 Baseline (Normal Monsoon & Supply Trajectory)",
        "heat_mult": 1.0,
        "flood_mult": 1.0,
        "water_mult": 1.0,
        "carbon_mult": 1.0,
        "land_factor": 1.0,
        "water_penalty": 1.0,
    },
    "extreme_monsoon": {
        "code": "SHOCK-CLOUDBURST",
        "name": "Extreme Cloudburst (>165 mm/24hr Urban Basin)",
        "heat_mult": 0.70,
        "flood_mult": 2.15,
        "water_mult": 1.15,
        "carbon_mult": 0.85,
        "land_factor": 0.92,
        "water_penalty": 0.80,
    },
    "cauvery_drought": {
        "code": "SHOCK-DROUGHT-ELNINO",
        "name": "Severe El Niño Drought (-35% Reservoir & Borewell Yield)",
        "heat_mult": 1.40,
        "flood_mult": 0.60,
        "water_mult": 2.30,
        "carbon_mult": 0.95,
        "land_factor": 1.0,
        "water_penalty": 1.85,
    },
    "heat_dome": {
        "code": "SHOCK-HEATDOME-42C",
        "name": "42.5°C Urban Heat Dome + Peak Grid Cooling Surge",
        "heat_mult": 2.25,
        "flood_mult": 0.65,
        "water_mult": 1.35,
        "carbon_mult": 1.55,
        "land_factor": 1.0,
        "water_penalty": 1.35,
    },
    "compound_crisis": {
        "code": "SHOCK-COMPOUND-2026",
        "name": "Compound Crisis: Flash Floods + Contamination + Grid Stress",
        "heat_mult": 1.60,
        "flood_mult": 1.95,
        "water_mult": 1.90,
        "carbon_mult": 1.40,
        "land_factor": 0.88,
        "water_penalty": 1.50,
    },
}


class WeightsModel(BaseModel):
    heat: float = 25.0
    flood: float = 30.0
    water: float = 25.0
    carbon: float = 20.0


class OptimizeRequest(BaseModel):
    city: str = "bengaluru"
    corridor: str = "all"
    climate_shock: str = "baseline"
    model_id: str = DEFAULT_MODEL_ID
    budget_cr: float = 1450.0
    land_ha: float = 380.0
    op_water_mld: float = 42.0
    timeline_months: int = 30
    weights: WeightsModel = Field(default_factory=WeightsModel)
    live_coords: Dict[str, Any] = Field(
        default_factory=lambda: {"lat": 12.9716, "lng": 77.5946}
    )


class S3SyncRequest(BaseModel):
    city: str = "bengaluru"
    corridor: str = "all"
    climate_shock: str = "baseline"
    change_reason: str = "ui_mutation"
    payload: Dict[str, Any] = Field(default_factory=dict)


def _compute_etag(content: bytes) -> str:
    return f'"{hashlib.md5(content).hexdigest()}"'


def _solve_constrained_portfolio(req: OptimizeRequest) -> Dict[str, Any]:
    interventions: List[Dict[str, Any]] = _load_json_data("interventions.json", [])
    cities: Dict[str, Any] = _load_json_data("cities.json", {})
    city_obj = cities.get(req.city, cities.get("bengaluru", {"totalHotspots": 140}))
    shock = SHOCK_PROFILES.get(req.climate_shock, SHOCK_PROFILES["baseline"])

    w_sum = max(
        req.weights.heat + req.weights.flood + req.weights.water + req.weights.carbon,
        1.0,
    )
    w = {
        "heat": req.weights.heat / w_sum,
        "flood": req.weights.flood / w_sum,
        "water": req.weights.water / w_sum,
        "carbon": req.weights.carbon / w_sum,
    }

    effective_land_cap = round(req.land_ha * shock["land_factor"])
    candidates = []

    for item in interventions:
        in_corridor = req.corridor == "all" or req.corridor in item["corridors"]
        corridor_bonus = 1.0 if in_corridor else 0.55
        adj_water = round(item["opWaterMld"] * shock["water_penalty"], 1)

        raw_utility = (
            w["heat"] * item["heatScore"] * shock["heat_mult"]
            + w["flood"] * item["floodScore"] * shock["flood_mult"]
            + w["water"] * item["waterScore"] * shock["water_mult"]
            + w["carbon"] * item["carbonScore"] * shock["carbon_mult"]
        ) * corridor_bonus

        if adj_water > 5 and shock["water_penalty"] > 1.2:
            raw_utility -= adj_water * 1.35 * (shock["water_penalty"] - 1.0)

        efficiency = round(raw_utility / item["costCr"] * 100.0, 2)
        candidates.append(
            {
                **item,
                "inCorridor": in_corridor,
                "adjWater": adj_water,
                "utility": round(raw_utility, 1),
                "efficiency": efficiency,
            }
        )

    candidates.sort(key=lambda x: x["efficiency"], reverse=True)

    selected, rejected = [], []
    rem_budget = req.budget_cr
    rem_land = effective_land_cap
    rem_water = req.op_water_mld

    for item in candidates:
        if item["leadMonths"] > req.timeline_months:
            rejected.append(
                {
                    **item,
                    "allocationPct": 0,
                    "status": "DEFERRED",
                    "bindingConstraint": (
                        f"Lead time ({item['leadMonths']}m) exceeds {req.timeline_months}m horizon"
                    ),
                }
            )
            continue

        if req.corridor != "all" and not item["inCorridor"]:
            rejected.append(
                {
                    **item,
                    "allocationPct": 0,
                    "status": "OUT_OF_ZONE",
                    "bindingConstraint": f"Primary impact outside {req.corridor} corridor",
                }
            )
            continue

        if (
            item["costCr"] <= rem_budget
            and item["landHa"] <= rem_land
            and item["adjWater"] <= rem_water
        ):
            selected.append(
                {
                    **item,
                    "allocationPct": 100,
                    "allocatedCostCr": item["costCr"],
                    "allocatedLandHa": item["landHa"],
                    "allocatedWaterMld": item["adjWater"],
                    "status": "FUNDED (100%)",
                }
            )
            rem_budget -= item["costCr"]
            rem_land -= item["landHa"]
            rem_water = round(rem_water - item["adjWater"], 1)
        else:
            frac_b = rem_budget / item["costCr"]
            frac_l = rem_land / item["landHa"] if item["landHa"] > 0 else 1.0
            frac_w = rem_water / item["adjWater"] if item["adjWater"] > 0 else 1.0
            feasible_frac = min(frac_b, frac_l, frac_w)
            if feasible_frac >= 0.40:
                pct = int(feasible_frac * 100)
                f = pct / 100.0
                used_c = round(item["costCr"] * f)
                used_l = round(item["landHa"] * f)
                used_w = round(item["adjWater"] * f, 1)
                selected.append(
                    {
                        **item,
                        "allocationPct": pct,
                        "allocatedCostCr": used_c,
                        "allocatedLandHa": used_l,
                        "allocatedWaterMld": used_w,
                        "status": f"PHASED ({pct}%)",
                    }
                )
                rem_budget -= used_c
                rem_land -= used_l
                rem_water = round(rem_water - used_w, 1)
            else:
                reasons = []
                if item["costCr"] > rem_budget:
                    reasons.append(f"CAPEX ₹{item['costCr']} Cr > ₹{round(rem_budget)} Cr rem")
                if item["landHa"] > rem_land:
                    reasons.append(f"Land {item['landHa']} ha > {round(rem_land)} ha rem")
                if item["adjWater"] > rem_water:
                    reasons.append(f"Water {item['adjWater']} MLD > {rem_water} MLD cap")
                rejected.append(
                    {
                        **item,
                        "allocationPct": 0,
                        "status": "CONSTRAINED",
                        "bindingConstraint": " | ".join(reasons),
                    }
                )

    total_cooling = sum(s["coolingDeg"] * (s["allocationPct"] / 100.0) for s in selected)
    total_hotspots = sum(
        round(s["floodHotspotsSolved"] * (s["allocationPct"] / 100.0)) for s in selected
    )
    total_water = sum(
        round(s["waterGainMld"] * (s["allocationPct"] / 100.0)) for s in selected
    )
    total_carbon = sum(
        round(s["carbonKt"] * (s["allocationPct"] / 100.0)) for s in selected
    )

    city_hotspots = city_obj.get("totalHotspots", 140)
    scaled_hotspots = min(city_hotspots, round(total_hotspots * (city_hotspots / 140.0)))
    flood_pct = min(96.0, round(scaled_hotspots / city_hotspots * 100.0, 1))

    return {
        "city": req.city,
        "corridor": req.corridor,
        "shock": shock,
        "budget_cap_cr": req.budget_cr,
        "budget_used_cr": round(req.budget_cr - rem_budget),
        "land_used_ha": round(effective_land_cap - rem_land),
        "effective_land_cap_ha": effective_land_cap,
        "water_used_mld": round(req.op_water_mld - rem_water, 1),
        "metrics": {
            "coolingDeg": round(total_cooling, 2),
            "floodHotspots": scaled_hotspots,
            "cityHotspots": city_hotspots,
            "floodPct": flood_pct,
            "waterGainMld": total_water,
            "carbonKt": total_carbon,
        },
        "selected": selected,
        "rejected": rejected,
    }


@app.get("/")
def serve_ui() -> FileResponse:
    if not FRONTEND_INDEX.exists():
        raise HTTPException(status_code=404, detail="frontend/index.html not found")
    return FileResponse(str(FRONTEND_INDEX))


@app.get("/api/v1/health")
def health() -> Dict[str, Any]:
    return {
        "status": "ONLINE",
        "service": "NammaNeru AI Decision Engine",
        "aws_region": AWS_REGION,
        "s3_bucket": S3_BUCKET,
        "default_bedrock_model_2026": DEFAULT_MODEL_ID,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
    }


@app.post("/api/v1/optimize")
def optimize(req: OptimizeRequest) -> Dict[str, Any]:
    return _solve_constrained_portfolio(req)


@app.post("/api/v1/s3/sync")
def sync_project_state_to_s3(req: S3SyncRequest) -> Dict[str, Any]:
    """Persists every project UI change directly to Amazon S3 (with local mirror fallback)."""
    s3_key = f"state/{req.city}/{req.climate_shock}/active_project_state.json"
    record = {
        "s3_bucket": S3_BUCKET,
        "s3_key": s3_key,
        "change_reason": req.change_reason,
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "state": req.payload,
    }
    body_bytes = json.dumps(record, indent=2).encode("utf-8")
    etag = _compute_etag(body_bytes)

    try:
        s3 = boto3.client("s3", region_name=AWS_REGION)
        resp = s3.put_object(
            Bucket=S3_BUCKET,
            Key=s3_key,
            Body=body_bytes,
            ContentType="application/json",
            Metadata={"trigger": req.change_reason[:120]},
        )
        return {
            "status": "SYNCED_AWS_S3",
            "bucket": S3_BUCKET,
            "key": s3_key,
            "etag": resp.get("ETag", etag),
            "version_id": resp.get("VersionId", "v-live"),
        }
    except (NoCredentialsError, BotoCoreError, ClientError):
        mirror_file = S3_LOCAL_MIRROR / s3_key
        mirror_file.parent.mkdir(parents=True, exist_ok=True)
        mirror_file.write_bytes(body_bytes)
        return {
            "status": "SYNCED_S3_LOCAL_MIRROR",
            "bucket": S3_BUCKET,
            "key": s3_key,
            "etag": etag,
            "local_mirror_path": str(mirror_file),
        }


@app.get("/api/v1/s3/objects")
def list_s3_objects(prefix: str = "state/") -> Dict[str, Any]:
    """Lists synchronized state objects from Amazon S3 or local mirror."""
    try:
        s3 = boto3.client("s3", region_name=AWS_REGION)
        resp = s3.list_objects_v2(Bucket=S3_BUCKET, Prefix=prefix)
        items = [
            {
                "key": obj["Key"],
                "size": obj["Size"],
                "etag": obj["ETag"],
                "last_modified": obj["LastModified"].isoformat(),
            }
            for obj in resp.get("Contents", [])
        ]
        return {"source": "AWS_S3", "bucket": S3_BUCKET, "objects": items}
    except (NoCredentialsError, BotoCoreError, ClientError):
        items = []
        if S3_LOCAL_MIRROR.exists():
            for p in sorted(S3_LOCAL_MIRROR.rglob("*.json")):
                rel = p.relative_to(S3_LOCAL_MIRROR).as_posix()
                if rel.startswith(prefix):
                    data = p.read_bytes()
                    items.append(
                        {
                            "key": rel,
                            "size": len(data),
                            "etag": _compute_etag(data),
                        }
                    )
        return {"source": "S3_LOCAL_MIRROR", "bucket": S3_BUCKET, "objects": items}


@app.post("/api/v1/explain")
def explain_with_bedrock_2026(req: OptimizeRequest) -> Dict[str, Any]:
    """Calls Amazon Bedrock 2026 Converse API with Cross-Region Inference Profile."""
    portfolio = _solve_constrained_portfolio(req)
    prompt = (
        f"You are the Principal Urban Climate Economist for {req.city.upper()} "
        f"(corridor: {req.corridor}). Explain the constrained sustainability portfolio "
        f"under climate shock '{req.climate_shock}' with Budget=INR {req.budget_cr} Cr, "
        f"Land={req.land_ha} ha, Maintenance Water={req.op_water_mld} MLD, "
        f"anchored at live coordinates {req.live_coords}.\n\n"
        f"Funded interventions: {[s['name'] for s in portfolio['selected']]}\n"
        f"Deferred interventions: {[r['name'] for r in portfolio['rejected']]}\n"
        "Cover: (1) marginal ROI per Crore INR, (2) land/water trade-offs, and "
        "(3) regime shifts compared to baseline."
    )

    try:
        bedrock = boto3.client("bedrock-runtime", region_name=AWS_REGION)
        response = bedrock.converse(
            modelId=req.model_id,
            messages=[{"role": "user", "content": [{"text": prompt}]}],
            inferenceConfig={"maxTokens": 1024, "temperature": 0.15},
        )
        output_text = response["output"]["message"]["content"][0]["text"]
        return {
            "status": "LIVE_BEDROCK",
            "model_id": req.model_id,
            "explanation": output_text,
            "metrics": portfolio["metrics"],
        }
    except (NoCredentialsError, BotoCoreError, ClientError) as exc:
        top_names = ", ".join(s["name"] for s in portfolio["selected"][:2])
        return {
            "status": "LOCAL_FALLBACK",
            "model_id": req.model_id,
            "note": f"AWS credentials not configured locally ({type(exc).__name__}).",
            "explanation": (
                f"Prioritizes {top_names} under {portfolio['shock']['name']}, "
                f"achieving -{portfolio['metrics']['coolingDeg']}°C UHI cooling, "
                f"{portfolio['metrics']['floodPct']}% flood hotspot mitigation, "
                f"+{portfolio['metrics']['waterGainMld']} MLD water yield, and "
                f"{portfolio['metrics']['carbonKt']} ktCO2e/yr abatement."
            ),
            "metrics": portfolio["metrics"],
        }
