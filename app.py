"""RH - WoW Forever Tools: Sync Client Windows tray entry point."""

import argparse
import base64
import importlib.metadata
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

from lua_data import read_saved
from sync import GUID, Api, Engine, Store, SyncError, atomic_write
from windows import Instance, protect

VERSION = "0.1.0"
LOGGER = logging.getLogger("RHWoWSync")
# Compact logo for tray and app icons
ICON_PATH = Path(__file__).resolve().parent / "RHWoWFToolsLogo-Compact.png"
WINDOW_ICON_PATH = Path(__file__).resolve().parent / "RHWoWFToolsLogo-Compact.ico"
# Header logo for in-app display (wider format)
HEADER_LOGO_PATH = Path(__file__).resolve().parent / "RHWoWFToolsLogo-Header.png"


def validate_paths(saved: Path, toc: Path) -> Path:
    saved, toc = saved.resolve(strict=True), toc.resolve(strict=True)
    # Validate SavedVariables path structure: WTF\Account\<ACCOUNT>\SavedVariables\<AddonName>.lua
    if (len(saved.parents) < 5 or saved.parent.name != "SavedVariables"
            or saved.parents[2].name != "Account" or saved.parents[3].name != "WTF"):
        raise SyncError("Choose WTF\\Account\\<ACCOUNT>\\SavedVariables\\<AddonName>.lua")
    
    addon_name = saved.stem  # Remove .lua extension
    client = saved.parents[4]
    toc_expected = client / "Interface" / "AddOns" / addon_name / f"{addon_name}.toc"
    
    if toc != toc_expected:
        raise SyncError(f"Addon and SavedVariables must belong to the same WoW installation ({addon_name})")
    
    lines = toc.read_text(encoding="utf-8-sig").splitlines()
    if "Core\\SyncInbox.lua" not in lines or "Core\\Sync.lua" not in lines:
        raise SyncError("Install the sync-enabled addon version, fully restart WoW, then /reload")
    
    inbox = toc.parent / "Core" / "SyncInbox.lua"
    if inbox.resolve(strict=True).parent != (toc.parent / "Core").resolve():
        raise SyncError("Inbox must be inside the selected addon's Core directory")
    return inbox


