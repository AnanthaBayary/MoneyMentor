"""Download and reconcile official NSE price-volume and price-band-hit reports.

Run from the project root (Windows PowerShell):
    python tools/reconcile_nse_sources.py --task volume
    python tools/reconcile_nse_sources.py --task circuit --sessions 252
    python tools/reconcile_nse_sources.py --task both --sessions 252

The script uses NSE's public archive host, caches every successful download,
keeps raw vendor data untouched, and writes auditable row-level outputs.
It intentionally fails closed: missing archive files are reported, not treated
as zero volume or zero circuit hits.
"""
from __future__ import annotations

import argparse
import io
import re
import time
import zipfile
from datetime import date
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
RESULTS = ROOT / "results"
ZERO_AUDIT = RESULTS / "zero_volume_observations_audit.csv"
HOLIDAY_FILE = ROOT / "data" / "reference" / "nse_trading_holidays.csv"
# Exchange symbol changes: current ticker -> prior NSE symbols for the same listed company.
# The current symbol is always tried first; a prior symbol is used only when the current one is
# absent from that day's official file, and the match is recorded as *_via_prior_symbol with the
# NSE close alongside the vendor close so the alias can be eyeballed.
SYMBOL_ALIASES = {
    "SHRIRAMFIN": ["SRTRANSFIN"],
    "ETERNAL": ["ZOMATO"],
    "TMPV": ["TATAMOTORS"],
}
OFFLINE = False
PRICE_PANEL = ROOT / "data" / "processed" / "prices_wide.csv"
NSE = "https://nsearchives.nseindia.com"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/125 Safari/537.36",
    "Accept": "*/*",
    "Referer": "https://www.nseindia.com/all-reports",
}


def load_holidays() -> set[pd.Timestamp]:
    """Exchange holidays that must be confirmed in data/reference/nse_trading_holidays.csv.
    Fail-closed: a date is only treated as a non-session if it is listed there."""
    if not HOLIDAY_FILE.exists():
        return set()
    h = pd.read_csv(HOLIDAY_FILE, parse_dates=["date"])
    return set(pd.DatetimeIndex(h["date"]).normalize())


def _symbols_for(ticker: str) -> list[str]:
    return [str(ticker).upper()] + SYMBOL_ALIASES.get(str(ticker).upper(), [])


def _session() -> requests.Session:
    s = requests.Session(); s.headers.update(HEADERS)
    if OFFLINE:
        return s
    # Warm up the public NSE site before requesting the archive host.
    try:
        s.get("https://www.nseindia.com/all-reports", timeout=20)
    except requests.RequestException:
        pass
    return s


def _get_cached(session: requests.Session, url: str, path: Path, delay: float = 1.1) -> bytes:
    if path.exists() and path.stat().st_size:
        return path.read_bytes()
    if OFFLINE:
        raise FileNotFoundError(f"not in local cache (offline mode): {path.name}")
    last_error = None
    for attempt in range(1, 4):
        try:
            time.sleep(delay if attempt == 1 else delay * attempt)
            r = session.get(url, timeout=45)
            r.raise_for_status()
            content = r.content
            if not content or content[:2] != b"PK":
                raise ValueError(f"Expected ZIP archive but got {len(content)} bytes from {url}")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
            return content
        except Exception as exc:
            last_error = exc
    raise RuntimeError(f"Failed after 3 attempts: {url}: {last_error}")


def _date_url(d: pd.Timestamp) -> str:
    d = pd.Timestamp(d).normalize()
    if d < pd.Timestamp("2024-07-08"):
        # Legacy CM bhavcopy archive (retired from July 8, 2024).
        mon = d.strftime("%b").upper()
        name = f"cm{d.day:02d}{mon}{d.year}bhav.csv.zip"
        return f"{NSE}/content/historical/EQUITIES/{d.year}/{mon}/{name}"
    name = f"BhavCopy_NSE_CM_0_0_0_{d:%Y%m%d}_F_0000.csv.zip"
    return f"{NSE}/content/cm/{name}"


def _read_zip_csv(blob: bytes, prefer: tuple[str, ...] = ()) -> pd.DataFrame:
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        names = z.namelist()
        candidates = [n for n in names if n.lower().endswith(".csv")]
        if not candidates:
            raise ValueError(f"No CSV member in archive: {names[:8]}")
        selected = None
        for pref in prefer:
            selected = next((n for n in candidates if Path(n).name.lower().startswith(pref.lower())), None)
            if selected:
                break
        selected = selected or candidates[0]
        with z.open(selected) as f:
            df = pd.read_csv(f, low_memory=False)
    df.columns = [str(c).strip().lower().replace(" ", "_") for c in df.columns]
    return df


