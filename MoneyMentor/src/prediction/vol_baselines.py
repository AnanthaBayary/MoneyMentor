"""
Multi-horizon realized-volatility forecasting: baselines + Model A + Model B (+ Model C with news).

Run from the project root:
    python src/prediction/vol_baselines.py                       # baselines, Model A, Model B
    python src/prediction/vol_baselines.py --no-mask             # sensitivity: keep suspect jumps
    python src/prediction/vol_baselines.py --news data/processed/news_daily_features.csv --test-start 2022   # adds Model C

Design (documented so it can go in the dissertation):
  * Target  : future realized volatility over the next h trading days
              RV_fut = sqrt(252 * mean(r_{t+1..t+h}^2)) * 100   (annualised %)
  * Horizons: short=20d (~4 wks), medium=63d (~3 mo), long=126d (~6 mo)
  * Sampling: one observation per stock every 5 trading days (weekly)
  * Splits  : expanding-window walk-forward, refit once per calendar year from --test-start (default 2020).
              PURGING: a training row is kept only if its whole target window ends BEFORE the test period
              starts, so no training target overlaps the test period.
  * Features use data up to and including day t only (log-volatility features, so no scaler is needed).
  * Baselines: persistence (trailing RV over the same h), expanding historical mean, EWMA(0.94).
  * Model A = market-only log-HAR OLS / random forest.
    Model B = A + company-risk features from prices/volume (company_features.py).
    Model C = B + news features (only with --news; ALL models are then restricted to news-covered rows).
  * Metrics : MAE, RMSE (vol %), QLIKE (variance). Uncertainty: circular block bootstrap over test dates
              for the loss difference vs persistence and for B-A / C-B.
Dependencies: numpy, pandas, scikit-learn
"""
import argparse
import os
import sys
import warnings

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import LinearRegression

warnings.filterwarnings("ignore")
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
from company_features import COMPANY_COLS, SUSPECTS, company_frames, load_ohlcv, log_returns  # noqa: E402

PRICES = os.path.join(ROOT, "data", "processed", "prices_wide.csv")
OUT_DIR = os.path.join(ROOT, "results")
HORIZONS = {"short_20d": 20, "medium_63d": 63, "long_126d": 126}
STEP, TEST_START, SEED, ANN = 5, 2020, 42, 252
A_COLS = ["l5", "l21", "l63", "l126", "l252", "lmkt", "ext63", "ret21"]
NEWS_COLS = []          # filled in main when --news is given


def load_returns(mask_suspects: bool) -> pd.DataFrame:
    p = pd.read_csv(PRICES, parse_dates=["Date"]).set_index("Date").sort_index()
    p = p[p.index.dayofweek < 5]                      # 3 weekend rows exist in the file
    r = log_returns(p)
    if mask_suspects:                                 # candidate unadjusted corporate actions (verify vs NSE records)
        for t, d in SUSPECTS:
            r.loc[pd.Timestamp(d), t + ".NS"] = np.nan
    return r


def company_extra(r: pd.DataFrame) -> dict:
    """Company-risk feature frames aligned to r's index/columns (prices_wide uses '.NS' tickers)."""
    d, close = load_ohlcv()
    rr = log_returns(close)
    for s, dt in SUSPECTS:
        rr.loc[pd.Timestamp(dt), s] = np.nan
    cf = company_frames(d, close, rr, rr.mean(axis=1))
    out = {}
    for k, v in cf.items():
        v = v.reindex(r.index)
        v.columns = [c + ".NS" for c in v.columns]
        out[k] = v.reindex(columns=r.columns)
    return out


def rv(r2: pd.DataFrame, w: int, minp: float = 0.8) -> pd.DataFrame:
    return np.sqrt(ANN * r2.rolling(w, min_periods=int(w * minp)).mean()) * 100


