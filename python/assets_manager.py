import os
import ctypes
import urllib.request
from pathlib import Path

BASE_URL = (
    "https://raw.githubusercontent.com/"
    "mrplassmer/dp/assets/LWLauncherAssets"
)

ASSET_VERSION = "1"

LOCAL_APP_DATA = Path(
    os.getenv("LOCALAPPDATA", Path.home() / "AppData" / "Local")
)

CACHE_DIR = LOCAL_APP_DATA / "LambdaWarsLauncher" / "assets"
VERSION_FILE = CACHE_DIR / "version.txt"

ASSET_FILES = [
    "logo.png",
    "logo.ico",
    "banner.png",
    "dpbanner.png",
    "steam_avatar.png",
    "home.png",
    "addons.png",
    "presets.png",
    "fonts/Exo2-Bold.ttf",
    "fonts/Exo2-Medium.ttf",
    "fonts/Exo2-Regular.ttf",
    "fonts/Exo2-SemiBold.ttf",
    "fonts/RussoOne-Regular.ttf",
]


def download_asset(relative_path):

    destination = CACHE_DIR / relative_path
    destination.parent.mkdir(parents=True, exist_ok=True)

    url = f"{BASE_URL}/{relative_path}"

    try:
        request = urllib.request.Request(
            url,
            headers={"User-Agent": "LambdaWarsLauncher"}
        )

        with urllib.request.urlopen(request, timeout=8) as response:
            data = response.read()

        temporary_path = destination.with_suffix(
            destination.suffix + ".tmp"
        )

        temporary_path.write_bytes(data)
        temporary_path.replace(destination)

        print(f"Downloaded asset: {relative_path}")
        return True

    except Exception as error:
        print(f"Asset download failed ({relative_path}): {error}")
        return False

def ensure_assets(fallback_dir=None):

    CACHE_DIR.mkdir(parents=True, exist_ok=True)

    try:
        current_version = VERSION_FILE.read_text(encoding="utf-8").strip()
    except OSError:
        current_version = ""

    update_required = current_version != ASSET_VERSION
    downloads_successful = True

    for relative_path in ASSET_FILES:
        cached_file = CACHE_DIR / relative_path

        if update_required or not cached_file.is_file():
            if not download_asset(relative_path):
                downloads_successful = False

    all_cached = all(
        (CACHE_DIR / relative_path).is_file()
        for relative_path in ASSET_FILES
    )

    if all_cached and downloads_successful:
        VERSION_FILE.write_text(ASSET_VERSION, encoding="utf-8")

def get_asset(relative_path, fallback_dir=None):

    cached_file = CACHE_DIR / relative_path

    if cached_file.is_file():
        return cached_file

    if fallback_dir is not None:
        local_file = fallback_dir / relative_path

        if local_file.is_file():
            return local_file

    return cached_file

def register_fonts():

    if os.name != "nt":
        return

    import winreg

    gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
    user32 = ctypes.WinDLL("user32", use_last_error=True)

    add_font = gdi32.AddFontResourceExW
    add_font.argtypes = [
        ctypes.c_wchar_p,
        ctypes.c_uint,
        ctypes.c_void_p
    ]
    add_font.restype = ctypes.c_int

    font_files = [
        "fonts/Exo2-Regular.ttf",
        "fonts/Exo2-Medium.ttf",
        "fonts/Exo2-SemiBold.ttf",
        "fonts/Exo2-Bold.ttf",
        "fonts/RussoOne-Regular.ttf",
    ]

    installed_fonts = set()

    registry_paths = [
        (winreg.HKEY_LOCAL_MACHINE,
         r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts"),
        (winreg.HKEY_CURRENT_USER,
         r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts"),
    ]

    for root, registry_path in registry_paths:
        try:
            with winreg.OpenKey(root, registry_path) as key:
                for index in range(winreg.QueryInfoKey(key)[1]):
                    try:
                        _, value, _ = winreg.EnumValue(key, index)
                        installed_fonts.add(
                            os.path.basename(value).casefold()
                        )
                    except OSError:
                        continue
        except OSError:
            continue

    registered = 0
    skipped = 0

    for relative_path in font_files:
        font_path = CACHE_DIR / relative_path

        if not font_path.is_file():
            continue

        filename = font_path.name.casefold()

        if filename in installed_fonts:
            print(f"Font already installed: {font_path.name}")
            skipped += 1
            continue

        result = add_font(str(font_path), 0x10, None)

        if result:
            registered += 1
            print(f"Registered font: {font_path.name}")
        else:
            print(f"Could not register font: {font_path.name}")

    if registered:
        HWND_BROADCAST = 0xFFFF
        WM_FONTCHANGE = 0x001D

        user32.SendMessageW(
            HWND_BROADCAST,
            WM_FONTCHANGE,
            0,
            0
        )

    print(
        f"Fonts registered: {registered} | "
        f"Already installed: {skipped}"
    )
