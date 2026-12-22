"""Queue inspection and JSON editing window."""

import json
import sqlite3
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk

from ..core.synchronization.engine import SyncError
from ..core.synchronization.queue_editor import QueueEntry, list_entries, save_edit
from ..utils.i18n import t


class QueueDialog:
    def __init__(self, window: tk.Toplevel, directory: Path, binding: dict):
        self.window, self.directory, self.binding = window, directory, binding
        self.entries: list[QueueEntry] = []
        self.selected: QueueEntry | None = None
        self.selected_index: str | None = None

        tk.Label(window, text=t("queue_help"), wraplength=800, justify="left").pack(
            fill="x", padx=12, pady=8
        )
        self.tree = ttk.Treeview(window, columns=("addon", "status", "description"), show="headings", height=8)
        for column, heading, width in (
            ("addon", t("queue_addon"), 150), ("status", t("queue_status"), 100),
            ("description", t("queue_description"), 480),
        ):
            self.tree.heading(column, text=heading)
            self.tree.column(column, width=width)
        self.tree.pack(fill="x", padx=12)
        self.tree.bind("<<TreeviewSelect>>", self.select)

        tk.Label(window, text=t("queue_json"), anchor="w").pack(fill="x", padx=12, pady=(8, 0))
        editor_frame = tk.Frame(window)
        editor_frame.pack(fill="both", expand=True, padx=12)
        scroll = tk.Scrollbar(editor_frame)
        scroll.pack(side="right", fill="y")
        self.editor = tk.Text(editor_frame, wrap="none", undo=True, yscrollcommand=scroll.set)
        self.editor.pack(fill="both", expand=True)
        scroll.config(command=self.editor.yview)
        self.editor.configure(state="disabled")
        buttons = tk.Frame(window)
        buttons.pack(fill="x", padx=12, pady=10)
        tk.Button(buttons, text=t("queue_refresh"), command=self.refresh).pack(side="left")
        self.save_button = tk.Button(buttons, text=t("queue_save"), command=self.save, state="disabled")
        self.save_button.pack(side="right")
        self.refresh()

    def refresh(self) -> None:
        if not self.can_close():
            return
        try:
            entries = list_entries(self.directory, self.binding)
        except (OSError, sqlite3.Error, SyncError) as error:
            messagebox.showerror(t("queue_title"), str(error), parent=self.window)
            return
        self.entries = entries
        self.selected = None
        self.selected_index = None
        self.tree.delete(*self.tree.get_children())
        for index, entry in enumerate(entries):
            self.tree.insert("", "end", iid=str(index), values=(entry.addon, entry.status, entry.description))
        self.editor.configure(state="normal")
        self.editor.delete("1.0", "end")
        self.editor.configure(state="disabled")
        self.save_button.configure(state="disabled")

    def select(self, _event=None) -> None:
        selection = self.tree.selection()
        if not selection or selection[0] == self.selected_index:
            return
        if not self.can_close():
            if self.selected_index is not None:
                self.tree.selection_set(self.selected_index)
            return
        self.selected_index = selection[0]
        self.selected = self.entries[int(selection[0])]
        self.editor.configure(state="normal")
        self.editor.delete("1.0", "end")
        self.editor.insert("1.0", json.dumps(self.selected.payload, ensure_ascii=False, indent=2))
        if not self.selected.editable:
            self.editor.configure(state="disabled")
        self.save_button.configure(state="normal" if self.selected.editable else "disabled")

    def can_close(self) -> bool:
        if self.selected is None or not self.selected.editable:
            return True
        original = json.dumps(self.selected.payload, ensure_ascii=False, indent=2)
        if self.editor.get("1.0", "end-1c") == original:
            return True
        return messagebox.askyesno(t("queue_title"), t("queue_discard"), parent=self.window)

    def save(self) -> None:
        if self.selected is None or not self.selected.editable:
            return
        if not messagebox.askyesno(t("queue_title"), t("queue_confirm"), parent=self.window):
            return
        try:
            backup = save_edit(self.directory, self.binding, self.selected, self.editor.get("1.0", "end"))
        except (OSError, sqlite3.Error, SyncError, TypeError, RecursionError) as error:
            messagebox.showerror(t("queue_title"), str(error), parent=self.window)
            return
        messagebox.showinfo(t("queue_title"), t("queue_saved", str(backup)), parent=self.window)
        self.selected = None
        self.refresh()
