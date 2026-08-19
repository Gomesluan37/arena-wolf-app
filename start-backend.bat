@echo off
setlocal

set "PROJECT_ROOT=%~dp0"
set "PYTHON_EXE="
set "CANDIDATE=%PROJECT_ROOT%venv\Scripts\python.exe"

if exist "%CANDIDATE%" (
    "%CANDIDATE%" --version >nul 2>&1
    if not errorlevel 1 set "PYTHON_EXE=%CANDIDATE%"
)

if not defined PYTHON_EXE (
    set "CANDIDATE=%PROJECT_ROOT%.venv\Scripts\python.exe"
    if exist "%CANDIDATE%" (
        "%CANDIDATE%" --version >nul 2>&1
        if not errorlevel 1 set "PYTHON_EXE=%CANDIDATE%"
    )
)

if not defined PYTHON_EXE (
    echo Nenhum ambiente virtual utilizavel encontrado.
    echo Verifique venv\Scripts\python.exe ou .venv\Scripts\python.exe
    exit /b 1
)

if not defined BACKEND_HOST set "BACKEND_HOST=0.0.0.0"
if not defined BACKEND_PORT set "BACKEND_PORT=8000"

cd /d "%PROJECT_ROOT%"
"%PYTHON_EXE%" -m uvicorn app.api.main:app --host %BACKEND_HOST% --port %BACKEND_PORT%
exit /b %errorlevel%