def _first_col(df: pd.DataFrame, names: tuple[str, ...]) -> str | None:
    for name in names:
        if name in df.columns:
            return name
    return None


def reconcile_volume() -> dict:
    if not ZERO_AUDIT.exists():
        raise FileNotFoundError(ZERO_AUDIT)
    audit = pd.read_csv(ZERO_AUDIT, dtype={"ticker": str})
    audit["date"] = pd.to_datetime(audit["date"], errors="coerce").dt.normalize()
    cache = RAW / "nse_official_bhavcopy_zero_volume"
    session = _session()
    outputs: list[dict] = []
    holidays = load_holidays()
    for d, group in audit.groupby("date", sort=True):
        ds = pd.Timestamp(d)
        cache_file = cache / f"{ds:%Y%m%d}.zip"
        url = _date_url(ds)
        if ds in holidays:
            # No official bhavcopy exists for an exchange holiday; the vendor row is a non-session placeholder.
            for r in group.itertuples(index=False):
                outputs.append({"ticker": r.ticker, "date": ds.date().isoformat(), "vendor_volume": 0,
                                "nse_volume": None, "nse_trade_count": None,
                                "status": "nse_holiday_no_session_vendor_placeholder",
                                "official_source_url": "data/reference/nse_trading_holidays.csv"})
            continue
        try:
            blob = _get_cached(session, url, cache_file)
            df = _read_zip_csv(blob)
            sym = _first_col(df, ("tckrsymb", "symbol"))
            series = _first_col(df, ("sctysrs", "series"))
            vol = _first_col(df, ("ttltradgvol", "tottrdqty", "total_traded_quantity", "traded_quantity"))
            trades = _first_col(df, ("ttlnboftxsexctd", "total_trades", "no_of_trades", "trades"))
            if not sym or not vol:
                raise ValueError(f"Unrecognized bhavcopy columns: {df.columns.tolist()}")
            df[sym] = df[sym].astype(str).str.strip().str.upper()
            if series:
                df[series] = df[series].astype(str).str.strip().str.upper()
            df[vol] = pd.to_numeric(df[vol].astype(str).str.replace(",", "", regex=False), errors="coerce")
            for r in group.itertuples(index=False):
                match = pd.DataFrame()
                for cand in _symbols_for(r.ticker):  # current symbol first, then prior symbols
                    match = df[df[sym] == cand]
                    if not match.empty:
                        break
                alias_used = bool(not match.empty and match.iloc[0][sym] != str(r.ticker).upper())
                if series and not match.empty:
                    eq = match[match[series] == "EQ"]
                    if not eq.empty:
                        match = eq
                if match.empty:
                    outputs.append({"ticker": r.ticker, "date": ds.date().isoformat(), "vendor_volume": 0,
                                    "nse_volume": None, "nse_trade_count": None, "status": "symbol_not_found_in_official_bhavcopy",
                                    "official_source_url": url})
                    continue
                row = match.iloc[0]
                close_col = _first_col(df, ("clspric", "close", "close_price"))
                nse_close = pd.to_numeric(row[close_col], errors="coerce") if close_col else None
                nse_vol = row[vol]
                nse_trades = pd.to_numeric(row[trades], errors="coerce") if trades else None
                if pd.isna(nse_vol):
                    status = "official_volume_missing"
                elif nse_vol > 0:
                    status = ("vendor_zero_volume_placeholder_confirmed_via_prior_symbol" if alias_used
                              else "vendor_zero_volume_placeholder_confirmed")
                elif nse_trades is not None and pd.notna(nse_trades) and nse_trades > 0:
                    status = "official_volume_zero_but_trade_count_positive_review"
                else:
                    status = "official_zero_volume_or_no_trades_confirmed"
                outputs.append({"ticker": r.ticker, "date": ds.date().isoformat(), "vendor_volume": 0,
                                "nse_volume": None if pd.isna(nse_vol) else float(nse_vol),
                                "nse_symbol_used": str(row[sym]),
                                "vendor_close": float(r.close) if hasattr(r, "close") and pd.notna(r.close) else None,
                                "nse_close": None if nse_close is None or pd.isna(nse_close) else float(nse_close),
                                "nse_trade_count": None if nse_trades is None or pd.isna(nse_trades) else float(nse_trades),
                                "status": status, "official_source_url": url})
        except Exception as exc:
            for r in group.itertuples(index=False):
                outputs.append({"ticker": r.ticker, "date": ds.date().isoformat(), "vendor_volume": 0,
                                "nse_volume": None, "nse_trade_count": None,
                                "status": f"download_or_parse_failed: {type(exc).__name__}: {exc}",
                                "official_source_url": url})
    out = pd.DataFrame(outputs)
    out_path = RESULTS / "nse_zero_volume_reconciliation.csv"
    out.to_csv(out_path, index=False)
    counts = out.status.value_counts().to_dict()
    report = {"records": int(len(out)), "dates": int(out.date.nunique()), "status_counts": counts,
              "completed_official_matches": int(out.status.str.startswith("vendor_zero_volume_placeholder_confirmed").sum()
                  + out.status.str.startswith("official_zero_volume_or_no_trades_confirmed").sum()),
              "holiday_non_session_rows": int(out.status.eq("nse_holiday_no_session_vendor_placeholder").sum()),
              "unresolved_rows": int((~out.status.str.startswith(("vendor_zero_volume_placeholder_confirmed", "official_zero_volume_or_no_trades_confirmed", "nse_holiday_no_session"))).sum()),
              "output": str(out_path.relative_to(ROOT)),
              "note": "Only NSE-matched rows are confirmed. Download/parse failures remain unresolved; they are never converted to zero."}
    return report


