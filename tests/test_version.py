import contextlib
import io
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from rh_wow_forever_sync import __version__
from rh_wow_forever_sync.ui import tray


class VersionTest(unittest.TestCase):
    def test_tray_and_runtime_check_use_package_version(self):
        output = io.StringIO()
        with patch.object(sys, "argv", ["RHWoWSync", "--check"]), contextlib.redirect_stdout(output):
            tray.main()

        self.assertEqual(tray.VERSION, __version__)
        self.assertEqual(json.loads(output.getvalue())["version"], __version__)
