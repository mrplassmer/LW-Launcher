import threading
import os
import webbrowser
import re
import shutil
from PIL import Image, ImageOps
import tkinter as tk
from tkinter import filedialog
from tkinter import messagebox
from pathlib import Path
import tempfile
import customtkinter as ctk

from game_finder import (
    find_lambda_wars,
    load_game_path,
    save_game_path
)
from launcher import launch_game, stop_game, is_game_running
from addon_manager import AddonManager
from assets_manager import ensure_assets, get_asset, register_fonts
from preset_manager import PresetManager
import sys

import json
import urllib.request
import urllib.error

if getattr(sys, "frozen", False):
    PROJECT_DIR = Path(sys.executable).resolve().parent
else:
    PROJECT_DIR = Path(__file__).resolve().parent.parent

PYTHON_DIR = PROJECT_DIR / "python"

LOCAL_APPDATA = Path(
    os.environ.get(
        "LOCALAPPDATA",
        str(Path.home() / "AppData" / "Local")
    )
)
APPDATA_DIR = LOCAL_APPDATA / "LambdaWarsLauncher"
JSON_DIR = APPDATA_DIR / "json"
USER_ASSETS_DIR = APPDATA_DIR / "assets"

JSON_DIR.mkdir(parents=True, exist_ok=True)
USER_ASSETS_DIR.mkdir(parents=True, exist_ok=True)

ASSETS_DIR = PROJECT_DIR / "assets"

DP_DIR = PROJECT_DIR / "dp"
DP_DESC_URL = (
    "https://raw.githubusercontent.com/mrplassmer/dp-addon/main/desc.txt"
)
DP_CHANGELOG_URL = (
    "https://raw.githubusercontent.com/mrplassmer/dp-addon/main/changelog.md"
)
DP_GITHUB_API_URL = (
    "https://api.github.com/repos/mrplassmer/dp-addon/releases/latest"
)
DP_INSTALL_MANIFEST = JSON_DIR / "dp_installed_files.json"

ensure_assets(fallback_dir=ASSETS_DIR)

register_fonts()

LOGO_PATH = get_asset("logo.png", ASSETS_DIR)
BUNDLED_ICON_PATH = get_asset("logo.ico", ASSETS_DIR)
ICON_PATH = USER_ASSETS_DIR / "logo.ico"
BANNER_PATH = get_asset("banner.png", ASSETS_DIR)
DP_BANNER_PATH = get_asset("dpbanner.png", ASSETS_DIR)

if not ICON_PATH.is_file():
    if BUNDLED_ICON_PATH.is_file():
        shutil.copy2(BUNDLED_ICON_PATH, ICON_PATH)
    elif LOGO_PATH.is_file():
        logo = Image.open(LOGO_PATH).convert("RGBA")
        logo.save(
            ICON_PATH,
            format="ICO",
            sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
        )

CONFIG_PATH = JSON_DIR / "config.json"
PRESETS_PATH = JSON_DIR / "presets.json"

# ============================================================
# SETTINGS
# ============================================================

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("dark-blue")

APP_TITLE = "Lambda Wars Launcher"

BG_COLOR = "#17191C"
SIDEBAR_COLOR = "#202328"
PANEL_COLOR = "#272B30"
ACCENT_COLOR = "#2B93D9"
TEXT_COLOR = "#EEEEEE"
MUTED_COLOR = "#9299A2"
SUCCESS_COLOR = "#55B879"
ERROR_COLOR = "#E05D5D"
ENABLED_PANEL_COLOR = "#22312B"

FONT_UI = "Exo 2"
FONT_DISPLAY = "Russo One"

LOADING_COVER_DELAY_MS = 120

# ============================================================
# MAIN WINDOW
# ============================================================

app = ctk.CTk()
app.title(APP_TITLE)

if ICON_PATH.is_file():
    app.iconbitmap(str(ICON_PATH))

screen_width = app.winfo_screenwidth()
screen_height = app.winfo_screenheight()

window_width = int(screen_width * 0.8)
window_height = int(screen_height * 0.8)

x = (screen_width - window_width) // 2
y = (screen_height - window_height) // 2

app.geometry(f"{window_width}x{window_height}+{x}+{y}")
app.minsize(900, 600)
app.grid_columnconfigure(1, weight=1)
app.grid_rowconfigure(0, weight=1)

is_fullscreen = False


def toggle_fullscreen():
    global is_fullscreen

    is_fullscreen = not is_fullscreen
    app.attributes("-fullscreen", is_fullscreen)

    fullscreen_button.configure(
        text="WINDOWED" if is_fullscreen else "FULLSCREEN"
    )


def on_escape(event=None):
    if is_fullscreen:
        toggle_fullscreen()


app.bind("<Escape>", on_escape)


# ============================================================
# GAME DISCOVERY AND LAUNCHING
# ============================================================

game_path = load_game_path()
if not game_path:
    game_path = find_lambda_wars()
    if game_path:
        save_game_path(game_path)


def refresh_game_status():
    global game_path

    game_path = load_game_path()
    if not game_path:
        game_path = find_lambda_wars()
        if game_path:
            save_game_path(game_path)

    if game_path:
        game_status.configure(
            text="GAME DETECTED",
            text_color=SUCCESS_COLOR
        )
        game_location.configure(text=str(game_path))
    else:
        game_status.configure(
            text="GAME NOT FOUND",
            text_color=ERROR_COLOR
        )
        game_location.configure(
            text="Lambda Wars installation not found"
        )

def start_game():
    if is_game_running():
        success, message = stop_game()
    else:
        success, message = launch_game()

    launch_status.configure(
        text=message,
        text_color=SUCCESS_COLOR if success else ERROR_COLOR
    )

    refresh_game_status()
    refresh_game_button(update_timer=False)


def refresh_game_button(update_timer=True):
    if is_game_running():
        launch_button.configure(text="■   STOP GAME")
    else:
        launch_button.configure(text="▶   LAUNCH GAME")

    if update_timer:
        home_page.after(1000, refresh_game_button)

# ============================================================
# DATA MANAGERS
# ============================================================

preset_manager = PresetManager(PRESETS_PATH)


def get_addon_manager():
    current_game_path = load_game_path()

    if not current_game_path:
        current_game_path = find_lambda_wars()
        if current_game_path:
            save_game_path(current_game_path)

    if not current_game_path:
        raise FileNotFoundError("Lambda Wars installation not found.")

    game_data = Path(current_game_path) / "lambdawars"
    addons_dir = game_data / "addons"
    addonlist_path = game_data / "addonlist.txt"

    return AddonManager(addons_dir, addonlist_path)


# ============================================================
# ADDON MANAGER STATE
# ============================================================

addon_variables = {}
addon_rows = {}
addon_status_labels = {}
original_addon_states = {}
addon_empty_label = None
addons_loaded = False
addon_loading_job = None
preset_loading_job = None


# ============================================================
# PAGE NAVIGATION (INSTANT, WITHOUT SLIDING)
# ============================================================

nav_buttons = {}
page_frames = {}


def show_page(page_name):
    if page_name not in page_frames:
        return

    page_frames[page_name].tkraise()

    for name, button in nav_buttons.items():
        button.configure(
            fg_color=PANEL_COLOR if name == page_name else "transparent"
        )

    if page_name == "addons" and not addons_loaded:
        load_addons()
    elif page_name == "presets":
        refresh_presets()
    elif page_name == "dp":
        refresh_dp_page()

# ============================================================
# DISPEL PLASMERA: LOCAL CONTENT
# ============================================================

def get_latest_dp_release():
    request = urllib.request.Request(
        DP_GITHUB_API_URL,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "LambdaWarsLauncher"
        }
    )

    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            release_data = json.loads(response.read().decode("utf-8"))

        return release_data

    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError,
            json.JSONDecodeError) as error:
        print(f"Could not get latest DP release: {error}")
        return None
    
def get_latest_dp_assets():
    release_data = get_latest_dp_release()

    if not release_data:
        return None, []

    version = release_data.get("tag_name", "unknown")
    assets = release_data.get("assets", [])

    vpk_assets = []

    for asset in assets:
        name = asset.get("name", "")
        download_url = asset.get("browser_download_url")

        if name.lower().endswith(".vpk") and download_url:
            vpk_assets.append({
                "name": name,
                "url": download_url
            })

    return version, vpk_assets

