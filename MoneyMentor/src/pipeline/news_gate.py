"""Single source of truth for the Model C (news) gate, used by run_asof.py, the dashboard and tools/check_pipeline.py."""
import os

import pandas as pd


def gate_detail(res_dir, horizons):
    """Per task: use Model C only if the 95% block-bootstrap CI of its improvement over Model B (same news-covered rows) excludes zero
    in the favourable direction (volatility: QLIKE difference; events: Brier difference). Not-evaluated tasks never use news."""
    det = {}
    vc = os.path.join(res_dir, "vol_model_comparisons_masked_news.csv")
    vol = pd.read_csv(vc) if os.path.exists(vc) else None
    for name in horizons:
        x = None if vol is None else vol[(vol.horizon == name) & (vol.comparison == "C_HAR_ols - B_HAR_ols")]
        det[f"vol_{name}"] = _entry(x, "dQLIKE", "QLIKE C minus B (negative = news better)")
    for name in horizons:
        f = os.path.join(res_dir, f"event_model_comparisons_{name}_news.csv")
        x = None
        if os.path.exists(f):
            d = pd.read_csv(f)
            x = d[(d.comparison == "C_logit - B_logit") & (d.metric == "Brier")]
        det[f"event_{name}"] = _entry(x, "diff", "Brier C minus B (negative = news better)")
    return det


def _entry(x, col, metric):
    if x is None or not len(x):
        return {"use_model_c": False, "reason": "not evaluated (no news comparison file/row)"}
    r = x.iloc[0]
    return {"use_model_c": bool(r["CI_hi"] < 0), "metric": metric, "diff": float(r[col]), "ci95": [float(r["CI_lo"]), float(r["CI_hi"])],
            "result": "news better" if r["CI_hi"] < 0 else ("news worse" if r["CI_lo"] > 0 else "no reliable difference")}
