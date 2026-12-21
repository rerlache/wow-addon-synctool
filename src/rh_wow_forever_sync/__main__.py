# -*- coding: utf-8 -*-
"""RH - WoW Forever Tools Sync - Main entry point."""

import sys
from pathlib import Path

# Ensure src is in the path
SRC_PATH = Path(__file__).parent.parent
if str(SRC_PATH) not in sys.path:
    sys.path.insert(0, str(SRC_PATH))

from rh_wow_forever_sync.ui.tray import main

if __name__ == "__main__":
    main()
