"""Build a desktop package on the target operating system."""

import os
import plistlib
import shutil
import subprocess
import sys
from pathlib import Path

from PyInstaller.__main__ import run

from src.version import APP_VERSION


def main():
    root = Path(__file__).resolve().parent
    assets = root / "assets"
    icon = assets / "ftl-save-manager.ico"
    os.environ.setdefault("PYINSTALLER_CONFIG_DIR", str(root / "build" / "native-cache"))
    args = [
        "--noconfirm",
        "--onedir",
        "--name", "FTLSaveManager",
        "--paths", str(root),
        "--specpath", str(root / "build" / "native-spec"),
        "--workpath", str(root / "build" / "native-work"),
        "--distpath", str(root / "dist"),
        "--add-data", f"{assets / 'images'}:assets/images",
    ]
    if sys.platform == "darwin":
        args += [
            "--windowed",
            "--osx-bundle-identifier", "com.ftlsavemanager.app",
            "--icon", str(icon),
        ]
    elif sys.platform == "win32":
        args += ["--windowed", "--icon", str(icon), "--add-data", f"{icon}:assets"]
    elif sys.platform.startswith("linux"):
        # Pillow loads this helper dynamically when it first draws into Tk.
        args += ["--hidden-import", "PIL._tkinter_finder"]
    run([*args, str(root / "src" / "__main__.py")])
    if sys.platform == "win32":
        shutil.copy2(root / "app" / "LaunchFTLwithFSM.bat", root / "dist" / "FTLSaveManager")
    if sys.platform == "darwin":
        bundle = root / "dist" / "FTLSaveManager.app"
        info_plist = bundle / "Contents" / "Info.plist"
        with info_plist.open("rb") as file:
            info = plistlib.load(file)
        info["CFBundleShortVersionString"] = APP_VERSION
        info["CFBundleVersion"] = APP_VERSION
        with info_plist.open("wb") as file:
            plistlib.dump(info, file)
        # Copied macOS frameworks can carry Finder metadata that blocks signing.
        subprocess.run(["xattr", "-cr", str(bundle)], check=True)
        subprocess.run(
            ["codesign", "--force", "--deep", "--sign", "-", str(bundle)],
            check=True,
        )
        subprocess.run(["codesign", "--verify", "--deep", "--strict", str(bundle)], check=True)


if __name__ == "__main__":
    main()
