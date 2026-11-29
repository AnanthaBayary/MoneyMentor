"""
As-of-today pipeline: current forecasts, early-warning flags and per-prediction explanations.

    python src/pipeline/run_asof.py

For each Nifty-50 stock, using ONLY data up to the last price date in data/processed/prices_wide.csv:
  * volatility forecasts for 20 / 63 / 126 trading days (log-HAR OLS; feature set A or B chosen per horizon
    from the walk-forward QLIKE in results/vol_baseline_results_masked.csv) with empirical 80% intervals
    taken from the walk-forward forecast errors in results/vol_predictions_*.csv
  * extreme-event probabilities for the same horizons (logistic regression, A or B chosen by walk-forward Brier)
  * top-3 feature contributions per prediction (coefficient x standardized value) - interpretable by design
  * early-warning flags (see FLAG_RULES) and a warning level
Outputs in results/: current_forecasts.csv, current_explanations.csv, asof_metadata.json

A WARNING IS A SCREENING SIGNAL, NOT A PREDICTION THAT AN EVENT WILL HAPPEN. Flag thresholds are simple
documented rules; they have not been tuned or back-tested as a trading/alerting system.
Run the three experiment scripts first so the results/ files used for model choice exist.
"""
import json
import os
import sys
import warnings
from datetime import datetime

import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression, LogisticRegression
from sklearn.preprocessing import StandardScaler

warnings.filterwarnings("ignore")
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "src", "prediction"))
import extreme_event_models as ev  # noqa: E402
sys.path.insert(0, HERE)
from news_gate import gate_detail  # noqa: E402
import vol_baselines as vb  # noqa: E402

RES = os.path.join(ROOT, "results")
PROC = os.path.join(ROOT, "data", "processed")
HOR = {"short_20d": 20, "medium_63d": 63, "long_126d": 126}
FLAG_RULES = {
    "rising_volatility": "21d realized vol > 1.5x the stock's own trailing-year median of 21d vol",
    "extreme_move_activity": ">= 2 daily moves beyond 3 sigma (own trailing-252d std) in the last 21 trading days",
    "elevated_event_probability": "20d extreme-event probability in the top decile of the Nifty-50 cross-section",
    "deep_drawdown": "close more than 25% below its trailing-252d high",
    "high_transmission_exposure": "net volatility transmitter in the top decile in the latest stock-level connectedness window",
}
NICE = {"l5": "5d vol", "l21": "21d vol", "l63": "63d vol", "l126": "126d vol", "l252": "252d vol", "lmkt": "market vol",
        "ext63": "extreme moves (63d)", "ret21": "21d return", "dd": "drawdown from 1y high", "vsurge": "volume surge",
        "rng21": "intraday range", "beta": "beta to market", "idio": "idiosyncratic share"}


def pick_vol_tag(name):
    d = pd.read_csv(os.path.join(RES, "vol_baseline_results_masked.csv"))
    d = d[(d.horizon == name) & d.model.isin(["A_HAR_ols", "B_HAR_ols"])]
    return d.sort_values("QLIKE").iloc[0]["model"][0]


def pick_event_tag(name):
    d = pd.read_csv(os.path.join(RES, f"event_model_results_{name}.csv"))
    d = d[d.model.isin(["A_logit", "B_logit"])]
    return d.sort_values("Brier").iloc[0]["model"][0]


def news_gate_detail():
    return gate_detail(RES, list(HOR))


def evaluation_currency():
    out = {}
    for kind, prefix in (("volatility", "vol_predictions_"), ("extreme_event", "event_predictions_")):
        for name in HOR:
            path = os.path.join(RES, f"{prefix}{name}.csv")
            if os.path.exists(path):
                dates = pd.read_csv(path, usecols=["date"], parse_dates=["date"])["date"].dropna()
                if not dates.empty:
                    out[f"{kind}_{name}"] = str(dates.max().date())
    return out


def event_target_quality():
    out = {}
    for name in HOR:
        path = os.path.join(RES, f"event_model_results_{name}.csv")
        if not os.path.exists(path):
            continue
        d = pd.read_csv(path)
        if "event_rate" not in d or d.empty:
            continue
        rate = float(d["event_rate"].iloc[0])
        out[name] = {"event_rate": rate, "warning": (
            "high event rate; ranking is more informative than calibration" if rate >= 0.60 else
            "elevated event rate; interpret calibration with care" if rate >= 0.40 else
            "usable event rate")}
    return out


