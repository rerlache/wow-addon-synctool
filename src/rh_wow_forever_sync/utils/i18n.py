"""Internationalization support for RH - WoW Forever Tools Sync."""

from typing import Literal

Language = Literal["de", "en"]

TRANSLATIONS = {
    "de": {
        # Window titles and menu items
        "app_title": "RH - WoW Forever Tools Sync",
        "app_description": "RH - WoW Forever Tools Windows Synchronisierungs-Begleiter",
        
        # Status messages
        "status_not_configured": "Nicht eingerichtet.",
        "status_device_revoked": "Gerätezugriff widerrufen. Bitte erneut koppeln. "
                                 "Alte Warteschlangen bleiben erhalten und werden nicht automatisch übertragen.",
        "status_configured": "Bereit zum Synchronisieren.",
        "status_syncing": "Synchronisiere...",
        "status_paused": "Synchronisierung unterbrochen.",
        "status_synced": "Synchronisiert: {}",
        "status_waiting": "wartet",
        "status_error": "Fehler",
        "status_paused_msg": "Pausiert. Ein bereits laufender API-Aufruf kann noch enden.",
        "status_shutting_down": "Herunterfahren; aktive Datei- und API-Zugriffe werden abgeschlossen.",
        "status_paused_last": "Pausiert. Letzter Status: ",
        
        # Buttons
        "btn_configure": "Konfigurieren",
        "btn_pause": "Pausieren",
        "btn_resume": "Fortsetzen",
        "btn_exit": "Beenden",
        "btn_ok": "OK",
        "btn_cancel": "Abbrechen",
        "btn_browse": "Durchsuchen...",
        "btn_pair": "Verbinden",
        "btn_pair_start": "Verbinden und Starten",
        "btn_disconnect": "Trennen",
        "btn_sync_now": "Jetzt Synchronisieren",
        
        # Messages
        "msg_select_forever_folder": "Wähle deinen '_forever_' Ordner (oder Game Edition Ordner)",
        "msg_api_url": "Web API Base URL (z.B. https://api.example.com)",
        "msg_pairing_code": "Pairing Code vom Web Portal",
        "msg_connection_string": "Verbindungs-String (kopiere ins Spiel)",
        
        # Errors
        "err_title": "RH - WoW Forever Tools Sync",
        "err_select_folder": "Wähle bitte einen '_forever_' Ordner",
        "err_select_account": "Bitte wähle einen WoW-Accountordner aus",
        "err_folder_validation": "Ordner-Validierung fehlgeschlagen: {}",
        "err_no_addon": "Kein Addon mit Sync-Unterstützung gefunden",
        "err_dpapi_failed": "Windows DPAPI Verschlüsselung fehlgeschlagen",
        "err_already_running": "RHWoWSync läuft bereits im System Tray",
        "err_application_failed": "Anwendung fehlgeschlagen: {}",
        "err_consent_required": "Explizite Zustimmung für das ausgewählte Konto erforderlich",
        "err_update_addon": "Addon aktualisieren, WoW vollständig neu starten und /reload eingeben",
        "err_invalid_code": "Ein sechsstelliger Pairing-Code ist erforderlich",
        "err_missing_config": "Fehlende Companion-Konfiguration",
        "err_inbox_changed": "Konfigurierter Inbox-Pfad hat sich geändert",
        
        # Menus
        "menu_show": "Anzeigen",
        "menu_pause": "Pausieren/Fortsetzen",
        "menu_resume": "Fortsetzen",
        "menu_configure": "Konfigurieren",
        "menu_exit": "Beenden",
        
        # Configuration
        "config_title": "RH - WoW Forever Tools Sync - Konfiguration",
        "config_addon": "Addon",
        "config_forever_folder": "Forever Ordner",
        "config_api_base": "API Base URL",
        "config_device_name": "Geräte-Name",
        "config_pair_code": "Pairing Code",
        "config_connection": "Verbindungs-String",
        "config_language": "Sprache",
        
        # UI Elements
        "label_addon_info": "Addon-Informationen",
        "label_addon_name": "Addon Name:",
        "label_toc_path": "TOC Datei:",
        "label_saved_vars": "SavedVariables:",
        "label_sync_inbox": "Sync Inbox:",
        "label_sync_status": "Sync Status:",
        "label_device_paired": "Gerät gekoppelt:",
        "label_last_sync": "Letzte Synchronisierung:",
        "label_code": "6-stelliger Pairing-Code",
        "label_select_forever": "Wähle '_forever_' Ordner",
        "label_select_account": "WoW-Accountordner",
        "label_in_game_activation": "In-Game-Aktivierung",
        "label_reload": "Dann /reload eingeben",
        "label_web_import": "Web-Änderungen erfordern einen Import /reload und einen weiteren Speichern zur Bestätigung",
        "label_check_frequency": "Grün: synchronisiert. Gelb: wartet/pausiert. Rot: Fehler. Gespeicherte Datei wird alle 2 Sekunden überprüft; Web-Änderungen alle 30 Sekunden.",
        "label_no_direct_save": "Das Tool schreibt nie direkt in SavedVariables.",
        "label_disable": "Zum Deaktivieren",
        "label_disable_instruction": "/rhaddonSync off, /reload eingeben und dieses Tool beenden",
        "label_exit_tool": "",
        "label_revoke": "Geräte-Zugriff auf der Website widerrufen falls nötig.",
        "label_config_location": "Lokale Konfiguration, Warteschlange und Logs",
        
        # Addon selection
        "label_select_addons": "Addons zum Synchronisieren",
        "msg_select_folder_first": "Bitte wähle zuerst einen Ordner aus",
        
        # Notifications
        "notify_configured": "Konfiguration abgeschlossen",
        "notify_synced": "Synchronisierung abgeschlossen",
        "notify_sync_error": "Synchronisierungsfehler: {}",
        "notify_connection_lost": "Verbindung zum Server unterbrochen",
        "notify_connection_restored": "Verbindung wiederhergestellt",
        
        # Consent
        "consent_text": "Synchronisiere alle bekannten Charaktere dieses WoW-Kontos und ihre Daten.",
    },
    "en": {
        # Window titles and menu items
        "app_title": "RH - WoW Forever Tools Sync",
        "app_description": "RH - WoW Forever Tools Windows sync companion",
        
        # Status messages
        "status_not_configured": "Not configured.",
        "status_device_revoked": "Device access revoked. Please pair again. "
                                 "Previous queues are preserved and are not transferred automatically.",
        "status_configured": "Ready to sync.",
        "status_syncing": "Syncing...",
        "status_paused": "Sync paused.",
        "status_synced": "Synced: {}",
        "status_waiting": "waiting",
        "status_error": "error",
        "status_paused_msg": "Paused. An active API call may still finish.",
        "status_shutting_down": "Shutting down; completing active file access/API calls.",
        "status_paused_last": "Paused. Last state: ",
        
        # Buttons
        "btn_configure": "Configure",
        "btn_pause": "Pause",
        "btn_resume": "Resume",
        "btn_exit": "Exit",
        "btn_ok": "OK",
        "btn_cancel": "Cancel",
        "btn_browse": "Browse...",
        "btn_pair": "Pair",
        "btn_pair_start": "Pair and Start",
        "btn_disconnect": "Disconnect",
        "btn_sync_now": "Sync Now",
        
        # Messages
        "msg_select_forever_folder": "Select your '_forever_' folder (or game edition folder)",
        "msg_api_url": "Web API base URL (e.g. https://api.example.com)",
        "msg_pairing_code": "Pairing code from web portal",
        "msg_connection_string": "Connection string (paste in-game)",
        
        # Errors
        "err_title": "RH - WoW Forever Tools Sync",
        "err_select_folder": "Please select a '_forever_' folder",
        "err_select_account": "Please select a WoW account folder",
        "err_folder_validation": "Folder validation failed: {}",
        "err_no_addon": "No addon with sync support found",
        "err_dpapi_failed": "Windows DPAPI encryption failed",
        "err_already_running": "RHWoWSync is already running in the system tray",
        "err_application_failed": "Application failed: {}",
        "err_consent_required": "Explicit consent for the selected account is required",
        "err_update_addon": "Update addon, fully restart WoW and /reload first",
        "err_invalid_code": "A six-digit pairing code is required",
        "err_missing_config": "Missing companion configuration",
        "err_inbox_changed": "Configured inbox path changed",
        
        # Menus
        "menu_show": "Show",
        "menu_pause": "Pause / Resume",
        "menu_resume": "Resume",
        "menu_configure": "Configure",
        "menu_exit": "Exit",
        
        # Configuration
        "config_title": "RH - WoW Forever Tools Sync - Configuration",
        "config_addon": "Addon",
        "config_forever_folder": "Forever Folder",
        "config_api_base": "API Base URL",
        "config_device_name": "Device Name",
        "config_pair_code": "Pairing Code",
        "config_connection": "Connection String",
        "config_language": "Language",
        
        # UI Elements
        "label_addon_info": "Addon Information",
        "label_addon_name": "Addon Name:",
        "label_toc_path": "TOC File:",
        "label_saved_vars": "SavedVariables:",
        "label_sync_inbox": "Sync Inbox:",
        "label_sync_status": "Sync Status:",
        "label_device_paired": "Device Paired:",
        "label_last_sync": "Last Sync:",
        "label_code": "6-digit pairing code",
        "label_select_forever": "Select '_forever_' folder",
        "label_select_account": "WoW account folder",
        "label_in_game_activation": "In-game activation",
        "label_reload": "Then /reload",
        "label_web_import": "Web changes require an import /reload and another save for confirmation",
        "label_check_frequency": "Green: synced. Yellow: waiting/paused. Red: error. Saved file is checked every 2 seconds; web changes every 30 seconds.",
        "label_no_direct_save": "The tool never writes to SavedVariables directly.",
        "label_disable": "To disable",
        "label_disable_instruction": "/rhaddonSync off, /reload and exit this tool",
        "label_exit_tool": "",
        "label_revoke": "Revoke device access on the website if needed.",
        "label_config_location": "Local config, queue and logs",
        
        # Addon selection
        "label_select_addons": "Addons to sync",
        "msg_select_folder_first": "Please select a folder first",
        
        # Notifications
        "notify_configured": "Configuration complete",
        "notify_synced": "Sync complete",
        "notify_sync_error": "Sync error: {}",
        "notify_connection_lost": "Connection to server lost",
        "notify_connection_restored": "Connection restored",
        
        # Consent
        "consent_text": "Sync all known characters of this WoW account and their data.",
    },
}


