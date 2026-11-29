"""
Fetches F&O ban-list history by looping over trading days, since
nselib's fno_security_in_ban_period() only returns ONE day at a time
(confirmed from the library's README - there is no bulk historical
endpoint for this).

IMPORTANT DESIGN DECISIONS:
1. Caches progress to a CSV as it goes, and skips dates already fetched -
   so if this crashes or you stop it halfway, re-running picks up where
   you left off instead of starting over.
2. Rate-limited with a delay between calls - NSE will block/throttle you
   if you hammer it. Budget REAL time for this - looping over even 2
   years of trading days (~500 days) at 1-2 seconds each is 10-15+ minutes,
   and NSE can be flaky, so expect some retries.
3. Consider narrowing your date range deliberately (e.g., 2018-2020 to
   cover your validation events, plus the last 1-2 years for "current"
   analysis) rather than the full 2015-2026 span, to keep this practical.

Usage:
    python fetch_fo_ban_list.py --start 01-01-2018 --end 31-12-2020
"""

import os
import time
import argparse
import pandas as pd
from datetime import datetime, timedelta
from nselib import derivatives

RAW_DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "data", "raw")
OUTPUT_PATH = os.path.join(RAW_DATA_DIR, "fo_ban_list_history.csv")
FAILED_PATH = os.path.join(RAW_DATA_DIR, "fo_ban_failed_dates.csv")
LEDGER_PATH = os.path.join(RAW_DATA_DIR, "fo_ban_coverage_ledger.csv")
HOLIDAYS_PATH = os.path.join(RAW_DATA_DIR, "..", "reference", "nse_trading_holidays.csv")


def trading_day_range(start_str: str, end_str: str):
    """
    Generates calendar days between start and end, skipping weekends.
    Excludes holidays listed in the repository's NSE reference calendar.
    """
    start = datetime.strptime(start_str, "%d-%m-%Y")
    end = datetime.strptime(end_str, "%d-%m-%Y")
    holidays = set()
    if os.path.exists(HOLIDAYS_PATH):
        holidays = set(pd.to_datetime(pd.read_csv(HOLIDAYS_PATH)["date"], errors="coerce").dt.strftime("%Y-%m-%d").dropna())
    current = start
    while current <= end:
        if current.weekday() < 5 and current.strftime("%Y-%m-%d") not in holidays:
            yield current.strftime("%d-%m-%Y")
        current += timedelta(days=1)


def load_existing_progress() -> pd.DataFrame:
    """Load already-fetched dates so we can skip them on re-run."""
    if os.path.exists(OUTPUT_PATH):
        return pd.read_csv(OUTPUT_PATH)
    return pd.DataFrame(columns=["trade_date", "symbol"])


def load_coverage_ledger() -> pd.DataFrame:
    if os.path.exists(LEDGER_PATH):
        return pd.read_csv(LEDGER_PATH, dtype=str).fillna("")
    return pd.DataFrame(columns=["trade_date", "status", "attempts", "error"])


def fetch_ban_list_history(start_date: str, end_date: str, delay_seconds: float = 1.5,
                           retries: int = 3):
    os.makedirs(RAW_DATA_DIR, exist_ok=True)
    existing = load_existing_progress()
    ledger = load_coverage_ledger()

    all_dates = list(trading_day_range(start_date, end_date))
    completed_dates = set(ledger.loc[ledger["status"].isin(["success_nonempty", "success_empty"]), "trade_date"])
    remaining_dates = [d for d in all_dates if d not in completed_dates]

    print(f"Total trading days in range: {len(all_dates)}")
    print(f"Already fetched (skipping): {len(completed_dates)}")
    print(f"Remaining to fetch: {len(remaining_dates)}")

    if not remaining_dates:
        print("Nothing new to fetch - all dates already cached.")
        return existing

    new_rows = []
    failed_dates = []
    new_ledger_rows = []

    for i, date_str in enumerate(remaining_dates, 1):
        print(f"[{i}/{len(remaining_dates)}] Fetching ban list for {date_str} ...")
        for attempt in range(1, retries + 1):
            try:
            # CONFIRMED via live test: returns a plain list of ticker
            # symbols (e.g. ['BANDHANBNK', 'INOXWIND', ...]), not a
            # DataFrame - much simpler to handle than originally assumed.
                banned_symbols = derivatives.fno_security_in_ban_period(trade_date=date_str)
                if banned_symbols:  # non-empty list
                    for symbol in banned_symbols:
                        new_rows.append({"trade_date": date_str, "symbol": symbol})
                    new_ledger_rows.append({"trade_date": date_str, "status": "success_nonempty", "attempts": attempt, "error": ""})
                else:
                    new_ledger_rows.append({"trade_date": date_str, "status": "success_empty", "attempts": attempt, "error": ""})
                break
            except (OSError, RuntimeError, ValueError) as e:
                print(f"  Attempt {attempt}/{retries} failed for {date_str}: {e}")
                if attempt < retries:
                    time.sleep(2 * attempt)
                else:
                    failed_dates.append(date_str)
                    new_ledger_rows.append({"trade_date": date_str, "status": "failed", "attempts": attempt, "error": str(e)})

        # Save progress every 20 requests so a crash doesn't lose everything
        if i % 20 == 0:
            combined = pd.concat([existing, pd.DataFrame(new_rows)], ignore_index=True)
            combined.to_csv(OUTPUT_PATH, index=False)
            ledger = pd.concat([ledger, pd.DataFrame(new_ledger_rows)], ignore_index=True).drop_duplicates("trade_date", keep="last")
            ledger.to_csv(LEDGER_PATH, index=False)
            print(f"  [checkpoint saved: {len(combined)} total rows]")

        time.sleep(delay_seconds)

    final = pd.concat([existing, pd.DataFrame(new_rows)], ignore_index=True)
    final.to_csv(OUTPUT_PATH, index=False)
    ledger = pd.concat([ledger, pd.DataFrame(new_ledger_rows)], ignore_index=True).drop_duplicates("trade_date", keep="last")
    ledger.to_csv(LEDGER_PATH, index=False)
    if failed_dates:
        pd.DataFrame({"trade_date": failed_dates}).to_csv(FAILED_PATH, index=False)
    elif os.path.exists(FAILED_PATH):
        os.remove(FAILED_PATH)

    print(f"\nDone. {len(new_rows)} new ban-list entries added.")
    print(f"Failed/unavailable dates: {len(failed_dates)}")
    if failed_dates[:10]:
        print("Sample failed dates (likely trading holidays):", failed_dates[:10])
    print(f"Saved to: {OUTPUT_PATH}")
    print(f"Coverage ledger: {LEDGER_PATH}")
    if failed_dates:
        print(f"Failed dates saved to: {FAILED_PATH} (re-run to retry)")

    return final


def summarize_ban_frequency(ban_history_df: pd.DataFrame) -> pd.Series:
    """
    Once you have history, this is what you actually feed into the
    vulnerability score - count of days each symbol appeared on the ban
    list within your analysis window.
    """
    return ban_history_df.groupby("symbol").size().sort_values(ascending=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--start", default="01-01-2019", help="DD-MM-YYYY")
    parser.add_argument("--end", default="31-12-2020", help="DD-MM-YYYY")
    args = parser.parse_args()

    history = fetch_ban_list_history(args.start, args.end)
    if not history.empty:
        print("\nBan frequency summary:")
        print(summarize_ban_frequency(history).head(20))
