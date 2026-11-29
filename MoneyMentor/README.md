# Multi-Horizon Stock Risk Prediction and News-Driven Shock Transmission - Nifty 50

MCA major project. Research/risk-analysis system: it forecasts volatility and extreme-move probability at 20/63/126-trading-day
horizons, compares market-only / market+company-risk / +news models, measures volatility shock transmission, raises early-warning flags
and shows everything in a Streamlit dashboard. It is **not** a trading tool and gives no buy/sell advice.

## Quick start (Windows PowerShell) - fully automatic
```powershell
pip install -r requirements.txt
python start.py                       # starts the dashboard AND the automatic daily updater (or double-click start.bat)
```
Open http://localhost:8501. On the first start the scheduler catches up straight away: it downloads the missing price days, F&O ban-list days and
NSE announcements, re-computes connectedness and refreshes forecasts and early warnings. After that it repeats every weekday after 18:30 IST and re-trains the
experiments every 30 days. Details, failure behaviour and what is tested: `docs/AUTOMATION.md`.

Manual alternatives: `python run_all.py --steps asof` (refresh forecasts only), `python src/automation/daily_job.py --force` (one full daily job),
`.\register_windows_task.ps1` (Windows Task Scheduler instead of the scheduler process).
Use `.\verify_windows_task.ps1` for a read-only scheduler and pipeline-status check.

## Project layout
| Path | Purpose |
|---|---|
| `start.py` / `start.bat` | one-command launcher (scheduler + dashboard) |
| `src/automation/` | daily job, scheduler, status files |
| `config/automation.json` | run time, retrain interval, news on/off |
| `src/data_pipeline/update_prices.py`, `update_ban_list.py` | safe incremental data updaters used by the daily job |
| `app/dashboard.py` | Streamlit dashboard (reads `results/`) |
| `src/dashboard/data_access.py` | loaders, staleness checks, charts (headless self-test: `python src/dashboard/data_access.py`) |
| `src/prediction/vol_baselines.py` | volatility forecasting: baselines, Model A, B (and C with `--news`) |
| `src/prediction/extreme_event_models.py` | extreme-event probabilities: base rate, Model A, B (and C) |
| `src/prediction/company_features.py` | shared price/volume company-risk features |
| `src/analysis/rolling_connectedness.py` | rolling Diebold-Yilmaz connectedness (sector and stock) |
| `src/pipeline/run_asof.py` | current forecasts, intervals, early-warning flags, explanations |
| `src/news/` | NSE announcement fetcher and leakage-safe news features |
| `src/data_pipeline/fetch_fo_ban_list.py` | F&O ban-list fetcher used by `update_ban_list.py` |
| `src/analysis/vulnerability_score.py` | formula of the descriptive composite vulnerability score (the shown values are the precomputed `data/processed/vulnerability_scores.csv`) |
| `tools/` | `check_pipeline.py`, `data_quality_check.py`, `model_c_summary.py`, `news_report.py`, `news_range_audit.py`, `news_sample_review.py` |
| `tests/` | `run_tests.py`, `dashboard_display_check.py`, `streamlit_stub_run.py` |
| `data/` | `raw/` (per-stock prices, F&O ban list, pledge snapshot, NSE announcements `raw/news/`), `processed/` (combined prices, news features, vulnerability scores), `reference/` (constituents) |
| `docs/` | RESULTS_AND_AUDIT.md, METHODOLOGY.md, LIMITATIONS.md, AUTOMATION.md |
| `results/` | generated outputs (CSV/JSON) |

## Run order (what `run_all.py` does)
1. `python src/prediction/vol_baselines.py` - volatility experiment
2. `python src/prediction/extreme_event_models.py <horizon>` for short_20d, medium_63d, long_126d
3. `python src/analysis/rolling_connectedness.py`
4. `python src/pipeline/run_asof.py` - forecasts for the dashboard
5. `streamlit run app/dashboard.py`

## News module (Model C): evaluated - no improvement
The NSE announcements pipeline has been run for all 50 stocks and Model C has been evaluated (results under "Headline results" and in `docs/RESULTS_AND_AUDIT.md`, section 6).
The daily job keeps the announcements up to date and re-evaluates Model C when the experiments are re-run. To refresh or re-run by hand (needs internet):
```powershell
python src\news\fetch_nse_announcements.py --incremental --start 2019-01-01   # resumes where it stopped
python src\news\news_features.py                                              # rebuilds data\processed\news_daily_features.csv
python run_all.py --steps vol,events --news data\processed\news_daily_features.csv --test-start 2022
python tools\model_c_summary.py                                                # does news help?
```
The fetcher uses the endpoint NSE's website itself calls (unofficial); check NSE's terms of use. Failed chunks are logged and a re-run retries them.

