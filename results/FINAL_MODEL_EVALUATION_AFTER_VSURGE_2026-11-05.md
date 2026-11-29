# Final model evaluation after volume-feature correction — 5 November 2026

## Method and data status

- Input price panel ends **4 November 2026** and contains 50 current-universe stocks.
- Walk-forward evaluation begins in 2020; each test horizon uses purged expanding-window training.
- The volume-derived `vsurge` feature now treats zero, negative and non-finite volume as missing. Raw OHLCV source files were not modified.
- Random Forest volatility training was parallelized (`n_jobs=-1`) without changing tree count, depth, features, random seed or training splits.
- The no-news A/B evaluations are the primary model evidence. News Model C is evaluated separately on the news-covered subset and remains exploratory pending human label review.

## Volatility forecast results

Best HAR model selected by lower QLIKE among A_HAR_ols and B_HAR_ols. Lower MAE, RMSE and QLIKE are better.

| Horizon | Selected model | Test rows | MAE | RMSE | QLIKE |
|---|---:|---:|---:|---:|---:|
| short_20d | A_HAR_ols | 16,311 | 7.574 | 12.004 | 0.287 |
| medium_63d | A_HAR_ols | 15,861 | 6.770 | 10.663 | 0.235 |
| long_126d | A_HAR_ols | 15,261 | 6.161 | 8.745 | 0.160 |

Interpretation: Model A (market-only HAR) has the lowest QLIKE among A/B HAR at all three horizons. Company-risk features reduce MAE slightly at 20- and 63-session horizons, but do not improve QLIKE. At 126 sessions, the market-only model remains best by QLIKE.

## Extreme-event prediction results

Best logistic model selected by lower Brier score among A_logit and B_logit. AUC is a ranking metric; Brier and ECE measure probabilistic calibration.

| Horizon | Selected model | Test rows | Event rate | ROC-AUC | PR-AUC | Brier | ECE |
|---|---:|---:|---:|---:|---:|---:|---:|
| short_20d | B_logit | 16,222 | 0.211 | 0.649 | 0.321 | 0.159 | 0.015 |
| medium_63d | B_logit | 15,772 | 0.485 | 0.651 | 0.620 | 0.235 | 0.043 |
| long_126d | B_logit | 15,172 | 0.702 | 0.685 | 0.836 | 0.199 | 0.069 |

Interpretation:
- Logistic models outperform the baseline on ROC-AUC and Brier across the three horizons.
- B (market plus company-risk features) has a small AUC/Brier advantage over A at 20 and 63 sessions; bootstrap intervals for the incremental B-vs-A changes mostly include zero.
- At 126 sessions the event rate is about 70%, so class prevalence is high; emphasize ROC/PR ranking and avoid overclaiming calibration.

## News Model C gate

Model C is not used in the current dashboard because no horizon passes the predeclared 95% block-bootstrap improvement gate. Model C comparisons are on the news-covered subset only.

| Task | C vs B difference | 95% CI | Decision |
|---|---:|---:|---|
| vol_short_20d | -0.001 | [-0.011, 0.009] | no reliable difference |
| vol_medium_63d | -0.022 | [-0.094, 0.026] | no reliable difference |
| vol_long_126d | 0.012 | [-0.042, 0.057] | no reliable difference |
| event_short_20d | 0.003 | [0.001, 0.005] | news worse |
| event_medium_63d | 0.012 | [-0.001, 0.023] | no reliable difference |
| event_long_126d | 0.012 | [0.005, 0.021] | news worse |

Because the 105-row announcement sample has not been human-verified, all Model C results must remain exploratory. The assistant adjudication workbook is a triage aid, not a gold-standard label set.

## As-of dashboard refresh

- Forecast date: **2026-11-04**.
- 50 stocks have volatility point forecasts and 80% empirical intervals plus extreme-event probabilities at 20/63/126 sessions.
- Dashboard model selection was refreshed using the corrected-feature walk-forward outputs.
- The news model gate is false for all six task/horizon combinations; Model C is not selected.

## Validation still outstanding

1. Official NSE daily bhavcopy reconciliation for 266 zero-volume records on 17 dates.
2. Official NSE PR daily BH price-band-hit archive download for 252 sessions; do not rebuild the 3-signal vulnerability score until coverage is 100%.
3. Human source review and approval of 105 announcement categories. The assistant has adjudicated 105 recommendations and the 22 previous disagreements, but 10 records still require source-PDF inspection and all 105 require human approval.
4. Prospective vulnerability outcomes: 150 rows remain pending because the 20/63/126-session windows have not elapsed after the 4 November 2026 score date.

## Reproducibility and cautions

- NSE archive downloads were not completed in this environment because outbound DNS/network access to `nsearchives.nseindia.com` is unavailable. No third-party data was substituted for official bhavcopy or PR files.
- The vulnerability score remains descriptive and its previous version is preserved; it was not rebuilt from incomplete inputs.
- The news assistant adjudication workbook leaves all human-review fields pending. Do not report assistant recommendations as human-verified labels.
- Future outcome metrics are withheld until genuine post-score observations exist.
