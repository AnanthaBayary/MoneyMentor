# Methodology

## Scope
Research and risk-analysis system for the Nifty 50. It estimates and forecasts risk and measures volatility
spillovers. It does not predict price direction, issue buy/sell recommendations, or trade.

## Data
Daily OHLCV for Nifty 50 constituents (Yahoo Finance via `src/data_pipeline/update_prices.py`), sector map
(`data/reference/nifty50_constituents.csv`), promoter-pledge snapshot (CF-SAST, 19-Sep-2026), F&O ban-list history
(`fo_ban_list_history.csv`). Optional: NSE corporate announcements (`src/news`). Weekend rows are dropped; returns across
isolated missing days are measured from the last observed price; three suspect close-to-close returns are masked. ADANIENT's suspect 2015-06-03 High/Low pair is also excluded from the Model B 21-day intraday-range feature; raw OHLC data are preserved (see RESULTS_AND_AUDIT.md).

## Prediction targets
- Volatility: `RV_fut = sqrt(252 * mean(r_{t+1..t+h}^2)) * 100` (annualised %), h = 20 / 63 / 126 trading days (short / medium / long).
- Extreme event: at least one daily |return| beyond 3x the stock's own trailing-252-day std (known at t) within the next h days.
- Event-target quality is reported with each evaluation: rates above 40% require caution when interpreting calibration, and rates above 60% are treated mainly as a ranking task.
- Change in risk relative to a stock's own baseline: NOT implemented as a separate prediction target. The expanding historical-mean forecast (`hist_f`) is saved in the walk-forward files so the ratio can be derived; a dedicated target is future work.

## Features (all computed from data up to and including day t)
Model A (market-only): log realized vol over 5/21/63/126/252 days, market (equal-weight index) 21d vol, count of >5% moves in 63d, 21d return.
Model B: A + drawdown from 252d high, volume surge (5d/126d), 21d intraday range (with ADANIENT's suspect 2015-06-03 High/Low observation excluded), 126d beta, idiosyncratic variance share.
Model C: B + news features (event-category counts, intensity vs own trailing norm, novelty, optional sentiment).
Promoter pledge and F&O ban-list history are NOT used as historical predictors (single snapshot / sparse coverage).

## Models and baselines
Persistence, expanding historical mean, EWMA (lambda 0.94); log-HAR OLS (Duan smearing back to levels); random forest; logistic regression
(standardised on training data only); random forest classifier. GARCH models are not used (the original in-sample GARCH script was removed).

## Validation
Expanding-window walk-forward, one refit per calendar year, test 2020-2026. Observations are sampled weekly. Evaluation data dates are recorded separately from the live forecast date. **Purging:** a training row is used only if
its whole target window ends before the test period begins. News is attached to the first trading day whose 15:30 IST close is at or after publication.
Metrics: MAE, RMSE, QLIKE (volatility); ROC-AUC, PR-AUC, Brier, ECE (events). Uncertainty: circular block bootstrap over test dates, block length about twice the
forecast horizon in weeks, applied to paired loss differences. An improvement is claimed only if the 95% CI excludes zero.
Forecast intervals shown on the dashboard are empirical 10th-90th percentiles of the walk-forward ratio actual/forecast (pooled, not conditional).

## Shock transmission
Parkinson range-based log volatility; VAR (sector: OLS, lag 2; stock: ridge, lag 1); generalised FEVD (Pesaran-Shin), horizon 10;
total, directional (TO/FROM) and net connectedness (Diebold-Yilmaz). 250-day rolling windows. Regimes: terciles of 21d market volatility.
Association with predicted risk: per-date Spearman correlation between predicted 20d volatility and prior net transmission, with block-bootstrap CI.

## Early warnings and explainability
Five documented flags (rising volatility, unusual extreme-move activity, elevated event probability, deep drawdown, high transmission exposure);
level = Low (0-1 flags), Elevated (2), High (3+). A warning is a screening signal, not a forecast of a confirmed event. Thresholds are simple rules, not tuned.
Explanations are per-prediction contributions of a linear model: coefficient x (standardised) feature value, for the top 3 drivers.

## Reproducibility
`python run_all.py` regenerates every result; random seeds are fixed (42). Intermediate predictions are saved in `results/`.

## Automation and model switching
The daily job (`src/automation/daily_job.py`) refreshes data incrementally, rebuilds news features, re-computes connectedness and re-fits the forecasting models on all data
available at that date (no future information is possible: forecast labels only use windows that ended before the as-of date). Experiments are re-run every 30 days.
Model C (news) replaces Model A/B for a task only if its improvement over B on the same news-covered sample has a 95% block-bootstrap CI excluding zero.

## Fixed-universe limitation
The study uses the 50 current Nifty 50 constituents for retrospective analysis and does not reconstruct historical index membership. This creates survivorship bias; findings describe the current-constituent universe retrospectively, not the exact index membership at each historical date. Historical membership reconstruction is outside the study scope and must be disclosed in the dissertation.

## Descriptive vulnerability score
The saved composite vulnerability score is a descriptive cross-section, not a historical prediction target or input to the forecasting models. A weight-sensitivity check is reported separately. Predictive validation requires future outcomes after the score date; until those outcomes are collected, no predictive claim is made.

## News sample review status
The 105-record review sample has been joined to original NSE announcement records. Independent assistant recommendations are stored separately from the existing reviewer fields. Only rows explicitly confirmed by a human reviewer are eligible for classification metrics; pending rows are not scored.
