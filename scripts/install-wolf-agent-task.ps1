param(
    [string]$ProjectPath = (Get-Location).Path,
    [string]$TaskName = "ArenaWolfWolfAgent"
)

$ErrorActionPreference = "Stop"

$project = Resolve-Path -LiteralPath $ProjectPath
$python = Join-Path $project "venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $python)) {
    throw "Python do venv nao encontrado em $python"
}

$agentArgs = "-m app.wolf_agent.agent"
$action = New-ScheduledTaskAction -Execute $python -Argument $agentArgs -WorkingDirectory $project
$triggerStartup = New-ScheduledTaskTrigger -AtStartup
$triggerLogon = New-ScheduledTaskTrigger -AtLogOn
$principal = New-ScheduledTaskPrincipal -UserId "SYSTEM" -RunLevel Highest
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)

Register-ScheduledTask `
    -TaskName $TaskName `
    -Action $action `
    -Trigger @($triggerStartup, $triggerLogon) `
    -Principal $principal `
    -Settings $settings `
    -Force | Out-Null

Start-ScheduledTask -TaskName $TaskName
Write-Host "Wolf Agent instalado e iniciado como tarefa agendada: $TaskName"

