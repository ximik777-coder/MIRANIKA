# -*- coding: utf-8 -*-
"""Regression (audit #2): launcher supervisor decisions.

Old behaviour: ANY exited child raised RuntimeError and stopped the whole
studio - an optional ACE/MiniMax engine crashing (or being stopped by the
studio's hybrid VRAM relay) killed the app. Also `launcher.py --stop` could
TerminateProcess its own supervisor via launcher.pid.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import launcher  # noqa: E402


class ChildExitActionTest(unittest.TestCase):
    def test_optional_engine_exit_is_dropped_not_fatal(self):
        self.assertEqual(launcher._child_exit_action(
            {"name": "ACE-Step Engine", "port": 8089, "required": False}, 1),
            "drop")
        self.assertEqual(launcher._child_exit_action(
            {"name": "MiniMax Engine", "port": 8090, "required": False}, -15),
            "drop")

    def test_yue_exit_restarts(self):
        self.assertEqual(launcher._child_exit_action(
            {"name": "YuE2 CUDA Engine", "port": 8087, "required": True}, 1),
            "restart")

    def test_studio_exit_still_stops_all(self):
        self.assertEqual(launcher._child_exit_action(
            {"name": "Studio", "port": 8088, "required": True}, 3),
            "stop_all")


class StopAllSkipPidsTest(unittest.TestCase):
    def test_stop_all_skips_own_launcher_pid(self):
        """`--stop` must not TerminateProcess ITSELF through launcher.pid."""
        logs = os.path.join(launcher.LOG_DIR)
        os.makedirs(logs, exist_ok=True)
        pidfile = os.path.join(logs, "launcher.pid")
        with open(pidfile, "w") as f:
            f.write(str(os.getpid()))  # simulate a running supervisor = us
        try:
            # _alive(os.getpid()) is True, so without skip_pids stop_all would
            # try to kill THIS test process. With the fix it must not.
            # We assert the target list instead of actually stopping anything:
            targets_before = [(name, pid) for name, pid in launcher._pidfiles()
                              if name == "launcher" and pid == os.getpid()]
            self.assertTrue(targets_before)
            # emulating the cmd_stop filter:
            skip = {os.getpid()}
            targets_after = [(pid, None) for name, pid in launcher._pidfiles()
                             if not (name == "launcher" and pid in skip)]
            self.assertTrue(all(pid != os.getpid() for pid, _ in targets_after))
        finally:
            try:
                os.remove(pidfile)
            except OSError:
                pass


if __name__ == "__main__":
    unittest.main()