## Data currency (what was run on which data)
| Component | Data end |
|---|---|
| Prices, current forecasts, early warnings, rolling connectedness | 2026-11-04 |
| Main walk-forward volatility and event experiments (`docs/RESULTS_AND_AUDIT.md` sections 3-4) | refreshed with prices through 2026-11-04; forecast origins end 2026-10-05 (20d), 2026-07-30 (63d), 2026-05-07 (126d) |
| News/Model C evaluation (section 6) | news features through 2026-11-04; test years 2022-2026; news-covered samples are compared on matched rows |
| F&O ban list / promoter pledge | ban list to 2026-11-04; pledge is one snapshot dated 19-Sep-2026 |

## Headline results (details and tables in docs/RESULTS_AND_AUDIT.md)
- **Volatility:** a simple log-HAR regression (Model A) beats the persistence baseline at 20 days in every test year; the 63-day gain over 2020-26 comes mainly from 2020 and the 126-day difference is not significant. Random forests do not beat the linear model. Company-risk features (Model B) do not improve volatility accuracy.
- **Extreme events:** company-risk features give a supported AUC gain at 20 days only in the refreshed main experiment; no supported gain at 63/126 days and no Brier improvement.
- **News (Model C):** 61,677 NSE announcements, all 50 stocks, 2019-2026. **News features did not demonstrate predictive improvement**: never better than Model B, significantly worse in five of six tasks, indistinguishable in one. Only announcement counts, categories and novelty were tested; **no sentiment** was computed. The live forecasts therefore use only Models A and B (`news_model_gate` in `results/asof_metadata.json` is closed for all six tasks).
- **Shock transmission:** total volatility connectedness is higher in stressed than calm periods (sector level about 63% -> 71%); predicted risk is weakly positively associated with prior net transmission (statistical association, not causation).
- The **composite vulnerability score** shown in the dashboard is a descriptive indicator, not a validated prediction. The September 2026 pledge export contains 44 constituent rows: 43 saved promoter-share pledge percentages match the source, ICICIBANK has zero promoter holding (so X/A is undefined), and six constituents have no row in this export (not treated as verified 0% pledge). The original circuit-frequency source is absent, so saved scores are preserved and not rebuilt. A weight-sensitivity check is included, but future-outcome validation remains pending.
- **Price anomaly handling:** TMPV and ADANIENT remain masked for documented demerger price-basis changes; ADANIENT's anomalous 2015-06-03 intraday range is excluded from Model B. TRENT's mixed adjustment basis was normalized: pre-01-Jan-2026 OHLC prices are divided by 1.5 and volume is multiplied by 1.5; its 01-Jan-2026 return is no longer masked. The original TRENT vendor file is backed up. The daily NSE bhavcopy was not downloaded in this build. See `docs/PRICE_ANOMALY_AUDIT.md`.

## Verify the project
```powershell
python tests\run_tests.py            # prints PASS/FAIL per test and what the suite cannot verify
python tools\check_pipeline.py       # 50-stock coverage, date alignment, news-gate consistency -> results\pipeline_check.json
python tools\data_quality_check.py   # raw/processed price integrity and stale-series report
python tools\research_readiness_check.py  # human-confirmed news review, future outcomes, horizon-aware evaluation freshness
python tools\model_validation_report.py   # baseline, calibration, evaluation freshness, and vulnerability validation report
python tools\calibration_sensitivity_report.py  # saved baseline deltas and event calibration summary
python tools\validate_research_inputs.py  # validates confirmed news labels and vulnerability outcomes
python tools\model_c_summary.py      # does news help? (reads the Model C evaluation)
python tools\news_range_audit.py     # the 7 late-disseminated announcements (original NSE fields)
python tests\dashboard_display_check.py  # does the dashboard DISPLAY what the pipeline generated? (dates, labels, models, news info)
python tests\dashboard_smoke_check.py    # bounded generated-file and headless dashboard execution check
python tools\news_sample_review.py   # regenerates the 105-row review sheet (then mark verified rows and run --score)
```
The dashboard's "Data & methods" tab shows a consistency table (are the displayed forecasts, connectedness windows and news gate the latest valid outputs?), the evaluation data end dates, event-target quality warnings, and a fixed-universe methodology note. The daily job blocks forecast/retraining/connectedness outputs when price refresh or data-quality preflight fails; only a fully successful run is recorded as the scheduler's last completed date.

If a daily job reports a failed step, existing valid results are retained. Review `results/pipeline_status.json`,
`results/data_quality_report.json`, and the matching file in `logs/`. Retry only the affected stages with
`python src\automation\daily_job.py --only prices,data_quality,check` or run the full job again with
`python src\automation\daily_job.py --force`. Do not treat forecasts as current until the data-quality and
pipeline checks are successful.

Research claims have an additional readiness check. Historical membership reconstruction is not required because this study uses a fixed universe of current Nifty 50 constituents. The check reports unconfirmed news labels and missing vulnerability outcomes instead of creating synthetic evidence. Existing reviewer_category values in the 105-row sample are preserved; only rows explicitly marked `reviewer_status=human_verified` count as manually reviewed. Use `results/news_assistant_review_recommendations.xlsx` and `tools/import_news_assistant_review.py` to record explicit human decisions; assistant suggestions are never imported automatically. See `docs/NEWS_REVIEW_GUIDE.md` and `results/research_input_validation.json` before reporting manual news-classification metrics or vulnerability-prediction results.

