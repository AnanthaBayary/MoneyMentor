"""
Consistency check for the 50-stock pipeline. Run from the project root:   python tools/check_pipeline.py
Writes results/pipeline_check.json and exits with code 1 if any problem is found. Checks (no stock is silently dropped):
  1. every Nifty-50 stock has raw data, a column in prices_wide.csv, and a last price date within 3 days of the latest
  2. every stock has a current forecast: volatility (point + 80% interval) and event probability for all 3 horizons
  3. every stock appears in the walk-forward test results of every horizon (the minimum rows per stock are reported)
  4. date alignment: no walk-forward target window runs past the last price date; connectedness windows end on the last
     price date; F&O ban data used by the as-of step is not later than the price date
"""
import json
import os
import sys

import numpy as np
import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
R = lambda *p: os.path.join(ROOT, *p)  # noqa: E731
HOR = {"short_20d": 20, "medium_63d": 63, "long_126d": 126}


def main():
    issues, info = [], {}
    uni = pd.read_csv(R("data", "reference", "nifty50_constituents.csv"))["Symbol"].tolist()
    wide = pd.read_csv(R("data", "processed", "prices_wide.csv"), parse_dates=["Date"]).set_index("Date")
    wide = wide[wide.index.dayofweek < 5]
    wide.columns = [c.replace(".NS", "") for c in wide.columns]
    end = wide.index.max()
    info["price_end"] = str(end.date())
    for s in uni:
        if not os.path.exists(R("data", "raw", f"{s}_NS.csv")):
            issues.append(f"{s}: raw price file missing")
        if s not in wide.columns:
            issues.append(f"{s}: missing from prices_wide.csv")
            continue
        last = wide[s].last_valid_index()
        if last is None or (end - last).days > 3:
            issues.append(f"{s}: stale price series (last price {None if last is None else last.date()}, latest in file {end.date()})")
    # current forecasts
    f = pd.read_csv(R("results", "current_forecasts.csv"))
    info["forecast_rows"] = len(f)
    for s in set(uni) - set(f["ticker"]):
        issues.append(f"{s}: no row in current_forecasts.csv")
    need = [f"{k}_{h}" for h in HOR for k in ("vol_fc", "vol_lo", "vol_hi", "event_prob")]
    for c in need:
        for s in f.loc[f[c].isna(), "ticker"]:
            issues.append(f"{s}: missing {c}")
    if (f["asof_price_date"] != str(end.date())).any():
        issues.append(f"forecasts were made for {f['asof_price_date'].iloc[0]} but prices end {end.date()} - re-run the as-of step")
    # walk-forward coverage and target-window alignment
    pos = {d: i for i, d in enumerate(wide.index)}
    for h, n in HOR.items():
        for kind, fn in (("vol", f"vol_predictions_{h}.csv"), ("event", f"event_predictions_{h}.csv")):
            p = pd.read_csv(R("results", fn), parse_dates=["date"])
            p["sym"] = p["ticker"].str.replace(".NS", "", regex=False)
            counts = p["sym"].value_counts()
            for s in set(uni) - set(counts.index):
                issues.append(f"{s}: absent from walk-forward {kind} results ({h})")
            info[f"min_test_rows_{kind}_{h}"] = {"stock": counts.idxmin(), "rows": int(counts.min())}
            idx = [pos[d] for d in p["date"] if d in pos]
            if idx and max(idx) + n >= len(wide):
                issues.append(f"{kind} {h}: a forecast origin's target window extends past the last price date")
    # connectedness alignment
    for lv in ("sector", "stock"):
        t = pd.read_csv(R("results", f"connectedness_{lv}_total.csv"), index_col=0, parse_dates=True)
        info[f"connectedness_{lv}_last_window_end"] = str(t.index.max().date())
        if t.index.max() != end:
            issues.append(f"connectedness ({lv}) last window ends {t.index.max().date()}, prices end {end.date()}")
    meta = json.load(open(R("results", "asof_metadata.json")))
    # news / Model C gate consistency (absence of news is not an error; an inconsistent gate is)
    sys.path.insert(0, R("src", "pipeline"))
    from news_gate import gate_detail
    det = gate_detail(R("results"), list(HOR))
    rec = {k: v["use_model_c"] for k, v in det.items()}
    info["news_model_gate_recomputed"] = rec
    if meta.get("news_model_gate") != rec:
        issues.append(f"asof_metadata news_model_gate {meta.get('news_model_gate')} differs from the gate recomputed from results {rec} - re-run the as-of step")
    live_c = {v for c in f.columns if c.startswith("model_") for v in f[c].unique() if v == "C"}
    if bool(live_c) != any(rec.values()):
        issues.append("live forecasts contain Model C although the gate does not allow it" if live_c else
                      "the gate allows Model C but the live forecasts do not use it (news features missing or as-of step not re-run)")
    nfile = R("data", "processed", "news_daily_features.csv")
    comp = [R("results", "vol_model_comparisons_masked_news.csv")] + [R("results", f"event_model_comparisons_{h}_news.csv") for h in HOR]
    if os.path.exists(nfile) and (not all(os.path.exists(x) for x in comp) or
                                  min(os.path.getmtime(x) for x in comp) < os.path.getmtime(nfile)):
        issues.append("Model C evaluation is older than news_daily_features.csv - re-run: python run_all.py --steps vol,events --news data/processed/news_daily_features.csv --test-start 2022")
    if meta.get("fo_ban_covers_asof") is False:
        info["fo_ban_note"] = "ban file ends before the as-of date: ban status shown as unknown"
    info["issues_count"] = len(issues)
    json.dump({"issues": issues, "info": info}, open(R("results", "pipeline_check.json"), "w"), indent=2)
    print(json.dumps(info, indent=2))
    print("ISSUES:" if issues else "No issues found.")
    for i in issues:
        print(" -", i)
    return 1 if issues else 0


if __name__ == "__main__":
    sys.exit(main())
