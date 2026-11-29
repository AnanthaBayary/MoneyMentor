# Results and data audit (generated from the files in results/ - re-run the pipeline to refresh)

All numbers come from `src/prediction/*.py`, `src/analysis/rolling_connectedness.py` and `src/pipeline/run_asof.py` on the project's own data (Nifty 50).
Expanding-window walk-forward, training targets purged so no training target window overlaps the test period; uncertainty by circular block bootstrap over test dates
(blocks respect overlapping forecast windows). Nothing was tuned on the test years.

## 0. Data currency (latest Phase 1 run)
| Component | Data end | Note |
|---|---|---|
| Price data, current forecasts and early warnings | **2026-11-04** | 50 stocks; no stale price series in the saved data-quality report |
| Rolling connectedness (section 5) | **2026-11-04** | Sector and stock rolling windows end on the latest price date |
| Main walk-forward experiments (sections 3-4) | Prices through **2026-11-04** | Forecast origins: 2020-01-07 to 2026-10-05 (20d), 2026-07-30 (63d), and 2026-05-07 (126d); 16,311 / 15,861 / 15,261 volatility rows. Horizon-aware freshness check is ready (0-3 eligible sessions behind the latest target cutoff). |
| News / Model C evaluation (section 6) | News features through **2026-11-04** | Test years 2022-2026; same news-covered sample for A/B/C comparisons |
| F&O ban list; promoter pledge | Ban list through **2026-11-04**; pledge = single snapshot of **19-Sep-2026** | Pledge is not a time series |

The latest package contains the Phase 1 refreshed experiments and forecasts. `results/asof_metadata.json`, `results/model_validation_report.json`, `results/pipeline_check.json` and `results/data_quality_report.json` are the machine-readable run records. The walk-forward evaluation ends earlier for longer horizons because each forecast origin requires the full 20/63/126-session target window to have elapsed; this is expected and not evidence of stale data.

## 1. Data audit - issues found
1. **Promoter pledge is a single snapshot** (CF-SAST file, 19-Sep-2026). Using it as a predictor for earlier dates would leak the future, so it is NOT used in historical models. It is shown on the dashboard as a descriptive indicator.
2. **F&O ban list is sparse and almost never touches the universe.** Rows exist only for 2019, 2020, 2025 and 2026 (nothing for 2021-2024) and only 2 of 50 Nifty stocks (ADANIENT, TATASTEEL) ever appear. Not used as a historical predictor.
3. **Three historical price-basis issues were investigated; TRENT is now normalized.** TMPV 2025-10-14 (-40.2%) and ADANIENT 2015-06-03 (-38.7%) coincide with documented demerger price-basis changes and remain masked from ordinary return-based labels. TRENT had a mixed vendor adjustment basis: the supplied adjusted close changed from ₹4,272.69 on 31-Dec-2025 to ₹2,860.71 on 01-Jan-2026 (-33.05%), while the independent adjusted history reports ₹2,852.68 to ₹2,864.95 (+0.43%). The official TRENT 1:2 bonus adjustment factor is 1.5 (ex-date 04-Jun-2026). All pre-01-Jan-2026 TRENT OHLC prices are now divided by 1.5 and volume multiplied by 1.5; the corrected return is approximately +0.43%, and TRENT is no longer masked. The original vendor file is backed up. The daily NSE bhavcopy was not downloaded in this build, so the correction is not described as a daily-file primary-source match. ADANIENT's 2015-06-03 Open/High (~₹294) conflicts with Low/Close (~₹55-56), so its High/Low is excluded from Model B `rng21`; the raw row is preserved. See `docs/PRICE_ANOMALY_AUDIT.md`, `results/price_anomaly_audit.csv` and `results/trent_price_adjustment_audit.csv`.
4. `data/raw/all_prices_combined.csv` is malformed (97 columns, ~95% empty): do not use it.
5. `data/raw/` also holds tickers that are not Nifty 50 members (e.g. YESBANK, MUTHOOTFIN). The new code restricts to `data/reference/nifty50_constituents.csv`.
6. Staggered listings: JIOFIN, ETERNAL, MAXHEALTH, HDFCLIFE and SBILIFE have shorter histories. Coverage is handled by requiring minimum observations per window.
7. 3 weekend dates exist in prices_wide.csv (special sessions); weekends are dropped. 12 isolated missing price-days exist; returns across them are measured from the last observed price.
8. The study uses a fixed universe of today's Nifty 50 constituents for retrospective analysis; historical membership is not reconstructed.
9. F&O ban dates are dd-mm-yyyy (parse with `format='%d-%m-%Y'`).

