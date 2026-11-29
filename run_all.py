"""
Run the whole pipeline in order.  From the project root:

    python run_all.py                    # experiments -> connectedness -> as-of forecasts   (~15-20 min)
    python run_all.py --steps asof       # only refresh forecasts/flags (fast, ~2 min)
    python run_all.py --refresh-prices   # first update price data from Yahoo Finance (needs internet)
    python run_all.py --news data/processed/news_daily_features.csv --test-start 2022   # also evaluate Model C

Then:  streamlit run app/dashboard.py
Steps: vol, events, connectedness, asof   (default: all four)
"""
import argparse
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable
HORIZONS = ["short_20d", "medium_63d", "long_126d"]


def run(args, cwd=ROOT):
    print("\n>>>", " ".join(args), flush=True)
    r = subprocess.run([PY] + args, cwd=cwd)
    if r.returncode != 0:
        sys.exit(f"step failed: {' '.join(args)}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--steps", default="vol,events,connectedness,asof")
    ap.add_argument("--refresh-prices", action="store_true")
    ap.add_argument("--news", help="path to news_daily_features.csv (adds Model C)")
    ap.add_argument("--test-start", default="2020")
    a = ap.parse_args()
    steps = a.steps.split(",")
    if a.refresh_prices:
        run(["src/data_pipeline/update_prices.py"])
    extra = (["--news", a.news] if a.news else []) + ["--test-start", a.test_start]
    if "vol" in steps:
        run(["src/prediction/vol_baselines.py"] + extra)
    if "events" in steps:
        for h in HORIZONS:                       # per-horizon files are what the dashboard and pipeline read
            run(["src/prediction/extreme_event_models.py", h] + extra)
    if "connectedness" in steps:
        run(["src/analysis/rolling_connectedness.py"])
    if "asof" in steps:
        run(["src/pipeline/run_asof.py"])
    print("\nDone. Start the dashboard with:  streamlit run app/dashboard.py")
