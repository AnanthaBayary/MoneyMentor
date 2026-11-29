"""Report research-data prerequisites without inventing missing evidence.

Run from the project root:
    python tools/research_readiness_check.py

This checks manually confirmed news labels, future vulnerability outcomes, and
evaluation freshness. The project uses a fixed current-constituent universe;
historical membership reconstruction is not a readiness prerequisite.
"""
import json
import os
import sys
from datetime import datetime

import pandas as pd
from validate_research_inputs import validate_outcomes

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
RESULTS = os.path.join(ROOT, "results")


def path(*parts):
    return os.path.join(ROOT, *parts)


def main():
    checks = []
    outcome_path = path("results", "vulnerability_outcomes.csv")
    outcome_check = validate_outcomes(outcome_path)
    checks.append({
        "name": "vulnerability_future_outcomes",
        "status": outcome_check.get("status", "missing"),
        "path": os.path.relpath(outcome_path, ROOT),
        "detail": outcome_check.get("errors", []),
        "action": "Supply verified post-score outcomes before validating the vulnerability score.",
    })

    review_path = path("results", "news_classification_sample.csv")
    scored_path = path("results", "news_classification_validation.json")
    reviewed = False
    review_detail = {}
    if os.path.exists(review_path):
        try:
            frame = pd.read_csv(review_path)
            labels = frame.get("reviewer_category", pd.Series(dtype="string")).fillna("").astype(str).str.strip()
            statuses = frame.get("reviewer_status", pd.Series(dtype="string")).fillna("").astype(str).str.strip().str.lower()
            labelled = int(labels.ne("").sum())
            verified = int((statuses.eq("human_verified") & labels.ne("")).sum())
            score = json.load(open(scored_path, encoding="utf-8")) if os.path.exists(scored_path) else {}
            reviewed = len(frame) > 0 and verified == len(frame) and score.get("status") == "complete"
            review_detail = {"rows": int(len(frame)), "labelled_rows": labelled, "human_verified_rows": verified,
                             "pending_confirmation_rows": int(len(frame) - verified),
                             "scoring_status": score.get("status", "not_scored")}
        except (OSError, ValueError, pd.errors.ParserError):
            reviewed = False
    checks.append({
        "name": "labelled_news_review",
        "status": "ready" if reviewed else "incomplete",
        "path": os.path.relpath(review_path, ROOT),
        "detail": review_detail,
        "action": "Verify each retained reviewer_category against the original announcement, set reviewer_status=human_verified only after checking it, then run tools/news_sample_review.py --score.",
    })

    metadata_path = path("results", "asof_metadata.json")
    metadata = {}
    if os.path.exists(metadata_path):
        try:
            metadata = json.load(open(metadata_path, encoding="utf-8"))
        except (OSError, ValueError):
            pass
    asof = metadata.get("asof_price_date")
    eval_dates = metadata.get("evaluation_data_end", {})
    freshness = {}
    stale = False
    price_path = path("data", "processed", "prices_wide.csv")
    try:
        price_dates = pd.DatetimeIndex(pd.to_datetime(pd.read_csv(price_path, usecols=["Date"])["Date"], errors="coerce").dropna().unique()).sort_values()
    except (OSError, ValueError, KeyError, pd.errors.ParserError):
        price_dates = pd.DatetimeIndex([])
    horizons = {"short_20d": 20, "medium_63d": 63, "long_126d": 126}
    for key, value in eval_dates.items():
        horizon = next((h for label, h in horizons.items() if label in key), None)
        if horizon is None or not value or len(price_dates) <= horizon:
            freshness[key] = {"status": "unknown", "evaluation_data_end": value}
            stale = True
            continue
        expected_idx = len(price_dates) - 1 - horizon
        expected = price_dates[expected_idx]
        actual = pd.Timestamp(value)
        actual_idx = int(price_dates.searchsorted(actual, side="right") - 1)
        lag = expected_idx - actual_idx
        state = "ready" if 0 <= lag <= 10 else ("ahead_of_eligible_cutoff" if lag < 0 else "stale")
        freshness[key] = {"status": state, "evaluation_data_end": value,
                          "latest_eligible_target_end": expected.date().isoformat(), "lag_trading_sessions": lag}
        stale = stale or state != "ready"
    checks.append({
        "name": "evaluation_freshness",
        "status": "stale" if stale else ("ready" if eval_dates else "missing"),
        "live_price_date": asof,
        "evaluation_data_end": eval_dates,
        "horizon_aware_check": freshness,
        "action": "Rerun walk-forward experiments if any evaluation horizon is more than 10 eligible trading sessions behind its horizon-adjusted cutoff." if stale else "",
    })

    report = {
        "checked_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "research_universe": "Fixed current Nifty 50 constituent universe; historical membership reconstruction is not required.",
        "checks": checks,
        "ready_for_research_claims": all(c["status"] == "ready" for c in checks),
    }
    target = path("results", "research_readiness_report.json")
    temporary = target + ".tmp"
    with open(temporary, "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2)
    os.replace(temporary, target)
    print(json.dumps(report, indent=2))
    return 0 if report["ready_for_research_claims"] else 2


if __name__ == "__main__":
    sys.exit(main())