def download_dp_assets():
    version, assets = get_latest_dp_assets()

    if version is None:
        raise RuntimeError(
            "Could not retrieve the latest release from GitHub."
        )

    if not assets:
        raise RuntimeError(
            f"No VPK files found in release {version}."
        )

    temp_dir = tempfile.TemporaryDirectory(prefix="dp_download_")
    downloaded_files = []

    try:
        for asset in assets:
            name = asset["name"]

            if Path(name).name != name or not name.lower().endswith(".vpk"):
                raise ValueError(f"Invalid asset filename: {name}")

            file_path = Path(temp_dir.name) / name

            request = urllib.request.Request(
                asset["url"],
                headers={"User-Agent": "LambdaWarsLauncher"}
            )

            with urllib.request.urlopen(request, timeout=60) as response:
                with open(file_path, "wb") as file:
                    while True:
                        chunk = response.read(1024 * 1024)

                        if not chunk:
                            break

                        file.write(chunk)

            if not file_path.is_file() or file_path.stat().st_size == 0:
                raise OSError(f"Downloaded file is empty: {name}")

            downloaded_files.append(file_path)

        return version, temp_dir, downloaded_files

    except Exception:
        temp_dir.cleanup()
        raise

def install_dp_assets(version, downloaded_files):
    addons_dir = get_addon_manager().addons_dir
    addons_dir.mkdir(parents=True, exist_ok=True)

    old_files = get_old_dp_files(addons_dir)
    old_file_keys = {name.casefold() for name in old_files}

    new_names = [file.name for file in downloaded_files]

    if len({name.casefold() for name in new_names}) != len(new_names):
        raise ValueError("Duplicate filenames in the GitHub release.")

    for name in new_names:
        if (
            Path(name).name != name
            or not name.lower().endswith(".vpk")
        ):
            raise ValueError(f"Invalid filename: {name}")

        destination = addons_dir / name

        if destination.exists() and name.casefold() not in old_file_keys:
            raise FileExistsError(
                f"File already exists and is not managed by DP: {name}"
            )

    backup_dir = Path(tempfile.mkdtemp(
        prefix="dp_backup_",
        dir=addons_dir.parent
    ))

    backed_up = []
    installed = []

    try:
        for name in old_files:
            source = addons_dir / name

            if source.is_file():
                shutil.move(str(source), str(backup_dir / name))
                backed_up.append(name)

        for source in downloaded_files:
            destination = addons_dir / source.name
            shutil.move(str(source), str(destination))
            installed.append(destination)

        save_dp_manifest(new_names)

    except Exception as error:
        rollback_errors = []

        for file_path in installed:
            try:
                if file_path.exists():
                    file_path.unlink()
            except OSError as rollback_error:
                rollback_errors.append(str(rollback_error))

        for name in backed_up:
            try:
                backup_file = backup_dir / name

                if backup_file.exists():
                    shutil.move(
                        str(backup_file),
                        str(addons_dir / name)
                    )
            except OSError as rollback_error:
                rollback_errors.append(str(rollback_error))

        if rollback_errors:
            raise RuntimeError(
                "Installation failed and rollback was incomplete. "
                f"Backup files were kept in: {backup_dir}\n"
                + "\n".join(rollback_errors)
            ) from error

        shutil.rmtree(backup_dir, ignore_errors=True)
        raise

    else:
        shutil.rmtree(backup_dir, ignore_errors=True)

    return version

def load_dp_manifest():
    if not DP_INSTALL_MANIFEST.is_file():
        return []

    try:
        with open(DP_INSTALL_MANIFEST, "r", encoding="utf-8") as file:
            data = json.load(file)

        if isinstance(data, list):
            return [
                name for name in data
                if (
                    isinstance(name, str)
                    and name not in {".", ".."}
                    and Path(name).name == name
                    and Path(name).suffix.casefold() == ".vpk"
                )
            ]

    except (OSError, json.JSONDecodeError) as error:
        print(f"Could not load DP manifest: {error}")

    return []

def save_dp_manifest(filenames):
    DP_INSTALL_MANIFEST.parent.mkdir(parents=True, exist_ok=True)

    temp_path = DP_INSTALL_MANIFEST.with_suffix(".tmp")

    with open(temp_path, "w", encoding="utf-8") as file:
        json.dump(filenames, file, indent=4)

    temp_path.replace(DP_INSTALL_MANIFEST)

def get_old_dp_files(addons_dir):
    old_files = set(load_dp_manifest())

    legacy_names = {
        "dp_content.vpk",
        "dp_content_models.vpk"
    }

    for file_path in addons_dir.glob("*.vpk"):
        name = file_path.name

        is_versioned_dp = re.fullmatch(
            r"dp\(v\.\d+(?:\.\d+)*\)\.vpk",
            name,
            re.IGNORECASE
        )

        if is_versioned_dp or name.casefold() in legacy_names:
            old_files.add(name)

    return old_files

def read_dp_url(url, fallback):
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "LambdaWarsLauncher"
        }
    )

    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            return response.read().decode("utf-8-sig").strip()

    except (
        urllib.error.URLError,
        OSError,
        TimeoutError,
        UnicodeError
    ) as error:
        print(f"Could not read DP file from GitHub: {error}")
        return fallback

def refresh_dp_page():
    release_version, release_assets = get_latest_dp_assets()

    main_asset_name = next(
        (
            asset["name"]
            for asset in release_assets
            if re.fullmatch(
                r"dp\(v\.\d+(?:\.\d+)*\)\.vpk",
                asset["name"],
                re.IGNORECASE
            )
        ),
        None
    )

    if main_asset_name:
        dp_filename.configure(
            text=Path(main_asset_name).stem
        )
    else:
        dp_filename.configure(text="Dispel Plasmera")

    try:
        addons_dir = get_addon_manager().addons_dir

    except Exception as error:
        print(f"Could not locate Lambda Wars addons directory: {error}")

        dp_version.configure(text="Version: unavailable")
        dp_download_button.configure(state="disabled")

    else:
        dp_download_button.configure(
            state="disabled" if dp_download_in_progress else "normal"
        )

        installed_files = list(addons_dir.glob("*.vpk"))
        manifest_names = {
            name.casefold() for name in load_dp_manifest()
        }

        version_candidates = []

        for path in installed_files:
            match = re.fullmatch(
                r"dp\(v\.(\d+(?:\.\d+)*)\)\.vpk",
                path.name,
                re.IGNORECASE
            )

            if match:
                version = match.group(1)
                version_parts = tuple(
                    int(part) for part in version.split(".")
                )
                version_candidates.append((version_parts, version))

        if version_candidates:
            _, installed_version = max(
                version_candidates,
                key=lambda item: item[0]
            )

            dp_version.configure(
                text=f"Installed version: {installed_version}"
            )

        else:
            has_dp_files = any(
                path.name.casefold() in manifest_names
                or path.name.casefold() in {
                    "dp_content.vpk",
                    "dp_content_models.vpk"
                }
                for path in installed_files
            )

            dp_version.configure(
                text="Version: unknown" if has_dp_files else "Not installed"
            )

    description = read_dp_url(
        DP_DESC_URL,
        "Description is currently unavailable."
    )

    changelog = read_dp_url(
        DP_CHANGELOG_URL,
        "Changelog is currently unavailable."
    )

    dp_description.configure(state="normal")
    dp_description.delete("1.0", "end")
    dp_description.insert("1.0", description)
    dp_description.configure(state="disabled")

    dp_changelog.configure(state="normal")
    dp_changelog.delete("1.0", "end")
    dp_changelog.insert("1.0", changelog)
    dp_changelog.configure(state="disabled")

dp_download_in_progress = False

def download_dp_addon():
    global dp_download_in_progress

    if dp_download_in_progress:
        return

    dp_download_in_progress = True

    dp_download_button.configure(
        state="disabled",
        text="DOWNLOADING..."
    )

    threading.Thread(
        target=download_dp_addon_worker,
        daemon=True
    ).start()

def download_dp_addon_worker():
    try:
        version, temp_dir, downloaded_files = download_dp_assets()

        try:
            install_dp_assets(version, downloaded_files)
        finally:
            temp_dir.cleanup()

        app.after(
            0,
            lambda: finish_dp_download(
                version,
                len(downloaded_files)
            )
        )

    except Exception as error:
        app.after(
            0,
            lambda error=error: finish_dp_download_error(error)
        )

def finish_dp_download(version, files_count):
    global dp_download_in_progress

    dp_download_in_progress = False

    dp_download_button.configure(
        state="normal",
        text="DOWNLOAD"
    )

    dp_version.configure(
        text=f"Installed version: {version}"
    )

    if addons_loaded:
        load_addons()

    messagebox.showinfo(
        "Dispel Plasmera",
        f"Successfully installed {files_count} VPK files!\n"
        f"Version: {version}\n\n"
        "Restart Lambda Wars to load the changes.",
        parent=app
    )


def finish_dp_download_error(error):
    global dp_download_in_progress

    dp_download_in_progress = False

    dp_download_button.configure(
        state="normal",
        text="DOWNLOAD"
    )

    messagebox.showerror(
        "Dispel Plasmera",
        f"Installation failed:\n{error}",
        parent=app
    )

# ============================================================
# ADDON MANAGER: SUMMARY, SEARCH, LOADING AND SAVING
# ============================================================

