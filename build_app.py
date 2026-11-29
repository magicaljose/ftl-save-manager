"""Build a desktop package on the target operating system."""

import os
import plistlib
import subprocess
import sys
from pathlib import Path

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
        try:
            from tkinter import TkVersion
        except ImportError:
            TkVersion = 0
        if TkVersion < 8.6:
            raise SystemExit(
                "The macOS build requires Tk 8.6 or newer. "
                "Create a fresh virtual environment with Homebrew Python 3.13 "
                "and python-tk@3.13, as described in README.md."
            )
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
    from PyInstaller.__main__ import run

    run([*args, str(root / "src" / "__main__.py")])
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
