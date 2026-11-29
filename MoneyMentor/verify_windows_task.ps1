# Read-only verification for the project's scheduled daily job.
# Run from the project folder:
#   .\verify_windows_task.ps1
$taskName = "NiftyRiskDailyJob"
$task = Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
if (-not $task) {
    Write-Output "status=missing"
    Write-Output "Register with .\register_windows_task.ps1"
    exit 2
}
$info = Get-ScheduledTaskInfo -TaskName $taskName
$action = $task.Actions | Select-Object -First 1
$project = $PSScriptRoot
$statusPath = Join-Path $project "results\pipeline_status.json"
Write-Output "status=registered"
Write-Output ("state={0}" -f $task.State)
Write-Output ("last_run={0}" -f $info.LastRunTime.ToString("s"))
Write-Output ("last_result={0}" -f $info.LastTaskResult)
Write-Output ("next_run={0}" -f $info.NextRunTime.ToString("s"))
Write-Output ("command={0}" -f $action.Execute)
Write-Output ("arguments={0}" -f $action.Arguments)
if (Test-Path $statusPath) {
    $status = Get-Content $statusPath -Raw | ConvertFrom-Json
    if ($status.last_run) {
        Write-Output ("pipeline_status={0}" -f $status.last_run.status)
        Write-Output ("pipeline_finished={0}" -f $status.last_run.finished)
    } else {
        Write-Output "pipeline_status=none"
    }
} else {
    Write-Output "pipeline_status_file=missing"
}
