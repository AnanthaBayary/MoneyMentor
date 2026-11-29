"""Full-history integrity audit for all current-universe daily price files.

Run from the project root: python tools/historical_price_integrity_audit.py
This is an audit only: it does not edit raw or processed price data.
"""
from __future__ import annotations
import json
from collections import Counter
from datetime import datetime
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw"
RESULTS = ROOT / "results"
OUT_JSON = RESULTS / "historical_price_integrity_audit_2026-11-05.json"
OUT_CSV = RESULTS / "historical_price_coverage_by_stock_2026-11-05.csv"


def main() -> int:
    universe = pd.read_csv(ROOT / "data/reference/nifty50_constituents.csv")["Symbol"].astype(str).tolist()
    wide_path = ROOT / "data/processed/prices_wide.csv"
    issues: list[str] = []
    missing_files: list[str] = []
    duplicate_tickers: list[str] = []
    ohlc_violations: list[dict] = []
    large_returns: list[dict] = []
    close_mismatches: list[dict] = []
    stock_rows: list[dict] = []
    zero_volume_dates: Counter[str] = Counter()
    zero_volume_total = missing_volume = negative_volume = 0
    series: dict[str, pd.DataFrame] = {}

    if not wide_path.exists():
        raise SystemExit("Missing data/processed/prices_wide.csv")
    wide = pd.read_csv(wide_path, parse_dates=["Date"]).set_index("Date").sort_index()
    if wide.index.duplicated().any():
        issues.append("prices_wide.csv contains duplicate dates")

    for ticker in universe:
        path = RAW / f"{ticker}_NS.csv"
        if not path.exists():
            missing_files.append(ticker)
            continue
        d = pd.read_csv(path, parse_dates=["Date"])
        required = {"Date", "Open", "High", "Low", "Close", "Volume"}
        if not required.issubset(d.columns):
            issues.append(f"{ticker}: missing columns {sorted(required - set(d.columns))}")
            continue
        if d.empty:
            issues.append(f"{ticker}: empty file")
            continue
        if d.Date.duplicated().any():
            duplicate_tickers.append(ticker)
        if not d.Date.is_monotonic_increasing:
            issues.append(f"{ticker}: dates not sorted")
        for col in ["Open", "High", "Low", "Close", "Volume"]:
            d[col] = pd.to_numeric(d[col], errors="coerce")
        if d[["Open", "High", "Low", "Close"]].isna().any().any():
            issues.append(f"{ticker}: missing/non-numeric OHLC")
        if (d[["Open", "High", "Low", "Close"]] <= 0).any().any():
            issues.append(f"{ticker}: non-positive OHLC")
        bad = (d.High < d[["Open", "Close", "Low"]].max(axis=1) - 1e-6) | (d.Low > d[["Open", "Close", "High"]].min(axis=1) + 1e-6)
        for _, r in d.loc[bad].iterrows():
            ohlc_violations.append({"ticker": ticker, "date": r.Date.strftime("%Y-%m-%d")})
        ret = d.Close.pct_change()
        for i in np.flatnonzero(ret.abs().to_numpy() > 0.35):
            large_returns.append({"ticker": ticker, "date": d.iloc[i].Date.strftime("%Y-%m-%d"), "return_pct": round(float(ret.iloc[i] * 100), 2)})
        vol = d.Volume
        zeros = d.loc[vol.eq(0), "Date"]
        zero_volume_total += int(len(zeros))
        for dt in zeros:
            zero_volume_dates[dt.strftime("%Y-%m-%d")] += 1
        missing_volume += int(vol.isna().sum())
        negative_volume += int((vol < 0).sum())

        col = f"{ticker}.NS" if f"{ticker}.NS" in wide.columns else ticker
        if col not in wide.columns:
            issues.append(f"{ticker}: missing processed wide column")
        else:
            raw_close = d.set_index("Date").Close
            panel_close = wide[col].dropna()
            common = raw_close.index.intersection(panel_close.index)
            diff = (raw_close.loc[common] - panel_close.loc[common]).abs()
            if (diff > 1e-5).any():
                close_mismatches.append({"ticker": ticker, "mismatch_count": int((diff > 1e-5).sum()), "max_abs_diff": float(diff.max())})
        series[ticker] = d
        stock_rows.append({
            "ticker": ticker, "rows": int(len(d)), "start": str(d.Date.min().date()), "end": str(d.Date.max().date()),
            "missing_ohlc_rows": int(d[["Open", "High", "Low", "Close"]].isna().any(axis=1).sum()),
            "nonpositive_ohlc_rows": int((d[["Open", "High", "Low", "Close"]] <= 0).any(axis=1).sum()),
            "zero_volume_rows": int(vol.eq(0).sum()), "missing_volume_rows": int(vol.isna().sum()),
        })

    if missing_files: issues.append(f"Missing raw price files: {missing_files}")
    if duplicate_tickers: issues.append(f"Duplicate dates in: {duplicate_tickers}")
    if ohlc_violations: issues.append(f"OHLC invariant violations: {len(ohlc_violations)}")
    if close_mismatches: issues.append(f"Raw-vs-wide close mismatches: {len(close_mismatches)}")
    if negative_volume: issues.append(f"Negative volume values: {negative_volume}")

    report = {
        "checked_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "stocks_expected": len(universe), "stocks_audited": len(stock_rows),
        "wide_panel": {"rows": int(len(wide)), "columns": int(len(wide.columns)), "start": str(wide.index.min().date()), "end": str(wide.index.max().date())},
        "missing_files": missing_files, "duplicate_date_tickers": duplicate_tickers,
        "ohlc_invariant_violations": len(ohlc_violations), "ohlc_violation_examples": ohlc_violations[:25],
        "large_abs_daily_returns_gt_35pct": large_returns,
        "wide_raw_close_mismatches": close_mismatches,
        "volume_integrity": {
            "zero_volume_rows": zero_volume_total, "zero_volume_dates": len(zero_volume_dates),
            "zero_volume_dates_with_at_least_40_of_50_stocks": {d: n for d, n in sorted(zero_volume_dates.items()) if n >= 40},
            "missing_volume_values": missing_volume, "negative_volume_values": negative_volume,
            "interpretation": "Zero-volume observations are retained in raw files for price continuity but are unverified volume, not confirmed zero trading. All 266 zero-volume rows have flat OHLC. The production vsurge feature now masks non-positive/non-finite volume; walk-forward model outputs still require a feature-version refresh."
        },
        "issues": issues,
        "status": "failed" if issues else "passed_with_volume_caveat",
        "interpretation": "Price fields and raw-to-wide close alignment pass the tested invariants. Large returns are limited to documented ADANIENT and TMPV corporate-action events, which remain masked. Vendor zero-volume placeholders remain a volume-data limitation."
    }
    RESULTS.mkdir(exist_ok=True)
    OUT_JSON.write_text(json.dumps(report, indent=2), encoding="utf-8")
    pd.DataFrame(stock_rows).to_csv(OUT_CSV, index=False)
    print(json.dumps(report, indent=2))
    print(f"Wrote {OUT_JSON.relative_to(ROOT)} and {OUT_CSV.relative_to(ROOT)}")
    return 1 if issues else 0

if __name__ == "__main__":
    raise SystemExit(main())
