from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "client" / "r36s"))

import chess_settings


class AudioSettingsTests(unittest.TestCase):
    def test_default_volume_and_muted_flag(self):
        self.assertEqual(chess_settings.DEFAULTS["sound_volume"], 70)
        self.assertFalse(chess_settings.DEFAULTS["sound_muted"])

    def test_volume_is_clamped_and_mute_is_boolean(self):
        with tempfile.TemporaryDirectory() as folder:
            old = os.environ.get("DARKZ_CHESS_SETTINGS_FILE")
            os.environ["DARKZ_CHESS_SETTINGS_FILE"] = str(Path(folder) / "settings.json")
            try:
                chess_settings.save_settings({"sound_volume": 900, "sound_muted": 1})
                saved = chess_settings.load_settings()
                self.assertEqual(saved["sound_volume"], 100)
                self.assertTrue(saved["sound_muted"])
                chess_settings.save_settings({"sound_volume": -20, "sound_muted": 0})
                saved = chess_settings.load_settings()
                self.assertEqual(saved["sound_volume"], 0)
                self.assertFalse(saved["sound_muted"])
            finally:
                if old is None:
                    os.environ.pop("DARKZ_CHESS_SETTINGS_FILE", None)
                else:
                    os.environ["DARKZ_CHESS_SETTINGS_FILE"] = old


class AudioDeviceFallbackTests(unittest.TestCase):
    def test_missing_sdl_audio_device_degrades_to_silence(self):
        from darkz_audio import AudioFeedback
        audio = AudioFeedback(sdl=object(), settings={"sound": True, "sound_volume": 80})
        self.assertFalse(audio.available)
        self.assertFalse(audio.play("move"))
        audio.close()
        self.assertFalse(audio.available)


class PCMScalingTests(unittest.TestCase):
    def test_scale_pcm16_handles_mute_full_and_half_volume(self):
        from darkz_audio import scale_pcm16
        raw = bytes((0x10, 0x27, 0xF0, 0xD8))
        self.assertEqual(scale_pcm16(raw, 0), bytes(4))
        self.assertEqual(scale_pcm16(raw, 100), raw)
        scaled = scale_pcm16(raw, 50)
        self.assertEqual(len(scaled), len(raw))
        self.assertEqual(int.from_bytes(scaled[:2], "little", signed=True), 5000)


if __name__ == "__main__":
    unittest.main(verbosity=2)
