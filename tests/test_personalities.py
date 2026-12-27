from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "client" / "r36s"))

from darkz_personalities import BOT_PROFILES, BotPersonality


class BotPersonalityTests(unittest.TestCase):
    def test_three_original_personalities_are_available(self):
        self.assertEqual(set(BOT_PROFILES), {"nova", "brasa", "nox"})
        for profile in BOT_PROFILES.values():
            self.assertTrue(profile["name"])
            for event in ("start", "capture", "check", "brilliant", "mistake", "win", "loss", "draw"):
                self.assertTrue(profile["lines"][event])

    def test_dialogue_is_optional_and_rate_limited(self):
        disabled = BotPersonality("nova", enabled=False)
        self.assertIsNone(disabled.choose_line("start", now=1))
        bot = BotPersonality("brasa", cooldown=8)
        self.assertIsNotNone(bot.choose_line("start", now=10))
        self.assertIsNone(bot.choose_line("capture", now=12))
        self.assertIsNotNone(bot.choose_line("capture", now=19))

    def test_unknown_profile_falls_back_to_nova(self):
        bot = BotPersonality("missing")
        self.assertEqual(bot.data["name"], "NOVA")


if __name__ == "__main__":
    unittest.main(verbosity=2)
