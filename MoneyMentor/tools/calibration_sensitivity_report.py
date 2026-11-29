"""Build a calibration and baseline-sensitivity report from saved outputs.

Run from the project root:
    python tools/calibration_sensitivity_report.py

This is deliberately read-only with respect to model inputs: it does not
retrain models or manufacture unavailable sensitivity results.
"""
import json
import os
import sys
from datetime import datetime

import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
RESULTS = os.path.join(ROOT, "results")
HORIZONS = ["short_20d", "medium_63d", "long_126d"]


def report_event_file(path):
    frame = pd.read_csv(path)
    required = {"model", "event_rate"}
    if not required.issubset(frame.columns):
        return {"status": "invalid", "missing_columns": sorted(required - set(frame.columns))}
    baseline = frame[frame["model"].astype(str).str.lower().eq("base_rate")]
    rows = []
    for _, row in frame.iterrows():
        item = {"model": row["model"], "n": int(row["n"]) if "n" in frame else None}
        for metric in ("event_rate", "ROC_AUC", "PR_AUC", "Brier", "ECE"):
            if metric in frame:
                item[metric] = None if pd.isna(row[metric]) else float(row[metric])
        if len(baseline):
            for metric in ("Brier", "ECE"):
                if metric in frame and not pd.isna(row[metric]) and not pd.isna(baseline.iloc[0][metric]):
                    item[f"{metric}_minus_base"] = float(row[metric] - baseline.iloc[0][metric])
        rows.append(item)
    return {"status": "ok", "rows": rows, "calibration_metrics": [x for x in ("Brier", "ECE") if x in frame]}


def report_vol_file(path):
    frame = pd.read_csv(path)
    required = {"model", "QLIKE"}
    if not required.issubset(frame.columns):
        return {"status": "invalid", "missing_columns": sorted(required - set(frame.columns))}
    baseline = frame[frame["model"].astype(str).str.lower().eq("persist")]
    rows = []
    for _, row in frame.iterrows():
        item = {"model": row["model"], "n": int(row["n"]) if "n" in frame else None}
        for metric in ("MAE", "RMSE", "QLIKE"):
            if metric in frame and not pd.isna(row[metric]):
                item[metric] = float(row[metric])
                if len(baseline) and not pd.isna(baseline.iloc[0][metric]):
                    item[f"{metric}_minus_persist"] = float(row[metric] - baseline.iloc[0][metric])
        rows.append(item)
    return {"status": "ok", "rows": rows}


def main():
    event_reports = {}
    for horizon in HORIZONS:
        path = os.path.join(RESULTS, f"event_model_results_{horizon}.csv")
        if os.path.exists(path):
            event_reports[horizon] = report_event_file(path)
    vol_path = os.path.join(RESULTS, "vol_baseline_results_masked.csv")
    report = {
        "checked_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "volatility": report_vol_file(vol_path) if os.path.exists(vol_path) else {"status": "missing"},
        "events": event_reports,
        "sensitivity_status": "not_available",
        "sensitivity_note": "Saved outputs contain model comparisons, not alternate target definitions or windows. "
                            "Run separate experiments before claiming threshold, horizon, or regime sensitivity.",
        "interpretation": [
            "Negative QLIKE_minus_persist indicates lower volatility loss than persistence.",
            "Negative Brier_minus_base or ECE_minus_base indicates improvement over the base-rate event model.",
            "AUC/PR-AUC measure ranking, while Brier/ECE measure probability quality.",
        ],
    }
    target = os.path.join(RESULTS, "calibration_sensitivity_report.json")
    temporary = target + ".tmp"
    with open(temporary, "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2)
    os.replace(temporary, target)
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
