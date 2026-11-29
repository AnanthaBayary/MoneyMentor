> Historical revision snapshot. TRENT masking/status in this note was superseded by `docs/REVISION_NOTES_2026-11-05_TRENT_CORRECTION.md`; the current data and code use the corrected post-bonus basis.

# MoneyMentor lean-package correction notes (3 Nov 2026)

## Changes made in this revision

1. **ADANIENT intraday-range contamination fixed in source code.** `src/prediction/company_features.py` now masks the 2015-06-03 ADANIENT High/Low observation before computing the rolling `rng21` company feature. This prevents the reported High/Open near ₹294 and Low/Close near ₹55-56 from contaminating the derived feature. The original `data/raw/ADANIENT_NS.csv` row is unchanged.
2. **Other event-day range handling remains explicit.** TMPV (2025-10-14) and TRENT (2026-01-01) close-to-close returns remain masked as before. Their same-day High/Low ranges are not masked in Model B `rng21`. The rolling connectedness module already excludes all three suspect event-day ranges.
3. **Anomaly percentages corrected in the audit.** Percentages are close-to-close returns from the preceding available close to the event-day close: TMPV -40.2%, TRENT -33.0%, ADANIENT -38.7%. No replacement prices are invented. Independent exchange-bhavcopy verification of the exact historical OHLC values remains outstanding.
4. **News manual-review sheet generated.** `results/news_classification_sample.csv` contains a fixed-seed sample of 105 announcements. It is a blank review template; no human labels or accuracy result have been fabricated. Fill `reviewer_category` and optionally `reviewer_note`, then run:

   ```powershell
   python tools\news_sample_review.py --score results\news_classification_sample.csv
   ```

   Reviewer categories include `earnings`, `management`, `mna`, `litigation`, `regulatory`, `credit_rating`, `fund_raise`, `dividend_action`, `routine`, and `other`.
5. **Documentation updated.** README, methodology, results/audit and limitations now describe the ADANIENT range exclusion, the corrected close-to-close anomaly returns, the pending human review, and the missing original vulnerability-score generation chain.

## Validation performed on this package

- `python tests/run_tests.py`: **20 passed, 0 failed** (includes a new regression test proving the ADANIENT bad High/Low pair does not affect `rng21` and that the input frame is not modified).
- `python tools/check_pipeline.py`: **0 issues**; prices/forecasts/connectedness align to 2026-11-02 and the news-model gate remains closed for all six tasks.
- `python tests/dashboard_display_check.py`: **57 of 57 display checks passed**.
- `python tools/news_sample_review.py`: generated the 105-row review sheet from the existing raw announcement cache.

## Important: saved experiment outputs still need regeneration

The source-code correction is in place, but the saved walk-forward model results and current forecast CSVs in this package have **not** been regenerated using the corrected `rng21` feature. A full `python run_all.py --steps vol,events` attempt exceeded the execution time available in the build environment. The partially written short-horizon prediction file was restored from the original package so the archive does not contain a mixture of old and partially refreshed experiment outputs.

On the project computer, from the project root, run these commands in order to regenerate comparable outputs using the corrected feature:

```powershell
python run_all.py --steps vol,events
python run_all.py --steps vol,events --news data/processed/news_daily_features.csv --test-start 2022
python run_all.py --steps asof
python tools/check_pipeline.py
python tests/run_tests.py
```

The first command refreshes the main Model A/B walk-forward experiments. The second refreshes the news/Model C comparisons on their existing 2022-2026 evaluation design. The third regenerates current dashboard forecasts after the model selection and news gate have been updated. Re-check the generated result tables before changing the numerical claims in the dissertation.

## Items deliberately not fabricated or regenerated

- The news classification sample still requires human review. The script reports agreement with the reviewer on the reviewed sample; it does not establish general classification accuracy.
- The vulnerability-score CSV remains precomputed. The original full generation/data-preparation chain is not present in this lean package, so no replacement pipeline was invented.
- Exact historical OHLC values still need independent NSE exchange-bhavcopy verification.
- A real interactive Streamlit browser session, live Yahoo/NSE downloads and a long unattended scheduler run were not verified here.
