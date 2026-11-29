"""Import only explicit human decisions from Assistant Review workbook.

After a reviewer has opened the linked NSE source and filled human_final_category,
human_review_note, and human_review_status=HUMAN_VERIFIED:

  python tools/import_news_assistant_review.py
  python tools/news_sample_review.py --score

Assistant recommendations are never imported automatically. A timestamped backup
of the sample CSV is created before any update.
"""
from __future__ import annotations
import argparse, shutil
from datetime import datetime
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
VALID = {"routine", "earnings", "management", "mna", "regulatory", "fund_raise", "dividend_action", "credit_rating", "litigation", "other"}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--workbook", default=str(ROOT / "results" / "news_assistant_review_recommendations.xlsx"))
    ap.add_argument("--csv", default=str(ROOT / "results" / "news_classification_sample.csv"))
    a = ap.parse_args()
    workbook, csv_path = Path(a.workbook), Path(a.csv)
    if not workbook.exists() or not csv_path.exists(): raise SystemExit("Workbook or review sample CSV not found.")
    review = pd.read_excel(workbook, sheet_name="Assistant Review", dtype=str).fillna("")
    source = pd.read_csv(csv_path, dtype=str).fillna("")
    required = {"sample_row", "ticker", "timestamp", "human_final_category", "human_review_note", "human_review_status"}
    missing = sorted(required - set(review.columns))
    if missing: raise SystemExit(f"Assistant Review sheet missing columns: {missing}")
    if len(review) != len(source): raise SystemExit("Review row count does not match source sample; no changes made.")
    if review.ticker.str.upper().tolist() != source.ticker.str.upper().tolist(): raise SystemExit("Ticker order mismatch; no changes made.")
    imported, pending = [], []
    updated = source.copy()
    for i, r in review.iterrows():
        status = r.human_review_status.strip().upper()
        if status != "HUMAN_VERIFIED":
            pending.append(i + 1); continue
        category = r.human_final_category.strip().lower()
        if category not in VALID: raise SystemExit(f"Row {i+1}: invalid final category {category!r}")
        updated.loc[i, "reviewer_category"] = category
        updated.loc[i, "reviewer_status"] = "human_verified"
        note = r.human_review_note.strip()
        if note:
            old = updated.loc[i, "reviewer_note"].strip()
            updated.loc[i, "reviewer_note"] = (old + " | Human review: " + note).strip(" |")
        imported.append(i + 1)
    if not imported: raise SystemExit("No rows explicitly marked HUMAN_VERIFIED; source CSV unchanged.")
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup = csv_path.with_name(csv_path.name + f".backup_{stamp}")
    shutil.copy2(csv_path, backup)
    updated.to_csv(csv_path, index=False)
    print(f"Imported {len(imported)} human-verified decisions; {len(pending)} rows remain pending.")
    print(f"Backup: {backup}")
    print("Next: python tools/news_sample_review.py --score")
    return 0

if __name__ == "__main__": raise SystemExit(main())
