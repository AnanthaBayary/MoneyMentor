# Registers a Windows Task Scheduler job that runs the daily job every day at 6:30 PM (machine time; set it to IST),
# even if the dashboard is closed. StartWhenAvailable = runs as soon as possible if the PC was off at 6:30 PM.
# Run once from the project folder in PowerShell:   .\register_windows_task.ps1
# Remove with:  Unregister-ScheduledTask -TaskName NiftyRiskDailyJob -Confirm:$false
$proj = $PSScriptRoot
$pythonCommand = Get-Command python -ErrorAction SilentlyContinue
if (-not $pythonCommand) {
    throw "System Python was not found. Install Python or add it to PATH; no virtual environment is created by this script."
}
$py = $pythonCommand.Source
$action   = New-ScheduledTaskAction -Execute $py -Argument "src\automation\daily_job.py" -WorkingDirectory $proj
$trigger  = New-ScheduledTaskTrigger -Daily -At 6:30PM
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 6)
Register-ScheduledTask -TaskName "NiftyRiskDailyJob" -Action $action -Trigger $trigger -Settings $settings -Force | Out-Null
Write-Host "Registered task NiftyRiskDailyJob (daily 6:30 PM). Test it now with: Start-ScheduledTask -TaskName NiftyRiskDailyJob"