def update_addon_summary():
    total = len(addon_variables)
    enabled = sum(1 for variable in addon_variables.values() if variable.get())
    disabled = total - enabled

    query = addon_search.get().strip().casefold()
    matching = sum(1 for name in addon_variables if query in name.casefold())

    addon_summary.configure(
        text=(
            f"TOTAL: {total}    ENABLED: {enabled}    "
            f"DISABLED: {disabled}    SHOWING: {matching}"
        )
    )


def update_addon_switch_status(name):
    enabled = addon_variables[name].get()

    addon_status_labels[name].configure(
        text="ENABLED" if enabled else "DISABLED",
        text_color=SUCCESS_COLOR if enabled else MUTED_COLOR
    )
    addon_rows[name].configure(
        fg_color=ENABLED_PANEL_COLOR if enabled else PANEL_COLOR
    )

    update_addon_summary()


def filter_addons(event=None):
    global addon_empty_label

    query = addon_search.get().strip().casefold()
    visible_count = 0

    for name, row in addon_rows.items():
        if query in name.casefold():
            row.grid(
                row=visible_count,
                column=0,
                sticky="ew",
                padx=5,
                pady=4
            )
            visible_count += 1
        else:
            row.grid_remove()

    if visible_count == 0:
        if addon_empty_label is None:
            addon_empty_label = ctk.CTkLabel(
                addon_list_frame,
                text="",
                font=(FONT_UI, 14),
                text_color=MUTED_COLOR
            )

        empty_text = (
            "No addons found."
            if not addon_variables
            else "No addons match your search."
        )
        addon_empty_label.configure(text=empty_text)
        addon_empty_label.grid(row=0, column=0, pady=35)
    elif addon_empty_label is not None:
        addon_empty_label.grid_remove()

    update_addon_summary()


def show_addon_loading():
    global addon_loading_job

    if addon_loading_job is not None:
        try:
            app.after_cancel(addon_loading_job)
        except tk.TclError:
            pass
        addon_loading_job = None

    addon_loading_cover.place(relx=0, rely=0, relwidth=1, relheight=1)
    addon_loading_cover.lift()


def load_addons():
    global addon_empty_label
    global addons_loaded
    global original_addon_states

    addons_loaded = False
    show_addon_loading()

    for widget in addon_list_frame.winfo_children():
        widget.destroy()

    addon_variables.clear()
    addon_rows.clear()
    addon_status_labels.clear()
    original_addon_states = {}
    addon_empty_label = None

    try:
        manager = get_addon_manager()
        addons = manager.get_addons()
    except Exception as error:
        addon_save_status.configure(
            text=f"Could not load addons: {error}",
            text_color=ERROR_COLOR
        )
        addon_summary.configure(text="ADDON LIST UNAVAILABLE")
        schedule_cover_hide(addon_loading_cover, "addon", LOADING_COVER_DELAY_MS)
        return

    for index, addon in enumerate(addons):
        name = addon["name"]
        enabled = addon["enabled"]

        variable = tk.BooleanVar(master=app, value=enabled)
        addon_variables[name] = variable
        original_addon_states[name] = enabled

        row = ctk.CTkFrame(
            addon_list_frame,
            fg_color=ENABLED_PANEL_COLOR if enabled else PANEL_COLOR,
            corner_radius=8,
            height=58
        )
        row.grid(
            row=index,
            column=0,
            sticky="ew",
            padx=5,
            pady=4
        )
        row.grid_propagate(False)
        row.grid_columnconfigure(0, weight=1)
        addon_rows[name] = row

        name_label = ctk.CTkLabel(
            row,
            text=name,
            font=(FONT_UI, 13),
            text_color=TEXT_COLOR,
            anchor="w"
        )
        name_label.grid(row=0, column=0, sticky="ew", padx=18)

        status_label = ctk.CTkLabel(
            row,
            text="ENABLED" if enabled else "DISABLED",
            font=(FONT_UI, 10, "bold"),
            text_color=SUCCESS_COLOR if enabled else MUTED_COLOR,
            width=85
        )
        status_label.grid(row=0, column=1, padx=(10, 5))
        addon_status_labels[name] = status_label

        switch = ctk.CTkSwitch(
            row,
            text="",
            variable=variable,
            onvalue=True,
            offvalue=False,
            progress_color=ACCENT_COLOR,
            button_color="#EEEEEE",
            button_hover_color="#FFFFFF",
            command=lambda addon_name=name: update_addon_switch_status(addon_name)
        )
        switch.grid(row=0, column=2, padx=(5, 18))

    addons_loaded = True
    filter_addons()

    addon_save_status.configure(
        text="All changes saved.",
        text_color=MUTED_COLOR
    )
    schedule_cover_hide(addon_loading_cover, "addon", LOADING_COVER_DELAY_MS)


def save_addon_changes():
    global original_addon_states

    if not addons_loaded:
        addon_save_status.configure(
            text="Addon list is not loaded.",
            text_color=ERROR_COLOR
        )
        return

    states = {
        name: variable.get()
        for name, variable in addon_variables.items()
    }

    if states == original_addon_states:
        addon_save_status.configure(
            text="No changes to save.",
            text_color=MUTED_COLOR
        )
        return

    try:
        backup_path = get_addon_manager().save_states(states)
        original_addon_states = states.copy()

        addon_save_status.configure(
            text=f"Changes saved! Backup: {backup_path.name}",
            text_color=SUCCESS_COLOR
        )
    except Exception as error:
        addon_save_status.configure(
            text=f"Save failed: {error}",
            text_color=ERROR_COLOR
        )


# ============================================================
# PRESET MANAGER: LIST, INFO, EDIT, APPLY AND DELETE
# ============================================================

def schedule_cover_hide(cover, job_name, delay=180):
    global addon_loading_job, preset_loading_job

    current_job = addon_loading_job if job_name == "addon" else preset_loading_job
    if current_job is not None:
        try:
            app.after_cancel(current_job)
        except tk.TclError:
            pass

    def hide_cover():
        global addon_loading_job, preset_loading_job
        try:
            if cover.winfo_exists():
                cover.place_forget()
        except tk.TclError:
            pass
        if job_name == "addon":
            addon_loading_job = None
        else:
            preset_loading_job = None

    job = app.after(delay, hide_cover)
    if job_name == "addon":
        addon_loading_job = job
    else:
        preset_loading_job = job


def show_preset_loading():
    global preset_loading_job

    if preset_loading_job is not None:
        try:
            app.after_cancel(preset_loading_job)
        except tk.TclError:
            pass
        preset_loading_job = None

    preset_loading_cover.place(relx=0, rely=0, relwidth=1, relheight=1)
    preset_loading_cover.lift()


def refresh_presets():
    show_preset_loading()

    for widget in preset_list_frame.winfo_children():
        widget.destroy()

    try:
        presets = preset_manager.load_presets()
    except Exception as error:
        preset_status.configure(
            text=f"Could not load presets: {error}",
            text_color=ERROR_COLOR
        )
        schedule_cover_hide(preset_loading_cover, "preset", LOADING_COVER_DELAY_MS)
        return

    if not presets:
        ctk.CTkLabel(
            preset_list_frame,
            text="No presets yet. Click NEW PRESET to create one.",
            font=(FONT_UI, 14),
            text_color=MUTED_COLOR
        ).pack(pady=35)
        preset_status.configure(text="", text_color=MUTED_COLOR)
        schedule_cover_hide(preset_loading_cover, "preset", LOADING_COVER_DELAY_MS)
        return

    for preset in presets:
        name = preset["name"]
        states = preset["addons"]
        enabled_count = sum(1 for value in states.values() if value)
        total_count = len(states)

        row = ctk.CTkFrame(
            preset_list_frame,
            fg_color=PANEL_COLOR,
            corner_radius=8,
            height=82
        )
        row.pack(fill="x", padx=5, pady=5)
        row.pack_propagate(False)
        row.grid_columnconfigure(0, weight=1)

        info = ctk.CTkFrame(row, fg_color="transparent")
        info.grid(row=0, column=0, sticky="w", padx=18, pady=10)

        ctk.CTkLabel(
            info,
            text=name,
            font=(FONT_UI, 14, "bold"),
            text_color=TEXT_COLOR
        ).pack(anchor="w")

        ctk.CTkLabel(
            info,
            text=f"{enabled_count} ENABLED / {total_count} ADDONS",
            font=(FONT_UI, 10),
            text_color=MUTED_COLOR
        ).pack(anchor="w", pady=(3, 0))

        buttons = ctk.CTkFrame(row, fg_color="transparent")
        buttons.grid(row=0, column=1, padx=14)

        ctk.CTkButton(
            buttons,
            text="i",
            width=32,
            height=32,
            font=(FONT_UI, 15, "bold"),
            fg_color="#3B4148",
            hover_color="#515963",
            command=lambda current=preset: show_preset_info(current)
        ).pack(side="left", padx=(0, 6))

        ctk.CTkButton(
            buttons,
            text="⚙",
            width=38,
            height=32,
            font=(FONT_UI, 17),
            fg_color="#3B4148",
            hover_color=ACCENT_COLOR,
            command=lambda current=preset: edit_preset(current)
        ).pack(side="left", padx=(0, 8))

        ctk.CTkButton(
            buttons,
            text="APPLY",
            width=78,
            height=32,
            fg_color=ACCENT_COLOR,
            hover_color="#2075AC",
            command=lambda current=preset: apply_preset(current)
        ).pack(side="left", padx=(0, 7))

        ctk.CTkButton(
            buttons,
            text="DELETE",
            width=78,
            height=32,
            fg_color="#45404A",
            hover_color="#69505A",
            command=lambda preset_name=name: delete_preset(preset_name)
        ).pack(side="left")

    preset_status.configure(
        text=f"SAVED PRESETS: {len(presets)}",
        text_color=MUTED_COLOR
    )
    schedule_cover_hide(preset_loading_cover, "preset", LOADING_COVER_DELAY_MS)

