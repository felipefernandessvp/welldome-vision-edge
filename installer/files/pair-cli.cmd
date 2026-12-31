@echo off
rem Uso: pair-cli.cmd CODIGO   (chamado pelo instalador; devolve 0 = pareado)
setlocal
set "ROOT=%~dp0"
if exist "%ROOT%settings.cmd" call "%ROOT%settings.cmd"
set "USERPROFILE=%ROOT%home"
set "HOME=%ROOT%home"
set "PYTHONUTF8=1"
cd /d "%ROOT%"
"%ROOT%python\python.exe" -m agent.main --pair %1
exit /b %errorlevel%
