# MoneyMentor — Code completion update (5 November 2026)

## Code added or strengthened

1. `tools/audit_vulnerability_inputs.py`
   - Audits pledge-source mapping, pledge percentage definitions and F&O date
     coverage against the saved 50-stock score.
   - Does not alter `data/processed/vulnerability_scores.csv`.
2. `tools/build_vulnerability_outcomes.py`
   - Uses the fixed score date from `results/vulnerability_score_metadata.json`.
   - Automatically computes future volatility, max absolute return, drawdown
     and extreme-event outcomes only after the full future horizon exists.
   - Keeps incomplete horizons blank and pending.
3. `tools/validate_vulnerability_outcomes.py`
   - Checks all 50 tickers x 3 horizons, score-date consistency, actual price
     session endpoints, sources, ranges and binary event labels.
   - Withholds metrics if any row is incomplete or invalid.
4. `tools/prepare_price_anomaly_review.py`
   - Exports 33 nearby OHLCV observations for TMPV, TRENT and ADANIENT to an
     official exchange reconciliation worksheet.
   - Leaves official bhavcopy fields blank and never edits raw OHLCV.
5. `tools/prepare_vulnerability_outcomes_template.py`
   - Uses the fixed vulnerability score metadata date rather than a hard-coded
     or moving live forecast date; protects existing files unless `--force`.
6. `tools/validate_research_inputs.py`
   - Distinguishes incomplete future windows from invalid data and checks the
     50-stock x 3-horizon coverage.
7. Added `docs/CODE_COMPLETION_GUIDE.md` and updated methodology/handover docs.
8. Added regression tests for the new code paths.

## Verification

- `python -m compileall -q app src tools tests start.py run_all.py`: passed.
- `python tests/run_tests.py`: 35 passed, 0 failed in the consolidated build.
- `python tests/dashboard_display_check.py`: 57/57 passed across ADANIENT,
  APOLLOHOSP and ITC.
- `python tests/dashboard_smoke_check.py`: passed against a headless Streamlit
  stand-in (not a real browser session).
- `python tools/check_pipeline.py`: 0 issues; 50 forecast rows; connectedness
  outputs through 2026-11-04.
- `python tools/data_quality_check.py`: 50 stocks; 0 issues and warnings;
  price data through 2026-11-04.

## Data gaps found (not safe to code around)

- Pledge export contains rows for 44 of 50 constituents. 43 saved `pledge_pct`
  values match the promoter-shares pledge percentage; ICICIBANK has zero
  promoter holding so X/A is undefined; six constituents are absent from the
  export and are not treated as verified zero-pledge observations.
- The package has no separate documented source file for `circuit_freq`.
- No post-2026-11-04 sessions are present relative to the recorded score date;
  all 150 prospective outcome rows are correctly pending.
- Human review of 105 NSE announcements remains pending; no classification
  metrics are claimed.
- TRENT has an independent adjusted-series cross-check supporting a vendor
  adjustment-basis discontinuity; official exchange bhavcopy reconciliation
  is still required before any price repair.
- Real browser, live download and unattended Windows scheduler verification
  require the user's local machine.

## Commands on Windows

```powershell
python -m pip install -r requirements.txt
python tests/run_tests.py
python tools/audit_vulnerability_inputs.py
python tools/prepare_price_anomaly_review.py
python tools/build_vulnerability_outcomes.py
python tools/validate_vulnerability_outcomes.py
python tools/validate_research_inputs.py
python tools/research_readiness_check.py
python start.py --no-scheduler
```

A return code of 2 from the prospective outcome builder/validator is expected
until future windows have elapsed. It means the evidence is not yet available,
not that a future outcome should be invented.


## Consolidated additions (05-Nov-2026)

- Added Excel news review workbook plus safe import utility; original reviewer fields and notes are preserved.
- Dashboard now distinguishes pledge values verified against the source from absent/undefined source records.
- Composite vulnerability-score helper no longer silently fills missing components with zero.
- Added editable dissertation and PPT drafts under `submission/`.
- Added `docs/FINAL_REMAINING_WORK.md` and refreshed final verification JSON.


## TRENT price-basis correction (05-Nov-2026)

- Added `src/data_pipeline/price_adjustments.py` with idempotent detection and normalization of TRENT's known mixed-basis signature.
- Applied `OHLC × 2/3` and `Volume × 1.5` to all TRENT rows before 2026-01-01.
- Preserved the original downloaded file under `data/raw/source_archive/`.
- Rebuilt `data/processed/prices_wide.csv`, removed TRENT from the suspect-return masks, and integrated the normalizer into full Yahoo re-downloads.
- Regenerated volatility, extreme-event, connectedness and as-of outputs.
- Added `results/trent_price_adjustment_audit.csv` and `results/TRENT_CORRECTION_VERIFICATION_2026-11-05.md`.
- Latest automated tests: 35 passed, 0 failed. The daily NSE bhavcopy was not downloaded; this limitation is explicit.

## Additional volume-data validation (05-Nov-2026)

- The full-history audit found 266 zero-volume rows across 17 dates; all 266 have flat OHLC. Five dates have 49 or 50 of 50 constituents with the same zero-volume/flat-OHLC pattern.
- `src/prediction/company_features.py` now treats non-positive/non-finite volume as missing only in the `vsurge` calculation; raw OHLCV files are unchanged.
- Added `tools/volume_feature_impact_audit.py`, `results/volume_feature_impact_audit.json`, `results/volume_feature_impact_by_stock.csv` and `results/zero_volume_observations_audit.csv`.
- The corrected `vsurge` values differ on 17,806 stock-date observations. The code is covered by a regression test; automated suite now reports 36 passed, 0 failed.
- Full walk-forward refresh exceeded the execution time limit. Previous production evaluation/forecast outputs were preserved; corrected-feature as-of outputs are retained separately as provisional because interval calibration still uses the prior walk-forward residuals. Do not report refreshed model metrics until the full experiments are rerun.
