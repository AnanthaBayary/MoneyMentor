"""Prepare exchange-reconciliation worksheets for flagged historical price events.

The script extracts nearby raw OHLCV observations without editing source data.
It cannot verify exchange bhavcopy values or infer replacement prices.

Run: python tools/prepare_price_anomaly_review.py
Output: results/price_anomaly_review_template.csv
"""
from __future__ import annotations

import os
import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
AUDIT = os.path.join(ROOT, "results", "price_anomaly_audit.csv")
RAW = os.path.join(ROOT, "data", "raw")
OUT = os.path.join(ROOT, "results", "price_anomaly_review_template.csv")


def main() -> int:
    if not os.path.exists(AUDIT):
        raise SystemExit(f"Missing {os.path.relpath(AUDIT, ROOT)}")
    events = pd.read_csv(AUDIT)
    required = {"ticker", "event_date", "classification", "remaining_action"}
    if not required.issubset(events.columns):
        raise SystemExit(f"Anomaly audit missing columns: {sorted(required - set(events.columns))}")
    rows = []
    for _, event in events.iterrows():
        ticker = str(event.ticker).strip().upper()
        event_date = pd.to_datetime(event.event_date, errors="coerce")
        source = os.path.join(RAW, f"{ticker}_NS.csv")
        if pd.isna(event_date) or not os.path.exists(source):
            rows.append({"ticker": ticker, "event_date": event.get("event_date", ""), "status": "source_missing_or_invalid_date",
                         "source_file": os.path.relpath(source, ROOT), "review_action": event.get("remaining_action", "")})
            continue
        d = pd.read_csv(source)
        if "Date" not in d:
            rows.append({"ticker": ticker, "event_date": event_date.date().isoformat(), "status": "raw_file_has_no_Date_column",
                         "source_file": os.path.relpath(source, ROOT), "review_action": event.get("remaining_action", "")})
            continue
        d["Date"] = pd.to_datetime(d.Date, errors="coerce")
        d = d[d.Date.notna()].sort_values("Date")
        # Include five observations on either side plus the nearest observations if the flagged date is a holiday.
        before = d[d.Date < event_date].tail(5)
        on_or_after = d[d.Date >= event_date].head(6)
        window = pd.concat([before, on_or_after]).drop_duplicates("Date").sort_values("Date")
        for _, bar in window.iterrows():
            rows.append({
                "ticker": ticker,
                "event_date": event_date.date().isoformat(),
                "bar_date": bar.Date.date().isoformat(),
                "is_event_session": bool(bar.Date == event_date),
                "open_vendor": bar.get("Open"), "high_vendor": bar.get("High"),
                "low_vendor": bar.get("Low"), "close_vendor": bar.get("Close"),
                "volume_vendor": bar.get("Volume"),
                "official_bhavcopy_open": "", "official_bhavcopy_high": "",
                "official_bhavcopy_low": "", "official_bhavcopy_close": "",
                "corporate_action_reference": "", "reviewer_decision": "PENDING_OFFICIAL_RECONCILIATION",
                "source_file": os.path.relpath(source, ROOT),
                "event_classification": event.get("classification", ""),
                "review_action": event.get("remaining_action", ""),
            })
    out = pd.DataFrame(rows)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    out.to_csv(OUT, index=False)
    print(f"Prepared {len(out)} raw price observations for {len(events)} flagged events: {os.path.relpath(OUT, ROOT)}")
    print("No OHLCV source values were changed. Fill official_bhavcopy_* only from verified exchange records.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
