
"""
The daily automated job: refresh data -> (re)train when due ->
connectedness -> forecasts and warnings.

    python src/automation/daily_job.py
    python src/automation/daily_job.py --force
    python src/automation/daily_job.py --force-retrain
    python src/automation/daily_job.py --only asof,connectedness
    python src/automation/daily_job.py --dry-run

Design rules
  * Every step runs in its own subprocess with a timeout.
  * Failed price refreshes and critical data-quality problems
    prevent dependent calculations from replacing valid outputs.
  * A narrowly defined, non-critical missing-session warning
    may be allowed while remaining visible in the quality report.
  * Every step is logged.
  * A lock file prevents concurrent jobs.
  * Full experiments run only when due.
"""

import argparse
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from common import (
    LOGS,
    ROOT,
    STATUS,
    load_cfg,
    now_ist,
    read_json,
    write_json,
)

PY = sys.executable
RES = os.path.join(ROOT, "results")
LOCK = os.path.join(LOGS, "daily_job.lock")

HORIZONS = [
    "short_20d",
    "medium_63d",
    "long_126d",
]

DEPENDENT_STEPS = {
    "asof_early",
    "retrain",
    "retrain_news",
    "connectedness",
    "asof",
}


# ---------------------------------------------------------
# DATA QUALITY DEPENDENCY CHECK
# ---------------------------------------------------------

def nonblocking_quality_warning(report=None):
    """
    Allow only a narrowly defined non-critical warning.

    Requirements:
      1. No critical issues.
      2. No stale stocks.
      3. No large price moves.
      4. No suspicious volume anomalies.
      5. Each affected stock misses exactly one session.
      6. The missing session is the latest raw price date.
      7. At most 20% of the stock universe is affected.
      8. All reported warnings must match these missing sessions.

    Warnings remain in data_quality_report.json.
    This function does not modify or fabricate price data.
    """

    if report is None:
        report_path = os.path.join(
            RES,
            "data_quality_report.json"
        )
        report = read_json(report_path, {}) or {}

    if report.get("status") != "warning":
        return False

    if report.get("issues"):
        return False

    if report.get("stale_stocks"):
        return False

    anomalies = report.get("anomalies", {})

    if anomalies.get("large_price_moves"):
        return False

    if anomalies.get("volume_anomalies"):
        return False

    missing = anomalies.get(
        "missing_common_sessions", []
    )

    if not missing:
        return False

    n_stocks = int(report.get("n_stocks", 0))

    if n_stocks <= 0:
        return False

    # Maximum permitted affected stocks: 20% of universe.
    max_affected = max(
        1,
        int(n_stocks * 0.20)
    )

    if len(missing) > max_affected:
        return False

    latest = report.get("latest_raw_price_date")

    if not latest:
        return False

    expected_warnings = []
    seen_tickers = set()

    for item in missing:

        ticker = str(
            item.get("ticker", "")
        ).removesuffix(".NS")

        if not ticker:
            return False

        if ticker in seen_tickers:
            return False

        seen_tickers.add(ticker)

        if item.get("missing_count") != 1:
            return False

        if item.get("sample_dates") != [latest]:
            return False

        expected_warnings.append(
            f"{ticker}: missing 1 recent common market session(s)"
        )

    actual_warnings = report.get("warnings", [])

    if sorted(actual_warnings) != sorted(expected_warnings):
        return False

    return True


def dependencies_ready(steps, quality_report=None):
    """
    Dependent calculations require successful price updates
    and either clean data quality or an explicitly permitted
    non-critical warning.
    """

    by_name = {
        step.get("name"): step.get("status")
        for step in steps
    }

    price_status = by_name.get("prices")
    quality_status = by_name.get("data_quality")

    # Prices may be omitted in targeted recovery runs.
    prices_ok = price_status in (None, "ok")

    quality_ok = (
        quality_status == "ok"
        or (
            quality_status == "warning"
            and nonblocking_quality_warning(quality_report)
        )
    )

    return prices_ok and quality_ok


# ---------------------------------------------------------
# MODEL RETRAINING
# ---------------------------------------------------------

def retrain_due(cfg, force):

    filepath = os.path.join(
        RES,
        "vol_baseline_results_masked.csv"
    )

    if force or not os.path.exists(filepath):
        return True

    return (
        time.time() - os.path.getmtime(filepath)
    ) > cfg["retrain_every_days"] * 86400


def news_ready():

    return os.path.exists(
        os.path.join(
            ROOT,
            "data",
            "processed",
            "news_daily_features.csv"
        )
    )


