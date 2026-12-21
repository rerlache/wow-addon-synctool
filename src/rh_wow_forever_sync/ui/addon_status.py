# -*- coding: utf-8 -*-
"""Multi-addon status display UI component."""

import tkinter as tk
from tkinter import ttk
from typing import Dict, Any, Optional, Callable
from datetime import datetime

from ..utils.i18n import t


class AddonStatusPanel(ttk.Frame):
    """Panel for displaying and managing addon sync status."""

    def __init__(self, parent, on_addon_toggle: Optional[Callable] = None, **kwargs):
        """
        Initialize addon status panel.
        
        Args:
            parent: Parent widget
            on_addon_toggle: Callback for when addon is enabled/disabled
            **kwargs: Additional frame kwargs
        """
        super().__init__(parent, **kwargs)
        self.on_addon_toggle = on_addon_toggle
        self._addon_widgets = {}
        self._create_widgets()

    def _create_widgets(self):
        """Create UI elements."""
        # Header
        header_frame = ttk.Frame(self)
        header_frame.pack(fill=tk.X, padx=10, pady=10)

        ttk.Label(
            header_frame,
            text=t("label_active_addons"),
            font=("Arial", 10, "bold")
        ).pack(anchor=tk.W)

        # Info label
        ttk.Label(
            header_frame,
            text=t("label_one_pairing"),
            font=("Arial", 8),
            foreground="gray"
        ).pack(anchor=tk.W)

        # Addon list container
        self.addons_container = ttk.Frame(self)
        self.addons_container.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)

    def set_addons(self, addons: Dict[str, Dict[str, Any]]):
        """
        Update addon display.
        
        Args:
            addons: Dict of addon_id -> addon_info
        """
        # Clear existing widgets
        for widget in self.addons_container.winfo_children():
            widget.destroy()
        self._addon_widgets = {}

        if not addons:
            ttk.Label(
                self.addons_container,
                text=t("err_no_supported_addons"),
                foreground="gray"
            ).pack(anchor=tk.W, pady=5)
            return

        # Create widget for each addon
        for addon_id, addon_info in addons.items():
            self._add_addon_widget(addon_id, addon_info)

    def _add_addon_widget(self, addon_id: str, addon_info: Dict[str, Any]):
        """
        Create widget for a single addon.
        
        Args:
            addon_id: Addon identifier
            addon_info: Addon information dict
        """
        # Main addon frame
        addon_frame = ttk.Frame(self.addons_container, relief=tk.SUNKEN, borderwidth=1)
        addon_frame.pack(fill=tk.X, padx=5, pady=5)

        # Header: name + status
        header_frame = ttk.Frame(addon_frame)
        header_frame.pack(fill=tk.X, padx=10, pady=5)

        addon_name = addon_info.get("name", addon_id)
        addon_version = addon_info.get("version", "unknown")

        ttk.Label(
            header_frame,
            text=f"{addon_name} v{addon_version}",
            font=("Arial", 9, "bold")
        ).pack(side=tk.LEFT)

        # Status badge
        status_text = t("label_addon_enabled") if addon_info.get("enabled") else t("label_addon_disabled")
        status_color = "green" if addon_info.get("enabled") else "gray"

        status_label = ttk.Label(
            header_frame,
            text=status_text,
            foreground=status_color,
            font=("Arial", 8)
        )
        status_label.pack(side=tk.RIGHT)

        # Details frame
        details_frame = ttk.Frame(addon_frame)
        details_frame.pack(fill=tk.X, padx=10, pady=(0, 5))

        # Last sync info
        if "last_sync" in addon_info:
            last_sync_time = addon_info["last_sync"]
            if isinstance(last_sync_time, str):
                try:
                    last_sync_dt = datetime.fromisoformat(last_sync_time)
                    last_sync_str = last_sync_dt.strftime("%Y-%m-%d %H:%M:%S")
                except:
                    last_sync_str = last_sync_time
            else:
                last_sync_str = str(last_sync_time)

            ttk.Label(
                details_frame,
                text=t("label_addon_last_sync", last_sync_str),
                font=("Arial", 8),
                foreground="gray"
            ).pack(anchor=tk.W)

        # Sync info (addon-specific)
        if addon_id == "xpgoldtracker":
            if "characters_synced" in addon_info:
                info_text = t(
                    "xp_characters_synced",
                    addon_info["characters_synced"]
                )
                ttk.Label(
                    details_frame,
                    text=info_text,
                    font=("Arial", 8)
                ).pack(anchor=tk.W)

            if "snapshots_uploaded" in addon_info:
                info_text = t(
                    "xp_snapshots_uploaded",
                    addon_info["snapshots_uploaded"]
                )
                ttk.Label(
                    details_frame,
                    text=info_text,
                    font=("Arial", 8),
                    foreground="green"
                ).pack(anchor=tk.W)

            if "snapshots_failed" in addon_info and addon_info["snapshots_failed"] > 0:
                info_text = t(
                    "xp_snapshots_failed",
                    addon_info["snapshots_failed"]
                )
                ttk.Label(
                    details_frame,
                    text=info_text,
                    font=("Arial", 8),
                    foreground="red"
                ).pack(anchor=tk.W)

        # Error display
        if "error" in addon_info:
            ttk.Label(
                details_frame,
                text=f"Error: {addon_info['error']}",
                font=("Arial", 8),
                foreground="red"
            ).pack(anchor=tk.W)

        # Store reference
        self._addon_widgets[addon_id] = {
            "frame": addon_frame,
            "status_label": status_label,
        }

    def update_addon_status(self, addon_id: str, status: Dict[str, Any]):
        """
        Update displayed status for a single addon.
        
        Args:
            addon_id: Addon identifier
            status: Updated status dict
        """
        if addon_id not in self._addon_widgets:
            return

        widgets = self._addon_widgets[addon_id]
        status_text = t("label_addon_enabled") if status.get("enabled") else t("label_addon_disabled")
        status_color = "green" if status.get("enabled") else "gray"

        widgets["status_label"].config(text=status_text, foreground=status_color)


