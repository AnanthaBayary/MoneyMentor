"""
News step 2: turn raw announcements into leakage-safe DAILY features per stock.

    python src/news/news_features.py                      # event/intensity/novelty features
    python src/news/news_features.py --sentiment finbert  # also FinBERT sentiment (needs transformers+torch, downloads a model)
Output: data/processed/news_daily_features.csv   (columns: date, ticker, features...)
        data/processed/news_coverage.csv         (announcements per stock per year)

TIMING RULE (prevents look-ahead): an announcement is attached to the first trading day whose
close (15:30 IST) is at or after its publication timestamp. A feature dated t therefore only
contains information that was public at the close of t, which is when forecasts are made.
Duplicates: exact duplicates (same stock, text, timestamp) are dropped; near-duplicates are kept
but receive a low NOVELTY score = 1 - max Jaccard similarity to the stock's items of the previous 90 days.
Sentiment is NEVER invented: without --sentiment no sentiment columns exist.
Event categories are transparent keyword rules (multi-label); inspect/extend EVENT_RULES for your report.
"""
import argparse
import glob
import json
import os
import re

import warnings

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore", message="This pattern is interpreted as a regular expression")

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
CACHE = os.environ.get("NEWS_CACHE", os.path.join(ROOT, "data", "raw", "news"))
PROC = os.path.join(ROOT, "data", "processed")
OUT = os.environ.get("NEWS_OUT", PROC)   # NEWS_CACHE / NEWS_OUT let you test on a scratch folder
TS_KEYS = ["an_dt", "exchdisstime", "sort_date", "broadcastdate", "dt", "date"]
# NSE announcement fields: desc = category label ("Change in Management"), attchmntText = description,
# an_dt / exchdisstime = timestamps. The conservative "public at" time is the LATER of an_dt and exchdisstime.
# Hierarchy (decided from the real NSE label counts):
#   1. ROUTINE_DESC labels (trading window, certificates, ESOP, shareholder meetings, SEBI disclosures, investor meets, newspaper copies...)
#      are routine, whatever their body text mentions.
#   2. GENERIC_DESC labels ("Updates", "Press Release", "Outcome of Board Meeting"...) carry no category themselves, so the body text decides
#      (specific phrases only); if nothing specific is found they count as routine.
#   3. Every other label is classified by the label itself; the body text is NOT consulted.
ROUTINE_DESC = (r"trading window|loss of share|certificate|esop|esos|esps|shareholders?'? meeting|investor presentation|analyst|"
                r"institutional investor|newspaper|schedule of|compliance|shareholding|monthly business|disclosure under sebi|"
                r"related party|annual general|\bagm\b|postal ballot|e-voting|book closure|reconciliation")
GENERIC_DESC = r"^(general )?updates?$|^press release$|^news verification$|outcome of board meeting|^others?$|^announcement"
DESC_RULES = {   # applied to the short NSE category label of NON-generic, NON-routine records
    "earnings": r"result|financial",
    "management": r"management|director|kmp|managerial|appointment|resignation|cessation|auditor",
    "mna": r"amalgamation|merger|acquisition|takeover|demerger|scheme|divest|joint venture|disposal",
    "litigation": r"litigation|court|tribunal|arbitration|legal",
    "regulatory": r"action\(s\)|orders? passed|penalt|regulatory|investigation|seizure",
    "credit_rating": r"credit rating|rating",
    "fund_raise": r"fund raising|\bqip\b|debenture|\bncd\b|rights issue|preferential|allot|buy-?back|issue of securities",
    "dividend_action": r"dividend|bonus|split|record date",
}
BODY_RULES = {   # specific phrases only, used for GENERIC labels; bare words such as 'SEBI' appear in routine boilerplate
    "earnings": r"financial results|quarterly results|results for the (?:quarter|year|half)",
    "management": r"resign|appointment of|cessation of|key managerial|managing director|chief (?:executive|financial) officer|change in (?:auditor|director)",
    "mna": r"acquisition of|\bacquire|merger|amalgamation|demerger|scheme of arrangement|takeover|divest|joint venture",
    "litigation": r"litigation|\bnclt\b|\bnclat\b|arbitration|petition (?:filed|before)|high court|supreme court|tribunal",
    "regulatory": r"show cause|penalty of|fine of|imposed a (?:penalty|fine)|order passed by|adjudicat|search (?:and|&) seizure|enforcement directorate|"
                  r"notice from (?:the )?(?:sebi|rbi|income tax|gst|cci)",
    "credit_rating": r"credit rating|rating (?:upgrade|downgrade|reaffirm|assigned)|downgrade|upgrade",
    "fund_raise": r"\bqip\b|debenture|\bncd\b|rights issue|preferential (?:issue|allotment)|buy-?back|fund raising",
    "dividend_action": r"dividend|bonus (?:issue|shares)|stock split|sub-?division",
}
CATS = list(DESC_RULES) + ["routine"]
BOILER = re.compile(r"\bhas informed the exchange (about|regarding|that|of|for|in respect of|pursuant to)?\s*", re.I)


