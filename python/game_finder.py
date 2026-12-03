import os
import sys
import re
import winreg
import json

from pathlib import Path

GAME_EXE = "lambdawars.exe"
GAME_FOLDER = "Lambda Wars"

if getattr(sys, "frozen", False):
    PROJECT_DIR = Path(sys.executable).resolve().parent
else:
    PROJECT_DIR = Path(__file__).resolve().parent.parent
    
LOCAL_APPDATA = Path(
    os.environ.get(
        "LOCALAPPDATA",
        str(Path.home() / "AppData" / "Local")
    )
)
APPDATA_DIR = LOCAL_APPDATA / "LambdaWarsLauncher"
JSON_DIR = APPDATA_DIR / "json"
CONFIG_PATH = JSON_DIR / "config.json"

JSON_DIR.mkdir(parents=True, exist_ok=True)

def get_steam_path():
    registry_paths = [
        (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Valve\Steam"),
    ]

    for hive, key_path in registry_paths:
        try:
            with winreg.OpenKey(hive, key_path) as key:
                path, _ = winreg.QueryValueEx(key, "InstallPath")

                if os.path.isdir(path):
                    return Path(path)

        except (FileNotFoundError, OSError):
            continue

    return None

def get_steam_libraries(steam_path):
    libraries = [steam_path]

    vdf_path = steam_path / "steamapps" / "libraryfolders.vdf"

    if not vdf_path.exists():
        return libraries

    content = vdf_path.read_text(encoding="utf-8", errors="ignore")

    paths = re.findall(r'"path"\s*"([^"]+)"', content)

    for path in paths:
        path = Path(path.replace("\\\\", "\\"))

        if path.exists() and path not in libraries:
            libraries.append(path)

    return libraries

def find_lambda_wars():
    steam_path = get_steam_path()

    if not steam_path:
        return None

    libraries = get_steam_libraries(steam_path)

    for library in libraries:
        game_path = library / "steamapps" / "common" / GAME_FOLDER
        game_exe = game_path / GAME_EXE

        if game_exe.is_file():
            return game_path

    return None

def save_game_path(path):
    config = {}

    if CONFIG_PATH.exists():
        try:
            config = json.loads(
                CONFIG_PATH.read_text(encoding="utf-8")
            )
        except (json.JSONDecodeError, OSError):
            config = {}

    config["game_path"] = str(path)

    CONFIG_PATH.write_text(
        json.dumps(config, indent=4, ensure_ascii=False),
        encoding="utf-8"
    )

def load_game_path():
    if not CONFIG_PATH.exists():
        return None

    try:
        config = json.loads(
            CONFIG_PATH.read_text(encoding="utf-8")
        )

        path = Path(config.get("game_path", ""))

        if (path / GAME_EXE).is_file():
            return path

    except (json.JSONDecodeError, OSError, TypeError):
        pass

    return None