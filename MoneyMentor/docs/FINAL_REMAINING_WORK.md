# MoneyMentor — final handover and remaining actions

Generated: 05-Nov-2026. This document separates work completed within the supplied project package from tasks that require human confirmation, future observations, official exchange records, or the user's Windows environment.

## Work completed in this consolidated update

- Re-extracted the latest `MoneyMentor_Code_Completed_2026-11-05.zip` and reran the project test suite.
- Added a missing-data-safe vulnerability-score implementation. Missing component values are no longer silently converted to zero by the reusable score function. The precomputed historical score file was preserved and not rebuilt because its original circuit-frequency provenance is incomplete.
- Improved the pledge-input audit to distinguish: 43 source values matching the saved promoter-share pledge percentage; one ICICIBANK source row where promoter holding is zero and X/A is undefined; and six companies with no row in the supplied pledged-data export (ETERNAL, HDFCLIFE, INDIGO, JIOFIN, NESTLEIND, SBILIFE). Absence is not interpreted as verified zero pledge.
- Updated the dashboard to show pledge-source provenance for each stock instead of displaying an absent source record as a verified 0% pledge.
- Added an Excel review workbook for all 105 NSE announcements and an import utility. Existing reviewer categories and notes remain intact. Only explicit human decisions are imported and marked `human_verified`; a backup is created first.
- TRENT's mixed adjustment basis has been corrected in the data: all pre-01-Jan-2026 OHLC prices divided by 1.5 and volume multiplied by 1.5. The original raw vendor file is backed up; the corrected 31-Dec-2025 to 01-Jan-2026 return is approximately +0.43%. Daily NSE bhavcopy was not downloaded, so this is not described as an official daily-file match.
- Updated the price anomaly report, vulnerability validation plan, limitations, README and handover notes.
- Added a final research checklist, Excel review workflow, and editable dissertation/PPT drafts with explicit placeholders and caveats.

## Verification performed in this package

| Check | Result | Interpretation |
|---|---:|---|
| Python compileall | Passed | Syntax compilation only |
| Automated tests | 39 passed, 0 failed | Includes NSE BH parser and 105-row recommendation workbook integrity checks |
| Dashboard display checks | 57/57 passed | Three representative stocks: ADANIENT, APOLLOHOSP, ITC |
| Dashboard smoke check | Passed | Uses a headless Streamlit stand-in, not a real browser |
| Pipeline check | 0 issues | 50 forecast rows; connectedness ends 04-Nov-2026 |
| Data-quality check | 0 issues, 0 warnings | Supplied data through 04-Nov-2026 |
| Evaluation freshness | Ready | Horizon-aware target eligibility; does not prove model accuracy |

## Work that remains and why

### Human review of NSE announcements

- 105 rows are matched to source records; all 105 remain pending human confirmation.
- 22 retained categories differ from the independent assistant audit recommendation.
- The assistant audit is a review aid, not ground truth. A person must open/check the original announcement before confirming a category.
- A new assistant-prepared workbook is available at `results/news_assistant_review_recommendations.xlsx`; it provides recommendations for all 105 rows and rationale for the 22 differences versus the original `reviewer_category`. All rows remain pending human confirmation. After reviewing source PDFs, use `tools/import_news_assistant_review.py`; the importer only accepts rows explicitly marked `HUMAN_VERIFIED` and backs up the source CSV.

### Vulnerability score evidence

- The original saved `circuit_freq` still has no documented provenance. The official source has now been identified: NSE's daily PR bundle contains a `BH` file listing securities that hit price bands. `tools/reconcile_nse_sources.py --task circuit --sessions 252` downloads and parses this source; actual archive download/coverage remains pending on a machine with NSE network access. Do not guess circuit hits from returns or intraday ranges.
- The 150 prospective outcome rows (50 stocks × 20/63/126 sessions) are pending because the score date is 04-Nov-2026 and the supplied prices end on that date. The future windows cannot yet exist in this dataset.
- The saved composite score remains descriptive and is not a validated predictor. Do not rebuild it until component sources and definitions are reproducible.

### Price anomalies

- TMPV and ADANIENT are linked to corporate-action price-basis changes; raw OHLC rows remain preserved. Full-history audit found no OHLC invariant violations or raw-to-wide close mismatches. It also found 266 zero-volume observations on 17 dates; all have flat OHLC. The feature code now masks non-positive/non-finite volume in `vsurge` without changing raw files. This changes 17,806 stock-date feature values. `tools/reconcile_nse_sources.py --task volume` is now available to compare all 266 observations with official NSE bhavcopy. The actual exchange reconciliation and walk-forward refresh remain pending on the project machine; saved model metrics still predate this feature correction. Rerun `python run_all.py --steps vol,events,asof` on the project machine before using updated model results.
- TRENT is corrected and its event-day return is unmasked. Optional remaining evidence: append the official NSE daily bhavcopy if the supervisor requires primary-source reconciliation.
- `results/price_anomaly_review_template.csv` is the exchange reconciliation worksheet.

