"""
Is the 'routine' share (about 79%) reasonable?   Manual-review sample of the news classification.

  python tools/news_sample_review.py                       # shows composition + writes results/news_classification_sample.csv
  python tools/news_sample_review.py --score reviewed.csv  # after you fill the 'reviewer_category' column, measure agreement

The routine share has two very different sources (column 'reason'):
  routine_label                            - NSE's own label is administrative (trading window, certificates, investor meets...): low risk
  generic_label_no_phrase_fallback_routine - label is generic ('Updates', 'Press Release'...) and NO specific event phrase was found: this is where
                                             real events could be hidden, so it is over-sampled for manual review
The sample is drawn with a fixed seed. Reviewer categories: earnings, management, mna, litigation, regulatory, credit_rating, fund_raise,
dividend_action, routine, other. Read-only with respect to the data; does not change any rule.
"""
import argparse
import glob
import json
import math
import os
import sys
from datetime import datetime

import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.join(ROOT, "src", "news"))
import news_features as nf  # noqa: E402

NEWS = os.environ.get("NEWS_CACHE", os.path.join(ROOT, "data", "raw", "news"))
OUT = os.environ.get("REVIEW_OUT", os.path.join(ROOT, "results"))
PLAN = {"generic_label_no_phrase_fallback_routine": 40, "routine_label": 15, "generic_label_body_phrase": 20, "specific_label": 20, "unmapped_label": 10}


def wilson(k, n, z=1.96):
    if n == 0:
        return (float("nan"),) * 2
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return c - h, c + h


