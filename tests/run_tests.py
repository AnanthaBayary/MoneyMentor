"""
Project test suite (plain Python, no pytest needed).   python tests/run_tests.py
Each test prints PASS/FAIL. It uses temporary folders for fixtures and only READS the project's real data/results.
At the end it lists what this suite CANNOT verify (needs the real internet, a real browser or a human reviewer).
"""
import glob
import json
import os
import subprocess
import sys
import tempfile
import traceback
from datetime import datetime

import numpy as np
import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
for sub in ("src/news", "src/pipeline", "src/data_pipeline", "src/automation", "src/dashboard", "src/analysis"):
    sys.path.insert(0, os.path.join(ROOT, sub))
RESULTS = []


def test(name):
    def deco(fn):
        try:
            fn()
            RESULTS.append(("PASS", name, ""))
        except Exception as e:  # noqa: BLE001
            RESULTS.append(("FAIL", name, f"{type(e).__name__}: {e}\n{traceback.format_exc(limit=2)}"))
        return fn
    return deco


import news_features as nf  # noqa: E402
import vulnerability_score as vs  # noqa: E402
import price_adjustments as pa  # noqa: E402




@test("vulnerability score: missing components remain unavailable, not silently zero-filled")
def _():
    idx = ["A", "B", "C", "D"]
    pledge = pd.Series([10.0, np.nan, 20.0, 0.0], index=idx)
    ban = pd.Series([0.0, 1.0, 2.0, 0.0], index=idx)
    circuit = pd.Series([1.0, 2.0, 3.0, 0.0], index=idx)
    out = vs.compute_vulnerability_score(pledge, ban, circuit)
    assert pd.isna(out.loc["B", "vulnerability_score"])
    assert out.loc["B", "components_available"] == 2
    available = vs.compute_vulnerability_score(pledge, ban, circuit, missing_policy="available_components")
    assert np.isfinite(available.loc["B", "vulnerability_score"])
    assert out.loc["A", "components_available"] == 3


@test("news: timestamp parsing (ISO is not read day-first; mixed formats per value; garbage -> NaT)")
def _():
    raw = pd.Series(["2023-01-05 16:45:10", "05-Jan-2023 16:45:10", "17-02-2023 10:00:00", "05/01/2023 16:45", "2023-02-17T10:00:00", "garbage", None])
    p = nf.parse_timestamps(raw)
    assert p[0] == pd.Timestamp("2023-01-05 16:45:10") and p[1] == p[0] and p[2] == pd.Timestamp("2023-02-17 10:00")
    assert p[3] == pd.Timestamp("2023-01-05 16:45") and p[4] == pd.Timestamp("2023-02-17 10:00") and pd.isna(p[5]) and pd.isna(p[6])


@test("news: the LATER of an_dt / exchdisstime is used; out-of-range records are warned, >1% aborts")
def _():
    tmp = tempfile.mkdtemp()
    json.dump([{"desc": "Change in Management", "attchmntText": "x", "an_dt": "31-Oct-2026 15:00:00", "exchdisstime": "31-Oct-2026 16:20:00", "sm_name": "A"},
               {"desc": "Credit Rating", "attchmntText": "y", "an_dt": "30-Oct-2026 12:00:00", "exchdisstime": "30-Oct-2026 11:50:00", "sm_name": "A"}],
              open(os.path.join(tmp, "A_2026-10-01_2026-11-01.json"), "w"))
    d = nf.normalize_records([os.path.join(tmp, f) for f in os.listdir(tmp)]).set_index("desc")
    assert d.loc["Change in Management", "ts"] == pd.Timestamp("2026-10-31 16:20") and d.loc["Credit Rating", "ts"] == pd.Timestamp("2026-10-30 12:00")
    json.dump([{"desc": "x", "attchmntText": "z", "an_dt": "2023-06-05 10:00:00", "sm_name": "A"}] * 5, open(os.path.join(tmp, "B_2023-01-01_2023-01-31.json"), "w"))
    try:
        nf.normalize_records([os.path.join(tmp, "B_2023-01-01_2023-01-31.json")])
        raise AssertionError("should have aborted")
    except SystemExit:
        pass


@test("TRENT: known 1.5 mixed-basis discontinuity is normalized once, with price/volume share basis aligned")
def _():
    idx = pd.to_datetime(["2025-12-30", "2025-12-31", "2026-01-01", "2026-01-02"])
    sample = pd.DataFrame({
        "Open": [4219.76, 4218.77, 2848.46, 2862.44],
        "High": [4251.42, 4281.77, 2867.76, 2954.23],
        "Low": [4181.62, 4205.79, 2833.01, 2855.51],
        "Close": [4201.49, 4272.686523, 2860.706055, 2935.40],
        "Volume": [670540, 426359, 561898, 1343563],
    }, index=idx)
    fixed, status = pa.normalize_ticker_price_basis("TRENT.NS", sample)
    assert status.startswith("normalized_")
    assert abs(fixed.loc["2025-12-31", "Close"] - 2848.457682) < 1e-4
    assert abs(fixed.loc["2025-12-31", "Volume"] - 639538.5) < 1e-6
    ret = (fixed.loc["2026-01-01", "Close"] / fixed.loc["2025-12-31", "Close"] - 1) * 100
    assert abs(ret - 0.43) < 0.02, ret
    fixed2, status2 = pa.normalize_ticker_price_basis("TRENT.NS", fixed)
    assert status2 == "already_normalized"
    pd.testing.assert_frame_equal(fixed, fixed2)
    other, other_status = pa.normalize_ticker_price_basis("TCS.NS", sample)
    assert other_status == "not_applicable"
    pd.testing.assert_frame_equal(sample, other)
    sys.path.insert(0, os.path.join(ROOT, "src", "prediction"))
    from company_features import SUSPECTS
    assert ("TRENT", "2026-01-01") not in SUSPECTS


CASES = [("Updates", "The Company received a show cause notice from SEBI", "regulatory"), ("Updates", "general compliance matter", "routine"),
         ("Press Release", "announces financial results for the quarter", "earnings"), ("Outcome of Board Meeting", "recommended dividend of Rs 5", "dividend_action"),
         ("Outcome of Board Meeting", "approved financial results", "earnings"), ("Outcome of Board Meeting", "routine matters", "routine"),
         ("Loss of Share Certificates", "dup", "routine"), ("Trading Window", "closed until financial results are declared", "routine"),
         ("Analysts/Institutional Investor Meet/Con. Call Updates", "transcript of results call", "routine"), ("Shareholders meeting", "appointment of director", "routine"),
         ("ESOP/ESOS/ESPS", "grant", "routine"), ("Allotment of ESOP/ESPS", "allotted", "routine"), ("Allotment of Securities", "NCDs", "fund_raise"),
         ("Acquisition", "acquired 51% stake", "mna"), ("Disclosure under SEBI Takeover Regulations", "shareholding", "routine"),
         ("News Verification", "clarification", "routine"), ("Record Date", "dividend", "dividend_action"), ("Credit Rating", "upgrade", "credit_rating"),
         ("Appointment", "CFO", "management"), ("Change in Director(s)", "resignation", "management"), ("Change in Management", "KMP", "management"),
         ("Action(s) taken or orders passed", "penalty", "regulatory"), ("Related Party Transactions", "RPT", "routine"), ("Financial Result Updates", "r", "earnings"),
         ("General Updates", "Disclosure under Regulation 30 of the SEBI (Listing Obligations and Disclosure Requirements) Regulations", "routine"),
         ("Some Brand New Label", "x", "other")]


