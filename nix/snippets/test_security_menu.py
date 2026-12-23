"""Regression tests for the CVE widget's never-stale contract.

The widget (``security-menu waybar``) must either show a count for the
*currently running* system closure, or a "scanning" state. It must never
present a report scanned against an older closure as the current count.
"""

import contextlib
import importlib.util
import io
import json
import pathlib
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location("security_menu", HERE / "security-menu.py")
sm = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(sm)

CRITICAL_ENTRY = {
    "name": "brotli-1.2.1",
    "pname": "brotli",
    "version": "1.2.1",
    "affected_by": ["CVE-2026-111497"],
    "cvssv3_basescore": {"CVE-2026-111497": 9.8},
    "description": {"CVE-2026-111497": "x"},
}


class StalenessTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = pathlib.Path(self.tmp.name)
        self.report = root / "latest.json"
        self.report.write_text(json.dumps([CRITICAL_ENTRY]))
        self._latest, self._latest_system, self._running = (
            sm.LATEST,
            sm.LATEST_SYSTEM,
            sm.RUNNING_SYSTEM,
        )
        sm.LATEST = self.report
        sm.LATEST_SYSTEM = root / "latest.system"
        sm.RUNNING_SYSTEM = root / "current-system"

    def tearDown(self):
        sm.LATEST, sm.LATEST_SYSTEM, sm.RUNNING_SYSTEM = (
            self._latest,
            self._latest_system,
            self._running,
        )

    def _waybar(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            sm.cmd_waybar(None)
        return json.loads(buf.getvalue())

    def test_stale_when_no_system_record(self):
        self.assertTrue(sm._is_stale())

    def test_stale_when_record_does_not_match_running(self):
        sm.LATEST_SYSTEM.write_text("/nix/store/older-system")
        self.assertTrue(sm._is_stale())

    def test_fresh_when_record_matches_running(self):
        sm.LATEST_SYSTEM.write_text(str(sm.RUNNING_SYSTEM.resolve()))
        self.assertFalse(sm._is_stale())

    def test_waybar_shows_scanning_when_stale(self):
        payload = self._waybar()
        self.assertEqual(payload["class"], "stale")
        self.assertIn("…", payload["text"])

    def test_waybar_shows_count_when_fresh(self):
        sm.LATEST_SYSTEM.write_text(str(sm.RUNNING_SYSTEM.resolve()))
        payload = self._waybar()
        self.assertEqual(payload["class"], "critical")
        self.assertNotIn("…", payload["text"])


if __name__ == "__main__":
    unittest.main()
