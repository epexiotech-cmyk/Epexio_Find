"""
Builds Epexio_Find_Portable.zip with clean application files and copies it to the Desktop.
"""
import glob
import os
import shutil
import subprocess
import zipfile

PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))
ZIP_NAME = "Epexio_Find_Portable.zip"


def get_desktop_dir() -> str:
    res = subprocess.run(
        ["powershell", "-NoProfile", "-Command", "[Environment]::GetFolderPath('Desktop')"],
        capture_output=True,
        text=True,
        check=True,
    )
    desktop = res.stdout.strip()
    if desktop and os.path.isdir(desktop):
        return desktop
    return os.path.join(os.path.expanduser("~"), "Desktop")


def build_zip() -> str:
    zip_path = os.path.join(PROJECT_DIR, ZIP_NAME)

    explicit_files = [
        "All_India_Pincode.csv",
        "requirements.txt",
        "Install_Epexio_Find.bat",
        "launch_app.bat",
        "launch_app.vbs",
        "README.md",
    ]
    py_files = sorted(
        os.path.basename(p)
        for p in glob.glob(os.path.join(PROJECT_DIR, "*.py"))
        if os.path.basename(p) != os.path.basename(__file__)
    )
    files_to_pack = py_files + explicit_files

    assets_root = os.path.join(PROJECT_DIR, "assets")
    empty_asset_dirs = []
    if os.path.isdir(assets_root):
        for root, dirs, _ in os.walk(assets_root):
            rel_dir = os.path.relpath(root, PROJECT_DIR).replace("\\", "/").rstrip("/") + "/"
            empty_asset_dirs.append(rel_dir)
    else:
        empty_asset_dirs = [
            "assets/",
            "assets/pitch_samples/",
            "assets/pitch_samples/app_samples/",
            "assets/pitch_samples/creative_samples/",
            "assets/pitch_samples/web_samples/",
        ]

    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for fname in files_to_pack:
            fpath = os.path.join(PROJECT_DIR, fname)
            if os.path.isfile(fpath):
                zf.write(fpath, arcname=fname)
                print(f"  + {fname}")
            else:
                print(f"  ! Skipped missing file: {fname}")

        for rel_dir in sorted(set(empty_asset_dirs)):
            zf.writestr(zipfile.ZipInfo(rel_dir), "")
            print(f"  + {rel_dir} (empty folder)")

    size_mb = os.path.getsize(zip_path) / (1024 * 1024)
    print(f"\nBuilt {zip_path} ({size_mb:.2f} MB)")

    desktop_dir = get_desktop_dir()
    desktop_zip = os.path.join(desktop_dir, ZIP_NAME)
    shutil.copy2(zip_path, desktop_zip)
    print(f"Copied convenience zip to Desktop: {desktop_zip}")
    return zip_path


if __name__ == "__main__":
    build_zip()