def build_panel(r: pd.DataFrame, h: int, extra=None, news=None, latest=False) -> pd.DataFrame:
    r2 = r ** 2
    feats = {f"rv{w}": rv(r2, w) for w in (5, 21, 63, 126, 252)}
    mkt = r.mean(axis=1, skipna=True)
    mkt_rv21 = np.sqrt(ANN * (mkt ** 2).rolling(21).mean()) * 100
    # forward realised vol over t+1..t+h  (uses FUTURE data: it is the target only)
    fwd = np.sqrt(ANN * r2[::-1].rolling(h, min_periods=int(h * 0.8)).mean()[::-1].shift(-1)) * 100
    ew = np.sqrt(ANN * r2.ewm(alpha=0.06, min_periods=30).mean()) * 100          # EWMA lambda=0.94, known at t
    hist = np.sqrt(ANN * r2.expanding(min_periods=252).mean()) * 100
    ext = (r.abs() > 0.05).astype(float).where(r.notna()).rolling(63, min_periods=50).sum()
    ret21 = r.rolling(21, min_periods=17).sum()
    idx = np.array([len(r) - 1]) if latest else np.arange(252, len(r) - h, STEP)
    rows = []
    for t in r.columns:
        d = pd.DataFrame({k: v[t] for k, v in feats.items()})
        d["ewma"], d["hist"] = ew[t], hist[t]
        d["ext63"], d["ret21"] = ext[t], ret21[t]
        d["mkt_rv21"] = mkt_rv21
        for k, v in (extra or {}).items():
            d[k] = v[t]
        d["y"] = fwd[t]
        d["ticker"], d["pos"] = t, np.arange(len(r))
        rows.append(d.iloc[idx])
    panel = pd.concat(rows).replace([np.inf, -np.inf], np.nan)
    panel.index.name = "date"
    panel = panel.reset_index()
    if news is not None:
        n = news.assign(ticker=news["ticker"].astype(str) + ".NS")
        panel = panel.merge(n, on=["date", "ticker"], how="inner")
    feature_cols = [c for c in panel.columns if c != "y"]
    if latest:
        return panel.dropna(subset=feature_cols)
    panel = panel.dropna()
    return panel[panel["y"] > 0]


def qlike(y_true_vol, y_pred_vol):
    a, f = np.asarray(y_true_vol) ** 2, np.maximum(np.asarray(y_pred_vol), 1e-6) ** 2
    return a / f - np.log(a / f) - 1


def design(df, cols):
    """Log-transform the volatility columns, keep the rest as they are."""
    X = pd.DataFrame(index=df.index)
    X["l5"], X["l21"], X["l63"] = (np.log(df.rv5.clip(lower=1)), np.log(df.rv21), np.log(df.rv63))
    X["l126"], X["l252"] = np.log(df.rv126), np.log(df.rv252)
    X["lmkt"], X["ext63"], X["ret21"] = np.log(df.mkt_rv21.clip(lower=1)), df.ext63, df.ret21 * 100
    for c in cols:
        if c not in X:
            X[c] = df[c]
    return X[cols]


def block_bootstrap_ci(diff_by_date: pd.Series, block: int, n=2000, seed=SEED):
    """Circular block bootstrap of the mean (every date is equally likely to be sampled)."""
    rng = np.random.default_rng(seed)
    x = diff_by_date.values
    n_obs = len(x)
    if n_obs < 2 * block:
        return np.nan, np.nan
    k = int(np.ceil(n_obs / block))
    offs = np.arange(block)
    means = np.empty(n)
    for b in range(n):
        s = rng.integers(0, n_obs, k)
        means[b] = x[((s[:, None] + offs[None, :]) % n_obs).ravel()[:n_obs]].mean()
    return tuple(np.percentile(means, [2.5, 97.5]))


def feature_sets():
    sets = {"A": A_COLS, "B": A_COLS + COMPANY_COLS}
    if NEWS_COLS:
        sets["C"] = sets["B"] + NEWS_COLS
    return sets


