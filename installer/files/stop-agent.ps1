param([string]$Root)
# Encerra a tarefa e os processos (python/cmd/wscript) que rodam a partir da pasta de instalacao do Welldome Vision.
try { Stop-ScheduledTask -TaskName 'Welldome Vision' -ErrorAction SilentlyContinue } catch {}
$Root = ($Root.TrimEnd('\')) + '\'
Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
  Where-Object { ($_.ExecutablePath -and $_.ExecutablePath.StartsWith($Root, 'OrdinalIgnoreCase')) -or ($_.CommandLine -and $_.CommandLine.Contains($Root) -and $_.Name -match '^(cmd|wscript)\.exe$') } |
  ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
exit 0
