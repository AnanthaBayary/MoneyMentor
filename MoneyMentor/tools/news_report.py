"""
What is actually in the downloaded news data?   python tools/news_report.py
Prints: download completeness per stock, volume and date range, announcement categories, timestamp sanity, a few real
examples, and what is missing before Model C can be judged. Read-only.
"""
import glob
import json
import os
import re
import sys

import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.join(ROOT, "src", "news"))
import news_features as nf  # noqa: E402

NEWS = os.environ.get("NEWS_CACHE", os.path.join(ROOT, "data", "raw", "news"))
files = [f for f in glob.glob(os.path.join(NEWS, "*.json")) if not os.path.basename(f).startswith("_")]
uni = pd.read_csv(os.path.join(ROOT, "data", "reference", "nifty50_constituents.csv"))["Symbol"].tolist()
print(f"raw announcement files: {len(files)}")
state_f = os.path.join(NEWS, "_state.json")
state = json.load(open(state_f)) if os.path.exists(state_f) else {}
print(f"stocks marked fully fetched in _state.json: {len(state)} of {len(uni)}")
df = nf.normalize_records(files) if files else pd.DataFrame()
if df.empty:
    sys.exit("No usable records.")
df["sym"] = df["ticker"]
per = df.groupby("sym").agg(n=("norm", "size"), first=("ts", "min"), last=("ts", "max"))
missing = sorted(set(uni) - set(per.index))
print(f"\nstocks WITH announcements: {len(per)}   stocks WITHOUT any: {len(missing)} {missing}")
not_done = sorted(set(uni) - set(state))
print(f"stocks not marked complete (download unfinished or failed): {len(not_done)} {not_done[:20]}{' ...' if len(not_done) > 20 else ''}")
print(f"\nannouncements: total {len(df):,} | per stock median {int(per.n.median())}, min {per.n.min()} ({per.n.idxmin()}), max {per.n.max()} ({per.n.idxmax()})")
print(f"date range: {df.ts.min()} -> {df.ts.max()}")
yr = df.groupby(df.ts.dt.year).size()
print("per year:", yr.to_dict())
late = per[per["first"] > pd.Timestamp("2020-06-30")]
if len(late):
    print("stocks whose first announcement is after mid-2020 (short or missing early history):",
          {k: str(v.date()) for k, v in late["first"].items()})
fail = os.path.join(NEWS, "_failed_chunks.csv")
if os.path.exists(fail):
    print(f"failed chunks recorded: {len(pd.read_csv(fail))} (re-running the fetch retries them)")
df = nf.classify(df)
print("\ncategory shares (multi-label):", {c: f"{df[c].mean():.0%}" for c in nf.CATS})
print(f"announcements with NO category matched ('other'): {df['other'].mean():.0%}  <- if high, send me the label list below")
print("\nmost frequent NSE category labels (desc) and how they were classified:")
top = df["desc"].value_counts().head(30)
share = df.groupby("desc")[nf.CATS + ["other"]].mean().reindex(top.index)
lab = share.apply(lambda r: ", ".join(f"{c} {r[c]:.0%}" for c in nf.CATS + ["other"] if r[c] >= 0.10) or "-", axis=1)
print(pd.DataFrame({"count": top, "classified_as": lab}).to_string())
print("\nlatest 5 announcements:")
print(df.sort_values("ts").tail(5)[["ticker", "ts", "text"]].assign(text=lambda d: d.text.str.slice(0, 90)).to_string(index=False))
print("\nweekday/hour sanity (after-close share):", f"{(df.ts.dt.hour * 60 + df.ts.dt.minute > 15 * 60 + 30).mean():.0%} of announcements are after 15:30 and attach to the next trading day")
ok = len(missing) == 0 and len(not_done) == 0
print("\nVERDICT:", "download complete for all 50 stocks" if ok else
      "INCOMPLETE - finish the download before judging Model C (see the lists above)")
