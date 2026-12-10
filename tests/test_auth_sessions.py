import hashlib
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from backend import auth


class AuthSessionTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database_path = Path(self.temp_dir.name) / "auth_sessions.sqlite3"
        self.database_patch = patch.object(
            auth, "AUTH_SESSIONS_DB", self.database_path
        )
        self.user_patch = patch.object(
            auth,
            "get_user",
            return_value={
                "name": "Test User",
                "email": "user@example.test",
                "role": "user",
            },
        )
        self.database_patch.start()
        self.user_patch.start()

    def tearDown(self):
        self.user_patch.stop()
        self.database_patch.stop()
        self.temp_dir.cleanup()

    def test_auth_session_restores_user_and_revokes_at_logout(self):
        token = auth.create_auth_session("test_user")

        self.assertEqual(
            auth.load_auth_session(token),
            {
                "username": "test_user",
                "name": "Test User",
                "email": "user@example.test",
                "role": "user",
            },
        )
        with closing(sqlite3.connect(self.database_path)) as connection:
            row = connection.execute(
                "SELECT token_hash FROM auth_sessions"
            ).fetchone()
        self.assertEqual(row[0], hashlib.sha256(token.encode("utf-8")).hexdigest())
        self.assertNotIn(token, repr(row))

        auth.revoke_auth_session(token)

        self.assertIsNone(auth.load_auth_session(token))

    def test_invalid_or_missing_session_tokens_do_not_restore_auth(self):
        self.assertIsNone(auth.load_auth_session(""))
        self.assertIsNone(auth.load_auth_session("not-a-session-token"))


if __name__ == "__main__":
    unittest.main()
