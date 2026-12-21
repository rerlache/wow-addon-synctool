"""RH - WoW Forever Tools: Sync Client Windows tray entry point."""

import argparse
import base64
import importlib.metadata
import importlib.resources
import json
import logging
import logging.handlers
import os
import queue
import sqlite3
import sys
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import pystray
from PIL import Image, ImageDraw

from ..addons.sagalog.reader import read_saved
from ..core.synchronization.engine import GUID, Api, Engine, Store, SyncError, atomic_write
from ..utils.windows import Instance, protect
from ..utils.i18n import t, set_language, get_language
from ..version import __version__ as VERSION

LOGGER = logging.getLogger("RHWoWSync")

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
    if getattr(sys, 'frozen', False):
        # PyInstaller extracts to a temporary directory stored in _MEIPASS
        if hasattr(sys, '_MEIPASS'):
            base_path = Path(sys._MEIPASS) / "assets"
            if base_path.exists():
                _ASSETS_PATH = base_path
                return base_path
    
    # Last resort: assets might be in current directory
    cwd_assets = Path.cwd() / "assets"
    if cwd_assets.exists():
        _ASSETS_PATH = cwd_assets
        return cwd_assets
    
    raise RuntimeError(f"Assets directory not found (frozen={getattr(sys, 'frozen', False)}, _MEIPASS={getattr(sys, '_MEIPASS', 'N/A')})")

def _get_icon_path() -> Path:
    return _get_assets_path() / "RHWoWFToolsLogo-Compact.png"

def _get_window_icon_path() -> Path:
    return _get_assets_path() / "RHWoWFToolsLogo-Compact.ico"

def _get_header_logo_path() -> Path:
    return _get_assets_path() / "RHWoWFToolsLogo-Header.png"


def validate_addon_folder(forever_folder: Path) -> tuple[Path, Path, Path]:
    """Find .toc, .lua SavedVariables, and inbox from a _forever_ addon structure."""
    forever_folder = forever_folder.resolve(strict=True)
    
    if not forever_folder.is_dir() or forever_folder.name != "_forever_":
        raise SyncError(t("err_select_folder"))
    
    # Find .toc file in _forever_\Interface\addons\<AddonName>\
    addons_path = forever_folder / "Interface" / "addons"
    if not addons_path.exists():
        raise SyncError(t("err_folder_validation", "Interface\\addons folder not found in _forever_"))
    
    toc_files = list(addons_path.glob("*/*.toc"))
    if not toc_files:
        raise SyncError(t("err_no_addon"))
    if len(toc_files) > 1:
        raise SyncError(t("err_folder_validation", "Multiple addons found; ensure only one addon folder exists"))
    
    toc = toc_files[0]
    addon_name = toc.stem
    addon_folder = toc.parent
    
    # Validate .toc contains sync files
    lines = toc.read_text(encoding="utf-8-sig").splitlines()
    if "Core\\SyncInbox.lua" not in lines or "Core\\Sync.lua" not in lines:
        raise SyncError(t("err_folder_validation", "Install the sync-enabled addon version, fully restart WoW, then /reload"))
    
    # Find SavedVariables in _forever_\WTF\Account\<ACCOUNT>\SavedVariables\<AddonName>.lua
    wtf_path = forever_folder / "WTF" / "Account"
    if not wtf_path.exists():
        raise SyncError(t("err_folder_validation", "WTF\\Account folder not found in _forever_"))
    
    saved = None
    for account_path in wtf_path.glob("*"):
        if account_path.is_dir():
            saved_vars_path = account_path / "SavedVariables"
            if saved_vars_path.exists():
                lua_file = saved_vars_path / f"{addon_name}.lua"
                if lua_file.exists():
                    if saved and saved != lua_file:
                        raise SyncError(t("err_folder_validation", "Multiple WoW accounts found; ensure only one Account folder exists"))
                    saved = lua_file
    
    if not saved:
        raise SyncError(t("err_folder_validation", f"SavedVariables '{addon_name}.lua' not found"))
    
    # Validate inbox exists
    inbox = addon_folder / "Core" / "SyncInbox.lua"
    if not inbox.exists():
        raise SyncError(t("err_folder_validation", "Inbox not found in Core directory"))
    
    return saved, toc, inbox


