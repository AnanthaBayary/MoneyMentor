# 105-record NSE announcement review guide

## Purpose and status

The fixed-seed review sample contains 105 NSE announcements. All 105 rows are
matched to the raw NSE announcement cache. The original `reviewer_category`
and `reviewer_note` fields are retained. The independent `audit_recommended_category`
field is an assistant-generated recommendation, not a human label or gold
standard. No classification accuracy, precision, recall or F1 is claimed until
a person checks the original announcement and marks the row as verified.

The current audit identifies 22 differences between the retained reviewer
category and the assistant recommendation. These are review priorities, not
proof that either label is wrong.

## Review workbook

Open `results/news_classification_review_workbook.xlsx` in Excel. Each row
includes the ticker, timestamp, NSE description/text, source attachment URL,
retained category/note, and separate audit recommendation/rationale.

For each row, use `review_decision`:

- `accept_existing`: confirm the retained `reviewer_category` after checking
  the source announcement.
- `accept_audit_recommendation`: use the assistant recommendation after
  checking the source announcement.
- `custom`: enter a valid category in `final_human_category`.
- `needs_source_check`: leave pending until the source is available/clear.

Valid categories: `routine`, `earnings`, `management`, `mna`, `regulatory`,
`fund_raise`, `dividend_action`, `credit_rating`, `litigation`, `other`.

Use `final_review_note` for the human review rationale. Do not mark a row
verified merely because the assistant recommendation looks plausible.

## Import and score

After reviewing rows, run:

```powershell
python tools/import_news_review_workbook.py
python tools/news_sample_review.py --score
python tools/validate_research_inputs.py
python tools/research_readiness_check.py
```

The import utility only imports explicit final decisions, sets
`reviewer_status=human_verified` for those rows, preserves the existing note,
and creates a timestamped backup of the original CSV. Blank or
`needs_source_check` rows remain pending. The scoring script uses only rows
marked `human_verified`.

## Interpretation

The sample was stratified from the announcement population. Report the
result as agreement with the human-reviewed labels on this sample. Do not
present it as universal accuracy across all NSE announcements. If a source
attachment cannot be accessed, mark `needs_source_check` and report the
reduced reviewed sample size.


## Assistant-prepared review workbook (05-Nov-2026)

Use `results/news_assistant_review_recommendations.xlsx` for the final human pass. It includes assistant adjudication recommendations for all 105 rows. The first audit flagged 22 disagreements; after the adjudication pass, one recommendation was returned to the original category and 21 rows remain different from the original `reviewer_category`. Ten rows are flagged for direct source-document inspection; two additional PDFs were spot-checked during preparation but still require reviewer confirmation. All 105 rows are deliberately `PENDING_HUMAN_REVIEW`.

After reading each linked NSE source attachment, fill `human_final_category` and `human_review_note`, then set `human_review_status` to `HUMAN_VERIFIED`. Run:

```powershell
python tools/import_news_assistant_review.py
python tools/news_sample_review.py --score
```

The importer ignores every row not explicitly marked `HUMAN_VERIFIED`, validates the final category, and creates a timestamped backup before updating the review sample. Never mark a row verified solely because the assistant recommendation appears plausible.
