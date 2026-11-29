# MoneyMentor — final data and research validation status

**Audit date:** 2026-11-05  
**Price data through:** 2026-11-04  
**Scope:** historical OHLCV integrity, volume-feature treatment, vulnerability-score provenance/sensitivity/prospective outcomes, F&O-ban input, and NSE-news review readiness.

## Executive conclusion

The 50-stock historical price panel passes the structural checks performed in this audit: all expected raw files exist, dates are unique and ordered, OHLC values are positive and internally consistent, and raw closes agree with the processed wide panel. The TRENT mixed-basis correction remains in place. The two known ADANIENT/TMPV corporate-action return observations remain excluded from the relevant return features.

A volume-data issue was identified and handled conservatively in the feature code. All 266 zero-volume rows have flat OHLC, across 17 dates. Zero-volume values are now treated as unavailable only when constructing `vsurge`; raw OHLCV files are unchanged. The resulting feature values differ on 17,806 stock-date rows. However, the full walk-forward model refresh did not complete within the available execution window. Therefore the previous production evaluation outputs were preserved, and the newly calculated as-of forecast bundle is stored separately as provisional. It must not be represented as a fully revalidated model release.

The composite vulnerability score passes a limited weight-sensitivity check, but its input provenance is incomplete and no post-score outcome window has elapsed. It remains descriptive, not a validated prediction. The 105-row NSE-news sample is fully matched to the raw NSE announcement cache, but none of the rows has been human verified; no classification accuracy or F1 is claimed.

## 1. Historical price integrity

- Universe: 50 current Nifty constituents.
- Wide panel: 2,927 dates, 2015-01-01 through 2026-11-04.
- Missing raw files: 0.
- Duplicate dates: 0.
- OHLC invariant violations: 0.
- Non-positive OHLC rows: 0.
- Raw-to-wide close mismatches: 0.
- Large absolute close-to-close returns above 35%: two documented corporate-action observations only — ADANIENT on 2015-06-03 (-38.75%) and TMPV on 2025-10-14 (-40.15%). They remain masked in the relevant model return features.
- TRENT's 2025/2026 mixed-basis discontinuity was corrected in the earlier TRENT revision and its regression test remains active.

### Unequal listing-history coverage

44 constituents have price history from 2015-01-01. Six have shorter histories because their supplied series begins later: INDIGO (2015-11-10), HDFCLIFE (2017-11-17), SBILIFE (2017-10-03), MAXHEALTH (2020-08-21), ETERNAL (2021-07-23), and JIOFIN (2023-08-21). This is expected listing-history coverage, not a missing-file failure. It does mean the historical panel is unbalanced and the fixed-current-constituent design has survivorship/selection limitations; the project does not reconstruct historical Nifty membership.

## 2. Volume integrity and `vsurge` treatment

The raw price audit found 266 zero-volume records across 17 dates and all 50 constituents. All 266 zero-volume records have flat OHLC (Open = High = Low = Close). Five dates have 49 or 50 constituents with this exact pattern: 2025-03-18 (49), 2026-01-15 (50), 2026-05-01 (49), 2026-05-28 (50), and 2026-06-26 (50). These are treated as unverified vendor placeholders, not confirmed no-trade observations.

`src/prediction/company_features.py` now applies `mask_invalid_volume()` before calculating `vsurge`. Non-positive and non-finite volume observations are treated as missing for this feature only; the raw CSV files and price series are not modified. Rolling windows retain their documented minimum valid-observation requirements.

Impact audit:
- Zero-volume cells: 266.
- Pre-existing NaN volume cells after common-date alignment: 6,733 (not counted as zero-volume observations; these are concentrated in shorter-history constituents).
- `vsurge` changed rows where old and new values are both defined: 17,806 across all 50 stocks.
- Mean absolute `vsurge` change averaged across stock series: 0.00404.

The feature correction is covered by a regression test. A full walk-forward rerun (`python run_all.py --steps vol,events,asof`) exceeded the execution time limit, and a single-horizon volatility run also exceeded the limit. The as-of pipeline did run successfully with the corrected feature, but its 80% interval ratios came from the old walk-forward residual files. To avoid publishing a mismatched forecast/evaluation bundle, that run is retained under `results/provisional_volume_masked_asof_2026-11-05/`, while the previous production dashboard forecast files were restored. Re-run the walk-forward evaluation on the project machine before replacing production forecasts or reporting refreshed model metrics.

No official NSE bhavcopy was included in the project archive to independently verify the affected zero-volume observations. NSE's historical reports portal provides daily full bhavcopy and complete price-band reports; those should be used to reconcile the flagged dates before claiming exchange-level confirmation.

## 3. Promoter-pledge provenance

