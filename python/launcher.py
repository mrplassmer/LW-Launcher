import subprocess
import psutil

from game_finder import GAME_EXE, load_game_path

def is_game_running():

    for process in psutil.process_iter(["name"]):
        try:
            if process.info["name"] and process.info["name"].lower() == GAME_EXE.lower():
                return True
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue

    return False

def launch_game():
    game_path = load_game_path()

    if not game_path:
        return False, "Lambda Wars path not found."

    exe_path = game_path / GAME_EXE

    if not exe_path.is_file():
        return False, f"Game file not found:\n{exe_path}"

    if is_game_running():
        return False, "Lambda Wars is already running."

    try:
        subprocess.Popen(
            [str(exe_path)],
            cwd=str(game_path)
        )

        return True, "Launching Lambda Wars..."

    except OSError as error:
        return False, f"Error! Can't launch the game:\n{error}"

def stop_game():

    stopped = False

    for process in psutil.process_iter(["name"]):
        try:
            if process.info["name"] and process.info["name"].lower() == GAME_EXE.lower():
                process.terminate()
                stopped = True

        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue

    if stopped:
        return True, "Lambda Wars stopped."

    return False, "Lambda Wars is not running."