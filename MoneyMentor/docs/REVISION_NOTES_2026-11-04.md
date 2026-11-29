> Historical revision snapshot. TRENT masking/status in this note was superseded by `docs/REVISION_NOTES_2026-11-05_TRENT_CORRECTION.md`; the current data and code use the corrected post-bonus basis.

# MoneyMentor reliability and validation update — 4 November 2026

This update is based on the supplied MoneyMentor reliability-update archive.

## Implemented in this update

1. Yahoo download retry/error handling now covers transient API/parser exceptions and records attempt counts. Download data is validated before any existing history can be replaced.
2. The daily job blocks dependent forecasts, model retraining and connectedness when price refresh fails or data-quality validation is not clean. The final pipeline check still runs.
3. Targeted `--only` recovery runs automatically include a data-quality preflight for dependent stages and always include the final pipeline check.
4. Only a successful full daily run marks a scheduled date complete. Failed jobs remain due and the scheduler retries up to three times per scheduled date, five minutes apart.
5. Data-quality checks now inspect recent common market sessions, large price moves, suspicious volume and raw/processed date alignment.
6. News-review scoring now provides accuracy, macro precision/recall/F1, per-class metrics and a confusion matrix. The sample includes population-share weights to distinguish sample metrics from population-weighted estimates.
7. Research-input validation checks future-outcome date ordering and duplicates. Historical membership reconstruction is not a prerequisite for this fixed-universe study.
8. Evaluation freshness is horizon-aware; it no longer labels a 126-day evaluation stale merely because its target-end date is naturally several months before the latest price date.

## Verification on the supplied archive

- Historical note: the 04-Nov-2026 build had 30 tests. The consolidated 05-Nov-2026 build adds further tests; see `docs/FINAL_REMAINING_WORK.md` and `results/final_verification_2026-11-05.json`.
- `python tools/data_quality_check.py`: status `ok`, 50 stocks, zero issues and warnings.
- `python tools/check_pipeline.py`: zero issues; 50 forecast rows; outputs aligned to 4 November 2026.
- `python tools/model_validation_report.py`: evaluation freshness passes the horizon-aware check.
- `python tools/validate_research_inputs.py`: incomplete as expected because news labels still need human confirmation and future outcomes have not been supplied; historical membership reconstruction is not required.

## Inputs and checks still outstanding

- News review: all 105 existing `reviewer_category` values are preserved. The literal `AI-assisted provisional:` prefix was removed from `reviewer_note`; a separate `reviewer_status` column marks all 105 rows `pending_confirmation`. Check each announcement and change its status to `human_verified` only after manual confirmation.
- Vulnerability validation: no verified future-outcome panel. The current score remains a descriptive, single-snapshot/full-sample indicator.
- Delayed announcements: primary-source public timestamps remain to be independently verified.
- NESTLEIND pre-August-2023 announcement coverage: cause remains unknown.
- Real Yahoo/NSE requests, real Streamlit browser use, Windows Task Scheduler registration and long unattended execution must be tested on the user's Windows machine.

No missing research records or validation results have been invented.

## Additional audit work completed in the current package

9. The 105-row news sample was joined to the original NSE JSON records (105/105 matches). A separate audit CSV preserves all original reviewer fields and adds source text/attachment URLs plus independent suggested categories. 22 category differences were flagged for human confirmation; no row was marked human_verified and no accuracy metrics were fabricated.
10. The news scoring command only scores rows explicitly marked `reviewer_status=human_verified`; existing labels that remain pending are not counted.
11. A prospective 150-row vulnerability-outcome template was created for 50 stocks and 20/63/126-session windows after 2026-11-04, along with a validation script. No future outcomes have been fabricated.
12. A sensitivity analysis of the precomputed vulnerability score was added. Alternative component weights retain Spearman rank correlations of 0.996-1.000 and 9-10/10 top-ten overlap; this is descriptive rank stability, not predictive validation.
13. TMPV and ADANIENT have documented demerger price-basis changes. An independent adjusted historical series supports a vendor adjustment-basis discontinuity for TRENT; official bhavcopy reconciliation remains pending. Existing masks are retained and raw OHLC values are unchanged.

## New artifacts

- `results/news_classification_audit.csv` and `results/news_classification_audit_summary.json`
- `results/vulnerability_score_sensitivity.json`
- `results/vulnerability_outcomes_template.csv` (150 prospective rows)
- `results/price_anomaly_audit.csv`
- `docs/NEWS_SAMPLE_AUDIT.md`, `docs/VULNERABILITY_VALIDATION_PLAN.md`, `docs/PRICE_ANOMALY_AUDIT.md`
