"""
Data loading, staleness checks and matplotlib figures for the dashboard (no Streamlit imports here, so this
module can be tested headless:  python src/dashboard/data_access.py  prints a self-check).
"""
import glob
import json
import os
from datetime import datetime

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import networkx as nx  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
import sys  # noqa: E402
sys.path.insert(0, os.path.join(ROOT, "src", "pipeline"))
RES, PROC, RAW = (os.path.join(ROOT, p) for p in ("results", "data/processed", "data/raw"))
HOR = {"short_20d": "Short (20 trading days ≈ 4 weeks)", "medium_63d": "Medium (63 days ≈ 3 months)",
       "long_126d": "Long (126 days ≈ 6 months)"}
# Supporting historical stress replays (edit freely; dates are calendar dates)
STRESS_WINDOWS = {
    "COVID-19 crash (20 Feb – 30 Apr 2020)": ("2020-02-20", "2020-04-30"),
    "Adani–Hindenburg episode (24 Jan – 31 Mar 2023)": ("2023-01-24", "2023-03-31"),
    "2024 general-election result week (3 – 14 Jun 2024)": ("2024-06-03", "2024-06-14"),
}

# ---- chart palette: matches the dark dashboard theme (app/dashboard.py, .streamlit/config.toml) ----
BG, PANEL, TEXT, MUTED, GRID = "#0B1220", "#111D2E", "#E8EEF7", "#A7B4C6", "#26364B"
C_LINE, C_UP, C_DOWN, C_TEAL = "#6CB6FF", "#F0716B", "#5AA9E6", "#42C6AE"
DARK_RC = {
    "figure.facecolor": PANEL, "axes.facecolor": PANEL, "savefig.facecolor": PANEL,
    "axes.edgecolor": GRID, "axes.labelcolor": MUTED, "axes.titlecolor": TEXT,
    "text.color": TEXT, "xtick.color": MUTED, "ytick.color": MUTED,
    "grid.color": GRID, "legend.facecolor": PANEL, "legend.edgecolor": GRID,
    "legend.labelcolor": TEXT, "font.size": 9,
}


def _dark(fn):
    """Create the figure inside a dark rc context so charts match the dashboard theme."""
    import functools

    @functools.wraps(fn)
    def wrapper(*a, **k):
        with plt.rc_context(DARK_RC):
            return fn(*a, **k)
    return wrapper


def _p(*a):
    return os.path.join(*a)


def load_meta():
    f = _p(RES, "asof_metadata.json")
    return json.load(open(f)) if os.path.exists(f) else {}


def load_forecasts():
    f = _p(RES, "current_forecasts.csv")
    if not os.path.exists(f):
        return pd.DataFrame()
    forecasts = pd.read_csv(f)
    # Join the source-provenance audit so a missing row in the NSE pledged-data
    # export is never displayed as a verified 0% pledge observation.
    audit_path = _p(RES, "vulnerability_input_audit.csv")
    if os.path.exists(audit_path) and "ticker" in forecasts.columns:
        audit = pd.read_csv(audit_path)
        cols = [c for c in ("ticker", "pledge_source_status", "pledge_source_note") if c in audit.columns]
        if len(cols) > 1:
            audit = audit[cols].drop_duplicates("ticker")
            forecasts = forecasts.merge(audit, on="ticker", how="left", validate="one_to_one")
    return forecasts


def load_explanations():
    f = _p(RES, "current_explanations.csv")
    return pd.read_csv(f) if os.path.exists(f) else pd.DataFrame()


def load_prices():
    p = pd.read_csv(_p(PROC, "prices_wide.csv"), parse_dates=["Date"]).set_index("Date").sort_index()
    p = p[p.index.dayofweek < 5]
    p.columns = [c.replace(".NS", "") for c in p.columns]
    return p


def file_stamp(path):
    return datetime.fromtimestamp(os.path.getmtime(path)).strftime("%Y-%m-%d %H:%M") if os.path.exists(path) else "missing"


