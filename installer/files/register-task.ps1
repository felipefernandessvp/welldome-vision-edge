param([string]$Mode = 'admin', [Parameter(Mandatory = $true)][string]$Root)
# Registra a tarefa que mantem o Welldome Vision rodando.
#   admin: inicia junto com o Windows (conta SYSTEM, nao precisa de ninguem logado)
#   user : inicia quando este usuario entra no Windows (instalacao sem administrador)
$ErrorActionPreference = 'Stop'
$name = 'Welldome Vision'
$vbs = Join-Path $Root 'run-hidden.vbs'
$action = New-ScheduledTaskAction -Execute 'wscript.exe' -Argument ('//B //Nologo "' + $vbs + '"') -WorkingDirectory $Root
if ($Mode -eq 'admin') {
  $trigger = New-ScheduledTaskTrigger -AtStartup
  $principal = New-ScheduledTaskPrincipal -UserId 'SYSTEM' -LogonType ServiceAccount -RunLevel Highest
} else {
  $who = "$env:USERDOMAIN\$env:USERNAME"
  $trigger = New-ScheduledTaskTrigger -AtLogOn -User $who
  $principal = New-ScheduledTaskPrincipal -UserId $who -LogonType Interactive -RunLevel Limited
}
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable `
  -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1)
Register-ScheduledTask -TaskName $name -Action $action -Trigger $trigger -Principal $principal -Settings $settings -Force | Out-Null
Start-ScheduledTask -TaskName $name
Write-Output "tarefa '$name' registrada ($Mode)"