## 2. Issues found in the original starter code (these scripts were removed from this distribution)
- `garch_volatility.py` fits on the full sample, so its conditional volatilities are in-sample (descriptive only, not valid for forecast evaluation).
- `ml/run_ml_comparison.py` predicts a stock's within-sector spillover rank, not future volatility or extreme events.
- `vulnerability_score.py` / the analysis that produced `vulnerability_scores.csv` uses full-sample statistics and the pledge snapshot: a descriptive cross-section, not a leakage-free historical signal. Only the formula file and the precomputed values are kept.

## 3. Volatility forecasting (latest refreshed run; QLIKE lower is better)
Models: persistence (trailing vol over the same window), expanding historical mean, EWMA(0.94), Model A (market-only log-HAR OLS / random forest), Model B (A + drawdown, volume surge, intraday range, beta, idiosyncratic share). The walk-forward prediction counts are 16,311 / 15,861 / 15,261 rows for 20/63/126 days.

| model | short_20d | medium_63d | long_126d |
|---|---:|---:|---:|
| persist | 0.412 | 0.344 | 0.197 |
| hist_f | 0.388 | 0.282 | 0.192 |
| ewma_f | 0.341 | 0.348 | 0.280 |
| A_HAR_ols | 0.287 | 0.235 | 0.160 |
| A_RF | 0.306 | 0.248 | 0.171 |
| B_HAR_ols | 0.304 | 0.260 | 0.175 |
| B_RF | 0.307 | 0.251 | 0.170 |

RMSE (annualised volatility %):

| model | short_20d | medium_63d | long_126d |
|---|---:|---:|---:|
| persist | 14.16 | 13.21 | 10.66 |
| hist_f | 14.40 | 12.16 | 9.94 |
| ewma_f | 13.30 | 13.10 | 12.18 |
| A_HAR_ols | 12.00 | 10.66 | 8.74 |
| A_RF | 12.39 | 10.92 | 9.05 |
| B_HAR_ols | 12.33 | 11.21 | 9.25 |
| B_RF | 12.31 | 10.86 | 9.04 |

Paired QLIKE differences (negative = first model better; improvement is supported only if the 95% CI excludes zero):

| comparison | short_20d | medium_63d | long_126d |
|---|---|---|---|
| A_HAR_ols - persist | -0.125 (-0.159, -0.095) | -0.111 (-0.249, -0.017) | -0.036 (-0.072, +0.001) |
| B_HAR_ols - A_HAR_ols | +0.018 (-0.008, +0.067) | +0.026 (-0.010, +0.091) | +0.016 (-0.008, +0.056) |
| B_RF - A_RF | +0.001 (-0.011, +0.021) | +0.003 (-0.009, +0.022) | -0.001 (-0.009, +0.007) |
| ewma_f - persist | -0.071 (-0.090, -0.055) | +0.004 (-0.041, +0.034) | +0.084 (+0.017, +0.184) |

**Reading.** Model A log-HAR improves on persistence at 20 and 63 days in the pooled evaluation; the 63-day result is sensitive to the 2020 regime and should be presented with that caveat. At 126 days, the QLIKE confidence interval includes zero. Model B does not improve QLIKE over Model A at any horizon; random forests do not outperform the linear models. Do not claim company-risk features improve volatility forecasting.

## 4. Extreme-event probability (latest refreshed run; AUC higher is better)
Event = at least one daily move beyond 3x the stock's own trailing-252-session standard deviation within the next h trading sessions.

