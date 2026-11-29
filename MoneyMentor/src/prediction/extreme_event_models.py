"""
Step 3: Extreme-event probability forecasting - baseline, Model A and Model B.

Run from the project root:
    python src/prediction/extreme_event_models.py

EVENT   : within the next h trading days, at least one daily |return| exceeds
          K_SIGMA x the stock's own trailing 252-day daily std (threshold known at t).
          Relative threshold => comparable across calm and volatile stocks.
HORIZONS: 20 / 63 / 126 trading days.  SAMPLING: every 5 trading days per stock.
SPLITS  : expanding walk-forward, refit yearly from TEST_START, with PURGING
          (training target windows must end before the test period starts).
MODELS  : base_rate (stock's trailing event frequency, no learning)
          A_logit / A_RF  : market-only features
          B_logit / B_RF  : A + price/volume-derived company-risk features
          (drawdown, volume surge, intraday range, beta, idiosyncratic share)
NOT USED: promoter pledge (single 2026 snapshot -> would leak the future) and the
          F&O ban list (only 2 universe stocks ever appear; see AUDIT_FINDINGS.md).
METRICS : ROC-AUC, PR-AUC, Brier, ECE (calibration) + circular block-bootstrap CIs
          for the AUC / Brier differences between models.
Dependencies: numpy, pandas, scikit-learn
"""
import os
import warnings

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
from sklearn.preprocessing import StandardScaler

warnings.filterwarnings("ignore")
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
RAW = os.path.join(ROOT, "data", "raw")
OUT = os.path.join(ROOT, "results")
HORIZONS = {"short_20d": 20, "medium_63d": 63, "long_126d": 126}
STEP, TEST_START, K_SIGMA, SEED = 5, 2020, 3.0, 42


import sys
sys.path.insert(0, HERE)
from company_features import load_ohlcv, company_frames, SUSPECTS, log_returns  # noqa: E402


def build(h, news=None, latest=False):
    d, close = load_ohlcv()
    r = log_returns(close)
    for s, dt in SUSPECTS:
        r.loc[pd.Timestamp(dt), s] = np.nan
    sd252 = r.rolling(252, min_periods=200).std()
    exceed = (r.abs() > K_SIGMA * sd252.shift(1)).astype(float).where(r.notna() & sd252.shift(1).notna())
    # label: any exceedance in t+1..t+h  (future data -> target only)
    fut = exceed[::-1].rolling(h, min_periods=int(h * .8)).max()[::-1].shift(-1)
    base = exceed.rolling(252, min_periods=200).mean()               # trailing event rate (known at t)
    r2 = r ** 2
    rv = lambda w: np.log(np.sqrt(252 * r2.rolling(w, min_periods=int(w * .8)).mean()) * 100 + 1e-6)
    mkt = r.mean(axis=1)
    mkt_rv = np.log(np.sqrt(252 * (mkt ** 2).rolling(21).mean()) * 100)
    ext63 = exceed.rolling(63, min_periods=50).sum()
    cf = company_frames(d, close, r, mkt)
    vsurge, rng, dd, beta, idio = cf["vsurge"], cf["rng21"], cf["dd"], cf["beta"], cf["idio"]
    rows = []
    idx = np.array([len(r) - 1]) if latest else np.arange(252, len(r) - h, STEP)   # latest=True -> as-of row, no label
    for t in r.columns:
        x = pd.DataFrame({"l5": rv(5)[t], "l21": rv(21)[t], "l63": rv(63)[t], "l252": rv(252)[t],
                          "lmkt": mkt_rv, "ext63": ext63[t], "base": base[t],
                          "ret21": r[t].rolling(21, min_periods=17).sum(),
                          "dd": dd[t], "vsurge": vsurge[t], "rng21": rng[t], "beta": beta[t], "idio": idio[t],
                          "y": fut[t]})
        x["ticker"], x["pos"] = t, np.arange(len(r))
        rows.append(x.iloc[idx])
    P = pd.concat(rows)
    P.index.name = "date"
    P = P.reset_index()
    if news is not None:                    # Model C inputs; rows without news coverage are dropped for ALL models
        P = P.merge(news, on=["date", "ticker"], how="inner")
    P = P.replace([np.inf, -np.inf], np.nan)
    return P.dropna(subset=[c for c in P.columns if c != "y"]) if latest else P.dropna()


A_FEATS = ["l5", "l21", "l63", "l252", "lmkt", "ext63", "ret21"]
B_FEATS = A_FEATS + ["dd", "vsurge", "rng21", "beta", "idio"]
NEWS_COLS = []                       # filled in main when --news is given


def ece(y, p, bins=10):
    b = np.minimum((p * bins).astype(int), bins - 1)
    return sum(abs(y[b == i].mean() - p[b == i].mean()) * (b == i).mean() for i in range(bins) if (b == i).any())


def boot_diff(P, a, b, metric, block, n=200):
    """Circular block bootstrap over dates of metric(model a) - metric(model b)."""
    rng = np.random.default_rng(SEED)
    P = P.sort_values("date")
    y, pa, pb = P["y"].values, P[a].values, P[b].values
    _, start = np.unique(P["date"].values, return_index=True)
    ends = np.append(start[1:], len(P))
    nd = len(start)
    k, offs = int(np.ceil(nd / block)), np.arange(block)
    out = []
    for _ in range(n):
        s = rng.integers(0, nd, k)
        sel = ((s[:, None] + offs) % nd).ravel()[:nd]
        ii = np.concatenate([np.arange(start[d], ends[d]) for d in sel])
        if y[ii].min() == y[ii].max():
            continue
        out.append(metric(y[ii], pa[ii]) - metric(y[ii], pb[ii]))
    return np.percentile(out, [2.5, 97.5])


