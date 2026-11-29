"""
Long-running scheduler: runs the daily job after the configured IST time on weekdays, and catches up if the computer
was off (e.g. the job for the last business day was missed). Started automatically by start.py.

    python src/automation/scheduler.py
"""
import os
import subprocess
import sys
import time
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import HEARTBEAT, RETRY_STATE, IST, ROOT, last_run_date, load_cfg, now_ist, read_json, write_json  # noqa: E402


def latest_due_date(now, run_hhmm, weekdays_only=True):
    """Most recent date whose scheduled run time has already passed (weekends skipped)."""
    hh, mm = map(int, run_hhmm.split(":"))
    d = now.date()
    for _ in range(10):
        sched = datetime(d.year, d.month, d.day, hh, mm, tzinfo=IST)
        if sched <= now and (not weekdays_only or d.weekday() < 5):
            return d
        d -= timedelta(days=1)
    return d


def job_is_due(now, last_date_str, run_hhmm, weekdays_only=True):
    due = latest_due_date(now, run_hhmm, weekdays_only)
    return last_date_str is None or last_date_str < due.isoformat()


def retry_state_for_date(state, due_date):
    """Reset retry counters when the scheduled business date changes."""
    if not isinstance(state, dict) or state.get("date") != due_date:
        return {"date": due_date, "attempts": 0}
    try:
        attempts = max(0, int(state.get("attempts", 0)))
    except (TypeError, ValueError):
        attempts = 0
    return {**state, "date": due_date, "attempts": attempts}


def retry_allowed(state, max_attempts=3):
    """Whether another attempt is allowed for this scheduled date."""
    return int((state or {}).get("attempts", 0)) < max(1, int(max_attempts))


def main():
    print("Scheduler started. Daily job runs after the configured IST time on weekdays; catch-up on start.", flush=True)
    while True:
        cfg = load_cfg()
        now = now_ist()
        last = last_run_date()
        due = job_is_due(now, last, cfg["run_time_ist"], cfg["weekdays_only"])
        retry_state = read_json(RETRY_STATE, {}) or {}
        due_date = latest_due_date(now, cfg["run_time_ist"], cfg["weekdays_only"]).isoformat()
        retry_state = retry_state_for_date(retry_state, due_date)
        max_attempts = max(1, int(cfg.get("scheduler_max_attempts", 3)))
        exhausted = due and not retry_allowed(retry_state, max_attempts)
        write_json(HEARTBEAT, {"time": now.isoformat(timespec="seconds"), "last_job_date": last, "job_due": due,
                               "run_time_ist": cfg["run_time_ist"], "retry_attempts": int(retry_state.get("attempts", 0)),
                               "max_attempts": max_attempts, "retry_exhausted": exhausted})
        if due and not exhausted:
            attempt = int(retry_state.get("attempts", 0)) + 1
            print(f"[{now:%Y-%m-%d %H:%M}] running daily job (attempt {attempt}/{max_attempts}; last successful: {last})", flush=True)
            result = subprocess.run([sys.executable, os.path.join(ROOT, "src", "automation", "daily_job.py"), "--force"], cwd=ROOT)
            retry_state["attempts"] = attempt
            retry_state["last_return_code"] = result.returncode
            retry_state["last_attempt_at"] = now.isoformat(timespec="seconds")
            write_json(RETRY_STATE, retry_state)
            if result.returncode != 0:
                print(f"Daily job returned {result.returncode}; retry remains due (up to {max_attempts} attempts).", flush=True)
            time.sleep(300)
        elif exhausted:
            print(f"Daily job retry limit reached for {due_date}; manual recovery is required.", flush=True)
            time.sleep(300)
        time.sleep(60)


if __name__ == "__main__":
    main()
