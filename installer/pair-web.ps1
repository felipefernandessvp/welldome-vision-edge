param(
  [Parameter(Mandatory = $true)][string]$Code,
  [Parameter(Mandatory = $true)][string]$DataDir,
  [string]$Api = 'https://api.welldome.pro',
  [string]$Version = '1.1.0'
)
# Usado pelo instalador: troca o codigo do painel por um token e guarda em DataDir\agent.json.
# Resultado (ok ou mensagem de erro, em ASCII) em DataDir\pair_result.txt. Codigo de saida: 0 = pareado.
$ErrorActionPreference = 'Stop'
New-Item -ItemType Directory -Force $DataDir | Out-Null
$res = Join-Path $DataDir 'pair_result.txt'
$utf8 = New-Object Text.UTF8Encoding($false)
try {
  [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
  $so = (Get-CimInstance Win32_OperatingSystem).Caption
  $body = @{ code = $Code; version = $Version; host = @{ os = $so; cpus = [Environment]::ProcessorCount } } | ConvertTo-Json -Depth 4
  $r = Invoke-RestMethod -Method Post -Uri "$Api/api/vision-edge/pair" -ContentType 'application/json' -Body $body -TimeoutSec 25
  [IO.File]::WriteAllText((Join-Path $DataDir 'agent.json'), (@{ token = $r.token } | ConvertTo-Json -Compress), $utf8)
  [IO.File]::WriteAllText($res, 'ok', $utf8)
  exit 0
} catch {
  $msg = 'Nao foi possivel conectar ao Welldome. Verifique a internet deste computador.'
  try { if ($_.ErrorDetails.Message) { $m = ($_.ErrorDetails.Message | ConvertFrom-Json).message; if ($m) { $msg = $m } } } catch {}
  [IO.File]::WriteAllText($res, $msg, $utf8)
  exit 1
}
