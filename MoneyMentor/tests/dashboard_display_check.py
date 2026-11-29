"""Investor-first dashboard regression checks.
Run: python tests/dashboard_display_check.py
Uses a Streamlit stand-in; this is not a real-browser visual test.
"""
import json
import os
import subprocess
import sys
import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

def main():
    os.chdir(ROOT)
    forecast_path = os.path.join(ROOT, "results", "current_forecasts.csv")
    meta_path = os.path.join(ROOT, "results", "asof_metadata.json")
    required = [forecast_path, meta_path,
                os.path.join(ROOT, "results", "connectedness_sector_net.csv")]
    missing = [os.path.relpath(p, ROOT) for p in required if not os.path.exists(p)]
    if missing:
        print("BLOCKED: missing required project outputs:", missing)
        return 2

    f = pd.read_csv(forecast_path)
    meta = json.load(open(meta_path, encoding="utf-8"))
    checks = {
        "50-stock forecast universe": len(f) == 50,
        "company and ticker fields available": {"company", "ticker"}.issubset(f.columns),
        "warning levels available": "warning_level" in f.columns,
        "all three volatility horizons available": all(
            c in f.columns for c in
            ["vol_fc_short_20d", "vol_fc_medium_63d", "vol_fc_long_126d"]),
        "all three event horizons available": all(
            c in f.columns for c in
            ["event_prob_short_20d", "event_prob_medium_63d", "event_prob_long_126d"]),
        "forecast as-of date available": bool(meta.get("asof_price_date")),
        "news model gate explicitly recorded": isinstance(meta.get("news_model_gate"), dict),
    }
    dashboard = open(os.path.join(ROOT, "app", "dashboard.py"), encoding="utf-8").read()
    for label in ["Overview", "Explore a stock", "Market connections",
                  "News & events", "Research & methods"]:
        checks[f"navigation includes {label}"] = label in dashboard
    checks["investor-friendly explanations included"] = (
        "not a prediction of whether the share price will rise or fall" in dashboard
        or "not a prediction of whether the share price will rise or fall" in dashboard.lower()
        or "not a prediction" in dashboard.lower()
    )
    checks["overview converts annualized volatility to each forecast horizon"] = (
        "annualized forecast × sqrt(trading days / 252)" in dashboard
        and "horizon_volatility(vol, trading_days)" in dashboard
    )
    result = subprocess.run(
        [sys.executable, os.path.join(ROOT, "tests", "streamlit_stub_run.py")],
        cwd=ROOT, capture_output=True, text=True
    )
    checks["dashboard executes with Streamlit stand-in"] = result.returncode == 0
    for name, ok in checks.items():
        print(f"[{'PASS' if ok else 'FAIL'}] {name}")
    if result.returncode:
        print(result.stdout[-3000:])
        print(result.stderr[-3000:])
    passed = sum(checks.values())
    print(f"\n{passed}/{len(checks)} investor dashboard checks passed.")
    return 0 if all(checks.values()) else 1

if __name__ == "__main__":
    sys.exit(main())