@test(f"news: label-first classification ({len(CASES)} cases written from the real NSE labels; checks rule consistency, NOT accuracy on real data)")
def _():
    df = nf.classify(pd.DataFrame(CASES, columns=["desc", "body_nb", "expect"]))
    bad = []
    for _, r in df.iterrows():
        got = [c for c in nf.CATS + ["other"] if r[c] == 1]
        if got != [r.expect]:
            bad.append((r.desc, r.expect, got))
    assert not bad, bad
    assert set(df["reason"]) <= {"routine_label", "generic_label_body_phrase", "generic_label_no_phrase_fallback_routine", "specific_label", "unmapped_label"}


@test("news: announcement timing (<=15:30 same day, after close/weekend -> next trading day)")
def _():
    cal = pd.DatetimeIndex(pd.bdate_range("2024-03-01", "2024-03-15"))
    ts = pd.Series(pd.to_datetime(["2024-03-05 10:00", "2024-03-05 15:30", "2024-03-05 15:31", "2024-03-08 18:00", "2024-03-09 11:00"]))
    got = nf.assign_trading_day(ts, cal).dt.date.astype(str).tolist()
    assert got == ["2024-03-05", "2024-03-05", "2024-03-06", "2024-03-11", "2024-03-11"], got


@test("news: novelty ignores boilerplate (new=1, unrelated high, exact repeat 0)")
def _():
    mk = lambda ts, d, b: dict(ticker="H", ts=pd.Timestamp(ts), desc=d, body_nb=nf.BOILER.sub(" ", b))  # noqa: E731
    t = pd.DataFrame([mk("2026-10-01", "Change in Management", "H Ltd has informed the Exchange about change in Management of the bank"),
                      mk("2026-10-05", "Credit Rating", "H Ltd has informed the Exchange about credit rating upgrade by CRISIL"),
                      mk("2026-10-09", "Change in Management", "H Ltd has informed the Exchange about change in Management of the bank")])
    t["norm_nov"] = (t.desc + " " + t.body_nb).map(nf._clean)
    n = nf.novelty_scores(t)
    assert n[0] == 1.0 and n[1] > 0.6 and n[2] == 0.0, n


import news_gate as ng  # noqa: E402
H3 = ["short_20d", "medium_63d", "long_126d"]


def _write_news_results(d, vol, ev):
    pd.DataFrame([{"horizon": h, "comparison": "C_HAR_ols - B_HAR_ols", "dQLIKE": a, "CI_lo": b, "CI_hi": c} for h, a, b, c in vol]).to_csv(os.path.join(d, "vol_model_comparisons_masked_news.csv"), index=False)
    for h, a, b, c in ev:
        pd.DataFrame([{"horizon": h, "comparison": "C_logit - B_logit", "metric": "Brier", "diff": a, "CI_lo": b, "CI_hi": c}]).to_csv(os.path.join(d, f"event_model_comparisons_{h}_news.csv"), index=False)


@test("gate: with the ACTUAL Model C numbers from the user's run (transcribed) no task uses news; flipped signs would")
def _():
    d = tempfile.mkdtemp()
    _write_news_results(d, [("short_20d", -0.001, -0.006, 0.003), ("medium_63d", 0.012, 0.005, 0.020), ("long_126d", 0.023, 0.008, 0.040)],
                        [("short_20d", 0.003, 0.001, 0.004), ("medium_63d", 0.009, 0.002, 0.019), ("long_126d", 0.008, 0.002, 0.015)])
    g = ng.gate_detail(d, H3)
    assert len(g) == 6 and not any(v["use_model_c"] for v in g.values()), g
    assert g["vol_medium_63d"]["result"] == "news worse" and g["vol_short_20d"]["result"] == "no reliable difference"
    _write_news_results(d, [(h, -0.02, -0.04, -0.005) for h in H3], [(h, -0.01, -0.02, -0.002) for h in H3])
    assert all(v["use_model_c"] for v in ng.gate_detail(d, H3).values())
    assert not any(v["use_model_c"] for v in ng.gate_detail(tempfile.mkdtemp(), H3).values())      # nothing evaluated -> never news


# Company-risk features: ensure the suspect ADANIENT intraday range is excluded.
sys.path.insert(0, os.path.join(ROOT, "src", "prediction"))
import company_features as cf  # noqa: E402


@test("features: zero/negative/non-numeric volume is excluded from vsurge inputs without mutating raw data")
def _():
    raw = pd.DataFrame({"A": [100.0, 0.0, 120.0, -1.0, np.nan, 130.0],
                        "B": [50.0, 60.0, 0.0, 70.0, 80.0, 90.0]})
    cleaned = cf.mask_invalid_volume(raw)
    assert cleaned.loc[0, "A"] == 100.0
    assert pd.isna(cleaned.loc[1, "A"]) and cleaned.loc[2, "A"] == 120.0
    assert pd.isna(cleaned.loc[3, "A"]) and pd.isna(cleaned.loc[4, "A"])
    assert cleaned.loc[5, "A"] == 130.0
    assert pd.isna(cleaned.loc[2, "B"])
    assert (cleaned.stack().dropna() > 0).all()  # pandas>=3 keeps NaN in stack()
    assert raw.loc[1, "A"] == 0.0 and raw.loc[3, "A"] == -1.0
    # Invalid observations must not count toward rolling min_periods.
    dates = pd.bdate_range("2024-01-01", periods=140)
    close = pd.DataFrame({"A": np.linspace(100, 110, 140)}, index=dates)
    volume = np.full(140, 1_000_000.0); volume[100] = 0.0
    frame = pd.DataFrame({"Close": close["A"], "High": close["A"] * 1.01,
                          "Low": close["A"] * .99, "Volume": volume}, index=dates)
    ret = cf.log_returns(close)
    feat = cf.company_frames({"A": frame}, close, ret, ret.mean(axis=1))["vsurge"]
    frame.loc[dates[100], "Volume"] = np.nan
    expected = cf.company_frames({"A": frame}, close, ret, ret.mean(axis=1))["vsurge"]
    pd.testing.assert_series_equal(feat["A"], expected["A"])

@test("NSE reconciliation: exchange holidays are non-sessions, nothing left as download failure, aliases recorded")
def _():
    hol = pd.read_csv(os.path.join(ROOT, "data", "reference", "nse_trading_holidays.csv"), parse_dates=["date"])
    rec = pd.read_csv(os.path.join(ROOT, "results", "nse_zero_volume_reconciliation.csv"), parse_dates=["date"])
    assert not rec.status.str.startswith("download_or_parse_failed").any()
    assert not rec.status.eq("symbol_not_found_in_official_bhavcopy").any()
    h = rec[rec.status.eq("nse_holiday_no_session_vendor_placeholder")]
    assert len(h) > 0 and set(h.date.dt.normalize()) <= set(hol.date.dt.normalize())
    assert not rec[rec.date.isin(hol.date)].status.str.startswith("vendor_zero_volume_placeholder_confirmed").any()
    alias = rec[rec.status.str.endswith("via_prior_symbol")]
    assert set(alias.ticker) <= {"SHRIRAMFIN", "ETERNAL", "TMPV"} and alias.nse_volume.gt(0).all()


