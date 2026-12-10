@echo off
setlocal
pushd "%~dp0.." || exit /b 1
if not defined UNIVERSE_PYTHON (
    if exist ".venv\Scripts\python.exe" (
        set "UNIVERSE_PYTHON=.venv\Scripts\python.exe"
    ) else (
        set "UNIVERSE_PYTHON=python"
    )
)
"%UNIVERSE_PYTHON%" -E -X utf8 scripts\start_knowledge_universe.py %*
set "DEMO_EXIT=%ERRORLEVEL%"
popd
exit /b %DEMO_EXIT%
