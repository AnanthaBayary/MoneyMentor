"""
Audit of announcements whose timestamp falls outside the date range they were requested for.   python tools/news_range_audit.py
Reads the ORIGINAL NSE JSON records (data/raw/news/*.json) and prints, for every flagged record, all raw timestamp fields, which of them
fall inside the request window, whether the same record (seq_id) also appears in another chunk, and a diagnosis. It never changes data and
never guesses: cases that the evidence cannot resolve are labelled UNRESOLVED. Output also saved to results/news_out_of_range_audit.csv.
Same flag rule as news_features.py: ts = later of an_dt/exchdisstime; flagged if ts < chunk_start-3d or ts > chunk_end+4d.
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
OUT = os.environ.get("AUDIT_OUT", os.path.join(ROOT, "results"))
FIELDS = ["an_dt", "exchdisstime", "sort_date", "dt"]


def load():
    rows = []
    for f in sorted(glob.glob(os.path.join(NEWS, "*.json"))):
        base = os.path.basename(f)
        if base.startswith("_"):
            continue
        m = re.search(r"_(\d{4}-\d{2}-\d{2})_(\d{4}-\d{2}-\d{2})\.json$", base)
        c0, c1 = (pd.Timestamp(m.group(1)), pd.Timestamp(m.group(2))) if m else (pd.NaT, pd.NaT)
        data = json.load(open(f))
        recs = data if isinstance(data, list) else data.get("data", []) if isinstance(data, dict) else []
        for i, r in enumerate(recs):
            row = {"file": base, "idx": i, "c0": c0, "c1": c1, "symbol": r.get("symbol"), "seq_id": r.get("seq_id"),
                   "desc": r.get("desc"), "old_new": r.get("old_new"), "difference": r.get("difference"),
                   "text": str(r.get("attchmntText") or "")[:110]}
            for k in FIELDS:
                row[k + "_raw"] = r.get(k)
            rows.append(row)
    return pd.DataFrame(rows)


def main():
    df = load()
    if df.empty:
        sys.exit("No raw records found.")
    P = {k: nf.parse_timestamps(df[k + "_raw"]) for k in FIELDS if k != "dt"}
    dtp = pd.to_datetime(df["dt_raw"].astype(str), format="%d%m%Y%H%M%S", errors="coerce")       # NSE 'dt' looks like 19112020173926
    P["dt"] = dtp.where(dtp.notna(), nf.parse_timestamps(df["dt_raw"]))
    for k in FIELDS:
        df[k] = P[k]
    df["ts_used"] = pd.concat([df["an_dt"], df["exchdisstime"]], axis=1).max(axis=1)
    lo, hi = df["c0"] - pd.Timedelta(days=3), df["c1"] + pd.Timedelta(days=4)
    flag = (df["ts_used"] < lo) | (df["ts_used"] > hi)
    print(f"records read: {len(df):,} | flagged out-of-range: {int(flag.sum())}")
    if not flag.any():
        return
    seen = df.groupby("seq_id")["file"].apply(lambda s: sorted(set(s)))
    out = []
    for i in df.index[flag]:
        r = df.loc[i]
        inside = {k: bool(pd.notna(r[k]) and (r["c0"] - pd.Timedelta(days=3)) <= r[k] <= (r["c1"] + pd.Timedelta(days=4))) for k in FIELDS}
        stamps = [r[k] for k in FIELDS if pd.notna(r[k])]
        spread = (max(stamps) - min(stamps)).total_seconds() / 86400 if stamps else float("nan")
        other_files = [x for x in (seen.get(r["seq_id"], []) if pd.notna(r["seq_id"]) else []) if x != r["file"]]
        n_in = sum(inside.values())
        diff_h = None
        if isinstance(r["difference"], str) and re.fullmatch(r"-?\d+:\d{2}:\d{2}", r["difference"].strip()):
            hh, mm, ss = r["difference"].strip().split(":")
            diff_h = pd.Timedelta(hours=int(hh), minutes=int(mm), seconds=int(ss))
        gap = r["exchdisstime"] - r["an_dt"] if pd.notna(r["exchdisstime"]) and pd.notna(r["an_dt"]) else None
        diff_ok = bool(diff_h is not None and gap is not None and abs((gap - diff_h).total_seconds()) <= 1)
        agree = all(pd.notna(r[k]) and abs((r[k] - r["an_dt"]).total_seconds()) <= 1 for k in ("sort_date", "dt")) if pd.notna(r["an_dt"]) else False
        if inside["an_dt"] and agree and not inside["exchdisstime"] and gap is not None and gap > pd.Timedelta(days=4):
            diag = ("LATE DISSEMINATION (mechanism explained; true public time NOT established): an_dt, sort_date and dt agree and lie inside the request window; "
                    "exchdisstime is " + f"{gap.total_seconds() / 86400:.0f} days later" + (" and the record's own 'difference' field equals that gap" if diff_ok else
                    " (the 'difference' field does NOT equal that gap - check)") + ". Either reading is possible (published at exchdisstime, or visible earlier); "
                    "the pipeline uses the later time, so no information is used before either timestamp")
        elif n_in == 0 and spread < 1:
            diag = ("UNRESOLVED: every timestamp field agrees with the others but all lie outside the requested range; "
                    "the API's range filter semantics for this record are unclear")
        elif n_in > 0 and not inside["an_dt"] and not inside["exchdisstime"]:
            diag = (f"UNRESOLVED: only {[k for k, v in inside.items() if v]} lie inside the request window while an_dt/exchdisstime do not; "
                    "which field is the true public time cannot be established from the record alone")
        elif other_files:
            diag = f"same seq_id also returned in {other_files}: an overlap/duplicate between chunks; no timing conclusion"
        else:
            diag = "UNRESOLVED: inconsistent fields; see raw values"
        out.append({"file": r["file"], "idx": r["idx"], "symbol": r["symbol"], "seq_id": r["seq_id"], "desc": r["desc"],
                    "window": f"{r['c0'].date()}..{r['c1'].date()}", "an_dt": r["an_dt_raw"], "exchdisstime": r["exchdisstime_raw"],
                    "sort_date": r["sort_date_raw"], "dt": r["dt_raw"], "inside_window": ",".join(k for k, v in inside.items() if v) or "none",
                    "ts_used": r["ts_used"], "days_outside": round(max((lo[i] - r["ts_used"]).days, (r["ts_used"] - hi[i]).days), 1),
                    "old_new": r["old_new"], "difference": r["difference"], "difference_equals_gap": diff_ok, "gap_days": None if gap is None else round(gap.total_seconds() / 86400, 1),
                    "same_seq_in_other_files": ";".join(other_files),
                    "diagnosis": diag, "text": r["text"]})
    o = pd.DataFrame(out)
    os.makedirs(OUT, exist_ok=True)
    o.to_csv(os.path.join(OUT, "news_out_of_range_audit.csv"), index=False)
    pd.set_option("display.width", 250, "display.max_colwidth", 120)
    for _, r in o.iterrows():
        print("\n---", r["symbol"], r["file"], f"(window {r['window']})")
        for k in ("seq_id", "desc", "an_dt", "exchdisstime", "sort_date", "dt", "inside_window", "days_outside", "old_new", "difference",
                  "difference_equals_gap", "gap_days", "same_seq_in_other_files", "text", "diagnosis"):
            print(f"  {k:24}: {r[k]}")
    cats = o.diagnosis.str.split(" \\(|:", regex=True).str[0].value_counts().to_dict()
    ex = pd.to_datetime(o["exchdisstime"].astype(str), format="mixed", dayfirst=True, errors="coerce")
    print("\nBATCH CHECK (records sharing the same exchdisstime date):")
    for d, g in ex.groupby(ex.dt.date):
        print(f"  {d}: {len(g)} record(s), times {g.min().strftime('%H:%M:%S')} - {g.max().strftime('%H:%M:%S')}")
    print(f"\nSUMMARY: {len(o)} flagged; diagnoses: {cats}. Saved results/news_out_of_range_audit.csv")
    print("No timestamp has been changed. Records stay in the features with ts = later of an_dt/exchdisstime.")


if __name__ == "__main__":
    main()