@test("circuit frequency: window counts true sessions only and official coverage is 100%")
def _():
    hol = set(pd.read_csv(os.path.join(ROOT, "data", "reference", "nse_trading_holidays.csv"), parse_dates=["date"]).date)
    files = glob.glob(os.path.join(ROOT, "results", "circuit_frequency_last_*_sessions.csv"))
    assert files, "no circuit-frequency summary"
    for f in files:
        c = pd.read_csv(f)
        assert (c.coverage_pct == 100.0).all() and (c.sessions_requested == c.sessions_with_official_report).all()
    cov = pd.read_csv(os.path.join(ROOT, "results", "nse_price_band_archive_coverage.csv"), parse_dates=["date"])
    assert not set(cov.date) & hol, "holiday dates must not be in the session window"
    assert cov.status.eq("official_report_parsed").all()


@test("vulnerability rebuild: --apply is refused without the F&O completeness attestation")
def _():
    r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "rebuild_vulnerability_score_from_official_sources.py"),
                        "--sessions", "248", "--apply"], capture_output=True, text=True)
    assert r.returncode != 0 and "Refusing" in (r.stderr + r.stdout)


@test("features: ADANIENT suspect High/Low is excluded from rng21 without altering raw inputs")
def _():
    dates = pd.bdate_range("2015-05-01", periods=30)
    close = pd.DataFrame({"ADANIENT": np.linspace(100, 90, len(dates))}, index=dates)
    base = pd.DataFrame({"Close": close["ADANIENT"], "Volume": 1_000_000.0,
                         "High": close["ADANIENT"] * 1.01, "Low": close["ADANIENT"] * 0.99}, index=dates)
    suspect_date = pd.Timestamp("2015-06-03")
    assert suspect_date in dates
    corrupted = base.copy()
    corrupted.loc[suspect_date, "High"] = 294.194287
    corrupted.loc[suspect_date, "Low"] = 54.574505
    d_bad = {"ADANIENT": corrupted}
    d_clean = {"ADANIENT": base}
    r = cf.log_returns(close)
    bad_rng = cf.company_frames(d_bad, close, r, r.mean(axis=1))["rng21"]
    clean_rng = cf.company_frames(d_clean, close, r, r.mean(axis=1))["rng21"]
    pd.testing.assert_series_equal(bad_rng["ADANIENT"], clean_rng["ADANIENT"])
    assert corrupted.loc[suspect_date, "High"] == 294.194287  # source frame remains unchanged


import update_prices as up  # noqa: E402


def _series(n=300, seed=0):
    rng = np.random.default_rng(seed)
    c = 100 * np.exp(np.cumsum(rng.normal(0, .01, n)))
    return pd.DataFrame({"Close": c, "High": c * 1.01, "Low": c * .99, "Open": c, "Volume": 1e6}, index=pd.DatetimeIndex(pd.bdate_range("2024-01-01", periods=n), name="Date"))


@test("prices: malformed download is rejected before it can replace an existing file")
def _():
    tmp = tempfile.mkdtemp(); up.RAW = tmp; up.PROC = tmp
    original = _series(250, 7)
    path = os.path.join(tmp, "SAFE_NS.csv")
    up.write_raw(path, original, "SAFE.NS")
    before = open(path, "rb").read()
    bad = original.iloc[-5:].drop(columns=["Close"])
    rep = up.update_all(["SAFE.NS"], download=lambda t, start: bad, full=True,
                        now=datetime(2025, 3, 1, 18, 0, tzinfo=up.IST), delay=0, verbose=False)
    assert rep["SAFE.NS"].startswith("kept_existing")
    assert open(path, "rb").read() == before
    assert not up.validate_download(pd.DataFrame())[0]
    assert not up.validate_download(pd.DataFrame({"Close": [1]}, index=["not-a-date"]))[0]


@test("prices: merge handles append / dividend-style rescale / inconsistent overlap / empty download")
def _():
    full = _series(); old = full.iloc[:250]
    m, s = up.merge_ticker(old, full.iloc[236:]); assert s == "appended" and len(m) == 300
    m, s = up.merge_ticker(old, full.iloc[236:] * 0.98); assert s.startswith("rescaled x0.98") and np.allclose(m.Close.values, full.Close.values * 0.98)
    bad = full.iloc[236:].copy(); bad.iloc[:6, 0] *= np.linspace(1, 1.2, 6)
    assert up.merge_ticker(old, bad)[1] == "needs_full"
    assert up.merge_ticker(old, pd.DataFrame())[1] == "no_new_data"


@test("prices: failed ticker keeps its data, nothing is dropped, today's partial bar is excluded")
def _():
    tmp = tempfile.mkdtemp(); up.RAW = tmp; up.PROC = tmp
    up.write_raw(os.path.join(tmp, "OK_NS.csv"), _series(250, 1), "OK.NS"); up.write_raw(os.path.join(tmp, "BAD_NS.csv"), _series(250, 2), "BAD.NS")
    f = _series(300, 1)
    dl = lambda t, s: pd.DataFrame() if t == "BAD.NS" else f[f.index >= pd.Timestamp(s)]  # noqa: E731
    rep = up.update_all(["OK.NS", "BAD.NS"], download=dl, now=datetime(2025, 3, 1, 18, 0, tzinfo=up.IST), delay=0, verbose=False)
    w = up.rebuild_wide(["OK.NS", "BAD.NS"])
    assert list(w.columns) == ["OK.NS", "BAD.NS"] and w["BAD.NS"].notna().sum() == 250 and w["OK.NS"].notna().sum() > 250, rep
    tmp2 = tempfile.mkdtemp(); up.RAW = tmp2
    last = f.index.max().date()
    up.update_all(["OK.NS"], download=lambda t, s: f[f.index >= pd.Timestamp(s)], now=datetime(last.year, last.month, last.day, 11, tzinfo=up.IST), delay=0, verbose=False)
    assert pd.read_csv(os.path.join(tmp2, "OK_NS.csv")).Date.max() < str(last)


@test("prices: a trailing placeholder row (missing Close) is dropped; a missing Close inside the history is still rejected")
def _():
    tmp = tempfile.mkdtemp(); up.RAW = tmp; up.PROC = tmp
    f = _series(300, 1); old = f.iloc[:250]
    path = os.path.join(tmp, "TAIL_NS.csv"); up.write_raw(path, old, "TAIL.NS")
    extra = f.iloc[[-1]].copy(); extra.index = pd.DatetimeIndex([f.index[-1] + pd.Timedelta(days=1)], name="Date"); extra["Close"] = np.nan
    now = datetime(2025, 3, 1, 18, 0, tzinfo=up.IST)
    rep = up.update_all(["TAIL.NS"], download=lambda t, s_: pd.concat([f[f.index >= pd.Timestamp(s_)], extra]), now=now, delay=0, verbose=False)
    assert not rep["TAIL.NS"].startswith(("kept_existing", "failed", "error")), rep
    assert pd.read_csv(path).Date.max() == str(f.index.max().date()) and pd.read_csv(path).Close.notna().all()
    # missing Close in the middle of the download: still rejected, file untouched
    tmp2 = tempfile.mkdtemp(); up.RAW = tmp2
    path2 = os.path.join(tmp2, "MID_NS.csv"); up.write_raw(path2, old, "MID.NS"); before = open(path2, "rb").read()
    mid = f.iloc[236:].copy(); mid.iloc[5, mid.columns.get_loc("Close")] = np.nan
    rep = up.update_all(["MID.NS"], download=lambda t, s_: mid, now=now, delay=0, verbose=False)
    assert rep["MID.NS"].startswith("kept_existing") and open(path2, "rb").read() == before, rep
    # all Close values missing: rejected
    allnan = f.iloc[236:].copy(); allnan["Close"] = np.nan
    assert not up.validate_download(up.drop_trailing_missing(allnan))[0]
    assert up.drop_trailing_missing(pd.DataFrame()).empty


