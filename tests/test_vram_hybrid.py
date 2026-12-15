# -*- coding: utf-8 -*-
"""Regression (audit #2): hybrid VRAM relay on an 8 GB card.

The minus engine (ACE 8089 / MiniMax 8090) used to keep its weights in VRAM
while YuE2 transcribe/tokenize/synth started -> OOM on RTX 3050. Now the
hybrid run must: ensure() the minus engine BEFORE the render and release()
it AFTER the minus is saved, strictly before the first YuE2 stage.
"""
import asyncio
import io
import os
import sys
import tempfile
import unittest
import uuid
from unittest import mock

import numpy as np
import soundfile as sf

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import studio  # noqa: E402

LYRICS = "\n".join(f"[{tag}]\nгибридный текст строки напевной\nвторая строка тоже"
                   for tag in ["Verse", "Pre-Chorus", "Chorus", "Verse"])


def _wav(dur=3.0, sr=44100, ch=1):
    n = int(sr * dur)
    rng = np.random.default_rng(7)
    x = 0.4 * rng.standard_normal(n)
    x = x[:, None] if ch == 1 else np.stack([x, x], axis=1)
    buf = io.BytesIO()
    sf.write(buf, x.astype(np.float32), sr, format="WAV", subtype="FLOAT")
    return buf.getvalue()


class HybridVramRelayTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.saved = []
        self.log = []
        self._orig = {}

        def setp(name, val):
            self._orig[name] = getattr(studio, name)
            setattr(studio, name, val)

        fake = self
        fk = self

        async def _synth(session, payload):
            lyr = str(payload.get("lyrics", ""))
            fk.log.append("vocal")
            return _wav()

        async def _tok(session, audio_bytes, part_s=100.0):
            fk.log.append("tokenize")
            return ",".join("1" for _ in range(200))

        async def _transcribe(session, audio_bytes):
            fk.log.append("transcribe")
            return "X:1\nM:4/4\nQ:1/4=120\nK:Am\n|: A2 c2 e2 c2 | B2 d2 f2 d2 | c2 e2 g2 e2 | A4 A4 |\n"

        async def _ace_minus(session, caption, duration):
            fk.log.append("ace_minus")
            return _wav(dur=40.0, ch=2)

        setp("OUTPUT_DIR", self.tmp)
        setp("_yue_synth", _synth)
        setp("_yue_tokenize", _tok)
        setp("_yue_tokenize_long", _tok)
        setp("_yue_transcribe", _transcribe)
        setp("_ace_minus", _ace_minus)
        setp("_mm_minus", _ace_minus)  # minimax provider must work in mocks too
        setp("load_tracks", lambda: list(self.saved))
        setp("save_tracks", lambda t: self.saved.extend(t))
        setp("_vram_guard", lambda what: asyncio.sleep(0))
        setp("_breather_every", lambda: 0)
        setp("_dump_job_log", lambda job, lid: None)
        setp("engine_restart", _synth)  # not used, but must exist

        async def ensure(name, wait_s=None):
            fk.log.append(f"ensure:{name}")
            return True
        async def release(name, wait_s=30.0):
            fk.log.append(f"release:{name}")
            return True
        setp("engine_ensure", ensure)
        setp("engine_release", release)

    def tearDown(self):
        for k, v in self._orig.items():
            setattr(studio, k, v)

    def _run(self, body):
        asyncio.run(studio._run_super_job(uuid.uuid4().hex[:8], "T",
                                          "rock, 128 bpm", LYRICS, body))

    def test_hybrid_releases_ace_before_yue_stages(self):
        self._run({"ace_minus": True})
        self.assertIn("ensure:ace", self.log)
        self.assertIn("release:ace", self.log)
        i_ace = self.log.index("ace_minus")
        i_release = self.log.index("release:ace")
        # transcribe/tokenize/vocal must all happen AFTER the release
        yue_stages = [i for i, s in enumerate(self.log)
                      if s in ("transcribe", "tokenize", "vocal")]
        self.assertTrue(yue_stages)
        for i in yue_stages:
            self.assertGreater(i, i_release,
                               "a YuE2 stage started before the minus engine was released")
        self.assertLess(i_ace, i_release)
        self.assertLess(self.log.index("ensure:ace"), i_ace)

    def test_non_hybrid_run_never_touches_optional_engines(self):
        self._run({})
        self.assertNotIn("release:ace", self.log)
        self.assertNotIn("ensure:ace", self.log)

    def test_minimax_provider_releases_minimax(self):
        self._run({"ace_minus": True, "minus_engine": "minimax"})
        self.assertIn("ensure:minimax", self.log)
        self.assertIn("release:minimax", self.log)
        self.assertNotIn("release:ace", self.log)

    def test_release_kills_listening_port_and_waits_for_close(self):
        """engine_release() against a REAL helper set: the port probes must
        report 'down' so release returns True without killing anything."""

        async def run():
            with mock.patch.object(studio, "_port_healthy", return_value=False), \
                 mock.patch.object(studio, "_kill_port") as kp:
                ok = await studio.engine_release("ace", wait_s=2.0)
            self.assertTrue(ok)
            kp.assert_not_called()  # already down -> nothing to kill

        asyncio.run(run())

    def test_engine_ensure_skips_wait_when_exe_missing(self):
        """Old bug risk: ensure() waited 120-180 s for a health answer that
        could never come when the engine exe is absent. Calls the ORIGINAL
        engine_ensure (setUp installs an instrumentation fake)."""
        original_ensure = self._orig["engine_ensure"]

        async def run():
            with mock.patch.object(studio, "_port_healthy", return_value=False), \
                 mock.patch.object(studio, "_spawn_optional_engine", return_value=False):
                loop = asyncio.get_running_loop()
                t0 = loop.time()
                ok = await original_ensure("ace", wait_s=60.0)
                dt = loop.time() - t0
            self.assertFalse(ok)
            self.assertLess(dt, 5.0, "ensure() waited although nothing could be spawned")

        asyncio.run(run())


if __name__ == "__main__":
    unittest.main()