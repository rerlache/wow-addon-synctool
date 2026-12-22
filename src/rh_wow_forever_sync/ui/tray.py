"""RH - WoW Forever Tools: Sync Client Windows tray entry point."""

import argparse
import base64
import importlib.metadata
import importlib.resources
import json
import logging
import os
import queue
import sqlite3
import sys
import threading
import time
import tkinter as tk
import uuid
import webbrowser
import zipfile
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import pystray
from PIL import Image, ImageDraw

from ..addons.sagalog.reader import read_saved
from ..core import game_launcher, updater
from ..core.logging import configure_logging, open_log_folder, redact
from ..core.settings import SettingsError, load_settings, merge_settings
from ..core.synchronization.engine import GUID, Api, ApiError, Engine, Store, SyncError, atomic_write
from ..core.wow.accounts import list_wow_accounts, select_wow_account
from ..utils.i18n import get_language, set_language, t
from ..utils.windows import Instance, protect
from ..version import __version__ as VERSION
from .theme import ACCENT_GOLD, BG_PRIMARY, BG_SECONDARY, BORDER_COLOR, TEXT_PRIMARY, TEXT_SECONDARY

LOGGER = logging.getLogger("RHWoWSync")


def device_revoked(error: ApiError) -> bool:
    return error.status == 401 and error.code == "DEVICE_REVOKED"


def probe_device(api: Api) -> None:
    try:
        api.call("GET", "characters")
    except ApiError as error:
        if device_revoked(error):
            raise
        LOGGER.warning("Device status check failed: %s", error)
    except (SyncError, ValueError) as error:
        LOGGER.warning("Device status check failed: %s", error)


def storage_directory(directory: Path, config: dict) -> Path:
    device = config.get("storage_device")
    if device is None:
        return directory
    if not isinstance(device, str) or not GUID.fullmatch(device) or device != config.get("device"):
        raise SyncError("Invalid device storage binding")
    path = directory / "devices" / device
    path.mkdir(parents=True, exist_ok=True)
    return path


# Asset paths will be resolved at runtime when needed
_ASSETS_PATH = None


def _get_assets_path() -> Path:
    """Get assets path, handling both dev and PyInstaller-packaged scenarios."""
    global _ASSETS_PATH
    if _ASSETS_PATH is not None:
        return _ASSETS_PATH

    # First try to find assets in the development repo structure
    assets_path = Path(__file__).resolve().parent.parent.parent.parent / "assets"
    if assets_path.exists():
        _ASSETS_PATH = assets_path
        return assets_path

    # Fallback for PyInstaller: assets are in the bundle's temporary directory
    if getattr(sys, "frozen", False):
        # PyInstaller extracts to a temporary directory stored in _MEIPASS
        if hasattr(sys, "_MEIPASS"):
            base_path = Path(sys._MEIPASS) / "assets"
            if base_path.exists():
                _ASSETS_PATH = base_path
                return base_path

    # Last resort: assets might be in current directory
    cwd_assets = Path.cwd() / "assets"
    if cwd_assets.exists():
        _ASSETS_PATH = cwd_assets
        return cwd_assets

    raise RuntimeError(
        "Assets directory not found "
        f"(frozen={getattr(sys, 'frozen', False)}, "
        f"_MEIPASS={getattr(sys, '_MEIPASS', 'N/A')})"
    )


def _get_icon_path() -> Path:
    return _get_assets_path() / "RHWoWFToolsLogo-Compact.png"


def _get_window_icon_path() -> Path:
    return _get_assets_path() / "RHWoWFToolsLogo-Compact.ico"


def _get_header_logo_path() -> Path:
    return _get_assets_path() / "RHWoWFToolsLogo-Header.png"


def validate_addon_folder(forever_folder: Path, addon_slugs: list = None, wow_account: str | None = None) -> dict:
    """Find .toc, .lua SavedVariables, and inbox from a _forever_ addon structure.

    Args:
        forever_folder: Path to _forever_ folder
        addon_slugs: List of addon identifiers (e.g., ['sagalog', 'xpgoldtracker'])

    Returns:
        Dict with addon_slug as key and (saved, toc, inbox) tuple as value
    """
    forever_folder = forever_folder.resolve(strict=True)

    if not forever_folder.is_dir() or forever_folder.name != "_forever_":
        raise SyncError(t("err_select_folder"))

    if not addon_slugs:
        addon_slugs = []

    # Find all .toc files
    addons_path = forever_folder / "Interface" / "addons"
    if not addons_path.exists():
        raise SyncError(t("err_folder_validation", "Interface\\addons folder not found in _forever_"))

    all_toc_files = list(addons_path.glob("*/*.toc"))
    if not all_toc_files:
        raise SyncError(t("err_no_addon"))

    # Find SavedVariables folder
    account_path = select_wow_account(forever_folder, wow_account)

    result = {}

    # For each selected addon, find its files
    for addon_slug in addon_slugs:
        # Find matching .toc file
        toc = None
        for toc_file in all_toc_files:
            addon_name = toc_file.stem
            # Check if this matches the expected addon name pattern
            if addon_slug == "sagalog" and addon_name.lower() == "sagalog":
                toc = toc_file
                break
            elif addon_slug == "xpgoldtracker" and addon_name.lower() == "xpgoldtracker":
                toc = toc_file
                break

        if not toc:
            raise SyncError(t("err_folder_validation", f"Addon '{addon_slug}' .toc file not found"))

        addon_name = toc.stem
        addon_folder = toc.parent

        # Only validate sync files for SagaLog (not needed for XPGoldTracker)
        if addon_slug != "xpgoldtracker":
            lines = toc.read_text(encoding="utf-8-sig").splitlines()
            if "Core\\SyncInbox.lua" not in lines or "Core\\Sync.lua" not in lines:
                raise SyncError(
                    t(
                        "err_folder_validation",
                        "Install the sync-enabled addon version, fully restart WoW, then /reload",
                    )
                )

        # Find SavedVariables for this addon
        saved = account_path / "SavedVariables" / f"{addon_name}.lua"
        if not saved.is_file():
            raise SyncError(t("err_folder_validation", f"SavedVariables '{addon_name}.lua' not found"))

        # Inbox is optional (only required for SagaLog)
        inbox = None
        if addon_slug != "xpgoldtracker":
            inbox = addon_folder / "Core" / "SyncInbox.lua"
            if not inbox.exists():
                raise SyncError(t("err_folder_validation", "Inbox not found in Core directory"))

        result[addon_slug] = (saved, toc, inbox)

    return result


def find_addon_files(
    forever_folder: Path, addon_slug: str, wow_account: str | None = None
) -> tuple[Path, Path, Path | None] | None:
    """Find addon files by slug in the _forever_ folder.

    Returns:
        Tuple of (saved_vars_path, toc_path, inbox_path) or None if not found
        For XPGoldTracker, inbox_path will be None (not needed)
    """
    try:
        addons_path = forever_folder / "Interface" / "AddOns"
        if not addons_path.exists():
            return None

        # Find addon folder matching the slug
        addon_folder = None
        for folder in addons_path.iterdir():
            if folder.is_dir() and folder.name.lower() == addon_slug.lower():
                addon_folder = folder
                break

        if not addon_folder:
            return None

        # Find .toc file
        toc_files = list(addon_folder.glob("*.toc"))
        if not toc_files:
            return None

        toc = toc_files[0]
        addon_name = toc.stem

        # Find SavedVariables
        account_path = select_wow_account(forever_folder, wow_account)
        saved = account_path / "SavedVariables" / f"{addon_name}.lua"
        if not saved.is_file():
            return None

        # Find inbox (optional, only for SagaLog)
        inbox = addon_folder / "Core" / "SyncInbox.lua" if addon_slug == "sagalog" else None

        return saved, toc, inbox
    except OSError:
        return None


def fetch_available_addons(api_base: str) -> list[dict]:
    """Fetch available addons from the API.

    Returns:
        List of dicts with 'id', 'slug', 'name', 'sync' keys
    """
    try:
        import json
        import urllib.error
        import urllib.request

        url = api_base.rstrip("/") + "/addons"
        request = urllib.request.Request(
            url, method="GET", headers={"Accept": "application/json", "User-Agent": "RHWoWSyncCompanion/1.0"}
        )
        with urllib.request.urlopen(request, timeout=5) as response:
            data = json.loads(response.read(1024 * 1024))
        return data.get("addons", []) if isinstance(data, dict) else []
    except (Exception,):
        return []


def icon_image(color: str) -> Image.Image:
    with Image.open(_get_icon_path()) as source:
        image = source.convert("RGBA").resize((64, 64), Image.Resampling.LANCZOS)
    # Apply a subtle status indicator overlay
    draw = ImageDraw.Draw(image)
    draw.ellipse((41, 41, 62, 62), fill=color, outline="white", width=2)
    return image