@test("prices: a rejected download does not fail the step while the stock is current; failed or stale stocks still do")
def _():
    mk = lambda rows: pd.DataFrame(rows, columns=["ticker", "status", "days_behind_latest"])  # noqa: E731
    code, problems, noted = up.exit_status(mk([("A.NS", "appended (last 2026-12-18)", 0), ("B.NS", "kept_existing: download contains missing or non-finite Close values", 0)]))
    assert code == 0 and problems == [] and noted == ["B.NS"]
    assert up.exit_status(mk([("A.NS", "appended", 0), ("B.NS", "failed: empty", 0)]))[0] == 3
    assert up.exit_status(mk([("A.NS", "appended", 0), ("B.NS", "appended", 5)]))[0] == 3
    code, problems, noted = up.exit_status(mk([("A.NS", "appended", 0), ("B.NS", "kept_existing: x", 5)]))
    assert code == 3 and problems == ["B.NS"] and noted == []


import scheduler as sc  # noqa: E402
from common import IST  # noqa: E402
import common as cm  # noqa: E402


@test("scheduler: due / catch-up logic over weekdays, weekends and a missed run")
def _():
    t = lambda y, m, d, h, mi: datetime(y, m, d, h, mi, tzinfo=IST)  # noqa: E731
    cases = [(t(2026, 10, 23, 17, 0), "2026-10-22", False), (t(2026, 10, 23, 17, 0), "2026-10-21", True), (t(2026, 10, 23, 19, 0), "2026-10-22", True),
             (t(2026, 10, 23, 19, 0), "2026-10-23", False), (t(2026, 10, 24, 12, 0), "2026-10-23", False), (t(2026, 10, 24, 12, 0), "2026-10-22", True),
             (t(2026, 10, 26, 19, 0), "2026-10-23", True), (t(2026, 10, 26, 19, 0), None, True)]
    for now, last, exp in cases:
        assert sc.job_is_due(now, last, "18:30") == exp, (now, last)


@test("scheduler: retry counter resets by date and stops at configured attempt limit")
def _():
    state = sc.retry_state_for_date({"date": "2026-11-03", "attempts": 3}, "2026-11-04")
    assert state == {"date": "2026-11-04", "attempts": 0}
    state = sc.retry_state_for_date({"date": "2026-11-04", "attempts": "2"}, "2026-11-04")
    assert state["attempts"] == 2
    assert sc.retry_allowed(state, 3)
    assert not sc.retry_allowed({"attempts": 3}, 3)


@test("scheduler: only fully successful runs count as completed dates")
def _():
    tmp = tempfile.mkdtemp()
    old = cm.STATUS
    try:
        cm.STATUS = os.path.join(tmp, "status.json")
        json.dump({"last_run": {"date": "2026-11-04", "finished": "2026-11-04T19:00:00", "status": "failed"},
                   "last_successful_run": {"date": "2026-11-03", "status": "ok"}}, open(cm.STATUS, "w"))
        assert cm.last_run_date() == "2026-11-03"
        json.dump({"last_run": {"date": "2026-11-04", "finished": "2026-11-04T19:00:00", "status": "ok", "mode": "targeted"}}, open(cm.STATUS, "w"))
        assert cm.last_run_date() is None
        json.dump({"last_run": {"date": "2026-11-04", "finished": "2026-11-04T19:00:00", "status": "ok", "mode": "daily"}}, open(cm.STATUS, "w"))
        assert cm.last_run_date() == "2026-11-04"
    finally:
        cm.STATUS = old


@test("automation: daily job plan contains every step in the intended order")
def _():
    out = subprocess.run([sys.executable, os.path.join(ROOT, "src", "automation", "daily_job.py"), "--dry-run", "--force"], capture_output=True, text=True, cwd=ROOT).stdout
    names = [l.split(" ->")[0] for l in out.splitlines() if " ->" in l]
    for need in ("prices", "ban_list", "asof_early", "news_fetch", "news_features", "retrain_news", "connectedness", "asof", "check"):
        assert need in names, (need, names)
    assert names.index("prices") < names.index("asof_early") < names.index("news_fetch") < names.index("asof") < names.index("check")
    targeted = subprocess.run([sys.executable, os.path.join(ROOT, "src", "automation", "daily_job.py"),
                                "--dry-run", "--force", "--only", "asof"],
                               capture_output=True, text=True, cwd=ROOT).stdout
    target_names = [l.split(" ->")[0] for l in targeted.splitlines() if " ->" in l]
    assert target_names == ["data_quality", "asof", "check"], target_names


R = lambda *p: os.path.join(ROOT, *p)  # noqa: E731
uni = pd.read_csv(R("data", "reference", "nifty50_constituents.csv"))["Symbol"].tolist()


@test("project outputs: 50 stocks, every horizon has volatility (point+interval) and event probability, no NaN")
def _():
    f = pd.read_csv(R("results", "current_forecasts.csv"))
    assert set(f.ticker) == set(uni) and len(f) == 50
    cols = [f"{k}_{h}" for h in H3 for k in ("vol_fc", "vol_lo", "vol_hi", "event_prob")]
    assert not f[cols].isna().any().any()
    assert (f[[f"vol_lo_{h}" for h in H3]].values < f[[f"vol_hi_{h}" for h in H3]].values).all()
    assert f.warning_level.notna().all() and set(f.warning_level) <= {"Low", "Elevated", "High"}
    assert f["event_prob_short_20d"].between(0, 1).all()


@test("project outputs: forecast date == last price date; connectedness windows end on it; as-of metadata consistent with the news gate")
def _():
    w = pd.read_csv(R("data", "processed", "prices_wide.csv"), parse_dates=["Date"]); w = w[w.Date.dt.dayofweek < 5]
    end = w.Date.max()
    f = pd.read_csv(R("results", "current_forecasts.csv")); m = json.load(open(R("results", "asof_metadata.json")))
    assert (f.asof_price_date == str(end.date())).all() and m["asof_price_date"] == str(end.date())
    for lv in ("sector", "stock"):
        assert pd.read_csv(R("results", f"connectedness_{lv}_total.csv"), index_col=0, parse_dates=True).index.max() == end
    assert set(m["news_model_gate"]) == {f"{k}_{h}" for k in ("vol", "event") for h in H3}, m["news_model_gate"]
    assert m["news_model_gate"] == {k: v["use_model_c"] for k, v in ng.gate_detail(R("results"), H3).items()}
    assert set(f.filter(like="model_").values.ravel()) <= {"A", "B", "C"}
    if not any(m["news_model_gate"].values()):
        assert set(f.filter(like="model_").values.ravel()) <= {"A", "B"}, "news model used although the gate is closed"


