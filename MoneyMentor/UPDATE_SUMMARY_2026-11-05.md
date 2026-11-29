# MoneyMentor update — 5 November 2026

## Work completed

1. **News sample source audit:** all 105 rows were matched to original NSE JSON records. `results/news_classification_audit.csv` includes source description, full raw announcement text, attachment URL, NSE sequence ID, existing reviewer fields, separate suggested category, confidence and rationale. 22 differences from the existing reviewer categories are flagged.
2. **Reviewer fields preserved:** `reviewer_category` and `reviewer_note` are byte-for-byte unchanged from the supplied latest archive. The `AI-assisted provisional:` wording is absent. All 105 `reviewer_status` values remain `pending_confirmation`; no assistant recommendation is represented as human ground truth.
3. **Scoring safeguard:** the news scoring script counts only rows explicitly marked `human_verified`. Running it against the current sample correctly reports no metrics because no human confirmations are recorded.
4. **Vulnerability score:** ran a sensitivity analysis on the saved score. Alternative weight schemes have Spearman rank correlations of 0.996–1.000 versus equal weights and top-10 overlap of 9–10/10. This is descriptive rank stability, not predictive validation. Added a 150-row future-outcome template and validator for 50 stocks across 20/63/126 trading-day horizons.
5. **Price anomalies:** TMPV and ADANIENT coincide with documented demerger price-basis changes and remain masked. TRENT's mixed vendor adjustment basis has been corrected: pre-01-Jan-2026 OHLC prices are divided by 1.5 and volume multiplied by 1.5; its 31-Dec-2025 to 01-Jan-2026 return is now approximately +0.43%. The original vendor file is backed up. The daily NSE bhavcopy was not downloaded in this build.
6. **Documentation:** refreshed methodology, results, limitations, fixed-universe survivorship-bias disclosure, news-review instructions and price-anomaly notes.
7. **Code/dashboard audit:** existing headless dashboard tests, display checks and smoke checks were run. No real browser session was possible in this build environment because Streamlit is not installed here; it is listed in project requirements for local setup.

## Verification results

- Automated test suite: **35 passed, 0 failed** in the consolidated final build.
- Dashboard display check: **57/57 passed** across three representative stocks.
- Dashboard headless smoke check: **status ok**.
- Data-quality check: **status ok**, 50 stocks, zero issues/warnings, latest raw price date 2026-11-04.
- Pipeline check: **zero issues**, 50 forecast rows, stock/sector connectedness end date 2026-11-04.
- Model validation: horizon-aware evaluation freshness **ready**; all six forecast tasks retain Models A/B rather than Model C.
- Research readiness remains **incomplete by design**: 105 news rows await human confirmation and future vulnerability outcomes do not yet exist.

## Still requires external or human input

- A person must inspect the 105 source announcements/attachments and confirm or correct the existing categories. The 22 flagged rows should be reviewed first.
- Future 20/63/126-session outcome windows after the 2026-11-04 score date must elapse and be populated from verified sources before predictive validation can be run.
- TRENT mixed price basis is corrected using the official 1.5 bonus factor and independent adjusted-history cross-check. Its original file is backed up. Daily NSE bhavcopy was not downloaded; exact TMPV/ADANIENT total-return reconstruction remains outside this correction.
- Run Streamlit in a real browser and test Windows Task Scheduler, real Yahoo/NSE downloads and unattended recovery on the project machine.
- Survivorship bias remains a disclosed limitation because the current Nifty 50 universe is applied retrospectively; historical membership reconstruction is out of scope.

6. **Pledge provenance:** 43 values match the promoter-share ratio, one row has an undefined promoter denominator, and six constituents are absent from the pledged-data export. Absent rows are not treated as verified zero pledge.
7. **News review workflow:** added an Excel workbook and import utility for explicit human decisions; no records are falsely marked human verified.
8. **Missing-data safety:** vulnerability score helper now preserves missing inputs instead of filling them with zero.
9. **Academic drafts:** added editable dissertation and PPT drafts with placeholders and limitations.
