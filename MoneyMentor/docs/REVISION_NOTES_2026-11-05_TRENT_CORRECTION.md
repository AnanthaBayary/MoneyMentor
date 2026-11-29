# Revision note: TRENT price-basis correction (05-Nov-2026)

- Root cause: the supplied Yahoo-derived TRENT adjusted OHLCV series uses a mixed bonus-adjustment basis across 31-Dec-2025 / 01-Jan-2026.
- Corporate-action factor: TRENT 1:2 bonus, factor 1.5, ex-date 04-Jun-2026 (NSE Clearing circular NCL/CMPT/74492).
- Independent check: EquityPandit reports adjusted closes 2,852.68 (31-Dec-2025) and 2,864.95 (01-Jan-2026), a +0.43% move.
- Correction: for all rows before 01-Jan-2026, divide Open/High/Low/Close by 1.5 and multiply Volume by 1.5. Rows on/after 01-Jan-2026 are unchanged.
- Result: 31-Dec-2025 close 4,272.6865 -> 2,848.4577; 31-Dec to 01-Jan close return -33.0467% -> approximately +0.4300%.
- Original file: `data/raw/source_archive/TRENT_NS_vendor_mixed_basis_before_fix_2026-11-05.csv`.
- Reproducibility: `src/data_pipeline/price_adjustments.py` contains the idempotent normalization; `tools/normalize_trent_price_basis.py` performed the one-time repair; `src/data_pipeline/update_prices.py` applies it to any full re-download if the mixed-basis signature recurs.
- Validation: automated test checks the factor, corrected return, idempotence and non-TRENT no-op.
- Evidence caveat: the official NSE Clearing circular establishes the corporate-action factor. EquityPandit is the independent adjusted-history cross-check. The daily NSE CM-UDiFF bhavcopy itself was not downloaded in this build; do not describe this as official daily-bhavcopy verification.
