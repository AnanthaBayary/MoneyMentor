"""Normalize the known mixed-basis TRENT history and rebuild the wide close panel.

This is a one-time, backup-preserving data repair. It uses the documented 1:2
bonus adjustment factor (1.5) and a secondary adjusted-history cross-check.
It does not claim that the daily NSE bhavcopy was independently downloaded.

Run from project root:
    python tools/normalize_trent_price_basis.py
"""
from __future__ import annotations

import os
import shutil
import sys
from datetime import date

import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "src", "data_pipeline"))
from price_adjustments import normalize_ticker_price_basis  # noqa: E402

RAW = os.path.join(ROOT, "data", "raw", "TRENT_NS.csv")
WIDE = os.path.join(ROOT, "data", "processed", "prices_wide.csv")
BACKUP_DIR = os.path.join(ROOT, "data", "raw", "source_archive")
BACKUP = os.path.join(BACKUP_DIR, "TRENT_NS_vendor_mixed_basis_before_fix_2026-11-05.csv")
AUDIT = os.path.join(ROOT, "results", "trent_price_adjustment_audit.csv")


def main():
    if not os.path.exists(RAW) or not os.path.exists(WIDE):
        raise SystemExit("Required TRENT raw file or prices_wide.csv is missing")

    raw = pd.read_csv(RAW, parse_dates=["Date"]).set_index("Date").sort_index()
    if not os.path.exists(BACKUP):
        os.makedirs(BACKUP_DIR, exist_ok=True)
        shutil.copy2(RAW, BACKUP)

    corrected, status = normalize_ticker_price_basis("TRENT.NS", raw)
    if status == "already_normalized":
        print("TRENT data already has a consistent adjustment basis; no changes made.")
        return
    if not status.startswith("normalized_"):
        raise SystemExit(f"TRENT correction not applied safely: {status}")

    # Record the exact anchor values before and after. The 31-Dec close is
    # divided by 1.5; 01-Jan is already on the post-bonus basis.
    d0, d1 = pd.Timestamp("2025-12-31"), pd.Timestamp("2026-01-01")
    before_prev = float(raw.loc[d0, "Close"])
    before_next = float(raw.loc[d1, "Close"])
    after_prev = float(corrected.loc[d0, "Close"])
    after_next = float(corrected.loc[d1, "Close"])
    before_ret = (before_next / before_prev - 1.0) * 100
    after_ret = (after_next / after_prev - 1.0) * 100

    tmp = RAW + ".tmp"
    out = corrected.copy()
    out.insert(0, "Date", out.index)
    out.to_csv(tmp, index=False, float_format="%.10g")
    os.replace(tmp, RAW)

    wide = pd.read_csv(WIDE, parse_dates=["Date"]).set_index("Date")
    wide["TRENT.NS"] = corrected["Close"].reindex(wide.index)
    wide.index.name = "Date"
    tmp_wide = WIDE + ".tmp"
    wide.to_csv(tmp_wide, float_format="%.10g")
    os.replace(tmp_wide, WIDE)

    pre_rows = int((raw.index < d1).sum())
    audit = pd.DataFrame([{
        "ticker": "TRENT.NS",
        "adjustment_boundary": d1.date().isoformat(),
        "historical_rows_adjusted": pre_rows,
        "price_factor_pre_boundary": 1 / 1.5,
        "volume_factor_pre_boundary": 1.5,
        "original_2025_12_31_close": before_prev,
        "corrected_2025_12_31_close": after_prev,
        "2026_01_01_close_unchanged": after_next,
        "original_2025_12_31_to_2026_01_01_return_pct": before_ret,
        "corrected_2025_12_31_to_2026_01_01_return_pct": after_ret,
        "source_basis": "Yahoo-derived adjusted OHLCV; mixed basis detected against independent adjusted historical series",
        "corporate_action_basis": "NSE Clearing NCL/CMPT/74492; TRENT 1:2 bonus; adjustment factor 1.5; ex-date 2026-06-04",
        "independent_crosscheck": "EquityPandit historical data; adjusted prices and volumes around 2025-12-29 to 2026-01-02",
        "official_daily_bhavcopy_downloaded": False,
        "original_raw_backup": os.path.relpath(BACKUP, ROOT),
        "status": "corrected_and_rebuilt_wide_close_series",
    }])
    audit.to_csv(AUDIT, index=False)

    # Idempotence check: applying the normalizer again must be a no-op.
    second, second_status = normalize_ticker_price_basis("TRENT.NS", corrected)
    if second_status != "already_normalized":
        raise AssertionError(f"Idempotence check failed: {second_status}")

    print(f"Status: {status}")
    print(f"Rows adjusted: {pre_rows}")
    print(f"31-Dec-2025 close: {before_prev:.6f} -> {after_prev:.6f}")
    print(f"01-Jan-2026 close: {before_next:.6f} (unchanged)")
    print(f"Close-to-close return: {before_ret:.4f}% -> {after_ret:.4f}%")
    print(f"Raw backup: {BACKUP}")
    print(f"Audit: {AUDIT}")


if __name__ == "__main__":
    main()
