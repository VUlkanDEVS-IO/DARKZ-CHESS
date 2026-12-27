from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "client" / "r36s"))

import chess
from darkz_bot import BOT_LEVELS, LocalBotGame


class FakeEngine:
    options = {"Threads": None, "Hash": None, "Skill Level": None}
    def __init__(self):
        self.config = None
        self.closed = False
    def configure(self, value):
        self.config = dict(value)
    def play(self, board, limit):
        return type("Result", (), {"move": next(iter(board.legal_moves))})()
    def quit(self):
        self.closed = True


class BrokenEngine(FakeEngine):
    def configure(self, value):
        raise RuntimeError("engine configure failed")


class LocalBotTests(unittest.TestCase):
    def test_three_difficulty_levels_are_defined(self):
        self.assertEqual(len(BOT_LEVELS), 3)
        self.assertEqual([row["name"] for row in BOT_LEVELS], ["FÁCIL", "NORMAL", "FORTE"])

    def test_initial_board_and_legal_targets(self):
        game = LocalBotGame(0, engine_path="/missing/stockfish")
        try:
            self.assertEqual(set(game.legal_targets("e2")), {"e3", "e4"})
            self.assertEqual(game.status()["turn"], "w")
            self.assertEqual(game.status()["ply"], 0)
            self.assertIn("[Result", game.status()["pgn"])
            self.assertEqual(game.engine_kind, "python")
        finally:
            game.close()

    def test_player_move_is_validated_and_saved(self):
        game = LocalBotGame(0, engine_path="/missing/stockfish")
        try:
            record = game.push_player_move("e2", "e4")
            self.assertEqual(record["san"], "e4")
            self.assertEqual(record["uci"], "e2e4")
            self.assertTrue(game.board.piece_at(chess.E4))
            with self.assertRaises(RuntimeError):
                game.push_player_move("e7", "e5")
        finally:
            game.close()

    def test_bot_returns_and_applies_a_legal_move(self):
        game = LocalBotGame(0, engine_path="/missing/stockfish")
        try:
            game.push_player_move("e2", "e4")
            uci = game.choose_bot_move()
            self.assertIsNotNone(uci)
            record = game.apply_bot_move(uci)
            self.assertEqual(record["uci"], uci)
            state = game.status()
            self.assertEqual(state["turn"], "w")
            self.assertEqual(state["ply"], 2)
            self.assertEqual(game.board.piece_at(chess.E4).piece_type, chess.PAWN)
        finally:
            game.close()

    def test_uci_engine_is_used_when_available(self):
        made = []
        def factory():
            engine = FakeEngine()
            made.append(engine)
            return engine
        game = LocalBotGame(2, engine_factory=factory)
        try:
            self.assertEqual(game.engine_kind, "uci")
            self.assertEqual(game.engine.config, {"Threads": 1, "Hash": 8, "Skill Level": 16})
            game.push_player_move("e2", "e4")
            uci = game.choose_bot_move()
            self.assertIn(uci, [move.uci() for move in game.board.legal_moves])
        finally:
            game.close()
        self.assertTrue(made[0].closed)

    def test_broken_uci_engine_falls_back_to_python_search(self):
        game = LocalBotGame(0, engine_factory=BrokenEngine)
        try:
            self.assertFalse(game.closed)
            self.assertIsNone(game.engine)
            self.assertEqual(game.engine_kind, "python")
            game.push_player_move("e2", "e4")
            self.assertIn(game.choose_bot_move(), [move.uci() for move in game.board.legal_moves])
        finally:
            game.close()

    def test_search_timeout_restores_the_original_board(self):
        game = LocalBotGame(0, engine_path="/missing/stockfish")
        try:
            before = game.board.fen()
            original = game._fallback_search
            def fail_below_root(depth, alpha, beta, deadline):
                if depth < 2:
                    raise TimeoutError("forced timeout")
                return original(depth, alpha, beta, deadline)
            game._fallback_search = fail_below_root
            with self.assertRaises(TimeoutError):
                game._fallback_search(2, -1000000, 1000000, 0)
            self.assertEqual(game.board.fen(), before)
            self.assertEqual(len(game.board.move_stack), 0)
        finally:
            game.close()

    def test_terminal_status_distinguishes_stalemate(self):
        game = LocalBotGame(0, engine_path="/missing/stockfish")
        try:
            game.board.set_fen("7k/5K2/6Q1/8/8/8/8/8 b - - 0 1")
            state = game.status()
            self.assertEqual(state["status"], "finished")
            self.assertEqual(state["result"], "1/2-1/2")
            self.assertEqual(state["result_reason"], "stalemate")
        finally:
            game.close()

    def test_move_metadata_records_correct_side_and_capture(self):
        game = LocalBotGame(0, engine_path="/missing/stockfish")
        try:
            player_move = game.push_player_move("e2", "e4")
            self.assertEqual(player_move["color"], "w")
            self.assertFalse(player_move["captured"])
            bot_move = game.apply_bot_move("d7d5")
            self.assertEqual(bot_move["color"], "b")
            self.assertFalse(bot_move["captured"])
            capture = game.push_player_move("e4", "d5")
            self.assertEqual(capture["color"], "w")
            self.assertTrue(capture["captured"])
        finally:
            game.close()

    def test_close_is_safe_and_prevents_more_moves(self):
        game = LocalBotGame(0, engine_path="/missing/stockfish")
        game.close()
        game.close()
        with self.assertRaises(RuntimeError):
            game.push_player_move("e2", "e4")


if __name__ == "__main__":
    unittest.main(verbosity=2)