class I18n:
    """Simple internationalization manager."""
    
    def __init__(self, language: Language = "en"):
        self.language = language
        self.translations = TRANSLATIONS.get(language, TRANSLATIONS["en"])
    
    def set_language(self, language: Language) -> None:
        """Set the active language."""
        self.language = language
        self.translations = TRANSLATIONS.get(language, TRANSLATIONS["en"])
    
    def t(self, key: str, *args, **kwargs) -> str:
        """Translate a key to the active language.
        
        Args:
            key: Translation key
            *args: Positional format arguments
            **kwargs: Keyword format arguments
        
        Returns:
            Translated string with formatting applied
        """
        text = self.translations.get(key, key)
        
        # Apply formatting if arguments provided
        if args:
            try:
                return text.format(*args)
            except (IndexError, ValueError):
                return text
        elif kwargs:
            try:
                return text.format(**kwargs)
            except KeyError:
                return text
        
        return text
    
    def get_available_languages(self) -> dict[str, str]:
        """Get available languages."""
        return {
            "de": "Deutsch",
            "en": "English",
        }


# Global i18n instance
_i18n = I18n()


def set_language(language: Language) -> None:
    """Set the global language."""
    _i18n.set_language(language)


def t(key: str, *args, **kwargs) -> str:
    """Translate a key using the global i18n instance."""
    return _i18n.t(key, *args, **kwargs)


def get_language() -> Language:
    """Get the current language."""
    return _i18n.language
