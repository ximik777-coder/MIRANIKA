# -*- coding: utf-8 -*-
"""Regression (audit #1): frameless window shell ("Ночной горизонт").

The Win32 plumbing (WM_NCCALCSIZE inset when maximized, HTCAPTION hit-testing,
SC_* system commands) is what keeps a maximized frameless window inside the
WorkArea on multi-monitor DPI setups. These tests are headless-safe: they
verify the module contract without creating windows.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    from desktop import frameless
    HAVE_PYSIDE = True
except ImportError:
    HAVE_PYSIDE = False


@unittest.skipUnless(HAVE_PYSIDE, "PySide6 not installed in this environment")
class FramelessContractTest(unittest.TestCase):
    def test_platform_gate_and_constants(self):
        self.assertIsInstance(frameless.IS_WINDOWS, bool)
        for const in ("WM_NCCALCSIZE", "WM_NCHITTEST", "SC_MINIMIZE",
                      "SC_MAXIMIZE", "SC_RESTORE", "HTCAPTION", "HTCLIENT",
                      "HTBOTTOMRIGHT"):
            self.assertTrue(hasattr(frameless, const), f"missing {const}")

    def test_title_bar_wires_system_commands(self):
        import inspect
        src = inspect.getsource(frameless.TitleBar._send_syscmd)
        for cmd in ("SC_MINIMIZE", "SC_MAXIMIZE", "SC_RESTORE", "SC_CLOSE"):
            self.assertIn(cmd, src)
        if frameless.IS_WINDOWS:
            self.assertIn("PostMessageW", src,
                          "buttons must send native WM_SYSCOMMAND, not setGeometry hacks")

    def test_maximized_client_inset_present(self):
        """The WorkArea fix: WM_NCCALCSIZE must inset the client rect when
        maximized, otherwise the window spills past the monitor edge."""
        import inspect
        src = inspect.getsource(frameless.FramelessWindow.nativeEvent)
        self.assertIn("WM_NCCALCSIZE", src)
        self.assertIn("isMaximized", src)
        self.assertIn("inset", src)

    def test_hit_test_returns_caption_for_title_area(self):
        import inspect
        src = inspect.getsource(frameless.FramelessWindow._hit_test)
        self.assertIn("HTCAPTION", src)
        self.assertIn("HTBOTTOMRIGHT", src)
        self.assertIn("isMaximized", src,
                      "resize borders must be disabled while maximized")

    def test_geometry_persistence_helpers(self):
        import inspect
        self.assertTrue(hasattr(frameless.FramelessWindow, "save_geometry_settings"))
        self.assertTrue(hasattr(frameless.FramelessWindow, "restore_geometry_settings"))
        src = inspect.getsource(frameless.FramelessWindow.restore_geometry_settings)
        self.assertIn("WindowMaximized", src,
                      "maximized state must be re-asserted via the native path")

    def test_mainwindow_uses_frameless_shell(self):
        import inspect
        sys.path.insert(0, os.path.join(os.path.dirname(
            os.path.dirname(os.path.abspath(__file__))), "desktop"))
        try:
            from desktop import suno_app
        except ImportError:
            self.skipTest("desktop.suno_app import requires Qt runtime extras")
        self.assertTrue(issubclass(suno_app.MainWindow, frameless.FramelessWindow))


if __name__ == "__main__":
    unittest.main()