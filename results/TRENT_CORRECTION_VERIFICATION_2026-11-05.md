# TRENT correction verification — 05-Nov-2026

## Applied normalization
- Ticker: TRENT.NS
- Boundary: 01-Jan-2026
- All observations before boundary: OHLC × 2/3; Volume × 1.5
- Observations on/after boundary: unchanged
- Original downloaded file: `data/raw/source_archive/TRENT_NS_vendor_mixed_basis_before_fix_2026-11-05.csv`

## Anchor result
| Metric | Before | After |
|---|---:|---:|
| 31-Dec-2025 close | ₹4,272.6865 | ₹2,848.4577 |
| 01-Jan-2026 close | ₹2,860.7061 | ₹2,860.7061 |
| 31-Dec to 01-Jan close return | -33.0467% | +0.4300% |

## Evidence and caveat
The factor 1.5 is the official NSE Clearing adjustment factor for TRENT's 1:2 bonus issue (ex-date 04-Jun-2026; circular NCL/CMPT/74492). EquityPandit's independent adjusted historical series shows 31-Dec-2025 close ₹2,852.68 and 01-Jan-2026 close ₹2,864.95 (+0.43%). The daily NSE CM-UDiFF bhavcopy was not downloaded in this build, so the repair is not claimed as a direct daily-bhavcopy match.

## Software verification
- Normalization function is idempotent: second application returns `already_normalized`.
- Future full Yahoo re-downloads run through the same signature-detecting normalizer.
- TRENT removed from the suspect return masks; TMPV and ADANIENT masks remain.
- Full forecasting, event, connectedness and as-of pipeline regenerated after correction.
- Automated tests: 35 passed, 0 failed.
- Pipeline check: 0 issues.
- Data-quality check: 0 issues, 0 warnings.
- Dashboard display checks: 57/57 passed (headless; real browser not tested).
