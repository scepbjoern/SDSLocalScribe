@echo off
setlocal DisableDelayedExpansion
if not defined SDSLOCALSCRIBE_VENV set "SDSLOCALSCRIBE_VENV=%~dp0.venv"
set "python=%SDSLOCALSCRIBE_VENV%\Scripts\python.exe"
if not exist "%python%" (
    echo Cannot find the SDSLocalScribe Python environment.
    echo Expected "%python%"
    echo Use a prepared .venv next to this launcher or set SDSLOCALSCRIBE_VENV.
    pause
    exit /b 1
)

"%python%" -B "%~dp0CohereTranscribeGUI.py"
if errorlevel 1 (
    echo SDSLocalScribe exited with an error.
    pause
    exit /b 1
)
exit /b 0
