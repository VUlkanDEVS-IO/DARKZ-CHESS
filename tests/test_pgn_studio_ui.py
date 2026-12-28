from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
CLIENT = ROOT / "client" / "r36s"
sys.path.insert(0, str(CLIENT / "vendor"))
sys.path.insert(0, str(CLIENT))

import darkz_chess
from darkz_pgn import PgnStudy


PGN = """[Event "UI Navigation"]
[White "Alpha"]
[Black "Beta"]
[Result "*"]

1. e4 (1. d4 d5) e5 2. Nf3 *
"""


class PgnStudioUiTests(unittest.TestCase):
    def make_app(self):
        app = object.__new__(darkz_chess.DarkzChess)
        app.audio = SimpleNamespace(play=lambda event: None)
        app.study = None
        app.study_games = []
        app.study_mode = "browser"
        app.study_directory = None
        app.study_entries = []
        app.study_selection = 0
        app.study_rows = []
        app.study_scroll = 0
        app.study_error = ""
        app.toast = ""
        app.toast_until = 0
        return app

    def test_fen_rows_convert_piece_placement_for_board_renderer(self):
        rows = darkz_chess.DarkzChess._fen_rows(
            "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
        )
        self.assertEqual(rows[0], "rnbqkbnr")
        self.assertEqual(rows[1], "pppppppp")
        self.assertEqual(rows[2], "........")
        self.assertEqual(rows[6], "PPPPPPPP")
        self.assertEqual(rows[7], "RNBQKBNR")

    def test_browser_lists_directories_and_only_pgn_files(self):
        app = self.make_app()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "Studies").mkdir()
            (root / "game.pgn").write_text(PGN, encoding="utf-8")
            (root / "notes.txt").write_text(PGN, encoding="utf-8")
            app.study_directory = root
            app._study_refresh()
            kinds = [kind for kind, _ in app.study_entries]
            names = [path.name for _, path in app.study_entries]
            self.assertEqual(kinds, ["parent", "dir", "file"])
            self.assertIn("game.pgn", names)
            self.assertNotIn("notes.txt", names)

    def test_browser_navigation_scroll_and_open_pgn_review(self):
        app = self.make_app()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for index in range(14):
                (root / ("game-%02d.pgn" % index)).write_text(PGN, encoding="utf-8")
            app.study_directory = root
            app._study_refresh()
            app._study_navigate_vertical(1)
            self.assertEqual(app.study_selection, 1)
            self.assertEqual(app.study_scroll, 0)
            for _ in range(11):
                app._study_navigate_vertical(1)
            self.assertGreater(app.study_scroll, 0)
            app.study_selection = 0
            app._study_open_file(root / "game-00.pgn")
            self.assertEqual(app.study_mode, "review")
            self.assertEqual(app.study.ply, 0)
            self.assertEqual(app.study.board.fen().split()[0],
                             "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR")

    def test_dpad_selects_variation_and_board_position_changes(self):
        app = self.make_app()
        app.study_games = PgnStudy.from_text(PGN)[0]
        app._study_open_game(0)
        self.assertEqual(app.study.ply, 0)
        app._study_navigate_vertical(1)
        self.assertEqual(app.study.current_san, "e4")
        app._study_navigate_horizontal(1)
        self.assertEqual(app.study.current_san, "d4")
        self.assertEqual(app.study.board.turn, False)
        app._study_navigate_vertical(1)
        self.assertEqual(app.study.current_san, "d5")
        self.assertEqual(app.study.ply, 2)
        app._study_navigate_vertical(-1)
        self.assertEqual(app.study.current_san, "d4")

    def test_back_returns_from_review_to_file_browser(self):
        app = self.make_app()
        app.study_games = PgnStudy.from_text(PGN)[0]
        app._study_open_game(0)
        app._study_back()
        self.assertEqual(app.study_mode, "browser")
        self.assertIsNone(app.study)

    def test_multi_game_file_opens_game_picker(self):
        app = self.make_app()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "collection.pgn"
            path.write_text(PGN + "\n" + PGN.replace("Alpha", "Gamma"), encoding="utf-8")
            app._study_open_file(path)
            self.assertEqual(app.study_mode, "games")
            self.assertEqual(len(app.study_games), 2)
            app._study_navigate_vertical(1)
            app._study_activate()
            self.assertEqual(app.study_mode, "review")
            self.assertEqual(app.study.summary()["white"], "Gamma")

    def test_controller_navigation_routes_to_pgn_move_tree(self):
        app = self.make_app()
        app.study_games = PgnStudy.from_text(PGN)[0]
        app._study_open_game(0)
        app.stage = "app"
        app.page = "study"
        app._navigate_vertical(1)
        self.assertEqual(app.study.current_san, "e4")
        app._navigate_horizontal(1)
        self.assertEqual(app.study.current_san, "d4")

    def test_review_renderer_uses_selected_position_fen(self):
        app = self.make_app()
        app.study_games = PgnStudy.from_text(PGN)[0]
        app._study_open_game(0)
        app.study.next(0)
        app._study_sync_rows()
        captured = []
        app.g = SimpleNamespace(
            text=lambda *args, **kwargs: None,
            fill=lambda *args, **kwargs: None,
            border=lambda *args, **kwargs: None,
            copy=lambda *args, **kwargs: None,
        )
        app.settings = {"board_theme": "wood", "show_coordinates": False}
        app.boards = {"wood": object()}
        app.pieces = {}
        app._draw_board = lambda *args, **kwargs: captured.append(kwargs.get("fen"))
        app._panel = lambda *args, **kwargs: None
        app._draw_study()
        self.assertEqual(captured[0], app.study.board.fen())
        self.assertIn("e4", app.study.current_san)


if __name__ == "__main__":
    unittest.main(verbosity=2)
