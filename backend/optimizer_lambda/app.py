"""AWS Lambda (Graviton4 Python 3.13) handler for constrained portfolio optimization."""

import json
import os
from typing import Any, Dict, List

SHOCK_PROFILES: Dict[str, Dict[str, float]] = {
    "baseline": {"heat": 1.0, "flood": 1.0, "water": 1.0, "carbon": 1.0, "land": 1.0, "w_pen": 1.0},
    "extreme_monsoon": {"heat": 0.70, "flood": 2.15, "water": 1.15, "carbon": 0.85, "land": 0.92, "w_pen": 0.80},
    "cauvery_drought": {"heat": 1.40, "flood": 0.60, "water": 2.30, "carbon": 0.95, "land": 1.0, "w_pen": 1.85},
    "heat_dome": {"heat": 2.25, "flood": 0.65, "water": 1.35, "carbon": 1.55, "land": 1.0, "w_pen": 1.35},
    "compound_crisis": {"heat": 1.60, "flood": 1.95, "water": 1.90, "carbon": 1.40, "land": 0.88, "w_pen": 1.50},
}


def optimize_portfolio(payload: Dict[str, Any]) -> Dict[str, Any]:
    budget_cr = float(payload.get("budget_cr", 1450.0))
    land_ha = float(payload.get("land_ha", 380.0))
    op_water_mld = float(payload.get("op_water_mld", 42.0))
    timeline_months = int(payload.get("timeline_months", 30))
    shock_key = payload.get("climate_shock", "baseline")
    shock = SHOCK_PROFILES.get(shock_key, SHOCK_PROFILES["baseline"])
    raw_w = payload.get("weights", {"heat": 25, "flood": 30, "water": 25, "carbon": 20})
    w_sum = max(sum(raw_w.values()), 1.0)
    w = {k: v / w_sum for k, v in raw_w.items()}
    effective_land = round(land_ha * shock["land"])

    scored: List[Dict[str, Any]] = []
    for item in payload.get("interventions", []):
        if item.get("leadMonths", 0) > timeline_months:
            continue
        adj_water = round(item.get("opWaterMld", 0) * shock["w_pen"], 1)
        utility = (
            w.get("heat", 0.25) * item["heatScore"] * shock["heat"]
            + w.get("flood", 0.30) * item["floodScore"] * shock["flood"]
            + w.get("water", 0.25) * item["waterScore"] * shock["water"]
            + w.get("carbon", 0.20) * item["carbonScore"] * shock["carbon"]
        )
        if adj_water > 5 and shock["w_pen"] > 1.2:
            utility -= adj_water * 1.35 * (shock["w_pen"] - 1.0)
        scored.append({**item, "adjWater": adj_water, "efficiency": round(utility / item["costCr"] * 100, 2)})

    scored.sort(key=lambda x: x["efficiency"], reverse=True)

    selected, rejected = [], []
    rem_b, rem_l, rem_w = budget_cr, effective_land, op_water_mld
    for item in scored:
        if item["costCr"] <= rem_b and item["landHa"] <= rem_l and item["adjWater"] <= rem_w:
            selected.append({**item, "allocationPct": 100, "status": "FUNDED (100%)"})
            rem_b -= item["costCr"]
            rem_l -= item["landHa"]
            rem_w = round(rem_w - item["adjWater"], 1)
        else:
            rejected.append({**item, "allocationPct": 0, "status": "CONSTRAINED"})

    return {
        "aws_region": os.environ.get("AWS_REGION_TARGET", "ap-south-1"),
        "shock_applied": shock_key,
        "budget_used_cr": round(budget_cr - rem_b, 1),
        "land_used_ha": round(effective_land - rem_l, 1),
        "water_used_mld": round(op_water_mld - rem_w, 1),
        "selected": selected,
        "rejected": rejected,
    }


def lambda_handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    body = event.get("body", "{}")
    payload = json.loads(body) if isinstance(body, str) else body
    result = optimize_portfolio(payload)
    return {
        "statusCode": 200,
        "headers": {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"},
        "body": json.dumps(result),
    }
