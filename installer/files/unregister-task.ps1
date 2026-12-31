param([string]$Root)
# Usado na desinstalacao: para o agente e remove a tarefa agendada.
& (Join-Path $Root 'stop-agent.ps1') -Root $Root
try { Unregister-ScheduledTask -TaskName 'Welldome Vision' -Confirm:$false -ErrorAction SilentlyContinue } catch {}
exit 0
