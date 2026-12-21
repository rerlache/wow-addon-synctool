"""SagaLogSync Windows tray entry point."""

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
LOGGER = logging.getLogger("SagaLogSync")
ICON_PATH = Path(__file__).resolve().parent / "SagaLog.jpg"
WINDOW_ICON_PATH = Path(__file__).resolve().parent / "SagaLog.ico"


def validate_paths(saved: Path, toc: Path) -> Path:
    saved, toc = saved.resolve(strict=True), toc.resolve(strict=True)
    if (len(saved.parents) < 5 or saved.name != "SagaLog.lua" or saved.parent.name != "SavedVariables"
            or saved.parents[2].name != "Account" or saved.parents[3].name != "WTF"):
        raise SyncError("Choose WTF\\Account\\<ACCOUNT>\\SavedVariables\\SagaLog.lua")
    client = saved.parents[4]
    if toc != client / "Interface" / "AddOns" / "SagaLog" / "SagaLog.toc":
        raise SyncError("Addon and SavedVariables must belong to the same WoW installation")
    lines = toc.read_text(encoding="utf-8-sig").splitlines()
    if "Core\\SyncInbox.lua" not in lines or "Core\\Sync.lua" not in lines:
        raise SyncError("Install the sync-enabled addon, fully restart WoW, then /reload")
    inbox = toc.parent / "Core" / "SyncInbox.lua"
    if inbox.resolve(strict=True).parent != (toc.parent / "Core").resolve():
        raise SyncError("Inbox must be inside the selected addon")
    return inbox


def icon_image(color: str) -> Image.Image:
    with Image.open(ICON_PATH) as source:
        image = source.convert("RGBA").resize((64, 64), Image.Resampling.LANCZOS)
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
        self.icon = pystray.Icon("SagaLogSync", icon_image("#e0a020"), "SagaLogSync",
                                 menu=pystray.Menu(
                                     pystray.MenuItem("Status / Einrichtung", lambda: self.events.put(("show", None)),
                                                      default=True),
                                     pystray.MenuItem("Jetzt synchronisieren", lambda: self.wake.set()),
                                     pystray.MenuItem("Pause / Fortsetzen", lambda: self.events.put(("pause", None))),
                                     pystray.MenuItem("Beenden", lambda: self.events.put(("quit", None)))))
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
        window.title("SagaLogSync " + VERSION)
        window.geometry("760x510")
        window.protocol("WM_DELETE_WINDOW", window.withdraw)
        panel = ttk.Frame(window, padding=16)
        panel.pack(fill="both", expand=True)
        ttk.Label(panel, textvariable=self.status, wraplength=700).pack(anchor="w", pady=(0, 12))
        if self.config:
            text = (
                f"API: {self.config['api']}\nSavedVariables: {self.config['saved']}\n\n"
                "Im Spiel aktivieren:\n/sagalogsync " + self.config["connection"] +
                "\nDanach /reload. Webaenderungen brauchen einen Import-/reload und einen weiteren "
                "Speichervorgang fuer die Bestaetigung.\n\n"
                "Gruen: abgeglichen. Gelb: wartet/pausiert. Rot: Fehler.\n"
                "Gespeicherte Datei wird alle 2 Sekunden geprueft; Webaenderungen alle 30 Sekunden.\n"
                "Das Tool schreibt niemals in SavedVariables.\n\n"
                "Zum Deaktivieren: /sagalogsync off, /reload und Tool beenden.\n"
                "Geraet bei Bedarf auf der Website widerrufen.\n\n"
                f"Lokale Konfiguration, Warteschlange und Log: {self.directory}"
            )
            box = tk.Text(panel, height=20, wrap="word")
            box.insert("1.0", text)
            box.configure(state="disabled")
            box.pack(fill="both", expand=True)
            ttk.Button(panel, text="Jetzt synchronisieren", command=self.wake.set).pack(anchor="w", pady=8)
            return
        fields: dict[str, tk.StringVar] = {}
        defaults = {"api": "https://robin.fam-handle.at/WoWAddons/api/v1"}
        labels = (("api", "HTTPS-API-Basisadresse"),
                  ("code", "6-stelliger Verknuepfungscode"), ("saved", "SavedVariables: SagaLog.lua"),
                  ("toc", "Installiertes Addon: SagaLog.toc"))
        for key, label in labels:
            ttk.Label(panel, text=label).pack(anchor="w")
            row = ttk.Frame(panel)
            row.pack(fill="x", pady=(0, 8))
            fields[key] = tk.StringVar(value=defaults.get(key, ""))
            ttk.Entry(row, textvariable=fields[key], show="*" if key == "code" else "").pack(
                side="left", fill="x", expand=True)
            if key in ("saved", "toc"):
                ttk.Button(row, text="Auswaehlen", command=lambda name=key: fields[name].set(
                    filedialog.askopenfilename(parent=window, filetypes=[("SagaLog", "*.lua" if name == "saved" else "*.toc")])
                )).pack(side="right")
        consent = tk.BooleanVar(value=False)
        ttk.Checkbutton(panel, variable=consent, text=(
            "Alle bekannten Charaktere dieses WoW-Accounts und ihre Aufgaben synchronisieren."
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
                response = api.call("POST", "", {"code": values["code"], "deviceName": "SagaLogSync Windows"}, pairing=True)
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
                messagebox.showerror("SagaLogSync", str(error), parent=window)

        ttk.Button(panel, text="Verknuepfen und starten", command=pair).pack(anchor="w", pady=8)

    def start(self) -> None:
        if self.worker and self.worker.is_alive():
            return
        self.worker = threading.Thread(target=self.run, name="SagaLogSync", daemon=False)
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
                self.status.set("Wird beendet; laufender Dateizugriff/API-Aufruf wird abgeschlossen.")
            elif action == "status":
                message, color = payload
                if self.paused.is_set():
                    message, color = "Pausiert. Letzter Stand: " + message, "#e0a020"
                self.status.set(message)
                self.icon.title = ("SagaLogSync: " + message)[:127]
                self.icon.icon = icon_image(color)
                if color != "#30b060" and message != self.last_notice:
                    self.icon.notify(message, "SagaLogSync")
                    self.last_notice = message
        if self.stop.is_set() and (self.worker is None or not self.worker.is_alive()):
            self.icon.stop()
            self.root.destroy()
            return
        self.root.after(200, self.pump)


def main() -> None:
    parser = argparse.ArgumentParser(description="SagaLog Windows tray companion")
    parser.add_argument("--check", action="store_true", help="Check packaged runtime without starting the tray")
    args = parser.parse_args()
    if args.check:
        probe = b"SagaLogSync runtime check"
        if protect(protect(probe), decrypt=True) != probe:
            raise SyncError("DPAPI roundtrip failed")
        icon_image("#e0a020")
        with Image.open(WINDOW_ICON_PATH) as icon:
            icon.verify()
        print(json.dumps({"version": VERSION, "Pillow": importlib.metadata.version("Pillow"),
                          "pystray": importlib.metadata.version("pystray"), "dpapi": "ok"}))
        return
    if os.name != "nt":
        raise SystemExit("SagaLogSync requires Windows")
    directory = Path(os.environ["LOCALAPPDATA"]) / "SagaLogSync"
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
        messagebox.showerror("SagaLogSync", str(error), parent=root)
        raise SystemExit(1) from None
    finally:
        if instance:
            instance.close()


if __name__ == "__main__":
    main()