def news_evaluation_stale():

    news = os.path.join(
        ROOT,
        "data",
        "processed",
        "news_daily_features.csv"
    )

    outputs = [
        os.path.join(
            RES,
            "vol_baseline_results_masked_news.csv"
        )
    ] + [
        os.path.join(
            RES,
            f"event_model_results_{h}_news.csv"
        )
        for h in HORIZONS
    ]

    return not all(
        os.path.exists(path)
        and os.path.getmtime(path) >= os.path.getmtime(news)
        for path in outputs
    )


# ---------------------------------------------------------
# BUILD AUTOMATION PLAN
# ---------------------------------------------------------

def build_plan(cfg, force_retrain):

    ncfg = cfg["news"]

    plan = [
        (
            "prices",
            [["src/data_pipeline/update_prices.py"]]
        ),
        (
            "data_quality",
            [["tools/data_quality_check.py"]]
        ),
    ]

    if cfg["ban_list"]["enabled"]:

        plan.append(
            (
                "ban_list",
                [["src/data_pipeline/update_ban_list.py"]]
            )
        )

    if ncfg["enabled"]:

        # Refresh forecasts before the news download.
        plan.append(
            (
                "asof_early",
                [["src/pipeline/run_asof.py"]]
            )
        )

        plan.append(
            (
                "news_fetch",
                [[
                    "src/news/fetch_nse_announcements.py",
                    "--incremental",
                    "--start",
                    ncfg["start"],
                    "--end",
                    now_ist().date().isoformat(),
                ]]
            )
        )

        plan.append(
            (
                "news_features",
                [["src/news/news_features.py"]]
            )
        )

    due = retrain_due(cfg, force_retrain)

    if due:

        cmds = [
            ["src/prediction/vol_baselines.py"]
        ] + [
            [
                "src/prediction/extreme_event_models.py",
                horizon
            ]
            for horizon in HORIZONS
        ]

        plan.append(("retrain", cmds))

    # Model C evaluation.
    plan.append(
        (
            "retrain_news",
            "conditional:" + ("due" if due else "if_missing")
        )
    )

    plan.append(
        (
            "connectedness",
            [["src/analysis/rolling_connectedness.py"]]
        )
    )

    plan.append(
        (
            "asof",
            [["src/pipeline/run_asof.py"]]
        )
    )

    plan.append(
        (
            "check",
            [["tools/check_pipeline.py"]]
        )
    )

    return plan


# ---------------------------------------------------------
# SUBPROCESS EXECUTION
# ---------------------------------------------------------

def run_cmd(args, timeout_s, logf):

    logf.write(
        f"\n$ {' '.join(args)}\n"
    )
    logf.flush()

    t0 = time.time()

    try:

        result = subprocess.run(
            [PY] + args,
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=timeout_s
        )

        output = (
            result.stdout or ""
        ) + (
            ("\n[stderr]\n" + result.stderr)
            if result.stderr.strip()
            else ""
        )

        logf.write(
            output
            + f"\n[exit {result.returncode} "
              f"after {time.time() - t0:.0f}s]\n"
        )

        logf.flush()

        return result.returncode, output

    except subprocess.TimeoutExpired as exc:

        logf.write(
            f"\n[TIMEOUT after {timeout_s}s]\n"
        )
        logf.flush()

        output = exc.stdout or ""

        if isinstance(output, bytes):
            output = output.decode(errors="ignore")

        return 124, output


# ---------------------------------------------------------
# JOB LOCK
# ---------------------------------------------------------

def acquire_lock():

    os.makedirs(LOGS, exist_ok=True)

    if os.path.exists(LOCK):

        age = time.time() - os.path.getmtime(LOCK)

        if age < 12 * 3600:
            return False

    with open(LOCK, "w") as handle:
        handle.write(str(os.getpid()))

    return True


# ---------------------------------------------------------
# MAIN AUTOMATION
# ---------------------------------------------------------

