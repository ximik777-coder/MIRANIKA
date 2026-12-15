# -*- coding: utf-8 -*-
"""Regression (audit #4): a single failing seamless seam must not disable the
remaining seams in glue_chunks (the old `break` left clicks and loudness dips
at every later chunk boundary)."""
import os
import sys
import unittest
from unittest import mock

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import audioops  # noqa: E402

SR = 44100


def _chunk(seed, dur=1.0):
    rng = np.random.default_rng(seed)
    n = int(SR * dur)
    return (0.3 * rng.standard_normal(n))[:, None].astype(np.float32)


class GlueSeamRecoveryTest(unittest.TestCase):
    def test_failed_seam_does_not_kill_later_seams(self):
        bufs = [_chunk(s) for s in range(4)]  # 3 seams
        real_condition = audioops._seamless_condition  # capture BEFORE patching
        calls = {"n": 0}

        def flaky_condition(a, b, sr, match_window_ms=1500):
            calls["n"] += 1
            if calls["n"] == 1:
                raise RuntimeError("EQ exploded on the first seam")
            return real_condition(a, b, sr, match_window_ms)

        with mock.patch.object(audioops, "_seamless_condition", flaky_condition):
            out = audioops.glue_chunks(bufs, SR, bpm=120.0, seamless=True)
        # `continue` must attempt ALL 3 seams; the old `break` stopped at 1
        self.assertEqual(calls["n"], 3)
        self.assertTrue(np.isfinite(out).all())
        self.assertGreater(len(out), SR)

    def test_all_seams_failing_still_glues(self):
        bufs = [_chunk(s) for s in range(3)]

        def boom(*a, **k):
            raise RuntimeError("no conditioning today")

        with mock.patch.object(audioops, "_seamless_condition", boom):
            out = audioops.glue_chunks(bufs, SR, bpm=120.0, seamless=True)
        self.assertTrue(np.isfinite(out).all())
        self.assertGreater(len(out), SR)


if __name__ == "__main__":
    unittest.main()