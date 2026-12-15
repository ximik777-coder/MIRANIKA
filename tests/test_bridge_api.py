# -*- coding: utf-8 -*-
"""Regression (audit #1, Critical): the 10 UI action methods used to be
indented inside StudioPoller instead of StudioClient, so every repaint /
cancel / restart / like / delete / AI-lyrics / download call from the desktop
shell failed with AttributeError. The bridge contract is now pinned by tests.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from desktop.bridge import StudioClient, StudioPoller, job_progress  # noqa: E402

# Every method the desktop shell calls on `app.client` (suno_app.py).
CLIENT_METHODS = (
    "health", "online", "sysload", "engines", "timeline", "score_get",
    "score_save", "spectrum", "terminate", "tracks", "generate", "rebuild",
    "repair_scan", "repair_apply", "ab_list", "ab_decide", "project_build",
    "project_get", "envcheck", "benchmark", "profiles_get", "profiles_set",
    "repaint", "engine_maxseq", "cancel", "engine_restart", "like", "delete",
    "clear", "ai_lyrics", "download",
)


class BridgeContractTest(unittest.TestCase):
    def test_client_has_every_ui_method(self):
        c = StudioClient()
        for name in CLIENT_METHODS:
            self.assertTrue(callable(getattr(c, name, None)),
                            f"StudioClient.{name} is missing - the UI would crash "
                            f"with AttributeError (bridge.py mis-indentation)")

    def test_poller_is_pure_snapshot(self):
        for name in ("repaint", "cancel", "engine_restart", "like", "delete",
                     "ai_lyrics", "profiles_set", "engine_maxseq", "download"):
            self.assertFalse(hasattr(StudioPoller, name),
                             f"StudioPoller.{name} must not exist - action "
                             f"methods belong to StudioClient")
        for name in ("snapshot", "kick", "start", "stop"):
            self.assertTrue(callable(getattr(StudioPoller, name, None)))

    def test_timeout_wrappers_restore_timeout(self):
        c = StudioClient(timeout=15)

        def boom(req, timeout):
            raise OSError("down")
        import urllib.request
        orig = urllib.request.urlopen
        urllib.request.urlopen = boom
        try:
            with self.assertRaises(Exception):
                c.engine_restart()
        finally:
            urllib.request.urlopen = orig
        self.assertEqual(c.timeout, 15)


if __name__ == "__main__":
    unittest.main()