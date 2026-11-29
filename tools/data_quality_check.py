"""Validate raw and processed price data without changing project files.

Run from the project root:
    python tools/data_quality_check.py

The report is written atomically to results/data_quality_report.json. A non-zero
exit code means the data should not be treated as fully current.
"""
import json
import os
import sys
from datetime import datetime

import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
RAW = os.path.join(ROOT, "data", "raw")
PROC = os.path.join(ROOT, "data", "processed")
RESULTS = os.path.join(ROOT, "results")


def _path(*parts):
    return os.path.join(ROOT, *parts)


def main():
    issues = []
    warnings = []
    constituents = pd.read_csv(_path("data", "reference", "nifty50_constituents.csv"))["Symbol"].tolist()
    series = {}
    for symbol in constituents:
        path = os.path.join(RAW, f"{symbol}_NS.csv")
        if not os.path.exists(path):
            issues.append(f"{symbol}: raw price file is missing")
            continue
        try:
            frame = pd.read_csv(path, parse_dates=["Date"])
            if frame.empty:
                issues.append(f"{symbol}: raw price file is empty")
                continue
            if frame["Date"].duplicated().any():
                issues.append(f"{symbol}: duplicate price dates")
            if not frame["Date"].is_monotonic_increasing:
                warnings.append(f"{symbol}: raw dates are not sorted")
            if frame["Close"].isna().any():
                warnings.append(f"{symbol}: missing Close values")
            if (frame["Close"] <= 0).any():
                issues.append(f"{symbol}: non-positive Close value")
            series[symbol] = frame
        except (OSError, ValueError, KeyError, pd.errors.ParserError) as exc:
            issues.append(f"{symbol}: cannot read price file ({type(exc).__name__}: {exc})")

    latest = max((f["Date"].max() for f in series.values()), default=pd.NaT)
    wide_path = os.path.join(PROC, "prices_wide.csv")
    if not os.path.exists(wide_path):
        issues.append("processed prices_wide.csv is missing")
    else:
        try:
            wide = pd.read_csv(wide_path, parse_dates=["Date"])
            if wide["Date"].duplicated().any():
                issues.append("prices_wide.csv contains duplicate dates")
            if not wide["Date"].is_monotonic_increasing:
                warnings.append("prices_wide.csv dates are not sorted")
            missing_columns = [s for s in constituents if s not in wide.columns and f"{s}.NS" not in wide.columns]
            issues.extend(f"{s}: missing from prices_wide.csv" for s in missing_columns)
            if not pd.isna(latest) and not wide.empty and wide["Date"].max().normalize() != pd.Timestamp(latest).normalize():
                issues.append(f"prices_wide.csv latest date {wide['Date'].max().date()} does not match latest raw price date {pd.Timestamp(latest).date()}")
        except (OSError, ValueError, KeyError, pd.errors.ParserError) as exc:
            issues.append(f"cannot read prices_wide.csv ({type(exc).__name__}: {exc})")

    # Compare each stock with dates on which most of the universe has a price.
    # This avoids assuming every weekday is an NSE trading session (exchange holidays).
    anomalies = {"missing_common_sessions": [], "large_price_moves": [], "volume_anomalies": []}
    if not pd.isna(latest) and series:
        recent_start = latest - pd.Timedelta(days=90)
        date_counts = {}
        for frame in series.values():
            dates = pd.to_datetime(frame["Date"], errors="coerce").dropna()
            dates = dates[dates >= recent_start].dt.normalize()
            for date in dates.unique():
                date_counts[date] = date_counts.get(date, 0) + 1
        quorum = max(3, int(0.80 * len(constituents)))
        expected = {d for d, count in date_counts.items() if count >= quorum}
        for symbol, frame in series.items():
            recent = frame.copy()
            recent["Date"] = pd.to_datetime(recent["Date"], errors="coerce")
            recent = recent.dropna(subset=["Date"]).sort_values("Date").reset_index(drop=True)
            recent = recent[recent["Date"] >= recent_start].copy()
            actual = set(recent["Date"].dt.normalize())
            missing = sorted(expected - actual)
            if missing:
                item = {"ticker": symbol + ".NS", "missing_count": len(missing),
                        "sample_dates": [d.strftime("%Y-%m-%d") for d in missing[:10]]}
                anomalies["missing_common_sessions"].append(item)
                warnings.append(f"{symbol}: missing {len(missing)} recent common market session(s)")

            close = pd.to_numeric(recent.get("Close"), errors="coerce")
            returns = close.pct_change()
            jumps = recent.loc[returns.abs() > 0.35, ["Date", "Close"]]
            for _, row in jumps.iterrows():
                pos = recent.index.get_loc(row.name)
                previous = close.iloc[pos - 1] if pos > 0 else float("nan")
                current_close = close.iloc[pos]
                pct = (current_close / previous - 1) if pd.notna(previous) and previous else float("nan")
                anomalies["large_price_moves"].append({"ticker": symbol + ".NS", "date": row["Date"].date().isoformat(),
                                                        "return_pct": round(float(pct) * 100, 2)})
                warnings.append(f"{symbol}: price move {pct * 100:.1f}% on {row['Date'].date()} needs review")

            if "Volume" in recent.columns:
                volume = pd.to_numeric(recent["Volume"], errors="coerce")
                median = volume.rolling(60, min_periods=20).median()
                ratio = volume / median.replace(0, float("nan"))
                bad_volume = volume.isna() | (volume < 0) | (ratio > 20) | ((ratio < 0.05) & volume.notna() & (volume > 0)) | (volume == 0)
                for idx in recent.index[bad_volume.fillna(False)]:
                    row = recent.loc[idx]
                    anomalies["volume_anomalies"].append({"ticker": symbol + ".NS", "date": row["Date"].date().isoformat(),
                                                            "volume": float(volume.loc[idx]) if pd.notna(volume.loc[idx]) else None,
                                                            "rolling_median_ratio": float(ratio.loc[idx]) if pd.notna(ratio.loc[idx]) else None})
                if bad_volume.any():
                    warnings.append(f"{symbol}: {int(bad_volume.sum())} suspicious recent volume observation(s)")

    stale = []
    if not pd.isna(latest):
        calendar_age = (pd.Timestamp.now().normalize() - pd.Timestamp(latest).normalize()).days
        if calendar_age > 7:
            warnings.append(f"latest universe price date is {calendar_age} calendar days old ({pd.Timestamp(latest).date()})")
        for symbol, frame in series.items():
            days = (latest - frame["Date"].max()).days
            if days > 3:
                stale.append({"ticker": symbol + ".NS", "last_price_date": str(frame["Date"].max().date()),
                              "days_behind_latest": int(days)})
        if stale:
            warnings.append(f"{len(stale)} stock(s) are more than three calendar days behind the latest price")

    report = {
        "checked_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "n_stocks": len(constituents),
        "latest_raw_price_date": None if pd.isna(latest) else str(latest.date()),
        "stale_stocks": stale,
        "anomalies": anomalies,
        "issues": issues,
        "warnings": warnings,
        "status": "failed" if issues else ("warning" if warnings else "ok"),
    }
    os.makedirs(RESULTS, exist_ok=True)
    target = os.path.join(RESULTS, "data_quality_report.json")
    temporary = target + ".tmp"
    with open(temporary, "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2)
    os.replace(temporary, target)
    print(json.dumps(report, indent=2))
    return 1 if issues else (2 if warnings else 0)


if __name__ == "__main__":
    sys.exit(main())