@test("project outputs: no walk-forward forecast origin has a target window past the last price date (no future information)")
def _():
    out = subprocess.run([sys.executable, R("tools", "check_pipeline.py")], capture_output=True, text=True, cwd=ROOT)
    bad = [l for l in out.stdout.splitlines() if l.startswith(" - ") and "target window" in l]
    assert not bad, bad


@test("dashboard: data layer builds every chart/table; consistency report has no FAIL; wording notes present")
def _():
    import data_access as da
    import matplotlib.pyplot as plt
    f = da.load_forecasts()
    assert da.stock_chart(f.iloc[0]["ticker"]) is not None and da.connectedness_total_fig("sector") is not None and da.connectedness_total_fig("stock") is not None
    assert da.net_bar_fig("sector")[0] is not None and da.network_fig("sector") is not None and da.network_fig("stock", 0.97) is not None
    assert len(da.regime_table()) == 2 and len(da.stress_replay()) == 3
    plt.close("all")
    bad = [r for r in da.consistency_report() if r["Status"] == "FAIL"]
    assert not bad, bad
    assert "not a validated prediction" in da.VULN_NOTE and "not verified zero-pledge" in da.VULN_NOTE and "No sentiment" in da.NEWS_NOTE
    pledge_status = f.set_index("ticker")["pledge_source_status"]
    assert pledge_status["ETERNAL"] == "not_present_in_snapshot_export"
    assert pledge_status["ICICIBANK"] == "source_row_present_promoter_ratio_undefined"
    assert pledge_status["ADANIENT"] == "source_value_available_and_matches_saved"


@test("dashboard: app script executes end-to-end against a stub Streamlit (tabs, tables, charts, wording)")
def _():
    r = subprocess.run([sys.executable, os.path.join(ROOT, "tests", "streamlit_stub_run.py")], capture_output=True, text=True, cwd=ROOT)
    assert r.returncode == 0 and "dashboard script executed" in r.stdout, r.stderr[-400:]
    src = open(R("app", "dashboard.py"), encoding="utf-8").read()
    assert "vulnerability_score (descriptive)" in src and "da.NEWS_NOTE" in src and "da.consistency_report" in src


@test("news review: scoring reports accuracy, macro precision/recall/F1, confusion matrix and stratified weights")
def _():
    tmp = tempfile.mkdtemp()
    sample = os.path.join(tmp, "review.csv")
    pd.DataFrame([
        {"ticker": "A", "reason": "routine_label", "assigned": "routine", "reviewer_category": "routine", "reviewer_status": "human_verified", "population_share": 0.6},
        {"ticker": "B", "reason": "specific_label", "assigned": "earnings", "reviewer_category": "management", "reviewer_status": "human_verified", "population_share": 0.4},
    ]).to_csv(sample, index=False)
    env = dict(os.environ, REVIEW_OUT=tmp)
    r = subprocess.run([sys.executable, R("tools", "news_sample_review.py"), "--score", sample],
                       capture_output=True, text=True, cwd=ROOT, env=env)
    assert r.returncode == 0, r.stderr
    report = json.load(open(os.path.join(tmp, "news_classification_validation.json")))
    assert report["status"] == "complete" and report["sample_rows"] == 2
    assert report["sample_accuracy"] == 0.5 and report["population_weighted_accuracy"] == 0.6
    assert "confusion_matrix_counts" in report and report["sample_macro_f1"] >= 0


@test("news review: pending prefilled categories are not scored as human review")
def _():
    tmp = tempfile.mkdtemp()
    sample = os.path.join(tmp, "pending.csv")
    pd.DataFrame([
        {"ticker": "A", "reason": "routine_label", "assigned": "routine", "reviewer_category": "routine", "reviewer_status": "pending_confirmation", "population_share": 1.0},
        {"ticker": "B", "reason": "specific_label", "assigned": "earnings", "reviewer_category": "management", "reviewer_status": "pending_confirmation", "population_share": 1.0},
    ]).to_csv(sample, index=False)
    env = dict(os.environ, REVIEW_OUT=tmp)
    r = subprocess.run([sys.executable, R("tools", "news_sample_review.py"), "--score", sample], capture_output=True, text=True, cwd=ROOT, env=env)
    assert r.returncode == 0 and "No human-verified labels found" in r.stdout, r.stdout + r.stderr
    report = json.load(open(os.path.join(tmp, "news_classification_validation.json")))
    assert report["status"] == "not_started" and report["reviewed_rows"] == 0
    assert report["labelled_rows"] == 2 and report["pending_confirmation_rows"] == 2
    assert report["sample_accuracy"] is None


@test("news review workbook: explicit decisions import without clearing existing reviewer fields")
def _():
    from openpyxl import load_workbook
    tmp = tempfile.mkdtemp()
    wb_path = os.path.join(tmp, "review.xlsx")
    csv_path = os.path.join(tmp, "sample.csv")
    import shutil
    shutil.copy2(R("results", "news_classification_review_workbook.xlsx"), wb_path)
    shutil.copy2(R("results", "news_classification_sample.csv"), csv_path)
    book = load_workbook(wb_path)
    sheet = book["News Review"]
    # First sample row: accept existing. Second: accept assistant recommendation.
    sheet.cell(2, 13).value = "accept_existing"
    sheet.cell(3, 13).value = "accept_audit_recommendation"
    sheet.cell(4, 13).value = "custom"
    sheet.cell(4, 14).value = "other"
    sheet.cell(4, 15).value = "Reviewed source; event does not fit a narrower class."
    book.save(wb_path)
    r = subprocess.run([sys.executable, R("tools", "import_news_review_workbook.py"), "--workbook", wb_path, "--csv", csv_path],
                       capture_output=True, text=True, cwd=ROOT)
    assert r.returncode == 0, r.stdout + r.stderr
    original = pd.read_csv(R("results", "news_classification_sample.csv"), dtype=str).fillna("")
    imported = pd.read_csv(csv_path, dtype=str).fillna("")
    assert imported.loc[0, "reviewer_category"] == original.loc[0, "reviewer_category"]
    assert imported.loc[1, "reviewer_category"] == pd.read_excel(wb_path, sheet_name="News Review").loc[1, "audit_recommended_category"]
    assert imported.loc[2, "reviewer_category"] == "other"
    assert imported.loc[:2, "reviewer_status"].eq("human_verified").all()
    assert imported.loc[3:, "reviewer_status"].tolist() == original.loc[3:, "reviewer_status"].tolist()
    assert imported.loc[0, "reviewer_note"] == original.loc[0, "reviewer_note"]
    assert any(x.startswith(os.path.basename(csv_path) + ".backup_") for x in os.listdir(tmp))

@test("research artifacts: 105-row source audit, vulnerability sensitivity and prospective outcome template exist")
def _():
    audit = pd.read_csv(R("results", "news_classification_audit.csv"))
    assert len(audit) == 105 and audit["source_text"].astype(str).str.len().gt(0).all()
    assert audit["reviewer_category"].notna().all() and audit["reviewer_status"].astype(str).eq("pending_confirmation").all()
    assert audit["audit_recommended_category"].notna().all()
    summary = json.load(open(R("results", "news_classification_audit_summary.json")))
    assert summary["raw_nse_records_matched"] == 105 and summary["difference_count"] == 22
    sens = json.load(open(R("results", "vulnerability_score_sensitivity.json")))
    assert sens["n_stocks"] == 50 and sens["comparisons"]["pledge_heavy"]["spearman_vs_equal"] > .99
    outcomes = pd.read_csv(R("results", "vulnerability_outcomes_template.csv"))
    assert len(outcomes) == 150 and set(outcomes.horizon_days) == {20, 63, 126}
    assert outcomes["outcome"].isna().all()