class Application:
    def __init__(self, root: tk.Tk, directory: Path):
        self.root, self.directory = root, directory
        self.events: queue.Queue = queue.Queue()
        self.stop, self.wake, self.paused = threading.Event(), threading.Event(), threading.Event()
        self.worker: threading.Thread | None = None
        self.window: tk.Toplevel | None = None
        self.queue_window: tk.Toplevel | None = None
        self.queue_close_check = None
        self.maintenance = False
        self.needs_pairing = False
        self.latest_release = None
        self.update_status = "Not checked"
        self.update_busy = False
        self.pending_update: Path | None = None
        self._update_controls = []
        root.iconbitmap(default=str(_get_window_icon_path()))

        self.config_path = directory / "config.json"
        self.config = json.loads(self.config_path.read_text(encoding="utf-8")) if self.config_path.exists() else None
        try:
            self.settings = load_settings(self.config)
        except SettingsError as error:
            LOGGER.warning("Ignoring invalid application settings: %s", error)
            self.settings = load_settings(None)

        # Load language from config BEFORE creating UI strings
        if self.config and "language" in self.config:
            set_language(self.config["language"])

        # Now create status with correct language
        self.status = tk.StringVar(value=t("status_not_configured"))
        self.last_notice = ""
        self.icon = pystray.Icon(
            "RHWoWSync",
            icon_image("#d7ba78"),
            t("app_title"),
            menu=pystray.Menu(
                pystray.MenuItem(t("menu_show"), lambda: self.events.put(("show", None)), default=True),
                pystray.MenuItem("Settings", lambda: self.events.put(("settings", None))),
                pystray.MenuItem("Sync Now", lambda: self.wake.set()),
                pystray.MenuItem(t("menu_pause"), lambda: self.events.put(("pause", None))),
                pystray.MenuItem(t("menu_exit"), lambda: self.events.put(("quit", None))),
            ),
        )
        self.icon.run_detached()
        root.after(200, self.pump)
        if self.config:
            self.start()
            if not self.settings["general"]["start_minimized"]:
                root.after(500, self.show)
            if self.settings["updates"]["auto_check"]:
                self.check_for_updates()
            if self.settings["game_launcher"]["auto_launch"]:
                delay = self.settings["game_launcher"]["launch_delay_seconds"]
                threading.Timer(delay, lambda: self._launch_game_now()).start()
        else:
            self.show()

    def show(self) -> None:
        if self.window and self.window.winfo_exists():
            self.window.deiconify()
            self.window.lift()
            return
        window = self.window = tk.Toplevel(self.root)
        window.iconbitmap(str(_get_window_icon_path()))
        window.title(t("config_title") + " " + VERSION)
        window.geometry("760x700")
        window.protocol("WM_DELETE_WINDOW", window.withdraw)

        # Apply dark theme to window
        window.configure(bg=BG_PRIMARY)

        # Add header with logo on dark background
        header = tk.Frame(window, bg=BG_PRIMARY, height=80)
        header.pack(fill="x", padx=0, pady=0)
        header.pack_propagate(False)

        try:
            from PIL import ImageTk

            logo_img = Image.open(_get_header_logo_path())
            # Scale the logo to fit nicely (about 60 pixels high)
            logo_img.thumbnail((450, 60), Image.Resampling.LANCZOS)
            logo_photo = ImageTk.PhotoImage(logo_img)
            logo_label = tk.Label(header, image=logo_photo, bg=BG_PRIMARY)
            logo_label.image = logo_photo  # Keep a reference
            logo_label.pack(anchor="w", padx=16, pady=12)
        except Exception:
            # Fallback if logo can't be loaded
            fallback_label = tk.Label(
                header, text=t("app_title"), font=("Arial", 14, "bold"), fg=ACCENT_GOLD, bg=BG_PRIMARY
            )
            fallback_label.pack(anchor="w", padx=16, pady=12)

        # Separator line
        separator = tk.Frame(window, bg=BORDER_COLOR, height=1)
        separator.pack(fill="x")

        # Main content area
        panel = tk.Frame(window, bg=BG_PRIMARY)
        panel.pack(fill="both", expand=True, padx=16, pady=16)

        # Status label
        status_label = tk.Label(
            panel, textvariable=self.status, wraplength=700, fg=TEXT_PRIMARY, bg=BG_PRIMARY, font=("Arial", 10)
        )
        status_label.pack(anchor="w", pady=(0, 12))

        if self.config and not getattr(self, "needs_pairing", False):
            # Support both old and new config formats
            if "addons" in self.config:
                addon_configs = self.config["addons"]
                selected_addons = self.config.get("selected_addons", list(addon_configs.keys()))
                # Build SavedVariables display
                saved_vars_text = "\n".join(
                    [f"- {addon}: {cfg['saved']}" for addon, cfg in addon_configs.items() if addon in selected_addons]
                )
            else:
                # Old format
                addon_name = Path(self.config["saved"]).stem
                selected_addons = self.config.get("selected_addons", [addon_name])
                saved_vars_text = self.config["saved"]

            connection = self.config["connection"]
            tk.Label(
                panel, text=t("connection_title"), fg=ACCENT_GOLD, bg=BG_PRIMARY, font=("Arial", 11, "bold")
            ).pack(anchor="w", pady=(0, 4))
            tk.Label(
                panel,
                text=t("connection_help"),
                wraplength=700,
                justify="left",
                fg=TEXT_SECONDARY,
                bg=BG_PRIMARY,
                font=("Arial", 9),
            ).pack(anchor="w", pady=(0, 6))

            def copyable_row(label: str, value: str) -> None:
                row = tk.Frame(panel, bg=BG_PRIMARY)
                row.pack(fill="x", pady=(0, 4))
                tk.Label(
                    row, text=label, width=15, anchor="w", fg=TEXT_PRIMARY, bg=BG_PRIMARY, font=("Arial", 9, "bold")
                ).pack(side="left")

                def copy_value() -> None:
                    window.clipboard_clear()
                    window.clipboard_append(value)

                tk.Button(
                    row,
                    text=t("btn_copy"),
                    command=copy_value,
                    bg=BORDER_COLOR,
                    fg=TEXT_PRIMARY,
                    font=("Arial", 9),
                    relief="flat",
                    padx=8,
                    cursor="hand2",
                ).pack(side="right", padx=(8, 0))
                entry = tk.Entry(
                    row,
                    readonlybackground=BG_SECONDARY,
                    fg=TEXT_PRIMARY,
                    font=("Arial", 10),
                    relief="flat",
                    exportselection=False,
                )
                entry.insert(0, value)
                entry.configure(state="readonly")
                entry.pack(side="left", fill="x", expand=True)

            copyable_row(t("connection_id"), connection)
            copyable_row("SagaLog", f"/sagalogsync {connection}")
            copyable_row("XPGoldTracker", f"/xgtsync {connection}")
            tk.Label(
                panel,
                text=t("connection_steps"),
                wraplength=700,
                justify="left",
                fg=TEXT_PRIMARY,
                bg=BG_PRIMARY,
                font=("Arial", 9),
            ).pack(anchor="w", pady=(2, 8))

            addons_text = ", ".join(selected_addons) if selected_addons else "Unknown"
            text = (
                f"API: {self.config['api']}\nAddon: {addons_text}\nSavedVariables:\n{saved_vars_text}\n\n"
                f"{t('label_web_import')}.\n\n"
                f"{t('status_synced')}: {t('status_waiting')}/{t('status_paused')}. {t('status_error')}.\n"
                f"{t('label_check_frequency')}\n"
                f"{t('label_no_direct_save')}\n\n"
                f"{t('label_disable')}: {t('label_disable_instruction')} {t('label_exit_tool')}\n"
                f"{t('label_revoke')}\n\n"
                f"{t('label_config_location')}: {self.directory}"
            )
            box = tk.Text(
                panel,
                height=14,
                wrap="word",
                bg=BG_SECONDARY,
                fg=TEXT_SECONDARY,
                font=("Arial", 9),
                relief="flat",
                borderwidth=1,
                insertbackground=ACCENT_GOLD,
            )
            box.insert("1.0", text)
            box.configure(state="disabled")

            # Language selection and Sync button row
            button_frame = tk.Frame(panel, bg=BG_PRIMARY)
            button_frame.pack(side="bottom", fill="x", pady=(0, 12))
            box.pack(fill="both", expand=True, pady=(0, 12))

            # Language selector
            language_frame = tk.Frame(button_frame, bg=BG_PRIMARY)
            language_frame.pack(fill="x", pady=(0, 4))
            lang_label = tk.Label(
                language_frame,
                text=t("config_language") + ":",
                fg=ACCENT_GOLD,
                bg=BG_PRIMARY,
                font=("Arial", 9, "bold"),
            )
            lang_label.pack(side="left", padx=(0, 8))

            lang_var = tk.StringVar(value=get_language())

            def change_language(lang):
                set_language(lang)
                if self.config:
                    self.config["language"] = lang
                    atomic_write(self.config_path, json.dumps(self.config, ensure_ascii=True, indent=2))
                window.destroy()
                self.show()

            for lang_code, lang_name in [("de", "Deutsch"), ("en", "English")]:
                lang_radio = tk.Radiobutton(
                    language_frame,
                    text=lang_name,
                    variable=lang_var,
                    value=lang_code,
                    fg=TEXT_PRIMARY,
                    bg=BG_PRIMARY,
                    selectcolor=BG_SECONDARY,
                    activebackground=BG_PRIMARY,
                    activeforeground=ACCENT_GOLD,
                    font=("Arial", 9),
                    command=lambda lang=lang_code: change_language(lang),
                )
                lang_radio.pack(side="left", padx=(0, 16))

            # Sync button with website styling
            actions = tk.Frame(button_frame, bg=BG_PRIMARY)
            actions.pack(fill="x")
            sync_btn = tk.Button(
                actions,
                text=t("btn_sync_now"),
                command=self.wake.set,
                bg=ACCENT_GOLD,
                fg="#171710",
                font=("Arial", 10, "bold"),
                relief="flat",
                padx=12,
                pady=8,
                cursor="hand2",
                activebackground="#e9cf92",
                activeforeground="#171710",
            )
            sync_btn.pack(side="right")
            queue_btn = tk.Button(
                actions,
                text=t("queue_title"),
                command=self.show_queue,
                bg=BG_SECONDARY,
                fg=TEXT_PRIMARY,
                relief="flat",
                padx=12,
                pady=8,
                cursor="hand2",
            )
            queue_btn.pack(side="right", padx=(0, 8))
            settings_btn = tk.Button(
                actions,
                text="Settings",
                command=self.show_settings,
                bg=BG_SECONDARY,
                fg=TEXT_PRIMARY,
                relief="flat",
                padx=12,
                pady=8,
                cursor="hand2",
            )
            settings_btn.pack(side="right", padx=(0, 8))
            launch_btn = tk.Button(
                actions,
                text="Launch WoW: Forever",
                command=self.launch_game,
                bg=BG_SECONDARY,
                fg=TEXT_PRIMARY,
                relief="flat",
                padx=12,
                pady=8,
                cursor="hand2",
            )
            launch_btn.pack(side="right", padx=(0, 8))
            return

        # Setup mode - simplified form
        fields: dict[str, tk.StringVar] = {}
        labels_config = (("code", t("label_code")), ("folder", t("label_select_forever")))

        for key, label in labels_config:
            # Label
            label_widget = tk.Label(panel, text=label, fg=ACCENT_GOLD, bg=BG_PRIMARY, font=("Arial", 9, "bold"))
            label_widget.pack(anchor="w", pady=(12, 4))

            # Input row
            row = tk.Frame(panel, bg=BG_PRIMARY)
            row.pack(fill="x", pady=(0, 8))

            fields[key] = tk.StringVar(value="")
            entry = tk.Entry(
                row,
                textvariable=fields[key],
                show="*" if key == "code" else "",
                bg=BG_SECONDARY,
                fg=TEXT_PRIMARY,
                font=("Arial", 10),
                relief="flat",
                borderwidth=1,
                insertbackground=ACCENT_GOLD,
            )
            entry.pack(side="left", fill="x", expand=True, padx=(0, 8))

            if key == "folder":
                browse_btn = tk.Button(
                    row,
                    text=t("btn_browse"),
                    bg=BORDER_COLOR,
                    fg=TEXT_SECONDARY,
                    font=("Arial", 9),
                    relief="flat",
                    padx=8,
                    pady=4,
                    cursor="hand2",
                    activebackground=ACCENT_GOLD,
                    activeforeground="#171710",
                    command=lambda: fields["folder"].set(
                        filedialog.askdirectory(parent=window, title=t("msg_select_forever_folder"))
                    ),
                )
                browse_btn.pack(side="right")

        account_label = tk.Label(
            panel, text=t("label_select_account"), fg=ACCENT_GOLD, bg=BG_PRIMARY, font=("Arial", 9, "bold")
        )
        account_label.pack(anchor="w", pady=(4, 4))
        account_var = tk.StringVar(value="")
        account_dropdown = ttk.Combobox(panel, textvariable=account_var, state="readonly")
        account_dropdown.pack(fill="x", pady=(0, 8))

        def update_accounts(*_args):
            account_var.set("")
            account_dropdown["values"] = ()
            folder = fields["folder"].get().strip()
            if not folder:
                return
            try:
                accounts = list_wow_accounts(Path(folder))
            except OSError as error:
                LOGGER.debug("Could not list WoW accounts: %s", error)
                return
            account_dropdown["values"] = accounts
            if len(accounts) == 1:
                account_var.set(accounts[0])

        fields["folder"].trace_add("write", update_accounts)

        # Addons section - dynamically fetched from API
        addons_label = tk.Label(
            panel, text=t("label_select_addons"), fg=ACCENT_GOLD, bg=BG_PRIMARY, font=("Arial", 9, "bold")
        )
        addons_label.pack(anchor="w", pady=(12, 4))

        # Create scrollable frame for addons
        addons_container = tk.Frame(panel, bg=BG_SECONDARY, highlightthickness=1, highlightbackground=BORDER_COLOR)
        addons_container.pack(fill="x", padx=0, pady=(0, 12))

        # Canvas with scrollbar for many addons
        addons_canvas = tk.Canvas(addons_container, bg=BG_SECONDARY, highlightthickness=0, height=120)
        scrollbar = tk.Scrollbar(addons_container, orient="vertical", bg=BG_PRIMARY, activebackground=ACCENT_GOLD)
        addons_frame = tk.Frame(addons_canvas, bg=BG_SECONDARY)

        addons_frame.bind("<Configure>", lambda e: addons_canvas.configure(scrollregion=addons_canvas.bbox("all")))
        addons_canvas.create_window((0, 0), window=addons_frame, anchor="nw")
        addons_canvas.config(yscrollcommand=scrollbar.set)
        scrollbar.config(command=addons_canvas.yview)

        addons_canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        addon_vars: dict[str, tk.BooleanVar] = {}
        api_base = "https://robin.fam-handle.at/WoWAddons/api/v1"
        available_addons = fetch_available_addons(api_base)

        # If no addons could be fetched, show a notice to the user
        if not available_addons:
            no_addons_label = tk.Label(
                addons_frame,
                text="(API nicht verfügbar oder keine Addons)",
                fg=TEXT_SECONDARY,
                bg=BG_SECONDARY,
                font=("Arial", 8),
            )
            no_addons_label.pack(anchor="w", padx=8, pady=4)

        def on_addon_toggle(addon_slug: str, is_checked: tk.BooleanVar):
            """When an addon checkbox is toggled, search for its files."""
            if not is_checked.get():
                return

            folder = fields["folder"].get().strip()
            if not folder:
                messagebox.showinfo(t("app_title"), t("msg_select_folder_first"), parent=window)
                is_checked.set(False)
                return

            try:
                if not account_var.get():
                    raise SyncError(t("err_select_account"))
                result = find_addon_files(Path(folder), addon_slug, account_var.get())
                if not result:
                    messagebox.showwarning(
                        t("app_title"),
                        t("err_folder_validation", f"Addon '{addon_slug}' nicht in diesem Ordner gefunden"),
                        parent=window,
                    )
                    is_checked.set(False)
            except Exception as e:
                messagebox.showerror(t("app_title"), str(e), parent=window)
                is_checked.set(False)

        for addon in available_addons:
            if addon.get("sync", {}).get("supported"):
                addon_var = tk.BooleanVar(value=False)
                addon_vars[addon["slug"]] = addon_var

                addon_check = tk.Checkbutton(
                    addons_frame,
                    text=addon["name"],
                    variable=addon_var,
                    fg=TEXT_PRIMARY,
                    bg=BG_SECONDARY,
                    selectcolor=BG_PRIMARY,
                    activebackground=BG_SECONDARY,
                    activeforeground=ACCENT_GOLD,
                    font=("Arial", 9),
                    command=lambda slug=addon["slug"], var=addon_var: on_addon_toggle(slug, var),
                )
                addon_check.pack(anchor="w", padx=8, pady=4)

        # Language selection
        lang_label = tk.Label(
            panel, text=t("config_language"), fg=ACCENT_GOLD, bg=BG_PRIMARY, font=("Arial", 9, "bold")
        )
        lang_label.pack(anchor="w", pady=(12, 4))

        lang_var = tk.StringVar(value=get_language())
        lang_frame = tk.Frame(panel, bg=BG_PRIMARY)
        lang_frame.pack(fill="x", pady=(0, 12))

        def change_setup_language(lang):
            """Change language and refresh UI immediately during setup."""
            set_language(lang)
            # Refresh the entire setup form by redrawing it
            window.destroy()
            self.show()

        for lang_code, lang_name in [("de", "Deutsch"), ("en", "English")]:
            lang_radio = tk.Radiobutton(
                lang_frame,
                text=lang_name,
                variable=lang_var,
                value=lang_code,
                fg=TEXT_PRIMARY,
                bg=BG_PRIMARY,
                selectcolor=BG_SECONDARY,
                activebackground=BG_PRIMARY,
                activeforeground=ACCENT_GOLD,
                font=("Arial", 9),
                command=lambda lang=lang_code: change_setup_language(lang),
            )
            lang_radio.pack(anchor="w", side="left", padx=(0, 16))

        # Consent checkbox
        consent = tk.BooleanVar(value=False)
        consent_check = tk.Checkbutton(
            panel,
            variable=consent,
            text=t("consent_text"),
            fg=TEXT_PRIMARY,
            bg=BG_PRIMARY,
            selectcolor=BG_SECONDARY,
            activebackground=BG_PRIMARY,
            activeforeground=ACCENT_GOLD,
            font=("Arial", 10),
        )
        consent_check.pack(anchor="w", pady=12)

        def pair() -> None:
            try:
                if not consent.get():
                    raise SyncError(t("err_consent_required"))
                values = {key: value.get().strip() for key, value in fields.items()}

                if not values["folder"]:
                    raise SyncError(t("err_select_folder"))
                if not account_var.get():
                    raise SyncError(t("err_select_account"))
                select_wow_account(Path(values["folder"]), account_var.get())

                # Get selected addons
                selected_addons = [slug for slug, var in addon_vars.items() if var.get()]
                if not selected_addons:
                    raise SyncError(t("err_no_addon"))

                # Find files for all selected addons
                addon_configs = {}
                primary_addon = None
                for addon_slug in selected_addons:
                    addon_files = find_addon_files(Path(values["folder"]), addon_slug, account_var.get())
                    if not addon_files:
                        raise SyncError(t("err_folder_validation", f"Addon '{addon_slug}' nicht gefunden"))

                    saved, toc, inbox = addon_files
                    addon_configs[addon_slug] = {
                        "saved": str(saved.resolve()),
                        "toc": str(toc.resolve()),
                        "inbox": str(inbox) if inbox else None,
                    }
                    if primary_addon is None:
                        primary_addon = addon_slug
                        db = read_saved(saved)
                        account_id = db.get("syncAccountId")
                        if not isinstance(account_id, str) or not GUID.fullmatch(account_id):
                            raise SyncError(t("err_update_addon"))

                if not values["code"].isascii() or not values["code"].isdigit() or len(values["code"]) != 6:
                    raise SyncError(t("err_invalid_code"))

                # Use hardcoded API base URL
                api_base = "https://robin.fam-handle.at/WoWAddons/api/v1"
                api = Api(api_base)
                response = api.call("POST", "", {"code": values["code"], "deviceName": t("app_title")}, pairing=True)
                token = response["token"]
                connection = response["connectionId"]
                Api(api_base, connection, token)
                config = dict(
                    api=api_base,
                    connection=connection,
                    account=account_id,
                    device=response["device"]["id"],
                    storage_device=response["device"]["id"],
                    token=base64.b64encode(protect(token.encode("ascii"))).decode("ascii"),
                    language=lang_var.get(),
                    wow_account=account_var.get(),
                    selected_addons=selected_addons,
                    addons=addon_configs,
                )
                if not isinstance(config["device"], str) or not GUID.fullmatch(config["device"]):
                    raise SyncError("Invalid device ID returned by pairing")
                self.save_pairing(config)
                window.destroy()
                self.show()
                self.start_after_pair()
            except (ValueError, KeyError, TypeError, OSError) as error:
                LOGGER.error("Pairing failed: %s", error)
                messagebox.showerror(t("app_title"), str(error), parent=window)

        pair_btn = tk.Button(
            panel,
            text=t("btn_pair_start"),
            command=pair,
            bg=ACCENT_GOLD,
            fg="#171710",
            font=("Arial", 10, "bold"),
            relief="flat",
            padx=12,
            pady=8,
            cursor="hand2",
            activebackground="#e9cf92",
            activeforeground="#171710",
        )
        pair_btn.pack(anchor="w", pady=(12, 0))

    def save_pairing(self, config: dict) -> None:
        if self.needs_pairing and self.config_path.exists():
            backup = self.directory / f"config.revoked-{uuid.uuid4()}.json"
            with backup.open("xb") as stream:
                stream.write(self.config_path.read_bytes())
                stream.flush()
                os.fsync(stream.fileno())
            LOGGER.info("Preserved previous configuration at %s", backup)
        config = merge_settings(config, getattr(self, "settings", load_settings(None)))
        atomic_write(self.config_path, json.dumps(config, ensure_ascii=True, indent=2))
        self.config = config
        self.needs_pairing = False

    def launch_game(self) -> None:
        if self.config is None:
            messagebox.showwarning(t("app_title"), "Pair and configure RHWoWSync before launching WoW.")
            return
        try:
            delay = int(self.settings["game_launcher"]["launch_delay_seconds"])
            if delay:
                threading.Timer(delay, lambda: self._launch_game_now()).start()
            else:
                self._launch_game_now()
        except (ValueError, KeyError) as error:
            messagebox.showerror(t("app_title"), str(error))

    def _launch_game_now(self) -> None:
        try:
            game_launcher.launch(self.config or {}, self.settings["game_launcher"])
            if self.settings["game_launcher"]["minimize_after_launch"] and self.window:
                self.root.after(0, self.window.withdraw)
        except game_launcher.LaunchError as error:
            LOGGER.error("Game launch failed: %s", error)
            message = str(error)
            self.root.after(0, lambda: messagebox.showerror("RH - WoW Forever Tools Sync", message))

    def set_autostart(self, enabled: bool) -> None:
        if os.name != "nt":
            raise OSError("Windows autostart registration is only supported on Windows")
        import winreg

        key = winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Run",
            0,
            winreg.KEY_SET_VALUE,
        )
        try:
            name = "RHWoWSync"
            if enabled:
                exe = sys.executable if getattr(sys, "frozen", False) is False else sys.executable
                winreg.SetValueEx(key, name, 0, winreg.REG_SZ, f'"{exe}"')
            else:
                try:
                    winreg.DeleteValue(key, name)
                except FileNotFoundError:
                    pass
        finally:
            winreg.CloseKey(key)

    def check_for_updates(self, status_label: tk.StringVar | None = None) -> None:
        if self.update_busy:
            return

        def run() -> None:
            try:
                releases = updater.fetch_releases()
                release = updater.select_release(releases, VERSION, self.settings["updates"]["beta_access"])
                if release is None:
                    message = "Up to date"
                    self.latest_release = None
                else:
                    size_mb = max(1, release.executable.size // (1024 * 1024))
                    message = f"Update available: v{release.tag[1:]} ({size_mb} MB)"
                    if release.checksums is None:
                        message += " - SHA256SUMS.txt missing; automatic download unavailable"
                    self.latest_release = release
                self.update_status = message
                LOGGER.info("Update check completed: %s", message)
            except updater.UpdateError as error:
                self.update_status = "Error"
                self.latest_release = None
                LOGGER.error("Update check failed: %s", error)
                message = f"Error: {error}"

            def refresh() -> None:
                if status_label is not None:
                    status_label.set(message)
                self._refresh_update_controls()

            self.root.after(0, refresh)

        threading.Thread(target=run, name="RHWoWSyncUpdateCheck", daemon=True).start()

    def _refresh_update_controls(self) -> None:
        available = self.latest_release is not None and self.latest_release.checksums is not None
        for label, button in self._update_controls:
            if button.winfo_exists():
                label.set(self.update_status)
                button.configure(state="normal" if available and not self.update_busy else "disabled")

    def install_update(self) -> None:
        release = self.latest_release
        if self.update_busy or release is None or release.checksums is None:
            return
        if os.name != "nt" or not getattr(sys, "frozen", False):
            messagebox.showerror("Update", "Updates can only be installed from the packaged Windows application.")
            return
        if not messagebox.askyesno(
            "Install Update",
            f"Download and install {release.tag}?\n\n"
            "The application will stop synchronization, close, and restart.",
        ):
            return
        self.update_busy = True
        self.update_status = f"Downloading {release.tag}..."
        self._refresh_update_controls()

        def download() -> None:
            staged = None
            try:
                staged = updater.download_update(release, Path(sys.executable).parent)
                updater.verify_executable(staged)
            except (OSError, updater.UpdateError) as error:
                if staged is not None:
                    self._discard_staged_update(staged)
                self.events.put(("update-error", str(error)))
                return
            self.events.put(("update-ready", staged))

        threading.Thread(target=download, name="RHWoWSyncUpdateDownload", daemon=True).start()

    @staticmethod
    def _discard_staged_update(path: Path) -> None:
        try:
            path.unlink(missing_ok=True)
        except OSError as error:
            LOGGER.error("Could not remove staged update %s: %s", path, error)

    def show_settings(self) -> None:
        if getattr(self, "_settings_window", None) and self._settings_window.winfo_exists():
            self._settings_window.lift()
            return
        window = self._settings_window = tk.Toplevel(self.root)
        window.title("Settings")
        window.geometry("860x720")
        window.minsize(760, 620)
        window.iconbitmap(str(_get_window_icon_path()))
        window.configure(bg=BG_PRIMARY)

        header = tk.Frame(window, bg=BG_PRIMARY)
        header.pack(fill="x", padx=20, pady=(16, 10))
        tk.Label(header, text="Settings", fg=TEXT_PRIMARY, bg=BG_PRIMARY, font=("Arial", 16, "bold")).pack(side="left")

        tabbar = tk.Frame(window, bg=BG_SECONDARY, highlightthickness=1, highlightbackground=BORDER_COLOR)
        tabbar.pack(fill="x", padx=20, pady=(0, 10))

        content = tk.Frame(window, bg=BG_PRIMARY)
        content.pack(fill="both", expand=True, padx=20, pady=(0, 8))
        pages = {}
        tab_buttons = {}
        for name in ("General", "Updates", "Logging", "Game Launcher", "About"):
            frame = tk.Frame(content, bg=BG_PRIMARY)
            pages[name] = frame

        def show_settings_page(name: str) -> None:
            for page in pages.values():
                page.pack_forget()
            pages[name].pack(fill="both", expand=True)
            for tab_name, button in tab_buttons.items():
                if tab_name == name:
                    button.configure(
                        bg=ACCENT_GOLD, fg="#171710", activebackground="#e8cd94", activeforeground="#171710"
                    )
                else:
                    button.configure(
                        bg=BG_SECONDARY, fg=TEXT_SECONDARY, activebackground=BORDER_COLOR, activeforeground=TEXT_PRIMARY
                    )

        for name in ("General", "Updates", "Logging", "Game Launcher", "About"):
            button = tk.Button(
                tabbar,
                text=name,
                command=lambda selected=name: show_settings_page(selected),
                bg=BG_SECONDARY,
                fg=TEXT_SECONDARY,
                relief="flat",
                borderwidth=0,
                padx=14,
                pady=9,
                cursor="hand2",
                font=("Arial", 9, "bold"),
            )
            button.pack(side="left", padx=(4, 0), pady=4)
            tab_buttons[name] = button

        def add_page_heading(page: tk.Frame, title: str, description: str) -> None:
            tk.Label(page, text=title, fg=ACCENT_GOLD, bg=BG_PRIMARY, font=("Arial", 11, "bold")).pack(
                anchor="w", pady=(4, 2)
            )
            tk.Label(page, text=description, fg=TEXT_SECONDARY, bg=BG_PRIMARY, wraplength=760, justify="left").pack(
                anchor="w", pady=(0, 12)
            )

        show_settings_page("General")

        values = {section: dict(options) for section, options in self.settings.items()}

        general = pages["General"]
        add_page_heading(general, "General", "Configure startup behavior and tray notifications.")
        general_start = tk.BooleanVar(value=values["general"]["start_minimized"])
        general_tray = tk.BooleanVar(value=values["general"]["minimize_to_tray"])
        general_auto = tk.BooleanVar(value=values["general"]["start_with_windows"])
        general_notify = tk.BooleanVar(value=values["general"]["show_notifications"])
        for text, variable in (
            ("Start minimized", general_start),
            ("Minimize to system tray", general_tray),
            ("Start with Windows", general_auto),
            ("Show notifications", general_notify),
        ):
            tk.Checkbutton(
                general,
                text=text,
                variable=variable,
                fg=TEXT_PRIMARY,
                bg=BG_PRIMARY,
                selectcolor=BG_SECONDARY,
                activebackground=BG_PRIMARY,
                activeforeground=ACCENT_GOLD,
            ).pack(anchor="w", padx=16, pady=8)

        updates = pages["Updates"]
        add_page_heading(updates, "Updates", "Choose update channels and automatic update behavior.")
        update_auto = tk.BooleanVar(value=values["updates"]["auto_check"])
        update_beta = tk.BooleanVar(value=values["updates"]["beta_access"])
        update_download = tk.BooleanVar(value=values["updates"]["auto_download"])
        tk.Checkbutton(
            updates,
            text="Automatically check for updates",
            variable=update_auto,
            fg=TEXT_PRIMARY,
            bg=BG_PRIMARY,
            selectcolor=BG_SECONDARY,
        ).pack(anchor="w", padx=16, pady=8)
        tk.Checkbutton(
            updates,
            text="Enable Beta Access",
            variable=update_beta,
            command=lambda: (
                messagebox.showwarning(
                    "Beta Access", "Beta versions may contain bugs and unfinished features.", parent=window
                )
                if update_beta.get() and not values["updates"]["beta_access"]
                else None
            ),
            fg=TEXT_PRIMARY,
            bg=BG_PRIMARY,
            selectcolor=BG_SECONDARY,
        ).pack(anchor="w", padx=16, pady=8)
        tk.Checkbutton(
            updates,
            text="Automatically download updates (not yet available)",
            variable=update_download,
            fg=TEXT_PRIMARY,
            bg=BG_PRIMARY,
            selectcolor=BG_SECONDARY,
            state="disabled",
        ).pack(anchor="w", padx=16, pady=8)
        update_status = tk.StringVar(value=self.update_status)
        tk.Label(updates, text="Current: v" + VERSION, fg=TEXT_PRIMARY, bg=BG_PRIMARY).pack(anchor="w", padx=16, pady=4)
        tk.Label(
            updates, textvariable=update_status, fg=ACCENT_GOLD, bg=BG_PRIMARY, wraplength=650, justify="left"
        ).pack(anchor="w", padx=16, pady=4)
        tk.Label(
            updates,
            text=f"Channel: {'Beta' if values['updates']['beta_access'] else 'Stable'}",
            fg=TEXT_SECONDARY,
            bg=BG_PRIMARY,
        ).pack(anchor="w", padx=16, pady=4)
        tk.Button(
            updates,
            text="Check for Updates",
            command=lambda: self.check_for_updates(update_status),
            bg=ACCENT_GOLD,
            fg="#171710",
            relief="flat",
            padx=10,
            pady=6,
        ).pack(anchor="w", padx=16, pady=8)
        update_button = tk.Button(
            updates,
            text="Install Update",
            command=self.install_update,
            bg=ACCENT_GOLD,
            fg="#171710",
            relief="flat",
            padx=10,
            pady=6,
        )
        update_button.pack(anchor="w", padx=16, pady=8)

        logging_page = pages["Logging"]
        add_page_heading(
            logging_page, "Logging", "Control log retention, diagnostic export and synchronization detail."
        )
        log_enabled = tk.BooleanVar(value=values["logging"]["enabled"])
        log_rotation = tk.BooleanVar(value=values["logging"]["rotation_enabled"])
        log_detailed = tk.BooleanVar(value=values["logging"]["detailed_sync_logging"])
        tk.Checkbutton(
            logging_page,
            text="Enable file logging",
            variable=log_enabled,
            fg=TEXT_PRIMARY,
            bg=BG_PRIMARY,
            selectcolor=BG_SECONDARY,
        ).pack(anchor="w", padx=16, pady=6)
        tk.Checkbutton(
            logging_page,
            text="Enable log rotation",
            variable=log_rotation,
            fg=TEXT_PRIMARY,
            bg=BG_PRIMARY,
            selectcolor=BG_SECONDARY,
        ).pack(anchor="w", padx=16, pady=6)
        tk.Checkbutton(
            logging_page,
            text="Enable detailed synchronization logging",
            variable=log_detailed,
            fg=TEXT_PRIMARY,
            bg=BG_PRIMARY,
            selectcolor=BG_SECONDARY,
        ).pack(anchor="w", padx=16, pady=6)
        tk.Label(logging_page, text="Log level", fg=TEXT_PRIMARY, bg=BG_PRIMARY).pack(anchor="w", padx=16, pady=(8, 2))
        log_level = tk.StringVar(value=values["logging"]["level"])
        ttk.Combobox(
            logging_page,
            textvariable=log_level,
            values=("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"),
            state="readonly",
        ).pack(anchor="w", padx=16)
        tk.Label(logging_page, text="Maximum log file size", fg=TEXT_PRIMARY, bg=BG_PRIMARY).pack(
            anchor="w", padx=16, pady=(8, 2)
        )
        log_size = tk.IntVar(value=values["logging"]["max_size_mb"])
        ttk.Combobox(logging_page, textvariable=log_size, values=(1, 5, 10, 25, 50), state="readonly", width=10).pack(
            anchor="w", padx=16
        )
        tk.Label(logging_page, text="Backup files", fg=TEXT_PRIMARY, bg=BG_PRIMARY).pack(
            anchor="w", padx=16, pady=(8, 2)
        )
        log_backups = tk.IntVar(value=values["logging"]["backup_count"])
        ttk.Spinbox(logging_page, textvariable=log_backups, from_=1, to=20, width=10).pack(anchor="w", padx=16)

        def open_logs() -> None:
            open_log_folder(self.directory)

        def export_logs() -> None:
            destination = filedialog.asksaveasfilename(
                parent=window,
                defaultextension=".zip",
                filetypes=[("ZIP archive", "*.zip")],
                initialfile="RHWoWSync-diagnostics.zip",
            )
            if not destination:
                return
            try:
                with zipfile.ZipFile(destination, "w", zipfile.ZIP_DEFLATED) as archive:
                    for log in self.directory.glob("sync.log*"):
                        archive.writestr(log.name, redact(log.read_text(encoding="utf-8", errors="replace")))
                    archive.writestr("environment.txt", f"version={VERSION}\nplatform={sys.platform}\n")
                messagebox.showinfo("Diagnostics", f"Diagnostics exported to:\n{destination}", parent=window)
            except OSError as error:
                messagebox.showerror("Diagnostics", str(error), parent=window)

        def clear_old_logs() -> None:
            removed = 0
            for log in self.directory.glob("sync.log.*"):
                try:
                    log.unlink()
                    removed += 1
                except OSError:
                    pass
            messagebox.showinfo("Logging", f"Removed {removed} rotated log file(s).", parent=window)

        for text, command in (
            ("Open Log Folder", open_logs),
            ("Export Diagnostic Logs", export_logs),
            ("Clear Old Logs", clear_old_logs),
        ):
            tk.Button(
                logging_page,
                text=text,
                command=command,
                bg=BORDER_COLOR,
                fg=TEXT_PRIMARY,
                relief="flat",
                padx=10,
                pady=6,
            ).pack(anchor="w", padx=16, pady=4)

        game_page = pages["Game Launcher"]
        add_page_heading(game_page, "Game Launcher", "Detect and launch WoW: Forever directly or through Battle.net.")
        game_auto = tk.BooleanVar(value=values["game_launcher"]["auto_launch"])
        game_duplicate = tk.BooleanVar(value=values["game_launcher"]["prevent_duplicates"])
        game_minimize = tk.BooleanVar(value=values["game_launcher"]["minimize_after_launch"])
        tk.Checkbutton(
            game_page,
            text="Automatically launch WoW: Forever",
            variable=game_auto,
            fg=TEXT_PRIMARY,
            bg=BG_PRIMARY,
            selectcolor=BG_SECONDARY,
        ).pack(anchor="w", padx=16, pady=6)
        tk.Checkbutton(
            game_page,
            text="Prevent duplicate game launches",
            variable=game_duplicate,
            fg=TEXT_PRIMARY,
            bg=BG_PRIMARY,
            selectcolor=BG_SECONDARY,
        ).pack(anchor="w", padx=16, pady=6)
        tk.Checkbutton(
            game_page,
            text="Minimize RHWoWSync after launch",
            variable=game_minimize,
            fg=TEXT_PRIMARY,
            bg=BG_PRIMARY,
            selectcolor=BG_SECONDARY,
        ).pack(anchor="w", padx=16, pady=6)
        detected = tk.StringVar(value="")
        try:
            detected.set(
                str(game_launcher.game_executable(self.config or {}, values["game_launcher"]["manual_executable_path"]))
            )
        except game_launcher.LaunchError as error:
            detected.set(str(error))
        tk.Label(game_page, text="Detected Game Executable:", fg=ACCENT_GOLD, bg=BG_PRIMARY).pack(
            anchor="w", padx=16, pady=(8, 2)
        )
        tk.Label(game_page, textvariable=detected, fg=TEXT_SECONDARY, bg=BG_PRIMARY, wraplength=780).pack(
            anchor="w", padx=16
        )
        manual_path = tk.StringVar(value=values["game_launcher"]["manual_executable_path"] or "")
        battlenet_path = tk.StringVar(value=values["game_launcher"]["battlenet_path"] or "")

        def browse_game() -> None:
            path = filedialog.askopenfilename(
                parent=window,
                title="Select Wow.exe",
                filetypes=[("World of Warcraft executable", "Wow.exe"), ("Executable", "*.exe")],
            )
            if path:
                manual_path.set(path)
                detected.set(path)

        def redetect_game() -> None:
            manual_path.set("")
            try:
                detected.set(str(game_launcher.game_executable(self.config or {})))
            except game_launcher.LaunchError as error:
                detected.set(str(error))

        row = tk.Frame(game_page, bg=BG_PRIMARY)
        row.pack(anchor="w", padx=16, pady=8)
        tk.Button(
            row,
            text="Re-detect",
            command=redetect_game,
            bg=BORDER_COLOR,
            fg=TEXT_PRIMARY,
            relief="flat",
            padx=10,
            pady=6,
        ).pack(side="left", padx=(0, 8))
        tk.Button(
            row, text="Browse...", command=browse_game, bg=BORDER_COLOR, fg=TEXT_PRIMARY, relief="flat", padx=10, pady=6
        ).pack(side="left")
        tk.Label(game_page, text="Launch delay", fg=TEXT_PRIMARY, bg=BG_PRIMARY).pack(anchor="w", padx=16, pady=(8, 2))
        launch_delay = tk.IntVar(value=values["game_launcher"]["launch_delay_seconds"])
        ttk.Combobox(game_page, textvariable=launch_delay, values=(0, 2, 5, 10), state="readonly", width=10).pack(
            anchor="w", padx=16
        )
        tk.Label(game_page, text="Launch method", fg=TEXT_PRIMARY, bg=BG_PRIMARY).pack(anchor="w", padx=16, pady=(8, 2))
        launch_method = tk.StringVar(value=values["game_launcher"]["launch_method"])
        ttk.Combobox(
            game_page, textvariable=launch_method, values=("direct", "battlenet"), state="readonly", width=20
        ).pack(anchor="w", padx=16)

        def browse_battlenet() -> None:
            path = filedialog.askopenfilename(
                parent=window,
                title="Select Battle.net.exe",
                filetypes=[("Battle.net executable", "Battle.net.exe"), ("Executable", "*.exe")],
            )
            if path:
                battlenet_path.set(path)

        tk.Button(
            game_page,
            text="Select Battle.net.exe",
            command=browse_battlenet,
            bg=BORDER_COLOR,
            fg=TEXT_PRIMARY,
            relief="flat",
            padx=10,
            pady=6,
        ).pack(anchor="w", padx=16, pady=8)

        about = pages["About"]
        add_page_heading(about, "About", "Application version and update information.")
        about_status = tk.StringVar(value=self.update_status)
        tk.Label(
            about, text="RH - WoW Forever Tools Sync", fg=ACCENT_GOLD, bg=BG_PRIMARY, font=("Arial", 14, "bold")
        ).pack(anchor="w", padx=16, pady=(16, 6))
        tk.Label(about, text=f"Installed version: v{VERSION}", fg=TEXT_PRIMARY, bg=BG_PRIMARY).pack(
            anchor="w", padx=16, pady=4
        )
        tk.Label(
            about,
            text=f"Update channel: {'Beta' if values['updates']['beta_access'] else 'Stable'}",
            fg=TEXT_PRIMARY,
            bg=BG_PRIMARY,
        ).pack(anchor="w", padx=16, pady=4)
        tk.Label(
            about, textvariable=about_status, fg=TEXT_PRIMARY, bg=BG_PRIMARY, wraplength=650, justify="left"
        ).pack(anchor="w", padx=16, pady=4)
        tk.Button(
            about,
            text="Check for Updates",
            command=lambda: self.check_for_updates(about_status),
            bg=ACCENT_GOLD,
            fg="#171710",
            relief="flat",
            padx=10,
            pady=6,
        ).pack(anchor="w", padx=16, pady=8)
        about_update_button = tk.Button(
            about,
            text="Install Update",
            command=self.install_update,
            bg=ACCENT_GOLD,
            fg="#171710",
            relief="flat",
            padx=10,
            pady=6,
        )
        about_update_button.pack(anchor="w", padx=16, pady=8)
        self._update_controls = [(update_status, update_button), (about_status, about_update_button)]
        self._refresh_update_controls()
        tk.Button(
            about,
            text="Open GitHub Releases",
            command=lambda: webbrowser.open(f"https://github.com/{updater.REPOSITORY}/releases"),
            bg=BORDER_COLOR,
            fg=TEXT_PRIMARY,
            relief="flat",
            padx=10,
            pady=6,
        ).pack(anchor="w", padx=16, pady=4)

        def save() -> None:
            candidate = {
                "general": {
                    "start_minimized": general_start.get(),
                    "minimize_to_tray": general_tray.get(),
                    "start_with_windows": general_auto.get(),
                    "show_notifications": general_notify.get(),
                },
                "updates": {
                    "auto_check": update_auto.get(),
                    "beta_access": update_beta.get(),
                    "auto_download": update_download.get(),
                    "skipped_version": values["updates"]["skipped_version"],
                },
                "logging": {
                    "enabled": log_enabled.get(),
                    "level": log_level.get(),
                    "max_size_mb": int(log_size.get()),
                    "backup_count": int(log_backups.get()),
                    "detailed_sync_logging": log_detailed.get(),
                    "rotation_enabled": log_rotation.get(),
                },
                "game_launcher": {
                    "auto_launch": game_auto.get(),
                    "prevent_duplicates": game_duplicate.get(),
                    "minimize_after_launch": game_minimize.get(),
                    "launch_delay_seconds": int(launch_delay.get()),
                    "launch_method": launch_method.get(),
                    "manual_executable_path": manual_path.get().strip() or None,
                    "battlenet_path": battlenet_path.get().strip() or None,
                },
            }
            try:
                merged = merge_settings(self.config or {}, candidate)
                atomic_write(self.config_path, json.dumps(merged, ensure_ascii=True, indent=2))
                self.config = merged
                self.settings = load_settings(merged)
                configure_logging(self.directory, self.settings["logging"])
                self.set_autostart(general_auto.get())
            except (SettingsError, OSError, ValueError) as error:
                LOGGER.error("Could not save settings: %s", error)
                messagebox.showerror("Settings", f"Could not save settings:\n{error}", parent=window)
                return
            messagebox.showinfo("Settings", "Settings saved.", parent=window)
            window.destroy()

        footer = tk.Frame(window, bg=BG_PRIMARY)
        footer.pack(fill="x", padx=20, pady=(0, 12))
        tk.Button(footer, text="Save", command=save, bg=ACCENT_GOLD, fg="#171710", relief="flat", padx=16, pady=8).pack(
            side="right"
        )
        tk.Button(
            footer,
            text="Close",
            command=window.destroy,
            bg=BORDER_COLOR,
            fg=TEXT_PRIMARY,
            relief="flat",
            padx=16,
            pady=8,
        ).pack(side="right", padx=(0, 8))

    def start(self) -> None:
        if self.worker and self.worker.is_alive():
            return
        if self.stop.is_set():
            return
        self.worker = threading.Thread(target=self.run, name="RHWoWSync", daemon=False)
        self.worker.start()

    def start_after_pair(self) -> None:
        if self.stop.is_set():
            return
        if self.worker and self.worker.is_alive():
            self.root.after(100, self.start_after_pair)
        else:
            self.start()

    def show_queue(self) -> None:
        if self.queue_window and self.queue_window.winfo_exists():
            self.queue_window.lift()
            return
        if self.config is None or self.needs_pairing or self.stop.is_set():
            return
        from .queue_dialog import QUEUE_MIN_SIZE, QueueDialog

        self.maintenance = True
        self.stop.set()
        window = self.queue_window = tk.Toplevel(self.root)
        window.title(t("queue_title"))
        window.geometry("860x640")
        window.minsize(*QUEUE_MIN_SIZE)
        window.iconbitmap(str(_get_window_icon_path()))
        window.configure(bg=BG_PRIMARY)
        wait_label = tk.Label(
            window, text=t("queue_wait"), wraplength=700, bg=BG_PRIMARY, fg=TEXT_PRIMARY, font=("Arial", 10)
        )
        wait_label.pack(padx=12, pady=20)
        closing = False
        dialog = None

        def finish() -> None:
            self.queue_window = None
            self.queue_close_check = None
            window.destroy()
            if self.maintenance:
                self.maintenance = False
                self.stop.clear()
                if self.config and not self.needs_pairing:
                    self.start()

        def close() -> None:
            nonlocal closing
            if dialog is not None and not dialog.can_close():
                return
            closing = True
            if self.worker is None or not self.worker.is_alive():
                finish()

        def wait_for_worker() -> None:
            nonlocal dialog
            if not self.maintenance or not window.winfo_exists():
                return
            if self.worker and self.worker.is_alive():
                window.after(100, wait_for_worker)
                return
            if closing:
                finish()
                return
            wait_label.destroy()
            try:
                if self.config is None:
                    raise SyncError(t("err_missing_config"))
                directory = storage_directory(self.directory, self.config)
                binding = {
                    key: self.config[key] for key in ("api", "connection", "account", "device") if key in self.config
                }
                dialog = QueueDialog(window, directory, binding)
                self.queue_close_check = dialog.can_close
            except (OSError, sqlite3.Error, SyncError) as error:
                messagebox.showerror(t("queue_title"), str(error), parent=window)
                finish()

        window.protocol("WM_DELETE_WINDOW", close)
        window.after(100, wait_for_worker)

    def run(self) -> None:
        store = None
        revoked = False
        try:
            LOGGER.info("Companion starting...")
            config = self.config
            if config is None:
                raise SyncError(t("err_missing_config"))

            token = protect(base64.b64decode(config["token"], validate=True), decrypt=True).decode("ascii")
            api = Api(config["api"], config["connection"], token)
            probe_device(api)

            # Support both old format (saved/toc at top level) and new format (addons dict)
            if "addons" in config:
                addon_configs = config["addons"]
            else:
                # Migrate old format to new format
                addon_slug = Path(config["saved"]).stem.lower()
                addon_configs = {
                    addon_slug: {"saved": config["saved"], "toc": config["toc"], "inbox": config.get("inbox")}
                }

            LOGGER.info(f"Loaded addon configs: {list(addon_configs.keys())}")

            # Use first addon's saved path to find _forever_ folder
            first_addon_saved = Path(list(addon_configs.values())[0]["saved"])

            # Find _forever_ folder from saved path
            saved_path = first_addon_saved.resolve()
            LOGGER.info(f"Resolved saved path: {saved_path}")
            forever_folder = None
            for parent in [saved_path] + list(saved_path.parents):
                if parent.name == "_forever_":
                    forever_folder = parent
                    break

            if not forever_folder:
                raise SyncError("Could not find _forever_ folder")

            account_path = saved_path.parent.parent
            if (
                saved_path.parent.name.lower() != "savedvariables"
                or account_path.parent != (forever_folder / "WTF" / "Account").resolve()
            ):
                raise SyncError("Configured SavedVariables are not in a WoW account folder")
            wow_account = account_path.name
            if config.get("wow_account", wow_account) != wow_account:
                raise SyncError("Configured WoW account does not match the SavedVariables path")

            LOGGER.info(f"Found _forever_ folder: {forever_folder}")

            # Get selected addons
            selected_addons = config.get("selected_addons", list(addon_configs.keys()))
            if not selected_addons:
                raise SyncError("No addons selected")

            LOGGER.info(f"Selected addons: {selected_addons}")

            # Validate all selected addons
            try:
                addon_files = validate_addon_folder(forever_folder, selected_addons, wow_account)
            except Exception as e:
                LOGGER.error(f"Validation failed: {e}", exc_info=True)
                raise

            for slug in selected_addons:
                configured_saved = addon_configs.get(slug, {}).get("saved")
                if not configured_saved or Path(configured_saved).resolve() != addon_files[slug][0].resolve():
                    raise SyncError("SavedVariables differ from the account selected during pairing")
            account_directories = {files[0].resolve().parent for files in addon_files.values()}
            if len(account_directories) != 1:
                raise SyncError("Selected addons belong to different WoW accounts; synchronization stopped")

            # Check inbox for SagaLog only if it's selected
            if "sagalog" in selected_addons:
                _, _, inbox = addon_files["sagalog"]
                # Only validate inbox path if SagaLog is being used and inbox was previously configured
                if addon_configs.get("sagalog", {}).get("inbox") is not None and inbox is not None:
                    if str(inbox) != addon_configs.get("sagalog", {}).get("inbox"):
                        # For multi-addon setups, inbox paths may differ - warn but don't fail
                        LOGGER.warning(
                            f"Inbox path changed: {addon_configs.get('sagalog', {}).get('inbox')} -> {inbox}"
                        )
                        # Update config with the new inbox path
                        addon_configs.setdefault("sagalog", {})["inbox"] = str(inbox)

            binding = {key: config[key] for key in ("api", "connection", "account", "device") if key in config}
            LOGGER.info(f"Binding: {binding}")
            data_directory = storage_directory(self.directory, config)
            store = Store(data_directory / "queue.sqlite3", binding)
            LOGGER.info("Store created")

            # Setup engines for each addon
            engines = {}
            if "sagalog" in selected_addons:
                saved_sl, _, inbox_sl = addon_files["sagalog"]
                engines["sagalog"] = Engine(api, store, saved_sl, inbox_sl, config["account"], self.stop)

            orchestrator = None
            if "xpgoldtracker" in selected_addons:
                from ..core.synchronization.multi_addon import MultiAddonSyncOrchestrator

                orchestrator = MultiAddonSyncOrchestrator(api, data_directory)

            # Indicate that sync is ready
            self.events.put(("status", (t("status_waiting"), "#b7a060")))

            # Main sync loop
            next_sync = 0.0
            next_web = 0.0
            next_probe = time.monotonic() + 30
            signature = None
            current = None

            while not self.stop.is_set():
                if not self.paused.is_set():
                    current_time = time.monotonic()
                    if current_time >= next_probe:
                        probe_device(api)
                        next_probe = time.monotonic() + 30

                    # Sync SagaLog
                    if "sagalog" in engines:
                        try:
                            current = None
                            saved_sl, _, _ = addon_files["sagalog"]
                            stat = saved_sl.stat()
                            current = (stat.st_mtime_ns, stat.st_size)
                            if current != signature or current_time >= next_web or self.wake.is_set():
                                self.wake.clear()
                                message = engines["sagalog"].cycle()
                                signature, next_web = current, current_time + 30
                                color = "#e0a020" if store.state["pending"] else "#30b060"
                                self.events.put(("status", (message, color)))
                        except ApiError as error:
                            if device_revoked(error):
                                raise
                            LOGGER.error("SagaLog sync error: %s", error)
                            self.events.put(("status", (str(error), "#d04040")))
                            next_web = current_time + 30
                        except (ValueError, KeyError, TypeError, OSError, sqlite3.Error) as error:
                            LOGGER.error("SagaLog sync error: %s", error)
                            self.events.put(("status", (str(error), "#d04040")))
                            next_web = current_time + 30

                    # Sync XPGoldTracker
                    if orchestrator and current_time >= next_sync:
                        self.wake.clear()
                        try:
                            account_id = config.get("account")
                            language = config.get("language", "en")
                            result = orchestrator.sync(
                                config["connection"], forever_folder, account_id, language, wow_account=wow_account
                            )
                            uploaded = result.get("uploaded", 0)
                            failed = result.get("failed", 0)
                            errors = result.get("errors", [])

                            if errors:
                                message = f"XPGoldTracker: {errors[0]}"
                                color = "#d04040"
                            elif failed > 0:
                                message = f"XPGoldTracker: {uploaded} uploaded, {failed} failed"
                                color = "#e0a020"
                            elif uploaded > 0:
                                message = f"XPGoldTracker: {uploaded} snapshots synced"
                                color = "#30b060"
                            else:
                                message = "XPGoldTracker: waiting for data..."
                                color = "#30b060"

                            self.events.put(("status", (message, color)))
                            next_sync = current_time + 30
                        except ApiError as error:
                            if device_revoked(error):
                                raise
                            LOGGER.error("[XP] stage=sync outcome=failed exception_type=%s", type(error).__name__)
                            LOGGER.error("XPGoldTracker sync error: %s", error)
                            self.events.put(("status", (str(error), "#d04040")))
                            next_sync = current_time + 30
                        except Exception as error:
                            LOGGER.error("[XP] stage=sync outcome=failed exception_type=%s", type(error).__name__)
                            LOGGER.error("XPGoldTracker sync error: %s", error)
                            self.events.put(("status", (str(error), "#d04040")))
                            next_sync = current_time + 30
                else:
                    # If paused, just wait
                    pass

                # Sleep with early wake-up on explicit sync request or stop signal
                if self.wake.is_set() or self.stop.is_set():
                    # Don't sleep if wake was just requested or if stopping
                    self.wake.clear()
                else:
                    self.stop.wait(2)
        except ApiError as error:
            if device_revoked(error):
                revoked = True
                LOGGER.warning("Device revoked; a new pairing is required")
            else:
                LOGGER.error("Companion could not start: %s", error, exc_info=True)
                self.events.put(("status", (str(error), "#d04040")))
        except Exception as error:
            LOGGER.error("Companion could not start: %s", error, exc_info=True)
            self.events.put(("status", (str(error), "#d04040")))
        finally:
            if store:
                store.close()
            if revoked:
                self.events.put(("device-revoked", None))
            self.events.put(("worker-stopped", None))

    def pump(self) -> None:
        while not self.events.empty():
            action, payload = self.events.get_nowait()
            if action == "show":
                self.show()
            elif action == "settings":
                self.show_settings()
            elif action == "device-revoked":
                self.needs_pairing = True
                self.status.set(t("status_device_revoked"))
                if self.window and self.window.winfo_exists():
                    self.window.destroy()
                self.window = None
                self.show()
            elif action == "pause":
                if self.paused.is_set():
                    self.paused.clear()
                    self.wake.set()
                    self.status.set(t("status_syncing"))
                    self.icon.icon = icon_image("#30b060")
                else:
                    self.paused.set()
                    self.status.set(t("status_paused_msg"))
                    self.icon.icon = icon_image("#e0a020")
            elif action == "quit":
                if self.update_busy:
                    messagebox.showwarning("Update", "Please wait for the update to finish.")
                    continue
                close_check = getattr(self, "queue_close_check", None)
                if close_check is not None and not close_check():
                    continue
                self.maintenance = False
                if getattr(self, "queue_window", None) and self.queue_window.winfo_exists():
                    self.queue_window.destroy()
                    self.queue_window = None
                self.stop.set()
                self.status.set(t("status_shutting_down"))
            elif action == "update-error":
                self.update_busy = False
                self.update_status = f"Update failed: {payload}"
                self._refresh_update_controls()
                LOGGER.error("Update failed: %s", payload)
                messagebox.showerror("Update", self.update_status)
            elif action == "update-ready":
                close_check = getattr(self, "queue_close_check", None)
                if close_check is not None and not close_check():
                    self._discard_staged_update(payload)
                    self.update_busy = False
                    self.update_status = "Update cancelled"
                    self._refresh_update_controls()
                    continue
                self.pending_update = payload
                self.maintenance = False
                if self.queue_window and self.queue_window.winfo_exists():
                    self.queue_window.destroy()
                    self.queue_window = None
                    self.queue_close_check = None
                self.stop.set()
                self.status.set(t("status_shutting_down"))
                self.update_status = "Waiting for synchronization to stop..."
                self._refresh_update_controls()
            elif action == "status":
                message, color = payload
                if self.paused.is_set():
                    message, color = t("status_paused_last") + message, "#d7ba78"
                self.status.set(message)
                self.icon.title = ("RH - WoW Sync: " + message)[:127]
                self.icon.icon = icon_image(color)
                if color != "#30b060" and message != self.last_notice:
                    self.icon.notify(message, "RH - WoW Forever Tools Sync")
                    self.last_notice = message
        if (
            self.stop.is_set()
            and not getattr(self, "maintenance", False)
            and (self.worker is None or not self.worker.is_alive())
        ):
            if self.pending_update is not None:
                try:
                    updater.start_install_helper(Path(sys.executable), self.pending_update)
                except (OSError, updater.UpdateError) as error:
                    self._discard_staged_update(self.pending_update)
                    self.pending_update = None
                    self.update_busy = False
                    self.stop.clear()
                    self.update_status = f"Update failed: {error}"
                    self._refresh_update_controls()
                    LOGGER.error("Could not install update: %s", error)
                    messagebox.showerror("Update", self.update_status)
                    if self.config and not self.needs_pairing:
                        self.start()
                    self.root.after(200, self.pump)
                    return
            self.icon.stop()
            self.root.destroy()
            return
        self.root.after(200, self.pump)


def main() -> None:
    parser = argparse.ArgumentParser(description="RH - WoW Forever Tools Windows sync companion")
    parser.add_argument("--check", action="store_true", help="Check packaged runtime without starting the tray")
    args = parser.parse_args()
    if args.check:
        probe = b"RHWoWSync runtime check"
        if protect(protect(probe), decrypt=True) != probe:
            raise SyncError("DPAPI roundtrip failed")
        icon_image("#d7ba78")
        with Image.open(_get_window_icon_path()) as icon:
            icon.verify()
        print(
            json.dumps(
                {
                    "version": VERSION,
                    "Pillow": importlib.metadata.version("Pillow"),
                    "pystray": importlib.metadata.version("pystray"),
                    "dpapi": "ok",
                }
            )
        )
        return
    if os.name != "nt":
        raise SystemExit("RH - WoW Forever Tools Sync requires Windows")
    directory = Path(os.environ["LOCALAPPDATA"]) / "RHWoWSync"
    directory.mkdir(parents=True, exist_ok=True)
    config_path = directory / "config.json"
    config = json.loads(config_path.read_text(encoding="utf-8")) if config_path.exists() else None
    try:
        startup_settings = load_settings(config)
    except SettingsError:
        startup_settings = load_settings(None)
    configure_logging(directory, startup_settings["logging"])
    root = tk.Tk()
    root.withdraw()
    instance = None
    try:
        instance = Instance(directory)
        Application(root, directory)
        root.mainloop()
    except (ValueError, KeyError, TypeError, OSError, sqlite3.Error) as error:
        LOGGER.error("Application failed: %s", error)
        messagebox.showerror("RH - WoW Forever Tools Sync", str(error), parent=root)
        raise SystemExit(1) from None
    finally:
        if instance:
            instance.close()


if __name__ == "__main__":
    main()