def news_gate():
    """{('vol'|'event', horizon): bool} derived from news_gate_detail()."""
    return {tuple(k.split("_", 1)): v["use_model_c"] for k, v in news_gate_detail().items()}


def top3(names, contrib):
    o = np.argsort(-np.abs(contrib))[:3]
    return [(names[i], float(contrib[i])) for i in o]


def vol_forecast(r, extra, name, h, tag, news=None):
    cols = vb.feature_sets()[tag]
    hist = vb.build_panel(r, h, extra, news)
    lat = vb.build_panel(r, h, extra, news, latest=True).set_index("ticker")
    if lat.empty or len(hist) < 500:
        return None
    Xtr, ytr = vb.design(hist, cols), np.log(hist["y"].values)
    lr = LinearRegression().fit(Xtr.values, ytr)
    smear = np.mean(np.exp(ytr - lr.predict(Xtr.values)))
    Xl = vb.design(lat, cols)
    pred = pd.Series(np.exp(lr.predict(Xl.values)) * smear, index=lat.index)
    wf = pd.read_csv(os.path.join(RES, f"vol_predictions_{name}{'_news' if news is not None else ''}.csv"))
    ratio = (wf["y"] / wf[f"{tag}_HAR_ols"]).replace([np.inf, -np.inf], np.nan).dropna()
    q10, q90 = ratio.quantile([0.10, 0.90])
    res, expl = {}, []
    for t in lat.index:
        s_ = t.replace(".NS", "")
        res[s_] = (pred[t], pred[t] * q10, pred[t] * q90)
        for f_, c_ in top3(cols, lr.coef_ * (Xl.loc[t].values - Xtr.values.mean(axis=0))):
            expl.append({"ticker": s_, "task": "volatility", "horizon": name, "feature": NICE.get(f_, f_),
                         "contribution_log_vol": c_, "effect": "raises forecast" if c_ > 0 else "lowers forecast"})
    return res, expl, {"feature_set": tag, "train_rows": int(len(hist)), "interval_80pct_ratio": [float(q10), float(q90)]}


def event_forecast(name, h, tag, news=None):
    F = (ev.A_FEATS if tag == "A" else ev.B_FEATS if tag == "B" else ev.B_FEATS + ev.NEWS_COLS)
    hist = ev.build(h, news)
    hist["y"] = hist["y"].round().astype(int)
    lat = ev.build(h, news, latest=True).set_index("ticker")
    if lat.empty or hist["y"].nunique() < 2 or len(hist) < 500:
        return None
    sc = StandardScaler().fit(hist[F])
    lg = LogisticRegression(C=0.5, max_iter=2000).fit(sc.transform(hist[F]), hist["y"])
    Z = sc.transform(lat[F])
    p = lg.predict_proba(Z)[:, 1]
    res, expl = {}, []
    for i, t in enumerate(lat.index):
        res[t] = p[i]
        for f_, c_ in top3(F, lg.coef_[0] * Z[i]):
            expl.append({"ticker": t, "task": "extreme_event", "horizon": name, "feature": NICE.get(f_, f_),
                         "contribution_log_odds": c_, "effect": "raises probability" if c_ > 0 else "lowers probability"})
    return res, expl, {"feature_set": tag, "train_rows": int(len(hist)), "base_event_rate_train": float(hist["y"].mean())}