| model | short_20d | medium_63d | long_126d |
|---|---:|---:|---:|
| base_rate | 0.474 | 0.433 | 0.375 |
| A_RF | 0.586 | 0.589 | 0.616 |
| A_logit | 0.624 | 0.647 | 0.681 |
| B_RF | 0.591 | 0.579 | 0.598 |
| B_logit | 0.650 | 0.651 | 0.685 |

Event rates are 0.211 / 0.485 / 0.702 for 20/63/126 days. Brier score is lower when better.

| horizon | B-A AUC difference (95% CI) | B-A Brier difference (95% CI) |
|---|---|---|
| short_20d | +0.026 (+0.009, +0.040) **supported** | -0.001 (-0.003, +0.002) |
| medium_63d | +0.003 (-0.049, +0.042) | -0.002 (-0.009, +0.007) |
| long_126d | +0.003 (-0.038, +0.045) | -0.001 (-0.006, +0.008) |

**Reading.** Model A logistic regression ranks events better than the naive base-rate baseline at all horizons. Model B's company-risk features provide a small, statistically supported AUC improvement at 20 days only; no supported gain appears at 63 or 126 days, and Brier/calibration does not improve at any horizon. The 126-day event rate is about 70%, so the label is common and calibration/ranking should be interpreted cautiously. Do not claim company-risk features improve event prediction at 63 days in this refreshed run.

## 5. Shock transmission (rolling Diebold-Yilmaz)
Parkinson log-volatility; generalised FEVD (horizon 10 days); 250-day windows anchored on the last price date. Sector level: OLS VAR(2), 535 windows, none unstable.
Stock level: ridge VAR(1) (exploratory: 50 series vs 250 observations), 128 windows. *Figures below were regenerated on prices ending 2026-11-04 (`results/connectedness_summary.txt` is the authoritative file and changes slightly with each price refresh).*

- Total connectedness, calm / middle / stressed (terciles of 21-day equal-weight market volatility): sector 62.9% / 64.3% / 71.3%; stock 64.2% / 67.4% / 75.1%.
  Correlation with 21-day market volatility: 0.43 (sector), 0.43 (stock).
- Latest window (ending 2026-11-04). Sector net transmitters: Oil Gas & Consumable Fuels +59.1, Financial Services +48.8, Healthcare +19.5, Metals & Mining +18.1, Automobile and Auto Components +14.0; receivers: Consumer Durables -41.4, Consumer Services -35.2, Telecommunication -32.1, Information Technology -28.5, Construction Materials -19.7.
  Stock transmitters: JIOFIN +44.6, HDFCBANK +32.8, ADANIPORTS +26.9, NTPC +23.0, MARUTI +19.7; receivers: ASIANPAINT -35.2, TRENT -23.7, HDFCLIFE -22.7, ETERNAL -20.0, NESTLEIND -19.4. (Values are net transmission in percentage points.)
- Predicted risk vs transmission: the cross-sectional Spearman correlation between predicted 20-day volatility and prior net transmission averaged 0.091
  over 335 weekly dates (95% block-bootstrap CI 0.053 to 0.131; positive on 76% of dates). The predictions used are those of the main experiment (origins to 2026-08-20).

Connectedness is a statistical measure of forecast-error variance shares, not proof of causal transmission; sector averages mix very different numbers of stocks (some sectors have one);
the stock-level ridge VAR is a regularised, exploratory estimate.

### Robustness of Model A vs persistence (QLIKE difference, A minus persistence; negative = A better)
| Horizon | All 2020-26 | Excluding 2020 | 2022 onward |
|---|---|---|---|
| 20d | -0.123 (-0.158, -0.093) | -0.124 (-0.157, -0.094) | -0.124 (-0.161, -0.093) |
| 63d | -0.112 (-0.257, -0.014) | -0.042 (-0.086, +0.001) | -0.044 (-0.098, +0.006) |
| 126d | -0.037 (-0.076, +0.002) | -0.030 (-0.066, +0.008) | -0.036 (-0.091, +0.015) |
The 20-day advantage holds in every test year (2020-2026). The 63-day advantage is mostly the 2020 crash year.

## 6. Financial news and Model C (NSE corporate announcements)

