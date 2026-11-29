"""
Step 4: Rolling Diebold-Yilmaz (2012) volatility connectedness, using GENERALISED FEVD
(Pesaran-Shin), implemented in numpy so it needs no statsmodels.

Run from the project root:
    python src/analysis/rolling_connectedness.py

Volatility proxy : Parkinson range-based daily volatility from High/Low, taken in logs.
Levels           : (a) SECTOR level (OLS VAR(2), n ~ 15)  (b) STOCK level (ridge VAR(1), exploratory)
Window / step    : 250 trading days, advanced every 5 (sector) / 21 (stock) days.
Outputs (results/): connectedness_sector_total.csv, connectedness_sector_net.csv,
                    connectedness_stock_total.csv,  connectedness_stock_net.csv, connectedness_summary.txt
Interpretation   : connectedness is a statistical measure of forecast-error variance shares,
                   NOT proof of causal transmission.
"""
import glob
import os
import numpy as np
import pandas as pd
from scipy.stats import spearmanr

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
RAW, REF, OUT = (os.path.join(ROOT, p) for p in ("data/raw", "data/reference", "results"))
WINDOW, H = 250, 10
# Event-day ranges are excluded only at documented demerger price-basis changes.
# TRENT is normalized to a consistent post-bonus basis by the price pipeline.
SUSPECTS = [("TMPV", "2025-10-14"), ("ADANIENT", "2015-06-03")]


def load_logvol():
    hi, lo, cl = {}, {}, {}
    universe = set(pd.read_csv(os.path.join(REF, "nifty50_constituents.csv")).Symbol)
    for f in glob.glob(os.path.join(RAW, "*_NS.csv")):
        s = os.path.basename(f)[:-7]
        if s not in universe:      # raw folder also holds extra tickers (e.g. YESBANK, MUTHOOTFIN)
            continue
        x = pd.read_csv(f, parse_dates=["Date"]).set_index("Date").sort_index()
        x = x[~x.index.duplicated()]
        hi[s], lo[s], cl[s] = x["High"], x["Low"], x["Close"]
    hi, lo, cl = (pd.DataFrame(d) for d in (hi, lo, cl))
    keep = hi.index.dayofweek < 5
    hi, lo, cl = hi[keep], lo[keep], cl[keep]
    rng = np.log(hi / lo)
    # drop the suspect corporate-action days (range polluted by the price discontinuity)
    r = np.log(cl.ffill(limit=5)).diff().where(cl.notna())   # same gap handling as src/prediction/company_features.log_returns
    for s, d in SUSPECTS:
        rng.loc[pd.Timestamp(d), s] = np.nan
    park = np.sqrt(rng ** 2 / (4 * np.log(2)))
    park = park.where(park > 1e-5)
    return np.log(park), r


def fit_var(Y, p, ridge=0.0):
    """Y: T x n (demeaned). Returns A list [A1..Ap] (n x n) and residual covariance."""
    T, n = Y.shape
    X = np.hstack([Y[p - k - 1:T - k - 1] for k in range(p)])     # lags 1..p
    Z = Y[p:]
    XtX = X.T @ X + ridge * np.eye(X.shape[1])
    B = np.linalg.solve(XtX, X.T @ Z)                             # (n*p) x n
    resid = Z - X @ B
    Sigma = resid.T @ resid / (len(Z) - X.shape[1] * (ridge == 0))
    A = [B[k * n:(k + 1) * n].T for k in range(p)]
    return A, Sigma


def gfevd(A, Sigma, H):
    n = Sigma.shape[0]
    p = len(A)
    Phi = [np.eye(n)]
    for h in range(1, H):
        Phi.append(sum(A[k] @ Phi[h - k - 1] for k in range(min(p, h))))
    sd = np.diag(Sigma)
    num = np.zeros((n, n))
    den = np.zeros(n)
    for P in Phi:
        PS = P @ Sigma
        num += (PS ** 2) / sd[None, :]
        den += np.einsum("ij,jk,ik->i", P, Sigma, P)
    theta = num / den[:, None]
    return theta / theta.sum(axis=1, keepdims=True)


def connectedness(theta):
    n = theta.shape[0]
    off = theta - np.diag(np.diag(theta))
    to_, from_ = off.sum(axis=0) * 100, off.sum(axis=1) * 100
    return off.sum() / n * 100, to_, from_, to_ - from_


def stable(A):
    n = A[0].shape[0]
    p = len(A)
    C = np.zeros((n * p, n * p))
    C[:n, :] = np.hstack(A)
    if p > 1:
        C[n:, :-n] = np.eye(n * (p - 1))
    return np.max(np.abs(np.linalg.eigvals(C))) < 1


