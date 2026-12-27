import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
BUILDER = ROOT / "packaging" / "r36s" / "build003" / "make_zip.py"


class R36SPackageTests(unittest.TestCase):
    def test_zip_is_extractable_to_ports_root_and_identifies_build0031(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            source = base / "source"
            source.mkdir()
            (source / "darkz_chess.py").write_text("print('ok')\n", encoding="utf-8")
            output = base / "BUILD003.1.zip"
            subprocess.run(
                [sys.executable, str(BUILDER), str(source), str(output)],
                check=True,
                capture_output=True,
                text=True,
            )
            with ZipFile(output) as archive:
                names = set(archive.namelist())
                self.assertIn("DARKZ-CHESS/darkz_chess.py", names)
                self.assertIn("DARKZ-CHESS.sh", names)
                self.assertIn("DARKZ-CHESS/INSTALL-PT-BR.txt", names)
                install = archive.read("DARKZ-CHESS/INSTALL-PT-BR.txt").decode("utf-8")
                self.assertIn("BUILD003.1", install)
                self.assertNotIn("Worker BUILD003 ainda não publicado", install)


if __name__ == "__main__":
    unittest.main(verbosity=2)