class AddonSyncResultsPanel(ttk.Frame):
    """Panel for displaying sync results for multiple addons."""

    def __init__(self, parent, **kwargs):
        """Initialize sync results panel."""
        super().__init__(parent, **kwargs)
        self._create_widgets()

    def _create_widgets(self):
        """Create UI elements."""
        # Header
        header_frame = ttk.Frame(self)
        header_frame.pack(fill=tk.X, padx=10, pady=10)

        ttk.Label(
            header_frame,
            text=t("label_sync_status"),
            font=("Arial", 10, "bold")
        ).pack(anchor=tk.W)

        # Results container
        self.results_container = ttk.Frame(self)
        self.results_container.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)

    def display_results(self, results: Dict[str, Any]):
        """
        Display sync results.
        
        Args:
            results: Sync result dict from orchestrator
        """
        # Clear existing
        for widget in self.results_container.winfo_children():
            widget.destroy()

        if not results:
            ttk.Label(
                self.results_container,
                text="No sync results available",
                foreground="gray"
            ).pack(anchor=tk.W)
            return

        # Overall summary
        total = results.get("uploaded", 0) + results.get("failed", 0)
        summary_text = f"Total: {total} | Uploaded: {results.get('uploaded', 0)} | Failed: {results.get('failed', 0)}"

        summary_color = "green" if results.get("failed", 0) == 0 else "red"
        ttk.Label(
            self.results_container,
            text=summary_text,
            font=("Arial", 9, "bold"),
            foreground=summary_color
        ).pack(anchor=tk.W, pady=5)

        # Addon-specific results
        for addon_id, addon_result in results.get("addons", {}).items():
            if addon_result.get("success") is False:
                # Error case
                error_text = f"{addon_id}: ERROR - {addon_result.get('error', 'Unknown error')}"
                ttk.Label(
                    self.results_container,
                    text=error_text,
                    font=("Arial", 8),
                    foreground="red"
                ).pack(anchor=tk.W)
            else:
                # Success case
                addon_name = addon_id.upper()
                result_text = (
                    f"{addon_name}: "
                    f"Up={addon_result.get('uploaded', 0)} "
                    f"Fail={addon_result.get('failed', 0)}"
                )
                ttk.Label(
                    self.results_container,
                    text=result_text,
                    font=("Arial", 8)
                ).pack(anchor=tk.W)

        # Errors list
        if results.get("errors"):
            ttk.Separator(self.results_container, orient=tk.HORIZONTAL).pack(fill=tk.X, pady=5)
            ttk.Label(
                self.results_container,
                text="Errors:",
                font=("Arial", 8, "bold"),
                foreground="red"
            ).pack(anchor=tk.W)

            for error in results.get("errors", []):
                ttk.Label(
                    self.results_container,
                    text=f"• {error}",
                    font=("Arial", 8),
                    foreground="red"
                ).pack(anchor=tk.W, padx=10)


__all__ = ["AddonStatusPanel", "AddonSyncResultsPanel"]
