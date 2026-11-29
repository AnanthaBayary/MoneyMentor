"""Summarise model baselines, calibration and vulnerability validation readiness.

Run from the project root:
    python tools/model_validation_report.py

This report only uses saved outputs. It does not claim that a vulnerability
score predicts future outcomes when no post-score outcome period exists.
"""
import json
import os
import sys
from datetime import datetime

import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
RESULTS = os.path.join(ROOT, "results")
HORIZONS = ["short_20d", "medium_63d", "long_126d"]


def main():
    models = []
    for name in ("vol_baseline_results_masked.csv",) + tuple(
        f"event_model_results_{h}.csv" for h in HORIZONS
    ):
        path = os.path.join(RESULTS, name)
        if not os.path.exists(path):
            continue
        frame = pd.read_csv(path)
        models.append({
            "file": name,
            "rows": int(len(frame)),
            "horizons": sorted(frame["horizon"].dropna().astype(str).unique().tolist()) if "horizon" in frame else [],
            "models": sorted(frame["model"].dropna().astype(str).unique().tolist()) if "model" in frame else [],
            "has_brier": "Brier" in frame.columns,
            "has_ece": "ECE" in frame.columns,
        })

    metadata_path = os.path.join(RESULTS, "asof_metadata.json")
    metadata = json.load(open(metadata_path, encoding="utf-8")) if os.path.exists(metadata_path) else {}
    evaluation_end = metadata.get("evaluation_data_end", {})
    live_end = metadata.get("asof_price_date")
    freshness = {}
    stale_evaluation = False
    try:
        price_dates = pd.DatetimeIndex(pd.to_datetime(pd.read_csv(os.path.join(ROOT, "data", "processed", "prices_wide.csv"), usecols=["Date"])["Date"], errors="coerce").dropna().unique()).sort_values()
    except (OSError, ValueError, KeyError, pd.errors.ParserError):
        price_dates = pd.DatetimeIndex([])
    horizons = {"short_20d": 20, "medium_63d": 63, "long_126d": 126}
    for key, value in evaluation_end.items():
        horizon = next((h for label, h in horizons.items() if label in key), None)
        if horizon is None or not value or len(price_dates) <= horizon:
            freshness[key] = {"status": "unknown", "evaluation_data_end": value}
            stale_evaluation = True
            continue
        eligible_idx = len(price_dates) - 1 - horizon
        expected = price_dates[eligible_idx]
        actual_idx = int(price_dates.searchsorted(pd.Timestamp(value), side="right") - 1)
        lag = eligible_idx - actual_idx
        state = "ready" if 0 <= lag <= 10 else ("ahead_of_eligible_cutoff" if lag < 0 else "stale")
        freshness[key] = {"status": state, "evaluation_data_end": value,
                          "latest_eligible_target_end": expected.date().isoformat(), "lag_trading_sessions": lag}
        stale_evaluation = stale_evaluation or state != "ready"

    report = {
        "checked_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "model_outputs": models,
        "calibration_metrics_present": any(m["has_brier"] and m["has_ece"] for m in models),
        "evaluation_stale_against_live_prices": stale_evaluation,
        "horizon_aware_evaluation_freshness": freshness,
        "vulnerability_validation": {
            "status": "unavailable",
            "reason": "A future outcome panel after the vulnerability-score date is required; the current score is a single snapshot.",
            "required_input": "results/vulnerability_outcomes.csv with ticker, score_date, outcome_date, outcome columns",
        },
        "actions": [
            "Re-run run_all.py --steps vol,events,asof when evaluation_stale_against_live_prices is true.",
            "Use event Brier and ECE together; do not rely on AUC alone for calibration.",
            "Add a dated vulnerability outcome panel before claiming predictive validity.",
        ],
    }
    target = os.path.join(RESULTS, "model_validation_report.json")
    temporary = target + ".tmp"
    with open(temporary, "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2)
    os.replace(temporary, target)
    print(json.dumps(report, indent=2))
    return 2 if stale_evaluation else 0


if __name__ == "__main__":
    sys.exit(main())
