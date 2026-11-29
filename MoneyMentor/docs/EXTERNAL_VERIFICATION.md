# External verification checklist

These checks require the user's machine, network access, and (for the dashboard)
a browser. They are intentionally not simulated by the project.

## Data providers

From the project root, using the existing Python installation:

```powershell
python src\data_pipeline\update_prices.py
python src\data_pipeline\update_ban_list.py
python src\news\fetch_nse_announcements.py --incremental --start 2019-01-01
python tools\data_quality_check.py
python tools\check_pipeline.py
```

Confirm that the reports contain no blocking issues and inspect
`results/price_update_report.csv` for tickers that were retained because a
download failed. Do not delete the previous raw files to test failure recovery.

## Dashboard

Start only the dashboard if the scheduler is not desired:

```powershell
python start.py --no-scheduler
```

Open `http://localhost:8501`, use **Reload data**, select a stock, and check:

- the price and forecast dates are visible;
- failed jobs and data-quality warnings are visible;
- the Overview and Data & methods tabs render;
- charts and tables load without a traceback.

Stop with `Ctrl+C`.

Before opening a browser, run the bounded local smoke check:

```powershell
python tests\dashboard_smoke_check.py
```

`ok` verifies the generated files exist and the dashboard script executes
against the test stub. It does not replace the real browser check below.

## Windows Task Scheduler

Run PowerShell as the intended user:

```powershell
.\register_windows_task.ps1
Start-ScheduledTask -TaskName NiftyRiskDailyJob
Get-ScheduledTaskInfo -TaskName NiftyRiskDailyJob
.\verify_windows_task.ps1
```

Confirm a new entry in `results/pipeline_status.json` and the matching daily log.
Remove the task manually only if it was created for a temporary test.

The registration script uses the existing system `python` found on PATH. It
does not create or activate a virtual environment.
