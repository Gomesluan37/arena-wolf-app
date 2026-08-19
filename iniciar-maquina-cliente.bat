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

if not "%~1"=="" set "ADMIN_API_URL=%~1"
if not "%~2"=="" set "CLIENT_STATION_NAME=%~2"

"%PYTHON_EXE%" -m app.client_station "%ADMIN_API_URL%" "%CLIENT_STATION_NAME%"

if errorlevel 1 (
    echo.
    echo O app da maquina cliente encerrou com erro.
    pause
)

exit /b %errorlevel%
