@echo off
rem Atalho "Conectar ao Welldome": pareia de novo com um codigo novo do painel e reinicia o agente.
setlocal
set "ROOT=%~dp0"
if exist "%ROOT%settings.cmd" call "%ROOT%settings.cmd"
if /i "%INSTALL_MODE%"=="admin" (
  net session >nul 2>&1 || (powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs" & exit /b)
)
chcp 65001 >nul
title Conectar ao Welldome
echo.
echo  Gere o codigo no Welldome: Central da Oficina ^> Camera de entrada ^> Conectar
echo.
set /p CODE= Digite o codigo de 8 letras: 
call "%ROOT%pair-cli.cmd" %CODE%
if errorlevel 1 (
  echo.
  echo  Nao foi possivel conectar. Confira o codigo (vale 15 minutos) e tente de novo.
  pause
  exit /b 1
)
powershell -NoProfile -ExecutionPolicy Bypass -File "%ROOT%stop-agent.ps1" -Root "%ROOT%"
schtasks /Run /TN "Welldome Vision" >nul 2>&1
echo.
echo  Conectado! O Welldome Vision ja esta rodando.
pause