def _first(rec, keys):
    for k in keys:
        if k in rec and rec[k] not in (None, ""):
            return rec[k]
    return None


def parse_timestamps(raw: pd.Series) -> pd.Series:
    """ISO strings (2023-01-05 16:45:10) are parsed as ISO; everything else (05-Jan-2023, 05-01-2023, 05/01/2023) day-first.
    A plain dayfirst=True would turn ISO 2023-01-05 into 5 May 2023."""
    txt = raw.astype(str).str.strip()
    iso = txt.str.match(r"^\d{4}-\d{2}-\d{2}")
    out = pd.Series(pd.NaT, index=raw.index, dtype="datetime64[ns]")
    if iso.any():
        out[iso] = pd.to_datetime(txt[iso], errors="coerce", format="ISO8601")
    if (~iso).any():
        out[~iso] = pd.to_datetime(txt[~iso], errors="coerce", dayfirst=True, format="mixed")   # format per value, not per batch
    return out


def _clean(txt):
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", str(txt).lower())).strip()


def normalize_records(files):
    rows, cols_seen = [], set()
    for f in files:
        base = os.path.basename(f)
        sym = base.rsplit("_", 2)[0].replace("_", "&") if base.startswith("M_M_") else base.rsplit("_", 2)[0]
        data = json.load(open(f))
        recs = data if isinstance(data, list) else data.get("data", []) if isinstance(data, dict) else []
        m = re.search(r"_(\d{4}-\d{2}-\d{2})_(\d{4}-\d{2}-\d{2})\.json$", base)
        c0, c1 = (pd.Timestamp(m.group(1)), pd.Timestamp(m.group(2))) if m else (pd.NaT, pd.NaT)
        for r in recs:
            cols_seen |= set(r.keys())
            desc = str(r.get("desc") or r.get("subject") or r.get("headline") or "")
            body = str(r.get("attchmntText") or "")
            name = str(r.get("sm_name") or "")
            body_nb = BOILER.sub(" ", body)                      # drop "<Company> has informed the Exchange about ..." boilerplate
            if name:
                body_nb = re.sub(re.escape(name), " ", body_nb, flags=re.I)
            rows.append({"ticker": sym, "ts_an": r.get("an_dt") or _first(r, TS_KEYS), "ts_exch": r.get("exchdisstime"),
                         "text": (desc + " | " + body).strip(" |"), "desc": desc, "body_nb": body_nb, "c0": c0, "c1": c1})
    print(f"columns seen in raw records: {sorted(cols_seen)}")
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    a_ts = parse_timestamps(df["ts_an"])
    e_ts = parse_timestamps(df["ts_exch"]) if df["ts_exch"].notna().any() else pd.Series(pd.NaT, index=df.index, dtype="datetime64[ns]")
    df["ts"] = pd.concat([a_ts, e_ts], axis=1).max(axis=1)     # conservative: not public before the LATER timestamp
    both = a_ts.notna() & e_ts.notna()
    if both.any():
        lag_h = (e_ts[both] - a_ts[both]).dt.total_seconds() / 3600
        print(f"timestamps: exchdisstime is later than an_dt for {(lag_h > 0.01).mean():.0%} of records "
              f"(median lag {lag_h.median():.2f}h, 95th pct {lag_h.quantile(.95):.2f}h, earlier in {(lag_h < -0.01).mean():.0%}); using the later one")
    bad = df["ts"].isna().sum()
    if bad:
        print(f"WARNING: {bad} records with unparseable timestamps dropped")
    df = df.dropna(subset=["ts"])
    # Sanity check 1 (misparsed dates): the ANNOUNCEMENT time (an_dt) of a record must lie inside the date range of the request that returned it
    # (+-3 days). NSE's range filter follows an_dt/sort_date, so this detects day/month mix-ups and unexpected data. Records are never altered here.
    an = a_ts.reindex(df.index).fillna(df["ts"])
    chk = df.assign(_an=an).dropna(subset=["c0", "c1"])
    outside = (chk["_an"] < chk["c0"] - pd.Timedelta(days=3)) | (chk["_an"] > chk["c1"] + pd.Timedelta(days=4))
    if len(chk) and outside.any():
        print(f"WARNING: {int(outside.sum())} of {len(chk)} records ({outside.mean():.1%}) have an announcement time outside the date range they were "
              f"requested for. Example raw values: {chk.loc[outside, 'ts_an'].head(3).tolist()}. Check the timestamp format!")
        if outside.mean() > 0.01:
            raise SystemExit("Timestamp parsing looks wrong (>1% outside the requested range) - not building news features.")
    # Sanity check 2 (information only): late dissemination. If the exchange disseminated a record long after its announcement time, the
    # later exchdisstime is used as the public time (conservative: no information is used before BOTH timestamps). Which of the two is the true
    # public time is not established by the data; see tools/news_range_audit.py.
    lag_days = (df["ts"] - an).dt.total_seconds() / 86400
    late = lag_days > 4
    if late.any():
        print(f"NOTE: {int(late.sum())} of {len(df)} records were disseminated more than 4 days after their announcement time "
              f"(max lag {lag_days.max():.0f} days); their exchdisstime is used as the publication time. Run tools/news_range_audit.py for details.")
    df["norm"] = df["text"].map(_clean)                          # for exact-duplicate removal
    df["norm_nov"] = (df["desc"] + " " + df["body_nb"]).map(_clean)   # boilerplate-free text for novelty
    return df.drop_duplicates(subset=["ticker", "norm", "ts"]).sort_values(["ticker", "ts"]).reset_index(drop=True)