def prepare_dialog(window, title, width, height):
    window.withdraw()
    window.title(title)
    window.geometry(f"{width}x{height}")
    window.minsize(min(width - 60, 500), min(height - 100, 420))
    window.configure(fg_color=BG_COLOR)
    window.transient(app)

    app.update_idletasks()
    x = app.winfo_rootx() + (app.winfo_width() - width) // 2
    y = app.winfo_rooty() + (app.winfo_height() - height) // 2
    window.geometry(f"{width}x{height}+{x}+{y}")

def reveal_dialog(window):
    def show():
        try:
            if window.winfo_exists():
                window.deiconify()
                window.lift()
                window.grab_set()
                window.focus_force()
        except tk.TclError:
            pass

    window.after(100, show)

# ============================================================
# DISCORD SERVERS
# ============================================================

def open_discord_window():
    window = ctk.CTkToplevel(app)
    prepare_dialog(window, "Lambda Wars — Discord", 540, 390)

    outer = ctk.CTkFrame(
        window,
        fg_color="transparent"
    )
    outer.pack(fill="both", expand=True, padx=25, pady=22)

    ctk.CTkLabel(
        outer,
        text="DISCORD SERVERS",
        font=(FONT_DISPLAY, 23),
        text_color=TEXT_COLOR
    ).pack(anchor="w", pady=(0, 20))

    russian_frame = ctk.CTkFrame(
        outer,
        fg_color=PANEL_COLOR,
        corner_radius=9
    )
    russian_frame.pack(fill="x", pady=5)

    ctk.CTkButton(
        russian_frame,
        text="КРИНЖ ТУРНИР ЛЯМБДА ВАРС",
        height=45,
        fg_color=ACCENT_COLOR,
        hover_color="#2075AC",
        font=(FONT_UI, 13, "bold"),
        command=lambda: webbrowser.open(
            "https://discord.gg/KTpbvjVfaT"
        )
    ).pack(fill="x", padx=12, pady=(12, 5))

    ctk.CTkLabel(
        russian_frame,
        text="Russian Community Discord Server",
        font=(FONT_UI, 11),
        text_color=MUTED_COLOR
    ).pack(pady=(0, 12))

    official_frame = ctk.CTkFrame(
        outer,
        fg_color=PANEL_COLOR,
        corner_radius=9
    )
    official_frame.pack(fill="x", pady=5)

    ctk.CTkButton(
        official_frame,
        text="Lambda Wars",
        height=45,
        fg_color=ACCENT_COLOR,
        hover_color="#2075AC",
        font=(FONT_UI, 14, "bold"),
        command=lambda: webbrowser.open(
            "https://discord.gg/dCbHnq5Amm"
        )
    ).pack(fill="x", padx=12, pady=(12, 5))

    ctk.CTkLabel(
        official_frame,
        text="Official Lambda Wars Discord Server",
        font=(FONT_UI, 11),
        text_color=MUTED_COLOR
    ).pack(pady=(0, 12))

    ctk.CTkButton(
        outer,
        text="CLOSE",
        width=110,
        height=36,
        fg_color="#3B4148",
        hover_color="#515963",
        font=(FONT_UI, 14, "bold"),
        command=window.destroy
    ).pack(anchor="e", pady=(15, 0))

    reveal_dialog(window)

def show_preset_info(preset):
    name = preset["name"]
    states = preset["addons"]

    try:
        installed_names = {
            addon["name"] for addon in get_addon_manager().get_addons()
        }
    except Exception:
        installed_names = set()

    window = ctk.CTkToplevel(app)
    prepare_dialog(window, f"Preset information — {name}", 620, 650)

    outer = ctk.CTkFrame(window, fg_color="transparent")
    outer.pack(fill="both", expand=True, padx=22, pady=20)

    ctk.CTkLabel(
        outer,
        text=name,
        font=(FONT_DISPLAY, 23),
        text_color=TEXT_COLOR
    ).pack(anchor="w")

    enabled_count = sum(1 for value in states.values() if value)
    missing_count = sum(1 for addon_name in states if addon_name not in installed_names)

    ctk.CTkLabel(
        outer,
        text=(
            f"{enabled_count} ENABLED / {len(states)} SAVED ADDONS"
            + (f"    •    {missing_count} NOT INSTALLED" if missing_count else "")
        ),
        font=(FONT_UI, 11, "bold"),
        text_color=MUTED_COLOR
    ).pack(anchor="w", pady=(5, 14))

    listing = ctk.CTkScrollableFrame(
        outer,
        fg_color=BG_COLOR,
        corner_radius=8
    )
    listing.pack(fill="both", expand=True)
    listing.grid_columnconfigure(0, weight=1)

    for index, (addon_name, enabled) in enumerate(
        sorted(states.items(), key=lambda item: item[0].casefold())
    ):
        is_installed = addon_name in installed_names
        if not is_installed:
            status = "MISSING"
            color = ERROR_COLOR
        elif enabled:
            status = "ENABLED"
            color = SUCCESS_COLOR
        else:
            status = "DISABLED"
            color = MUTED_COLOR

        row = ctk.CTkFrame(listing, fg_color=PANEL_COLOR, corner_radius=7)
        row.grid(row=index, column=0, sticky="ew", padx=4, pady=3)
        row.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            row,
            text=addon_name,
            font=(FONT_UI, 12),
            text_color=TEXT_COLOR,
            anchor="w"
        ).grid(row=0, column=0, sticky="ew", padx=12, pady=9)

        ctk.CTkLabel(
            row,
            text=status,
            font=(FONT_UI, 10, "bold"),
            text_color=color,
            width=90
        ).grid(row=0, column=1, padx=10)

    ctk.CTkButton(
        outer,
        text="CLOSE",
        width=110,
        height=36,
        fg_color="#3B4148",
        hover_color="#515963",
        command=window.destroy
    ).pack(anchor="e", pady=(12, 0))

    reveal_dialog(window)

def edit_preset(preset):
    old_name = preset["name"]
    old_states = dict(preset["addons"])

    try:
        installed_addons = get_addon_manager().get_addons()
    except Exception as error:
        messagebox.showerror(
            "Could not load addons",
            str(error),
            parent=app
        )
        return

    installed_names = {addon["name"] for addon in installed_addons}
    missing_names = [name for name in old_states if name not in installed_names]

    window = ctk.CTkToplevel(app)
    prepare_dialog(window, f"Edit preset — {old_name}", 660, 720)

    outer = ctk.CTkFrame(window, fg_color="transparent")
    outer.pack(fill="both", expand=True, padx=22, pady=20)

    ctk.CTkLabel(
        outer,
        text="EDIT PRESET",
        font=(FONT_DISPLAY, 23),
        text_color=TEXT_COLOR
    ).pack(anchor="w", pady=(0, 15))

    ctk.CTkLabel(
        outer,
        text="PRESET NAME",
        font=(FONT_UI, 11, "bold"),
        text_color=MUTED_COLOR
    ).pack(anchor="w", pady=(0, 6))

    name_entry = ctk.CTkEntry(
        outer,
        height=40,
        font=(FONT_UI, 13),
        placeholder_text="Enter preset name..."
    )
    name_entry.pack(fill="x", pady=(0, 12))
    name_entry.insert(0, old_name)

    ctk.CTkLabel(
        outer,
        text="Select which addons this preset should enable.",
        font=(FONT_UI, 11),
        text_color=MUTED_COLOR
    ).pack(anchor="w", pady=(0, 10))

    picker = ctk.CTkScrollableFrame(
        outer,
        fg_color=BG_COLOR,
        corner_radius=8
    )
    picker.pack(fill="both", expand=True)
    picker.grid_columnconfigure(0, weight=1)

    selected_variables = {}

    for index, addon in enumerate(installed_addons):
        addon_name = addon["name"]
        variable = tk.BooleanVar(
            master=window,
            value=old_states.get(addon_name, addon["enabled"])
        )
        selected_variables[addon_name] = variable

        row = ctk.CTkFrame(picker, fg_color=PANEL_COLOR, corner_radius=7)
        row.grid(row=index, column=0, sticky="ew", padx=4, pady=3)
        row.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            row,
            text=addon_name,
            font=(FONT_UI, 12),
            text_color=TEXT_COLOR,
            anchor="w"
        ).grid(row=0, column=0, sticky="ew", padx=12, pady=8)

        ctk.CTkCheckBox(
            row,
            text="",
            variable=variable,
            onvalue=True,
            offvalue=False,
            checkbox_width=20,
            checkbox_height=20,
            checkmark_color="#FFFFFF",
            fg_color=ACCENT_COLOR,
            hover_color="#2075AC"
        ).grid(row=0, column=1, padx=12)

    if missing_names:
        ctk.CTkLabel(
            outer,
            text=(
                f"{len(missing_names)} saved addon(s) are not currently installed. "
                "Their saved states will be preserved."
            ),
            font=(FONT_UI, 10),
            text_color=ERROR_COLOR,
            wraplength=580,
            justify="left"
        ).pack(anchor="w", pady=(8, 0))

    buttons = ctk.CTkFrame(outer, fg_color="transparent")
    buttons.pack(fill="x", pady=(14, 0))

    ctk.CTkButton(
        buttons,
        text="CANCEL",
        width=110,
        height=38,
        fg_color="#3B4148",
        hover_color="#515963",
        command=window.destroy
    ).pack(side="left")

    def save_edited_preset():
        new_name = name_entry.get().strip()

        updated_states = dict(old_states)
        for addon_name, variable in selected_variables.items():
            updated_states[addon_name] = variable.get()

        try:
            preset_manager.update_preset(old_name, new_name, updated_states)
        except Exception as error:
            messagebox.showerror(
                "Could not update preset",
                str(error),
                parent=window
            )
            return

        window.grab_release()
        window.destroy()
        refresh_presets()
        preset_status.configure(
            text=f'Updated preset "{new_name}".',
            text_color=SUCCESS_COLOR
        )

    ctk.CTkButton(
        buttons,
        text="SAVE CHANGES",
        width=145,
        height=38,
        fg_color=ACCENT_COLOR,
        hover_color="#2075AC",
        command=save_edited_preset
    ).pack(side="right")

    reveal_dialog(window)