def main():
    r = vb.load_returns(True)
    extra = vb.company_extra(r)
    asof = r.index[-1]
    today = pd.Timestamp(datetime.now().date())
    meta = {"asof_price_date": str(asof.date()), "run_date": str(today.date()),
            "days_since_last_price": int((today - asof).days), "models": {},
            "evaluation_data_end": evaluation_currency(),
            "event_target_quality": event_target_quality(),
            "universe_note": "This study applies the current Nifty 50 constituent universe retrospectively; historical index membership changes are not reconstructed."}
    syms = [c.replace(".NS", "") for c in r.columns]
    out = pd.DataFrame({"ticker": syms}).set_index("ticker")
    expl = []

    # optional Model C (news): only for tasks where the walk-forward evidence supports it, only for stocks with news coverage
    gate, news = news_gate(), None
    npath = os.path.join(PROC, "news_daily_features.csv")
    if any(gate.values()) and os.path.exists(npath):
        news = pd.read_csv(npath, parse_dates=["date"])
        news["ticker"] = news["ticker"].astype(str)
        cols_ = [c for c in news.columns if c not in ("date", "ticker")]
        vb.NEWS_COLS[:] = cols_
        ev.NEWS_COLS[:] = cols_
    detail = news_gate_detail()
    meta["news_model_gate"] = {k: v["use_model_c"] for k, v in detail.items()}          # always lists all six tasks
    meta["news_model_gate_detail"] = detail
    meta["news_evaluation_present"] = any("diff" in v for v in detail.values())
    meta["news_features_file_present"] = os.path.exists(npath)

    for name, h in HOR.items():
        tag = pick_vol_tag(name)
        got = vol_forecast(r, extra, name, h, tag)
        meta["models"][f"vol_{name}"] = got[2]
        for s_, (p_, lo_, hi_) in got[0].items():
            out.loc[s_, f"vol_fc_{name}"], out.loc[s_, f"vol_lo_{name}"], out.loc[s_, f"vol_hi_{name}"] = p_, lo_, hi_
            out.loc[s_, f"model_vol_{name}"] = tag
        expl += got[1]
        if news is not None and gate.get(("vol", name)):
            gc = vol_forecast(r, extra, name, h, "C", news)
            if gc:
                for s_, (p_, lo_, hi_) in gc[0].items():
                    out.loc[s_, f"vol_fc_{name}"], out.loc[s_, f"vol_lo_{name}"], out.loc[s_, f"vol_hi_{name}"] = p_, lo_, hi_
                    out.loc[s_, f"model_vol_{name}"] = "C"
                tick = set(gc[0])
                expl = [e for e in expl if not (e["task"] == "volatility" and e["horizon"] == name and e["ticker"] in tick)] + gc[1]
                meta["models"][f"vol_{name}_news"] = gc[2]

    for name, h in HOR.items():
        tag = pick_event_tag(name)
        got = event_forecast(name, h, tag)
        meta["models"][f"event_{name}"] = got[2]
        for t, p_ in got[0].items():
            out.loc[t, f"event_prob_{name}"] = p_
            out.loc[t, f"model_event_{name}"] = tag
        expl += got[1]
        if news is not None and gate.get(("event", name)):
            gc = event_forecast(name, h, "C", news)
            if gc:
                for t, p_ in gc[0].items():
                    out.loc[t, f"event_prob_{name}"] = p_
                    out.loc[t, f"model_event_{name}"] = "C"
                tick = set(gc[0])
                expl = [e for e in expl if not (e["task"] == "extreme_event" and e["horizon"] == name and e["ticker"] in tick)] + gc[1]
                meta["models"][f"event_{name}_news"] = gc[2]

    # ---- early-warning flags
    r2 = r ** 2
    rv21 = np.sqrt(252 * r2.rolling(21, min_periods=17).mean()) * 100
    med = rv21.rolling(252, min_periods=200).median()
    sd252 = r.rolling(252, min_periods=200).std().shift(1)
    exc21 = (r.abs() > 3 * sd252).astype(float).where(r.notna() & sd252.notna()).rolling(21, min_periods=15).sum()
    last = lambda df: df.iloc[-1].rename(lambda c: c.replace(".NS", ""))  # noqa: E731
    out["rv21_now"] = last(rv21)
    out["rv21_1y_median"] = last(med)
    out["extreme_moves_21d"] = last(exc21)
    out["drawdown_1y"] = last(extra["dd"])
    out["flag_rising_volatility"] = (out["rv21_now"] > 1.5 * out["rv21_1y_median"]).astype(int)
    out["flag_extreme_move_activity"] = (out["extreme_moves_21d"] >= 2).astype(int)
    thr = out["event_prob_short_20d"].quantile(0.90)
    out["flag_elevated_event_probability"] = (out["event_prob_short_20d"] >= thr).astype(int)
    out["flag_deep_drawdown"] = (out["drawdown_1y"] < np.log(0.75)).astype(int)
    net_path = os.path.join(RES, "connectedness_stock_net.csv")
    out["net_transmission"] = np.nan
    out["flag_high_transmission_exposure"] = 0
    if os.path.exists(net_path):
        net = pd.read_csv(net_path, index_col=0, parse_dates=True)
        ndate = net.index[-1]
        meta["connectedness_window_end"] = str(ndate.date())
        meta["connectedness_stale"] = bool((asof - ndate).days > 45)
        row = net.iloc[-1].dropna()
        out.loc[row.index.intersection(out.index), "net_transmission"] = row
        if not meta["connectedness_stale"]:
            cut = row.quantile(0.90)
            out["flag_high_transmission_exposure"] = (out["net_transmission"] >= cut).astype(int)
    fcols = [c for c in out.columns if c.startswith("flag_")]
    out["n_flags"] = out[fcols].sum(axis=1)
    out["warning_level"] = pd.cut(out["n_flags"], [-1, 1, 2, 99], labels=["Low", "Elevated", "High"])

    # ---- static / slow-moving company indicators (as given in the project files)
    vs = pd.read_csv(os.path.join(PROC, "vulnerability_scores.csv"), index_col=0)
    out = out.join(vs[["pledge_pct", "ban_list_freq", "circuit_freq", "vulnerability_score"]])
    cons = pd.read_csv(os.path.join(ROOT, "data", "reference", "nifty50_constituents.csv")).set_index("Symbol")
    out = out.join(cons[["Company Name", "Industry"]].rename(columns={"Company Name": "company", "Industry": "sector"}))
    ban = pd.read_csv(os.path.join(ROOT, "data", "raw", "fo_ban_list_history.csv"))
    ban["d"] = pd.to_datetime(ban["trade_date"], format="%d-%m-%Y")
    meta["fo_ban_file_last_date"] = str(ban["d"].max().date())
    # Ban status is taken AT the as-of price date (rows dated after it would be future information).
    # The file only lists days that had bans, so absence is only meaningful if the file covers the as-of date.
    covers = ban["d"].max() >= asof
    meta["fo_ban_covers_asof"] = bool(covers)
    banned = set(ban.loc[ban["d"] == asof, "symbol"])
    out["fo_ban_at_asof"] = ["unknown (file ends before as-of date)" if not covers else ("yes" if t in banned else "no") for t in out.index]
    # per-stock price freshness: never forecast silently from a stale price series
    wide = pd.read_csv(os.path.join(PROC, "prices_wide.csv"), parse_dates=["Date"]).set_index("Date")
    wide = wide[wide.index.dayofweek < 5]
    wide.columns = [c.replace(".NS", "") for c in wide.columns]
    last_px = wide.apply(lambda s_: s_.last_valid_index())
    out["last_price_date"] = last_px.reindex(out.index).dt.date.astype(str)
    out["price_days_behind"] = (asof - last_px.reindex(out.index)).dt.days
    out["stale_price"] = (out["price_days_behind"] > 3).astype(int)
    meta["stocks_with_stale_price"] = sorted(out.index[out["stale_price"] == 1])
    out["asof_price_date"] = str(asof.date())
    out["forecast_made_on"] = str(today.date())

    meta["flag_rules"] = FLAG_RULES
    meta["event_prob_top_decile_threshold_short"] = float(thr)
    meta["n_stocks"] = int(len(out))
    meta["stocks_missing_latest_features"] = sorted(set(syms) - set(out["vol_fc_short_20d"].dropna().index))
    out.reset_index().to_csv(os.path.join(RES, "current_forecasts.csv"), index=False)
    pd.DataFrame(expl).to_csv(os.path.join(RES, "current_explanations.csv"), index=False)
    json.dump(meta, open(os.path.join(RES, "asof_metadata.json"), "w"), indent=2)
    print(f"As-of price date {asof.date()} ({meta['days_since_last_price']} days before today)")
    if meta["days_since_last_price"] > 5:
        print("WARNING: price data is stale - the automatic daily job (python start.py) or python src/data_pipeline/update_prices.py will refresh it.")
    print(out["warning_level"].value_counts().to_string())
    print(out.sort_values("n_flags", ascending=False)[["n_flags", "vol_fc_short_20d", "event_prob_short_20d"]].head(8).round(3).to_string())


if __name__ == "__main__":
    main()
