"""
The daily automated job: refresh data -> (re)train when due -> connectedness -> forecasts and warnings.

    python src/automation/daily_job.py                 # normal run (skips weekends unless --force)
    python src/automation/daily_job.py --force         # run even on a weekend
    python src/automation/daily_job.py --force-retrain # also re-run the full experiments now
    python src/automation/daily_job.py --only asof,connectedness
    python src/automation/daily_job.py --dry-run       # print the plan only

Design rules
  * Every step runs in its own subprocess with a timeout. Independent diagnostics/news steps may continue,
    but failed price refresh or blocking data-quality results prevent dependent forecasts/model retraining/
    connectedness from replacing the last successful outputs.
  * Output of every step goes to logs/daily_job_<date>.log; a summary goes to results/pipeline_status.json
    (shown in the dashboard sidebar).
  * A lock file prevents two jobs from running at once.
  * Full experiments (about 15-20 min) run only when due (default every 30 days, or when results are missing).
"""
import argparse
import os
import subprocess
import sys
import time
from datetime import timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import LOGS, ROOT, STATUS, load_cfg, now_ist, read_json, write_json  # noqa: E402

PY = sys.executable
RES = os.path.join(ROOT, "results")
LOCK = os.path.join(LOGS, "daily_job.lock")
HORIZONS = ["short_20d", "medium_63d", "long_126d"]
DEPENDENT_STEPS = {"asof_early", "retrain", "retrain_news", "connectedness", "asof"}


def dependencies_ready(steps):
    """Dependent outputs may be refreshed only after prices and data quality both pass."""
    by_name = {s.get("name"): s.get("status") for s in steps}
    price_status = by_name.get("prices")
    quality_status = by_name.get("data_quality")
    # In --only recovery runs prices may be intentionally omitted; data_quality is then the preflight.
    prices_ok = price_status in (None, "ok")
    quality_ok = quality_status == "ok"
    return prices_ok and quality_ok


def retrain_due(cfg, force):
    f = os.path.join(RES, "vol_baseline_results_masked.csv")
    if force or not os.path.exists(f):
        return True
    return (time.time() - os.path.getmtime(f)) > cfg["retrain_every_days"] * 86400


def news_ready():
    return os.path.exists(os.path.join(ROOT, "data", "processed", "news_daily_features.csv"))


def news_evaluation_stale():
    news = os.path.join(ROOT, "data", "processed", "news_daily_features.csv")
    outputs = [os.path.join(RES, "vol_baseline_results_masked_news.csv")] + [
        os.path.join(RES, f"event_model_results_{h}_news.csv") for h in HORIZONS
    ]
    return not all(os.path.exists(p) and os.path.getmtime(p) >= os.path.getmtime(news) for p in outputs)


def build_plan(cfg, force_retrain):
    ncfg = cfg["news"]
    plan = [("prices", [["src/data_pipeline/update_prices.py"]]),
            ("data_quality", [["tools/data_quality_check.py"]])]
    if cfg["ban_list"]["enabled"]:
        plan.append(("ban_list", [["src/data_pipeline/update_ban_list.py"]]))
    if ncfg["enabled"]:
        # refresh forecasts from the new prices BEFORE the (possibly hours-long) first news download
        plan.append(("asof_early", [["src/pipeline/run_asof.py"]]))
        plan.append(("news_fetch", [["src/news/fetch_nse_announcements.py", "--incremental", "--start", ncfg["start"],
                                     "--end", now_ist().date().isoformat()]]))
        plan.append(("news_features", [["src/news/news_features.py"]]))
    due = retrain_due(cfg, force_retrain)
    if due:
        cmds = [["src/prediction/vol_baselines.py"]] + [["src/prediction/extreme_event_models.py", h] for h in HORIZONS]
        plan.append(("retrain", cmds))
    # Model C evaluation: runs when retraining is due, or as soon as news features exist but were never evaluated
    plan.append(("retrain_news", "conditional:" + ("due" if due else "if_missing")))
    plan.append(("connectedness", [["src/analysis/rolling_connectedness.py"]]))
    plan.append(("asof", [["src/pipeline/run_asof.py"]]))
    plan.append(("check", [["tools/check_pipeline.py"]]))
    return plan


