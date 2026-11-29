"""
Shared company-risk features derived from prices and volume (all known at the close of day t).
Used by extreme_event_models.py, vol_baselines.py and the as-of pipeline so every model sees identical inputs.

  dd      log distance of the close from its trailing-252d high (drawdown)
  vsurge  log of 5-day mean valid volume / 126-day mean valid volume; zero-volume placeholders are missing
  rng21   log of 21-day mean intraday range ln(High/Low)
  beta    126-day beta to the equal-weight Nifty-50 return
  idio    share of 126-day variance NOT explained by the market (idiosyncratic share)
"""
import glob
import os

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
RAW = os.path.join(ROOT, "data", "raw")
SUSPECTS = [("TMPV", "2025-10-14"), ("ADANIENT", "2015-06-03")]
# TMPV 2025-10-14 and ADANIENT 2015-06-03 coincide with documented demerger
# price-basis changes; their price-only returns are not ordinary stock losses.
# TRENT history is normalised to the post-bonus basis by the data-pipeline
# adjustment utility, so its 2026-01-01 return is no longer masked. ADANIENT's
# same-day OHLC is inconsistent (Open/High ~₹294 versus Low/Close ~₹55-56),
# so exclude that range observation.
RANGE_SUSPECTS = [("ADANIENT", "2015-06-03")]
COMPANY_COLS = ["dd", "vsurge", "rng21", "beta", "idio"]


def load_ohlcv():
    """OHLCV for the Nifty-50 constituents only (data/raw also holds extra tickers such as YESBANK)."""
    d = {}
    universe = set(pd.read_csv(os.path.join(ROOT, "data", "reference", "nifty50_constituents.csv")).Symbol)
    for f in glob.glob(os.path.join(RAW, "*_NS.csv")):
        sym = os.path.basename(f)[:-7]
        if sym not in universe:
            continue
        x = pd.read_csv(f, parse_dates=["Date"]).set_index("Date").sort_index()
        d[sym] = x[~x.index.duplicated()]
    close = pd.DataFrame({k: v["Close"] for k, v in d.items()})
    close = close[close.index.dayofweek < 5]
    return d, close


def mask_suspect_intraday_ranges(hi: pd.DataFrame, lo: pd.DataFrame):
    """Return High/Low copies with known-invalid intraday ranges set to NaN.

    Raw OHLC files are never modified by this feature helper. Only the derived
    range feature excludes ADANIENT's suspect 2015-06-03 observation. TRENT's
    history is normalized upstream and its event-day return is no longer masked.
    """
    hi, lo = hi.copy(), lo.copy()
    for symbol, date in RANGE_SUSPECTS:
        ts = pd.Timestamp(date)
        if symbol in hi.columns and ts in hi.index:
            hi.loc[ts, symbol] = np.nan
        if symbol in lo.columns and ts in lo.index:
            lo.loc[ts, symbol] = np.nan
    return hi, lo


def mask_invalid_volume(vol: pd.DataFrame) -> pd.DataFrame:
    """Treat non-positive volume observations as unavailable for volume features.

    The supplied vendor history contains zero-volume rows with flat OHLC,
    including dates on which nearly/all constituents share the same pattern.
    Those values are not independently verified exchange turnover. Keep raw
    files unchanged, but exclude non-positive observations from rolling volume
    statistics. Rolling min_periods then requires enough valid observations.
    """
    out = vol.apply(pd.to_numeric, errors="coerce").copy()
    return out.where(np.isfinite(out) & out.gt(0))


def company_frames(d, close, r, mkt):
    vol = pd.DataFrame({k: v["Volume"] for k, v in d.items()}).reindex(close.index)
    vol = mask_invalid_volume(vol)
    hi = pd.DataFrame({k: v["High"] for k, v in d.items()}).reindex(close.index)
    lo = pd.DataFrame({k: v["Low"] for k, v in d.items()}).reindex(close.index)
    hi, lo = mask_suspect_intraday_ranges(hi, lo)
    vsurge = np.log((vol.rolling(5, min_periods=3).mean() + 1) / (vol.rolling(126, min_periods=100).mean() + 1))
    rng21 = np.log(np.log(hi / lo).rolling(21, min_periods=17).mean() + 1e-6)
    dd = np.log(close / close.rolling(252, min_periods=200).max())
    mvar = mkt.rolling(126, min_periods=100).var()
    beta = r.rolling(126, min_periods=100).cov(mkt).div(mvar, axis=0)
    idio = 1 - beta.pow(2).mul(mvar, axis=0) / r.rolling(126, min_periods=100).var()
    return {"vsurge": vsurge, "rng21": rng21, "dd": dd, "beta": beta, "idio": idio}


def log_returns(p: pd.DataFrame, max_gap: int = 5) -> pd.DataFrame:
    """Daily log returns that survive isolated missing-price days: on a day with a price, the return is measured
    from the last observed price (up to max_gap days back); on the missing day itself it stays NaN."""
    pf = p.ffill(limit=max_gap)
    return np.log(pf).diff().where(p.notna())
