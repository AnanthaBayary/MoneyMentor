"""MoneyMentor investor-first Streamlit dashboard.
Run from project root: streamlit run app/dashboard.py
The existing research calculations and data_access layer are retained; this file only changes how results are shown.
Theme colours live in .streamlit/config.toml; the CSS below only styles the custom cards and pills.
"""
import math
import os
import sys
from datetime import date

import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.ticker import MaxNLocator
import numpy as np
import pandas as pd
import streamlit as st

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src", "dashboard"))
import data_access as da  # noqa: E402

st.set_page_config(page_title="MoneyMentor | Investor Risk Overview", page_icon="📊", layout="wide")

# ---------------------------- visual system ----------------------------
NAVY, NAVY_2 = "#101B2D", "#17263B"

st.markdown(f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=Manrope:wght@500;600;700;800&display=swap');
:root {{
  --mm-panel: #111D2E; --mm-panel-2: #17263B; --mm-border: #26364B;
  --mm-text: #E8EEF7; --mm-muted: #A7B4C6; --mm-teal: #42C6AE;
}}
html, body, [class*="css"] {{ font-family: 'DM Sans', sans-serif; }}
[data-testid="stMainBlockContainer"] {{ padding-top: 2rem; padding-bottom: 3rem; max-width: 1440px; }}
.mm-hero {{ background: linear-gradient(120deg, {NAVY} 0%, {NAVY_2} 72%, #1B4651 100%); padding: 1.6rem 1.8rem; border:1px solid #29445A; border-radius: 22px; margin-bottom: 1.1rem; }}
.mm-kicker {{ color: #A9C7D0; font-size: .86rem; font-weight: 600; }}
.mm-hero h1 {{ color: #FFFFFF; font-family: Manrope, sans-serif; font-size: 2.05rem; margin: .3rem 0; font-weight: 800; }}
.mm-hero p {{ color: #D1DCE8; margin: 0; font-size: .98rem; max-width: 62ch; }}
.mm-card {{ background: var(--mm-panel); border: 1px solid var(--mm-border); border-radius: 16px; padding: 1rem 1.1rem; min-height: 104px; }}
.mm-label {{ color: var(--mm-muted); font-size: .8rem; font-weight: 600; }}
.mm-value {{ color: #F4F7FB; font-family: Manrope, sans-serif; font-size: 1.55rem; font-weight: 800; margin-top: .2rem; line-height: 1.25; }}
.mm-sub {{ color: var(--mm-muted); font-size: .78rem; margin-top: .15rem; }}
.mm-section {{ color: #F4F7FB; font-family: Manrope, sans-serif; font-weight: 800; font-size: 1.12rem; margin: 1rem 0 .15rem 0; }}
.mm-muted {{ color: var(--mm-muted); font-size: .88rem; margin-bottom: .4rem; }}
.mm-pill {{ display:inline-block; border-radius:999px; padding:.22rem .65rem; font-size:.78rem; font-weight:700; }}
.mm-high {{ background:#542B32; color:#FFB4B4; }} .mm-elevated {{ background:#594522; color:#FFD98A; }} .mm-low {{ background:#16483D; color:#8CE5C5; }}
div[data-testid="stMetric"] {{ background: var(--mm-panel); border:1px solid var(--mm-border); padding:.85rem 1rem; border-radius:15px; }}
.stTabs [data-baseweb="tab-list"] {{ gap: .35rem; border-bottom:1px solid var(--mm-border); flex-wrap: wrap; }}
.stTabs [data-baseweb="tab"] {{ background: var(--mm-panel); border:1px solid var(--mm-border); border-bottom:0; border-radius:10px 10px 0 0; padding:.55rem 1rem; }}
.stTabs [aria-selected="true"] {{ background: var(--mm-panel-2); }}
@media (max-width: 800px) {{ .mm-hero h1 {{font-size:1.55rem;}} .mm-hero {{padding:1.2rem;}} }}
</style>
""", unsafe_allow_html=True)

# ---------------------------- constants ----------------------------
HORIZONS = [("Short term", "short_20d", 20, "About 1 month"),
            ("Medium term", "medium_63d", 63, "About 3 months"),
            ("Longer term", "long_126d", 126, "About 6 months")]
ATTN_LABEL = {"High": "High attention", "Elevated": "Elevated attention", "Low": "Lower attention"}
LEVEL_RULE = ("Attention level = how many of the five warning signals are on: "
              "0–1 signals = lower, 2 = elevated, 3 or more = high.")
EXTREME_DEF = ("An extreme move is a daily price change, up or down, larger than 3 times that stock's own trailing 252-session standard "
               "deviation of daily returns. The chance shown is the probability of at least one such day within the horizon. "
               "It is not the probability of losing money and says nothing about direction. Longer windows contain more trading days, "
               "so every stock's chance rises with the horizon: compare stocks on the same horizon, not one horizon against another.")


# ---------------------------- helpers ----------------------------
def _stretch(fn, *args, **kw):
    """Full-width rendering that works on both older and newer Streamlit releases."""
    try:
        return fn(*args, width="stretch", **kw)
    except Exception:
        return fn(*args, use_container_width=True, **kw)


def show(fig):
    if fig is not None:
        _stretch(st.pyplot, fig)
        plt.close(fig)


@st.cache_data(show_spinner=False, ttl=300)
def _forecasts():
    return da.load_forecasts()


@st.cache_data(show_spinner=False, ttl=300)
def _expl():
    return da.load_explanations()


@st.cache_data(show_spinner=False, ttl=900)
def _market_vol():
    """Equal-weight market volatility now vs its 1-year median (annualized %)."""
    try:
        mv = da.market_vol().dropna()
        return float(mv.iloc[-1]), float(mv.iloc[-252:].median())
    except Exception:
        return None


@st.cache_data(show_spinner=False, ttl=300)
def _sector_net_latest():
    try:
        net = da._read("connectedness_sector_net.csv", index_col=0, parse_dates=True)
        return None if net is None or net.empty else net.iloc[-1].dropna().sort_values(ascending=False)
    except Exception:
        return None


def pct(value, digits=1):
    try:
        return f"{float(value):.{digits}f}%"
    except (TypeError, ValueError):
        return "—"


def probability(value):
    try:
        return f"{float(value) * 100:.0f}%"
    except (TypeError, ValueError):
        return "—"


def horizon_volatility(value, trading_days):
    try:
        return float(value) * math.sqrt(trading_days / 252)
    except (TypeError, ValueError):
        return float("nan")


def swing(value):
    return "—" if value is None or (isinstance(value, float) and math.isnan(value)) else f"{value:.1f}%"


def below_high(drawdown_log):
    """drawdown_1y is a log return vs the 1-year high; show it as a plain percentage below that high."""
    try:
        drop = (1 - math.exp(float(drawdown_log))) * 100
    except (TypeError, ValueError):
        return "—"
    if math.isnan(drop):
        return "—"
    return "At 1-year high" if drop < 0.05 else f"−{drop:.1f}%"


def rank_note(series, value):
    """Where one stock sits among the 50, in words."""
    try:
        v, vals = float(value), series.astype(float).dropna()
        others = len(vals) - 1                      # the stock itself is not compared with itself
        share = float((vals < v).sum() / others * 100)
    except (TypeError, ValueError, ZeroDivisionError):
        return ""
    return (f"higher than {share:.0f}% of the other Nifty 50 stocks" if share >= 50
            else f"lower than {100 - share:.0f}% of the other Nifty 50 stocks")


def risk_pill(level):
    key = str(level).strip().title()
    css = {"High": "mm-high", "Elevated": "mm-elevated"}.get(key, "mm-low")
    st.markdown(f'<span class="mm-pill {css}">{ATTN_LABEL.get(key, ATTN_LABEL["Low"])}</span>', unsafe_allow_html=True)


def card(label, value, note=""):
    st.markdown(f'<div class="mm-card"><div class="mm-label">{label}</div><div class="mm-value">{value}</div><div class="mm-sub">{note}</div></div>', unsafe_allow_html=True)


def clean_company(row):
    return str(row.get("company") or row.get("ticker") or "Selected company")


def company_table(df):
    """One consistent, sortable company table (used by the shortlist and the full list)."""
    def col(name):
        return df[name] if name in df else pd.Series(float("nan"), index=df.index)
    out = pd.DataFrame({
        "Company": col("company"), "Symbol": col("ticker"), "Sector": col("sector"),
        "Attention": col("warning_level").map(ATTN_LABEL), "Signals": col("n_flags"),
        "Expected swing, 1 month (%)": col("vol_fc_short_20d").map(lambda v: horizon_volatility(v, 20)),
        "Extreme-move chance, 1 month (%)": col("event_prob_short_20d") * 100,
        "Recent volatility (ann. %)": col("rv21_now"),
    })
    return out.reset_index(drop=True)


TABLE_CFG = {
    "Expected swing, 1 month (%)": st.column_config.NumberColumn(format="%.1f", help="Annualized forecast scaled to about 1 month."),
    "Extreme-move chance, 1 month (%)": st.column_config.NumberColumn(format="%.0f", help=EXTREME_DEF),
    "Recent volatility (ann. %)": st.column_config.NumberColumn(format="%.1f", help="21-day realized volatility, annualized."),
}


def attention_by_sector_fig(frame):
    """Stacked bars: how many High / Elevated stocks each sector has."""
    d = frame[frame["warning_level"].isin(["High", "Elevated"])]
    if d.empty or "sector" not in d:
        return None
    t = pd.crosstab(d["sector"], d["warning_level"]).reindex(columns=["High", "Elevated"], fill_value=0)
    t = t.loc[t.sum(axis=1).sort_values().index]
    with plt.rc_context(da.DARK_RC):
        fig, ax = plt.subplots(figsize=(6.2, 0.45 * len(t) + 1.2))
        ax.barh(t.index, t["High"], color=da.C_UP, label="High")
        ax.barh(t.index, t["Elevated"], left=t["High"], color="#E8B84A", label="Elevated")
        ax.xaxis.set_major_locator(MaxNLocator(integer=True))
        ax.set_xlabel("Number of companies")
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        ax.legend(fontsize=8, loc="lower right")
        fig.tight_layout()
    return fig


def matrix_view(m, vmax=None):
    """Heat-shaded copy of the From x To matrix. Shading is capped at the 99th percentile so the pattern stays visible."""
    try:
        cmap = LinearSegmentedColormap.from_list("mm_heat", [da.PANEL, da.C_UP])
        vmax = float(np.nanpercentile(m.values, 99)) if vmax is None else vmax
        return m.style.format("{:.1f}", na_rep="").background_gradient(cmap=cmap, vmin=0, vmax=vmax, axis=None)
    except Exception:
        return m.round(1)


def meta_value(v):
    if isinstance(v, dict):
        return "; ".join(f"{k}: {meta_value(x)}" for k, x in v.items())
    if isinstance(v, (list, tuple)):
        return ", ".join(meta_value(x) for x in v)
    return "—" if v is None else str(v)


@st.cache_data(show_spinner=False, ttl=300)
def _news_last_date():
    try:
        d = pd.read_csv(os.path.join(da.PROC, "news_daily_features.csv"), usecols=["date"])
        return str(d["date"].max())
    except Exception:
        return None


def data_dates(meta_):
    """(label, ISO date or None) for every input the page depends on, so each shows its own latest date."""
    return [("Prices", meta_.get("asof_price_date")),
            ("Forecasts", meta_.get("run_date")),
            ("Connectedness", meta_.get("connectedness_window_end")),
            ("F&O ban list", meta_.get("fo_ban_file_last_date")),
            ("News", _news_last_date())]


def days_old(iso):
    try:
        return (date.today() - date.fromisoformat(str(iso)[:10])).days
    except (TypeError, ValueError):
        return None


def freshness_warnings(meta_):
    out, price_age = [], days_old(meta_.get("asof_price_date"))
    if price_age is not None and price_age > 4:       # more than a weekend plus a holiday
        out.append(("warning", f"Forecasts use prices up to {meta_.get('asof_price_date')}, which is {price_age} days ago. "
                    "Refresh before relying on them: run `python src/automation/daily_job.py --force` (prices, ban list, news, connectedness and forecasts, in the right order)."))
    price_date = str(meta_.get("asof_price_date") or "")[:10]
    lagging = [f"{k} ({v})" for k, v in data_dates(meta_) if v and price_date and str(v)[:10] < price_date
               and k not in ("Prices", "Forecasts")]
    if lagging:
        out.append(("info", "These inputs are older than the price data: " + ", ".join(lagging) + ". Prices and forecasts are unaffected. To refresh these too, run `python src/automation/daily_job.py --force`; "
                      "`python run_all.py --steps asof` alone only refreshes the forecasts."))
    return out


# ---------------------------- data ----------------------------
F = _forecasts()
meta = da.load_meta()
if F.empty:
    st.error("No forecast data is available yet. Run `python src/pipeline/run_asof.py` from the project root.")
    st.stop()

F = F.copy()
F["company"] = F["company"].fillna(F["ticker"])
F["label"] = F["company"].astype(str) + "  ·  " + F["ticker"].astype(str)
F = F.sort_values("company")
LABELS = F["label"].tolist()
TICKER_LABEL = dict(zip(F["ticker"], F["label"]))

# One shared company selection: choosing a stock on any tab carries over to the others.
if "sel_ticker" not in st.session_state:
    st.session_state["sel_ticker"] = F["ticker"].iloc[0]


def _sync_selection(key):
    st.session_state["sel_ticker"] = st.session_state[key].split("·")[-1].strip()


def stock_picker(label, key, hide_label=False):
    st.session_state[key] = TICKER_LABEL.get(st.session_state["sel_ticker"], LABELS[0])
    choice = st.selectbox(label, LABELS, key=key, on_change=_sync_selection, args=(key,),
                          label_visibility="collapsed" if hide_label else "visible")
    return choice.split("·")[-1].strip()


# Sidebar: keep operational controls quiet and secondary.
st.sidebar.markdown("## MoneyMentor")
st.sidebar.caption("Investor risk intelligence")
if _stretch(st.sidebar.button, "↻ Refresh dashboard"):
    st.cache_data.clear()
    st.rerun()
st.sidebar.caption("Figures reload from the project files every 5 minutes. Use the button to reload now.")
with st.sidebar.expander("Data update status"):
    au = da.automation_status()
    st.write("Update mode:", "Local scheduler" if au["scheduler_running"] else "Scheduled or manual job")
    st.write("Last daily job:", au["last_run"] or "Not recorded")
    st.write("Last job status:", au["job_status"])
    if au.get("data_quality"):
        st.write("Data quality:", au["data_quality"].get("status", "unknown"))
    for name, status, secs in au["steps"]:
        st.write(f"• {name}: {status} ({secs}s)")
for level, msg in da.status_messages():
    {"error": st.error, "warning": st.warning, "info": st.info}[level](msg)

# Investor-first navigation. Research material remains available but secondary.
tabs = st.tabs(["Overview", "Explore a stock", "Market connections", "News & events", "Research & methods"])

# ---------------------------- OVERVIEW ----------------------------
with tabs[0]:
    asof = meta.get("asof_price_date", "Date unavailable")
    st.markdown('''<div class="mm-hero">
      <div class="mm-kicker">Nifty 50 risk overview</div>
      <h1>See risk more clearly.</h1>
      <p>A simple view of changing stock risk, unusual activity and market connections — to help you know what deserves attention.</p>
    </div>''', unsafe_allow_html=True)
    strip = "  ·  ".join(f"{k}: **{v or 'not available'}**" for k, v in data_dates(meta))
    st.caption("Data as of — " + strip)
    for level, text in freshness_warnings(meta):
        (st.warning if level == "warning" else st.info)(text)

    total = len(F)
    levels = F["warning_level"].astype(str)
    high_n, elevated_n = int((levels == "High").sum()), int((levels == "Elevated").sum())
    rising_n = int(F["flag_rising_volatility"].sum()) if "flag_rising_volatility" in F else 0
    mv, net_latest = _market_vol(), _sector_net_latest()

    a, b, c, d = st.columns(4)
    with a:
        card("Need attention", f"{high_n + elevated_n} of {total}", f"{high_n} high · {elevated_n} elevated (2+ signals)")
    with b:
        card("Rising volatility", f"{rising_n}", "stocks above 1.5× their 1-year normal")
    with c:
        if mv:
            card("Market volatility", f"{mv[0]:.1f}%", f"1-year median {mv[1]:.1f}% (annualized)")
        else:
            card("Market volatility", "—", "Not available")
    with d:
        if net_latest is not None:
            card("Top volatility sender", str(net_latest.index[0]), f"Sends {net_latest.iloc[0]:.0f} points more than it receives")
        else:
            card("Top volatility sender", "—", "Not available")

    st.markdown('<div class="mm-section">Start with a company</div>', unsafe_allow_html=True)
    st.markdown('<div class="mm-muted">Search a stock to see its risk outlook across three time horizons.</div>', unsafe_allow_html=True)
    selected_ticker = stock_picker("Find a company or ticker", "overview_stock", hide_label=True)
    selected = F[F.ticker == selected_ticker].iloc[0]

    left, right = st.columns([1.05, 1.45], gap="large")
    with left:
        st.markdown(f"### {clean_company(selected)}")
        st.caption(f"{selected_ticker}  ·  {selected.get('sector', 'Sector unavailable')}")
        risk_pill(selected.get("warning_level", "Low"))
        flags = da.flags_for(selected)
        if flags:
            st.markdown(f"**Signals currently on ({len(flags)} of 5)**")
            for flag in flags:
                st.write(f"• {flag}")
        else:
            st.success("No warning signals are on for this stock.")
        st.caption(LEVEL_RULE)
        if int(selected.get("stale_price", 0) or 0) == 1:
            st.warning(f"Price data for this stock is behind the latest market date ({selected.get('last_price_date')}).")
    with right:
        st.markdown("**Risk outlook**")
        horizon_cols = st.columns(3)
        for col, (label, key, trading_days, duration) in zip(horizon_cols, HORIZONS):
            with col:
                vol = selected.get(f"vol_fc_{key}")
                event = selected.get(f"event_prob_{key}")
                st.metric(label, swing(horizon_volatility(vol, trading_days)), help=f"{duration}. Expected size of price swings, not their direction.")
                st.caption(f"Extreme-move chance **{probability(event)}** — {rank_note(F[f'event_prob_{key}'], event)}")
        st.caption("Expected swing is the annualized forecast scaled to each horizon (annualized forecast × sqrt(trading days / 252)). "
                   "It is an approximate one-standard-deviation fluctuation, not a guaranteed maximum and not a prediction of price direction. "
                   "Annualized values are in the table on the next tab.")
        st.caption(EXTREME_DEF)

    st.markdown('<div class="mm-section">Stocks that may deserve attention</div>', unsafe_allow_html=True)
    st.markdown('<div class="mm-muted">A monitoring shortlist based on the project\'s warning rules — not a buy or sell list. Click a column to sort.</div>', unsafe_allow_html=True)
    sort_cols = [c for c in ["n_flags", "event_prob_short_20d"] if c in F.columns]
    watch = F.sort_values(sort_cols, ascending=[False] * len(sort_cols)).head(6)
    _stretch(st.dataframe, company_table(watch), hide_index=True, column_config=TABLE_CFG)

    with st.expander(f"See all {total} companies"):
        sectors = sorted(F["sector"].dropna().unique()) if "sector" in F else []
        picked = st.multiselect("Filter by sector (leave empty for all)", sectors, default=[])
        full = company_table(F[F["sector"].isin(picked)] if picked else F)
        _stretch(st.dataframe, full, hide_index=True, column_config=TABLE_CFG)
        st.download_button("Download as CSV", data=full.to_csv(index=False).encode("utf-8"),
                           file_name="nifty50_risk_overview.csv", mime="text/csv")

    st.markdown('<div class="mm-section">What is happening across the market?</div>', unsafe_allow_html=True)
    m1, m2 = st.columns(2, gap="large")
    with m1:
        st.markdown("**Where the attention is**")
        fig = attention_by_sector_fig(F)
        if fig is not None:
            show(fig)
            st.caption("Companies with two or more warning signals, grouped by sector.")
        else:
            st.success("No company currently has two or more warning signals.")
    with m2:
        st.markdown("**Sectors sending and receiving volatility**")
        fig, dt = da.net_bar_fig("sector")
        if fig is not None:
            show(fig)
            st.caption(f"Latest window ending {dt.date()}. Red sectors send more volatility to others than they receive; blue sectors receive more. "
                       "A statistical association, not proof of cause and effect.")
        else:
            st.info("Sector connection data is not available.")

    with st.expander("How should I read this page?"):
        st.markdown("""
        - **Attention levels:** count how many of five warning signals are on. High = 3 or more, Elevated = 2, Lower = 0 or 1. A lower level can still list one signal and never means a stock is risk-free.
        - **Expected swing:** the likely size of price fluctuations over the horizon. It is not a prediction of whether the share price will rise or fall.
        - **Extreme-move chance:** the model's probability of at least one daily move (up or down) larger than 3 times the stock's own trailing 252-session standard deviation within the horizon. It is not the probability of losing money. The "higher/lower than X% of the other Nifty 50 stocks" note compares the stock with the other 49; longer horizons are always higher.
        - **Market connections:** statistical relationships between volatility across stocks or sectors, not confirmed cause-and-effect links.
        """)
    st.info("MoneyMentor provides risk information for research and monitoring. It does not provide personalized investment advice or guaranteed trading signals. Data availability and model limitations may affect results.")

# ---------------------------- STOCK EXPLORER ----------------------------
with tabs[1]:
    ticker = stock_picker("Select a company", "detail_stock")
    row = F[F.ticker == ticker].iloc[0]
    st.title(clean_company(row))
    st.caption(f"{ticker} · {row.get('sector', 'Sector unavailable')} · Data as of {meta.get('asof_price_date')}")
    risk_pill(row.get("warning_level", "Low"))
    a, b, c = st.columns(3)
    a.metric("Recent volatility", pct(row.get("rv21_now")), help="21-day realized volatility, annualized. The chart below compares it with its 1-year median.")
    b.metric("Below 1-year high", below_high(row.get("drawdown_1y")))
    c.metric("Warning signals on", f"{int(row.get('n_flags', 0))} of 5", help=LEVEL_RULE)
    if int(row.get("stale_price", 0) or 0) == 1:
        st.warning(f"Latest available price for this stock is {row.get('last_price_date')} and is {int(row.get('price_days_behind', 0))} days behind the market data date.")
    flags = da.flags_for(row)
    st.markdown("**Signals to be aware of**")
    if flags:
        for flag in flags:
            st.write(f"• {flag}")
    else:
        st.success("No warning signals are on for this stock.")
    st.markdown("**Forecast outlook**")
    outlook = []
    for label, key, trading_days, duration in HORIZONS:
        vol, lo, hi = row.get(f"vol_fc_{key}"), row.get(f"vol_lo_{key}"), row.get(f"vol_hi_{key}")
        event = row.get(f"event_prob_{key}")
        note = rank_note(F[f"event_prob_{key}"], event)
        outlook.append({
            "Horizon": f"{label} ({duration.lower()})",
            "Expected swing": swing(horizon_volatility(vol, trading_days)),
            "Range of the swing estimate (80%)": f"{horizon_volatility(lo, trading_days):.1f}% – {horizon_volatility(hi, trading_days):.1f}%",
            "Extreme-move chance": probability(event),
            "Compared with the other 49 stocks": note[:1].upper() + note[1:],
        })
    _stretch(st.dataframe, pd.DataFrame(outlook), hide_index=True)
    st.caption("Forecast ranges are model estimates. They describe possible fluctuation, not expected returns or price direction. " + EXTREME_DEF)
    with st.expander("Annualized figures and models used"):
        ff = da.forecast_frame(row).copy()
        for col in ["Vol forecast (ann. %)", "80% interval low", "80% interval high"]:
            ff[col] = ff[col].map(pct)
        _stretch(st.dataframe, ff.drop(columns=["P(extreme move ≥3σ)"]), hide_index=True)
    show(da.stock_chart(ticker))
    ex = _expl()
    ex = ex[ex.ticker == ticker] if not ex.empty else ex
    if not ex.empty:
        with st.expander("Why did the model produce this outlook? (Advanced details)"):
            vx = ex[ex.task == "volatility"][["horizon", "feature", "contribution_log_vol", "effect"]]
            ev = ex[ex.task == "extreme_event"][["horizon", "feature", "contribution_log_odds", "effect"]]
            vx = vx.rename(columns={"horizon": "Horizon", "feature": "Factor", "contribution_log_vol": "Contribution (log volatility)", "effect": "Effect"})
            ev = ev.rename(columns={"horizon": "Horizon", "feature": "Factor", "contribution_log_odds": "Contribution (log odds)", "effect": "Effect"})
            st.write("Volatility model factors")
            _stretch(st.dataframe, vx.round(3), hide_index=True)
            st.write("Extreme-move model factors")
            _stretch(st.dataframe, ev.round(3), hide_index=True)
    with st.expander("Company-specific indicators (descriptive)"):
        pledge_status = row.get("pledge_source_status", "unknown")
        if pledge_status == "source_value_available_and_matches_saved":
            pledge_display = f"{float(row['pledge_pct']):.2f}% of promoter shares (source matched)"
        elif pledge_status == "source_row_present_promoter_ratio_undefined":
            pledge_display = "Not applicable: source row reports zero promoter holding; ratio is undefined"
        elif pledge_status == "not_present_in_snapshot_export":
            pledge_display = "Not reported in supplied pledge export; not assumed to be zero"
        elif pledge_status == "source_value_available_but_saved_value_mismatch":
            pledge_display = "Source mismatch — do not interpret saved pledge percentage"
        else:
            pledge_display = "Not verified"
        st.write("Promoter pledge:", pledge_display)
        st.write("F&O ban-list days in available history:", int(row.get("ban_list_freq", 0)))
        st.write("Circuit-type moves in available history:", int(row.get("circuit_freq", 0)))
        st.caption("vulnerability_score (descriptive). " + da.VULN_NOTE)

# ---------------------------- MARKET CONNECTIONS ----------------------------
with tabs[2]:
    st.title("Market connections")
    st.caption("Explore how volatility shocks pass between stocks and sectors. These are statistical relationships; connections do not prove causation.")

    level = st.radio(
        "Level",
        ["sector", "stock"],
        index=1,
        horizontal=True,
        format_func=lambda x: "Sector level" if x == "sector" else "Stock level",
        key="connections_level",
    )
    edge_q = 0.90
    # Stock level can be read as a table (default) or as the network graph. Sector level is unchanged: it keeps its network graph.
    view = st.radio("View", ["Table", "Network Graph"], horizontal=True, key="transmission_view") if level == "stock" else "Network Graph"

    if level == "stock" and view == "Table":
        st.markdown("### Stock-to-stock shock transmission matrix")
        full = da.transmission_matrix("stock")
        if full is None:
            st.info("Stock-level connectedness data is not available yet. The daily job (python start.py) creates it.")
        else:
            sender = stock_picker("Select a stock", "connections_stock")
            row = da.transmission_from(sender, "stock")
            st.caption(f"The row is {sender}, the stock sending shocks (From). The columns are the stocks receiving them (To), strongest first. "
                       f"Each cell is the percentage of the receiving stock's 10-day forecast-error variance explained by shocks from {sender} "
                       f"(generalized variance decomposition, 250-day window ending {meta.get('connectedness_window_end', 'date unavailable')}).")
            _stretch(st.dataframe, matrix_view(row, vmax=float(np.nanpercentile(full.values, 99))))
            with st.expander("How to read the shock transmission table", expanded=False):
                st.write("The row shows how strongly the selected stock transmits shocks to every other stock; the strongest links are on the left. "
                         "Darker cells mean a stronger link (shading uses the same scale for every stock, capped at the 99th percentile). "
                         "These are statistical associations, not proof of cause and effect.")
    else:
        st.markdown("### Shock transmission map")
        st.caption("Nodes are sectors or stocks. Lines show the strongest estimated volatility connections, with arrows pointing from sender to receiver. "
                   "Red nodes send more volatility than they receive; blue nodes receive more."
                   + (" At stock level only the net transmitters are shown." if level == "stock" else ""))
        network_fig = da.network_fig(level, edge_q, only_transmitters=(level == "stock"))
        if network_fig is not None:
            show(network_fig)
        else:
            st.info("The network map is not available for this selection or data window.")

    st.markdown("### Explore more market analysis")
    with st.expander("Show connectedness trend over time", expanded=False):
        show(da.connectedness_total_fig(level))

    with st.expander("Show major transmitters and receivers", expanded=False):
        fig, dt = da.net_bar_fig(level)
        show(fig)
        if dt is not None:
            st.caption(f"Latest connectedness window: {dt.date()}")

    with st.expander("Show calm vs stressed market periods", expanded=False):
        _stretch(st.dataframe, da.regime_table(), hide_index=True)

    with st.expander("Show historical stress examples", expanded=False):
        _stretch(st.dataframe, da.stress_replay(), hide_index=True)

    with st.expander("How to read the shock transmission map", expanded=False):
        st.write(
            "The network estimates how much of one participant's volatility forecast error "
            "is associated with shocks to others. A stronger connection indicates a stronger "
            "statistical relationship in the selected estimation window. It does not establish "
            "that one company or sector caused another's price movement."
        )

# ---------------------------- NEWS & EVENTS ----------------------------
with tabs[3]:
    st.title("News & company events")
    st.caption(da.NEWS_NOTE)
    gate = meta.get("news_model_gate", {})
    if gate and not any(gate.values()):
        st.info("Company announcements are shown for context. The news-augmented model is not used in current forecasts because evaluation did not show reliable improvement.")
    if not da.news_available():
        st.info("No news data is currently available in the local project data.")
    else:
        ticker = stock_picker("Choose a company", "news_stock")
        nt = da.news_ticker_frame(ticker)
        if nt is None or nt.dropna(how="all", subset=["news_n21"]).empty:
            st.warning("No announcement coverage found for this company.")
        else:
            st.markdown("**Announcement activity over time**")
            st.line_chart(nt[[c for c in ["news_n21", "news_intensity_z"] if c in nt.columns]].dropna().iloc[-750:])
            st.caption("Announcements published after 15:30 IST are attached to the next trading day.")
            recent = da.recent_announcements(ticker)
            if recent is not None and not recent.empty:
                st.markdown("**Recent company announcements**")
                _stretch(st.dataframe, recent, hide_index=True)
    with st.expander("News validation and model limitations"):
        st.write("The news layer represents NSE corporate announcement counts, categories and novelty. It does not calculate positive or negative sentiment. The news-augmented forecasting model is disabled based on the current walk-forward evaluation.")

# ---------------------------- RESEARCH & METHODS ----------------------------
with tabs[4]:
    st.title("Research & methodology")
    st.caption("Technical evaluation is retained here for transparency without crowding the investor overview.")
    st.markdown("**Data dates and model configuration**")
    items = [("Price data last date", meta.get("asof_price_date")), ("Forecast run date", meta.get("run_date")),
             ("Connectedness window end", meta.get("connectedness_window_end")), ("F&O ban file last date", meta.get("fo_ban_file_last_date")),
             ("Walk-forward evaluation end dates", meta.get("evaluation_data_end")), ("Model selection", meta.get("models")),
             ("News model gate", meta.get("news_model_gate"))]
    _stretch(st.dataframe, pd.DataFrame({"Item": [k for k, _ in items], "Value": [meta_value(v) for _, v in items]}), hide_index=True)
    st.info(meta.get("universe_note", "The current Nifty 50 constituent universe is applied retrospectively; historical index membership is not reconstructed."))
    st.markdown("**Model evaluation**")
    vr, vc = da.vol_eval()
    if vr is not None:
        with st.expander("Volatility forecasting evaluation (QLIKE; lower is better)"):
            _stretch(st.dataframe, vr.pivot(index="model", columns="horizon", values="QLIKE").round(3))
            if vc is not None:
                _stretch(st.dataframe, vc.round(3), hide_index=True)
    er, ec = da.event_eval()
    if er is not None:
        with st.expander("Extreme-event model evaluation"):
            _stretch(st.dataframe, er.drop(columns=["n"], errors="ignore").round(3), hide_index=True)
            if ec is not None:
                _stretch(st.dataframe, ec.round(3), hide_index=True)
    ne = da.news_eval()
    if ne is not None:
        with st.expander("News-augmented model comparison"):
            _stretch(st.dataframe, ne, hide_index=True)
    st.markdown("**Data and pipeline consistency**")
    _stretch(st.dataframe, pd.DataFrame(da.consistency_report()), hide_index=True)
    with st.expander("Data timestamps"):
        stamps = [(f, meta_value(da.file_stamp(os.path.join(da.RES, f)))) for f in ("current_forecasts.csv", "asof_metadata.json", "connectedness_stock_net.csv")]
        _stretch(st.dataframe, pd.DataFrame(stamps, columns=["File", "Last updated"]), hide_index=True)
    for fn in ("LIMITATIONS.md", "METHODOLOGY.md"):
        path = os.path.join(da.ROOT, "docs", fn)
        if os.path.exists(path):
            with st.expander(fn):
                st.markdown(open(path, encoding="utf-8").read())
    st.warning("MoneyMentor is a research and monitoring tool. Forecasts are statistical estimates, not guarantees or personalized investment advice.")
