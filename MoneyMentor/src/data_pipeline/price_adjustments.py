"""Documented, idempotent corporate-action basis normalisation.

TRENT's Yahoo-derived adjusted OHLCV history in this project changes basis at
2026-01-01: the 2025-12-31 close is about 1.5x the 2026-01-01 close, while an
independent adjusted history shows an ordinary +0.43% return across the date.
The 1.5 factor is independently explained by TRENT's 1:2 bonus (NSE Clearing
circular NCL/CMPT/74492; ex-date 2026-06-04; adjustment factor 1.5).

The 2026-01-01 onward series is already on the post-bonus basis. For dates
before 2026-01-01 only, prices are divided by 1.5 and volume is multiplied by
1.5 so all history is expressed on the same post-bonus share basis.

This function detects the known mixed-basis signature from the two anchor
sessions. It is idempotent: it changes data only when the 31-Dec/01-Jan close
ratio is in the 1.4..1.6 range. A corrected series (ratio near 1) is unchanged.
It deliberately does not guess when the anchors are absent or the ratio is
outside the documented ranges.
"""
from __future__ import annotations

import pandas as pd

TRENT_TICKER = "TRENT.NS"
TRENT_BOUNDARY = pd.Timestamp("2026-01-01")
TRENT_PREVIOUS_SESSION = pd.Timestamp("2025-12-31")
TRENT_PRICE_FACTOR = 1.0 / 1.5
TRENT_VOLUME_FACTOR = 1.5


def normalize_ticker_price_basis(ticker: str, frame: pd.DataFrame) -> tuple[pd.DataFrame, str]:
    """Return a copy normalised to the post-bonus basis, plus an audit status."""
    out = frame.copy()
    if ticker.upper() not in {TRENT_TICKER, "TRENT"}:
        return out, "not_applicable"
    if "Close" not in out.columns or not isinstance(out.index, pd.DatetimeIndex):
        return out, "skipped_missing_close_or_datetime_index"

    # Normalize timezone-free session dates and avoid changing the caller's index.
    idx = pd.DatetimeIndex(out.index).tz_localize(None).normalize()
    close = pd.to_numeric(out["Close"], errors="coerce")
    anchor = pd.Series(close.to_numpy(), index=idx)
    if TRENT_PREVIOUS_SESSION not in anchor.index or TRENT_BOUNDARY not in anchor.index:
        return out, "skipped_anchor_sessions_not_present"

    prev = float(anchor.loc[TRENT_PREVIOUS_SESSION].iloc[-1] if isinstance(anchor.loc[TRENT_PREVIOUS_SESSION], pd.Series) else anchor.loc[TRENT_PREVIOUS_SESSION])
    nxt = float(anchor.loc[TRENT_BOUNDARY].iloc[-1] if isinstance(anchor.loc[TRENT_BOUNDARY], pd.Series) else anchor.loc[TRENT_BOUNDARY])
    if not (pd.notna(prev) and pd.notna(nxt) and prev > 0 and nxt > 0):
        return out, "skipped_invalid_anchor_prices"

    ratio = prev / nxt
    if 0.90 <= ratio <= 1.10:
        return out, "already_normalized"
    if not 1.40 <= ratio <= 1.60:
        return out, f"manual_review_required_anchor_ratio_{ratio:.6f}"

    before = idx < TRENT_BOUNDARY
    price_cols = [c for c in ("Open", "High", "Low", "Close", "Adj Close") if c in out.columns]
    for col in price_cols:
        out.loc[before, col] = pd.to_numeric(out.loc[before, col], errors="coerce") * TRENT_PRICE_FACTOR
    if "Volume" in out.columns:
        out["Volume"] = pd.to_numeric(out["Volume"], errors="coerce").astype(float)
        out.loc[before, "Volume"] = out.loc[before, "Volume"] * TRENT_VOLUME_FACTOR

    return out, "normalized_pre_2026_01_01_prices_div_1_5_volume_times_1_5"
