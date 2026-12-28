from __future__ import annotations

import io
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "client" / "r36s"
sys.path.insert(0, str(APP / "vendor"))
sys.path.insert(0, str(APP))

import chess
import chess.engine
import chess.pgn
import darkz_analysis


class FakePovScore:
    def __init__(self, centipawns):
        self.centipawns = int(centipawns)
    def white(self):
        return self
    def score(self, mate_score=100000):
        return self.centipawns
    def is_mate(self):
        return False


class FakeAnalysisEngine:
    options = {"Threads": None, "Hash": None}
    def __init__(self, scores):
        self.scores = list(scores)
        self.configuration = None
        self.limits = []
        self.closed = False
        self.positions = []
    def configure(self, options):
        self.configuration = dict(options)
    def analyse(self, board, limit):
        self.positions.append(board.fen())
        self.limits.append(limit.time)
        index = len(self.limits) - 1
        return {"score": FakePovScore(self.scores[index])}
    def quit(self):
        self.closed = True


def sample_pgn():
    board = chess.Board()
    for uci in ("e2e4", "e7e5", "g1f3", "b8c6"):
        board.push_uci(uci)
    game = chess.pgn.Game.from_board(board)
    game.headers["Result"] = "*"
    output = io.StringIO()
    print(game, file=output)
    return output.getvalue()


class LocalAnalysisTests(unittest.TestCase):
    def setUp(self):
        darkz_analysis.shutdown_position_engine()

    def tearDown(self):
        darkz_analysis.shutdown_position_engine()

    def test_analysis_uses_bounded_local_engine_and_classifies_both_sides(self):
        engine = FakeAnalysisEngine([100, 160, 0, -100])
        with patch.object(darkz_analysis, "find_engine", return_value="/fake/stockfish"):
            with patch.object(chess.engine.SimpleEngine, "popen_uci", return_value=engine) as start:
                result = darkz_analysis.analyze_pgn(sample_pgn(), limit_ms=250, max_plies=3)
        start.assert_called_once_with("/fake/stockfish", timeout=8.0)
        self.assertTrue(engine.closed)
        self.assertEqual(engine.configuration, {"Threads": 1, "Hash": 8})
        self.assertEqual(len(engine.positions), 3)
        self.assertEqual(engine.limits, [0.25, 0.25, 0.25])
        self.assertTrue(result["available"])
        self.assertTrue(result["local_only"])
        self.assertEqual(result["plies"], 3)
        self.assertEqual([item["key"] for item in result["moves"]], ["book", "good", "mistake"])
        self.assertEqual(result["counts"]["book"], 1)
        self.assertEqual(result["counts"]["good"], 1)
        self.assertEqual(result["counts"]["mistake"], 1)
        self.assertIn("3 lances analisados", result["summary"])

    def test_analysis_clamps_time_and_ply_limits(self):
        engine = FakeAnalysisEngine([0, 0, 0, 0])
        with patch.object(darkz_analysis, "find_engine", return_value="/fake/stockfish"):
            with patch.object(chess.engine.SimpleEngine, "popen_uci", return_value=engine):
                result = darkz_analysis.analyze_pgn(sample_pgn(), limit_ms=9000, max_plies=999)
        self.assertEqual(result["plies"], 4)
        self.assertTrue(all(value == 0.9 for value in engine.limits))

    def test_missing_engine_returns_explicit_offline_message(self):
        with patch.object(darkz_analysis, "find_engine", return_value=None):
            result = darkz_analysis.analyze_pgn(sample_pgn())
        self.assertFalse(result["available"])
        self.assertEqual(result["moves"], [])
        self.assertIn("Stockfish ARM64", result["reason"])

    def test_empty_or_whitespace_pgn_returns_unavailable(self):
        with patch.object(darkz_analysis, "find_engine", return_value="/fake/stockfish"):
            empty = darkz_analysis.analyze_pgn("")
            whitespace = darkz_analysis.analyze_pgn("   ")
        self.assertFalse(empty["available"])
        self.assertFalse(whitespace["available"])
        self.assertEqual(empty["plies"], 0)
        self.assertEqual(whitespace["plies"], 0)


    def test_position_analysis_uses_local_engine_and_selected_fen(self):
        class PositionScore:
            def pov(self, turn):
                self.turn = turn
                return self
            def score(self, mate_score=100000):
                return 35
            def mate(self):
                return None
        class PositionEngine(FakeAnalysisEngine):
            def analyse(self, board, limit):
                self.positions.append(board.fen())
                self.limits.append(limit.time)
                move = board.parse_san("e4")
                return {"score": PositionScore(), "pv": [move], "depth": 12}
        engine = PositionEngine([])
        fen = chess.Board().fen()
        with patch.object(darkz_analysis, "find_engine", return_value="/fake/stockfish"):
            with patch.object(chess.engine.SimpleEngine, "popen_uci", return_value=engine) as start:
                result = darkz_analysis.analyze_position(fen, limit_ms=300)
        start.assert_called_once_with("/fake/stockfish", timeout=8.0)
        self.assertFalse(engine.closed)
        self.assertEqual(engine.configuration, {"Threads": 1, "Hash": 8})
        self.assertEqual(engine.positions, [fen])
        darkz_analysis.shutdown_position_engine()
        self.assertTrue(engine.closed)
        self.assertEqual(engine.limits, [0.3])
        self.assertTrue(result["available"])
        self.assertTrue(result["local_only"])
        self.assertEqual(result["best_move"], "e4")
        self.assertEqual(result["score"], 35)

    def test_position_analysis_reuses_engine_process_across_positions(self):
        class ReusableScore(FakePovScore):
            def pov(self, turn):
                return self
            def mate(self):
                return None
        class ReusableEngine(FakeAnalysisEngine):
            def analyse(self, board, limit):
                self.positions.append(board.fen())
                self.limits.append(limit.time)
                return {"score": ReusableScore(18), "pv": [next(iter(board.legal_moves))], "depth": 9}
        engine = ReusableEngine([])
        with patch.object(darkz_analysis, "find_engine", return_value="/fake/stockfish"):
            with patch.object(chess.engine.SimpleEngine, "popen_uci", return_value=engine) as start:
                first = darkz_analysis.analyze_position(chess.Board().fen(), limit_ms=300)
                second_board = chess.Board()
                second_board.push_san("d4")
                second = darkz_analysis.analyze_position(second_board.fen(), limit_ms=500)
        start.assert_called_once_with("/fake/stockfish", timeout=8.0)
        self.assertTrue(first["available"] and second["available"])
        self.assertTrue(first["engine_reused"] and second["engine_reused"])
        self.assertEqual(engine.positions, [chess.Board().fen(), second_board.fen()])
        self.assertEqual(engine.limits, [0.3, 0.5])
        self.assertEqual(engine.configuration, {"Threads": 1, "Hash": 8})
        self.assertFalse(engine.closed)
        darkz_analysis.shutdown_position_engine()
        self.assertTrue(engine.closed)

    def test_position_analysis_reports_missing_engine_without_network_fallback(self):
        with patch.object(darkz_analysis, "find_engine", return_value=None):
            result = darkz_analysis.analyze_position(chess.Board().fen())
        self.assertFalse(result["available"])
        self.assertTrue(result["local_only"])
        self.assertIn("Stockfish", result["reason"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