def apply_preset(preset):
    name = preset["name"]
    states = preset["addons"]

    confirmed = messagebox.askyesno(
        "Apply preset",
        f'Apply "{name}"?\n\nThis will change the addon states in addonlist.txt.\nA backup will be created first.',
        parent=app
    )
    if not confirmed:
        return

    try:
        get_addon_manager().save_states(states)

        if addons_loaded:
            load_addons()

        preset_status.configure(
            text=f'Applied "{name}". Restart the game to load the changes.',
            text_color=SUCCESS_COLOR
        )
    except Exception as error:
        preset_status.configure(
            text=f"Could not apply preset: {error}",
            text_color=ERROR_COLOR
        )


def delete_preset(name):
    confirmed = messagebox.askyesno(
        "Delete preset",
        f'Delete preset "{name}"?\nThis cannot be undone.',
        parent=app
    )
    if not confirmed:
        return

    try:
        if preset_manager.delete_preset(name):
            preset_status.configure(
                text=f'Deleted "{name}".',
                text_color=SUCCESS_COLOR
            )
        refresh_presets()
    except Exception as error:
        preset_status.configure(
            text=f"Could not delete preset: {error}",
            text_color=ERROR_COLOR
        )


# ============================================================
# PRESET MANAGER: CREATE PRESET WINDOW
# ============================================================

def open_new_preset_window():
    try:
        manager = get_addon_manager()
        installed_addons = manager.get_addons()
    except Exception as error:
        preset_status.configure(
            text=f"Could not read addons: {error}",
            text_color=ERROR_COLOR
        )
        return

    if not installed_addons:
        preset_status.configure(
            text="No VPK addons were found.",
            text_color=ERROR_COLOR
        )
        return

    window = ctk.CTkToplevel(app)
    prepare_dialog(window, "Create new preset", 600, 620)

    outer = ctk.CTkFrame(window, fg_color="transparent")
    outer.pack(fill="both", expand=True, padx=24, pady=22)

    header = ctk.CTkFrame(outer, fg_color="transparent")
    header.pack(fill="x", pady=(0, 16))
    header.grid_columnconfigure(0, weight=1)

    title_label = ctk.CTkLabel(
        header,
        text="NEW PRESET",
        font=(FONT_DISPLAY, 23),
        text_color=TEXT_COLOR
    )
    title_label.grid(row=0, column=0, sticky="w")

    body = ctk.CTkFrame(outer, fg_color="transparent")
    body.pack(fill="both", expand=True)

    def clear_body():
        for child in body.winfo_children():
            child.destroy()

    def save_preset_from_window(name_entry, states):
        name = name_entry.get().strip()

        try:
            preset_manager.create_preset(name, states)
        except Exception as error:
            messagebox.showerror(
                "Could not save preset",
                str(error),
                parent=window
            )
            return

        window.grab_release()
        window.destroy()
        refresh_presets()
        preset_status.configure(
            text=f'Saved preset "{name}".',
            text_color=SUCCESS_COLOR
        )

    def show_name_screen(states, explanation):
        clear_body()

        ctk.CTkLabel(
            body,
            text="PRESET NAME",
            font=(FONT_UI, 12, "bold"),
            text_color=MUTED_COLOR
        ).pack(anchor="w", pady=(8, 7))

        name_entry = ctk.CTkEntry(
            body,
            height=42,
            placeholder_text="Enter preset name...",
            font=(FONT_UI, 13)
        )
        name_entry.pack(fill="x")
        name_entry.insert(0, preset_manager.next_preset_name())

        ctk.CTkLabel(
            body,
            text=explanation,
            font=(FONT_UI, 12),
            text_color=MUTED_COLOR,
            wraplength=520,
            justify="left"
        ).pack(anchor="w", pady=(14, 18))

        ctk.CTkLabel(
            body,
            text=(
                f"{sum(1 for value in states.values() if value)} addons will be enabled "
                f"out of {len(states)} installed addons."
            ),
            font=(FONT_UI, 12, "bold"),
            text_color=TEXT_COLOR
        ).pack(anchor="w", pady=(0, 18))

        buttons = ctk.CTkFrame(body, fg_color="transparent")
        buttons.pack(fill="x", side="bottom", pady=(12, 0))

        ctk.CTkButton(
            buttons,
            text="BACK",
            width=100,
            height=38,
            fg_color="#3B4148",
            hover_color="#515963",
            command=show_options
        ).pack(side="left")

        ctk.CTkButton(
            buttons,
            text="SAVE PRESET",
            width=140,
            height=38,
            fg_color=ACCENT_COLOR,
            hover_color="#2075AC",
            command=lambda: save_preset_from_window(name_entry, states)
        ).pack(side="right")

        name_entry.focus_set()
        name_entry.select_range(0, "end")

    def show_choose_addons():
        clear_body()

        ctk.CTkLabel(
            body,
            text="PRESET NAME",
            font=(FONT_UI, 12, "bold"),
            text_color=MUTED_COLOR
        ).pack(anchor="w", pady=(0, 7))

        name_entry = ctk.CTkEntry(
            body,
            height=40,
            placeholder_text="Enter preset name...",
            font=(FONT_UI, 13)
        )
        name_entry.pack(fill="x", pady=(0, 9))
        name_entry.insert(0, preset_manager.next_preset_name())

        ctk.CTkLabel(
            body,
            text="Checked addons will be enabled when this preset is applied. Unchecked addons will be disabled.",
            font=(FONT_UI, 11),
            text_color=MUTED_COLOR,
            wraplength=520,
            justify="left"
        ).pack(anchor="w", pady=(0, 10))

        picker = ctk.CTkScrollableFrame(
            body,
            fg_color=BG_COLOR,
            corner_radius=8
        )
        picker.pack(fill="both", expand=True)
        picker.grid_columnconfigure(0, weight=1)

        selected_variables = {}

        for index, addon in enumerate(installed_addons):
            addon_name = addon["name"]
            variable = tk.BooleanVar(
                master=window,
                value=addon["enabled"]
            )
            selected_variables[addon_name] = variable

            row = ctk.CTkFrame(
                picker,
                fg_color=PANEL_COLOR,
                corner_radius=7
            )
            row.grid(
                row=index,
                column=0,
                sticky="ew",
                padx=4,
                pady=3
            )
            row.grid_columnconfigure(0, weight=1)

            ctk.CTkLabel(
                row,
                text=addon_name,
                font=(FONT_UI, 12),
                text_color=TEXT_COLOR,
                anchor="w"
            ).grid(row=0, column=0, sticky="ew", padx=12, pady=9)

            ctk.CTkCheckBox(
                row,
                text="",
                variable=variable,
                onvalue=True,
                offvalue=False,
                checkbox_width=20,
                checkbox_height=20,
                checkmark_color="#FFFFFF",
                fg_color=ACCENT_COLOR,
                hover_color="#2075AC"
            ).grid(row=0, column=1, padx=12)

        buttons = ctk.CTkFrame(body, fg_color="transparent")
        buttons.pack(fill="x", pady=(12, 0))

        ctk.CTkButton(
            buttons,
            text="BACK",
            width=100,
            height=38,
            fg_color="#3B4148",
            hover_color="#515963",
            command=show_options
        ).pack(side="left")

        def save_selected():
            chosen_states = {
                addon_name: variable.get()
                for addon_name, variable in selected_variables.items()
            }
            save_preset_from_window(name_entry, chosen_states)

        ctk.CTkButton(
            buttons,
            text="SAVE PRESET",
            width=140,
            height=38,
            fg_color=ACCENT_COLOR,
            hover_color="#2075AC",
            command=save_selected
        ).pack(side="right")

    def save_current_configuration():
        current_states = {
            addon["name"]: addon["enabled"]
            for addon in installed_addons
        }
        show_name_screen(
            current_states,
            "This saves the currently active configuration from addonlist.txt. Unsaved changes on the ADDONS page are not included."
        )

    def show_options():
        clear_body()

        ctk.CTkLabel(
            body,
            text="How would you like to create your preset?",
            font=(FONT_UI, 15, "bold"),
            text_color=TEXT_COLOR
        ).pack(anchor="w", pady=(10, 18))

        ctk.CTkButton(
            body,
            text="SAVE CURRENT ACTIVE ADDONS TO PRESET",
            height=58,
            anchor="w",
            fg_color=PANEL_COLOR,
            hover_color="#343B43",
            font=(FONT_UI, 13, "bold"),
            command=save_current_configuration
        ).pack(fill="x", pady=7)

        ctk.CTkLabel(
            body,
            text="Create a preset from the configuration currently saved in addonlist.txt.",
            font=(FONT_UI, 11),
            text_color=MUTED_COLOR,
            wraplength=520,
            justify="left"
        ).pack(anchor="w", padx=5, pady=(0, 13))

        ctk.CTkButton(
            body,
            text="CHOOSE ADDONS TO SAVE INTO PRESET",
            height=58,
            anchor="w",
            fg_color=PANEL_COLOR,
            hover_color="#343B43",
            font=(FONT_UI, 13, "bold"),
            command=show_choose_addons
        ).pack(fill="x", pady=7)

        ctk.CTkLabel(
            body,
            text="Select which installed addons should be enabled by this preset. All other installed addons will be disabled when it is applied.",
            font=(FONT_UI, 11),
            text_color=MUTED_COLOR,
            wraplength=520,
            justify="left"
        ).pack(anchor="w", padx=5, pady=(0, 13))

    show_options()
    window.protocol("WM_DELETE_WINDOW", window.destroy)
    reveal_dialog(window)


