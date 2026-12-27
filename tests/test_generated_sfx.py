from __future__ import annotations

import importlib.util
import tempfile
import unittest
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("generate_sfx", ROOT / "tools" / "generate_sfx.py")
GENERATOR = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(GENERATOR)


class GeneratedSfxTests(unittest.TestCase):
    def test_all_sfx_are_original_mono_pcm_wav(self):
        with tempfile.TemporaryDirectory() as folder:
            files = GENERATOR.generate(folder)
            self.assertEqual(len(files), 7)
            for path in files:
                with wave.open(str(path), "rb") as stream:
                    self.assertEqual(stream.getnchannels(), 1)
                    self.assertEqual(stream.getsampwidth(), 2)
                    self.assertEqual(stream.getframerate(), 22050)
                    self.assertGreater(stream.getnframes(), 200)
                    self.assertLessEqual(stream.getnframes(), 16000)

    def test_sfx_output_is_bounded(self):
        for event in GENERATOR.PATTERNS:
            pcm = GENERATOR.synthesize(event)
            self.assertGreater(len(pcm), 0)
            self.assertEqual(len(pcm) % 2, 0)
        with self.assertRaises(ValueError):
            GENERATOR.synthesize("fireworks")


if __name__ == "__main__":
    unittest.main(verbosity=2)