def automation_status():
    """Heartbeat of the scheduler and summary of the last daily job (written by src/automation)."""
    hb = json.load(open(_p(RES, "scheduler_heartbeat.json"))) if os.path.exists(_p(RES, "scheduler_heartbeat.json")) else None
    st = json.load(open(_p(RES, "pipeline_status.json"))) if os.path.exists(_p(RES, "pipeline_status.json")) else None
    out = {"scheduler_running": False, "heartbeat": None, "last_run": None, "failed_steps": [], "steps": [],
           "job_status": "unknown", "data_quality": None}
    if hb:
        t = datetime.fromisoformat(hb["time"])
        age = (datetime.now(t.tzinfo) - t).total_seconds()
        out.update({"heartbeat": hb["time"], "scheduler_running": age < 600, "run_time_ist": hb.get("run_time_ist")})
    if st and st.get("last_run"):
        lr = st["last_run"]
        out["last_run"] = lr.get("finished") or (str(lr.get("started")) + " (in progress or interrupted)")
        try:  # age of the last finished job in days (None if unknown); lets a scheduled cloud job count as "updates running"
            fin = datetime.fromisoformat(lr["finished"])
            out["last_run_age_days"] = (datetime.now(fin.tzinfo) - fin).total_seconds() / 86400
        except (KeyError, TypeError, ValueError):
            pass
        out["steps"] = [(x["name"], x["status"], x.get("seconds", 0)) for x in lr.get("steps", [])]
        out["failed_steps"] = [x["name"] for x in lr.get("steps", []) if x["status"] in ("failed", "timeout")]
        out["job_status"] = lr.get("status", "failed" if out["failed_steps"] else "ok")
    dq = _p(RES, "data_quality_report.json")
    if os.path.exists(dq):
        try:
            out["data_quality"] = json.load(open(dq, encoding="utf-8"))
        except (OSError, ValueError):
            out["data_quality"] = {"status": "unreadable"}
    return out


def status_messages():
    """List of (level, text); level in {'error','warning','info'}. Shown at the top of the dashboard."""
    m, msgs = load_meta(), []
    if not m:
        return [("error", "No forecasts found. Run:  python src/pipeline/run_asof.py")]
    d = m.get("days_since_last_price", 0)
    if d > 5:
        msgs.append(("warning", f"Price data is stale: last price date is {m['asof_price_date']} ({d} days before the "
                                f"forecast run on {m['run_date']}). The automatic daily job refreshes it (python start.py), or run: python src/data_pipeline/update_prices.py then python run_all.py --steps asof."))
    if m.get("connectedness_stale"):
        msgs.append(("warning", f"Stock-level connectedness is stale (latest window ends {m.get('connectedness_window_end')}); "
                                "the transmission-exposure flag is switched off."))
    if m.get("stocks_missing_latest_features"):
        msgs.append(("warning", "No forecast for: " + ", ".join(m["stocks_missing_latest_features"]) + " (insufficient recent data)."))
    if not os.path.exists(_p(PROC, "news_daily_features.csv")):
        msgs.append(("info", "No news data loaded: the news/event layer and Model C are unavailable until news is fetched "
                             "(see README, 'News module')."))
    au = automation_status()
    recent_job = au.get("last_run_age_days") is not None and au["last_run_age_days"] <= 3
    if not au["scheduler_running"] and not recent_job:
        msgs.append(("info", "Automatic updates are not running. Start everything with:  python start.py  "
                             "(or register the daily task: register_windows_task.ps1)."))
    if au["failed_steps"]:
        msgs.append(("warning", "Last automatic update had failed step(s): " + ", ".join(au["failed_steps"]) +
                                ". Existing data was kept; see logs/ for details."))
    if au["job_status"] == "warning":
        msgs.append(("warning", "The last automatic update completed with data-quality warnings. Review "
                                "results/data_quality_report.json before treating every stock as current."))
    if au["job_status"] == "failed":
        msgs.append(("error", "The last automatic update did not complete successfully. Existing results may be stale; "
                             "review results/pipeline_status.json and logs/ before using the dashboard."))
    dq = au.get("data_quality") or {}
    if dq.get("status") == "failed":
        msgs.append(("error", "Data-quality validation found blocking issues. Forecasts should not be treated as current; "
                             "see results/data_quality_report.json."))
    elif dq.get("status") == "warning":
        msgs.append(("warning", "Data-quality validation found stale or incomplete price series; see results/data_quality_report.json."))
    if m.get("stocks_with_stale_price"):
        msgs.append(("warning", "Stale price series for: " + ", ".join(m["stocks_with_stale_price"]) + " (see results/price_update_report.csv)."))
    chk = _p(RES, "pipeline_check.json")
    if os.path.exists(chk):
        iss = json.load(open(chk)).get("issues", [])
        if iss:
            msgs.append(("warning", f"Pipeline check found {len(iss)} issue(s); first: {iss[0]} (details: results/pipeline_check.json)."))
    return msgs