def _parse_band_hits(blob: bytes, d: pd.Timestamp) -> pd.DataFrame:
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        members = [n for n in z.namelist() if re.search(r"(^|/)bh\d{6,8}\.csv$", n, re.I)]
        if not members:
            # An archive with no BH member is not assumed to mean zero hits.
            raise ValueError(f"Price-band-hit member not found; archive members={z.namelist()[:15]}")
        with z.open(members[0]) as f:
            raw = f.read()
    try:
        df = pd.read_csv(io.BytesIO(raw), low_memory=False)
        df.columns = [str(c).strip().lower().replace(" ", "_").replace("/", "_") for c in df.columns]
        if not any(c in df.columns for c in ("symbol", "tckrsymb")):
            raise ValueError("no recognizable header")
    except Exception:
        df = pd.read_csv(io.BytesIO(raw), header=None, low_memory=False)
        if df.shape[1] < 4:
            raise ValueError(f"Unexpected BH report shape {df.shape}")
        cols = ["symbol", "series", "security", "high_low", "index_flag"][:df.shape[1]]
        df.columns = cols + [f"extra_{i}" for i in range(max(0, df.shape[1]-len(cols)))]
    sym = _first_col(df, ("symbol", "tckrsymb"))
    ser = _first_col(df, ("series", "sctysrs"))
    side = _first_col(df, ("high_low", "highlow", "hit_type", "price_band_hit"))
    if not sym:
        raise ValueError(f"Unexpected BH columns: {df.columns.tolist()}")
    df["ticker"] = df[sym].astype(str).str.strip().str.upper()
    if ser:
        df = df[df[ser].astype(str).str.strip().str.upper().isin(["EQ", "BE", "BZ"])].copy()
    df["hit_side"] = df[side].astype(str).str.strip().str.upper() if side else "UNKNOWN"
    df["date"] = d.date().isoformat()
    return df[["date", "ticker", "hit_side"]].drop_duplicates()


