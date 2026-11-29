"""
Incremental, corruption-safe price updater (used by the automated daily job).

    python src/data_pipeline/update_prices.py            # update all Nifty-50 tickers
    python src/data_pipeline/update_prices.py --full     # force a full re-download

Why not simply re-download everything every day (as the original starter script did)?  That re-downloads all history and rebuilds prices_wide.csv
only from the tickers that succeeded, so one failed download would silently drop a stock from the project.
This updater instead:
  * downloads only the last ~14 days per ticker and merges them into data/raw/<TICKER>_NS.csv;
  * Yahoo's auto-adjusted prices are revised after dividends/splits, so the overlap days are compared: if the new/old ratio
    is consistent it rescales the stored history to the new basis (exactly how an adjustment works); if it is inconsistent
    it re-downloads that ticker in full;
  * never deletes a ticker: a failed download keeps the existing file;
  * drops today's bar if the market has not closed yet (IST 15:30 + buffer);
  * rebuilds data/processed/prices_wide.csv atomically from the raw files.
Exit code 0 even if some tickers fail (reported in the output); 1 only if nothing could be updated at all.
"""
import argparse
import math
import os
import sys
import time
from datetime import datetime, timedelta, timezone

import pandas as pd

from price_adjustments import normalize_ticker_price_basis

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
RAW = os.path.join(ROOT, "data", "raw")
PROC = os.path.join(ROOT, "data", "processed")
START_DATE = "2015-01-01"
IST = timezone(timedelta(hours=5, minutes=30))
COLS = ["Close", "High", "Low", "Open", "Volume"]
DOWNLOAD_ATTEMPTS = {}


def yf_download(ticker, start, retries=4, timeout=30):
    """Download with bounded retries, including transient parser/API exceptions and empty responses."""
    import yfinance as yf
    df = None
    errors = []
    for k in range(retries):
        DOWNLOAD_ATTEMPTS[ticker] = k + 1
        try:
            df = yf.download(ticker, start=start, end=None, progress=False, auto_adjust=True,
                             timeout=timeout, threads=False)
            if df is not None and not df.empty:
                break
            errors.append(f"attempt {k + 1}: empty response")
            print(f"[Yahoo retry] {ticker}: attempt {k + 1}/{retries} returned no rows", flush=True)
        except Exception as exc:  # yfinance can surface requests, JSON and API-specific exception types
            errors.append(f"attempt {k + 1}: {type(exc).__name__}: {exc}")
            print(f"[Yahoo retry] {ticker}: attempt {k + 1}/{retries} failed ({type(exc).__name__}: {exc})", flush=True)
        if k < retries - 1:
            time.sleep(min(30, 2 * (k + 1) ** 2))
    if df is None or df.empty:
        detail = "; ".join(errors[-4:]) or "empty response"
        raise RuntimeError(f"Yahoo download failed for {ticker} after {retries} attempts: {detail}")
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    df.index.name = "Date"
    return df[[c for c in COLS if c in df.columns]]


def market_closed_today(now=None):
    now = now or datetime.now(IST)
    return now.weekday() >= 5 or (now.hour, now.minute) >= (16, 0)


def merge_ticker(old: pd.DataFrame, new: pd.DataFrame, tol=0.003):
    """Returns (merged, status). status in {'appended','rescaled','needs_full','no_new_data'}."""
    if new is None or new.empty:
        return old, "no_new_data"
    new = new[new["Close"].notna()]
    overlap = old.index.intersection(new.index)
    if len(overlap) < 3:
        if new.index.min() > old.index.max() + pd.Timedelta(days=12):
            return old, "needs_full"                      # a hole between stored data and the download
        status, scale = "appended", 1.0
    else:
        ratio = (new.loc[overlap, "Close"] / old.loc[overlap, "Close"]).replace([float("inf")], float("nan")).dropna()
        if len(ratio) < 3:
            return old, "needs_full"
        med = float(ratio.median())
        if ((ratio / med) - 1).abs().max() > tol:
            return old, "needs_full"
        scale = med
        if abs(med - 1) > 1e-4:
            # factor < 1: history was revised DOWN (typical for dividends: ~0.98-0.999). A factor far from 1 (e.g. < 0.95) suggests
            # a split/bonus/demerger and deserves a manual look.
            status = f"rescaled x{med:.4f}" + (" LARGE-CHECK" if abs(med - 1) > 0.03 else "")
        else:
            status = "appended"
    base = old[old.index < new.index.min()].copy()
    if scale != 1.0:
        for c in ("Close", "High", "Low", "Open"):
            if c in base:
                base[c] = base[c] * scale
    merged = pd.concat([base, new[[c for c in COLS if c in new.columns]]])
    merged = merged[~merged.index.duplicated(keep="last")].sort_index()
    return merged, status


def validate_download(df):
    """Reject malformed downloads before they can replace a valid on-disk history."""
    if df is None or not isinstance(df, pd.DataFrame) or df.empty:
        return False, "empty or non-DataFrame download"
    if "Close" not in df.columns:
        return False, "download has no Close column"
    if not isinstance(df.index, pd.DatetimeIndex):
        return False, "download index is not a DatetimeIndex"
    if df.index.hasnans:
        return False, "download contains invalid dates"
    if df.index.has_duplicates:
        return False, "download contains duplicate dates"
    close = pd.to_numeric(df["Close"], errors="coerce")
    if close.isna().any() or not close.map(lambda x: math.isfinite(float(x))).all():
        return False, "download contains missing or non-finite Close values"
    if (close <= 0).any():
        return False, "download contains non-positive Close values"
    return True, "ok"


def read_raw(path):
    d = pd.read_csv(path, parse_dates=["Date"]).set_index("Date").sort_index()
    return d[~d.index.duplicated()]


