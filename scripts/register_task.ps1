# Registers the collector in Task Scheduler, or replaces its earlier registration.
# See README.md before running it.

$ErrorActionPreference = 'Stop'

$taskName = 'OnTime collector'
$projectRoot = Split-Path -Parent $PSScriptRoot
$userName = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name

$pythonPath = & py -3.13 -c 'import sys; print(sys.executable)'
if ($LASTEXITCODE -ne 0) {
    throw 'Python 3.13 was not found. Install it, then run this script again.'
}
# pythonw.exe is Python without a console window.
$pythonwPath = Join-Path (Split-Path -Parent $pythonPath) 'pythonw.exe'
if (-not (Test-Path -LiteralPath $pythonwPath)) {
    throw "pythonw.exe was not found at $pythonwPath"
}

# The working folder only lets Python find the ontime package.
$action = New-ScheduledTaskAction -Execute $pythonwPath `
    -Argument '-m ontime.collector' -WorkingDirectory $projectRoot

# The repeating trigger brings the collector back after any kind of end.
$logonTrigger = New-ScheduledTaskTrigger -AtLogOn -User $userName
$repeatTrigger = New-ScheduledTaskTrigger -Once -At (Get-Date) `
    -RepetitionInterval (New-TimeSpan -Minutes 5)

# A time limit of zero means no limit. The default ends a task after 3 days.
$settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew `
    -ExecutionTimeLimit ([TimeSpan]::Zero) `
    -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries

$principal = New-ScheduledTaskPrincipal -UserId $userName `
    -LogonType Interactive -RunLevel Limited

Register-ScheduledTask -TaskName $taskName -Action $action `
    -Trigger $logonTrigger, $repeatTrigger -Settings $settings `
    -Principal $principal -Force | Out-Null

Write-Output "Registered '$taskName'. Collection starts within 5 minutes."