### Local operational verification

The following require the user's Windows computer and cannot be truthfully certified from a headless package run:

- A real Streamlit browser session in Chrome.
- Live Yahoo Finance and NSE downloads.
- Windows Task Scheduler registration and an unattended run.
- Failure/retry behaviour under real network interruptions.

### University submission

- The DOCX dissertation and PPT are editable first drafts, not institution-approved final submissions.
- Fill student/supervisor/department details, apply PES University formatting rules, review every statement against the project and append actual screenshots after local browser testing.
- The student must understand and defend the methods and results in the viva.

## Commands for the user's Windows machine

```powershell
python -m pip install -r requirements.txt
python tests/run_tests.py
python tests/dashboard_display_check.py
python tests/dashboard_smoke_check.py
python tools/check_pipeline.py
python tools/data_quality_check.py
python tools/audit_vulnerability_inputs.py
python tools/build_vulnerability_outcomes.py
python tools/validate_vulnerability_outcomes.py
python tools/validate_research_inputs.py
python tools/research_readiness_check.py
python start.py --no-scheduler
```

A return code of `2` from future-outcome validation or research-input validation is expected until genuine human news labels and/or fully elapsed future outcome windows are supplied. It is an evidence-pending status, not a code failure.

## Research scope statements to retain

- Fixed universe: current Nifty 50 constituents analysed retrospectively. Historical membership reconstruction is excluded, and survivorship bias is disclosed as a limitation.
- News: announcement counts/categories/novelty are evaluated; sentiment is not implemented. Model C did not demonstrate predictive improvement and is gated off in live forecasts.
- Shock connectedness: variance-decomposition connectedness is statistical association, not proof of causal transmission.
- Vulnerability score: descriptive only until its component provenance and future predictive validity are established.
- This system is for academic risk analysis, not investment advice or automated trading.


## 05-Nov-2026 follow-through addendum

The four research-validation requests have been advanced as far as the current environment permits. See `docs/REMAINING_RESEARCH_VALIDATION_STATUS_2026-11-05.md`.

- Official NSE archive source patterns and parsers are implemented in `tools/reconcile_nse_sources.py`; the live archive fetch could not run in this network-isolated environment. Volume reconciliation covers the 17 affected dates; circuit frequency uses NSE's daily PR `BH` price-band-hit report over 252 trading sessions.
- `tools/rebuild_vulnerability_score_from_official_sources.py` rebuilds a separate score only after 100% circuit-report coverage and explicit confirmation of the F&O source coverage. It keeps missing pledge ratios missing and does not overwrite the dashboard score unless `--apply` is supplied.
- `results/news_assistant_review_recommendations.xlsx` and matching CSV files contain 105 assistant-prepared recommendations. Exactly 22 differ from the original reviewer category; all 105 remain pending human confirmation.
- The future outcome builder was rerun: 0/150 outcomes are complete and 150 remain pending as the score date is 04-Nov-2026 and no future price sessions exist in the supplied panel.
- Compileall passed; automated tests now 39/39 passed; pipeline check has 0 issues; data-quality check reports 50 stocks and 0 issues.

## Superseding update — 05-Nov-2026
Completed since the earlier snapshot:
- Corrected `vsurge` to treat non-positive/non-finite volume as missing (raw OHLCV unchanged).
- Refreshed no-news and news-covered walk-forward volatility models for 20/63/126 sessions.
- Refreshed no-news and news-covered extreme-event models for 20/63/126 sessions.
- Rebuilt combined metric files and regenerated as-of forecasts with updated intervals.
- Added an assistant adjudication workbook for all 105 news rows and reviewed all 22 prior disagreements. This is not human verification; 105 rows remain pending and 10 require direct attachment inspection.
- Re-ran software checks: 39/39 tests, 57/57 dashboard display checks, pipeline check 0 issues, data-quality check 50 stocks / 0 structural issues.

Still outstanding:
1. Download official NSE bhavcopy for the 17 affected dates and reconcile 266 zero-volume observations.
2. Download the 252-session daily NSE PR BH price-band-hit archive and rebuild the vulnerability score only after 100% coverage.
3. Human-review and approve the 105 news labels (especially 10 source-PDF follow-ups).
4. Collect future prices and validate 20/63/126-session vulnerability outcomes after those windows elapse.
5. Perform real Windows Streamlit browser and Task Scheduler testing.