# ============================================================
# SIDEBAR, LOGO AND MAIN CONTENT
# ============================================================

sidebar = ctk.CTkFrame(
    app,
    width=220,
    corner_radius=0,
    fg_color=SIDEBAR_COLOR
)
sidebar.grid(row=0, column=0, sticky="nsew")
sidebar.grid_propagate(False)

logo_frame = ctk.CTkFrame(
    sidebar,
    fg_color="transparent",
    height=175
)
logo_frame.pack(fill="x", padx=12, pady=(12, 0))
logo_frame.pack_propagate(False)

logo_ctk_image = None

if LOGO_PATH.is_file():
    logo_pil = Image.open(LOGO_PATH).convert("RGBA")

    logo_ctk_image = ctk.CTkImage(
        light_image=logo_pil,
        dark_image=logo_pil,
        size=(155, 155)
    )

    ctk.CTkLabel(
        logo_frame,
        text="",
        image=logo_ctk_image
    ).pack(expand=True)

else:
    ctk.CTkLabel(
        logo_frame,
        text="LAMBDA WARS",
        font=(FONT_DISPLAY, 19, "bold"),
        text_color=ACCENT_COLOR
    ).pack(expand=True)

sidebar_separator = ctk.CTkFrame(
    sidebar,
    height=2,
    fg_color="#383E45"
)
sidebar_separator.pack(fill="x", padx=15, pady=(5, 15))

content = ctk.CTkFrame(
    app,
    fg_color=BG_COLOR,
    corner_radius=0
)
content.grid(row=0, column=1, sticky="nsew")
content.grid_columnconfigure(0, weight=1)
content.grid_rowconfigure(1, weight=1)

# ============================================================
# NAVIGATION ICONS
# ============================================================

NAV_ICON_PATHS = {
    "home": get_asset("home.png", ASSETS_DIR),
    "addons": get_asset("addons.png", ASSETS_DIR),
    "presets": get_asset("presets.png", ASSETS_DIR)
}

nav_images = {}

for page, path in NAV_ICON_PATHS.items():
    try:
        if not path.is_file():
            print(f"Navigation icon not found: {path}")
            continue

        icon_pil = Image.open(path).convert("RGBA")
        icon_pil = icon_pil.crop((16, 16, 48, 48))

        nav_images[page] = ctk.CTkImage(
            light_image=icon_pil,
            dark_image=icon_pil,
            size=(24, 24)
        )

    except Exception as error:
        print(f"Could not load {page} icon: {error}")
            
def create_nav_button(text, page):
    button_options = {}

    if page in nav_images:
        button_options["image"] = nav_images[page]
        button_options["compound"] = "left"

    button = ctk.CTkButton(
        sidebar,
        text=text,
        height=42,
        anchor="w",
        fg_color="transparent",
        hover_color=PANEL_COLOR,
        text_color=TEXT_COLOR,
        font=(FONT_UI, 13),
        corner_radius=6,
        command=lambda: show_page(page),
        **button_options
    )

    nav_buttons[page] = button
    return button

home_button = create_nav_button("HOME", "home")
addons_button = create_nav_button("ADDONS", "addons")
presets_button = create_nav_button("PRESETS", "presets")
dp_button = create_nav_button("DISPEL PLASMERA", "dp")

home_button.pack(fill="x", padx=12, pady=3)
addons_button.pack(fill="x", padx=12, pady=3)
presets_button.pack(fill="x", padx=12, pady=3)
dp_button.pack(fill="x", padx=12, pady=3)

# ============================================================
# SIDEBAR AUTHOR
# ============================================================

STEAM_ID = "76561199079799580"
STEAM_PROFILE_URL = (
    f"https://steamcommunity.com/profiles/{STEAM_ID}/"
)

sidebar_bottom = ctk.CTkFrame(
    sidebar,
    fg_color="transparent"
)
sidebar_bottom.pack(
    side="bottom",
    fill="x",
    padx=15,
    pady=20
)

ctk.CTkFrame(
    sidebar_bottom,
    height=2,
    fg_color="#383E45"
).pack(fill="x", pady=(0, 12))

ctk.CTkLabel(
    sidebar_bottom,
    text="AUTHOR",
    font=(FONT_UI, 10, "bold"),
    text_color=MUTED_COLOR
).pack(anchor="w", pady=(0, 8))

author_row = ctk.CTkFrame(
    sidebar_bottom,
    fg_color="transparent"
)
author_row.pack(fill="x")

author_avatar = ctk.CTkLabel(
    author_row,
    text="",
    width=38,
    height=38,
    corner_radius=0,
    fg_color="transparent"
)
author_avatar.pack(side="left", padx=(0, 9))

author_name = ctk.CTkButton(
    author_row,
    text="PLλ5MΞR",
    anchor="w",
    fg_color="transparent",
    hover_color=PANEL_COLOR,
    text_color=ACCENT_COLOR,
    font=(FONT_UI, 12, "bold"),
    height=38,
    command=lambda: webbrowser.open(STEAM_PROFILE_URL)
)
author_name.pack(side="left", fill="x", expand=True)

ctk.CTkFrame(
    sidebar_bottom,
    height=2,
    fg_color="#383E45"
).pack(fill="x", pady=(12, 12))

ctk.CTkLabel(
    sidebar_bottom,
    text="DISCORD",
    font=(FONT_UI, 10, "bold"),
    text_color=MUTED_COLOR
).pack(anchor="w", pady=(0, 8))

discord_button = ctk.CTkButton(
    sidebar_bottom,
    text="JOIN SERVER",
    anchor="w",
    fg_color="transparent",
    hover_color=PANEL_COLOR,
    text_color=ACCENT_COLOR,
    font=(FONT_UI, 12, "bold"),
    height=34,
    command=open_discord_window
)
discord_button.pack(fill="x")

ctk.CTkFrame(
    sidebar_bottom,
    height=2,
    fg_color="#383E45"
).pack(fill="x", pady=(12, 12))

ctk.CTkLabel(
    sidebar_bottom,
    text="VERSION 1.0",
    text_color=MUTED_COLOR,
    font=(FONT_UI, 10)
).pack(anchor="w", pady=(12, 0))