def rebuild_circuit_frequency(sessions: int = 252) -> dict:
    prices = pd.read_csv(PRICE_PANEL, usecols=["Date"], parse_dates=["Date"])
    holidays = load_holidays()
    panel = pd.DatetimeIndex(prices.Date.dropna().drop_duplicates().sort_values())
    # Vendor panels contain placeholder rows on exchange holidays; only true sessions count.
    dates = pd.DatetimeIndex([d for d in panel if d.normalize() not in holidays]).sort_values()[-sessions:]
    if len(dates) != sessions:
        raise ValueError(f"Requested {sessions} true sessions but price panel has only {len(dates)}")
    excluded_holidays = sorted(d for d in holidays if dates.min() <= d <= dates.max())
    cache = RAW / "nse_pr_bhavcopy"
    session = _session()
    daily_frames: list[pd.DataFrame] = []
    status_rows: list[dict] = []
    for i, d in enumerate(dates, 1):
        ddmmyy = d.strftime("%d%m%y")
        url = f"{NSE}/content/historical/EQUITIES/{d.year}/{d.strftime('%b').upper()}/PR{ddmmyy}.zip"
        cache_file = cache / f"PR{ddmmyy}.zip"
        try:
            try:
                blob = _get_cached(session, url, cache_file)
            except Exception:
                fallback_url = f"{NSE}/archives/equities/bhavcopy/pr/PR{ddmmyy}.zip"
                blob = _get_cached(session, fallback_url, cache_file)
                url = fallback_url
            hits = _parse_band_hits(blob, d)
            daily_frames.append(hits)
            status_rows.append({"date": d.date().isoformat(), "status": "official_report_parsed", "hit_rows": len(hits), "url": url})
        except Exception as exc:
            status_rows.append({"date": d.date().isoformat(), "status": f"unavailable_or_parse_failed: {type(exc).__name__}: {exc}", "hit_rows": None, "url": url})
        if i % 25 == 0:
            print(f"Circuit archive progress: {i}/{len(dates)}")
    daily = pd.concat(daily_frames, ignore_index=True) if daily_frames else pd.DataFrame(columns=["date", "ticker", "hit_side"])
    daily_path = RESULTS / "nse_price_band_hits_daily.csv"
    daily.to_csv(daily_path, index=False)
    status = pd.DataFrame(status_rows)
    status_path = RESULTS / "nse_price_band_archive_coverage.csv"
    status.to_csv(status_path, index=False)
    # Include all 50 names from the universe even when no hits were recorded.
    universe = pd.read_csv(ROOT / "data" / "reference" / "nifty50_constituents.csv")
    ticker_col = "Symbol" if "Symbol" in universe.columns else universe.columns[0]
    tickers = universe[ticker_col].astype(str).str.strip().str.upper().str.replace(r"\.NS$", "", regex=True)
    valid = daily[daily.ticker.isin(set(tickers))]
    summary = valid.groupby("ticker").agg(
        circuit_hit_days=("date", "nunique"),
        upper_hits=("hit_side", lambda s: s.astype(str).str.strip().str.upper().isin(["H", "HIGH", "UPPER", "UP"]).sum()),
        lower_hits=("hit_side", lambda s: s.astype(str).str.strip().str.upper().isin(["L", "LOW", "LOWER", "DOWN"]).sum()),
    )
    summary = summary.reindex(tickers).fillna(0).astype(int)
    summary["sessions_requested"] = sessions
    successful = int(status.status.eq("official_report_parsed").sum())
    summary["sessions_with_official_report"] = successful
    summary["coverage_pct"] = round(100 * successful / sessions, 2)
    summary["window_start"] = dates.min().date().isoformat()
    summary["window_end"] = dates.max().date().isoformat()
    summary["holiday_rows_excluded_from_window"] = len(excluded_holidays)
    summary = summary.reset_index().rename(columns={ticker_col: "ticker"})
    summary_path = RESULTS / f"circuit_frequency_last_{sessions}_sessions.csv"
    summary.to_csv(summary_path, index=False)
    return {"sessions_requested": sessions, "sessions_with_official_report": successful,
            "sessions_missing_or_failed": sessions-successful, "hit_rows": int(len(daily)),
            "outputs": [str(p.relative_to(ROOT)) for p in (daily_path, status_path, summary_path)],
            "note": "Frequency counts securities listed in NSE's daily BH price-band-hit report. This is an event count, not a count of every intraday touch. Do not score from incomplete date coverage."}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--task", choices=["volume", "circuit", "both"], default="both")
    ap.add_argument("--sessions", type=int, default=252, help="number of TRUE exchange sessions (holidays excluded)")
    ap.add_argument("--offline", action="store_true", help="use only files already cached under data/raw; no network")
    args = ap.parse_args()
    global OFFLINE
    OFFLINE = args.offline
    RESULTS.mkdir(exist_ok=True, parents=True)
    reports = {}
    if args.task in ("volume", "both"):
        reports["volume"] = reconcile_volume()
    if args.task in ("circuit", "both"):
        reports["circuit"] = rebuild_circuit_frequency(args.sessions)
    print(pd.Series(reports).to_json(indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
