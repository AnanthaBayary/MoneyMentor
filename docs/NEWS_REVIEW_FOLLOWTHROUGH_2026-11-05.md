# News review follow-through – 5 November 2026

## Status
- 22/22 flagged disagreements have an assistant adjudication recommendation.
- 21/22 disagreement recommendations have sufficient metadata or inspected source evidence for a reasoned provisional category; row 34 remains broad `other` pending its attachment.
- 8/10 source-document follow-ups inspected using official NSE attachments, SEC filing or company-hosted official filing.
- Two source attachments could not be retrieved: sample row 17 (SBILIFE) and row 34 (ICICIBANK).
- No record is marked `HUMAN_VERIFIED`.

## Key source findings
- Row 11 ICICIBANK: SEC Form 6-K confirms an investment agreement for up to 15% equity in IDRCL; recommended category `mna`.
- Row 18 HDFCLIFE: official HDFC Life filing confirms GST order and appeal; recommended category `regulatory`.
- Row 24 ITC: quarterly financial-results media statement; `earnings`.
- Row 25 RELIANCE: SEBI administrative warning under PIT Regulations; `regulatory`.
- Row 31 KOTAKBANK: clarification concerning SEBI show-cause notice to a group entity; `regulatory` (not a final order against the bank).
- Row 40 DRREDDY: US FDA inspection classified VAI; `regulatory`.
- Row 69 JSWSTEEL: subsidiary buyback/tendering of existing shares; `other`.
- Row 99 INDIGO: ITAT allowed tax appeal and remitted matter to CIT(A); `litigation`.

## News event-model comparison
Model C (news-augmented) did not show a consistent improvement over Model B (non-news model):
   horizon        comparison  metric  difference    ci_low   ci_high
 short_20d C_logit - B_logit ROC_AUC   -0.010400 -0.025410  0.004923
 short_20d C_logit - B_logit   Brier    0.003136  0.001459  0.005076
medium_63d C_logit - B_logit ROC_AUC   -0.019612 -0.043230  0.010480
medium_63d C_logit - B_logit   Brier    0.011879 -0.000541  0.022897
 long_126d C_logit - B_logit ROC_AUC   -0.033503 -0.055449 -0.004722
 long_126d C_logit - B_logit   Brier    0.012147  0.005152  0.021482

The comparison files are inherited from the latest completed walk-forward model refresh. News-label adjudication does not retroactively alter the feature set or its predictions; the 105-record classification review is a separate validation track.

## Provisional classifier-label consistency
Assistant-reference diagnostic: agreement=0.680, macro precision=0.719, macro recall=0.604, macro F1=0.622 over 103 rows after excluding source-pending rows 17 and 34.
These are NOT final metrics. Assistant-generated labels are not independent ground truth.

## Required human approval
The reviewer must open the source announcement and fill `human_final_category`, `human_review_note`, and `human_review_status=HUMAN_VERIFIED` in the workbook. The importer intentionally refuses to import assistant-only recommendations.

After reviewer approval:
```powershell
python tools/import_news_assistant_review.py --workbook results/news_classification_final_review_workbook_2026-11-05.xlsx
python tools/news_sample_review.py --score results/news_classification_sample.csv
```
