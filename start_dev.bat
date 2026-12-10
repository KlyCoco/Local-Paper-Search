@echo off
setlocal
pushd "%~dp0" || exit /b 1
title Local Paper Search - Development Servers
if not exist ".venv\Scripts\python.exe" (
    echo Missing the project Python environment: .venv\Scripts\python.exe
    goto failed
)
if not exist "scripts\start_dev.py" (
    echo Missing the development launcher: scripts\start_dev.py
    goto failed
)
".venv\Scripts\python.exe" -E -X utf8 "scripts\start_dev.py"
if errorlevel 1 goto failed
popd
exit /b 0

:failed
echo Check the message above and data\dev-logs if available.
pause
popd
exit /b 1