## Latest reliability and validation update (5 Nov 2026)
Phase 1 has been rerun: the current price/forecast/connectedness outputs end 2026-11-04; the horizon-aware evaluation-freshness check is ready; the data-quality report covers 50 stocks with no issues; and the pipeline check reports zero issues. The ADANIENT suspect 2015-06-03 High/Low observation is excluded from `rng21` while raw OHLC is preserved. The 105-row news sample remains pending human confirmation. `tools/build_news_audit.py` creates a separate source-backed assistant audit with 105/105 NSE raw records matched and 22 category disagreements flagged; it does not overwrite reviewer fields or mark any row human verified. See `docs/NEWS_SAMPLE_AUDIT.md`, `docs/PRICE_ANOMALY_AUDIT.md` and `docs/VULNERABILITY_VALIDATION_PLAN.md`.

## Honest limitations
See `docs/LIMITATIONS.md` and `docs/FINAL_REMAINING_WORK.md`. Most important: news was tested only through announcement counts/categories/novelty (no sentiment); seven announcements have ambiguous public-time records and the 105-row sample still needs human confirmation; pledge data is a single snapshot and the F&O ban list is sparse; six constituents are absent from the supplied pledged-data export and are not treated as verified zero pledge; the original circuit-frequency source is absent; the fixed current-constituent universe creates survivorship bias; TMPV and ADANIENT coincide with documented demerger price-basis changes while TRENT's mixed adjustment basis has been normalized and its original source file backed up; daily NSE bhavcopy was not downloaded; the dashboard has not yet been confirmed in a real browser.

## Remaining validation code

The following reproducibility tools are included in `tools/`:

```powershell
python tools/audit_vulnerability_inputs.py
python tools/prepare_price_anomaly_review.py
python tools/build_vulnerability_outcomes.py
python tools/validate_vulnerability_outcomes.py
```

See [`docs/CODE_COMPLETION_GUIDE.md`](docs/CODE_COMPLETION_GUIDE.md) for the
meaning of each report and for evidence that still requires human review or
future market data. These tools do not fabricate future outcomes, manually
verified news labels or official exchange prices.


## Submission drafts

Editable first drafts are included under `submission/`:
- `MoneyMentor_Dissertation_Draft.docx`
- `MoneyMentor_Final_Presentation_Draft.pptx`

Replace all bracketed student/guide details, apply the current PES University formatting template, add actual browser screenshots, and verify the final research claims before submission. To regenerate these files, install `requirements_submission.txt` and run `python tools/build_submission_documents.py`.

### 05-Nov-2026 validation note

See `docs/FINAL_DATA_RESEARCH_VALIDATION_2026-11-05.md` for the consolidated research/data validation status. The price panel passes structural checks for all 50 supplied constituents, with two documented corporate-action return outliers remaining masked. All 266 zero-volume observations across 17 dates have flat OHLC; the `vsurge` feature now masks non-positive/non-finite volume while raw files remain unchanged. This changes 17,806 stock-date feature values, but the walk-forward model refresh timed out, so the saved evaluation metrics and production dashboard forecasts were preserved and must be refreshed on the project machine before reporting new model performance. The vulnerability score remains descriptive because circuit-frequency provenance is missing and prospective future outcome windows have not elapsed. The 105-row NSE news sample is matched to source records, but still has 0 human-verified labels.


### Research-validation follow-through (05-Nov-2026)

See [`docs/REMAINING_RESEARCH_VALIDATION_STATUS_2026-11-05.md`](docs/REMAINING_RESEARCH_VALIDATION_STATUS_2026-11-05.md). NSE official-source reconciliation scripts are included at `tools/reconcile_nse_sources.py`; they require network access on the project machine and write explicit unresolved statuses for missing archives. The 105-row assistant news review workbook is `results/news_assistant_review_recommendations.xlsx`; it is not human-verified; import only explicit reviewer decisions with `python tools/import_news_assistant_review.py`. The prospective vulnerability outcome panel remains 0/150 complete because its 20/63/126-session windows begin after 04-Nov-2026.

## Final validation update — 05-Nov-2026
The zero-volume `vsurge` correction has now been followed by refreshed 20/63/126-session walk-forward volatility and extreme-event evaluations and a regenerated as-of forecast bundle. The current detailed source of truth is `results/FINAL_MODEL_EVALUATION_AFTER_VSURGE_2026-11-05.md`. The live Model C gate is closed for all six tasks.

Official NSE bhavcopy and daily PR price-band-hit downloads remain outstanding because the current build environment cannot reach the NSE archive host. Do not rebuild the composite vulnerability score until the 252-session circuit-report coverage is 100% and pledge missingness is documented. The 105 announcement descriptions have assistant adjudication recommendations, but all 105 remain pending human source review; 10 need direct attachment inspection. Future vulnerability outcome windows remain pending.
