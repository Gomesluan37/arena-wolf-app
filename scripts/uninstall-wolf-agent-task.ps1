param(
    [string]$TaskName = "ArenaWolfWolfAgent"
)

$ErrorActionPreference = "Stop"

if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
    Stop-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
    Write-Host "Wolf Agent removido: $TaskName"
} else {
    Write-Host "Tarefa nao encontrada: $TaskName"
}