The 19-Sep-2026 NSE pledged-data export maps to 44 of the 50 current constituents:
- 43 saved `pledge_pct` values match the source's promoter-share pledge ratio `X/A`.
- ICICIBANK has a source row but no promoter holding, so `X/A` is undefined; its 0% of total shares is not the same denominator.
- ETERNAL, HDFCLIFE, INDIGO, JIOFIN, NESTLEIND and SBILIFE have no row in this particular export. These are marked `not_present_in_snapshot_export`, not silently converted to verified 0% pledge.

NSE's pledged-data page describes the table as companies that have reported promoter pledge and displays separate definitions for promoter shares pledged as a percentage of promoter holding (`X/A`), total shares, and demat shares. The denominator used in the saved score is `X/A` where defined. See: https://www.nseindia.com/companies-listing/corporate-filings-pledged-data

## 4. F&O ban-list coverage

The supplied `fo_ban_list_history.csv` contains 2,175 unique symbol-date rows, 90 symbols and 703 distinct dates from 2019-01-01 through 2026-11-04. There are no duplicate symbol-date pairs. This is an event-list dataset, not a complete daily 50-stock panel. A missing symbol-date row is interpreted only within the available file's recorded coverage; it must not be treated as proof of zero ban exposure outside the documented source period.

## 5. Circuit-frequency provenance

The supplied package does not contain the historical security-level price-band/circuit-limit source used to create the saved `circuit_freq` component. The original component cannot be independently reconstructed from the available OHLCV file alone. It was not replaced with a return-threshold proxy, and the existing composite score was not rebuilt.

For a reproducible reconstruction, obtain date-matched official NSE records for each trading session: the full cash-market bhavcopy and the complete security price-band list / price-band-change reports. Match symbol and series, then define a circuit/price-band touch using the official upper/lower limits and the daily traded-price fields, with explicit handling for securities with dynamic bands/derivatives. NSE describes price-band mechanics here: https://www.nseindia.com/static/regulations/daily-price-bands-reports. Historical report entry points include https://www.nseindia.com/resources/historical-reports-capital-market-daily-monthly-archives and https://www.nseindia.com/all-reports. Price-band changes are not themselves evidence that a security hit a circuit; do not use them as a substitute for daily limit-hit observations.

## 6. Vulnerability-score sensitivity and prospective validation

The stored standardized components were tested under equal, pledge-heavy, ban-heavy and circuit-heavy weights:

| Alternative | Spearman rank correlation vs equal weights | Top-10 overlap |
|---|---:|---:|
| Pledge-heavy | 0.995863 | 9/10 |
| Ban-heavy | 0.999711 | 10/10 |
| Circuit-heavy | 0.997114 | 9/10 |

This supports rank stability under the tested weight perturbations only. It does not prove that the score predicts future risk, and it does not cure the incomplete source provenance or full-sample normalization limitation.

The prospective outcome template has 150 rows (50 stocks x 20/63/126 sessions) with score date 2026-11-04. Completed outcomes: 0/150. No post-score windows are present in the supplied price history. The outcome validator correctly withholds correlation/AUC metrics. Do not fill future values or claim predictive validity before the windows have actually elapsed and been sourced.

## 7. NSE-news classification review

The stratified sample has 105 rows and all 105 are matched to raw NSE announcement records. The independent assistant audit identifies 22 category disagreements for priority review. However, human-verified rows remain 0/105. Existing reviewer labels and notes are retained, but they are not a verified gold standard. No accuracy, precision, recall, F1 or population-weighted manual-review score is reported.

A person must inspect the original announcement attachment for each sample row and record an explicit decision in `results/news_classification_review_workbook.xlsx`. The import and scoring commands are documented in `docs/NEWS_REVIEW_GUIDE.md`.

## 8. Verification run

- Python compilation: passed.
- Automated project tests: 36 passed, 0 failed.
- Dashboard display checks: 57/57 passed.
- Data-quality check: 50 stocks, 0 issues, 0 warnings.
- Pipeline consistency check: 0 issues.
- Historical price integrity: passed with the volume caveat described above.
- Vulnerability outcome validation: incomplete by design (150 future rows pending).
- News manual-review validation: not started (0 human-verified rows).

## Final research claims allowed

The project may claim that it implements the stated risk analytics, that the supplied historical price panel passes the tested structural checks, that the saved vulnerability ranking is stable under the specified weight perturbations, and that the NSE news sample has been source-matched and independently audited by the assistant.

The project must not claim that the composite vulnerability score has predictive validity, that the news classifier has measured human-label accuracy, that the zero-volume records are exchange-confirmed no-trade sessions, or that the walk-forward model metrics have been refreshed using the zero-volume-masked feature. Those remain explicit limitations and follow-up validation tasks.
