<#
  Monta o pacote do Welldome Vision para Windows (sem Docker): Python embutido + dependencias + modelos de placa + agente.
  Resultado: dist\bundle  (o instalador .iss empacota essa pasta)

  Uso:  powershell -ExecutionPolicy Bypass -File installer\build-bundle.ps1 [-Out F:\vision-build\bundle] [-SmokeTest]
#>
param(
  [string]$Out = '',
  [string]$PyVer = '3.11.9',
  [switch]$SmokeTest
)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
if (-not $Out) { $Out = Join-Path $root 'dist\bundle' }
$work = Join-Path (Split-Path $Out -Parent) '_work'
New-Item -ItemType Directory -Force $work | Out-Null
if (Test-Path $Out) { Remove-Item $Out -Recurse -Force }
New-Item -ItemType Directory -Force $Out | Out-Null
$py = Join-Path $Out 'python\python.exe'

Write-Host '1/6  Python embutido' -ForegroundColor Cyan
$zip = Join-Path $work "python-$PyVer-embed-amd64.zip"
if (-not (Test-Path $zip)) { Invoke-WebRequest "https://www.python.org/ftp/python/$PyVer/python-$PyVer-embed-amd64.zip" -OutFile $zip }
Expand-Archive $zip -DestinationPath (Join-Path $Out 'python') -Force
$pth = (Get-ChildItem (Join-Path $Out 'python') -Filter 'python*._pth')[0].FullName
$zipName = [IO.Path]::GetFileNameWithoutExtension($pth).Replace('._pth', '')
# habilita site-packages e a pasta do agente (.. = raiz da instalacao)
Set-Content -Path $pth -Value "$zipName.zip`n.`nLib\site-packages`n..`nimport site" -Encoding ASCII

Write-Host '2/6  pip' -ForegroundColor Cyan
$getpip = Join-Path $work 'get-pip.py'
if (-not (Test-Path $getpip)) { Invoke-WebRequest 'https://bootstrap.pypa.io/get-pip.py' -OutFile $getpip }
& $py $getpip --no-warn-script-location --disable-pip-version-check | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'get-pip falhou' }

Write-Host '3/6  dependencias (onnxruntime, opencv, fast-alpr...)' -ForegroundColor Cyan
& $py -m pip install --no-cache-dir --no-warn-script-location --disable-pip-version-check --only-binary=:all: -r (Join-Path $root 'requirements.txt')
if ($LASTEXITCODE -ne 0) { throw 'pip install falhou' }
# limpeza: pip/setuptools nao sao necessarios para rodar
$sp = Join-Path $Out 'python\Lib\site-packages'
foreach ($p in 'pip', 'setuptools', 'wheel', 'pkg_resources', '_distutils_hack') { Remove-Item (Join-Path $sp $p) -Recurse -Force -ErrorAction SilentlyContinue }
Get-ChildItem $sp -Directory -Filter '*.dist-info' | Where-Object { $_.Name -match '^(pip|setuptools|wheel)-' } | Remove-Item -Recurse -Force
Remove-Item (Join-Path $Out 'python\Scripts') -Recurse -Force -ErrorAction SilentlyContinue
Remove-Item (Join-Path $sp 'distutils-precedence.pth') -Force -ErrorAction SilentlyContinue

Write-Host '4/6  modelos de placa (ficam dentro do pacote)' -ForegroundColor Cyan
$home2 = Join-Path $Out 'home'
New-Item -ItemType Directory -Force $home2 | Out-Null
$envBak = @{ U = $env:USERPROFILE; H = $env:HOME }
$env:USERPROFILE = $home2; $env:HOME = $home2
try {
  & $py -c "from fast_alpr import ALPR; ALPR(detector_model='yolo-v9-t-384-license-plate-end2end', ocr_model='cct-xs-v1-global-model'); print('modelos ok')"
  if ($LASTEXITCODE -ne 0) { throw 'download dos modelos falhou' }
} finally { $env:USERPROFILE = $envBak.U; $env:HOME = $envBak.H }

Write-Host '5/6  agente e scripts' -ForegroundColor Cyan
Copy-Item (Join-Path $root 'agent') (Join-Path $Out 'agent') -Recurse
Get-ChildItem (Join-Path $Out 'agent') -Recurse -Directory -Filter '__pycache__' | Remove-Item -Recurse -Force
Copy-Item (Join-Path $PSScriptRoot 'files\*') $Out -Recurse

if ($SmokeTest) {
  Write-Host '6/6  teste rapido (video sintetico -> placa -> sentido)' -ForegroundColor Cyan
  $env:USERPROFILE = $home2; $env:HOME = $home2
  try {
    & $py (Join-Path $root 'tools\selftest.py')
    if ($LASTEXITCODE -ne 0) { throw 'autoteste falhou' }
  } finally { $env:USERPROFILE = $envBak.U; $env:HOME = $envBak.H }
} else { Write-Host '6/6  (sem teste rapido)' -ForegroundColor DarkGray }

$mb = [math]::Round(((Get-ChildItem $Out -Recurse -File | Measure-Object Length -Sum).Sum) / 1MB)
Write-Host "Pacote pronto: $Out ($mb MB)" -ForegroundColor Green
