# MoneyMentor — consolidated final handover (05-Nov-2026)

## Package scope

This is the consolidated project package for the agreed scope: a fixed-universe, 50-current-constituent Nifty 50 research system with multi-horizon volatility forecasting, extreme-event probability estimation, news feature comparison, stock/sector volatility connectedness, early-warning flags, Streamlit dashboard and daily automation. Historical Nifty 50 membership reconstruction is not required; survivorship bias remains disclosed.

## Latest verification in this build

- Python compileall: passed.
- Automated suite: **35 passed, 0 failed**.
- Dashboard display checks: **57/57 passed** for ADANIENT, APOLLOHOSP and ITC.
- Headless Streamlit smoke check: passed against a stub; this is not a real browser session.
- Pipeline check: **0 issues**, 50 forecast rows, stock/sector connectedness through 04-Nov-2026.
- Data quality: 50 stocks, 0 issues, 0 warnings, prices through 04-Nov-2026.
- Horizon-aware evaluation freshness: ready for six tasks.

## Changes in this consolidated build

1. Vulnerability input audit now distinguishes 43 source-matched pledge values, one source row with undefined promoter-share ratio (ICICIBANK), and six constituents absent from the supplied pledged-data export (ETERNAL, HDFCLIFE, INDIGO, JIOFIN, NESTLEIND, SBILIFE). Absence is not treated as verified 0% pledge.
2. Dashboard displays pledge provenance rather than showing an absent source row as a verified zero.
3. `src/analysis/vulnerability_score.py` preserves missing component values as missing by default. The saved score artifact was not rebuilt because the original circuit-frequency source is absent.
4. Added `results/news_classification_review_workbook.xlsx` and `tools/import_news_review_workbook.py`. Original reviewer fields/notes remain intact; only explicit human decisions are imported and marked verified.
5. TRENT's mixed adjustment-basis discontinuity is corrected: pre-01-Jan-2026 OHLC prices are divided by 1.5 and volume is multiplied by 1.5. The original vendor file is backed up, the 01-Jan-2026 return is no longer masked, and the daily NSE bhavcopy was not downloaded in this build. The corrected close-to-close return is approximately +0.43%.
6. Added editable dissertation and presentation drafts under `submission/`.

## Still requires evidence or user-side execution

- Human confirmation of the 105 announcement labels (0/105 human verified; 22 differences are review priorities, not automatically wrong labels).
- Future market observations for the 150 prospective vulnerability outcomes (all pending because score date is 04-Nov-2026).
- A documented original source for circuit-frequency inputs before rebuilding the composite score.
- Optional primary-source appendix: attach official NSE CM-UDiFF bhavcopy for TRENT 31-Dec-2025 and 01-Jan-2026 if required by the supervisor; TMPV/ADANIENT demerger raw-row verification also remains separate.
- Real Streamlit browser test, live Yahoo/NSE download test, Windows Task Scheduler run and real network failure/recovery test.
- Student/supervisor details, university-specific dissertation formatting, actual screenshots and final academic review.

## Key files

- `submission/MoneyMentor_Dissertation_Draft.docx` — editable report draft; replace placeholders and follow university template.
- `submission/MoneyMentor_Final_Presentation_Draft.pptx` — editable presentation draft.
- `results/news_classification_review_workbook.xlsx` — human review workbook.
- `docs/NEWS_REVIEW_GUIDE.md` — review and import instructions.
- `docs/FINAL_REMAINING_WORK.md` — precise remaining-work list.
- `results/final_verification_2026-11-05.json` — machine-readable verification status.

## Important interpretation

Research readiness is intentionally incomplete until the news sample has genuine human confirmation and future outcome windows exist. A return code of 2 from `validate_research_inputs.py`, `research_readiness_check.py`, or prospective outcome validation is an evidence-pending status, not a software test failure. Do not fabricate human labels, future prices, circuit data or official exchange records.

## Final data/research validation update (05-Nov-2026)

See `docs/FINAL_DATA_RESEARCH_VALIDATION_2026-11-05.md` and `results/final_data_research_validation_2026-11-05.json` for the consolidated result. Historical price structure passes for all 50 stocks. The 266 zero-volume/flat-OHLC observations are masked from the `vsurge` feature without changing raw files; 17,806 feature values changed. The walk-forward model refresh timed out, so prior production metrics were preserved and the new as-of bundle is provisional only. Vulnerability-score provenance remains incomplete (circuit-frequency source missing; pledge snapshot coverage incomplete), all 150 prospective outcomes are pending, and 105 news sample labels remain pending human verification (22 disagreements flagged by the independent assistant audit). Automated tests: 36 passed, 0 failed; dashboard display checks: 57/57; pipeline check: 0 issues.
