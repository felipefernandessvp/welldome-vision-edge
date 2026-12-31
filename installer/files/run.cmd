@echo off
rem Welldome Vision - laco de execucao (reinicia o agente se ele cair). Iniciado pela tarefa agendada via run-hidden.vbs.
setlocal
set "ROOT=%~dp0"
if exist "%ROOT%settings.cmd" call "%ROOT%settings.cmd"
set "USERPROFILE=%ROOT%home"
set "HOME=%ROOT%home"
set "PYTHONUTF8=1"
set "OPENCV_FFMPEG_CAPTURE_OPTIONS=rtsp_transport;tcp|stimeout;8000000"
cd /d "%ROOT%"
:loop
"%ROOT%python\python.exe" -m agent.main
rem ping como pausa: "timeout" falha quando nao ha console (tarefa agendada)
ping -n 11 127.0.0.1 >nul
goto loop
