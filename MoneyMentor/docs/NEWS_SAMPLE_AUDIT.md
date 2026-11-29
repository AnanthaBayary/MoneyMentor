# Audit of the 105-record NSE announcement review sample

## What was checked

The 105 rows in `results/news_classification_sample.csv` were joined to the original NSE announcement JSON records in `data/raw/news/` using ticker and announcement/dissemination timestamp. All **105 of 105** sample rows matched a raw record. The separate file `results/news_classification_audit.csv` contains the full NSE description, attachment text, attachment URL, sequence ID, the existing category/note fields, and an independent suggested category with rationale and confidence.

## Preserve the existing review fields

The audit process does not alter `reviewer_category`, `reviewer_note`, or `reviewer_status` in the original 105-row review sheet. It does not mark any row `human_verified`. The audit recommendation columns are a separate assistant-generated review aid, not a gold-standard label and not a substitute for a person's confirmation of the original attachment.

## Main audit finding

The independent source-text audit produced **22 category disagreements** with the existing `reviewer_category` values. The row numbers are recorded in `results/news_classification_audit_summary.json` and the full explanations are in `results/news_classification_audit.csv`. Frequent issues to inspect include:

- Generic Regulation 30 descriptions that do not identify the underlying event (do not automatically classify the legal reference itself as `regulatory`).
- Investor-meeting notices, debt interest-payment confirmations and routine debenture disclosures that should not be treated as fundraising merely because they mention investors or debt.
- ESG ratings, which are not credit ratings.
- Operational events such as capacity expansion, commercial operation dates, product launches and customer contracts, for which the current taxonomy has no dedicated category and `other` may be more accurate.

Some categories remain ambiguous because the sample's NSE description is generic or the attachment body is not represented in the raw metadata. Those rows are assigned lower confidence and must be checked against the attachment PDF before final confirmation.

## Metrics

No classification accuracy, precision, recall or F1 is reported from this audit. The recommendations are produced by an assistant reviewing the available raw NSE text; they are not independent human ground truth. Once a person checks a row against the original attachment, they may update `reviewer_category`/`reviewer_note`, set `reviewer_status` to `human_verified`, and run:

```powershell
python tools/news_sample_review.py --score results/news_classification_sample.csv
```

The scoring script reports sample agreement and class metrics only after the review status/labels have been checked. Because the 105 rows are stratified, unweighted metrics describe the sample, not the entire announcement population; any population-weighted estimate also depends on correct stratum shares.

## Rebuild the audit

```powershell
python tools/build_news_audit.py
```

This recreates the separate source-backed audit files and does not modify the original review sheet.
