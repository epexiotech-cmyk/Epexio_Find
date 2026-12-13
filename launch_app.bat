@echo off
cd /d "%~dp0"
set "PYTHONPATH=%~dp0libs;%~dp0.venv\Lib\site-packages"

REM Resolve exact python.exe path from python_path.txt, with fallback auto-detection (ignoring WindowsApps)
set "PYTHON_EXE="
if exist "%~dp0python_path.txt" (
    set /p PYTHON_EXE=<"%~dp0python_path.txt"
)
if defined PYTHON_EXE if not exist "%PYTHON_EXE%" set "PYTHON_EXE="

if not defined PYTHON_EXE (
    for /f "delims=" %%p in ('py -3 -c "import sys; print(sys.executable)" 2^>nul') do (
        echo "%%p" | findstr /i "WindowsApps" >nul
        if errorlevel 1 if exist "%%p" set "PYTHON_EXE=%%p"
    )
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
    >"%~dp0startup.log" echo ERROR: Could not locate a valid python.exe. Please run Install_Epexio_Find.bat first.
    start "" notepad.exe "%~dp0startup.log"
    exit /b 1
)

REM Start Streamlit server on port 8501 in headless mode if not already running
netstat -aon | findstr :8501 | findstr LISTENING >nul 2>&1
if errorlevel 1 (
    start /min "" "%PYTHON_EXE%" -m streamlit run "%~dp0app.py" --server.headless true --server.port 8501 > "%~dp0startup.log" 2>&1
)

REM Poll until Streamlit health endpoint is ready (up to 25 seconds)
set /a tries=0
:wait_loop
curl.exe -sf http://localhost:8501/_stcore/health >nul 2>&1
if not errorlevel 1 goto server_ready
set /a tries+=1
if %tries% geq 25 goto server_failed
timeout /t 1 /nobreak >nul
goto wait_loop

:server_failed
if not exist "%~dp0startup.log" (
    >"%~dp0startup.log" echo Streamlit did not respond on http://localhost:8501/_stcore/health within 25 seconds.
)
start "" notepad.exe "%~dp0startup.log"
exit /b 1

:server_ready
REM Locate Chrome first, then fall back to Microsoft Edge
set "BROWSER_EXE="
where chrome.exe >nul 2>&1 && set "BROWSER_EXE=chrome.exe"
if not defined BROWSER_EXE if exist "%ProgramFiles%\Google\Chrome\Application\chrome.exe" set "BROWSER_EXE=%ProgramFiles%\Google\Chrome\Application\chrome.exe"
if not defined BROWSER_EXE if exist "%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe" set "BROWSER_EXE=%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"
if not defined BROWSER_EXE if exist "%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe" set "BROWSER_EXE=%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"

if not defined BROWSER_EXE where msedge.exe >nul 2>&1 && set "BROWSER_EXE=msedge.exe"
if not defined BROWSER_EXE if exist "%ProgramFiles%\Microsoft\Edge\Application\msedge.exe" set "BROWSER_EXE=%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"
if not defined BROWSER_EXE if exist "%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe" set "BROWSER_EXE=%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"
if not defined BROWSER_EXE if exist "%LOCALAPPDATA%\Microsoft\Edge\Application\msedge.exe" set "BROWSER_EXE=%LOCALAPPDATA%\Microsoft\Edge\Application\msedge.exe"

if defined BROWSER_EXE (
    REM Launch an isolated single-window desktop app instance and wait until the window closes
    start /wait "" "%BROWSER_EXE%" --user-data-dir="%LOCALAPPDATA%\EpexioFindProfile" --no-first-run --no-default-browser-check --app=http://localhost:8501 --window-size=1400,900
    REM Auto-terminate the Streamlit server on port 8501 once the app window closes
    for /f "tokens=5" %%a in ('netstat -aon ^| findstr :8501 ^| findstr LISTENING') do taskkill /f /t /pid %%a >nul 2>&1
) else (
    start "" http://localhost:8501
)
