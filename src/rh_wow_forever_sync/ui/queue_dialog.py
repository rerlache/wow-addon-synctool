"""Queue inspection and JSON editing window."""

import json
import sqlite3
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk

from ..core.synchronization.engine import SyncError
from ..core.synchronization.queue_editor import QueueEntry, list_entries, save_edit
from ..utils.i18n import t
from .theme import ACCENT_GOLD, BG_PRIMARY, BG_SECONDARY, BORDER_COLOR, TEXT_PRIMARY

QUEUE_MIN_SIZE = (760, 560)


class QueueDialog:
    def __init__(self, window: tk.Toplevel, directory: Path, binding: dict):
        self.window, self.directory, self.binding = window, directory, binding
        self.entries: list[QueueEntry] = []
        self.selected: QueueEntry | None = None
        self.selected_index: str | None = None

        window.configure(bg=BG_PRIMARY)
        buttons = tk.Frame(window, bg=BG_PRIMARY)
        buttons.pack(side="bottom", fill="x", padx=16, pady=(8, 16))
        self.refresh_button = tk.Button(
            buttons,
            text=t("queue_refresh"),
            command=self.refresh,
            bg=BG_SECONDARY,
            fg=TEXT_PRIMARY,
            activebackground=BORDER_COLOR,
            activeforeground=TEXT_PRIMARY,
            font=("Arial", 10),
            relief="flat",
            padx=12,
            pady=8,
            cursor="hand2",
        )
        self.refresh_button.pack(side="left")
        self.save_button = tk.Button(
            buttons,
            text=t("queue_save"),
            command=self.save,
            state="disabled",
            bg=ACCENT_GOLD,
            fg="#171710",
            disabledforeground="#706b5e",
            activebackground="#e9cf92",
            activeforeground="#171710",
            font=("Arial", 10, "bold"),
            relief="flat",
            padx=12,
            pady=8,
            cursor="hand2",
        )
        self.save_button.pack(side="right")

        panel = tk.Frame(window, bg=BG_PRIMARY)
        panel.pack(fill="both", expand=True, padx=16, pady=(16, 0))
        panel.columnconfigure(0, weight=1)
        panel.rowconfigure(1, weight=1, minsize=50)
        panel.rowconfigure(3, weight=3, minsize=80)
        tk.Label(
            panel,
            text=t("queue_help"),
            wraplength=700,
            justify="left",
            anchor="w",
            bg=BG_PRIMARY,
            fg=TEXT_PRIMARY,
            font=("Arial", 10),
        ).grid(row=0, column=0, sticky="ew", pady=(0, 12))

        style = ttk.Style(window)
        for element in ("Treeheading.cell", "Treeheading.border"):
            name = "Queue." + element
            if name not in style.element_names():
                style.element_create(name, "from", "clam", element)
        style.layout(
            "Queue.Treeview.Heading",
            [
                ("Queue.Treeheading.cell", {"sticky": "nswe"}),
                (
                    "Queue.Treeheading.border",
                    {
                        "sticky": "nswe",
                        "children": [
                            (
                                "Treeheading.padding",
                                {
                                    "sticky": "nswe",
                                    "children": [
                                        ("Treeheading.image", {"side": "right", "sticky": ""}),
                                        ("Treeheading.text", {"sticky": "we"}),
                                    ],
                                },
                            ),
                        ],
                    },
                ),
            ],
        )
        style.configure(
            "Queue.Treeview",
            background=BG_SECONDARY,
            fieldbackground=BG_SECONDARY,
            foreground=TEXT_PRIMARY,
            bordercolor=BORDER_COLOR,
            borderwidth=0,
            font=("Arial", 9),
        )
        style.map("Queue.Treeview", background=[("selected", ACCENT_GOLD)], foreground=[("selected", "#171710")])
        style.configure(
            "Queue.Treeview.Heading",
            background=BORDER_COLOR,
            foreground=ACCENT_GOLD,
            relief="flat",
            font=("Arial", 9, "bold"),
        )
        style.map("Queue.Treeview.Heading", background=[("active", BG_SECONDARY)])

        tree_frame = tk.Frame(panel, bg=BG_PRIMARY)
        tree_frame.grid(row=1, column=0, sticky="nsew")
        tree_scroll = tk.Scrollbar(tree_frame, bg=BG_SECONDARY, activebackground=ACCENT_GOLD)
        tree_scroll.pack(side="right", fill="y")
        self.tree = ttk.Treeview(
            tree_frame,
            columns=("addon", "status", "description"),
            show="headings",
            height=6,
            style="Queue.Treeview",
            yscrollcommand=tree_scroll.set,
        )
        tree_scroll.config(command=self.tree.yview)
        for column, heading, width in (
            ("addon", t("queue_addon"), 150),
            ("status", t("queue_status"), 100),
            ("description", t("queue_description"), 480),
        ):
            self.tree.heading(column, text=heading)
            self.tree.column(column, width=width)
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", self.select)

        tk.Label(
            panel, text=t("queue_json"), anchor="w", bg=BG_PRIMARY, fg=ACCENT_GOLD, font=("Arial", 9, "bold")
        ).grid(row=2, column=0, sticky="ew", pady=(12, 4))
        editor_frame = tk.Frame(panel, bg=BG_PRIMARY)
        editor_frame.grid(row=3, column=0, sticky="nsew")
        horizontal_scroll = tk.Scrollbar(
            editor_frame, orient="horizontal", bg=BG_SECONDARY, activebackground=ACCENT_GOLD
        )
        horizontal_scroll.pack(side="bottom", fill="x")
        scroll = tk.Scrollbar(editor_frame, bg=BG_SECONDARY, activebackground=ACCENT_GOLD)
        scroll.pack(side="right", fill="y")
        self.editor = tk.Text(
            editor_frame,
            wrap="none",
            undo=True,
            yscrollcommand=scroll.set,
            xscrollcommand=horizontal_scroll.set,
            bg=BG_SECONDARY,
            fg=TEXT_PRIMARY,
            insertbackground=ACCENT_GOLD,
            selectbackground=ACCENT_GOLD,
            selectforeground="#171710",
            font=("Consolas", 10),
            relief="flat",
            highlightthickness=1,
            highlightbackground=BORDER_COLOR,
        )
        self.editor.pack(fill="both", expand=True)
        scroll.config(command=self.editor.yview)
        horizontal_scroll.config(command=self.editor.xview)
        self.editor.configure(state="disabled")
        window.update_idletasks()
        window.minsize(
            max(QUEUE_MIN_SIZE[0], self.refresh_button.winfo_reqwidth() + self.save_button.winfo_reqwidth() + 48),
            QUEUE_MIN_SIZE[1],
        )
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
