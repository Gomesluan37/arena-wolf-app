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

cd /d "%PROJECT_ROOT%"
"%PYTHON_EXE%" -m app.main
exit /b %errorlevel%