def primary(r):
    cats = [c for c in nf.CATS if r[c] == 1]
    return cats[0] if cats else "other"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--score")
    a = ap.parse_args()
    if a.score:
        d = pd.read_csv(a.score)
        required = {"reviewer_category", "assigned", "reason", "reviewer_status"}
        missing = sorted(required - set(d.columns))
        if missing:
            raise SystemExit(f"Invalid review file; missing columns: {missing}")
        valid_cats = set(nf.CATS + ["other"])
        labels = d["reviewer_category"].fillna("").astype(str).str.strip().str.lower()
        status = d["reviewer_status"].fillna("").astype(str).str.strip().str.lower()
        reviewed = labels.ne("") & status.eq("human_verified")
        labelled_rows = int(labels.ne("").sum())
        pending_rows = int((~reviewed).sum())
        invalid = sorted(set(labels[reviewed]) - valid_cats)
        if invalid:
            raise SystemExit(f"Invalid reviewer_category values: {invalid}. Allowed: {sorted(valid_cats)}")
        d = d.loc[reviewed].copy()
        d["reviewer_category"] = labels[reviewed]
        d["assigned"] = d["assigned"].astype(str).str.strip().str.lower()
        d["agree"] = d["reviewer_category"] == d["assigned"]
        total_rows = len(pd.read_csv(a.score))
        print(f"reviewed rows: {len(d)} of {total_rows}\n")
        if d.empty:
            result = {"created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
                      "status": "not_started", "sample_rows": int(total_rows), "labelled_rows": labelled_rows,
                      "reviewed_rows": 0, "unreviewed_rows": int(total_rows),
                      "pending_confirmation_rows": pending_rows, "sample_accuracy": None,
                      "sample_macro_precision": None, "sample_macro_recall": None, "sample_macro_f1": None,
                      "per_class": {}, "confusion_matrix_counts": {}, "population_weighted_accuracy": None,
                      "population_weighted_per_class": None,
                      "interpretation_note": "Existing category entries were retained, but no rows were explicitly marked human_verified; no manual-review metrics are reported."}
            out = os.path.join(OUT, "news_classification_validation.json")
            os.makedirs(OUT, exist_ok=True)
            tmp = out + ".tmp"
            with open(tmp, "w", encoding="utf-8") as handle:
                json.dump(result, handle, indent=2)
            os.replace(tmp, out)
            pending = int((~(labels.ne("") & status.eq("human_verified"))).sum())
            print(f"No human-verified labels found. Existing reviewer_category values were preserved; {pending} rows remain pending confirmation. No manual-review metrics calculated. Report: {out}")
            return
        for reason, g in d.groupby("reason"):
            lo, hi = wilson(int(g.agree.sum()), len(g))
            print(f"{reason:44} agreement {g.agree.mean():.1%} ({int(g.agree.sum())}/{len(g)}, 95% CI {lo:.1%}-{hi:.1%})")
        fb = d[d.reason == "generic_label_no_phrase_fallback_routine"]
        if len(fb):
            miss = int((fb.reviewer_category != "routine").sum())
            lo, hi = wilson(miss, len(fb))
            print(f"\nFALLBACK-ROUTINE records the reviewer considers NON-routine: {miss}/{len(fb)} = {miss / len(fb):.1%} (95% CI {lo:.1%}-{hi:.1%})")

        categories = nf.CATS + ["other"]
        matrix = pd.DataFrame(0.0, index=categories, columns=categories)
        for _, row in d.iterrows():
            matrix.loc[row["reviewer_category"], row["assigned"]] += 1.0
        per_class = {}
        for cat in categories:
            tp = matrix.loc[cat, cat]
            precision = tp / matrix[cat].sum() if matrix[cat].sum() else 0.0
            recall = tp / matrix.loc[cat].sum() if matrix.loc[cat].sum() else 0.0
            f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
            per_class[cat] = {"precision": precision, "recall": recall, "f1": f1,
                              "support": int(matrix.loc[cat].sum())}
        macro = {m: sum(v[m] for v in per_class.values()) / len(per_class) for m in ("precision", "recall", "f1")}

        weighted_accuracy = None
        weighted_per_class = None
        if "population_share" in d.columns and len(d):
            group_n = d.groupby("reason")["reason"].transform("size")
            row_weights = pd.to_numeric(d["population_share"], errors="coerce") / group_n
            if row_weights.notna().all() and row_weights.sum() > 0:
                row_weights = row_weights / row_weights.sum()
                weighted_accuracy = float((row_weights * d["agree"].astype(float)).sum())
                wm = pd.DataFrame(0.0, index=categories, columns=categories)
                for (_, row), weight in zip(d.iterrows(), row_weights):
                    wm.loc[row["reviewer_category"], row["assigned"]] += float(weight)
                weighted_per_class = {}
                for cat in categories:
                    tp = wm.loc[cat, cat]
                    precision = tp / wm[cat].sum() if wm[cat].sum() else 0.0
                    recall = tp / wm.loc[cat].sum() if wm.loc[cat].sum() else 0.0
                    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
                    weighted_per_class[cat] = {"precision": precision, "recall": recall, "f1": f1}

        complete = len(d) == total_rows
        result = {
            "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "status": "complete" if complete else "partial",
            "sample_rows": total_rows, "labelled_rows": labelled_rows, "reviewed_rows": int(len(d)),
            "unreviewed_rows": int(total_rows - len(d)), "pending_confirmation_rows": pending_rows,
            "sample_accuracy": float(d["agree"].mean()) if len(d) else None,
            "sample_macro_precision": macro["precision"], "sample_macro_recall": macro["recall"], "sample_macro_f1": macro["f1"],
            "per_class": per_class, "confusion_matrix_counts": matrix.astype(int).to_dict(),
            "population_weighted_accuracy": weighted_accuracy,
            "population_weighted_per_class": weighted_per_class,
            "interpretation_note": "Metrics use only rows explicitly marked human_verified. Unweighted metrics describe this stratified review sample, not the full announcement population. Population-weighted metrics are estimates only when population_share is present and strata are correctly represented.",
        }
        out = os.path.join(OUT, "news_classification_validation.json")
        os.makedirs(OUT, exist_ok=True)
        tmp = out + ".tmp"
        with open(tmp, "w", encoding="utf-8") as handle:
            json.dump(result, handle, indent=2)
        os.replace(tmp, out)
        print(f"\nSample accuracy: {result['sample_accuracy'] if result['sample_accuracy'] is not None else 'n/a'}")
        print(f"Macro precision / recall / F1: {macro['precision']:.3f} / {macro['recall']:.3f} / {macro['f1']:.3f}")
        print(f"Population-weighted accuracy: {weighted_accuracy if weighted_accuracy is not None else 'unavailable'}")
        print(f"Validation report: {out} (status: {result['status']})")
        if not complete:
            print("Review is incomplete; these are interim metrics, not final validation results.")
        return
    files = [f for f in glob.glob(os.path.join(NEWS, "*.json")) if not os.path.basename(f).startswith("_")]
    df = nf.classify(nf.normalize_records(files))
    df["assigned"] = df.apply(primary, axis=1)
    comp = df["reason"].value_counts(normalize=True).mul(100).round(1)
    print("\nWHERE THE ROUTINE SHARE COMES FROM (% of all records):")
    print(pd.DataFrame({"records": df["reason"].value_counts(), "% of all": comp, "% routine within": df.groupby("reason")["routine"].mean().mul(100).round(0)}).to_string())
    print(f"\noverall routine share: {df.routine.mean():.1%}")
    gen = df[df.reason == "generic_label_no_phrase_fallback_routine"]
    print("\nlabels feeding the fallback-routine group (top 10):\n" + gen["desc"].value_counts().head(10).to_string())
    parts = []
    for reason, n in PLAN.items():
        g = df[df.reason == reason]
        if len(g):
            parts.append(g.sample(min(n, len(g)), random_state=42))
    S = pd.concat(parts)
    S["assigned"] = S.apply(primary, axis=1)
    S["body_snippet"] = S["body_nb"].str.replace(r"\s+", " ", regex=True).str.slice(0, 220)
    population_share = df["reason"].value_counts(normalize=True).to_dict()
    S["population_share"] = S["reason"].map(population_share)
    S = S[["ticker", "ts", "desc", "body_snippet", "reason", "assigned", "population_share"]].assign(reviewer_category="", reviewer_note="", reviewer_status="pending_confirmation")
    os.makedirs(OUT, exist_ok=True)
    p = os.path.join(OUT, "news_classification_sample.csv")
    S.to_csv(p, index=False)
    pd.set_option("display.width", 250, "display.max_colwidth", 95)
    print(f"\n{len(S)} sampled records saved to {p}. check each 'reviewer_category', set 'reviewer_status' to 'human_verified' only after checking the source announcement, then run with --score. Preview (fallback-routine group):\n")
    print(S[S.reason == "generic_label_no_phrase_fallback_routine"][["ticker", "desc", "body_snippet"]].head(15).to_string(index=False))


if __name__ == "__main__":
    main()