def run_horizon(name, h, r, extra, news=None, test_start=TEST_START):
    panel = build_panel(r, h, extra, news)
    years = sorted(panel["date"].dt.year.unique())
    preds = []
    for ty in [y for y in years if y >= test_start]:
        test = panel[panel["date"].dt.year == ty]
        if test.empty:
            continue
        first_test_pos = test["pos"].min()
        train = panel[panel["pos"] + h < first_test_pos]       # PURGE
        ytr = np.log(train["y"].values)
        out = test[["date", "ticker", "y", "rv5", "rv21", "rv63", "rv126", "ewma", "hist"]].copy()
        out["persist"] = {20: test.rv21, 63: test.rv63, 126: test.rv126}[h].values
        out["ewma_f"], out["hist_f"] = test["ewma"].values, test["hist"].values
        for tag, cols in feature_sets().items():
            Xtr, Xte = design(train, cols).values, design(test, cols).values
            lr = LinearRegression().fit(Xtr, ytr)
            out[f"{tag}_HAR_ols"] = np.exp(lr.predict(Xte)) * np.mean(np.exp(ytr - lr.predict(Xtr)))   # Duan smearing
            rf = RandomForestRegressor(n_estimators=150, min_samples_leaf=20, max_features=0.5,
                                       n_jobs=-1, random_state=SEED).fit(Xtr, ytr)
            out[f"{tag}_RF"] = np.exp(rf.predict(Xte)) * np.mean(np.exp(ytr - rf.predict(Xtr)))
        preds.append(out)
    P = pd.concat(preds)
    models = ["persist", "hist_f", "ewma_f"] + [f"{t}_{m}" for t in feature_sets() for m in ("HAR_ols", "RF")]
    rows = [{"horizon": name, "model": m, "n": len(P), "MAE": (P[m] - P["y"]).abs().mean(),
             "RMSE": np.sqrt(((P[m] - P["y"]) ** 2).mean()), "QLIKE": qlike(P["y"], P[m]).mean()} for m in models]
    res = pd.DataFrame(rows)
    block = max(2, int(np.ceil(h / STEP)) * 2)

    def ql_by_date(m):
        return P.assign(l=qlike(P["y"], P[m])).groupby("date")["l"].mean().sort_index()

    cmp_rows = []
    pairs = [(m, "persist") for m in models if m != "persist"]
    pairs += [(f"B_{m}", f"A_{m}") for m in ("HAR_ols", "RF")]
    if NEWS_COLS:
        pairs += [(f"C_{m}", f"B_{m}") for m in ("HAR_ols", "RF")]
    for a, b in pairs:
        d = ql_by_date(a) - ql_by_date(b)
        lo, hi = block_bootstrap_ci(d, block)
        cmp_rows.append({"horizon": name, "comparison": f"{a} - {b}", "dQLIKE": d.mean(), "CI_lo": lo, "CI_hi": hi})
    return res, pd.DataFrame(cmp_rows), P


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-mask", action="store_true", help="keep suspected corporate-action returns")
    ap.add_argument("--news", help="news_daily_features.csv -> adds Model C and restricts ALL models to news-covered rows")
    ap.add_argument("--test-start", type=int, default=TEST_START)
    ap.add_argument("--out", default=OUT_DIR)
    ap.add_argument("horizon", nargs="?", choices=list(HORIZONS))
    a = ap.parse_args()
    r = load_returns(mask_suspects=not a.no_mask)
    extra = company_extra(r)
    news = None
    if a.news:
        news = pd.read_csv(a.news, parse_dates=["date"])
        NEWS_COLS[:] = [c for c in news.columns if c not in ("date", "ticker")]
        print(f"Model C enabled with {len(NEWS_COLS)} news features")
    print(f"Returns: {r.shape[0]} days x {r.shape[1]} stocks | suspects masked: {not a.no_mask}")
    os.makedirs(a.out, exist_ok=True)
    tag = ("nomask" if a.no_mask else "masked") + ("_news" if news is not None else "")
    R, C = [], []
    for name, h in HORIZONS.items():
        if a.horizon and name != a.horizon:
            continue
        res, cmp_, P = run_horizon(name, h, r, extra, news, a.test_start)
        R.append(res); C.append(cmp_)
        P.to_csv(os.path.join(a.out, f"vol_predictions_{name}{'_news' if news is not None else ''}.csv"), index=False)
        print(f"\n== {name} (h={h}) | test rows={len(P)} | {P.date.min().date()} -> {P.date.max().date()}")
        print(res.drop(columns=["horizon", "n"]).round(3).to_string(index=False))
        print(cmp_.drop(columns=["horizon"]).round(3).to_string(index=False))
    sfx = f"{tag}" + (f"_{a.horizon}" if a.horizon else "")
    pd.concat(R).to_csv(os.path.join(a.out, f"vol_baseline_results_{sfx}.csv"), index=False)
    pd.concat(C).to_csv(os.path.join(a.out, f"vol_model_comparisons_{sfx}.csv"), index=False)
    print(f"\nSaved vol_baseline_results_{sfx}.csv and vol_model_comparisons_{sfx}.csv in {a.out}")
    print("QLIKE/MAE/RMSE: lower is better. dQLIKE < 0 with a CI entirely below 0 = significantly better than the second model.")