def classify(df):
    d = df["desc"].str.lower().str.strip()
    b = df["body_nb"].str.lower()
    routine_l = d.str.contains(ROUTINE_DESC, regex=True)
    generic = d.str.contains(GENERIC_DESC, regex=True) & ~routine_l
    specific = ~routine_l & ~generic
    for c in DESC_RULES:
        df[c] = ((specific & d.str.contains(DESC_RULES[c], regex=True)) | (generic & b.str.contains(BODY_RULES[c], regex=True))).astype(int)
    any_cat = df[list(DESC_RULES)].sum(axis=1) > 0
    df["routine"] = (routine_l | (generic & ~any_cat)).astype(int)
    df["other"] = ((~any_cat) & (df["routine"] == 0)).astype(int)      # labels not covered by any rule (listed by tools/news_report.py)
    df["reason"] = np.select(
        [routine_l, generic & any_cat, generic & ~any_cat, specific & any_cat],
        ["routine_label", "generic_label_body_phrase", "generic_label_no_phrase_fallback_routine", "specific_label"],
        default="unmapped_label")                                       # documentation only; classes above are unchanged
    return df


def assign_trading_day(ts: pd.Series, cal: pd.DatetimeIndex) -> pd.Series:
    """First trading day whose 15:30 close is >= publication time."""
    cutoff = ts.dt.normalize() + pd.Timedelta(hours=15, minutes=30)
    day = ts.dt.normalize().where(ts <= cutoff, ts.dt.normalize() + pd.Timedelta(days=1))
    pos = cal.searchsorted(day.values, side="left")
    ok = pos < len(cal)
    out = pd.Series(pd.NaT, index=ts.index, dtype="datetime64[ns]")
    out[ok] = cal[pos[ok]]
    return out


