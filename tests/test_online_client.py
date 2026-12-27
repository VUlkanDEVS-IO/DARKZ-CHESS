from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CLIENT = ROOT / "client" / "r36s"
sys.path.insert(0, str(CLIENT))

from darkz_online import OnlineClient
from darkz_chess import DarkzChess


class OnlineClientLifecycleTests(unittest.TestCase):
    def test_stop_game_invalidates_the_previous_game_identity(self):
        client = OnlineClient("test-token")
        client._active = True
        client._game_id = "same-game-id"

        client.stop_game()

        self.assertFalse(client._active)
        self.assertEqual(client._game_id, "")

    def test_join_matchmaking_sends_explicit_ranked_mode(self):
        client = OnlineClient("test-token")
        captured = {}

        def request(path, method="GET", payload=None, timeout=15):
            captured.update(path=path, method=method, payload=payload, timeout=timeout)
            return {"status": "waiting", "mode": "ranked"}

        client._request = request
        result = client.join_matchmaking(mode="ranked")

        self.assertEqual(result["mode"], "ranked")
        self.assertEqual(captured["path"], "/api/matchmaking/join")
        self.assertEqual(captured["method"], "POST")
        self.assertEqual(captured["payload"], {
            "base_ms": 600000, "increment_ms": 0, "mode": "ranked"
        })

    def test_join_matchmaking_defaults_to_casual_for_build002_compatibility(self):
        client = OnlineClient("test-token")
        captured = {}

        def request(path, method="GET", payload=None, timeout=15):
            captured["payload"] = payload
            return {"status": "waiting"}

        client._request = request
        client.join_matchmaking()

        self.assertEqual(captured["payload"], {
            "base_ms": 600000, "increment_ms": 0, "mode": "casual"
        })

    def test_board_orientation_maps_white_start_square(self):
        app = DarkzChess.__new__(DarkzChess)
        app.game_info = {"color": "w"}
        app.game_cursor_col = 4
        app.game_cursor_row = 6

        self.assertEqual(app._game_screen_to_square(), "e2")
        self.assertEqual(app._game_square_to_screen("e2"), (4, 6))

    def test_board_orientation_maps_black_start_square(self):
        app = DarkzChess.__new__(DarkzChess)
        app.game_info = {"color": "b"}
        app.game_cursor_col = 3
        app.game_cursor_row = 1

        self.assertEqual(app._game_screen_to_square(), "e2")
        self.assertEqual(app._game_square_to_screen("e2"), (3, 1))

    def test_stop_game_is_idempotent_without_an_open_socket(self):
        client = OnlineClient("test-token")
        client.stop_game()
        client.stop_game()

        self.assertFalse(client._active)
        self.assertEqual(client._game_id, "")
        self.assertFalse(client.send_game({"type": "ping"}))


if __name__ == "__main__":
    unittest.main(verbosity=2)