def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--force",
        action="store_true"
    )

    parser.add_argument(
        "--force-retrain",
        action="store_true"
    )

    parser.add_argument(
        "--only",
        help="comma-separated step names"
    )

    parser.add_argument(
        "--dry-run",
        action="store_true"
    )

    args = parser.parse_args()

    cfg = load_cfg()
    now = now_ist()

    if (
        cfg["weekdays_only"]
        and now.weekday() >= 5
        and not args.force
        and not args.only
    ):
        print(
            "Weekend: nothing to do "
            "(use --force to run anyway)."
        )
        return 0

    plan = build_plan(
        cfg,
        args.force_retrain
    )

    # Targeted recovery runs.
    if args.only:

        keep = {
            name.strip()
            for name in args.only.split(",")
            if name.strip()
        }

        plan = [
            item
            for item in plan
            if item[0] in keep
        ]

        # Ensure data-quality preflight is included.
        if (
            keep & DEPENDENT_STEPS
            or "prices" in keep
        ) and "data_quality" not in keep:

            insert_at = (
                1 if "prices" in keep else 0
            )

            plan.insert(
                insert_at,
                (
                    "data_quality",
                    [["tools/data_quality_check.py"]]
                )
            )

        if "check" not in keep:

            plan.append(
                (
                    "check",
                    [["tools/check_pipeline.py"]]
                )
            )

    if args.dry_run:

        for name, cmds in plan:

            if isinstance(cmds, str):
                print(
                    name,
                    "->",
                    "(" + cmds + "; only if news features exist)"
                )
            else:
                print(name, "->", cmds)

        return 0

    if not acquire_lock():

        print(
            "Another job appears to be running "
            "(logs/daily_job.lock). Exiting."
        )

        return 0

    os.makedirs(LOGS, exist_ok=True)

    run = {
        "date": now.date().isoformat(),
        "started": now.isoformat(timespec="seconds"),
        "steps": [],
        "finished": None,
        "mode": "targeted" if args.only else "daily",
        "status": "running",
    }

    log_path = os.path.join(
        LOGS,
        f"daily_job_{now.date()}.log"
    )

    logf = open(
        log_path,
        "a",
        encoding="utf-8"
    )

    logf.write(
        f"\n===== job started {run['started']} =====\n"
    )

    status = read_json(STATUS, {}) or {}

    status["last_run"] = run

    write_json(STATUS, status)

    try:

        for name, cmds in plan:

            t0 = time.time()

            # -----------------------------------------
            # DEPENDENCY VALIDATION
            # -----------------------------------------

            if name in DEPENDENT_STEPS:

                quality_report = None

                if any(
                    step.get("name") == "data_quality"
                    for step in run["steps"]
                ):

                    quality_report = read_json(
                        os.path.join(
                            RES,
                            "data_quality_report.json"
                        ),
                        {}
                    ) or {}

                if not dependencies_ready(
                    run["steps"],
                    quality_report
                ):

                    run["steps"].append(
                        {
                            "name": name,
                            "status": "blocked",
                            "seconds": 0,
                            "message": (
                                "Skipped to protect last successful outputs: "
                                "price refresh or data-quality preflight "
                                "did not pass."
                            ),
                        }
                    )

                    print(
                        f"[blocked] {name}: "
                        "price/data-quality dependency did not pass",
                        flush=True
                    )

                    continue

                if (
                    quality_report
                    and run["steps"]
                    and any(
                        step.get("name") == "data_quality"
                        and step.get("status") == "warning"
                        for step in run["steps"]
                    )
                ):

                    print(
                        "[warning] Proceeding with explicitly "
                        "permitted data-quality warning. "
                        "Original warning report is preserved.",
                        flush=True
                    )

            # -----------------------------------------
            # CONDITIONAL MODEL C EVALUATION
            # -----------------------------------------

            if (
                isinstance(cmds, str)
                and cmds.startswith("conditional")
            ):

                stale = news_evaluation_stale()

                if not (
                    cfg["news"]["enabled"]
                    and news_ready()
                ):

                    run["steps"].append(
                        {
                            "name": name,
                            "status": "skipped",
                            "seconds": 0,
                            "message": "no news features yet",
                        }
                    )

                    continue

                if (
                    cmds.endswith("if_missing")
                    and not stale
                ):

                    run["steps"].append(
                        {
                            "name": name,
                            "status": "skipped",
                            "seconds": 0,
                            "message": "Model C already evaluated",
                        }
                    )

                    continue

                test_start = str(
                    cfg["news"]["test_start"]
                )

                news_file = (
                    "data/processed/news_daily_features.csv"
                )

                cmds = [
                    [
                        "src/prediction/vol_baselines.py",
                        "--news",
                        news_file,
                        "--test-start",
                        test_start,
                    ]
                ] + [
                    [
                        "src/prediction/extreme_event_models.py",
                        horizon,
                        "--news",
                        news_file,
                        "--test-start",
                        test_start,
                    ]
                    for horizon in HORIZONS
                ]

            # -----------------------------------------
            # NEWS FEATURES VALIDATION
            # -----------------------------------------

            if name == "news_features":

                fetched = next(
                    (
                        step
                        for step in run["steps"]
                        if step["name"] == "news_fetch"
                    ),
                    None
                )

                news_raw_dir = os.path.join(
                    ROOT,
                    "data",
                    "raw",
                    "news"
                )

                has_raw = (
                    os.path.isdir(news_raw_dir)
                    and any(
                        filename.endswith(".json")
                        and not filename.startswith("_")
                        for filename in os.listdir(news_raw_dir)
                    )
                )

                new_records = (
                    "NEW_RECORDS=0"
                    not in (fetched or {}).get("message", "")
                )

                if (
                    not has_raw
                    or (
                        not new_records
                        and news_ready()
                    )
                ):

                    run["steps"].append(
                        {
                            "name": name,
                            "status": "skipped",
                            "seconds": 0,
                            "message": (
                                "no raw news yet"
                                if not has_raw
                                else "no new announcements"
                            ),
                        }
                    )

                    continue

            # -----------------------------------------
            # RUN STEP COMMANDS
            # -----------------------------------------

            timeout_minutes = (
                cfg["step_timeout_minutes"].get(name)
                or cfg["step_timeout_minutes"].get(
                    name.replace("_news", "").replace("_early", ""),
                    60
                )
            )

            code = 0
            output = ""

            for command in cmds:

                code, output = run_cmd(
                    command,
                    timeout_minutes * 60,
                    logf
                )

                if code != 0:
                    break

            if code == 0:
                step_status = "ok"

            elif code == 2 and name == "data_quality":
                step_status = "warning"

            elif code == 124:
                step_status = "timeout"

            else:
                step_status = "failed"

            step = {
                "name": name,
                "status": step_status,
                "seconds": round(time.time() - t0),
                "retry_count": output.count("[Yahoo retry]"),
                "message": output.strip()[-500:],
            }

            run["steps"].append(step)

            print(
                f"[{step_status:7}] {name} "
                f"({step['seconds']}s)",
                flush=True
            )

    except KeyboardInterrupt:

        run["steps"].append(
            {
                "name": "job_controller",
                "status": "failed",
                "seconds": 0,
                "retry_count": 0,
                "message": (
                    "Interrupted by user or operating system."
                ),
            }
        )

        raise

    except Exception as exc:

        message = (
            f"{type(exc).__name__}: {exc}"
        )

        logf.write(
            f"\n[JOB CONTROLLER ERROR] {message}\n"
        )

        logf.flush()

        run["steps"].append(
            {
                "name": "job_controller",
                "status": "failed",
                "seconds": 0,
                "retry_count": 0,
                "message": message,
            }
        )

    finally:

        run["finished"] = (
            now_ist().isoformat(timespec="seconds")
        )

        failed = [
            step["name"]
            for step in run["steps"]
            if step["status"] in ("failed", "timeout")
        ]

        blocked = [
            step["name"]
            for step in run["steps"]
            if step["status"] == "blocked"
        ]

        warnings = [
            step["name"]
            for step in run["steps"]
            if step["status"] == "warning"
        ]

        run["failed_steps"] = failed
        run["blocked_steps"] = blocked
        run["warning_steps"] = warnings

        # Warnings are retained, but a permitted warning
        # does not count as a failed daily run.
        run["status"] = (
            "failed"
            if failed or blocked
            else (
                "warning"
                if warnings
                else "ok"
            )
        )

        status = read_json(STATUS, {}) or {}

        status["last_run"] = run

        if (
            run["status"] == "ok"
            and run["mode"] == "daily"
        ):

            status["last_successful_run"] = {
                "date": run["date"],
                "finished": run["finished"],
                "status": "ok",
            }

        history = status.get("history", [])

        history.append(
            {
                key: run[key]
                for key in (
                    "date",
                    "started",
                    "finished",
                    "status"
                )
            }
            | {
                "failed": [
                    step["name"]
                    for step in run["steps"]
                    if step["status"] in (
                        "failed",
                        "timeout",
                        "blocked"
                    )
                ]
            }
        )

        status["history"] = history[-30:]

        write_json(STATUS, status)

        logf.write(
            f"===== job finished {run['finished']} =====\n"
        )

        logf.close()

        try:
            os.remove(LOCK)

        except OSError:
            pass

    return (
        0
        if run["status"] == "ok"
        else (
            2
            if run["status"] == "warning"
            else 1
        )
    )


if __name__ == "__main__":
    sys.exit(main())
