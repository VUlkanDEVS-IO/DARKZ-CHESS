from __future__ import annotations

import sqlite3
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MIGRATIONS = ROOT / "server" / "migrations"


class Build003MigrationTests(unittest.TestCase):
    def setUp(self):
        self.connection = sqlite3.connect(":memory:")
        self.connection.execute("PRAGMA foreign_keys = ON")
        self.connection.executescript((MIGRATIONS / "0001_initial.sql").read_text(encoding="utf-8"))

        self.connection.execute(
            """INSERT INTO users
               (id, username, username_norm, password_salt, password_hash, created_at)
               VALUES (?, ?, ?, ?, ?, ?)""",
            ("legacy-user", "LegacyUser", "legacyuser", "salt", "hash", "2026-12-01T00:00:00Z"),
        )
        self.connection.execute(
            """INSERT INTO sessions
               (id, user_id, token_hash, created_at, expires_at, last_seen_at)
               VALUES (?, ?, ?, ?, ?, ?)""",
            ("legacy-session", "legacy-user", "token-hash", "2026-12-01T00:00:00Z",
             "2027-01-01T00:00:00Z", "2026-12-01T00:00:00Z"),
        )
        self.connection.executescript(
            (MIGRATIONS / "0002_build003_ratings_social.sql").read_text(encoding="utf-8")
        )

    def tearDown(self):
        self.connection.close()

    def test_existing_dark_login_user_and_session_are_preserved(self):
        user = self.connection.execute(
            "SELECT username, username_norm FROM users WHERE id = 'legacy-user'"
        ).fetchone()
        session = self.connection.execute(
            "SELECT user_id, token_hash FROM sessions WHERE id = 'legacy-session'"
        ).fetchone()
        self.assertEqual(user, ("LegacyUser", "legacyuser"))
        self.assertEqual(session, ("legacy-user", "token-hash"))

    def test_existing_user_is_seeded_with_provisional_rapid_1200(self):
        rating = self.connection.execute(
            """SELECT pool, rating, rated_games, wins, draws, losses, peak_rating
               FROM user_ratings WHERE user_id = 'legacy-user'"""
        ).fetchone()
        self.assertEqual(rating, ("rapid", 1200, 0, 0, 0, 0, 1200))

    def test_seed_is_idempotent(self):
        self.connection.executescript(
            (MIGRATIONS / "0002_build003_ratings_social.sql").read_text(encoding="utf-8")
        )
        count = self.connection.execute(
            "SELECT COUNT(*) FROM user_ratings WHERE user_id = 'legacy-user'"
        ).fetchone()[0]
        self.assertEqual(count, 1)

    def test_one_pending_friend_request_per_unordered_pair(self):
        insert = """INSERT INTO friend_requests
            (request_id, requester_id, recipient_id, pair_key, status, created_at, updated_at)
            VALUES (?, ?, ?, ?, 'pending', 'now', 'now')"""
        self.connection.execute(
            """INSERT INTO users
               (id, username, username_norm, password_salt, password_hash, created_at)
               VALUES ('other-user', 'OtherUser', 'otheruser', 'salt', 'hash', 'now')"""
        )
        self.connection.execute(
            insert, ("request-1", "legacy-user", "other-user", "legacy-user|other-user")
        )
        with self.assertRaises(sqlite3.IntegrityError):
            self.connection.execute(
                insert, ("request-2", "other-user", "legacy-user", "legacy-user|other-user")
            )

    def test_self_friend_and_self_block_are_rejected(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.connection.execute(
                "INSERT INTO friendships (user_low_id, user_high_id, created_at) VALUES (?, ?, ?)",
                ("legacy-user", "legacy-user", "now"),
            )
        with self.assertRaises(sqlite3.IntegrityError):
            self.connection.execute(
                "INSERT INTO user_blocks (blocker_id, blocked_id, created_at) VALUES (?, ?, ?)",
                ("legacy-user", "legacy-user", "now"),
            )

    def test_rating_event_is_unique_per_game_and_player(self):
        self.connection.execute(
            """INSERT INTO users
               (id, username, username_norm, password_salt, password_hash, created_at)
               VALUES ('other-user', 'OtherUser', 'otheruser', 'salt', 'hash', 'now')"""
        )
        self.connection.execute(
            """INSERT INTO finished_games
               (game_id, white_id, black_id, white_name, black_name, result, result_reason,
                mode, pool, base_ms, increment_ms, final_fen, started_at, finished_at,
                rated, white_rating_before, white_rating_after, black_rating_before, black_rating_after)
               VALUES ('game-1', 'legacy-user', 'other-user', 'LegacyUser', 'OtherUser',
                       '1-0', 'checkmate', 'ranked', 'rapid', 600000, 0, 'fen', 'start', 'end',
                       1, 1200, 1220, 1200, 1180)"""
        )
        event = """INSERT INTO rating_events
            (event_id, game_id, player_id, opponent_id, pool, rating_before,
             opponent_rating_before, rating_after, delta, k_factor, score, created_at)
            VALUES (?, ?, ?, ?, 'rapid', 1200, 1200, ?, ?, 40, ?, 'now')"""
        self.connection.execute(event, ("event-white", "game-1", "legacy-user", "other-user", 1220, 20, 1))
        with self.assertRaises(sqlite3.IntegrityError):
            self.connection.execute(event, ("event-white-duplicate", "game-1", "legacy-user", "other-user", 1220, 20, 1))

    def test_casual_games_cannot_be_marked_rated(self):
        self.connection.execute(
            """INSERT INTO users
               (id, username, username_norm, password_salt, password_hash, created_at)
               VALUES ('other-user', 'OtherUser', 'otheruser', 'salt', 'hash', 'now')"""
        )
        with self.assertRaises(sqlite3.IntegrityError):
            self.connection.execute(
                """INSERT INTO finished_games
                   (game_id, white_id, black_id, white_name, black_name, result, result_reason,
                    mode, pool, base_ms, increment_ms, final_fen, started_at, finished_at, rated)
                   VALUES ('bad-game', 'legacy-user', 'other-user', 'LegacyUser', 'OtherUser',
                           '1-0', 'resign', 'casual', 'rapid', 600000, 0, 'fen', 'start', 'end', 1)"""
            )


if __name__ == "__main__":
    unittest.main()
