# Holiday correction, NSE reconciliation and vulnerability-score rebuild — 5 Nov 2026

This addendum supersedes the "blocked by archive access" rows for NSE volume reconciliation,
circuit-frequency reconstruction and the vulnerability-score rebuild in
`RESEARCH_VALIDATION_CLOSEOUT_2026-11-05.md`. The official archives were in fact retrieved
(cached under `data/raw/nse_official_bhavcopy_zero_volume/` and `data/raw/nse_pr_bhavcopy/`); what
stopped the work was a calendar error, not network access.

## 1. Root cause: exchange holidays treated as missing data
The vendor price panel contains rows for four dates on which NSE's equity segment was closed:
15-Jan-2026 (Maharashtra municipal elections), 1-May-2026 (Maharashtra Day), 28-May-2026 (Bakri Id)
and 26-Jun-2026 (Muharram). On each, 49-50 of 50 stocks show flat OHLC with zero volume, and both
the CM bhavcopy and the PR archive return 404 because no session took place.

* The reconciliation script logged these 199 rows as `download_or_parse_failed`.
* The circuit script counted the 4 dates among the last 252 "sessions", so coverage read 248/252 = 98.41%
  and the rebuild script (correctly) refused to proceed.

Holidays are now declared in `data/reference/nse_trading_holidays.csv` (fail-closed: only listed dates are
excluded). Confirmation is from the NSE 2026 holiday list as republished by several brokers; attach the NSE
circular itself if the supervisor wants a primary source.

## 2. NSE volume reconciliation (266 zero-volume rows, 17 dates)
| Status | Before | After |
|---|---|---|
| Vendor zero confirmed against official bhavcopy (non-zero NSE volume) | 60 | 60 |
| Confirmed via prior NSE symbol (SRTRANSFIN, ZOMATO, TATAMOTORS) | 0 | 7 |
| Holiday, no session, vendor placeholder | 0 | 199 |
| "Download failed" | 199 | 0 |
| "Symbol not found" | 7 | 0 |

The seven alias rows rest on documented symbol changes (Shriram Transport -> Shriram Finance, Zomato -> Eternal,
Tata Motors -> TMPV). The current symbol is tried first; an old symbol is used only when the new one is absent from
that day's file. NSE close vs vendor close is recorded for inspection but is not a gate, since vendor rows on
zero-volume days are stale and adjusted. A first draft of the alias rule used a guessed cut-off date and failed
on ETERNAL 18-Mar-2025 (NSE still published ZOMATO), which is why the rule is now evidence-based, not date-based.

## 3. Circuit frequency
Window is now **248 true sessions, 3-Nov-2025 to 4-Nov-2026, 248/248 official PR files parsed = 100%**.
Hit-day counts are unchanged (same real sessions); only the denominator and coverage were wrong. A second defect
was fixed: NSE marks sides as `H`/`L` and the parser looked for HIGH/LOW, so upper/lower columns were all zero
(now 126 / 108). The old 252-session file is kept in `results/superseded/`.

A 252-true-session window needs four PR files from just before 3-Nov-2025. Run on a networked machine:
`python tools/reconcile_nse_sources.py --task circuit --sessions 252`.

## 4. Vulnerability score
Review artifact: `results/vulnerability_scores_official_248_sessions_unattested.csv` (43 complete, 7 withheld).
`data/processed/vulnerability_scores.csv` and the dashboard are **unchanged**.

* **Withheld (provenance):** ETERNAL, HDFCLIFE, INDIGO, JIOFIN, NESTLEIND, SBILIFE are absent from the pledged-data
  export (absence is not zero pledge); ICICIBANK has no promoter holding so the ratio is undefined.
* **Ban component is empty in this window:** no Nifty 50 stock was in the F&O ban in the 248 sessions, so z_ban is
  constant and the score is effectively pledge + circuit. The supplied ban file only has dates in 2019, 2020, 2025
  and 2026.
* **The saved score is not reproducible from official sources.** Spearman rank correlation with the rebuild is 0.217
  on the 43 comparable stocks and top-10 overlap is 6/10. The saved ADANIENT ban count of 63 is a count over the whole
  gappy file, and the saved circuit source is undocumented. Treat the saved score as a legacy descriptive artifact.
* **`--apply` is refused** until someone attests F&O ban-list completeness. No failed-dates ledger was supplied and
  47 of 248 sessions have no ban row (plausible no-ban days, but unverifiable). Re-run
  `src/data_pipeline/fetch_fo_ban_list.py` for the window, confirm `data/raw/fo_ban_failed_dates.csv` is absent or empty,
  then run with `--confirm-ban-list-complete`.

## 5. Still blocked by provenance
1. Pledge for the six absent names (SEBI LODR shareholding-pattern filings report encumbered shares and are the
   natural primary source) and a decision on ICICIBANK (not applicable vs. `available_components` policy).
2. F&O ban-list completeness attestation.
3. Primary-source NSE holiday circular.
4. Human verification of the 105 news labels; the 150 prospective outcomes need future sessions.

## 6. Verification
`python tests/run_tests.py`: 42 passed, 0 failed. Three tests are new (holiday/alias reconciliation, true-session
coverage, apply-gate). One existing test assumed `DataFrame.stack()` drops NaN; under pandas 3 it does not, so the
assertion now drops NaN first (the failure reproduced on the untouched original code). No network was available in
this build, so everything above was regenerated from the cached official files.