**Headline: news features did not demonstrate predictive improvement.** Model C (Model B plus news features) was never statistically better than Model B on any
of the six tasks. It was statistically worse on five of six (volatility at 63 and 126 days; extreme-event Brier score at 20, 63 and 126 days) and indistinguishable on one
(20-day volatility). The live forecasts therefore use only Models A and B.

*Source of the numbers below:* console output of `python run_all.py --steps vol,events --news data/processed/news_daily_features.csv --test-start 2022` on the project machine
(1 Nov 2026), transcribed into this document. Regenerate and check them with `python tools/model_c_summary.py`.

### Data
61,677 timestamped NSE corporate announcements (62,806 downloaded; exact duplicates removed) for all 50 stocks, 1 Jan 2019 - 1 Nov 2026. Fields used: `desc` (NSE category label),
`attchmntText`, `an_dt`, `exchdisstime`. Publication time = the later of `an_dt` and `exchdisstime` (`exchdisstime` was later for 2% of records, median lag 0.00 h).
An announcement counts from the first trading day whose 15:30 IST close is at or after publication; 67% are filed after 15:30. News features are NaN before a stock's first
announcement (unknown, not "no news"). NESTLEIND has no announcements before 2023-08-01 (cause unknown); JIOFIN (2023), ETERNAL (2021) and MAXHEALTH (2020) start at listing.
**What "news" means here:** announcement counts, NSE announcement categories (event types) and novelty. **No sentiment was computed or evaluated.**
**Classification:** rule-based, label-first (see `src/news/news_features.py`). About 79% of announcements are classified routine, 3% unmatched, and earnings, management, M&A,
fund-raising and dividend actions are each 3-4%. From the 30 most frequent labels, roughly 47 percentage points of the routine share come from administrative NSE labels
(e.g. trading window, loss of share certificates, investor meets) and roughly 29 points from generic labels ("Updates", "Press Release", "General Updates", "Outcome of
Board Meeting", "News Verification") in which no specific event phrase was found. The second group has not been manually validated: **no human-labelled validation set exists, so no accuracy figure is claimed**. The fixed-seed 105-record review sheet is preserved at `results/news_classification_sample.csv`. An independent assistant audit joined all 105 rows to raw NSE announcement records and generated separate category recommendations in `results/news_classification_audit.csv`; 22 recommendations differ from the existing reviewer categories. These are review aids, not human ground truth. The original `reviewer_category` and `reviewer_note` fields remain unchanged, and all 105 rows remain pending human confirmation. Any eventual result must be reported as agreement with the named human reviewer on this stratified sample, not as population-wide accuracy.
**Seven announcements flagged by the range check (0.01%) - investigated with the original NSE fields (`tools/news_range_audit.py`).** For all seven, `an_dt`, `sort_date` and `dt`
agree with each other and lie inside the requested date window, while `exchdisstime` is 47 to 223 days later, and the record's own `difference` field equals `exchdisstime - an_dt` exactly
(checked for all seven). Six are "News Verification" notices (JSW Steel x2, Tata Consumer x2, Tata Steel x2) whose `exchdisstime` values fall within about 12 minutes on 15 Nov 2023
(18:11:18 to 18:23:34); the seventh is an Axis Bank "Analysts/Institutional Investor Meet" update announced 19 Nov 2020 and disseminated 30 Jun 2021 (223 days later). The flag was therefore
caused by the pipeline's "later of an_dt / exchdisstime" rule, not by a parsing error. **Which timestamp is the true public time is not established by the records** (published late at
`exchdisstime`, or visible earlier at `an_dt`; NSE's `old_new` field is empty for all seven). No timestamp was changed. The pipeline uses the later time, so no information is used before
either timestamp (no look-ahead under either reading); under the other reading these seven records would enter 6 to 32 weeks earlier, which cannot materially affect 61,677 records or the
Model C result. The sanity check now tests `an_dt` (the field NSE's range filter follows, consistent with all 7 cases) and reports late dissemination separately.

### Design of the evaluation
Expanding walk-forward, test years 2022-2026 (shorter than the 2020-2026 main experiment, because news history is needed for training), purged training windows, all models
(persistence, A, B, C) on the same news-covered rows (11,112-11,512 volatility rows and 10,390-11,440 event rows per horizon), 14 news features, 95% circular block bootstrap CIs.

### Volatility (QLIKE, lower is better)
| Model | 20d | 63d | 126d |
|---|---|---|---|
| Persistence | 0.347 | 0.184 | 0.153 |
| A (market-only, log-HAR) | 0.224 | 0.159 | 0.164 |
| B (A + company-risk) | 0.219 | 0.163 | 0.176 |
| C (B + news) | 0.218 | 0.176 | 0.198 |

| Comparison (difference in QLIKE, 95% CI) | 20d | 63d | 126d |
|---|---|---|---|
| A - persistence | -0.123 (-0.158, -0.093) | -0.024 (-0.090, +0.039) | +0.013 (-0.067, +0.099) |
| B - A | -0.005 (-0.015, +0.005) | +0.005 (-0.011, +0.026) | +0.012 (-0.006, +0.039) |
| **C - B** | -0.001 (-0.006, +0.003) no reliable difference | **+0.012 (+0.005, +0.020) news worse** | **+0.023 (+0.008, +0.040) news worse** |
Random-forest versions: C - B was -0.004 (-0.009, 0.000), +0.010 (-0.005, +0.032), +0.009 (-0.008, +0.034): none supported (the 20-day interval's upper limit is 0.000 at three
decimals, a borderline case among 12 comparisons that is not evidence of improvement). On this 2022-2026 sample Model A beats persistence only at 20 days.

### Extreme-event probability (ROC-AUC higher is better; Brier lower is better)
| Model | 20d AUC / Brier | 63d AUC / Brier | 126d AUC / Brier |
|---|---|---|---|
| A (logistic) | 0.597 / 0.169 | 0.606 / 0.243 | 0.637 / 0.186 |
| B (logistic) | 0.626 / 0.168 | 0.649 / 0.237 | 0.659 / 0.186 |
| C (logistic) | 0.612 / 0.171 | 0.616 / 0.246 | 0.615 / 0.194 |

| Comparison (difference, 95% CI) | 20d | 63d | 126d |
|---|---|---|---|
| B - A, AUC | +0.029 (+0.010, +0.046) supported | +0.042 (+0.006, +0.071) supported | +0.022 (-0.010, +0.059) |
| B - A, Brier | -0.001 (-0.003, +0.002) | -0.007 (-0.015, +0.002) | -0.001 (-0.006, +0.005) |
| **C - B, Brier** | **+0.003 (+0.001, +0.004) worse** | **+0.009 (+0.002, +0.019) worse** | **+0.008 (+0.002, +0.015) worse** |
| C - B, AUC | -0.013 (-0.025, +0.001) | **-0.032 (-0.059, -0.009) worse** | **-0.044 (-0.057, -0.026) worse** |
Random-forest versions: C - B was not distinguishable from zero in any event task (Brier -0.000, +0.002, -0.001).

### Interpretation (and what this does not show)
Company-risk features (B) improved the ranking of extreme events at 20 and 63 days but not probability calibration (Brier) or volatility. News features derived from announcement counts,
categories and novelty added no predictive value and, in the linear models used for live forecasts, reduced accuracy (extra features with little signal, in a data set where most
announcements are administrative). This does **not** show that news can never help: sentiment, full-text/attachment analysis, other news sources and reduced feature sets were not
tested, and any further variants should be specified in advance because trying many variants on the same test period inflates false positives.

## 7. Model C gate, metadata and verification status
`src/pipeline/run_asof.py` replaces Model A/B by Model C for a task only if the 95% CI of its improvement over Model B excludes zero (volatility: QLIKE; events: Brier). With the results above
every gate is closed. `results/asof_metadata.json` records `news_model_gate` (all six tasks, always listed), `news_model_gate_detail` (difference, CI, verdict, or "not evaluated"),
`news_evaluation_present` and `news_features_file_present`; `results/current_forecasts.csv` records the model used per stock (`model_vol_*`, `model_event_*`: only A or B). The gate logic is
tested against the transcribed numbers above (`tests/run_tests.py`); on a copy of the project the forecasts were numerically identical with and without the gate files.

## 8. Descriptive indicators
The **composite vulnerability score** is a descriptive indicator: an equal-weight average of z-scores of promoter-pledge % (one 19-Sep-2026 snapshot), F&O ban-list frequency and circuit-type move frequency over the whole history (`src/analysis/vulnerability_score.py`). It uses whole-sample data, has not been validated against future outcomes and is not an input to any forecasting model. A completed sensitivity check finds rank correlations of 0.996-1.000 against three alternative component-weight schemes (top-10 overlap 9-10/10); this tests weight stability only, not predictive validity. See `docs/VULNERABILITY_VALIDATION_PLAN.md`.

## 9. Updated walk-forward results after zero-volume feature correction (05-Nov-2026)
The previous saved-evaluation caveat about the zero-volume `vsurge` correction is superseded by the refreshed walk-forward runs recorded in `results/FINAL_MODEL_EVALUATION_AFTER_VSURGE_2026-11-05.md`. Non-positive/non-finite volume is treated as missing in `vsurge`; raw OHLCV files are unchanged. Random Forest training was parallelized only (`n_jobs=-1`), with model parameters and walk-forward splits unchanged.

The main no-news A/B volatility evaluation was rerun for 20/63/126 sessions (16,311 / 15,861 / 15,261 test rows). The best HAR model by QLIKE is Model A at all horizons (QLIKE 0.287 / 0.235 / 0.160). Company-risk features do not improve QLIKE over A in the current experiment.

The main no-news extreme-event evaluation was rerun for 20/63/126 sessions (16,222 / 15,772 / 15,172 rows). Model B logistic is selected by Brier at each horizon, with ROC-AUC 0.649 / 0.651 / 0.685 and Brier 0.159 / 0.235 / 0.199. At 126 sessions the event rate is 70.2%, so calibration claims require caution.

News Model C was rerun on the news-covered subset, but the 105-row announcement review has not been human-confirmed. The predeclared Model C gate remains closed for all six task/horizon combinations. The dashboard uses A/B models only. Treat Model C comparisons as exploratory until the source announcements are reviewed by a human.

The as-of forecast bundle was regenerated using the corrected-feature walk-forward outputs. `results/asof_metadata.json` shows price date 2026-11-04 and no Model C task selected. Pipeline consistency has zero issues; data-quality check reports 50 stocks and no structural issues. See the new evaluation report and JSON for all metrics and bootstrap intervals.

## 10. NSE source and vulnerability status
Official NSE downloads were not performed in this execution environment because outbound DNS/network access to `nsearchives.nseindia.com` is unavailable. The NSE All Reports page documents daily Bhavcopy (PR ZIP) and the UDiFF bhavcopy route, with the legacy bhavcopy format discontinued from 08-Jul-2024. The historical archive and date-specific source files must still be downloaded on a network-enabled project machine. No third-party substitute was used.

The 266 zero-volume rows on 17 dates therefore remain unreconciled against official daily bhavcopy. The 252-session daily PR price-band-hit archive remains uncollected. The existing three-component vulnerability score is preserved and was not rebuilt from incomplete inputs. Six pledge records are absent from the 19-Sep-2026 export and one row has an undefined promoter-share ratio. The 150 future vulnerability outcomes remain pending after score date 04-Nov-2026.

## 11. Assistant adjudication of the 105 announcement review sample
An assistant adjudication pass now covers all 105 rows and all 22 earlier category disagreements. The revised recommendations and rationales are in `results/news_assistant_review_recommendations.xlsx` and `results/news_assistant_adjudication_105_2026-11-05.csv`. Ten rows still require direct attachment inspection because the NSE description is generic or insufficient. The workbook intentionally leaves all 105 `human_review_status` values as `PENDING_HUMAN_REVIEW`; assistant recommendations are not human labels and cannot be used as gold-standard validation. The importer only accepts explicit `HUMAN_VERIFIED` decisions.