def write_raw(path, df, ticker):
    out = df.copy()
    out["ticker"] = ticker
    tmp = path + ".tmp"
    out.to_csv(tmp)
    os.replace(tmp, path)


def recover_pending_write(path, ticker):
    """Recover a newer interrupted write only after validating its overlap."""
    tmp = path + ".tmp"
    if not os.path.exists(tmp) or not os.path.exists(path):
        return "none"
    try:
        old = read_raw(path)
        candidate = read_raw(tmp)
        if candidate.empty or candidate.index.max() <= old.index.max():
            return "discarded"
        merged, status = merge_ticker(old, candidate)
        if status == "needs_full":
            return "rejected"
        write_raw(path, merged, ticker)
        return "recovered"
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def update_all(tickers, download=yf_download, full=False, now=None, delay=0.5, verbose=True):
    os.makedirs(RAW, exist_ok=True)
    report = {}
    closed = market_closed_today(now)
    today = (now or datetime.now(IST)).date()
    for t in tickers:
        path = os.path.join(RAW, f"{t.replace('.', '_')}.csv")
        adjustment_status = None
        try:
            pending = recover_pending_write(path, t)
            old = read_raw(path) if os.path.exists(path) else pd.DataFrame()
            if full or old.empty:
                new, status = download(t, START_DATE), "full"
                valid, reason = validate_download(new)
                if not valid:
                    report[t] = ("failed: " if old.empty else "kept_existing: ") + reason
                    continue
                new, adjustment_status = normalize_ticker_price_basis(t, new)
                merged = new.sort_index()
            else:
                start = (old.index.max() - pd.Timedelta(days=14)).strftime("%Y-%m-%d")
                new = download(t, start)
                valid, reason = validate_download(new)
                if not valid:
                    report[t] = f"kept_existing: {reason}"
                    continue
                new, adjustment_status = normalize_ticker_price_basis(t, new)
                merged, status = merge_ticker(old, new)
                if status == "needs_full":
                    new = download(t, START_DATE)
                    valid, reason = validate_download(new)
                    if not valid:
                        report[t] = f"kept_existing: full redownload invalid ({reason})"
                        continue
                    new, adjustment_status = normalize_ticker_price_basis(t, new)
                    merged, status = new.sort_index(), "full_redownload"
            if not closed:                                # partial intraday bar must not enter the dataset
                merged = merged[merged.index.date < today]
            write_raw(path, merged, t)
            if t.upper() in {"TRENT.NS", "TRENT"} and adjustment_status is not None:
                report[t] = f"{status}; {adjustment_status} (last {merged.index.max().date()})"
            else:
                report[t] = f"{status} (last {merged.index.max().date()})"
            if pending == "recovered":
                report[t] = "recovered_pending_write; " + report[t]
        except Exception as e:                            # one bad ticker never stops the others
            report[t] = f"error: {type(e).__name__}: {e}"
        if verbose:
            print(f"{t}: {report[t]}", flush=True)
        time.sleep(delay)
    return report


def rebuild_wide(tickers):
    cols = {}
    for t in tickers:
        path = os.path.join(RAW, f"{t.replace('.', '_')}.csv")
        if os.path.exists(path):
            cols[t] = read_raw(path)["Close"]
    wide = pd.DataFrame(cols).sort_index()
    wide.index.name = "Date"
    os.makedirs(PROC, exist_ok=True)
    out = os.path.join(PROC, "prices_wide.csv")
    tmp = out + ".tmp"
    wide.to_csv(tmp)
    os.replace(tmp, out)
    return wide


def universe_tickers():
    syms = pd.read_csv(os.path.join(ROOT, "data", "reference", "nifty50_constituents.csv"))["Symbol"].tolist()
    return [s + ".NS" for s in syms]


def write_report(report, tickers):
    """results/price_update_report.csv: per-ticker status and the last price date actually held for it."""
    rows = []
    for t in tickers:
        path = os.path.join(RAW, f"{t.replace('.', '_')}.csv")
        last = read_raw(path).index.max() if os.path.exists(path) else pd.NaT
        rows.append({"ticker": t, "status": report.get(t, "not_attempted"), "last_price_date": last,
                     "download_attempts": DOWNLOAD_ATTEMPTS.get(t, 1 if t in report else 0)})
    rep = pd.DataFrame(rows)
    ref = rep["last_price_date"].max()
    rep["days_behind_latest"] = (ref - rep["last_price_date"]).dt.days
    os.makedirs(os.path.join(ROOT, "results"), exist_ok=True)
    rep.to_csv(os.path.join(ROOT, "results", "price_update_report.csv"), index=False)
    return rep


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--full", action="store_true")
    a = ap.parse_args()
    tk = universe_tickers()
    rep = update_all(tk, full=a.full)
    ok = [t for t, s in rep.items() if not s.startswith(("failed", "error", "kept_existing"))]
    if not ok:
        print("Nothing could be updated (network/Yahoo problem?). Existing files left untouched.")
        write_report(rep, tk)
        sys.exit(1)
    wide = rebuild_wide(tk)
    r = write_report(rep, tk)
    bad = r[r["status"].str.startswith(("failed", "error", "kept_existing", "not_attempted"))]
    behind = r[r["days_behind_latest"] > 3]
    current = int((r["days_behind_latest"] <= 3).sum())
    print(f"\n{current}/{len(tk)} tickers are up to date; wide file {wide.shape}, last date {wide.index.max().date()}")
    if len(bad) or len(behind):
        print("ATTENTION - not fully updated:", sorted(set(bad.ticker) | set(behind.ticker)), "(see results/price_update_report.csv)")
        sys.exit(3)                                  # partial failure is visible as a failed step in the daily job
