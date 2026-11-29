"""Validate curated research inputs without requiring historical index membership.

The study uses a fixed current-constituent universe. Historical membership
reconstruction is not a release prerequisite. Existing news labels are retained,
but count as human-reviewed only when reviewer_status is human_verified.
"""
import json
import os
from datetime import datetime
import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

def check_csv(path, required):
    if not os.path.exists(path):
        return {"status": "missing", "path": os.path.relpath(path, ROOT)}
    try:
        frame = pd.read_csv(path)
    except (OSError, ValueError, pd.errors.ParserError) as exc:
        return {"status": "invalid", "error": f"{type(exc).__name__}: {exc}"}
    missing = sorted(set(required) - set(frame.columns))
    if missing:
        return {"status": "invalid", "missing_columns": missing}
    if frame.empty:
        return {"status": "empty"}
    return {"status": "ready", "rows": int(len(frame))}

def validate_outcomes(path):
    basic = check_csv(path, ("ticker", "score_date", "horizon_days", "outcome_date", "outcome", "source", "review_status"))
    if basic["status"] != "ready":
        return basic
    frame = pd.read_csv(path).fillna("")
    frame["ticker"] = frame["ticker"].astype(str).str.strip().str.upper()
    frame["score_date_parsed"] = pd.to_datetime(frame["score_date"], errors="coerce")
    frame["outcome_date_parsed"] = pd.to_datetime(frame["outcome_date"], errors="coerce")
    frame["horizon_days_parsed"] = pd.to_numeric(frame["horizon_days"], errors="coerce")
    frame["outcome_parsed"] = pd.to_numeric(frame["outcome"], errors="coerce")
    frame["review_status_norm"] = frame["review_status"].astype(str).str.strip().str.lower()
    pending = (frame["review_status_norm"].isin({"", "pending", "pending_future_data"}) |
               frame["outcome_date_parsed"].isna() | frame["outcome_parsed"].isna())
    invalid = []
    if frame["ticker"].eq("").any(): invalid.append("blank ticker values")
    if frame["score_date_parsed"].isna().any(): invalid.append("score_date contains missing or invalid dates")
    if not frame["horizon_days_parsed"].dropna().isin([20, 63, 126]).all(): invalid.append("horizon_days must be 20, 63 or 126")
    if frame["horizon_days_parsed"].isna().any(): invalid.append("horizon_days contains missing/non-numeric values")
    if frame.duplicated(["ticker", "score_date", "horizon_days"]).any(): invalid.append("duplicate ticker/score_date/horizon rows")
    if ((frame["source"].astype(str).str.strip().eq("")) & ~pending).any(): invalid.append("source must identify the verified outcome source for completed rows")
    if not frame.loc[~pending, "outcome_parsed"].isin([0, 1]).all(): invalid.append("outcome must be binary 0/1")
    if (frame.loc[~pending, "outcome_date_parsed"] <= frame.loc[~pending, "score_date_parsed"]).any(): invalid.append("outcome_date must be after score_date")
    expected_pairs = {(str(t).strip().upper(), h) for t in pd.read_csv(os.path.join(ROOT, "data", "reference", "nifty50_constituents.csv"))["Symbol"] for h in (20, 63, 126)}
    actual_pairs = set(zip(frame["ticker"], frame["horizon_days_parsed"].fillna(-1).astype(int)))
    if actual_pairs != expected_pairs:
        invalid.append(f"ticker/horizon coverage mismatch: missing={len(expected_pairs-actual_pairs)}, extra={len(actual_pairs-expected_pairs)}")
    if invalid:
        status = "invalid"
    elif pending.any():
        status = "incomplete"
    else:
        status = "ready"
    return {"status": status, "path": os.path.relpath(path, ROOT), "rows": int(len(frame)),
            "completed_rows": int((~pending).sum()), "pending_rows": int(pending.sum()), "errors": invalid,
            "note": "Pending future windows are incomplete, not invalid. Predictive metrics require a complete, sourced 50-stock x 3-horizon panel."}

def validate_news(path):
    basic = check_csv(path, ("assigned", "reviewer_category", "reviewer_status"))
    if basic["status"] != "ready": return basic
    frame = pd.read_csv(path).fillna("")
    allowed = {"earnings", "management", "mna", "litigation", "regulatory", "credit_rating", "fund_raise", "dividend_action", "routine", "other"}
    labels = frame["reviewer_category"].astype(str).str.strip().str.lower()
    status = frame["reviewer_status"].astype(str).str.strip().str.lower()
    invalid = sorted(set(labels[labels.ne("")]) - allowed)
    verified = status.eq("human_verified") & labels.ne("") & ~labels.isin(invalid)
    return {"status": "ready" if len(frame) and bool(verified.all()) else "incomplete",
            "rows": int(len(frame)), "labelled_rows": int(labels.ne("").sum()),
            "human_verified_rows": int(verified.sum()), "pending_confirmation_rows": int((~verified).sum()),
            "invalid_labels": invalid,
            "note": "Existing reviewer_category values are preserved. Only rows explicitly marked human_verified count as manual review."}

def main():
    outcomes = validate_outcomes(os.path.join(ROOT, "results", "vulnerability_outcomes.csv"))
    news = validate_news(os.path.join(ROOT, "results", "news_classification_sample.csv"))
    report = {
        "checked_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "research_universe": "Fixed current Nifty 50 constituent universe; historical membership reconstruction is not required.",
        "news_labels": news,
        "vulnerability_outcomes": outcomes,
        "all_inputs_ready": news.get("status") == "ready" and outcomes.get("status") == "ready",
        "next_steps": [],
    }
    if news.get("status") != "ready": report["next_steps"].append("Review each retained reviewer_category against the source announcement; set reviewer_status to human_verified only after checking that row, then run tools/news_sample_review.py --score results/news_classification_sample.csv.")
    if outcomes.get("status") != "ready": report["next_steps"].append("After future 20/63/126-session windows have elapsed, refresh prices and run tools/build_vulnerability_outcomes.py followed by tools/validate_vulnerability_outcomes.py. Do not fill future values before the windows exist.")
    target = os.path.join(ROOT, "results", "research_input_validation.json")
    tmp = target + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f: json.dump(report, f, indent=2)
    os.replace(tmp, target)
    print(json.dumps(report, indent=2))
    return 0 if report["all_inputs_ready"] else 2

if __name__ == "__main__":
    raise SystemExit(main())
