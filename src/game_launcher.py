"""Find and launch the game's native executable."""

import os
import subprocess
import sys


def is_game_executable(path):
    if sys.platform == "darwin" and path.suffix.lower() == ".app":
        return (path / "Contents" / "Info.plist").is_file()
    if sys.platform == "win32":
        return path.suffix.lower() == ".exe" and path.is_file()
    return path.is_file() and os.access(path, os.X_OK)


def find_game_executable(archive):
    if archive is None:
        return None

    folder = archive.absolute().parent
    if sys.platform == "darwin":
        return next(
            (parent for parent in archive.absolute().parents
             if parent.suffix.lower() == ".app" and is_game_executable(parent)),
            None,
        )

    folders = [folder]
    while folder.name.casefold() in {"resources", "data", "game"}:
        folder = folder.parent
        folders.append(folder)

    if sys.platform == "win32":
        names = ("FTLGame.exe", "FTL.exe")
    else:
        # Prefer the storefront's wrapper to a binary inside its data folder.
        folders.reverse()
        names = ("start.sh", "FTL", "FTL.amd64", "FTL.x86")

    for folder in folders:
        for name in names:
            candidate = folder / name
            if is_game_executable(candidate):
                return candidate
    return None


def launch_game(path):
    path = path.absolute()
    if not is_game_executable(path):
        raise FileNotFoundError(f"Cannot launch this game path:\n{path}")

    command = [str(path)]
    if sys.platform == "darwin" and path.suffix.lower() == ".app":
        command.insert(0, "/usr/bin/open")

    if getattr(sys, "frozen", False):
        if sys.platform == "win32":
            import ctypes

            # The game needs its own DLLs and the normal Windows search path.
            set_dll_directory = ctypes.windll.kernel32.SetDllDirectoryW
            set_dll_directory.argtypes = [ctypes.c_wchar_p]
            set_dll_directory(None)
            try:
                subprocess.Popen(command, cwd=path.parent)
            finally:
                set_dll_directory(sys._MEIPASS)
            return
        if sys.platform.startswith("linux"):
            env = os.environ.copy()
            original = env.pop("LD_LIBRARY_PATH_ORIG", None)
            env.pop("LD_LIBRARY_PATH", None)
            if original is not None:
                env["LD_LIBRARY_PATH"] = original
            subprocess.Popen(command, cwd=path.parent, env=env)
            return

    subprocess.Popen(command, cwd=path.parent)
