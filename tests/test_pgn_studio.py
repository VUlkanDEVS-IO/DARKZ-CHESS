from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "client" / "r36s"
sys.path.insert(0, str(APP / "vendor"))
sys.path.insert(0, str(APP))

from darkz_pgn import PgnError, PgnStudy


PGN_WITH_VARIATION = """[Event "Build004 PGN Test"]
[Site "Local"]
[Date "2026.12.27"]
[Round "1"]
[White "Alpha"]
[Black "Beta"]
[Result "*"]

1. e4 (1. d4 d5 2. c4) e5 2. Nf3 Nc6 *
"""


class PgnStudioCoreTests(unittest.TestCase):
    def test_imports_headers_mainline_and_full_variation_tree(self):
        studies, errors = PgnStudy.from_text(PGN_WITH_VARIATION)
        self.assertEqual(len(studies), 1)
        self.assertEqual(errors, [])
        study = studies[0]
        self.assertEqual(study.summary()["white"], "Alpha")
        self.assertEqual(study.summary()["plies"], 4)
        rows = study.tree_rows()
        self.assertEqual([row["san"] for row in rows], ["e4", "e5", "Nf3", "Nc6", "d4", "d5", "c4"])
        self.assertTrue(rows[0]["mainline"])
        self.assertTrue(rows[1]["mainline"])
        self.assertFalse(rows[4]["mainline"])
        self.assertEqual(study.board.fullmove_number, 1)

    def test_step_back_forward_and_choose_side_variation(self):
        study = PgnStudy.from_text(PGN_WITH_VARIATION)[0][0]
        study.next(0)
        self.assertEqual(study.current_san, "e4")
        self.assertEqual(study.board.fullmove_number, 1)
        study.previous()
        study.next(1)
        self.assertEqual(study.current_san, "d4")
        self.assertEqual(study.sibling_count(), 2)
        self.assertEqual(study.sibling_index(), 1)
        study.next()
        self.assertEqual(study.current_san, "d5")
        study.first()
        self.assertEqual(study.ply, 0)
        study.mainline_end()
        self.assertEqual(study.ply, 4)

    def test_imports_multiple_games_from_one_file(self):
        text = PGN_WITH_VARIATION + "\n" + PGN_WITH_VARIATION.replace("Alpha", "Gamma")
        studies, errors = PgnStudy.from_text(text)
        self.assertEqual(len(studies), 2)
        self.assertEqual(studies[1].summary()["white"], "Gamma")

    def test_export_and_save_preserve_variations_and_comments(self):
        study = PgnStudy.from_text(PGN_WITH_VARIATION)[0][0]
        study.next(1)
        study.add_comment("Good alternative")
        with tempfile.TemporaryDirectory() as directory:
            path = study.save(Path(directory) / "review")
            self.assertTrue(path.exists())
            self.assertEqual(path.suffix, ".pgn")
            self.assertFalse(study.dirty)
            restored = PgnStudy.from_file(path)[0][0]
            rows = restored.tree_rows()
            self.assertIn("d4", [row["san"] for row in rows])
            self.assertIn("Good alternative", restored.export())

    def test_rejects_empty_oversized_and_non_pgn_inputs(self):
        with self.assertRaises(PgnError):
            PgnStudy.from_text("  ")
        with self.assertRaises(PgnError):
            PgnStudy.from_text("x" * (2 * 1024 * 1024 + 1))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "notes.txt"
            path.write_text(PGN_WITH_VARIATION, encoding="utf-8")
            with self.assertRaises(PgnError):
                PgnStudy.from_file(path)

    def test_rejects_unreadable_or_invalid_pgn(self):
        with self.assertRaises(PgnError):
            PgnStudy.from_text("this is not a PGN game")


if __name__ == "__main__":
    unittest.main(verbosity=2)
