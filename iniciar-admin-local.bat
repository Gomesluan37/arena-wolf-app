@echo off
setlocal

set "PROJECT_ROOT=%~dp0"
set "PYTHON_EXE="

if exist "%PROJECT_ROOT%venv\Scripts\python.exe" (
    set "PYTHON_EXE=%PROJECT_ROOT%venv\Scripts\python.exe"
)

if not defined PYTHON_EXE if exist "%PROJECT_ROOT%.venv\Scripts\python.exe" (
    set "PYTHON_EXE=%PROJECT_ROOT%.venv\Scripts\python.exe"
)

if not defined PYTHON_EXE (
    echo Nenhum Python do ambiente virtual foi encontrado.
    echo Verifique venv\Scripts\python.exe ou .venv\Scripts\python.exe.
    pause
    exit /b 1
)

cd /d "%PROJECT_ROOT%"

start "Arena Wolf Backend" /min "%PYTHON_EXE%" -m uvicorn app.api.main:app --host 0.0.0.0 --port 8000
timeout /t 2 /nobreak >nul
"%PYTHON_EXE%" -m app.main

exit /b %errorlevel%
