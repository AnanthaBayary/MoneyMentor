# MoneyMentor – Research Validation Close-out
**Prepared:** 5 November 2026  
**Project:** Composite Financial Risk Identification System for Indian Listed Companies

> **Addendum (5 Nov 2026):** the three "blocked by archive access / missing primary inputs" rows below were caused by exchange holidays being counted as missing data, not by network access. See `HOLIDAY_CORRECTION_AND_PROVENANCE_2026-11-05.md`. NSE volume reconciliation: complete (0 unresolved). Circuit frequency: 248/248 true sessions. Vulnerability score: review build of 43/50, not applied; remaining blocks are pledge provenance and F&O ban completeness.

## Executive status
Core implementation and walk-forward model refresh are complete. Research validation is **partially complete**, not fully closed, because independent human news labels, official NSE bulk archive downloads and future vulnerability outcomes are not available in this execution context.

## 1. News classification – assistant review completed
- 105/105 records have assistant-adjudicated recommendations.
- 22/22 flagged disagreements have explicit revised categories and rationales.
- 10/10 source-document follow-ups have corroborating source evidence. Alternate official sources were used where the NSE attachment host was inaccessible.
- Human-verified labels: 0/105. No assistant label is marked human verified.
- The canonical validation script was run against the review sample and returned `not_started`: 0 reviewed rows, 105 pending, no manual metrics. This is the correct result until a human reviewer approves each record.

### Source checks completed
- Row 11 ICICIBANK: SEC Form 6-K documents agreement to invest up to 15% in IDRCL; recommended `mna`.
- Row 17 SBILIFE: SBI Life's official clarification refers to the Supreme Court Super Suraksha order and legal remedies; Supreme Court review petition dismissed 22-Sep-2021; recommended `litigation`.
- Row 18 HDFCLIFE: official company filing confirms GST order and intended appeal; recommended `regulatory`.
- Row 24 ITC: quarterly results media statement/presentation; `earnings`.
- Row 25 RELIANCE: SEBI administrative warning under PIT Regulations; `regulatory`.
- Row 31 KOTAKBANK: SEBI show-cause notice to a group entity; `regulatory`.
- Row 34 ICICIBANK: ₹229.14 crore GST show-cause notice; `regulatory`.
- Row 40 DRREDDY: US FDA VAI inspection; `regulatory`.
- Row 69 JSWSTEEL: subsidiary buyback/tendering of existing shares; `other`.
- Row 99 INDIGO: ITAT appeal remitted for fresh consideration; `litigation`.

### Assistant-reference diagnostic (not final performance)
Across 105 records, classifier categories were compared with assistant-adjudicated reference labels:
- Agreement: 0.667
- Macro precision: 0.716
- Macro recall: 0.551
- Macro F1: 0.584

These numbers are not independent validation. They must not be described as human-grounded classification accuracy or model performance.

## 2. News-augmented event model
The previously refreshed walk-forward Model C (news features) versus Model B (without news) comparison remains the correct model-level evidence. It does not show a consistent improvement from adding news features; at the 126-session horizon the ROC-AUC difference is negative and Brier score is worse. Keep Model C disabled in production pending better verified labels and evidence of incremental utility.

## 3. Promoter pledge and F&O ban inputs
- 50-stock universe audited.
- 43 promoter-pledge values match the source field for promoter shares.
- Six stocks are absent from the NSE reported-pledge export; absence is not proof of zero pledge.
- ICICIBANK promoter-share denominator is zero, so pledge/promoter ratio is undefined.
- F&O ban file has 2,175 rows and covers 2019-01-01 through 2026-11-04.
- The F&O data has no complete historical coverage before its first date; missing history must not be interpreted as zero ban frequency.

## 4. Circuit-frequency and official volume reconciliation
- The 266 zero-volume rows across 17 dates are identified and the `vsurge` feature treats non-positive volume as missing.
- Official daily bhavcopy reconciliation was not completed: the NSE archive hostname failed DNS resolution from this execution environment.
- No official daily price-band-hit archive was downloaded. Circuit frequency therefore cannot be rebuilt from primary records here.
- Do not rebuild/overwrite the vulnerability score using guessed circuit values.

Official NSE source pages:
- https://www.nseindia.com/all-reports
- https://www.nseindia.com/static/resources/historical-reports-capital-market-daily-monthly-archives

## 5. Vulnerability score and prospective outcomes
- Existing composite score is equal-weighted cross-sectional z-score of promoter pledge, F&O ban frequency and circuit frequency.
- Original circuit-frequency source is absent from supplied package; reproducibility is partial.
- Vulnerability score remains descriptive; predictive validity is not established.
- The outcome template has 150 rows (50 stocks × 3 horizons), all pending. No post-score-date future data was supplied.
- The 20-, 63- and 126-session outcome metrics cannot be calculated before future sessions occur.

## 6. Final research-validation disposition
| Workstream | Disposition |
|---|---|
| Assistant news review | Complete |
| 22 disagreement recommendations | Complete |
| 10 source-document follow-ups | Complete with alternate official evidence where needed |
| Independent human news approval | Pending |
| Canonical news classification metrics | Pending human labels |
| News Model C vs B walk-forward comparison | Complete; no consistent improvement |
| Pledge source audit | Complete with coverage caveats |
| F&O source audit | Complete with date-coverage caveat |
| NSE volume bhavcopy reconciliation | Complete after holiday correction (see addendum) |
| Circuit-frequency reconstruction | Complete for 248 true sessions (100% coverage) |
| Vulnerability score rebuild | Review build 43/50 (unattested, not applied); blocked by pledge provenance for 7 names and F&O completeness |
| Prospective vulnerability validation | Waiting for future observations |

## 7. Human review procedure
Open `results/news_classification_final_review_workbook_2026-11-05.xlsx`. For every row:
1. Open and read the underlying source announcement.
2. Enter the approved category in `human_final_category`.
3. Explain any disagreement in `human_review_note`.
4. Set `human_review_status` to `HUMAN_VERIFIED` only after actual human inspection.

Then run:
```powershell
python tools/import_news_assistant_review.py --workbook results/news_classification_final_review_workbook_2026-11-05.xlsx
python tools/news_sample_review.py --score results/news_classification_sample.csv
```

Only the second command's human-verified metrics should be used as final classification metrics.
