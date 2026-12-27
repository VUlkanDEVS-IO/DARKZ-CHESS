from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "client" / "r36s"))

from darkz_game_feedback import MoveAnimation, classify_move, classify_result, result_actions


class MoveAnimationTests(unittest.TestCase):
    def test_move_uses_smooth_interpolation_and_finishes(self):
        animation = MoveAnimation()
        animation.start({"from": "a2", "to": "a4"}, "P", now=10.0, duration=0.2)
        start = animation.position(10.0)
        middle = animation.position(10.1)
        end = animation.position(10.21)
        self.assertEqual(start[:2], (0.0, 6.0))
        self.assertLess(middle[1], start[1])
        self.assertGreater(middle[1], 4.0)
        self.assertEqual(end[:2], (0.0, 4.0))
        self.assertTrue(end[3])
        self.assertIsNone(animation.position(10.3))

    def test_black_orientation_maps_from_black_side(self):
        animation = MoveAnimation()
        animation.start({"from": "a7", "to": "a5"}, "p", now=1.0, black=True)
        self.assertEqual(animation.position(1.0)[:2], (7.0, 6.0))

    def test_invalid_move_square_is_rejected(self):
        with self.assertRaises(ValueError):
            MoveAnimation().start({"from": "z9", "to": "a1"}, "P", now=0)


class GameResultTests(unittest.TestCase):
    def test_checkmate_win_and_loss_use_player_color(self):
        win = classify_result("1-0", "checkmate", player_color="w")
        loss = classify_result("1-0", "checkmate", player_color="b")
        self.assertEqual(win["outcome"], "win")
        self.assertIn("GANHOU", win["title"])
        self.assertEqual(loss["outcome"], "loss")
        self.assertIn("PERDEU", loss["title"])

    def test_stalemate_has_a_distinct_result(self):
        result = classify_result("1/2-1/2", "stalemate")
        self.assertEqual(result["outcome"], "stalemate")
        self.assertEqual(result["title"], "AFOGAMENTO")
        self.assertTrue(result["is_draw"])

    def test_timeout_resignation_and_draw_have_readable_copy(self):
        self.assertIn("tempo", classify_result("0-1", "timeout", player_color="w")["subtitle"].lower())
        self.assertIn("abandonou", classify_result("0-1", "resignation", player_color="w")["subtitle"].lower())
        self.assertEqual(classify_result("1/2-1/2", "draw_agreement")["outcome"], "draw")

    def test_win_loss_draw_and_stalemate_offer_rematch_analysis_and_menu(self):
        for outcome in ("win", "loss", "draw", "stalemate"):
            self.assertEqual(result_actions(outcome), ("rematch", "analyze", "menu"))

    def test_aborted_match_has_no_analysis_action(self):
        self.assertEqual(result_actions("aborted"), ("rematch", "menu"))


class MoveClassificationTests(unittest.TestCase):
    def test_white_and_black_use_white_perspective_scores(self):
        white = classify_move(100, 20, "w")
        black = classify_move(-100, -20, "b")
        self.assertEqual(white["key"], "inaccuracy")
        self.assertEqual(black["key"], "inaccuracy")

    def test_capture_with_large_improvement_is_brilliant(self):
        self.assertEqual(classify_move(-50, 150, "w", is_capture=True)["key"], "brilliant")

    def test_large_evaluation_drop_is_a_blunder(self):
        self.assertEqual(classify_move(180, -200, "w")["key"], "blunder")


if __name__ == "__main__":
    unittest.main(verbosity=2)