# ============================================================
# STEAM AVATAR LOADER
# ============================================================

STEAM_AVATAR_PATH = get_asset("steam_avatar.png", ASSETS_DIR)

author_avatar_image = None

if STEAM_AVATAR_PATH.is_file():
    try:
        avatar_pil = Image.open(STEAM_AVATAR_PATH).convert("RGBA")

        size = min(avatar_pil.size)
        left = (avatar_pil.width - size) // 2
        top = (avatar_pil.height - size) // 2

        avatar_pil = avatar_pil.crop((
            left, top,
            left + size, top + size
        ))

        mask = Image.new("L", (size, size), 0)
        from PIL import ImageDraw
        draw = ImageDraw.Draw(mask)
        draw.ellipse((0, 0, size - 1, size - 1), fill=255)

        avatar_pil.putalpha(mask)

        author_avatar_image = ctk.CTkImage(
            light_image=avatar_pil,
            dark_image=avatar_pil,
            size=(38, 38)
        )

        author_avatar.configure(
            image=author_avatar_image,
            text=""
        )

    except Exception as error:
        print(f"Steam avatar loading failed: {error}")

# ============================================================
# TOP BAR
# ============================================================

topbar = ctk.CTkFrame(
    content,
    fg_color="transparent",
    height=300
)

topbar.grid(
    row=0,
    column=0,
    sticky="ew",
    padx=0,
    pady=(0, 10)
)

topbar.grid_propagate(False)
topbar.grid_columnconfigure(0, weight=1)
topbar.grid_rowconfigure(0, weight=1)

banner_label = ctk.CTkLabel(
    topbar,
    text="",
    fg_color="transparent"
)

banner_label.place(
    relx=0,
    rely=0,
    relwidth=1,
    relheight=1
)

banner_original = None
banner_ctk_image = None

if BANNER_PATH.is_file():
    try:
        banner_original = Image.open(BANNER_PATH).convert("RGBA")

        def resize_banner(event=None):
            global banner_ctk_image

            if banner_original is None:
                return

            width = topbar.winfo_width()
            height = topbar.winfo_height()

            if width < 2 or height < 2:
                return

            resized = ImageOps.contain(
                banner_original,
                (width, height),
                method=Image.Resampling.LANCZOS
            )

            banner_ctk_image = ctk.CTkImage(
                light_image=resized,
                dark_image=resized,
                size=resized.size
            )

            banner_label.configure(image=banner_ctk_image)

        topbar.bind("<Configure>", resize_banner)

    except Exception as error:
        print(f"Banner loading failed: {error}")

        banner_label.configure(
            text="LAMBDA WARS LAUNCHER",
            font=(FONT_DISPLAY, 25),
            text_color=ACCENT_COLOR
        )

else:
    banner_label.configure(
        text="LAMBDA WARS LAUNCHER",
        font=(FONT_DISPLAY, 25),
        text_color=ACCENT_COLOR
    )

fullscreen_button = ctk.CTkButton(
    topbar,
    text="FULLSCREEN",
    width=110,
    height=32,
    fg_color="#202328",
    hover_color=ACCENT_COLOR,
    command=toggle_fullscreen
)

fullscreen_button.place(
    relx=1.0,
    x=-15,
    y=15,
    anchor="ne"
)

# ============================================================
# PAGE VIEWPORT (INSTANT PAGE SWITCHING)
# ============================================================

pages_viewport = ctk.CTkFrame(
    content,
    fg_color="transparent",
    corner_radius=0
)
pages_viewport.grid(row=1, column=0, sticky="nsew")
pages_viewport.grid_rowconfigure(0, weight=1)
pages_viewport.grid_columnconfigure(0, weight=1)

home_page = ctk.CTkFrame(pages_viewport, fg_color="transparent")
addons_page = ctk.CTkFrame(pages_viewport, fg_color="transparent")
presets_page = ctk.CTkFrame(pages_viewport, fg_color="transparent")
dp_page = ctk.CTkFrame(pages_viewport, fg_color="transparent")

for page in (home_page, addons_page, presets_page, dp_page):
    page.grid(row=0, column=0, sticky="nsew")

page_frames.update({
    "home": home_page,
    "addons": addons_page,
    "presets": presets_page,
    "dp": dp_page
})


# ============================================================
# HOME PAGE
# ============================================================

home_page.grid_columnconfigure(0, weight=1)

ctk.CTkLabel(
    home_page,
    text="Home",
    font=(FONT_DISPLAY, 34),
    text_color=TEXT_COLOR
).grid(row=0, column=0, sticky="w", padx=35, pady=(35, 5))

ctk.CTkLabel(
    home_page,
    text="Your Lambda Wars installation is ready.",
    font=(FONT_UI, 14),
    text_color=MUTED_COLOR
).grid(row=1, column=0, sticky="w", padx=38)

game_panel = ctk.CTkFrame(
    home_page,
    fg_color=PANEL_COLOR,
    corner_radius=10
)
game_panel.grid(row=2, column=0, sticky="ew", padx=35, pady=35)
game_panel.grid_columnconfigure(0, weight=1)

game_status = ctk.CTkLabel(
    game_panel,
    text="CHECKING...",
    font=(FONT_UI, 15, "bold"),
    text_color=MUTED_COLOR
)
game_status.grid(row=0, column=0, sticky="w", padx=20, pady=(20, 5))

game_location = ctk.CTkLabel(
    game_panel,
    text="",
    font=(FONT_UI, 11),
    text_color=MUTED_COLOR,
    wraplength=750
)
game_location.grid(row=1, column=0, sticky="w", padx=20, pady=(0, 20))

ctk.CTkButton(
    game_panel,
    text="REFRESH",
    width=100,
    height=32,
    fg_color="#3B4148",
    hover_color="#515963",
    command=refresh_game_status
).grid(row=0, column=1, rowspan=2, padx=20)

launch_button = ctk.CTkButton(
    home_page,
    text="▶   LAUNCH GAME",
    height=55,
    width=260,
    corner_radius=8,
    fg_color=ACCENT_COLOR,
    hover_color="#2075AC",
    font=(FONT_UI, 16, "bold"),
    command=start_game
)
launch_button.grid(row=3, column=0, sticky="w", padx=35)

launch_status = ctk.CTkLabel(
    home_page,
    text="",
    font=(FONT_UI, 12),
    text_color=MUTED_COLOR
)
launch_status.grid(row=4, column=0, sticky="w", padx=38, pady=12)
refresh_game_button()

# ============================================================
# ADDONS PAGE
# ============================================================

addons_page.grid_columnconfigure(0, weight=1)
addons_page.grid_rowconfigure(3, weight=1)

addons_header = ctk.CTkFrame(addons_page, fg_color="transparent")
addons_header.grid(row=0, column=0, sticky="ew", padx=35, pady=(25, 15))
addons_header.grid_columnconfigure(0, weight=1)

ctk.CTkLabel(
    addons_header,
    text="ADDON MANAGER",
    font=(FONT_DISPLAY, 27),
    text_color=TEXT_COLOR
).grid(row=0, column=0, sticky="w")

ctk.CTkLabel(
    addons_header,
    text="Manage your installed VPK addons.",
    font=(FONT_UI, 13),
    text_color=MUTED_COLOR
).grid(row=1, column=0, sticky="w", pady=(4, 0))

addon_controls = ctk.CTkFrame(addons_header, fg_color="transparent")
addon_controls.grid(row=0, column=1, rowspan=2, sticky="e")

ctk.CTkButton(
    addon_controls,
    text="REFRESH",
    width=100,
    height=34,
    fg_color="#3B4148",
    hover_color="#515963",
    command=load_addons
).pack(side="left", padx=(0, 8))

ctk.CTkButton(
    addon_controls,
    text="SAVE CHANGES",
    width=125,
    height=34,
    fg_color=ACCENT_COLOR,
    hover_color="#2075AC",
    command=save_addon_changes
).pack(side="left")

addon_search = ctk.CTkEntry(
    addons_page,
    height=42,
    corner_radius=8,
    border_width=1,
    border_color="#3B4148",
    fg_color=PANEL_COLOR,
    text_color=TEXT_COLOR,
    placeholder_text="Search by name. Example: addon.vpk",
    font=(FONT_UI, 13)
)
addon_search.grid(row=1, column=0, sticky="ew", padx=35, pady=(0, 15))
addon_search.bind("<KeyRelease>", filter_addons)

addon_summary = ctk.CTkLabel(
    addons_page,
    text="TOTAL: 0",
    font=(FONT_UI, 12, "bold"),
    text_color=MUTED_COLOR
)
addon_summary.grid(row=2, column=0, sticky="w", padx=35, pady=(0, 8))

addon_list_container = ctk.CTkFrame(
    addons_page,
    fg_color=BG_COLOR,
    corner_radius=10
)
addon_list_container.grid(
    row=3,
    column=0,
    sticky="nsew",
    padx=30,
    pady=5
)
addon_list_container.grid_columnconfigure(0, weight=1)
addon_list_container.grid_rowconfigure(0, weight=1)