def run_cmd(args, timeout_s, logf):
    logf.write(f"\n$ {' '.join(args)}\n")
    logf.flush()
    t0 = time.time()
    try:
        r = subprocess.run([PY] + args, cwd=ROOT, capture_output=True, text=True, timeout=timeout_s)
        out = (r.stdout or "") + (("\n[stderr]\n" + r.stderr) if r.stderr.strip() else "")
        logf.write(out + f"\n[exit {r.returncode} after {time.time() - t0:.0f}s]\n")
        logf.flush()
        return r.returncode, out
    except subprocess.TimeoutExpired as e:
        logf.write(f"\n[TIMEOUT after {timeout_s}s]\n")
        logf.flush()
        return 124, (e.stdout or b"").decode(errors="ignore") if isinstance(e.stdout, bytes) else (e.stdout or "")


def acquire_lock():
    os.makedirs(LOGS, exist_ok=True)
    if os.path.exists(LOCK):
        age = time.time() - os.path.getmtime(LOCK)
        if age < 12 * 3600:
            return False
    open(LOCK, "w").write(str(os.getpid()))
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--force-retrain", action="store_true")
    ap.add_argument("--only", help="comma-separated step names")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    cfg = load_cfg()
    now = now_ist()
    if cfg["weekdays_only"] and now.weekday() >= 5 and not a.force and not a.only:
        print("Weekend: nothing to do (use --force to run anyway).")
        return 0
    plan = build_plan(cfg, a.force_retrain)
    if a.only:
        keep = {x.strip() for x in a.only.split(",") if x.strip()}
        plan = [p for p in plan if p[0] in keep]
        # A targeted forecast/connectedness recovery still gets a fresh data-quality preflight.
        if (keep & DEPENDENT_STEPS or "prices" in keep) and "data_quality" not in keep:
            insert_at = 1 if "prices" in keep else 0
            plan.insert(insert_at, ("data_quality", [["tools/data_quality_check.py"]]))
        if "check" not in keep:
            plan.append(("check", [["tools/check_pipeline.py"]]))
    if a.dry_run:
        for name, cmds in plan:
            print(name, "->", cmds if not isinstance(cmds, str) else "(" + cmds + "; only if news features exist)")
        return 0
    if not acquire_lock():
        print("Another job appears to be running (logs/daily_job.lock). Exiting.")
        return 0
    os.makedirs(LOGS, exist_ok=True)
    run = {"date": now.date().isoformat(), "started": now.isoformat(timespec="seconds"), "steps": [], "finished": None,
           "mode": "targeted" if a.only else "daily", "status": "running"}
    logf = open(os.path.join(LOGS, f"daily_job_{now.date()}.log"), "a", encoding="utf-8")
    logf.write(f"\n===== job started {run['started']} =====\n")
    status = read_json(STATUS, {}) or {}
    status["last_run"] = run                      # 'finished' stays None until the job ends (a crash => catch-up next start)
    write_json(STATUS, status)
    try:
        for name, cmds in plan:
            t0 = time.time()
            if name in DEPENDENT_STEPS and not dependencies_ready(run["steps"]):
                run["steps"].append({"name": name, "status": "blocked", "seconds": 0,
                                     "message": "Skipped to protect last successful outputs: price refresh or data-quality preflight did not pass."})
                print(f"[blocked] {name}: price/data-quality dependency did not pass", flush=True)
                continue
            if isinstance(cmds, str) and cmds.startswith("conditional"):
                never_evaluated = news_evaluation_stale()
                if not (cfg["news"]["enabled"] and news_ready()):
                    run["steps"].append({"name": name, "status": "skipped", "seconds": 0, "message": "no news features yet"})
                    continue
                if cmds.endswith("if_missing") and not never_evaluated:
                    run["steps"].append({"name": name, "status": "skipped", "seconds": 0, "message": "Model C already evaluated"})
                    continue
                ts = str(cfg["news"]["test_start"])
                nf = "data/processed/news_daily_features.csv"
                cmds = [["src/prediction/vol_baselines.py", "--news", nf, "--test-start", ts]] + \
                       [["src/prediction/extreme_event_models.py", h, "--news", nf, "--test-start", ts] for h in HORIZONS]
            if name == "news_features":
                fetched = next((s for s in run["steps"] if s["name"] == "news_fetch"), None)
                has_raw = os.path.isdir(os.path.join(ROOT, "data", "raw", "news")) and any(
                    f.endswith(".json") and not f.startswith("_") for f in os.listdir(os.path.join(ROOT, "data", "raw", "news")))
                new_recs = "NEW_RECORDS=0" not in (fetched or {}).get("message", "")
                if not has_raw or (not new_recs and news_ready()):
                    run["steps"].append({"name": name, "status": "skipped", "seconds": 0,
                                         "message": "no raw news yet" if not has_raw else "no new announcements"})
                    continue
            tmin = cfg["step_timeout_minutes"].get(name) or cfg["step_timeout_minutes"].get(
                name.replace("_news", "").replace("_early", ""), 60)
            code, out = 0, ""
            for c in cmds:
                code, out = run_cmd(c, tmin * 60, logf)
                if code != 0:
                    break
            step_status = "ok" if code == 0 else ("warning" if code == 2 and name == "data_quality"
                                                    else ("timeout" if code == 124 else "failed"))
            step = {"name": name, "status": step_status,
                    "seconds": round(time.time() - t0),
                    "retry_count": out.count("[Yahoo retry]"),
                    "message": out.strip()[-500:]}
            run["steps"].append(step)
            print(f"[{step['status']:7}] {name} ({step['seconds']}s)", flush=True)
    except KeyboardInterrupt:
        run["steps"].append({"name": "job_controller", "status": "failed", "seconds": 0,
                             "retry_count": 0, "message": "Interrupted by user or operating system."})
        raise
    except Exception as exc:
        message = f"{type(exc).__name__}: {exc}"
        logf.write(f"\n[JOB CONTROLLER ERROR] {message}\n")
        logf.flush()
        run["steps"].append({"name": "job_controller", "status": "failed", "seconds": 0,
                             "retry_count": 0, "message": message})
    finally:
        run["finished"] = now_ist().isoformat(timespec="seconds")
        failed = [s["name"] for s in run["steps"] if s["status"] in ("failed", "timeout")]
        blocked = [s["name"] for s in run["steps"] if s["status"] == "blocked"]
        warnings = [s["name"] for s in run["steps"] if s["status"] == "warning"]
        run["failed_steps"] = failed
        run["blocked_steps"] = blocked
        run["warning_steps"] = warnings
        # A blocked dependent step or warning is not a successful daily run.
        run["status"] = "failed" if failed or blocked else ("warning" if warnings else "ok")
        status = read_json(STATUS, {}) or {}
        status["last_run"] = run
        if run["status"] == "ok" and run["mode"] == "daily":
            status["last_successful_run"] = {"date": run["date"], "finished": run["finished"], "status": "ok"}
        hist = status.get("history", [])
        hist.append({k: run[k] for k in ("date", "started", "finished", "status")} |
                    {"failed": [s["name"] for s in run["steps"] if s["status"] in ("failed", "timeout", "blocked")]})
        status["history"] = hist[-30:]
        write_json(STATUS, status)
        logf.write(f"===== job finished {run['finished']} =====\n")
        logf.close()
        try:
            os.remove(LOCK)
        except OSError:
            pass
    return 0 if run["status"] == "ok" else (2 if run["status"] == "warning" else 1)


if __name__ == "__main__":
    sys.exit(main())
