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
        app.study_editor = None
        app.study_editor_text = ""
        app.study_eval_busy = False
        app.study_eval_result = None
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


    def test_comment_editor_commits_to_selected_tree_node(self):
        app = self.make_app()
        app.study_games = PgnStudy.from_text(PGN)[0]
        app._study_open_game(0)
        app._study_navigate_vertical(1)
        app.g = SimpleNamespace(s=SimpleNamespace(SDL_StartTextInput=lambda: None,
                                                  SDL_StopTextInput=lambda: None))
        app._study_edit_comment()
        app.study_editor_text = "Interesting move"
        app._study_finish_editor(True)
        self.assertEqual(app.study.current_comment, "Interesting move")
        self.assertTrue(app.study.dirty)
        self.assertIsNone(app.study_editor)

    def test_save_action_writes_reviewed_pgn_to_original_file(self):
        app = self.make_app()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "game.pgn"
            path.write_text(PGN, encoding="utf-8")
            app._study_open_file(path)
            app.study.next(0)
            app.study.add_comment("Saved note")
            app._study_save()
            restored = PgnStudy.from_file(path)[0][0]
            restored.next(0)
            self.assertEqual(restored.current_comment, "Saved note")
            self.assertFalse(app.study.dirty)

    def test_position_analysis_runs_in_worker_and_reports_result(self):
        app = self.make_app()
        app.study_games = PgnStudy.from_text(PGN)[0]
        app._study_open_game(0)
        app.messages = __import__("queue").Queue()
        app.study_eval_busy = False
        captured = []
        import darkz_chess
        original = darkz_chess.analyze_position
        darkz_chess.analyze_position = lambda fen, limit_ms=300: captured.append(fen) or {"available": True, "score": 25, "mate": None, "best_move": "e4"}
        try:
            app._study_analyze_position()
            import time
            deadline = time.time() + 2
            while app.messages.empty() and time.time() < deadline:
                time.sleep(0.01)
            kind, result, error = app.messages.get_nowait()
            self.assertEqual(kind, "study_eval")
            self.assertTrue(result["available"])
            self.assertEqual(captured[0], app.study.board.fen())
        finally:
            darkz_chess.analyze_position = original


    def test_r2_axis_starts_one_local_position_analysis_per_press(self):
        app = self.make_app()
        app.study_games = PgnStudy.from_text(PGN)[0]
        app._study_open_game(0)
        app.stage = "app"
        app.page = "study"
        app.modal = None
        app.axis_state = [0, 0]
        app.last_axis_event = None
        app.last_button_event = None
        app.last_text_event = None
        app.study_r2_pressed = False
        calls = []
        app._study_analyze_position = lambda: calls.append("analyze")
        axis = SimpleNamespace(axis=5, value=20000, which=0)
        event = SimpleNamespace(type=0x600, axis=axis)
        app.handle(event)
        app.handle(event)
        self.assertEqual(calls, ["analyze"])
        app.handle(SimpleNamespace(type=0x600, axis=SimpleNamespace(axis=5, value=0, which=0)))
        app.handle(event)
        self.assertEqual(calls, ["analyze", "analyze"])


    def test_virtual_keyboard_adds_text_and_supports_done_and_backspace(self):
        app = self.make_app()
        app.study_games = PgnStudy.from_text(PGN)[0]
        app._study_open_game(0)
        app.g = SimpleNamespace(s=SimpleNamespace(SDL_StartTextInput=lambda: None,
                                                  SDL_StopTextInput=lambda: None))
        app._study_edit_comment()
        app.study_keyboard_index = 0  # Q
        app._study_keyboard_activate()
        app.study_keyboard_index = 30  # SPACE
        app._study_keyboard_activate()
        app.study_keyboard_index = 1  # W
        app._study_keyboard_activate()
        self.assertEqual(app.study_editor_text, "Q W")
        app.study_editor_text = app.study_editor_text[:-1]
        app.study_keyboard_index = 32  # DONE
        app._study_keyboard_activate()
        self.assertEqual(app.study.current_comment, "Q ")
        self.assertIsNone(app.study_editor)


    def test_save_as_creates_new_file_without_overwriting_source(self):
        app = self.make_app()
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source.pgn"
            source.write_text(PGN, encoding="utf-8")
            app.study_directory = Path(directory)
            app._study_open_file(source)
            app.study.next(0)
            app.study.add_comment("Copy only")
            app.g = SimpleNamespace(s=SimpleNamespace(SDL_StartTextInput=lambda: None,
                                                      SDL_StopTextInput=lambda: None))
            app._study_save_as()
            app.study_editor_text = "annotated-copy"
            app._study_finish_editor(True)
            target = Path(directory) / "annotated-copy.pgn"
            self.assertTrue(target.exists())
            self.assertNotIn("Copy only", source.read_text(encoding="utf-8"))
            restored = PgnStudy.from_file(target)[0][0]
            restored.next(0)
            self.assertEqual(restored.current_comment, "Copy only")


    def test_l2_axis_opens_save_as_once_per_trigger_press(self):
        app = self.make_app()
        app.study_games = PgnStudy.from_text(PGN)[0]
        app._study_open_game(0)
        app.stage = "app"
        app.page = "study"
        app.modal = None
        app.last_axis_event = None
        app.last_button_event = None
        app.last_text_event = None
        calls = []
        app._study_save_as = lambda: calls.append("save_as")
        event = SimpleNamespace(type=0x600, axis=SimpleNamespace(axis=4, value=20000, which=0))
        app.handle(event)
        app.handle(event)
        self.assertEqual(calls, ["save_as"])
        app.handle(SimpleNamespace(type=0x600, axis=SimpleNamespace(axis=4, value=0, which=0)))
        app.handle(event)
        self.assertEqual(calls, ["save_as", "save_as"])

    def test_controller_dpad_and_b_drive_virtual_comment_keyboard(self):
        app = self.make_app()
        app.study_games = PgnStudy.from_text(PGN)[0]
        app._study_open_game(0)
        app.stage = "app"
        app.page = "study"
        app.modal = None
        app.last_axis_event = None
        app.last_button_event = None
        app.last_text_event = None
        app.g = SimpleNamespace(s=SimpleNamespace(SDL_StartTextInput=lambda: None,
                                                  SDL_StopTextInput=lambda: None))
        app._study_edit_comment()
        app.handle(SimpleNamespace(type=0x602, hat=SimpleNamespace(value=0x02)))
        self.assertEqual(app.study_keyboard_index, 1)
        app.handle(SimpleNamespace(type=0x603, button=SimpleNamespace(button=1, which=0, state=1)))
        self.assertEqual(app.study_editor_text, "W")
        app.handle(SimpleNamespace(type=0x603, button=SimpleNamespace(button=0, which=0, state=1)))
        self.assertEqual(app.study_editor_text, "")


if __name__ == "__main__":
    unittest.main(verbosity=2)
