# MoneyMentor research-validation completion status — 05-Nov-2026

## Work completed in this update

1. **Model feature correction and full walk-forward refresh**
   - `vsurge` now excludes non-positive/non-finite volume observations; raw OHLCV files were not changed.
   - Volatility and extreme-event models were rerun for 20, 63 and 126 sessions, both for the main A/B universe and the separate news-covered A/B/C comparison.
   - Random Forest volatility training uses parallel workers (`n_jobs=-1`); estimator settings, features, random seed and walk-forward splits were not changed.
   - The as-of forecasts and empirical intervals were regenerated from the refreshed walk-forward results.
   - Model C gate is closed for all six task/horizon combinations.

2. **News review recommendations**
   - Assistant adjudication now covers all 105 announcement rows and all 22 previously identified disagreements.
   - Ten rows still require direct source-attachment inspection because the exchange description is too generic or does not identify the underlying event.
   - All 105 rows remain explicitly `PENDING_HUMAN_REVIEW`. This is not human gold-label validation.

3. **Software and data checks**
   - Automated tests: 39 passed, 0 failed.
   - Dashboard display checks: 57/57 passed.
   - Pipeline consistency: 0 issues.
   - Data-quality check: 50 stocks, 0 structural issues.

## Work not completed and why

1. **NSE volume reconciliation:** the 266 zero-volume observations across 17 dates have not been reconciled against official daily bhavcopy. Direct access to `nsearchives.nseindia.com` failed DNS/network resolution in this build environment. No third-party data was substituted.
2. **Circuit-frequency reconstruction:** the 252-session NSE PR daily BH price-band-hit archive has not been downloaded for the same network reason. The existing three-component vulnerability score is preserved; it was not rebuilt from incomplete sources.
3. **Human news confirmation:** a human must inspect the source attachments and explicitly approve all 105 rows. The ten source-document follow-ups should receive priority.
4. **Prospective vulnerability validation:** all 150 outcome rows (50 stocks × 20/63/126 sessions) remain pending because the score date is 04-Nov-2026 and the future windows have not elapsed.

## Final model metrics

### Volatility (best HAR by QLIKE, no-news main evaluation)

| Horizon | Selected model | Rows | MAE | RMSE | QLIKE |
|---|---|---:|---:|---:|---:|
| 20 sessions | A_HAR_ols | 16,311 | 7.574 | 12.004 | 0.287 |
| 63 sessions | A_HAR_ols | 15,861 | 6.770 | 10.663 | 0.235 |
| 126 sessions | A_HAR_ols | 15,261 | 6.161 | 8.745 | 0.160 |

### Extreme-event probabilities (best logistic by Brier, no-news main evaluation)

| Horizon | Selected model | Rows | Event rate | ROC-AUC | PR-AUC | Brier | ECE |
|---|---|---:|---:|---:|---:|---:|---:|
| 20 sessions | B_logit | 16,222 | 0.211 | 0.649 | 0.321 | 0.159 | 0.015 |
| 63 sessions | B_logit | 15,772 | 0.485 | 0.651 | 0.620 | 0.235 | 0.043 |
| 126 sessions | B_logit | 15,172 | 0.702 | 0.685 | 0.836 | 0.199 | 0.069 |

The 126-session event rate is high (70.2%), so calibration claims must be cautious. News Model C did not pass the predeclared improvement gate and is not used in dashboard forecasts. Its metrics remain exploratory because the news labels are not human verified.

See `results/FINAL_MODEL_EVALUATION_AFTER_VSURGE_2026-11-05.md` for all models, confidence intervals, and interpretation.