# ------------------------------------------------------------------ stock-level figures
@_dark
def stock_chart(ticker):
    p = load_prices()[ticker].dropna()
    r = np.log(p).diff()
    rv21 = np.sqrt(252 * (r ** 2).rolling(21, min_periods=17).mean()) * 100
    fig, ax = plt.subplots(2, 1, figsize=(9, 5.2), sharex=True, gridspec_kw={"height_ratios": [2, 1.4]})
    p.iloc[-756:].plot(ax=ax[0], color=C_LINE, lw=1.3)
    ax[0].set_ylabel("Close (INR)")
    ax[0].set_title(f"{ticker}: price and 21-day realized volatility (last ~3 years)", fontsize=10)
    v = rv21.iloc[-756:]
    v.plot(ax=ax[1], color=C_UP, lw=1.3, label="21d realized vol (annualised %)")
    ax[1].axhline(rv21.iloc[-252:].median(), color=MUTED, ls="--", lw=0.9, label="1y median")
    ax[1].set_ylabel("Vol %")
    ax[1].legend(fontsize=8, loc="upper left")
    for a in ax:
        a.grid(alpha=0.25)
    fig.tight_layout()
    return fig


MODEL_NAMES = {"A": "A: market-only", "B": "B: market + company-risk", "C": "C: + news"}


def forecast_frame(row):
    rows = []
    for k, label in HOR.items():
        rows.append({"Horizon": label, "Vol forecast (ann. %)": row.get(f"vol_fc_{k}"),
                     "80% interval low": row.get(f"vol_lo_{k}"), "80% interval high": row.get(f"vol_hi_{k}"),
                     "Volatility model": MODEL_NAMES.get(row.get(f"model_vol_{k}"), row.get(f"model_vol_{k}")),
                     "P(extreme move ≥3σ)": row.get(f"event_prob_{k}"),
                     "Event model": MODEL_NAMES.get(row.get(f"model_event_{k}"), row.get(f"model_event_{k}"))})
    return pd.DataFrame(rows)


def flags_for(row):
    names = {"flag_rising_volatility": "Rising volatility", "flag_extreme_move_activity": "Unusual extreme-move activity",
             "flag_elevated_event_probability": "Elevated predicted event probability",
             "flag_deep_drawdown": "Deep drawdown", "flag_high_transmission_exposure": "High shock-transmission exposure"}
    return [v for k, v in names.items() if int(row.get(k, 0)) == 1]


# ------------------------------------------------------------------ transmission
def _read(name, **kw):
    f = _p(RES, name)
    return pd.read_csv(f, **kw) if os.path.exists(f) else None


def market_vol():
    p = load_prices()
    r = np.log(p.ffill(limit=5)).diff().where(p.notna())
    m = r.mean(axis=1)
    return np.sqrt(252 * (m ** 2).rolling(21).mean()) * 100


@_dark
def connectedness_total_fig(level="sector"):
    tot = _read(f"connectedness_{level}_total.csv", index_col=0, parse_dates=True)
    if tot is None:
        return None
    mv = market_vol().reindex(tot.index, method="ffill")
    hi = mv.quantile(2 / 3)
    fig, ax = plt.subplots(figsize=(9, 3.6))
    ax.plot(tot.index, tot["total_connectedness"], color=C_LINE, lw=1.6)
    ax.fill_between(tot.index, tot["total_connectedness"].min(), tot["total_connectedness"].max(), where=(mv >= hi).values,
                    color=C_UP, alpha=0.18, label="stressed (top tercile of market vol)")
    ax.set_ylabel("Total connectedness (%)")
    ax.set_title(f"Rolling total volatility connectedness ({level} level, 250d windows)", fontsize=10)
    ax.legend(fontsize=8)
    ax.grid(alpha=0.25)
    fig.tight_layout()
    return fig