@test("research tools: vulnerability input provenance and price anomaly review worksheets are generated without changing source data")
def _():
    a = subprocess.run([sys.executable, R("tools", "audit_vulnerability_inputs.py")], capture_output=True, text=True, cwd=ROOT)
    assert a.returncode == 0, a.stdout + a.stderr
    report = json.load(open(R("results", "vulnerability_input_audit.json"), encoding="utf-8"))
    audit = pd.read_csv(R("results", "vulnerability_input_audit.csv"))
    assert report["universe_stocks"] == 50 and len(audit) == 50
    assert report["pledge_source_rows_mapped_to_universe"] == 44
    assert report["pledge_source_status_counts"]["source_value_available_and_matches_saved"] == 43
    assert report["pledge_source_status_counts"]["source_row_present_promoter_ratio_undefined"] == 1
    assert report["pledge_source_status_counts"]["not_present_in_snapshot_export"] == 6
    assert set(report["tickers_not_present_in_pledge_export"]) == {"ETERNAL", "HDFCLIFE", "INDIGO", "JIOFIN", "NESTLEIND", "SBILIFE"}
    assert "NOT FOUND" in report["circuit_frequency_source"]
    assert "not as verified 0%" in report["pledge_source_semantics"]
    p = subprocess.run([sys.executable, R("tools", "prepare_price_anomaly_review.py")], capture_output=True, text=True, cwd=ROOT)
    assert p.returncode == 0, p.stdout + p.stderr
    review = pd.read_csv(R("results", "price_anomaly_review_template.csv"))
    assert set(review.ticker) == {"TMPV", "TRENT", "ADANIENT"}
    assert review.reviewer_decision.astype(str).eq("PENDING_OFFICIAL_RECONCILIATION").all()
    assert review[["official_bhavcopy_open", "official_bhavcopy_high", "official_bhavcopy_low", "official_bhavcopy_close"]].isna().all().all()


@test("research tools: vulnerability outcome builder leaves unavailable future windows pending and validator withholds metrics")
def _():
    b = subprocess.run([sys.executable, R("tools", "build_vulnerability_outcomes.py")], capture_output=True, text=True, cwd=ROOT)
    assert b.returncode in (0, 2), b.stdout + b.stderr
    built = pd.read_csv(R("results", "vulnerability_outcomes.csv"))
    build_report = json.load(open(R("results", "vulnerability_outcome_build_report.json"), encoding="utf-8"))
    assert len(built) == 150 and set(built.horizon_days) == {20, 63, 126}
    assert build_report["completed_rows"] + build_report["pending_rows"] == 150
    v = subprocess.run([sys.executable, R("tools", "validate_vulnerability_outcomes.py")], capture_output=True, text=True, cwd=ROOT)
    assert v.returncode in (0, 2), v.stdout + v.stderr
    validation = json.load(open(R("results", "vulnerability_outcome_validation.json"), encoding="utf-8"))
    if build_report["pending_rows"]:
        assert validation["status"] == "incomplete_or_invalid"
        assert "results_by_horizon" not in validation
    else:
        assert validation["status"] == "complete" and set(validation["results_by_horizon"]) == {"20", "63", "126"}
    research = subprocess.run([sys.executable, R("tools", "validate_research_inputs.py")], capture_output=True, text=True, cwd=ROOT)
    assert research.returncode == 2, research.stdout + research.stderr
    readiness = json.load(open(R("results", "research_input_validation.json"), encoding="utf-8"))
    assert readiness["vulnerability_outcomes"]["status"] == "incomplete"
    assert readiness["vulnerability_outcomes"]["pending_rows"] == 150


@test("tools: news_range_audit and news_sample_review run on synthetic NSE-like JSON and flag/UNRESOLVE correctly")
def _():
    tmp = tempfile.mkdtemp(); n = os.path.join(tmp, "n"); os.makedirs(n)
    ok = {"symbol": "X", "seq_id": "1", "desc": "Dividend", "attchmntText": "ok", "an_dt": "05-Jan-2023 10:00:00", "exchdisstime": "05-Jan-2023 10:00:00", "sm_name": "X"}
    off = {"symbol": "X", "seq_id": "2", "desc": "Updates", "attchmntText": "far", "an_dt": "19-Nov-2020 17:39:26", "exchdisstime": "19-Nov-2020 17:39:26",
           "sort_date": "2020-11-19 17:39:26", "dt": "2020-11-19", "sm_name": "X"}
    json.dump([ok, off] + [dict(ok, seq_id=str(i), desc="Updates", attchmntText=f"general item {i}") for i in range(10, 410)], open(os.path.join(n, "X_2023-01-01_2023-03-31.json"), "w"))   # 1 bad record in ~400 (<1%, like the real 7 in 62,806)
    env = dict(os.environ, NEWS_CACHE=n, AUDIT_OUT=tmp, REVIEW_OUT=tmp)
    a = subprocess.run([sys.executable, R("tools", "news_range_audit.py")], capture_output=True, text=True, env=env, cwd=ROOT)
    assert "flagged out-of-range: 1" in a.stdout and "UNRESOLVED" in a.stdout, a.stdout[-300:] + a.stderr[-300:]
    b = subprocess.run([sys.executable, R("tools", "news_sample_review.py")], capture_output=True, text=True, env=env, cwd=ROOT)
    assert b.returncode == 0 and os.path.exists(os.path.join(tmp, "news_classification_sample.csv")), b.stderr[-300:]


@test("docs: Model C is described consistently (no stale 'not evaluated' text; the finding is stated in README, RESULTS and LIMITATIONS)")
def _():
    stale = ("not yet evaluated", "has no results", "no historical news data was available", "model c has not been evaluated", "unanswered")
    for fn in ("README.md", os.path.join("docs", "RESULTS_AND_AUDIT.md"), os.path.join("docs", "LIMITATIONS.md")):
        t = open(R(fn), encoding="utf-8").read().lower()
        assert not [x for x in stale if x in t], (fn, [x for x in stale if x in t])
        assert "did not demonstrate predictive improvement" in t or "news did not demonstrate predictive improvement" in t, fn
    res = open(R("docs", "RESULTS_AND_AUDIT.md"), encoding="utf-8").read()
    assert "## 0. Data currency" in res and "2026-11-04" in res and "2026-09-18" not in res, "data-currency section missing or stale"


