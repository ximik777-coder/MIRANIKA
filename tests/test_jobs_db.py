# -*- coding: utf-8 -*-
"""Regression (audit #5): output/jobs.db under concurrent access.

The old _jobs_db() leaked one SQLite connection every 4 s (sqlite3's `with con`
is a TRANSACTION manager, not a closer) and used the default rollback journal
with a 5 s timeout -> 'database is locked' when the UI polled while generation
progress was written. Now: WAL + busy_timeout + guaranteed close + a snapshot
lock that makes overlapping persist loops safe.
"""
import os
import sqlite3
import sys
import tempfile
import threading
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import studio  # noqa: E402


class JobsDbTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._old_db = studio.JOBS_DB
        studio.JOBS_DB = os.path.join(self._tmp.name, "jobs.db")
        self._jobs = dict(studio.ACTIVE_JOBS)
        studio.ACTIVE_JOBS.clear()

    def tearDown(self):
        studio.JOBS_DB = self._old_db
        studio.ACTIVE_JOBS.clear()
        studio.ACTIVE_JOBS.update(self._jobs)
        self._tmp.cleanup()

    def test_wal_mode_and_busy_timeout(self):
        with studio._jobs_db() as con:
            mode = con.execute("PRAGMA journal_mode").fetchone()[0]
            self.assertEqual(str(mode).lower(), "wal")
            busy = con.execute("PRAGMA busy_timeout").fetchone()[0]
            self.assertGreaterEqual(int(busy), 15000)

    def test_connection_is_closed_after_context(self):
        with studio._jobs_db() as con:
            pass
        # sqlite3 raises ProgrammingError on closed connections.
        with self.assertRaises(sqlite3.ProgrammingError):
            con.execute("SELECT 1")

    def test_snapshot_persists_and_restores(self):
        studio.ACTIVE_JOBS["j1"] = {"id": "j1", "title": "T", "stage": "Кусок 1/2",
                                    "started": 1.0, "log": ["x" * 100]}
        studio._jobs_snapshot()
        with studio._jobs_db() as con:
            rows = con.execute("SELECT id, data FROM jobs").fetchall()
        self.assertEqual(len(rows), 1)
        # 'log' must not be persisted
        self.assertNotIn("log", rows[0][1])
        # restore path
        studio.ACTIVE_JOBS.clear()
        studio._jobs_restore()
        self.assertIn("j1", studio.ACTIVE_JOBS)
        self.assertTrue(studio.ACTIVE_JOBS["j1"].get("dead"))

    def test_dead_jobs_removed_from_db(self):
        studio.ACTIVE_JOBS["dead1"] = {"id": "dead1", "dead": True}
        studio._jobs_snapshot()
        with studio._jobs_db() as con:
            rows = con.execute("SELECT id FROM jobs").fetchall()
        self.assertEqual(rows, [])

    def test_concurrent_snapshots_never_lock_out(self):
        """Two snapshot threads racing (persist loop slower than 4 s) must not
        raise 'database is locked' and must leave a consistent table."""
        errors = []

        def worker(n):
            try:
                for i in range(8):
                    studio.ACTIVE_JOBS[f"j{n}_{i}"] = {"id": f"j{n}_{i}", "stage": "s"}
                    studio._jobs_snapshot()
            except Exception as e:  # noqa: BLE001
                errors.append(e)

        threads = [threading.Thread(target=worker, args=(n,)) for n in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=30)
        self.assertEqual(errors, [])
        with studio._jobs_db() as con:
            n = con.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]
        self.assertEqual(n, 32)

    def test_snapshot_never_leaks_connections(self):
        """Old bug: every snapshot opened a connection and never closed it -
        one leaked fd every 4 s of studio uptime."""
        if not os.path.isdir("/proc/self/fd"):
            self.skipTest("no /proc/self/fd on this platform")
        before = self._fd_count()
        for _ in range(10):
            studio._jobs_snapshot()
        after = self._fd_count()
        self.assertLessEqual(after, before + 2,
                             "connections leak: jobs.db stays open after snapshot")

    def _fd_count(self):
        return len(os.listdir("/proc/self/fd"))


if __name__ == "__main__":
    unittest.main()