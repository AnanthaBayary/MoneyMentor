"""Import explicit human decisions from the Excel news review workbook.

Usage:
    python tools/import_news_review_workbook.py
    python tools/import_news_review_workbook.py --workbook results/news_classification_review_workbook.xlsx

Only rows with review_decision=accept_existing, accept_audit_recommendation,
or custom are imported. Rows marked needs_source_check or left blank remain
pending. Original reviewer_note is preserved; optional final_review_note is
appended to it. A timestamped backup is created before the CSV is changed.
"""
from __future__ import annotations

import argparse
import os
import shutil
from datetime import datetime

import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DEFAULT_WORKBOOK = os.path.join(ROOT, "results", "news_classification_review_workbook.xlsx")
DEFAULT_CSV = os.path.join(ROOT, "results", "news_classification_sample.csv")
VALID_CATEGORIES = {
    "routine", "earnings", "management", "mna", "regulatory", "fund_raise",
    "dividend_action", "credit_rating", "litigation", "other",
}
FINAL_DECISIONS = {"accept_existing", "accept_audit_recommendation", "custom"}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--workbook", default=DEFAULT_WORKBOOK)
    ap.add_argument("--csv", default=DEFAULT_CSV)
    args = ap.parse_args()
    if not os.path.exists(args.workbook) or not os.path.exists(args.csv):
        raise SystemExit("Review workbook or source CSV not found.")

    wb = pd.read_excel(args.workbook, sheet_name="News Review", dtype=str).fillna("")
    source = pd.read_csv(args.csv, dtype=str).fillna("")
    required = {"sample_row", "ticker", "reviewer_category", "audit_recommended_category",
                "review_decision", "final_human_category", "final_review_note"}
    if not required.issubset(wb.columns):
        raise SystemExit(f"Workbook missing columns: {sorted(required - set(wb.columns))}")
    if len(wb) != len(source) or wb["sample_row"].tolist() != [str(i) for i in range(1, len(source) + 1)]:
        raise SystemExit("Workbook row order/count does not match the source CSV. No changes made.")

    updated = source.copy()
    imported = []
    pending = []
    for i, row in wb.iterrows():
        decision = str(row["review_decision"]).strip().lower()
        if not decision or decision == "needs_source_check":
            pending.append(i + 1)
            continue
        if decision not in FINAL_DECISIONS:
            raise SystemExit(f"Row {i+1}: invalid review_decision {decision!r}")
        if decision == "accept_existing":
            category = str(row["reviewer_category"]).strip().lower()
        elif decision == "accept_audit_recommendation":
            category = str(row["audit_recommended_category"]).strip().lower()
        else:
            category = str(row["final_human_category"]).strip().lower()
        if category not in VALID_CATEGORIES:
            raise SystemExit(f"Row {i+1}: final category {category!r} is invalid")
        updated.loc[i, "reviewer_category"] = category
        updated.loc[i, "reviewer_status"] = "human_verified"
        note = str(row.get("final_review_note", "")).strip()
        if note:
            old = str(updated.loc[i, "reviewer_note"]).strip()
            updated.loc[i, "reviewer_note"] = (old + " | Human review: " + note).strip(" |")
        imported.append(i + 1)

    if not imported:
        raise SystemExit("No explicit human decisions found. CSV was not changed.")
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup = args.csv + f".backup_{stamp}"
    shutil.copy2(args.csv, backup)
    updated.to_csv(args.csv, index=False)
    print(f"Imported {len(imported)} human decisions into {os.path.relpath(args.csv, ROOT)}")
    print(f"Pending rows: {len(pending)}")
    print(f"Backup: {os.path.relpath(backup, ROOT)}")
    print("Next: python tools/news_sample_review.py --score")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