def icon_image(color: str) -> Image.Image:
    with Image.open(ICON_PATH) as source:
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
        root.iconbitmap(default=str(WINDOW_ICON_PATH))
        self.status = tk.StringVar(value="Nicht eingerichtet.")
        self.config_path = directory / "config.json"
        self.config = json.loads(self.config_path.read_text(encoding="utf-8")) if self.config_path.exists() else None
        self.last_notice = ""
        self.icon = pystray.Icon("RHWoWSync", icon_image("#d7ba78"), "RH - WoW Forever Tools Sync",
                                 menu=pystray.Menu(
                                     pystray.MenuItem("Status / Setup", lambda: self.events.put(("show", None)),
                                                      default=True),
                                     pystray.MenuItem("Sync Now", lambda: self.wake.set()),
                                     pystray.MenuItem("Pause / Resume", lambda: self.events.put(("pause", None))),
                                     pystray.MenuItem("Exit", lambda: self.events.put(("quit", None)))))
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
        window.iconbitmap(str(WINDOW_ICON_PATH))
        window.title("RH - WoW Forever Tools Sync " + VERSION)
        window.geometry("760x620")
        window.protocol("WM_DELETE_WINDOW", window.withdraw)
        
        # Add header with logo
        header = ttk.Frame(window)
        header.pack(fill="x", padx=16, pady=(16, 12))
        
        try:
            from PIL import ImageTk
            logo_img = Image.open(HEADER_LOGO_PATH)
            # Scale the logo to fit nicely (about 50 pixels high)
            logo_img.thumbnail((400, 50), Image.Resampling.LANCZOS)
            logo_photo = ImageTk.PhotoImage(logo_img)
            logo_label = ttk.Label(header, image=logo_photo)
            logo_label.image = logo_photo  # Keep a reference
            logo_label.pack(anchor="w")
        except Exception:
            # Fallback if logo can't be loaded
            ttk.Label(header, text="RH - WoW Forever Tools Sync", font=("Arial", 14, "bold")).pack(anchor="w")
        
        # Main content area
        panel = ttk.Frame(window, padding=16)
        panel.pack(fill="both", expand=True)
        ttk.Label(panel, textvariable=self.status, wraplength=700).pack(anchor="w", pady=(0, 12))
        if self.config:
            addon_name = Path(self.config['saved']).stem
            command = f"/rhaddonSync {self.config['connection']}"
            text = (
                f"API: {self.config['api']}\nAddon: {addon_name}\nSavedVariables: {self.config['saved']}\n\n"
                "In-game activation:\n" + command +
                "\nThen /reload. Web changes require an import /reload and another save for confirmation.\n\n"
                "Green: synced. Yellow: waiting/paused. Red: error.\n"
                "Saved file is checked every 2 seconds; web changes every 30 seconds.\n"
                "The tool never writes to SavedVariables directly.\n\n"
                "To disable: /rhaddonSync off, /reload and exit this tool.\n"
                "Revoke device access on the website if needed.\n\n"
                f"Local config, queue and logs: {self.directory}"
            )
            box = tk.Text(panel, height=20, wrap="word")
            box.insert("1.0", text)
            box.configure(state="disabled")
            box.pack(fill="both", expand=True)
            ttk.Button(panel, text="Sync Now", command=self.wake.set).pack(anchor="w", pady=8)
            return
        fields: dict[str, tk.StringVar] = {}
        defaults = {"api": "https://robin.fam-handle.at/WoWAddons/api/v1"}
        labels = (("api", "HTTPS API Base URL"),
                  ("code", "6-digit pairing code"), ("saved", "SavedVariables: <AddonName>.lua"),
                  ("toc", "Installed addon: <AddonName>.toc"))
        for key, label in labels:
            ttk.Label(panel, text=label).pack(anchor="w")
            row = ttk.Frame(panel)
            row.pack(fill="x", pady=(0, 8))
            fields[key] = tk.StringVar(value=defaults.get(key, ""))
            ttk.Entry(row, textvariable=fields[key], show="*" if key == "code" else "").pack(
                side="left", fill="x", expand=True)
            if key in ("saved", "toc"):
                ttk.Button(row, text="Browse", command=lambda name=key: fields[name].set(
                    filedialog.askopenfilename(parent=window, filetypes=[("All", "*.lua" if name == "saved" else "*.toc")])
                )).pack(side="right")
        consent = tk.BooleanVar(value=False)
        ttk.Checkbutton(panel, variable=consent, text=(
            "Sync all known characters of this WoW account and their data."
        )).pack(anchor="w", pady=8)

        def pair() -> None:
            try:
                if not consent.get():
                    raise SyncError("Explicit consent for the selected account is required")
                values = {key: value.get().strip() for key, value in fields.items()}
                saved, toc = Path(values["saved"]), Path(values["toc"])
                inbox = validate_paths(saved, toc)
                db = read_saved(saved)
                account_id = db.get("syncAccountId")
                if not isinstance(account_id, str) or not GUID.fullmatch(account_id):
                    raise SyncError("Update addon, fully restart WoW and /reload first")
                if not values["code"].isascii() or not values["code"].isdigit() or len(values["code"]) != 6:
                    raise SyncError("A six-digit pairing code is required")
                api = Api(values["api"])
                response = api.call("POST", "", {"code": values["code"], "deviceName": "RH - WoW Sync"}, pairing=True)
                token = response["token"]
                connection = response["connectionId"]
                Api(values["api"], connection, token)
                config = dict(api=values["api"], connection=connection, account=account_id,
                              saved=str(saved.resolve()), toc=str(toc.resolve()), inbox=str(inbox),
                              device=response["device"]["id"],
                              token=base64.b64encode(protect(token.encode("ascii"))).decode("ascii"))
                atomic_write(self.config_path, json.dumps(config, ensure_ascii=True, indent=2))
                self.config = config
                window.destroy()
                self.show()
                self.start()
            except (ValueError, KeyError, TypeError, OSError) as error:
                LOGGER.error("Pairing failed: %s", error)
                messagebox.showerror("RH - WoW Forever Tools Sync", str(error), parent=window)

        ttk.Button(panel, text="Pair and Start", command=pair).pack(anchor="w", pady=8)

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
                raise SyncError("Missing companion configuration")
            saved, toc = Path(config["saved"]), Path(config["toc"])
            inbox = validate_paths(saved, toc)
            if str(inbox) != config["inbox"]:
                raise SyncError("Configured inbox path changed")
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
                    self.status.set("Pausiert. Ein bereits laufender API-Aufruf kann noch enden.")
                    self.icon.icon = icon_image("#e0a020")
            elif action == "quit":
                self.stop.set()
                self.status.set("Shutting down; completing active file access/API calls.")
            elif action == "status":
                message, color = payload
                if self.paused.is_set():
                    message, color = "Paused. Last state: " + message, "#d7ba78"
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
        with Image.open(WINDOW_ICON_PATH) as icon:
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