def run(name, h, news=None, test_start=TEST_START):
    P = build(h, news)
    P["y"] = P["y"].round().astype(int)
    preds = []
    for ty in sorted(P["date"].dt.year.unique()):
        if ty < test_start:
            continue
        te = P[P["date"].dt.year == ty].copy()
        tr = P[P["pos"] + h < te["pos"].min()]            # PURGE
        if tr["y"].nunique() < 2 or te.empty:
            continue
        te["base_rate"] = te["base"].clip(0.001, 0.999)
        # base-rate -> P(at least one event in h days) under independence
        te["base_rate"] = 1 - (1 - te["base_rate"]) ** h
        sets = [("A", A_FEATS), ("B", B_FEATS)] + ([("C", B_FEATS + NEWS_COLS)] if NEWS_COLS else [])
        for tag, F in sets:
            sc = StandardScaler().fit(tr[F])                # scaler fit on TRAIN only
            lg = LogisticRegression(C=0.5, max_iter=2000).fit(sc.transform(tr[F]), tr["y"])
            te[f"{tag}_logit"] = lg.predict_proba(sc.transform(te[F]))[:, 1]
            rf = RandomForestClassifier(120, min_samples_leaf=40, max_features="sqrt", n_jobs=-1,
                                        random_state=SEED).fit(tr[F], tr["y"])
            te[f"{tag}_RF"] = rf.predict_proba(te[F])[:, 1]
        preds.append(te)
    P = pd.concat(preds).reset_index(drop=True)
    models = ["base_rate", "A_logit", "A_RF", "B_logit", "B_RF"] + (["C_logit", "C_RF"] if NEWS_COLS else [])
    event_rate = float(P["y"].mean())
    target_quality = ("high event rate; ranking is more informative than calibration"
                      if event_rate >= 0.60 else
                      "elevated event rate; interpret calibration with care"
                      if event_rate >= 0.40 else "usable event rate")
    rows = [{"horizon": name, "model": m, "n": len(P), "event_rate": event_rate,
             "target_quality": target_quality,
             "ROC_AUC": roc_auc_score(P["y"], P[m]), "PR_AUC": average_precision_score(P["y"], P[m]),
             "Brier": brier_score_loss(P["y"], P[m]), "ECE": ece(P["y"].values, P[m].values)} for m in models]
    block = max(2, int(np.ceil(h / STEP)) * 2)
    cmp_rows = []
    pairs = [("A_logit", "base_rate"), ("B_logit", "A_logit"), ("B_RF", "A_RF")] + ([("C_logit", "B_logit"), ("C_RF", "B_RF")] if NEWS_COLS else [])
    for a, b in pairs:
        for mn, f, sign in (("ROC_AUC", roc_auc_score, 1), ("Brier", brier_score_loss, -1)):
            lo, hi = boot_diff(P, a, b, f, block)
            cmp_rows.append({"horizon": name, "comparison": f"{a} - {b}", "metric": mn,
                             "diff": f(P["y"], P[a]) - f(P["y"], P[b]), "CI_lo": lo, "CI_hi": hi})
    return pd.DataFrame(rows), pd.DataFrame(cmp_rows), P


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("horizon", nargs="?", choices=list(HORIZONS), help="run a single horizon")
    ap.add_argument("--news", help="path to news_daily_features.csv -> adds Model C and restricts ALL models to news-covered rows")
    ap.add_argument("--test-start", type=int, default=TEST_START)
    ap.add_argument("--out", default=OUT)
    a = ap.parse_args()
    news = None
    if a.news:
        news = pd.read_csv(a.news, parse_dates=["date"])
        news["ticker"] = news["ticker"].astype(str)
        NEWS_COLS[:] = [c for c in news.columns if c not in ("date", "ticker")]
        print(f"Model C enabled with {len(NEWS_COLS)} news features: {NEWS_COLS}")
    os.makedirs(a.out, exist_ok=True)
    R, C = [], []
    for name, h in HORIZONS.items():
        if a.horizon and name != a.horizon:
            continue
        res, cmp_, P = run(name, h, news, a.test_start)
        P.to_csv(os.path.join(a.out, f"event_predictions_{name}{'_news' if news is not None else ''}.csv"), index=False)
        R.append(res); C.append(cmp_)
        print(f"\n== {name} | rows={len(P)} | event rate={P['y'].mean():.3f} | {P.date.min().date()}->{P.date.max().date()}")
        print(res.drop(columns=["horizon", "n", "event_rate"]).round(3).to_string(index=False))
        print(cmp_.drop(columns=["horizon"]).round(3).to_string(index=False))
    sfx = ("_" + a.horizon if a.horizon else "") + ("_news" if news is not None else "")
    pd.concat(R).to_csv(os.path.join(a.out, f"event_model_results{sfx}.csv"), index=False)
    pd.concat(C).to_csv(os.path.join(a.out, f"event_model_comparisons{sfx}.csv"), index=False)
    print(f"\nSaved event_model_results{sfx}.csv and event_model_comparisons{sfx}.csv in {a.out}")
    print("Brier/ECE: lower is better. For 'diff' rows, AUC diff>0 or Brier diff<0 favours the first model;")
    print("an improvement is only supported if the CI excludes 0.")
