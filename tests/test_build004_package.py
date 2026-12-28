import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile
import stat

ROOT = Path(__file__).resolve().parents[1]
BUILDER = ROOT / "packaging" / "r36s" / "build004" / "make_zip.py"


class Build004PackageTests(unittest.TestCase):
    def test_build004_zip_contains_pgn_studio_and_arm_engine(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            source = base / "client"
            (source / "engine").mkdir(parents=True)
            (source / "__pycache__").mkdir()
            for name in ("darkz_chess.py", "darkz_pgn.py", "darkz_analysis.py"):
                (source / name).write_text("# fixture\\n", encoding="utf-8")
            elf = bytearray(64)
            elf[:6] = bytes((0x7F, 0x45, 0x4C, 0x46, 2, 1))
            elf[18:20] = (183).to_bytes(2, "little")
            (source / "engine" / "stockfish").write_bytes(elf)
            (source / "__pycache__" / "ignored.pyc").write_bytes(b"ignored")
            output = base / "BUILD004.zip"

            result = subprocess.run(
                [sys.executable, str(BUILDER), str(source), str(output)],
                check=True, capture_output=True, text=True,
            )
            self.assertIn("BUILD004_ZIP_OK", result.stdout)
            with ZipFile(output) as archive:
                self.assertIsNone(archive.testzip())
                names = set(archive.namelist())
                for name in (
                    "DARKZ-CHESS/darkz_chess.py",
                    "DARKZ-CHESS/darkz_pgn.py",
                    "DARKZ-CHESS/darkz_analysis.py",
                    "DARKZ-CHESS/engine/stockfish",
                    "DARKZ-CHESS.sh",
                    "DARKZ-CHESS/DARKZ-CHESS.sh",
                    "DARKZ-CHESS/INSTALL-PT-BR.txt",
                ):
                    self.assertIn(name, names)
                self.assertFalse(any("__pycache__" in n or n.endswith(".pyc") for n in names))
                install = archive.read("DARKZ-CHESS/INSTALL-PT-BR.txt").decode("utf-8")
                self.assertIn("BUILD004", install)
                self.assertIn("PGN Studio", install)
                self.assertIn("Nenhum PGN ou FEN é enviado", install)
                for name in ("DARKZ-CHESS.sh", "DARKZ-CHESS/DARKZ-CHESS.sh"):
                    mode = archive.getinfo(name).external_attr >> 16
                    self.assertTrue(mode & stat.S_IXUSR)
                ports_root = base / "ports"
                archive.extractall(ports_root)
                self.assertTrue((ports_root / "DARKZ-CHESS.sh").is_file())
                self.assertTrue((ports_root / "DARKZ-CHESS" / "DARKZ-CHESS.sh").is_file())
                self.assertTrue((ports_root / "DARKZ-CHESS" / "darkz_chess.py").is_file())

    def test_builder_refuses_missing_source(self):
        with tempfile.TemporaryDirectory() as folder:
            missing = Path(folder) / "missing"
            output = Path(folder) / "out.zip"
            result = subprocess.run(
                [sys.executable, str(BUILDER), str(missing), str(output)],
                capture_output=True, text=True,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(output.exists())

    def test_builder_rejects_non_aarch64_stockfish(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "client"
            (source / "engine").mkdir(parents=True)
            elf = bytearray(64)
            elf[:6] = bytes((0x7F, 0x45, 0x4C, 0x46, 2, 1))
            elf[18:20] = (62).to_bytes(2, "little")
            (source / "engine" / "stockfish").write_bytes(elf)
            output = Path(folder) / "out.zip"
            result = subprocess.run(
                [sys.executable, str(BUILDER), str(source), str(output)],
                capture_output=True, text=True,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("AArch64", result.stderr)
            self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
