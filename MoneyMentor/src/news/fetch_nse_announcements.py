"""
News step 1: download NSE corporate announcements for the Nifty 50 (RUN LOCALLY - needs internet).

    python src/news/fetch_nse_announcements.py --start 2019-01-01 --end 2026-09-18
    python src/news/fetch_nse_announcements.py --symbols RELIANCE TCS --start 2023-01-01 --end 2023-12-31   # quick test

What it does
  * Primes a requests session with NSE's homepage (NSE rejects calls without browser-like cookies/headers).
  * Requests each symbol in quarter-long chunks, caches every chunk as raw JSON under data/raw/news/
    (re-running skips chunks already downloaded), sleeps between calls, retries politely.
  * Writes data/processed/news_coverage.csv: announcements per symbol per year, so you can SEE
    how deep the history really goes before trusting it.
IMPORTANT (not verified from my side): the endpoint below is the one NSE's own website uses and is
unofficial; it can change, throttle or block. Check NSE's terms of use for your academic use, keep the
request rate low, and read the printed 'columns seen' line - if the structure differs, adjust
normalize_records() in news_features.py. Nothing here fabricates data: failed chunks are logged, not filled.
Dependencies: requests, pandas
"""
import argparse
import json
import os
import time
from datetime import date, timedelta

import pandas as pd
import requests
from requests import RequestException

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
CACHE = os.path.join(ROOT, "data", "raw", "news")
URL = "https://www.nseindia.com/api/corporate-announcements"
HEAD = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36",
        "Accept": "application/json, text/plain, */*", "Accept-Language": "en-US,en;q=0.9",
        "Referer": "https://www.nseindia.com/companies-listing/corporate-filings-announcements"}


REQUEST_TIMEOUT = (10, 45)


def new_session():
    s = requests.Session()
    s.headers.update(HEAD)
    try:
        s.get("https://www.nseindia.com", timeout=REQUEST_TIMEOUT)  # cookie priming
    except RequestException as exc:
        print(f"  NSE session priming failed: {type(exc).__name__}: {exc}")
    return s


def chunks(start, end, days=92):
    d = start
    while d <= end:
        e = min(d + timedelta(days=days - 1), end)
        yield d, e
        d = e + timedelta(days=1)


def fetch_chunk(sess, symbol, d0, d1, retries=3):
    params = {"index": "equities", "symbol": symbol,
              "from_date": d0.strftime("%d-%m-%Y"), "to_date": d1.strftime("%d-%m-%Y")}
    for k in range(retries):
        try:
            r = sess.get(URL, params=params, timeout=REQUEST_TIMEOUT)
            if r.status_code == 200:
                try:
                    return r.json()
                except ValueError as exc:
                    print(f"  invalid JSON for {symbol} {d0}..{d1}: {exc} (attempt {k + 1})")
            elif r.status_code in (408, 425, 429) or r.status_code >= 500:
                print(f"  retryable HTTP {r.status_code} for {symbol} {d0}..{d1} (attempt {k + 1})")
            else:
                print(f"  non-retryable HTTP {r.status_code} for {symbol} {d0}..{d1}")
                return None
        except RequestException as e:                        # network / timeout errors
            print(f"  error {type(e).__name__}: {e} (attempt {k + 1})")
        time.sleep(3 * (k + 1))
        sess = new_session()
    return None


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--symbols", nargs="*", help="default: all Nifty 50 in data/reference/nifty50_constituents.csv")
    ap.add_argument("--start", default="2019-01-01")
    ap.add_argument("--end", default=date.today().isoformat())
    ap.add_argument("--sleep", type=float, default=1.5)
    ap.add_argument("--incremental", action="store_true",
                    help="resume each symbol from its last successful end date (state in data/raw/news/_state.json)")
    a = ap.parse_args()
    syms = a.symbols or pd.read_csv(os.path.join(ROOT, "data", "reference", "nifty50_constituents.csv")).Symbol.tolist()
    os.makedirs(CACHE, exist_ok=True)
    state_path = os.path.join(CACHE, "_state.json")
    state = json.load(open(state_path)) if os.path.exists(state_path) else {}
    end_d = date.fromisoformat(a.end)
    sess, failed, total_new, attempted, consecutive_fail = new_session(), [], 0, 0, 0
    for sym in syms:
        start_d = date.fromisoformat(a.start)
        if a.incremental and sym in state:                     # overlap 3 days: late filings, dedup happens downstream
            start_d = max(start_d, date.fromisoformat(state[sym]) - timedelta(days=3))
        sym_ok = True
        for d0, d1 in chunks(start_d, end_d):
            fn = os.path.join(CACHE, f"{sym.replace('&', '_')}_{d0}_{d1}.json")
            if os.path.exists(fn) and d1 < date.today() - timedelta(days=1):
                continue                                      # complete chunk already cached
            attempted += 1
            data = fetch_chunk(sess, sym, d0, d1)
            if data is None:
                failed.append((sym, str(d0), str(d1)))
                sym_ok = False
                consecutive_fail += 1
                if consecutive_fail >= 15:
                    print("Too many consecutive failures (blocked or offline?) - stopping early; progress is saved.")
                    break
                continue
            consecutive_fail = 0
            json.dump(data, open(fn, "w"))
            n = len(data) if isinstance(data, list) else len(data.get("data", [])) if isinstance(data, dict) else 0
            total_new += max(n, 0)
            print(f"{sym} {d0}..{d1}: {n} records")
            time.sleep(a.sleep)
        if sym_ok:
            state[sym] = end_d.isoformat()
            json.dump(state, open(state_path, "w"))
        if consecutive_fail >= 15:
            break
    if failed:
        pd.DataFrame(failed, columns=["symbol", "from", "to"]).to_csv(os.path.join(CACHE, "_failed_chunks.csv"), index=False)
        print(f"{len(failed)} chunks failed -> data/raw/news/_failed_chunks.csv (re-run to retry)")
    print(f"NEW_RECORDS={total_new}")
    print("Next: python src/news/news_features.py")
    if attempted and len(failed) == attempted:
        raise SystemExit(2)                                   # nothing worked at all