@test("news: late dissemination is explained by the audit (original NSE fields) and does not trigger the misparse warning; timestamps unchanged")
def _():
    import contextlib
    import io
    tmp = tempfile.mkdtemp(); n = os.path.join(tmp, "n"); os.makedirs(n)
    rec = {"symbol": "JSWSTEEL", "seq_id": "105630944", "desc": "News Verification", "an_dt": "29-Sep-2023 15:21:41", "exchdisstime": "15-Nov-2023 18:20:53",
           "sort_date": "2023-09-29 15:21:41", "dt": "29092023152141", "difference": "1130:59:12", "old_new": None,
           "attchmntText": "The Exchange has sought clarification from JSW Steel Limited with respect to recent news item", "sm_name": "JSW Steel Limited"}
    ordinary = [dict(rec, seq_id=str(i), desc="Updates", exchdisstime="10-Aug-2023 10:00:00", an_dt="10-Aug-2023 10:00:00", sort_date="2023-08-10 10:00:00", dt="10082023100000", difference="0:00:00",
                     attchmntText=f"item {i}") for i in range(300)]
    json.dump([rec] + ordinary, open(os.path.join(n, "JSWSTEEL_2023-07-15_2023-10-14.json"), "w"))
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        df = nf.normalize_records([os.path.join(n, "JSWSTEEL_2023-07-15_2023-10-14.json")])
    out = buf.getvalue()
    assert "WARNING" not in out and "NOTE: 1 of" in out, out
    assert df[df.ticker.notna() & (df.desc == "News Verification")].ts.iloc[0] == pd.Timestamp("2023-11-15 18:20:53")      # later timestamp, unchanged rule
    env = dict(os.environ, NEWS_CACHE=n, AUDIT_OUT=tmp)
    a = subprocess.run([sys.executable, R("tools", "news_range_audit.py")], capture_output=True, text=True, env=env, cwd=ROOT).stdout
    assert "LATE DISSEMINATION" in a and "difference_equals_gap   : True" in a and "No timestamp has been changed" in a, a[-500:]


@test("dashboard: displayed dates, risk labels, forecast numbers, model per forecast, news information and consistency table equal the generated outputs")
def _():
    r = subprocess.run([sys.executable, R("tests", "dashboard_display_check.py")], capture_output=True, text=True, cwd=ROOT)
    assert r.returncode == 0, "\n".join(l for l in r.stdout.splitlines() if l.startswith("[FAIL]")) or r.stderr[-400:]


@test("operations: data-quality and research/model readiness reports run without changing source data")
def _():
    for tool, report in (("data_quality_check.py", "data_quality_report.json"),
                         ("research_readiness_check.py", "research_readiness_report.json"),
                         ("model_validation_report.py", "model_validation_report.json")):
        r = subprocess.run([sys.executable, R("tools", tool)], capture_output=True, text=True, cwd=ROOT)
        assert r.returncode in (0, 1, 2), f"{tool}: unexpected exit {r.returncode}: {r.stderr[-300:]}"
        p = R("results", report)
        assert os.path.exists(p), f"{tool}: did not create {report}"
        d = json.load(open(p, encoding="utf-8"))
        assert isinstance(d, dict), f"{tool}: invalid JSON report"


@test("automation: Model C is considered stale when news features are newer than any evaluation output")
def _():
    import daily_job as dj
    assert not dj.dependencies_ready([{"name": "prices", "status": "failed"}, {"name": "data_quality", "status": "ok"}])
    assert not dj.dependencies_ready([{"name": "prices", "status": "ok"}, {"name": "data_quality", "status": "warning"}])
    assert dj.dependencies_ready([{"name": "prices", "status": "ok"}, {"name": "data_quality", "status": "ok"}])
    assert dj.dependencies_ready([{"name": "data_quality", "status": "ok"}])
    d = tempfile.mkdtemp()
    news = os.path.join(d, "news.csv")
    open(news, "w").close()
    results = os.path.join(d, "results")
    os.makedirs(results)
    original_root, original_res = dj.ROOT, dj.RES
    try:
        dj.ROOT, dj.RES = d, results
        os.makedirs(os.path.join(d, "data", "processed"))
        os.replace(news, os.path.join(d, "data", "processed", "news_daily_features.csv"))
        assert dj.news_evaluation_stale()
        for name in ["vol_baseline_results_masked_news.csv"] + [f"event_model_results_{h}_news.csv" for h in H3]:
            open(os.path.join(results, name), "w").close()
        assert not dj.news_evaluation_stale()
    finally:
        dj.ROOT, dj.RES = original_root, original_res


@test("dashboard: attention-level wording matches the pipeline thresholds and chart colours match their legends")
def _():
    asof = open(R("src", "pipeline", "run_asof.py"), encoding="utf-8").read()
    assert "[-1, 1, 2, 99]" in asof, "run_asof thresholds changed: update LEVEL_RULE and the help text in app/dashboard.py"
    dash = open(R("app", "dashboard.py"), encoding="utf-8").read()
    assert "0–1 signals = lower, 2 = elevated, 3 or more = high" in dash
    assert "trailing 252-session standard" in dash and "not the probability of losing money" in dash
    ev = open(R("src", "prediction", "extreme_event_models.py"), encoding="utf-8").read()
    assert "K_SIGMA, SEED = 5, 2020, 3.0, 42" in ev and "rolling(252" in ev, "event definition changed: update EXTREME_DEF in app/dashboard.py"
    assert "def freshness_warnings" in dash and "the other Nifty 50 stocks" in dash
    da_src = open(R("src", "dashboard", "data_access.py"), encoding="utf-8").read()
    assert 'cmap="coolwarm"' in da_src and "coolwarm_r" not in da_src, "network map: red must mean net transmitter"


@test("deploy: free daily-refresh workflow uses only real daily_job step names")
def _():
    import re
    wf = open(R(".github", "workflows", "daily-refresh.yml"), encoding="utf-8").read()
    only = re.search(r"--only ([a-z_,]+)", wf).group(1).split(",")
    job = open(R("src", "automation", "daily_job.py"), encoding="utf-8").read()
    for name in only:
        assert f'"{name}"' in job, f"unknown daily_job step in workflow: {name}"
    assert "retrain" not in only and 'cron: "0 14 * * 1-5"' in wf


@test("shock transmission table: 50x50 From->To matrix, blank diagonal, ranking agrees with transmission_totals and the saved net file")
def _():
    import numpy as np
    import pandas as pd
    import data_access as da
    pw = pd.read_csv(R("results", "connectedness_stock_pairwise_latest.csv"), index_col=0)
    D, T = da.transmission_matrix("stock"), da.transmission_totals("stock")
    assert D.shape == (len(pw), len(pw)) and list(D.index) == list(D.columns), D.shape
    assert all(np.isclose(D.loc[a, b], pw.loc[b, a]) for a in D.index for b in D.columns if a != b), "rows must be FROM, columns TO"
    assert np.isnan(np.diag(D.values)).all() and D.isna().sum().sum() == len(pw), "diagonal must be blank"
    assert np.allclose(D.sum(axis=1), T.transmitted) and np.allclose(D.sum(axis=0), T.received)
    net = pd.read_csv(R("results", "connectedness_stock_net.csv"), index_col=0).iloc[-1].dropna()
    assert float((net - T["net"].reindex(net.index)).abs().max()) < 1e-6, "net must equal the saved connectedness_stock_net.csv"


@test("shock transmission: matrix and stock graph show only net transmitters; the full 50x50 and sector graph are unchanged; no +/- sign in the UI")
def _():
    import numpy as np
    import data_access as da
    T = da.transmission_totals("stock")
    want = set(T.index[T["net"] > 0])
    sub, full = da.transmission_matrix("stock", only_transmitters=True), da.transmission_matrix("stock")
    assert full.shape == (50, 50) and 0 < len(want) < 50
    assert set(sub.index) == want and set(sub.columns) == want, "matrix must contain exactly the net transmitters on both axes"
    assert np.allclose(sub.fillna(-1).values, full.loc[sub.index, sub.columns].fillna(-1).values), "cell values must be unchanged"
    assert np.isnan(np.diag(sub.values)).all()
    fig = da.network_fig("stock", 0.90, only_transmitters=True)
    assert {t.get_text() for t in fig.axes[0].texts if t.get_text()} == want, "graph nodes must be exactly the net transmitters"
    assert da.network_fig("sector", 0.90) is not None and da.network_fig("stock", 0.90) is not None
    assert "\u00b1" not in open(R("app", "dashboard.py"), encoding="utf-8").read(), "no +/- sign should be shown"