def find_addon_files(forever_folder: Path, addon_slug: str) -> tuple[Path, Path, Path] | None:
    """Find addon files by slug in the _forever_ folder.
    
    Returns:
        Tuple of (saved_vars_path, toc_path, inbox_path) or None if not found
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
        wtf_path = forever_folder / "WTF" / "Account"
        if not wtf_path.exists():
            return None
        
        saved = None
        for account_path in wtf_path.glob("*"):
            if account_path.is_dir():
                saved_vars_path = account_path / "SavedVariables"
                if saved_vars_path.exists():
                    lua_file = saved_vars_path / f"{addon_name}.lua"
                    if lua_file.exists():
                        saved = lua_file
                        break
        
        if not saved:
            return None
        
        # Find inbox
        inbox = addon_folder / "Core" / "SyncInbox.lua"
        if not inbox.exists():
            return None
        
        return saved, toc, inbox
    except (OSError, ValueError):
        return None


def fetch_available_addons(api_base: str) -> list[dict]:
    """Fetch available addons from the API.
    
    Returns:
        List of dicts with 'id', 'slug', 'name', 'sync' keys
    """
    try:
        import urllib.request
        import urllib.error
        import json
        
        url = api_base.rstrip("/") + "/addons"
        request = urllib.request.Request(url, method="GET",
                                        headers={"Accept": "application/json",
                                                "User-Agent": "RHWoWSyncCompanion/1.0"})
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
        root.iconbitmap(default=str(_get_window_icon_path()))
        
        self.config_path = directory / "config.json"
        self.config = json.loads(self.config_path.read_text(encoding="utf-8")) if self.config_path.exists() else None
        
        # Load language from config BEFORE creating UI strings
        if self.config and "language" in self.config:
            set_language(self.config["language"])
        
        # Now create status with correct language
        self.status = tk.StringVar(value=t("status_not_configured"))
        self.last_notice = ""
        self.icon = pystray.Icon("RHWoWSync", icon_image("#d7ba78"), t("app_title"),
                                 menu=pystray.Menu(
                                     pystray.MenuItem(t("menu_show"), lambda: self.events.put(("show", None)),
                                                      default=True),
                                     pystray.MenuItem("Sync Now", lambda: self.wake.set()),
                                     pystray.MenuItem(t("menu_pause"), lambda: self.events.put(("pause", None))),
                                     pystray.MenuItem(t("menu_exit"), lambda: self.events.put(("quit", None)))))
        self.icon.run_detached()
        root.after(200, self.pump)
        if self.config:
            self.start()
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
        
        # Website-inspired color scheme
        BG_PRIMARY = "#111312"      # Dark background
        BG_SECONDARY = "#1a1c17"    # Slightly lighter for frames
        TEXT_PRIMARY = "#e8e4d8"    # Light beige text
        TEXT_SECONDARY = "#b7b7aa"  # Muted text
        ACCENT_GOLD = "#d7ba78"     # Website gold
        BORDER_COLOR = "#393a30"    # Border/divider color
        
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
            fallback_label = tk.Label(header, text=t("app_title"), 
                                     font=("Arial", 14, "bold"), fg=ACCENT_GOLD, bg=BG_PRIMARY)
            fallback_label.pack(anchor="w", padx=16, pady=12)
        
        # Separator line
        separator = tk.Frame(window, bg=BORDER_COLOR, height=1)
        separator.pack(fill="x")
        
        # Main content area
        panel = tk.Frame(window, bg=BG_PRIMARY)
        panel.pack(fill="both", expand=True, padx=16, pady=16)
        
        # Status label
        status_label = tk.Label(panel, textvariable=self.status, wraplength=700, 
                               fg=TEXT_PRIMARY, bg=BG_PRIMARY, font=("Arial", 10))
        status_label.pack(anchor="w", pady=(0, 12))
        
        if self.config:
            addon_name = Path(self.config['saved']).stem
            command = f"/rhaddonSync {self.config['connection']}"
            text = (
                f"API: {self.config['api']}\nAddon: {addon_name}\nSavedVariables: {self.config['saved']}\n\n"
                f"{t('label_in_game_activation')}:\n" + command +
                f"\n{t('label_reload')}. {t('label_web_import')}.\n\n"
                f"{t('status_synced')}: {t('status_waiting')}/{t('status_paused')}. {t('status_error')}.\n"
                f"{t('label_check_frequency')}\n"
                f"{t('label_no_direct_save')}\n\n"
                f"{t('label_disable')}: {t('label_disable_instruction')} {t('label_exit_tool')}\n"
                f"{t('label_revoke')}\n\n"
                f"{t('label_config_location')}: {self.directory}"
            )
            box = tk.Text(panel, height=14, wrap="word", bg=BG_SECONDARY, fg=TEXT_SECONDARY,
                         font=("Arial", 9), relief="flat", borderwidth=1, insertbackground=ACCENT_GOLD)
            box.insert("1.0", text)
            box.configure(state="disabled")
            box.pack(fill="both", expand=True, pady=(0, 12))
            
            # Language selection and Sync button row
            button_frame = tk.Frame(panel, bg=BG_PRIMARY)
            button_frame.pack(fill="x", pady=(0, 12))
            
            # Language selector
            lang_label = tk.Label(button_frame, text=t("config_language") + ":", fg=ACCENT_GOLD, 
                                 bg=BG_PRIMARY, font=("Arial", 9, "bold"))
            lang_label.pack(side="left", padx=(0, 8))
            
            current_lang = self.config.get("language", "de") if self.config else "de"
            lang_var = tk.StringVar(value=current_lang)
            
            def change_language(lang):
                set_language(lang)
                if self.config:
                    self.config["language"] = lang
                    atomic_write(self.config_path, json.dumps(self.config, ensure_ascii=True, indent=2))
                window.destroy()
                self.show()
            
            for lang_code, lang_name in [("de", "Deutsch"), ("en", "English")]:
                lang_radio = tk.Radiobutton(button_frame, text=lang_name, variable=lang_var, 
                                           value=lang_code,
                                           fg=TEXT_PRIMARY, bg=BG_PRIMARY, selectcolor=BG_SECONDARY,
                                           activebackground=BG_PRIMARY, activeforeground=ACCENT_GOLD,
                                           font=("Arial", 9),
                                           command=lambda lang=lang_code: change_language(lang))
                lang_radio.pack(side="left", padx=(0, 16))
            
            # Sync button with website styling
            sync_btn = tk.Button(button_frame, text=t("btn_sync_now"), command=self.wake.set,
                               bg=ACCENT_GOLD, fg="#171710", font=("Arial", 10, "bold"),
                               relief="flat", padx=12, pady=8, cursor="hand2",
                               activebackground="#e9cf92", activeforeground="#171710")
            sync_btn.pack(side="right")
            return
        
        # Setup mode - simplified form
        fields: dict[str, tk.StringVar] = {}
        labels_config = (("code", t("label_code")), 
                        ("folder", t("label_select_forever")))
        
        for key, label in labels_config:
            # Label
            label_widget = tk.Label(panel, text=label, fg=ACCENT_GOLD, bg=BG_PRIMARY,
                                   font=("Arial", 9, "bold"))
            label_widget.pack(anchor="w", pady=(12, 4))
            
            # Input row
            row = tk.Frame(panel, bg=BG_PRIMARY)
            row.pack(fill="x", pady=(0, 8))
            
            fields[key] = tk.StringVar(value="")
            entry = tk.Entry(row, textvariable=fields[key], show="*" if key == "code" else "",
                           bg=BG_SECONDARY, fg=TEXT_PRIMARY, font=("Arial", 10),
                           relief="flat", borderwidth=1, insertbackground=ACCENT_GOLD)
            entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
            
            if key == "folder":
                browse_btn = tk.Button(row, text=t("btn_browse"), 
                                      bg=BORDER_COLOR, fg=TEXT_SECONDARY, font=("Arial", 9),
                                      relief="flat", padx=8, pady=4, cursor="hand2",
                                      activebackground=ACCENT_GOLD, activeforeground="#171710",
                                      command=lambda: fields["folder"].set(
                                          filedialog.askdirectory(parent=window, title=t("msg_select_forever_folder"))
                                      ))
                browse_btn.pack(side="right")
        
        # Addons section - dynamically fetched from API
        addons_label = tk.Label(panel, text=t("label_select_addons"), fg=ACCENT_GOLD, bg=BG_PRIMARY,
                               font=("Arial", 9, "bold"))
        addons_label.pack(anchor="w", pady=(12, 4))
        
        # Create scrollable frame for addons
        addons_container = tk.Frame(panel, bg=BG_SECONDARY, highlightthickness=1,
                                    highlightbackground=BORDER_COLOR)
        addons_container.pack(fill="x", padx=0, pady=(0, 12))
        
        # Canvas with scrollbar for many addons
        addons_canvas = tk.Canvas(addons_container, bg=BG_SECONDARY, highlightthickness=0,
                                 height=120)
        scrollbar = tk.Scrollbar(addons_container, orient="vertical", bg=BG_PRIMARY,
                                activebackground=ACCENT_GOLD)
        addons_frame = tk.Frame(addons_canvas, bg=BG_SECONDARY)
        
        addons_frame.bind("<Configure>", lambda e: addons_canvas.configure(
            scrollregion=addons_canvas.bbox("all")))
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
            no_addons_label = tk.Label(addons_frame, 
                                      text="(API nicht verfügbar oder keine Addons)", 
                                      fg=TEXT_SECONDARY, bg=BG_SECONDARY, font=("Arial", 8))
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
                result = find_addon_files(Path(folder), addon_slug)
                if not result:
                    messagebox.showwarning(t("app_title"), 
                                          t("err_folder_validation", f"Addon '{addon_slug}' nicht in diesem Ordner gefunden"), 
                                          parent=window)
                    is_checked.set(False)
            except Exception as e:
                messagebox.showerror(t("app_title"), str(e), parent=window)
                is_checked.set(False)
        
        for addon in available_addons:
            if addon.get("sync", {}).get("supported"):
                addon_var = tk.BooleanVar(value=False)
                addon_vars[addon["slug"]] = addon_var
                
                addon_check = tk.Checkbutton(addons_frame, text=addon["name"], variable=addon_var,
                                            fg=TEXT_PRIMARY, bg=BG_SECONDARY, selectcolor=BG_PRIMARY,
                                            activebackground=BG_SECONDARY, activeforeground=ACCENT_GOLD,
                                            font=("Arial", 9),
                                            command=lambda slug=addon["slug"], var=addon_var: 
                                                   on_addon_toggle(slug, var))
                addon_check.pack(anchor="w", padx=8, pady=4)
        
        # Language selection
        lang_label = tk.Label(panel, text=t("config_language"), fg=ACCENT_GOLD, bg=BG_PRIMARY,
                             font=("Arial", 9, "bold"))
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
            lang_radio = tk.Radiobutton(lang_frame, text=lang_name, variable=lang_var, value=lang_code,
                                       fg=TEXT_PRIMARY, bg=BG_PRIMARY, selectcolor=BG_SECONDARY,
                                       activebackground=BG_PRIMARY, activeforeground=ACCENT_GOLD,
                                       font=("Arial", 9),
                                       command=lambda lang=lang_code: change_setup_language(lang))
            lang_radio.pack(anchor="w", side="left", padx=(0, 16))
        
        # Consent checkbox
        consent = tk.BooleanVar(value=False)
        consent_check = tk.Checkbutton(panel, variable=consent, 
                                       text=t("consent_text"),
                                       fg=TEXT_PRIMARY, bg=BG_PRIMARY, 
                                       selectcolor=BG_SECONDARY, activebackground=BG_PRIMARY,
                                       activeforeground=ACCENT_GOLD, font=("Arial", 10))
        consent_check.pack(anchor="w", pady=12)

        def pair() -> None:
            try:
                if not consent.get():
                    raise SyncError(t("err_consent_required"))
                values = {key: value.get().strip() for key, value in fields.items()}
                
                if not values["folder"]:
                    raise SyncError(t("err_select_folder"))
                
                # Get selected addons
                selected_addons = [slug for slug, var in addon_vars.items() if var.get()]
                if not selected_addons:
                    raise SyncError(t("err_no_addon"))
                
                # For now, use the first selected addon (can be extended later for multi-addon support)
                addon_slug = selected_addons[0]
                addon_files = find_addon_files(Path(values["folder"]), addon_slug)
                if not addon_files:
                    raise SyncError(t("err_folder_validation", f"Addon '{addon_slug}' nicht gefunden"))
                
                saved, toc, inbox = addon_files
                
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
                config = dict(api=api_base, connection=connection, account=account_id,
                              saved=str(saved.resolve()), toc=str(toc.resolve()), inbox=str(inbox),
                              device=response["device"]["id"],
                              token=base64.b64encode(protect(token.encode("ascii"))).decode("ascii"),
                              language=lang_var.get(),
                              selected_addons=selected_addons)
                atomic_write(self.config_path, json.dumps(config, ensure_ascii=True, indent=2))
                self.config = config
                window.destroy()
                self.show()
                self.start()
            except (ValueError, KeyError, TypeError, OSError) as error:
                LOGGER.error("Pairing failed: %s", error)
                messagebox.showerror(t("app_title"), str(error), parent=window)

        pair_btn = tk.Button(panel, text=t("btn_pair_start"), command=pair,
                            bg=ACCENT_GOLD, fg="#171710", font=("Arial", 10, "bold"),
                            relief="flat", padx=12, pady=8, cursor="hand2",
                            activebackground="#e9cf92", activeforeground="#171710")
        pair_btn.pack(anchor="w", pady=(12, 0))

    def start(self) -> None:
        if self.worker and self.worker.is_alive():
            return
        self.worker = threading.Thread(target=self.run, name="RHWoWSync", daemon=False)
        self.worker.start()

    def run(self) -> None:
        store = None
        try:
            config = self.config
            if config is None:
                raise SyncError(t("err_missing_config"))
            saved, toc = Path(config["saved"]), Path(config["toc"])
            # Validate by checking addon folder (via toc parent which is the addon folder)
            addon_folder = toc.parent
            _, _, inbox = validate_addon_folder(addon_folder)
            if str(inbox) != config["inbox"]:
                raise SyncError(t("err_inbox_changed"))
            token = protect(base64.b64decode(config["token"], validate=True), decrypt=True).decode("ascii")
            api = Api(config["api"], config["connection"], token)
            binding = {key: config[key] for key in ("api", "connection", "account", "device", "saved", "toc")}
            store = Store(self.directory / "queue.sqlite3", binding)
            engine = Engine(api, store, saved, inbox, config["account"], self.stop)
            next_web, signature = 0.0, None
            while not self.stop.is_set():
                if not self.paused.is_set():
                    current = None
                    try:
                        stat = saved.stat()
                        current = (stat.st_mtime_ns, stat.st_size)
                        if current != signature or time.monotonic() >= next_web or self.wake.is_set():
                            self.wake.clear()
                            message = engine.cycle()
                            signature, next_web = current, time.monotonic() + 30
                            color = "#e0a020" if store.state["pending"] else "#30b060"
                            self.events.put(("status", (message, color)))
                    except (ValueError, KeyError, TypeError, OSError, sqlite3.Error) as error:
                        LOGGER.error("Synchronization stopped/retrying: %s", error)
                        self.events.put(("status", (str(error), "#d04040")))
                        # Retry network and incomplete-file failures without a busy loop.
                        signature, next_web = current, time.monotonic() + 30
                self.stop.wait(2)
        except (ValueError, KeyError, TypeError, OSError, sqlite3.Error) as error:
            LOGGER.error("Companion could not start: %s", error)
            self.events.put(("status", (str(error), "#d04040")))
        finally:
            if store:
                store.close()
            self.events.put(("worker-stopped", None))

    def pump(self) -> None:
        while not self.events.empty():
            action, payload = self.events.get_nowait()
            if action == "show":
                self.show()
            elif action == "pause":
                if self.paused.is_set():
                    self.paused.clear()
                    self.wake.set()
                else:
                    self.paused.set()
                    self.status.set(t("status_paused_msg"))
                    self.icon.icon = icon_image("#e0a020")
            elif action == "quit":
                self.stop.set()
                self.status.set(t("status_shutting_down"))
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
        if self.stop.is_set() and (self.worker is None or not self.worker.is_alive()):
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
        print(json.dumps({"version": VERSION, "Pillow": importlib.metadata.version("Pillow"),
                          "pystray": importlib.metadata.version("pystray"), "dpapi": "ok"}))
        return
    if os.name != "nt":
        raise SystemExit("RH - WoW Forever Tools Sync requires Windows")
    directory = Path(os.environ["LOCALAPPDATA"]) / "RHWoWSync"
    directory.mkdir(parents=True, exist_ok=True)
    handler = logging.handlers.RotatingFileHandler(directory / "sync.log", maxBytes=262144, backupCount=2, encoding="utf-8")
    logging.basicConfig(level=logging.INFO, handlers=[handler], format="%(asctime)s %(levelname)s %(message)s")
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
