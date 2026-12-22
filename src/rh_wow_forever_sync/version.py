# -*- coding: utf-8 -*-
"""
Centralized metadata for RH - WoW Forever Tools Sync.
Single source of truth for all version, author, and package information.

EDIT THIS FILE TO UPDATE:
- Version numbers
- Author information
- Copyright year
- Package description
- License information
"""

# ============================================================================
# VERSION
# ============================================================================
__version__ = "1.1.9"
__version_info__ = tuple(int(part) for part in __version__.split("-", 1)[0].split("."))

# ============================================================================
# AUTHOR & ORGANIZATION
# ============================================================================
__author__ = "Robin Handle"
__author_email__ = "robinhandle86@gmail.com"
__organization__ = "RH - WoW Forever Tools"

# ============================================================================
# PROJECT METADATA
# ============================================================================
__title__ = "RH - WoW Forever Tools Sync"
__project_name__ = "RHWoWSyncTool"
__description__ = "Windows sync companion for World of Warcraft addons"
__long_description__ = (
    "RH Forever Sync is a lightweight Windows application that keeps your "
    "WoW addon files synchronized across multiple installations or backup locations. "
    "Built for addon developers and power users."
)

# ============================================================================
# COPYRIGHT & LICENSE
# ============================================================================
__copyright__ = "Copyright (c) 2026 Robin Handle. All rights reserved."
__license__ = "Proprietary"

# ============================================================================
# PROJECT URLS
# ============================================================================
__url__ = "https://github.com/rerlache/wow-addon-synctool"
__repository__ = "rerlache/wow-addon-synctool"
__documentation_url__ = "https://github.com/rerlache/wow-addon-synctool/blob/main/README.md"
__issues_url__ = "https://github.com/rerlache/wow-addon-synctool/issues"

# ============================================================================
# PYTHON & PLATFORM REQUIREMENTS
# ============================================================================
__python_requires__ = ">=3.11"
__platforms__ = ["Windows"]

# ============================================================================
# DERIVED VALUES (Auto-Generated - Do NOT edit)
# ============================================================================


def _parse_version():
    """Parse semantic version into components."""
    parts = __version__.split("-", 1)[0].split(".")
    return {
        "major": int(parts[0]) if len(parts) > 0 else 0,
        "minor": int(parts[1]) if len(parts) > 1 else 0,
        "patch": int(parts[2]) if len(parts) > 2 else 0,
    }


def version_string():
    """Return version string (e.g., '1.0.0')."""
    return __version__


def full_version_string():
    """Return full version string with title (e.g., 'RH Forever Sync v1.0.0')."""
    return f"{__title__} v{__version__}"


def version_tuple():
    """Return version as tuple (major, minor, patch)."""
    return __version_info__


def metadata_dict():
    """Return all metadata as a dictionary."""
    return {
        "version": __version__,
        "version_info": __version_info__,
        "title": __title__,
        "project_name": __project_name__,
        "author": __author__,
        "author_email": __author_email__,
        "organization": __organization__,
        "copyright": __copyright__,
        "license": __license__,
        "description": __description__,
        "url": __url__,
        "repository": __repository__,
        "documentation": __documentation_url__,
        "issues": __issues_url__,
        "python_requires": __python_requires__,
        "platforms": __platforms__,
    }


# Version strings for use in various contexts
VERSION_STRING = full_version_string()
USER_AGENT = f"{__project_name__}/{__version__}"
FULL_VERSION_INFO = f"{__title__} v{__version__} ({__organization__})"

__all__ = [
    "__version__",
    "__version_info__",
    "__title__",
    "__author__",
    "__copyright__",
    "__license__",
    "__url__",
    "version_string",
    "full_version_string",
    "version_tuple",
    "metadata_dict",
    "VERSION_STRING",
    "USER_AGENT",
    "FULL_VERSION_INFO",
]