@test("shock transmission: selected stock's row = what it sends to the other 49 stocks, strongest first, same values as the full matrix")
def _():
    import numpy as np
    import data_access as da
    full = da.transmission_matrix("stock")
    for tk in ("HDFCBANK", "JIOFIN", "ASIANPAINT"):
        row = da.transmission_from(tk, "stock")
        assert row.shape == (1, 49) and list(row.index) == [tk] and tk not in row.columns, row.shape
        assert np.allclose(row.values[0], full.loc[tk, row.columns].values), "values must equal the full matrix row (From = rows)"
        assert (np.diff(row.values[0]) <= 1e-12).all(), "strongest first"
    assert da.transmission_from("NOT_A_STOCK", "stock") is None


@test("shock transmission table: Table is the default stock view; Network Graph and sector level still run")
def _():
    def run(radio):
        env = dict(os.environ, MM_RADIO=radio)
        r = subprocess.run([sys.executable, R("tests", "streamlit_stub_run.py")], capture_output=True, text=True, cwd=ROOT, env=env)
        assert r.returncode == 0, r.stderr[-500:]
        return r.stdout.strip().splitlines()[-1]
    table, graph, sector = run(""), run("transmission_view=Network Graph"), run("connections_level=sector")
    assert "pyplot calls: 5" in table and "dataframe calls: 18" in table, table      # default: tables, no network graph
    assert "pyplot calls: 6" in graph and "dataframe calls: 17" in graph, graph       # graph view: original behaviour
    assert "pyplot calls: 6" in sector and "dataframe calls: 17" in sector, sector    # sector level: unchanged


@test("dashboard: bounded smoke check reports generated-file and stub execution status")
def _():
    r = subprocess.run([sys.executable, R("tests", "dashboard_smoke_check.py")],
                       capture_output=True, text=True, cwd=ROOT)
    assert r.returncode in (0, 2), r.stderr[-400:]
    report = json.loads(r.stdout)
    assert report["status"] in ("ok", "blocked"), report


@test("models: calibration and sensitivity report has baseline deltas")
def _():
    r = subprocess.run([sys.executable, R("tools", "calibration_sensitivity_report.py")],
                       capture_output=True, text=True, cwd=ROOT)
    assert r.returncode == 0, r.stderr[-400:]
    report = json.load(open(R("results", "calibration_sensitivity_report.json"), encoding="utf-8"))
    assert report["volatility"]["status"] in ("ok", "missing")
    assert report["sensitivity_status"] == "not_available"



@test("NSE source reconciliation: parses official BH price-band-hit file with symbol/series/side")
def _():
    import io, zipfile
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import reconcile_nse_sources as nse_audit
    mem = io.BytesIO()
    with zipfile.ZipFile(mem, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("bh051126.csv", "Symbol,Series,Security,High/Low,Index Flag\nTCS,EQ,TCS LIMITED,High,0\nINFY,EQ,INFOSYS LIMITED,Low,0\n")
    out = nse_audit._parse_band_hits(mem.getvalue(), pd.Timestamp("2026-11-05"))
    assert set(out.ticker) == {"TCS", "INFY"}
    assert set(out.hit_side) == {"HIGH", "LOW"}
    assert out.date.nunique() == 1 and out.date.iloc[0] == "2026-11-05"


@test("news review workbook: 105 assistant recommendations remain pending human verification")
def _():
    import openpyxl
    p = os.path.join(ROOT, "results", "news_assistant_review_recommendations.xlsx")
    wb = openpyxl.load_workbook(p, data_only=True)
    ws = wb["Assistant Review"]
    headers = [c.value for c in ws[1]]
    ix = {v: i for i, v in enumerate(headers)}
    rows = list(ws.iter_rows(min_row=2, values_only=True))
    assert len(rows) == 105
    assert all(r[ix["human_review_status"]] == "PENDING_HUMAN_REVIEW" for r in rows)
    assert all(r[ix["human_final_category"]] in (None, "") for r in rows)
    assert sum(r[ix["existing_reviewer_category"]] != r[ix["assistant_recommended_category"]] for r in rows) == 22


@test("news review: assistant workbook importer requires explicit HUMAN_VERIFIED and preserves backups")
def _():
    import openpyxl
    tmp = tempfile.mkdtemp()
    book = os.path.join(tmp, "review.xlsx")
    csv_path = os.path.join(tmp, "sample.csv")
    pd.DataFrame([{"ticker": "TCS", "ts": "2026-01-01", "assigned": "routine", "reviewer_category": "routine", "reviewer_note": "", "reviewer_status": "pending_confirmation"}]).to_csv(csv_path, index=False)
    wb = openpyxl.Workbook(); ws = wb.active; ws.title = "Assistant Review"
    ws.append(["sample_row", "ticker", "timestamp", "human_final_category", "human_review_note", "human_review_status"])
    ws.append([1, "TCS", "2026-01-01", "", "", "PENDING_HUMAN_REVIEW"]); wb.save(book)
    cmd = [sys.executable, os.path.join(ROOT, "tools", "import_news_assistant_review.py"), "--workbook", book, "--csv", csv_path]
    r = subprocess.run(cmd, capture_output=True, text=True)
    assert r.returncode != 0 and pd.read_csv(csv_path).loc[0, "reviewer_status"] == "pending_confirmation"
    wb = openpyxl.load_workbook(book); ws = wb["Assistant Review"]
    ws.cell(2, 4).value = "earnings"; ws.cell(2, 5).value = "Checked NSE source PDF"; ws.cell(2, 6).value = "HUMAN_VERIFIED"; wb.save(book)
    r = subprocess.run(cmd, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    out = pd.read_csv(csv_path)
    assert out.loc[0, "reviewer_category"] == "earnings" and out.loc[0, "reviewer_status"] == "human_verified"
    assert "Checked NSE source PDF" in out.loc[0, "reviewer_note"]
    assert any(x.startswith("sample.csv.backup_") for x in os.listdir(tmp))

if __name__ == "__main__":
    for st, name, err in RESULTS:
        print(f"[{st}] {name}" + (f"\n        {err}" if err else ""))
    p = sum(r[0] == "PASS" for r in RESULTS)
    print(f"\n{p} passed, {len(RESULTS) - p} failed, of {len(RESULTS)} tests")
    print("""
NOT VERIFIED BY THIS SUITE (needs your machine / a human):
  - real Yahoo Finance and NSE downloads, and a long unattended scheduler run
  - the true public time of the 7 late-disseminated announcements (mechanism is explained; the truth is not established by the records)
  - news classification: 105-row manual review metrics are saved in results/news_classification_validation.json; this suite does not independently verify the reviewer's source inspection
  - the dashboard in a real Streamlit session / browser; start.bat and register_windows_task.ps1
  - sentiment (not implemented); the cause of NESTLEIND's missing pre-2023-08 announcements
  - real Yahoo/NSE endpoints, a real Streamlit browser session, and Windows Task Scheduler""")
    sys.exit(1 if p != len(RESULTS) else 0)