addon_list_frame = ctk.CTkScrollableFrame(
    addon_list_container,
    fg_color=BG_COLOR,
    corner_radius=10
)
addon_list_frame.grid(row=0, column=0, sticky="nsew")
addon_list_frame.grid_columnconfigure(0, weight=1)

addon_loading_cover = ctk.CTkFrame(
    addon_list_container,
    fg_color=BG_COLOR,
    corner_radius=10
)

addon_loading_content = ctk.CTkFrame(
    addon_loading_cover,
    fg_color="transparent"
)
addon_loading_content.place(relx=0.5, rely=0.5, anchor="center")

ctk.CTkLabel(
    addon_loading_content,
    text="PREPARING ADDON LIST...",
    font=(FONT_UI, 13, "bold"),
    text_color=MUTED_COLOR
).pack(padx=30, pady=(18, 8))


addon_save_status = ctk.CTkLabel(
    addons_page,
    text="Changes are not saved until you press SAVE CHANGES.",
    font=(FONT_UI, 11),
    text_color=MUTED_COLOR
)
addon_save_status.grid(row=4, column=0, sticky="w", padx=35, pady=(10, 18))


# ============================================================
# PRESETS PAGE
# ============================================================

presets_page.grid_columnconfigure(0, weight=1)
presets_page.grid_rowconfigure(1, weight=1)

presets_header = ctk.CTkFrame(presets_page, fg_color="transparent")
presets_header.grid(row=0, column=0, sticky="ew", padx=35, pady=(25, 15))
presets_header.grid_columnconfigure(0, weight=1)

ctk.CTkLabel(
    presets_header,
    text="PRESET MANAGER",
    font=(FONT_DISPLAY, 27),
    text_color=TEXT_COLOR
).grid(row=0, column=0, sticky="w")

ctk.CTkLabel(
    presets_header,
    text="Save and switch between addon configurations.",
    font=(FONT_UI, 13),
    text_color=MUTED_COLOR
).grid(row=1, column=0, sticky="w", pady=(4, 0))

ctk.CTkButton(
    presets_header,
    text="＋  NEW PRESET",
    width=145,
    height=38,
    fg_color=ACCENT_COLOR,
    hover_color="#2075AC",
    font=(FONT_UI, 12, "bold"),
    command=open_new_preset_window
).grid(row=0, column=1, rowspan=2, sticky="e")

preset_list_container = ctk.CTkFrame(
    presets_page,
    fg_color=BG_COLOR,
    corner_radius=10
)
preset_list_container.grid(
    row=1,
    column=0,
    sticky="nsew",
    padx=30,
    pady=5
)
preset_list_container.grid_columnconfigure(0, weight=1)
preset_list_container.grid_rowconfigure(0, weight=1)

preset_list_frame = ctk.CTkScrollableFrame(
    preset_list_container,
    fg_color=BG_COLOR,
    corner_radius=10
)
preset_list_frame.grid(row=0, column=0, sticky="nsew")
preset_list_frame.grid_columnconfigure(0, weight=1)

preset_loading_cover = ctk.CTkFrame(
    preset_list_container,
    fg_color=BG_COLOR,
    corner_radius=10
)

preset_loading_content = ctk.CTkFrame(
    preset_loading_cover,
    fg_color="transparent"
)
preset_loading_content.place(relx=0.5, rely=0.5, anchor="center")

ctk.CTkLabel(
    preset_loading_content,
    text="LOADING PRESETS...",
    font=(FONT_UI, 13, "bold"),
    text_color=MUTED_COLOR
).pack(padx=30, pady=(18, 8))


preset_status = ctk.CTkLabel(
    presets_page,
    text="",
    font=(FONT_UI, 11),
    text_color=MUTED_COLOR
)
preset_status.grid(row=2, column=0, sticky="w", padx=35, pady=(10, 18))

# ============================================================
# DISPEL PLASMERA PAGE
# ============================================================

dp_page.grid_columnconfigure(0, weight=1)
dp_page.grid_rowconfigure(2, weight=2)
dp_page.grid_rowconfigure(3, weight=1)

dp_banner_frame = ctk.CTkFrame(
    dp_page,
    fg_color="#202328",
    corner_radius=12,
    height=125
)
dp_banner_frame.grid(
    row=0,
    column=0,
    sticky="ew",
    padx=15,
    pady=(10, 5)
)
dp_banner_frame.grid_propagate(False)

if DP_BANNER_PATH.exists():
    try:
        banner_image = Image.open(DP_BANNER_PATH).convert("RGBA")
        banner_image.thumbnail((1400, 115), Image.Resampling.LANCZOS)

        dp_banner_image = ctk.CTkImage(
            light_image=banner_image,
            dark_image=banner_image,
            size=banner_image.size
        )

        ctk.CTkLabel(
            dp_banner_frame,
            text="",
            image=dp_banner_image
        ).pack(expand=True)

    except Exception as error:
        print(f"Could not load DP banner: {error}")

        ctk.CTkLabel(
            dp_banner_frame,
            text="DISPEL PLASMERA",
            font=("Russo One", 28)
        ).pack(expand=True)

else:
    ctk.CTkLabel(
        dp_banner_frame,
        text="DISPEL PLASMERA",
        font=("Russo One", 28)
    ).pack(expand=True)

dp_info_frame = ctk.CTkFrame(
    dp_page,
    fg_color="transparent"
)
dp_info_frame.grid(
    row=1,
    column=0,
    sticky="ew",
    padx=20,
    pady=12
)

dp_info_frame.grid_columnconfigure(0, weight=1)
dp_info_frame.grid_columnconfigure(1, weight=1)

dp_details_frame = ctk.CTkFrame(
    dp_info_frame,
    fg_color="transparent"
)
dp_details_frame.grid(
    row=0,
    column=0,
    sticky="w"
)

dp_filename = ctk.CTkLabel(
    dp_details_frame,
    text="Searching for addon...",
    font=("Russo One", 18),
    anchor="w"
)
dp_filename.pack(anchor="w", pady=(0, 4))

dp_author = ctk.CTkLabel(
    dp_details_frame,
    text="Author: PLλ5MΞR",
    font=("Exo 2", 14),
    text_color="#AEB5BD"
)
dp_author.pack(anchor="w", pady=2)

dp_version = ctk.CTkLabel(
    dp_details_frame,
    text="Version: ...",
    font=("Exo 2", 14),
    text_color="#AEB5BD"
)
dp_version.pack(anchor="w", pady=2)

dp_download_button = ctk.CTkButton(
    dp_info_frame,
    text="DOWNLOAD",
    height=48,
    width=190,
    fg_color="#248B4B",
    hover_color="#1D713D",
    font=("Russo One", 17),
    command=download_dp_addon
)
dp_download_button.grid(
    row=0,
    column=1,
    sticky="e",
    padx=10
)

dp_description_card = ctk.CTkFrame(
    dp_page,
    fg_color="#272B30",
    corner_radius=12
)
dp_description_card.grid(
    row=2,
    column=0,
    sticky="nsew",
    padx=15,
    pady=5
)

dp_description_card.grid_columnconfigure(0, weight=1)
dp_description_card.grid_rowconfigure(1, weight=1)

ctk.CTkLabel(
    dp_description_card,
    text="Description",
    font=("Russo One", 19),
    anchor="w"
).grid(
    row=0,
    column=0,
    sticky="ew",
    padx=15,
    pady=(12, 5)
)

dp_description = ctk.CTkTextbox(
    dp_description_card,
    wrap="word",
    font=("Exo 2", 14),
    fg_color="#272B30",
    border_width=0
)
dp_description.grid(
    row=1,
    column=0,
    sticky="nsew",
    padx=10,
    pady=(0, 10)
)
dp_description.configure(state="disabled")

dp_changelog_card = ctk.CTkFrame(
    dp_page,
    fg_color="#272B30",
    corner_radius=12
)
dp_changelog_card.grid(
    row=3,
    column=0,
    sticky="nsew",
    padx=15,
    pady=(5, 15)
)

dp_changelog_card.grid_columnconfigure(0, weight=1)
dp_changelog_card.grid_rowconfigure(1, weight=1)

ctk.CTkLabel(
    dp_changelog_card,
    text="Changelog",
    font=("Russo One", 19),
    anchor="w"
).grid(
    row=0,
    column=0,
    sticky="ew",
    padx=15,
    pady=(12, 5)
)

dp_changelog = ctk.CTkTextbox(
    dp_changelog_card,
    wrap="word",
    font=("Exo 2", 13),
    fg_color="#272B30",
    border_width=0
)
dp_changelog.grid(
    row=1,
    column=0,
    sticky="nsew",
    padx=10,
    pady=(0, 10)
)
dp_changelog.configure(state="disabled")

# ============================================================
# INITIALIZE
# ============================================================

refresh_game_status()
show_page("home")

app.mainloop()
