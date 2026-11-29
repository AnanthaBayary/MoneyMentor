# MoneyMentor – research-validation follow-through (5 November 2026)

## Executive status

This update advances the four requested research-validation items without inventing evidence.

| Workstream | Status | What is now available |
|---|---|---|
| NSE zero-volume reconciliation | **Prepared; official archive download still required** | A reproducible downloader/reconciler for all 266 vendor zero-volume rows across 17 dates; row-level output will distinguish vendor placeholders from genuine exchange zero/no-trade cases. |
| Circuit-frequency reconstruction | **Source identified; archive download still required** | NSE's daily PR bundle includes a `BH` file explicitly listing securities that hit their price bands. A 252-session fetcher and frequency builder are implemented. |
| News review (105) | **Assistant review prepared; human confirmation pending** | New workbook with recommendations and rationale for all 105 records; 22 differences versus the original `reviewer_category` are highlighted through the assistant recommendation column. Every row remains `PENDING_HUMAN_REVIEW`. |
| Prospective vulnerability outcomes | **Not yet observable** | Outcome template rebuilt and validated. 0/150 completed; all 20/63/126-session windows remain pending because the price panel ends on the score date, 4-Nov-2026. |

## 1. NSE volume verification

The existing audit identifies **266 zero-volume vendor observations across 17 dates**. All are flat-OHLC records in the adjusted vendor price file. This pattern is suspicious but does not itself prove the exchange traded volume was positive.

Affected dates: 2015-08-12, 2015-09-15, 2015-10-16, 2015-11-30, 2018-11-07, 2021-11-04, 2022-09-12, 2022-10-24, 2024-01-15, 2025-03-18, 2025-04-11, 2025-04-15, 2025-09-08, 2026-01-15, 2026-05-01, 2026-05-28 and 2026-06-26.

`tools/reconcile_nse_sources.py --task volume` now downloads the official daily NSE cash-market bhavcopy for each affected date and compares the `EQ` series' traded quantity and trade count with each vendor zero-volume record. It writes:

- `results/nse_zero_volume_reconciliation.csv`
- cached source archives under `data/raw/nse_official_bhavcopy_zero_volume/`

Status meanings:

- `vendor_zero_volume_placeholder_confirmed`: NSE traded quantity is positive; vendor zero is confirmed as a bad placeholder.
- `official_zero_volume_or_no_trades_confirmed`: NSE volume is zero and trade count is zero/absent.
- `official_volume_zero_but_trade_count_positive_review`: conflicting official fields; manual check required.
- `symbol_not_found_in_official_bhavcopy`: symbol/series mapping needs review.
- `download_or_parse_failed`: unresolved; never treated as zero.

The script handles legacy bhavcopy before 8-Jul-2024 and UDiFF bhavcopy from 8-Jul-2024 onward. NSE's All Reports page identifies the legacy reports as discontinued from 8-Jul-2024 and points to the UDiFF common bhavcopy. The official archive files could not be downloaded from this execution environment because outbound network access is unavailable; run the script on the user's Windows machine with internet access to finish the actual row-by-row reconciliation.

## 2. Circuit-frequency reconstruction

The original saved `circuit_freq` has no documented provenance and must not be reused as if verified. The official source has now been identified: NSE's daily **Bhavcopy (PR) ZIP** contains a `BH` file. NSE's EOD technical specification says this file lists securities that hit their price bands during the day and defines fields as Symbol, Series, Security, High/Low and Index Flag.

`tools/reconcile_nse_sources.py --task circuit --sessions 252` now:

1. Uses the latest 252 actual trading dates in `prices_wide.csv`.
2. Downloads each daily NSE PR archive with caching and retries.
3. Extracts the `BH` report, preserving the official high/low hit side.
4. Writes daily observations, per-session source coverage and a 50-stock count.

Outputs:

- `results/nse_price_band_hits_daily.csv`
- `results/nse_price_band_archive_coverage.csv`
- `results/circuit_frequency_last_252_sessions.csv`
- cached archives under `data/raw/nse_pr_bhavcopy/`

The count is the number of sessions a security appears in NSE's daily price-band-hit report. It is not a count of every intraday touch. No composite score is rebuilt until all 252 reports parse successfully.

After a successful complete download, run:

```powershell
python tools/rebuild_vulnerability_score_from_official_sources.py --confirm-ban-list-complete
```

This writes a separate, reproducible score file and metadata. It uses the same 252-session window for F&O ban days and circuit-hit days; only pledge ratios that match the promoter-share denominator in the 19-Sep-2026 snapshot are used. Missing/undefined pledge ratios remain missing. To replace the dashboard score only after reviewing the output, add `--apply`; a backup is created first.

## 3. NSE announcement review

A new assistant-prepared workbook is available at `results/news_assistant_review_recommendations.xlsx`.

- 105/105 records have a suggested category and rationale.
- 22/105 differ from the original `reviewer_category` field.
- Rows with generic Regulation 30 descriptions are flagged `source_check_required` where the underlying event is not visible in the description.
- Two linked source PDFs were opened during preparation: the JSW/POSCO MOU and SBI Life trading-window closure. Their source text supports a proposed strategic JV classification for the former and routine insider-trading-window compliance for the latter.
- **All 105 remain `PENDING_HUMAN_REVIEW`.** No human label has been fabricated and no precision, recall, F1 or manual-review accuracy is claimed.

A reviewer should read the linked NSE source attachment, fill `human_final_category` and `human_review_note`, and change `human_review_status` only after completing that review. Then use the new guarded importer and scoring utilities:

```powershell
python tools/import_news_assistant_review.py
python tools/news_sample_review.py --score
python tools/validate_research_inputs.py
python tools/research_readiness_check.py
```

## 4. Prospective vulnerability outcomes

The outcome builder and validator were rerun on 5-Nov-2026:

- Score date: 4-Nov-2026.
- Universe: 50 stocks.
- Horizons: 20, 63 and 126 trading sessions.
- Completed rows: **0/150**.
- Pending rows: **150/150**.
- Status: `waiting_for_future_data`.

The existing builder calculates only complete future windows and never fills them with estimates. The validator withholds predictive metrics until every ticker/horizon row is date-consistent and sourced. Re-run after each daily price refresh:

```powershell
python tools/build_vulnerability_outcomes.py
python tools/validate_vulnerability_outcomes.py
```

The 20-session horizon can be evaluated only after 20 valid future price observations exist for each stock; likewise for 63 and 126 sessions. These are trading sessions, not calendar days. This one-score-date prospective evaluation is exploratory association, not a multi-date out-of-sample backtest or causal proof.

## Execution limitations

The current execution environment has no outbound network access. Therefore the official NSE archive files were not fetched here, and the volume/circuit scripts were validated with synthetic parser fixtures, not live NSE downloads. The news recommendations are assistant-prepared and require human confirmation. Future outcome rows cannot exist until the future trading sessions occur. These are explicit unresolved dependencies, not completed validations.

## Official source references

- NSE All Reports: https://www.nseindia.com/all-reports
- NSE Historical Reports: https://www.nseindia.com/static/resources/historical-reports-capital-market-daily-monthly-archives
- NSE Daily Price Bands: https://www.nseindia.com/static/regulations/daily-price-bands-reports
- NSE EOD technical specification (BH report definition): https://archives.nseindia.com/content/press/EOD_CM_n_FAO.pdf
- NSE circular on PR press-file nomenclature: https://nsearchives.nseindia.com/content/circulars/CMTR70563.pdf
