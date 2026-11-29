"""
Extend data/raw/fo_ban_list_history.csv up to today (automated daily job). Needs `nselib` and internet.

    python src/data_pipeline/update_ban_list.py
    python src/data_pipeline/update_ban_list.py --backfill 01-01-2021 31-12-2024    # optional one-off: fill the 2021-24 gap (~1000 requests, ~30 min)

Resumes from the day after the last date already in the file, so it only requests new days. Weekdays that are market
holidays simply return nothing. Safe to run repeatedly.
"""
import argparse
import os
import sys
from datetime import datetime, timedelta

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
CSV = os.path.join(HERE, "..", "..", "data", "raw", "fo_ban_list_history.csv")

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--backfill", nargs=2, metavar=("START", "END"), help="DD-MM-YYYY DD-MM-YYYY")
    a = ap.parse_args()
    try:
        from fetch_fo_ban_list import fetch_ban_list_history
    except Exception as e:                                   # nselib missing
        print(f"Cannot import the ban-list fetcher ({e}). Install nselib: pip install nselib")
        sys.exit(1)
    if a.backfill:
        start, end = a.backfill
    else:
        last = None
        if os.path.exists(CSV):
            d = pd.read_csv(CSV)
            if len(d):
                last = pd.to_datetime(d["trade_date"], format="%d-%m-%Y").max()
        start_dt = (last + timedelta(days=1)) if last is not None else datetime(2025, 1, 1)
        start, end = start_dt.strftime("%d-%m-%Y"), datetime.now().strftime("%d-%m-%Y")
        if start_dt.date() > datetime.now().date():
            print("Ban list already up to date.")
            sys.exit(0)
    print(f"Fetching ban list {start} -> {end}")
    fetch_ban_list_history(start, end)
