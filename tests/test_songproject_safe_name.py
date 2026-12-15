# -*- coding: utf-8 -*-
"""Regression (audit #5): songproject.safe_name - Windows-safe names from
track titles containing Cyrillic, special characters and emoji."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from songproject import project_dir, safe_name  # noqa: E402


class SafeNameTest(unittest.TestCase):
    def test_cyrillic_is_preserved(self):
        self.assertEqual(safe_name("Ночной горизонт"), "Ночной_горизонт")

    def test_emoji_and_symbols_stripped(self):
        out = safe_name("Трек 🏆🔥 «Огонь»")
        self.assertNotIn("🏆", out)
        self.assertNotIn("🔥", out)
        self.assertNotIn("«", out)
        self.assertNotIn("»", out)
        self.assertIn("Трек", out)

    def test_illegal_windows_chars_replaced(self):
        out = safe_name('a/b\\c:d*e?f"g<h>i|j')
        for ch in '\\/:*?"<>|':
            self.assertNotIn(ch, out)

    def test_no_trailing_dots_or_spaces(self):
        out = safe_name("name...  ")
        self.assertFalse(out.endswith("."))
        self.assertFalse(out.endswith(" "))

    def test_reserved_device_names(self):
        self.assertNotEqual(safe_name("CON"), "CON")
        self.assertNotEqual(safe_name("nul.wav").split(".")[0].upper(), "NUL")
        self.assertNotEqual(safe_name("COM1"), "COM1")

    def test_length_cap(self):
        out = safe_name("x" * 500, max_len=100)
        self.assertLessEqual(len(out), 100)

    def test_empty_gets_fallback(self):
        self.assertEqual(safe_name("", fallback="track"), "track")
        self.assertEqual(safe_name("///***"), "track")
        self.assertEqual(safe_name(None, fallback="song"), "song")

    def test_no_path_traversal(self):
        out = safe_name("../../windows/system32")
        self.assertNotIn("..", out)
        self.assertNotIn("/", out)

    def test_project_dir_uses_safe_name(self):
        d = project_dir("../../evil", "/tmp/out")
        self.assertNotIn("..", d)
        self.assertTrue(d.replace("\\", "/").startswith("/tmp/out/projects/"))
        d2 = project_dir("Ночной горизонт", "/tmp/out")
        self.assertIn("Ночной_горизонт", d2)


if __name__ == "__main__":
    unittest.main()