def regime_table():
    rows = []
    mv = market_vol()
    for level in ("sector", "stock"):
        tot = _read(f"connectedness_{level}_total.csv", index_col=0, parse_dates=True)
        if tot is None:
            continue
        m = mv.reindex(tot.index, method="ffill")
        q1, q2 = m.quantile([1 / 3, 2 / 3])
        rows.append({"Level": level, "Calm": tot[m <= q1].total_connectedness.mean(),
                     "Middle": tot[(m > q1) & (m < q2)].total_connectedness.mean(),
                     "Stressed": tot[m >= q2].total_connectedness.mean(), "Windows": len(tot)})
    return pd.DataFrame(rows).round(1)


@_dark
def net_bar_fig(level="sector", top=15):
    net = _read(f"connectedness_{level}_net.csv", index_col=0, parse_dates=True)
    if net is None:
        return None, None
    last = net.iloc[-1].dropna().sort_values()
    sel = pd.concat([last.head(top // 2), last.tail(top - top // 2)]) if len(last) > top else last
    fig, ax = plt.subplots(figsize=(8, 0.32 * len(sel) + 1))
    ax.barh(sel.index, sel.values, color=[C_UP if v > 0 else C_DOWN for v in sel.values])
    ax.axvline(0, color=MUTED, lw=0.8)
    ax.set_xlabel("Net transmission = TO others − FROM others (percentage points)")
    ax.set_title(f"{level.title()} level, window ending {net.index[-1].date()}  (red = net transmitter)", fontsize=10)
    fig.tight_layout()
    return fig, net.index[-1]


def transmission_matrix(level="stock", only_transmitters=False):
    """Pairwise shock-transmission matrix arranged for display (presentation only, nothing is recalculated).
    Rows = FROM (sending) node, columns = TO (receiving) node. Cell = percentage of the receiver's forecast-error
    variance explained by shocks from the sender (generalized FEVD, latest window). The saved file stores
    row i / column j = share of i's variance due to j, so it is TRANSPOSED here. The diagonal (own-variance share) is blank.
    only_transmitters=True keeps just the NET transmitters (TO > FROM, judged on the full matrix) on both axes; cell values are unchanged."""
    pw = _read(f"connectedness_{level}_pairwise_latest.csv", index_col=0)
    if pw is None:
        return None
    m = pw.T.astype(float)
    same = np.asarray(m.index, dtype=object)[:, None] == np.asarray(m.columns, dtype=object)[None, :]   # diagonal: sender == receiver
    m = m.mask(pd.DataFrame(same, index=m.index, columns=m.columns))
    if only_transmitters:
        tot = transmission_totals(level)
        keep = list(tot.index[tot["net"] > 0])
        m = m.loc[keep, keep]
    m.index.name, m.columns.name = "From", "To"
    return m


def transmission_from(ticker, level="stock"):
    """One row of transmission_matrix(): the shocks the selected node SENDS to every other node (percent), strongest first.
    The node's own column (diagonal) is dropped. Presentation only, nothing is recalculated."""
    m = transmission_matrix(level)
    if m is None or ticker not in m.index:
        return None
    row = m.loc[[ticker]].drop(columns=[ticker])
    return row[list(row.iloc[0].sort_values(ascending=False).index)]


def transmission_totals(level="stock"):
    """TO / FROM / NET per node in percentage points, from the same pairwise matrix and with the same formula as
    network_fig() and src/analysis/rolling_connectedness.py (diagonal removed; TO = column sums, FROM = row sums, NET = TO - FROM)."""
    pw = _read(f"connectedness_{level}_pairwise_latest.csv", index_col=0)
    if pw is None:
        return None
    M = pw.values.astype(float).copy()
    np.fill_diagonal(M, 0)
    out = pd.DataFrame({"transmitted": M.sum(axis=0), "received": M.sum(axis=1)}, index=pw.index)
    out["net"] = out["transmitted"] - out["received"]
    return out


@_dark
def network_fig(level="sector", edge_quantile=0.90, only_transmitters=False):
    pw = _read(f"connectedness_{level}_pairwise_latest.csv", index_col=0)
    if pw is None:
        return None
    M = pw.values.copy()
    np.fill_diagonal(M, 0)
    net_full = pd.Series(M.sum(axis=0) - M.sum(axis=1), index=pw.index)      # net transmission on the FULL matrix
    if only_transmitters:                                                    # keep only net transmitters (TO > FROM); other stocks are dropped
        sel = np.where(net_full.values > 0)[0]
        if len(sel) < 2:
            return None
        M, pw = M[np.ix_(sel, sel)], pw.iloc[sel, sel]
    thr = np.quantile(M[M > 0], edge_quantile)
    G = nx.DiGraph()
    G.add_nodes_from(pw.index)
    for i, a in enumerate(pw.index):          # row i = share of i's variance due to column j  =>  edge j -> i
        for j, b in enumerate(pw.columns):
            if M[i, j] >= thr:
                G.add_edge(b, a, w=M[i, j])
    to_, from_ = M.sum(axis=0), M.sum(axis=1)
    net = net_full.reindex(pw.index) if only_transmitters else pd.Series(to_ - from_, index=pw.index)
    pos = nx.circular_layout(G) if len(G) <= 20 else nx.spring_layout(G, seed=7, k=0.9)
    fig, ax = plt.subplots(figsize=(8.5, 7))
    nx.draw_networkx_nodes(G, pos, ax=ax, node_size=(200 + 12 * np.abs(net.reindex(G.nodes).values)),
                           node_color=net.reindex(G.nodes).values, cmap="coolwarm", vmin=-net.abs().max(), vmax=net.abs().max())
    nx.draw_networkx_labels(G, pos, ax=ax, font_size=7, font_color=TEXT,
                            bbox=dict(boxstyle="round,pad=0.15", fc=PANEL, ec="none", alpha=0.75))
    w = [G[u][v]["w"] for u, v in G.edges]
    nx.draw_networkx_edges(G, pos, ax=ax, width=[0.5 + 4 * x / max(w) for x in w] if w else 1, alpha=0.55, edge_color=MUTED,
                           arrows=True, arrowsize=10, connectionstyle="arc3,rad=0.1")
    scope, brk = ("net transmitters only; ", "\n") if only_transmitters else ("", "")
    ax.set_title(f"{level.title()} shock-transmission network ({scope}latest window;{brk} arrows point from transmitter to receiver; "
                 f"strongest {int((1 - edge_quantile) * 100)}% of pairs; red = net transmitter)", fontsize=9)
    ax.axis("off")
    fig.tight_layout()
    return fig


def stress_replay():
    p = load_prices()
    r = np.log(p.ffill(limit=5)).diff().where(p.notna())
    tot = _read("connectedness_sector_total.csv", index_col=0, parse_dates=True)
    rows = []
    for name, (a, b) in STRESS_WINDOWS.items():
        w = r.loc[a:b]
        pw = p.loc[a:b]
        dd = (pw / pw.cummax() - 1).min()
        rows.append({"Window": name, "Trading days": len(w),
                     "Avg realized vol (ann. %)": float((w ** 2).mean().pipe(np.sqrt).mean() * np.sqrt(252) * 100),
                     "Median max drawdown %": float(dd.median() * 100),
                     "Worst stock (drawdown %)": f"{dd.idxmin()} ({dd.min() * 100:.0f}%)",
                     "Avg sector connectedness %": float(tot.loc[a:b, "total_connectedness"].mean()) if tot is not None and len(tot.loc[a:b]) else np.nan})
    return pd.DataFrame(rows).round(1)


# ------------------------------------------------------------------ evaluation
def vol_eval():
    r, c = _read("vol_baseline_results_masked.csv"), _read("vol_model_comparisons_masked.csv")
    return r, c


def event_eval():
    rs, cs = [], []
    for k in HOR:
        r, c = _read(f"event_model_results_{k}.csv"), _read(f"event_model_comparisons_{k}.csv")
        if r is not None:
            rs.append(r); cs.append(c)
    return (pd.concat(rs) if rs else None), (pd.concat(cs) if cs else None)


VULN_NOTE = ("Descriptive indicator, not a validated prediction: an equal-weight average of z-scores of promoter-pledge % (a single 19-Sep-2026 "
             "snapshot), F&O ban-list frequency and circuit-type move frequency over the whole history. The pledge export does not contain a row for "
             "every current constituent; absent rows are not verified zero-pledge observations. The original circuit-frequency source is unavailable. "
             "It uses whole-sample data, has not been tested against future outcomes and is not an input to any forecasting model.")
NEWS_NOTE = ("News here means NSE corporate announcements, summarised as counts, NSE announcement categories (event types) and novelty. "
             "No sentiment (positive/negative tone) is computed or shown.")


def consistency_report():
    """Do the files the dashboard shows belong together and are they the latest valid outputs? Returns a list of dicts."""
    from news_gate import gate_detail
    rows = []

    def add(check, ok, detail):
        rows.append({"Check": check, "Status": "UNKNOWN" if ok is None else ("PASS" if bool(ok) else "FAIL"), "Detail": detail})

    px = _p(PROC, "prices_wide.csv")
    p = pd.read_csv(px, parse_dates=["Date"])
    p = p[p.Date.dt.dayofweek < 5]
    end = p.Date.max()
    f = load_forecasts()
    m = load_meta()
    add("Forecasts are for the latest price date", (not f.empty) and (f["asof_price_date"] == str(end.date())).all(),
        f"prices end {end.date()}; forecasts as of {f['asof_price_date'].iloc[0] if len(f) else 'n/a'}")
    add("Metadata matches the price file", m.get("asof_price_date") == str(end.date()), f"metadata as-of {m.get('asof_price_date')}")
    for lv in ("sector", "stock"):
        t = _read(f"connectedness_{lv}_total.csv", index_col=0, parse_dates=True)
        add(f"Connectedness ({lv}) ends on the latest price date", None if t is None else bool(t.index.max() == end),
            "missing" if t is None else f"last window ends {t.index.max().date()}")
    fc, pm = _p(RES, "current_forecasts.csv"), px
    if os.path.exists(fc):
        forecast_date = f["asof_price_date"].iloc[0] if len(f) else None
        add("Forecast file matches the price data date", forecast_date == str(end.date()),
            f"forecasts as of {forecast_date or 'n/a'} | prices end {end.date()}")
    chk = _p(RES, "pipeline_check.json")
    if os.path.exists(chk):
        c = json.load(open(chk))
        add("Last pipeline check reports no issues", c.get("info", {}).get("issues_count") == 0 and c.get("info", {}).get("price_end") == str(end.date()),
            f"issues {c.get('info', {}).get('issues_count')} on price end {c.get('info', {}).get('price_end')}")
    else:
        add("Last pipeline check reports no issues", None, "tools/check_pipeline.py has not been run")
    # news
    nf_ = _p(PROC, "news_daily_features.csv")
    add("News features exist", True if os.path.exists(nf_) else None, file_stamp(nf_) if os.path.exists(nf_) else "missing (news is optional)")
    ev_files = [_p(RES, "vol_model_comparisons_masked_news.csv")] + [_p(RES, f"event_model_comparisons_{k}_news.csv") for k in HOR]
    have = [os.path.exists(x) for x in ev_files]
    add("Model C evaluation exists for all six tasks", True if all(have) else None, f"{sum(have)}/4 result files present" + ("" if all(have) else " (evaluation not run)"))
    if os.path.exists(nf_) and all(have):
        add("Model C evaluation is newer than the news features", min(os.path.getmtime(x) for x in ev_files) >= os.path.getmtime(nf_),
            "re-run the news evaluation if this fails")
    det = gate_detail(RES, list(HOR))
    mg = m.get("news_model_gate")
    recomputed = {k: v["use_model_c"] for k, v in det.items()}
    add("Recorded news gate equals the gate recomputed from the results", mg == recomputed, f"recorded {mg} | recomputed {recomputed}")
    used_c = [c for c in f.columns if c.startswith("model_")] if len(f) else []
    live_c = sorted({v for c in used_c for v in f[c].unique() if v == "C"})
    allowed = any(v["use_model_c"] for v in det.values())
    add("Live forecasts use exactly the models the gate allows", bool(live_c) == allowed,
        ("gate allows Model C and live forecasts use it" if live_c else "gate allows no Model C; live forecasts use only Model A/B") if bool(live_c) == allowed else
        ("live forecasts use Model C although the gate does not allow it" if live_c else
         "gate allows Model C but the live forecasts do not use it (news features missing, or the as-of step was not re-run)"))
    return rows


# ------------------------------------------------------------------ news
def news_eval():
    """Model C (news) vs Model B comparisons, if the news evaluation has been run."""
    rows = []
    vc = _read("vol_model_comparisons_masked_news.csv")
    if vc is not None:
        v = vc[vc.comparison == "C_HAR_ols - B_HAR_ols"]
        rows += [{"Task": "Volatility (QLIKE)", "Horizon": r.horizon, "C - B": r.dQLIKE, "CI low": r.CI_lo, "CI high": r.CI_hi} for r in v.itertuples()]
    for k in HOR:
        ec = _read(f"event_model_comparisons_{k}_news.csv")
        if ec is not None:
            e = ec[(ec.comparison == "C_logit - B_logit") & (ec.metric == "Brier")]
            rows += [{"Task": "Extreme event (Brier)", "Horizon": r.horizon, "C - B": r.diff, "CI low": r.CI_lo, "CI high": r.CI_hi} for r in e.itertuples()]
    if not rows:
        return None
    d = pd.DataFrame(rows)
    d["Verdict"] = ["news better (supported)" if h < 0 else ("news worse (supported)" if lo > 0 else "no reliable difference") for lo, h in zip(d["CI low"], d["CI high"])]
    return d.round(3)


def news_status():
    """Currency of the news layer: how far announcements were fetched, when features were built, which models may use news."""
    st_ = {}
    state = _p(RAW, "news", "_state.json")
    if os.path.exists(state):
        d = json.load(open(state))
        if d:
            st_["fetched_through_min"], st_["fetched_through_max"], st_["stocks_fetched"] = min(d.values()), max(d.values()), len(d)
    nf_ = _p(PROC, "news_daily_features.csv")
    st_["features_built"] = file_stamp(nf_) if os.path.exists(nf_) else None
    st_["gate"] = load_meta().get("news_model_gate")
    return st_


def news_available():
    return os.path.exists(_p(PROC, "news_daily_features.csv"))


def news_ticker_frame(ticker):
    if not news_available():
        return None
    n = pd.read_csv(_p(PROC, "news_daily_features.csv"), parse_dates=["date"])
    return n[n.ticker == ticker].set_index("date")


def recent_announcements(ticker, n=15):
    """Latest announcements from the raw cache (needs the news pipeline to have run)."""
    import sys
    sys.path.insert(0, _p(ROOT, "src", "news"))
    import news_features as nf
    files = glob.glob(_p(RAW, "news", f"{ticker.replace('&', '_')}_*.json"))
    if not files:
        return None
    df = nf.normalize_records(files)
    return df.sort_values("ts", ascending=False).head(n)[["ts", "text"]] if len(df) else None


if __name__ == "__main__":
    print("status:", status_messages())
    f = load_forecasts()
    print("forecast rows:", len(f))
    t = f.iloc[0]["ticker"]
    print("sample flags:", flags_for(f.iloc[0]))
    for name, fn in (("stock_chart", lambda: stock_chart(t)), ("total_sector", lambda: connectedness_total_fig("sector")),
                     ("total_stock", lambda: connectedness_total_fig("stock")), ("net_sector", lambda: net_bar_fig("sector")[0]),
                     ("net_stock", lambda: net_bar_fig("stock")[0]), ("network_sector", lambda: network_fig("sector")),
                     ("network_stock", lambda: network_fig("stock", 0.97))):
        fig = fn()
        print(name, "ok" if fig is not None else "NONE")
        plt.close("all")
    print(regime_table().to_string(index=False))
    print(stress_replay().to_string(index=False))
    print(forecast_frame(f.iloc[0]).round(3).to_string(index=False))
