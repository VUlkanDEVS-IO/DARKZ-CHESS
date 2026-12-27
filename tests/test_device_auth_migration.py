from __future__ import annotations

import sqlite3
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MIGRATIONS = ROOT / "server" / "migrations"


class DeviceAuthorizationMigrationTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.db.execute("PRAGMA foreign_keys = ON")
        self.db.executescript((MIGRATIONS / "0001_initial.sql").read_text(encoding="utf-8"))
        self.db.execute(
            """INSERT INTO users
               (id, username, username_norm, password_salt, password_hash, created_at)
               VALUES ('device-user', 'DeviceUser', 'deviceuser', 'salt', 'hash', 'now')"""
        )
        self.db.execute(
            """INSERT INTO sessions
               (id, user_id, token_hash, created_at, expires_at, last_seen_at)
               VALUES ('legacy-session', 'device-user', 'legacy-hash', 'now', '2099-01-01', 'now')"""
        )
        self.db.executescript((MIGRATIONS / "0003_device_authorizations.sql").read_text(encoding="utf-8"))

    def tearDown(self):
        self.db.close()

    def test_existing_account_and_session_are_preserved(self):
        user = self.db.execute("SELECT username FROM users WHERE id='device-user'").fetchone()
        session = self.db.execute("SELECT token_hash FROM sessions WHERE id='legacy-session'").fetchone()
        self.assertEqual(user, ("DeviceUser",))
        self.assertEqual(session, ("legacy-hash",))

    def test_user_code_is_unique_and_pending_is_default(self):
        self.db.execute(
            """INSERT INTO device_authorizations
               (device_code_hash, user_code, device_label, created_at, expires_at)
               VALUES ('hash-a', 'ABCDEFGH', 'R36S / ArkOS', 'now', '2099-01-01')"""
        )
        row = self.db.execute(
            "SELECT status, user_id FROM device_authorizations WHERE device_code_hash='hash-a'"
        ).fetchone()
        self.assertEqual(row, ("pending", None))
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute(
                """INSERT INTO device_authorizations
                   (device_code_hash, user_code, created_at, expires_at)
                   VALUES ('hash-b', 'ABCDEFGH', 'now', '2099-01-01')"""
            )

    def test_only_supported_authorization_states_are_accepted(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute(
                """INSERT INTO device_authorizations
                   (device_code_hash, user_code, status, created_at, expires_at)
                   VALUES ('hash-c', 'BCDEFGHJ', 'approved-without-owner', 'now', '2099-01-01')"""
            )

    def test_authorized_user_must_exist(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute(
                """INSERT INTO device_authorizations
                   (device_code_hash, user_code, status, user_id, created_at, expires_at)
                   VALUES ('hash-d', 'CDEFGHJK', 'approved', 'missing-user', 'now', '2099-01-01')"""
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
