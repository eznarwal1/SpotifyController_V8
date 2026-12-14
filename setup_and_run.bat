@echo off
setlocal EnableExtensions
cd /d "%~dp0"

set "COMPANION=%~dp0companion"
set "VENV=%COMPANION%\.venv"
set "PYTHON=%VENV%\Scripts\python.exe"

if not exist "%COMPANION%\main.py" (
    echo ERROR: companion\main.py was not found.
    pause
    exit /b 1
)

if not exist "%PYTHON%" (
    echo Creating the Python virtual environment...

    where py >nul 2>nul
    if not errorlevel 1 (
        py -3.12 -m venv "%VENV%"
        if errorlevel 1 py -3 -m venv "%VENV%"
    ) else (
        where python >nul 2>nul
        if errorlevel 1 (
            echo ERROR: Python 3 was not found.
            echo Install Python 3.12 and run this file again.
            pause
            exit /b 1
        )
        python -m venv "%VENV%"
    )

    if errorlevel 1 goto :failure
    if not exist "%PYTHON%" (
        echo ERROR: Virtual environment creation failed.
        pause
        exit /b 1
    )
)

"%PYTHON%" -I -B -m pip --version >nul 2>nul
if errorlevel 1 (
    echo Repairing pip in the virtual environment...
    rem Move aside both the incomplete package and its install metadata.
    "%PYTHON%" -I -B -c "import sys, sysconfig, uuid; from pathlib import Path; root = Path(sysconfig.get_path('purelib')); backup = Path(sys.prefix) / ('pip-repair-' + uuid.uuid4().hex); backup.mkdir(); [p.rename(backup / p.name) for p in [root / 'pip', *root.glob('pip-*.dist-info')] if p.exists()]"
    if errorlevel 1 goto :failure
    "%PYTHON%" -I -B -m ensurepip --upgrade --default-pip
    if errorlevel 1 goto :failure
)

echo Installing or updating dependencies...
"%PYTHON%" -I -B -m pip install --upgrade pip
if errorlevel 1 goto :failure

"%PYTHON%" -I -B -m pip install -r "%COMPANION%\requirements.txt"
if errorlevel 1 goto :failure

echo.
echo Running Python import checks...
pushd "%COMPANION%"
"%PYTHON%" -B -c "import main, protocol, serial_manager, spotify_controller, metadata_renderer, v8_controller, v8_renderer; print('Import checks passed.')"
if errorlevel 1 (
    popd
    goto :failure
)

echo.
echo Starting Universal Media Controller V8...
echo Press Ctrl+C to stop.
echo.
"%PYTHON%" -B -u main.py
set "EXITCODE=%ERRORLEVEL%"
popd

echo.
echo Controller exited with code %EXITCODE%.
pause
exit /b %EXITCODE%

:failure
echo.
echo SETUP FAILED. Read the error above.
pause
exit /b 1
