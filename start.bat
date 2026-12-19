@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -m utility_bot
) else (
    python -m utility_bot
)
exit /b %ERRORLEVEL%
