# -*- coding: utf-8 -*-
"""Regression (audit #3): astra_sonification - WAV/ABC timing sync, full
8-note mapping, uint8 safety, adaptive threshold, end-of-buffer notes."""
import math
import os
import sys
import tempfile
import unittest

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from astra_sonification import AstraEngine  # noqa: E402


def _img(path, width=300, height=100, bright_top=True):
    a = np.zeros((height, width, 3), dtype=np.uint8)
    if bright_top:
        a[:height // 4, :, :] = (250, 120, 30)   # bright warm row near the top
    else:
        a[:, :, :] = (8, 8, 12)                  # deep-space dark frame
    Image.fromarray(a).save(path)
    return path


class AstraTimingTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.img = _img(os.path.join(self.tmp.name, "nasa.jpg"))
        self.eng = AstraEngine(self.img,
                               output_wav=os.path.join(self.tmp.name, "out.wav"),
                               output_abc=os.path.join(self.tmp.name, "out.abc"))

    def tearDown(self):
        self.tmp.cleanup()

    def _run(self, duration=20.0):
        arr, bright, dur = self.eng.load_and_process_image(
            target_duration=duration, target_width=300)
        events = self.eng.map_pixels_to_music(arr, bright, dur)
        self.eng.synthesize_audio(events, dur)
        self.eng.export_to_abc(events, dur)
        with open(self.eng.output_abc, encoding="utf-8") as f:
            return events, f.read()

    def test_abc_declares_tempo(self):
        _, abc = self._run()
        self.assertIn("Q:1/4=120", abc, "no Q: header - ABC timing is parser-dependent")
        self.assertIn("M:4/4", abc)
        self.assertIn("K:A", abc)
        self.assertTrue(abc.strip().startswith("X:1"))

    def test_abc_duration_matches_wav_grid(self):
        events, abc = self._run(duration=20.0)
        self.assertTrue(events)
        # rebuild the unit count the exporter used
        import re
        body = [ln for ln in abc.splitlines()
                if not (len(ln) >= 2 and ln[1] == ":" and ln[0].isalpha())]
        tokens = " ".join(body).replace("|]", " | ").split()
        n = 0
        for tok in tokens:
            if tok in ("|", "|]"):
                continue
            m = re.match(r"^[A-Ga-gz^_=]*(\d+)-?$", tok)  # trailing '-' = tie
            self.assertTrue(m, f"malformed ABC token: {tok!r}")
            n += int(m.group(1))
        quarter = self.eng.QUARTER_S
        self.assertLess(abs(n * quarter - 20.0), 1.0,
                        f"ABC length {n * quarter:.2f}s deviates from the WAV grid 20s")

    def test_full_octave_reachable(self):
        arr, bright, dur = self.eng.load_and_process_image(30, 300)
        # force a bright pixel at the very top row -> must map to note index 7
        arr2 = np.zeros((100, 300, 3), dtype=np.uint8)
        arr2[0, :, :] = (255, 255, 255)
        bright2 = np.mean(arr2, axis=2) / 255.0
        events = self.eng.map_pixels_to_music(arr2, bright2, 30.0)
        self.assertTrue(events)
        names = {e["note"] for e in events}
        self.assertIn("a", names, "top row never reached the octave note (old int() bug)")

    def test_uint8_no_wraparound(self):
        arr, bright, dur = self.eng.load_and_process_image(30, 300)
        events = self.eng.map_pixels_to_music(arr, bright, dur)
        for e in events:
            self.assertGreaterEqual(e["timbre"], -1.0)
            self.assertLessEqual(e["timbre"], 1.0)

    def test_dark_frame_still_produces_notes_or_silence_gracefully(self):
        dark = _img(os.path.join(self.tmp.name, "dark.jpg"), bright_top=False)
        eng = AstraEngine(dark,
                          output_wav=os.path.join(self.tmp.name, "d.wav"),
                          output_abc=os.path.join(self.tmp.name, "d.abc"))
        arr, bright, dur = eng.load_and_process_image(30, 300)
        events = eng.map_pixels_to_music(arr, bright, dur)
        eng.synthesize_audio(events, dur)     # must not raise
        eng.export_to_abc(events, dur)        # must not raise
        self.assertTrue(os.path.exists(eng.output_wav))
        self.assertTrue(os.path.exists(eng.output_abc))

    def test_end_note_is_trimmed_not_dropped(self):
        duration = 4.0
        events = [{"time": 3.5, "freq": 220.0, "amp": 0.9, "note": "E",
                   "timbre": 0.5, "pan": 0.0}]
        self.eng.synthesize_audio(events, duration)
        import soundfile as sf
        data, sr = sf.read(self.eng.output_wav, always_2d=True)
        tail = data[int(3.6 * sr):, :]
        self.assertGreater(float(np.max(np.abs(tail))), 1e-4,
                           "note near the buffer end was silently dropped")


if __name__ == "__main__":
    unittest.main()