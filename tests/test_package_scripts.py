import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class PackageScriptPortabilityTests(unittest.TestCase):
    def test_audio_discovery_patterns_are_not_wrapped_in_posix_quotes(self):
        scripts = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))["scripts"]
        command = scripts["test:audio"]
        self.assertNotIn(
            "'",
            command,
            "npm runs scripts through cmd.exe on Windows; POSIX single quotes become literal pattern characters",
        )
        self.assertIn("-p test_audio_settings.py", command)
        self.assertIn("-p test_generated_sfx.py", command)


if __name__ == "__main__":
    unittest.main(verbosity=2)