def rolling(V, p, ridge, step, min_cov=0.9, label=""):
    tot, nets, bad, last = [], [], 0, None
    for end in range(len(V), WINDOW - 1, -step)[::-1]:        # grid anchored on the LAST observation, so the final window always ends today
        W = V.iloc[end - WINDOW:end]
        cols = W.columns[W.notna().mean() >= min_cov]
        W = W[cols].ffill().bfill()
        if len(cols) < 4:
            continue
        Y = (W - W.mean()).values
        A, S = fit_var(Y, p, ridge * len(Y) if ridge else 0.0)
        if not stable(A):
            bad += 1
            continue
        th = gfevd(A, S, H)
        C, to_, fr, net = connectedness(th)
        last = pd.DataFrame(th * 100, index=cols, columns=cols)   # row i = % of i's forecast-error variance due to column j
        d = V.index[end - 1]
        tot.append((d, C, len(cols)))
        nets.append(pd.Series(net, index=cols, name=d))
    print(f"[{label}] windows kept={len(tot)}, dropped as unstable={bad}")
    return (pd.DataFrame(tot, columns=["date", "total_connectedness", "n_series"]).set_index("date"),
            pd.DataFrame(nets), last)


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    LV, r = load_logvol()
    cons = pd.read_csv(os.path.join(REF, "nifty50_constituents.csv"))
    sector = dict(zip(cons.Symbol, cons.Industry))
    S = LV.T.groupby(lambda s: sector[s]).mean().T                    # sector log-vol = mean of members
    sec_tot, sec_net, sec_last = rolling(S, p=2, ridge=0.0, step=5, label="sector OLS-VAR(2)")
    stk_tot, stk_net, stk_last = rolling(LV, p=1, ridge=0.5, step=21, label="stock ridge-VAR(1)")
    sec_last.to_csv(os.path.join(OUT, "connectedness_sector_pairwise_latest.csv"))
    stk_last.to_csv(os.path.join(OUT, "connectedness_stock_pairwise_latest.csv"))
    sec_tot.to_csv(os.path.join(OUT, "connectedness_sector_total.csv")); sec_net.to_csv(os.path.join(OUT, "connectedness_sector_net.csv"))
    stk_tot.to_csv(os.path.join(OUT, "connectedness_stock_total.csv")); stk_net.to_csv(os.path.join(OUT, "connectedness_stock_net.csv"))

    # ---- regime comparison: market volatility (equal-weight index) top vs bottom tercile
    mkt = r.mean(axis=1)
    mrv = (mkt ** 2).rolling(21).mean().pipe(np.sqrt) * np.sqrt(252) * 100
    lines = []
    for name, tot in (("sector", sec_tot), ("stock", stk_tot)):
        m = mrv.reindex(tot.index, method="ffill")
        q1, q2 = m.quantile([1 / 3, 2 / 3])
        calm, stress = tot[m <= q1], tot[m >= q2]
        lines.append(f"{name}: total connectedness  calm={calm.total_connectedness.mean():.1f}%  "
                     f"mid={tot[(m > q1) & (m < q2)].total_connectedness.mean():.1f}%  "
                     f"stress={stress.total_connectedness.mean():.1f}%  "
                     f"| corr(connectedness, market vol)={tot.total_connectedness.corr(m):.2f}")
    # ---- latest transmitters / receivers
    for name, net in (("sector", sec_net), ("stock", stk_net)):
        last = net.iloc[-1].sort_values()
        lines.append(f"{name} latest window ({net.index[-1].date()}) top transmitters: "
                     + ", ".join(f"{k} {v:+.1f}" for k, v in last.tail(5)[::-1].items()))
        lines.append(f"{name} latest window top receivers: " + ", ".join(f"{k} {v:+.1f}" for k, v in last.head(5).items()))
    # ---- does predicted risk go with transmission? (stock level, per forecast date)
    pred = pd.read_csv(os.path.join(OUT, "vol_predictions_short_20d.csv"), parse_dates=["date"])
    pred["pred_vs_hist"] = np.log(pred["A_HAR_ols"] / pred["hist_f"])
    rho = []
    for d, g in pred.groupby("date"):
        prior = stk_net.index[stk_net.index <= d]
        if len(prior) == 0 or (d - prior[-1]).days > 45:
            continue
        nrow = stk_net.loc[prior[-1]].dropna()
        gg = g.assign(sym=g["ticker"].str.replace(".NS", "", regex=False)).set_index("sym").join(nrow.rename("net"), how="inner")
        if len(gg) >= 15:
            rho.append((d, spearmanr(gg["A_HAR_ols"], gg["net"])[0]))
    rv_ = np.array([x[1] for x in rho])
    rng_ = np.random.default_rng(42)
    blk, nn = 8, len(rv_)               # connectedness updates ~monthly -> resample in 8-week blocks
    bm = [rv_[((rng_.integers(0, nn, int(np.ceil(nn / blk)))[:, None] + np.arange(blk)) % nn).ravel()[:nn]].mean()
          for _ in range(2000)]
    lo_, hi_ = np.percentile(bm, [2.5, 97.5])
    lines.append(f"cross-sectional Spearman(predicted 20d vol, prior NET transmission): {nn} weekly dates, "
                 f"mean rho={rv_.mean():.3f}, 95% block-bootstrap CI [{lo_:.3f}, {hi_:.3f}], share of dates rho>0 = {(rv_ > 0).mean():.2f}")
    pd.DataFrame(rho, columns=["date", "spearman_pred_vol_vs_net"]).to_csv(os.path.join(OUT, "predrisk_vs_transmission.csv"), index=False)
    open(os.path.join(OUT, "connectedness_summary.txt"), "w").write("\n".join(lines))
    print("\n".join(lines))
