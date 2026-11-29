"""Quantify the impact of excluding zero/invalid vendor volume from vsurge.

Raw OHLCV files are read-only. The old calculation is reconstructed only for
comparison; the production feature uses mask_invalid_volume().
"""
from __future__ import annotations
import json, os
from datetime import datetime
import numpy as np
import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
import sys
sys.path.insert(0, os.path.join(ROOT, "src", "prediction"))
import company_features as cf
OUT = os.path.join(ROOT, "results", "volume_feature_impact_audit.json")
CSV = os.path.join(ROOT, "results", "volume_feature_impact_by_stock.csv")
ZERO_CSV = os.path.join(ROOT, "results", "zero_volume_observations_audit.csv")

def main():
    d, close = cf.load_ohlcv()
    r = cf.log_returns(close)
    mkt = r.mean(axis=1)
    raw_vol = pd.DataFrame({k: v["Volume"] for k, v in d.items()}).reindex(close.index)
    cleaned_vol = cf.mask_invalid_volume(raw_vol)
    old_vsurge = np.log((raw_vol.rolling(5, min_periods=3).mean() + 1) /
                        (raw_vol.rolling(126, min_periods=100).mean() + 1))
    new_vsurge = np.log((cleaned_vol.rolling(5, min_periods=3).mean() + 1) /
                        (cleaned_vol.rolling(126, min_periods=100).mean() + 1))
    records=[]
    for ticker in sorted(raw_vol.columns):
        a, b = old_vsurge[ticker], new_vsurge[ticker]
        valid = a.notna() & b.notna()
        diff = (b-a).where(valid)
        records.append({
            "ticker": ticker,
            "zero_or_invalid_volume_rows": int((~np.isfinite(raw_vol[ticker]) | raw_vol[ticker].le(0)).sum()),
            "vsurge_common_rows": int(valid.sum()),
            "vsurge_changed_rows": int((diff.abs() > 1e-12).sum()),
            "vsurge_mean_abs_change": float(diff.abs().mean()) if valid.any() else None,
            "vsurge_max_abs_change": float(diff.abs().max()) if valid.any() else None,
            "new_vsurge_missing_rows": int(b.isna().sum()),
        })
    summary=pd.DataFrame(records)
    summary.to_csv(CSV,index=False)
    zero_mask = raw_vol.eq(0)
    missing_mask = raw_vol.isna()
    zero_rows = []
    for ticker, frame in d.items():
        z = frame.loc[pd.to_numeric(frame["Volume"], errors="coerce").eq(0), ["Open", "High", "Low", "Close", "Volume"]].copy()
        for dt, row in z.iterrows():
            zero_rows.append({"ticker": ticker, "date": pd.Timestamp(dt).date().isoformat(),
                              "open": float(row.Open), "high": float(row.High), "low": float(row.Low),
                              "close": float(row.Close), "volume": float(row.Volume),
                              "flat_ohlc": bool(np.isclose([row.Open, row.High, row.Low, row.Close], row.Close).all())})
    zero_frame = pd.DataFrame(zero_rows).sort_values(["date", "ticker"])
    zero_frame.to_csv(ZERO_CSV, index=False)
    zero_cells = int(zero_mask.sum().sum())
    missing_cells = int(missing_mask.sum().sum())
    report={
        "checked_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "treatment": "Non-positive and non-finite volume are treated as missing only in vsurge calculation; raw OHLCV is unchanged.",
        "zero_volume_cells": zero_cells,
        "zero_volume_dates": int(zero_mask.any(axis=1).sum()),
        "stocks_with_zero_volume": int(zero_mask.any(axis=0).sum()),
        "zero_volume_rows_with_flat_ohlc": int(zero_frame.flat_ohlc.sum()),
        "zero_volume_rows_with_nonflat_ohlc": int((~zero_frame.flat_ohlc).sum()),
        "dates_with_at_least_49_zero_volume_constituents": {str(k.date()): int(v) for k, v in zero_frame.groupby(pd.to_datetime(zero_frame.date)).size().items() if v >= 49},
        "missing_volume_cells_from_date_alignment_or_source": missing_cells,
        "dates_with_any_missing_volume": int(missing_mask.any(axis=1).sum()),
        "stocks_with_any_missing_volume": int(missing_mask.any(axis=0).sum()),
        "stocks_audited": int(len(summary)),
        "total_vsurge_changed_rows": int(summary.vsurge_changed_rows.sum()),
        "stocks_with_vsurge_changes": int((summary.vsurge_changed_rows > 0).sum()),
        "mean_abs_vsurge_change_across_stocks": float(summary.vsurge_mean_abs_change.mean()),
        "limitations": [
            "Zero volume is treated as unverified/missing, not proof of no trade. The 6,733 NaN cells are pre-existing absent stock-date observations introduced by aligning the constituent histories on a common calendar and are not counted as zero-volume rows.",
            "No official NSE bhavcopy was supplied to verify the affected rows.",
            "Model performance changes must be evaluated from the refreshed walk-forward outputs; feature changes alone do not establish better predictive performance."
        ],
        "by_stock_csv": os.path.relpath(CSV, ROOT),
        "zero_observation_csv": os.path.relpath(ZERO_CSV, ROOT)
    }
    with open(OUT,"w",encoding="utf-8") as f: json.dump(report,f,indent=2)
    print(json.dumps(report,indent=2))

if __name__ == "__main__": main()
