"""
Creates a single Windows Desktop shortcut for Epexio Find using WScript.Shell
and removes any legacy 'Stop Epexio Find.lnk' shortcut.
"""
import os
import subprocess

PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))


def get_browser_icon() -> str:
    candidates = [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\Edge\Application\msedge.exe"),
    ]
    for path in candidates:
        if os.path.exists(path):
            return f"{path},0"
    return r"C:\Windows\System32\shell32.dll,14"


def create_shortcuts():
    launch_vbs = os.path.join(PROJECT_DIR, "launch_app.vbs")
    launch_icon = get_browser_icon()

    ps_script = f"""
$desktop = [Environment]::GetFolderPath('Desktop')
$shell = New-Object -ComObject WScript.Shell

$oldStopLnk = Join-Path $desktop 'Stop Epexio Find.lnk'
if (Test-Path $oldStopLnk) {{
    Remove-Item -Path $oldStopLnk -Force
    Write-Output "Removed legacy shortcut: $oldStopLnk"
}}

$startLnk = $shell.CreateShortcut((Join-Path $desktop 'Epexio Find.lnk'))
$startLnk.TargetPath = '{launch_vbs}'
$startLnk.WorkingDirectory = '{PROJECT_DIR}'
$startLnk.IconLocation = '{launch_icon}'
$startLnk.Description = 'Launch Epexio Find Local B2B Lead Scraper'
$startLnk.Save()

Write-Output "DesktopPath=$desktop"
Get-ChildItem -Path $desktop -Filter '*Epexio Find*.lnk' | Select-Object Name, FullName
"""
    res = subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps_script],
        capture_output=True,
        text=True,
        check=True
    )
    print(res.stdout.strip())


if __name__ == "__main__":
    create_shortcuts()