def novelty_scores(df, window_days=90):
    nov = np.ones(len(df))
    toks = [set(n.split()) for n in df["norm_nov"]]
    for t, idx in df.groupby("ticker").indices.items():
        times = df["ts"].values[idx]
        for k, i in enumerate(idx):
            lo = np.searchsorted(times, times[k] - np.timedelta64(window_days, "D"))
            best = 0.0
            for j in idx[lo:k]:
                a, b = toks[i], toks[j]
                if a and b:
                    best = max(best, len(a & b) / len(a | b))
                    if best == 1.0:
                        break
            nov[i] = 1.0 - best
    return nov


def finbert_scores(texts):
    from transformers import pipeline                       # optional dependency
    clf = pipeline("text-classification", model="ProsusAI/finbert", top_k=None, truncation=True, max_length=256)
    out = []
    for i in range(0, len(texts), 32):
        for res in clf(list(texts[i:i + 32])):
            d = {x["label"].lower(): x["score"] for x in res}
            out.append(d.get("positive", 0) - d.get("negative", 0))
    return np.array(out)


def build(sentiment=None):
    files = [f for f in glob.glob(os.path.join(CACHE, "*.json"))]
    if not files:
        raise SystemExit("No raw announcement files in data/raw/news/. Run fetch_nse_announcements.py first.")
    df = normalize_records(files)
    cal = pd.read_csv(os.path.join(PROC, "prices_wide.csv"), usecols=["Date"], parse_dates=["Date"])["Date"]
    cal = pd.DatetimeIndex(cal[cal.dt.dayofweek < 5].sort_values())
    df["eff_date"] = assign_trading_day(df["ts"], cal)
    df = df.dropna(subset=["eff_date"])
    df = classify(df)
    df["novelty"] = novelty_scores(df)
    if sentiment == "finbert":
        df["sent"] = finbert_scores(df["text"].str.slice(0, 500).tolist())
    # coverage report
    cov = df.assign(year=df["ts"].dt.year).pivot_table(index="ticker", columns="year", values="norm", aggfunc="count", fill_value=0)
    cov.to_csv(os.path.join(OUT, "news_coverage.csv"))
    # daily aggregation on the trading calendar
    agg = df.groupby(["ticker", "eff_date"]).agg(n=("norm", "size"), nov_sum=("novelty", "sum"), **{c: (c, "sum") for c in CATS},
                                                  **({"sent_sum": ("sent", "sum")} if "sent" in df else {})).reset_index()
    frames = []
    for t, g in agg.groupby("ticker"):
        d = g.set_index("eff_date").reindex(cal).drop(columns="ticker").fillna(0)
        r5, r21, r63 = (d.rolling(w, min_periods=1).sum() for w in (5, 21, 63))
        f = pd.DataFrame(index=cal)
        f["news_n5"], f["news_n21"] = np.log1p(r5["n"]), np.log1p(r21["n"])
        base_mu = r21["n"].rolling(252, min_periods=60).mean().shift(1)             # trailing norm, known at t
        base_sd = r21["n"].rolling(252, min_periods=60).std().shift(1)
        f["news_intensity_z"] = (r21["n"] - base_mu) / (base_sd + 1.0)
        f["news_novelty21"] = (r21["nov_sum"] / r21["n"].replace(0, np.nan)).fillna(0)
        for c in CATS:
            f[f"ev_{c}_21"] = np.log1p(r21[c])
        f["ev_nonroutine5"] = np.log1p(r5[[c for c in CATS if c != "routine"]].sum(axis=1).clip(upper=None))
        if "sent_sum" in d:
            f["sent_mean21"] = (r21["sent_sum"] / r21["n"].replace(0, np.nan)).fillna(0)
            f["sent_neg_last5"] = (r5["sent_sum"] / r5["n"].replace(0, np.nan)).fillna(0)
        f.loc[f.index < g["eff_date"].min()] = np.nan       # no history before the first announcement: unknown, NOT "no news"
        f["ticker"] = t
        frames.append(f.rename_axis("date").reset_index())
    out = pd.concat(frames, ignore_index=True)
    out.to_csv(os.path.join(OUT, "news_daily_features.csv"), index=False)
    print(f"wrote {os.path.join(OUT, 'news_daily_features.csv')} ({len(out)} rows, {out.ticker.nunique()} tickers)")
    print(f"coverage table -> {os.path.join(OUT, 'news_coverage.csv')}; INSPECT IT before running Model C")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--sentiment", choices=["finbert"], default=None)
    build(ap.parse_args().sentiment)
