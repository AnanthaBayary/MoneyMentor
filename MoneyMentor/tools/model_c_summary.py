"""
Did news help?   python tools/model_c_summary.py
Reads the Model C (news) evaluation written by:
   python run_all.py --steps vol,events --news data/processed/news_daily_features.csv --test-start 2022
and prints, per task and horizon, Model A vs B vs C with 95% block-bootstrap CIs and a plain verdict. Read-only.
Verdict rule (same as the live pipeline's gate): C is 'supported' only if its improvement over B has a CI that excludes zero.
"""
import os
import sys

import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
RES = os.environ.get("RESULTS_DIR", os.path.join(ROOT, "results"))
H = ["short_20d", "medium_63d", "long_126d"]


def verdict(diff, lo, hi, lower_is_better=True):
    better = (hi < 0) if lower_is_better else (lo > 0)
    worse = (lo > 0) if lower_is_better else (hi < 0)
    return "IMPROVEMENT supported" if better else ("WORSE (supported)" if worse else "no reliable difference")


def main():
    vr, vc = os.path.join(RES, "vol_baseline_results_masked_news.csv"), os.path.join(RES, "vol_model_comparisons_masked_news.csv")
    if not (os.path.exists(vr) and os.path.exists(vc)):
        sys.exit("No Model C volatility results yet. Run the evaluation command shown at the top of this file.")
    res, cmp_ = pd.read_csv(vr), pd.read_csv(vc)
    print("=== VOLATILITY (QLIKE, lower is better) - news-covered rows, same sample for every model ===")
    print(f"test rows per horizon: {res.groupby('horizon').n.first().to_dict()}")
    t = res[res.model.isin(["persist", "A_HAR_ols", "B_HAR_ols", "C_HAR_ols"])].pivot(index="model", columns="horizon", values="QLIKE")
    print(t[[h for h in H if h in t]].round(3).to_string())
    summary = {}
    for h in H:
        for a, b in (("B_HAR_ols", "A_HAR_ols"), ("C_HAR_ols", "B_HAR_ols")):
            x = cmp_[(cmp_.horizon == h) & (cmp_.comparison == f"{a} - {b}")]
            if len(x):
                r = x.iloc[0]
                v = verdict(r.dQLIKE, r.CI_lo, r.CI_hi)
                print(f"  {h:11} {a[0]} vs {b[0]}: dQLIKE {r.dQLIKE:+.3f} (95% CI {r.CI_lo:+.3f}, {r.CI_hi:+.3f})  -> {v}")
                if a[0] == "C":
                    summary[("vol", h)] = v
    print("\n=== EXTREME-EVENT PROBABILITY (Brier lower is better, AUC higher is better) ===")
    for h in H:
        rf, cf = os.path.join(RES, f"event_model_results_{h}_news.csv"), os.path.join(RES, f"event_model_comparisons_{h}_news.csv")
        if not (os.path.exists(rf) and os.path.exists(cf)):
            print(f"  {h}: not evaluated yet")
            continue
        r, c = pd.read_csv(rf), pd.read_csv(cf)
        print(f"  {h} (n={int(r.n.iloc[0])}, event rate {r.event_rate.iloc[0]:.0%}): " +
              "; ".join(f"{m} AUC {r.set_index('model').loc[m, 'ROC_AUC']:.3f} Brier {r.set_index('model').loc[m, 'Brier']:.3f}"
                        for m in ("A_logit", "B_logit", "C_logit") if m in set(r.model)))
        for comp in ("B_logit - A_logit", "C_logit - B_logit"):
            for metric, low in (("Brier", True), ("ROC_AUC", False)):
                x = c[(c.comparison == comp) & (c.metric == metric)]
                if len(x):
                    q = x.iloc[0]
                    v = verdict(q["diff"], q.CI_lo, q.CI_hi, low)
                    print(f"      {comp:18} {metric:8} {q['diff']:+.3f} (CI {q.CI_lo:+.3f}, {q.CI_hi:+.3f}) -> {v}")
                    if comp.startswith("C") and metric == "Brier":
                        summary[("event", h)] = v
    print("\n=== WHAT THE LIVE PIPELINE WILL DO ===")
    for (k, h), v in summary.items():
        print(f"  {k:5} {h:11}: " + ("uses Model C (news) for stocks with news coverage" if v.startswith("IMPROVEMENT") else "keeps Model A/B (news not shown to help)"))
    if not any(v.startswith("IMPROVEMENT") for v in summary.values()):
        print("\nHONEST CONCLUSION: on this data, news features did not give a statistically supported improvement. Report this as a result.")


if __name__ == "__main__":
    main()
