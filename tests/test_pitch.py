"""Pitch mora split and high/low pattern (no network)."""

from __future__ import annotations

import unittest

from api.pitch import mora_list, pattern_name, pitch_pattern


class TestPitch(unittest.TestCase):
    def test_morae_yoon(self) -> None:
        self.assertEqual(mora_list("きょう"), ["きょ", "う"])
        self.assertEqual(mora_list("がっこう"), ["が", "っ", "こ", "う"])

    def test_heiban(self) -> None:
        self.assertEqual(pitch_pattern(3, 0), [0, 1, 1])
        self.assertEqual(pattern_name(3, 0), "平板")

    def test_atamadaka(self) -> None:
        self.assertEqual(pitch_pattern(3, 1), [1, 0, 0])
        self.assertEqual(pattern_name(3, 1), "头高")

    def test_nakadaka(self) -> None:
        self.assertEqual(pitch_pattern(4, 3), [0, 1, 1, 0])
        self.assertEqual(pattern_name(4, 3), "中高")

    def test_odaka(self) -> None:
        self.assertEqual(pitch_pattern(2, 2), [0, 1])
        self.assertEqual(pattern_name(2, 2), "尾高")
