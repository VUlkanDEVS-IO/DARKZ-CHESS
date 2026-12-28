from __future__ import annotations

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

CLIENT_DIR = Path(__file__).resolve().parents[1] / "client" / "r36s"
sys.path.insert(0, str(CLIENT_DIR))

import darkz_chess


class NavigationRegistryTests(unittest.TestCase):
    def test_native_resolution_is_640_by_480(self):
        self.assertEqual((darkz_chess.W, darkz_chess.H), (640, 480))

    def test_primary_navigation_contains_only_live_product_sections(self):
        self.assertEqual(
            darkz_chess.PAGES,
            ("home", "play", "study", "friends", "profile", "settings"),
        )
        self.assertEqual(len(darkz_chess.LABELS["pt-BR"]), len(darkz_chess.PAGES))
        self.assertEqual(len(darkz_chess.LABELS["en"]), len(darkz_chess.PAGES))

    def test_navigation_cycles_forward_and_backward(self):
        app = object.__new__(darkz_chess.DarkzChess)
        app.audio = SimpleNamespace(play=lambda event: None)
        app.selection = 0
        app.page = "home"
        app.page_selection = 0
        app.setting_index = 0
        app._study_open_browser = lambda: None

        app._change_page(1)
        self.assertEqual((app.page, app.selection), ("play", 1))

        app._change_page(1)
        self.assertEqual((app.page, app.selection), ("study", 2))

        app._change_page(1)
        self.assertEqual((app.page, app.selection), ("friends", 3))

        app._change_page(-1)
        self.assertEqual((app.page, app.selection), ("study", 2))

    def test_navigation_wraps_from_settings_to_home(self):
        app = object.__new__(darkz_chess.DarkzChess)
        app.audio = SimpleNamespace(play=lambda event: None)
        app.selection = darkz_chess.PAGES.index("settings")
        app.page = "settings"
        app.page_selection = 7
        app.setting_index = 2

        app._change_page(1)

        self.assertEqual(app.page, "home")
        self.assertEqual(app.selection, 0)
        self.assertEqual(app.page_selection, 0)

    def test_opening_settings_resets_setting_focus(self):
        app = object.__new__(darkz_chess.DarkzChess)
        app.audio = SimpleNamespace(play=lambda event: None)
        app.selection = darkz_chess.PAGES.index("profile")
        app.page = "profile"
        app.page_selection = 0
        app.setting_index = 2

        app._change_page(1)

        self.assertEqual(app.page, "settings")
        self.assertEqual(app.setting_index, 0)

    def test_back_from_friends_returns_to_home(self):
        app = object.__new__(darkz_chess.DarkzChess)
        app.audio = SimpleNamespace(play=lambda event: None)
        app.stage = "app"
        app.modal = None
        app.page = "friends"
        app.selection = darkz_chess.PAGES.index("friends")
        app.page_selection = 2

        self.assertTrue(app._back())
        self.assertEqual(app.page, "home")
        self.assertEqual(app.selection, 0)
        self.assertEqual(app.page_selection, 0)

    def test_friends_page_has_an_explicit_development_action_message(self):
        app = object.__new__(darkz_chess.DarkzChess)
        app.audio = SimpleNamespace(play=lambda event: None)
        app.stage = "app"
        app.modal = None
        app.page = "friends"
        captured = []
        app._toast = captured.append

        app._activate()

        self.assertEqual(len(captured), 1)
        self.assertIn("sociais", captured[0].lower())

    def test_play_mode_selection_maps_to_ranked_and_casual(self):
        app = object.__new__(darkz_chess.DarkzChess)
        app.audio = SimpleNamespace(play=lambda event: None)
        app.page_selection = 0
        self.assertEqual(app._selected_match_mode(), "ranked")
        app.page_selection = 1
        self.assertEqual(app._selected_match_mode(), "casual")

    def test_play_horizontal_navigation_cycles_five_modes(self):
        app = object.__new__(darkz_chess.DarkzChess)
        app.audio = SimpleNamespace(play=lambda event: None)
        app.page = "play"
        app.stage = "app"
        app.page_selection = 0
        app.match_state = "idle"

        for expected in (1, 2, 3, 4, 0):
            app._navigate_horizontal(1)
            self.assertEqual(app.page_selection, expected)
        app._navigate_horizontal(-1)
        self.assertEqual(app.page_selection, 4)

    def test_play_vertical_navigation_cycles_five_modes(self):
        app = object.__new__(darkz_chess.DarkzChess)
        app.audio = SimpleNamespace(play=lambda event: None)
        app.page = "play"
        app.stage = "app"
        app.page_selection = 0
        app.match_state = "idle"

        for expected in (1, 2, 3, 4, 0):
            app._navigate_vertical(1)
            self.assertEqual(app.page_selection, expected)


if __name__ == "__main__":
    unittest.main(verbosity=2)
