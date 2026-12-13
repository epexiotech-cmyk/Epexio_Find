@echo off
setlocal
cd /d "%~dp0"

REM Remove Windows Internet Zone blocks (Zone.Identifier) from all extracted files
powershell -NoProfile -ExecutionPolicy Bypass -Command "Get-ChildItem -Path '%~dp0' -Recurse | Unblock-File" >nul 2>&1

echo ==================================================
echo   Epexio Find - 1-Click Portable Installer
echo ==================================================
echo.

REM 1. Detect real python.exe (ignoring WindowsApps Store stub)
set "PYTHON_EXE="
for /f "delims=" %%p in ('py -3 -c "import sys; print(sys.executable)" 2^>nul') do (
    echo "%%p" | findstr /i "WindowsApps" >nul
    if errorlevel 1 if exist "%%p" set "PYTHON_EXE=%%p"
)

if not defined PYTHON_EXE if exist "%LocalAppData%\Programs\Python\Python312\python.exe" set "PYTHON_EXE=%LocalAppData%\Programs\Python\Python312\python.exe"
if not defined PYTHON_EXE if exist "%LocalAppData%\Programs\Python\Python311\python.exe" set "PYTHON_EXE=%LocalAppData%\Programs\Python\Python311\python.exe"
if not defined PYTHON_EXE if exist "%LocalAppData%\Programs\Python\Python313\python.exe" set "PYTHON_EXE=%LocalAppData%\Programs\Python\Python313\python.exe"
if not defined PYTHON_EXE if exist "C:\Python312\python.exe" set "PYTHON_EXE=C:\Python312\python.exe"

if not defined PYTHON_EXE (
    for /f "delims=" %%p in ('where python 2^>nul') do (
        if not defined PYTHON_EXE (
            echo "%%p" | findstr /i "WindowsApps" >nul
            if errorlevel 1 if exist "%%p" set "PYTHON_EXE=%%p"
        )
    )
)

if not defined PYTHON_EXE (
    echo [1/5] Python not found. Installing Python 3.12 via winget...
    winget install -e --id Python.Python.3.12 --silent --accept-package-agreements --accept-source-agreements
    if errorlevel 1 (
        echo ERROR: Failed to install Python 3.12 automatically. Please install Python 3.12 from python.org and re-run.
        pause
        exit /b 1
    )
    if exist "%LocalAppData%\Programs\Python\Python312\python.exe" (
        set "PYTHON_EXE=%LocalAppData%\Programs\Python\Python312\python.exe"
    ) else if exist "C:\Python312\python.exe" (
        set "PYTHON_EXE=C:\Python312\python.exe"
    ) else (
        for /f "delims=" %%p in ('py -3 -c "import sys; print(sys.executable)" 2^>nul') do (
            echo "%%p" | findstr /i "WindowsApps" >nul
            if errorlevel 1 if exist "%%p" set "PYTHON_EXE=%%p"
        )
    )
) else (
    echo [1/5] Found Python: "%PYTHON_EXE%"
)

if not defined PYTHON_EXE (
    echo ERROR: Could not locate a valid python.exe installation.
    pause
    exit /b 1
)

REM Save exact Python path for launch_app.bat
>"%~dp0python_path.txt" echo %PYTHON_EXE%

REM 2. Install dependencies into local libs folder
echo.
echo [2/5] Installing dependencies into "%~dp0libs"...
if not exist "%~dp0libs" mkdir "%~dp0libs"
"%PYTHON_EXE%" -m pip install --upgrade --target="%~dp0libs" -r "%~dp0requirements.txt"
if errorlevel 1 (
    echo ERROR: Failed to install Python dependencies.
    pause
    exit /b 1
)

REM 3. Verify core imports
echo.
echo [3/5] Verifying installed packages...
set "PYTHONPATH=%~dp0libs"
"%PYTHON_EXE%" -c "import streamlit, pandas, playwright; print('Dependencies verified.')"
if errorlevel 1 (
    echo ERROR: Package verification failed.
    pause
    exit /b 1
)

REM 4. Download Playwright Chromium engine
echo.
echo [4/5] Installing Playwright Chromium browser engine...
"%PYTHON_EXE%" -m playwright install chromium
if errorlevel 1 (
    echo ERROR: Failed to install Playwright Chromium.
    pause
    exit /b 1
)

REM 5. Create single Desktop shortcut and launch the app
echo.
echo [5/5] Creating Desktop shortcut and launching Epexio Find...
"%PYTHON_EXE%" "%~dp0setup_desktop_shortcut.py"
if errorlevel 1 (
    echo WARNING: Could not create Desktop shortcut automatically.
)

echo.
echo Installation complete! Launching Epexio Find...
start "" "%~dp0launch_app.vbs"
endlocal
