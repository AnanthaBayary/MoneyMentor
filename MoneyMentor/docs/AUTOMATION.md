# Automation: how "just run it" works

## One command
```powershell
python start.py          # or double-click start.bat
```
This starts (1) the **scheduler** and (2) the **dashboard** (http://localhost:8501). Nothing else is needed.

## What happens automatically
On every weekday after 18:30 IST (configurable in `config/automation.json`), and immediately on start if the last job is older than the
last scheduled run (catch-up after the PC was off):

| Step | What it does | If it fails |
|---|---|---|
| prices | `update_prices.py`: downloads only the last ~14 days per stock, retries transient Yahoo errors with bounded timeouts, validates the returned data, merges safely (rescales history after dividend/split adjustments, re-downloads a ticker if overlap is inconsistent), drops a partial same-day bar, and rebuilds `prices_wide.csv` atomically | existing raw price files are kept; a partial/failed update returns non-zero and is recorded in the job status |
| data_quality | `tools/data_quality_check.py`: validates raw files, processed dates, duplicate rows, missing constituents, stale series, recent common-session gaps, large recent price moves and suspicious recent volume | any issue or warning blocks dependent forecasts/retraining/connectedness; details are written to `results/data_quality_report.json` |
| ban_list | `update_ban_list.py`: extends the F&O ban-list history up to today | skipped, old file kept |
| news_fetch | `fetch_nse_announcements.py --incremental`: new NSE announcements per stock since the last successful fetch (first run backfills from 2019) | skipped; progress saved; stops early if NSE blocks |
| news_features | rebuilds leakage-safe daily news features when new announcements arrived | skipped |
| retrain / retrain_news | full walk-forward experiments (volatility, events) when due (every 30 days or if results are missing); Model C is evaluated when news features exist and whenever the news feature file is newer than any saved Model C result | old results kept |
| connectedness | rolling Diebold-Yilmaz refresh | old results kept |
| asof | current forecasts, intervals, early-warning flags, explanations | dashboard keeps the previous forecasts |

Each step runs in its own process with a timeout. Independent F&O/news fetch and diagnostic steps may continue after a failure, but a failed/partial price refresh or non-clean data-quality preflight blocks all dependent forecast, model-retraining and connectedness steps. The final pipeline check still runs. The previous successful forecasts are not replaced by a blocked run. Logs: `logs/daily_job_<date>.log`, scheduler: `logs/scheduler.log`.
Status (shown in the dashboard sidebar): `results/pipeline_status.json`, `results/scheduler_heartbeat.json`, and `results/data_quality_report.json`. Only a full daily job with status `ok` updates `last_successful_run`; targeted recovery runs do not mark the scheduled date complete. Failed, blocked or warning runs remain due for up to three scheduler attempts, five minutes apart; after that, manual recovery is required. Step status records duration, retry count, and the last error/output excerpt.

## Model C is switched on automatically only when the evidence supports it
Once news data exist, `retrain_news` evaluates Model C against Model B on the same news-covered rows. `run_asof.py` uses Model C for a task and
horizon **only if the 95% bootstrap CI of the improvement excludes zero** (volatility: QLIKE; events: Brier). Otherwise it keeps Model A/B. Stocks without news
coverage always use A/B. The `model_vol_*` / `model_event_*` columns in `results/current_forecasts.csv` record which model produced each number.

## Alternative: Windows Task Scheduler (runs even if the dashboard is closed)
```powershell
.\register_windows_task.ps1                      # daily 6:30 PM, runs missed jobs when the PC is next on
Start-ScheduledTask -TaskName NiftyRiskDailyJob  # test it once
```
Set the Windows time zone to India Standard Time, or edit the trigger time.

## Requirements for it to keep working
The computer must be switched on and online at some point after the scheduled time. Yahoo Finance and NSE endpoints are unofficial and can change or
rate-limit; the job then keeps old data and says so. Check `logs/` if the dashboard shows a failed-step warning. Retry only relevant stages with
`python src\automation\daily_job.py --only prices,data_quality,check`; targeted dependent runs such as `--only asof` automatically run a data-quality preflight and the final pipeline check. These commands preserve existing results while
the failed input is repaired.

Provider calls use bounded timeouts, retry transient Yahoo/NSE failures, and preserve previous files. Failed NSE
announcement chunks are listed in `data/raw/news/_failed_chunks.csv`; failed F&O dates are listed in
`data/raw/fo_ban_failed_dates.csv`. Re-run the corresponding updater to retry them.

For research release checks, run `python tools\research_readiness_check.py`. This is separate from daily operations because human confirmation of news labels and verified future vulnerability outcomes require curated inputs, not automatic downloads. Historical constituent membership reconstruction is not required for this fixed-universe study.

Run `python tools\model_validation_report.py` after refreshing experiments. Evaluation freshness is horizon-aware: the latest eligible evaluation target date is compared with the price date minus the relevant 20/63/126-trading-day outcome window, rather than incorrectly comparing every horizon directly with today's price date.

## Tested vs untested
Tested here: price merge and malformed-download preservation with fake downloaders, scheduler due/catch-up and successful-date logic, dependency gating, the Model C gate, dashboard stub/display checks, research-input scoring logic, and data-quality checks. NOT verified without the user's Windows machine/internet: live Yahoo/NSE downloads, a real Streamlit browser session, Windows Task Scheduler registration, and a long unattended run.
