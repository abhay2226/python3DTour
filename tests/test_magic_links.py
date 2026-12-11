import re
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from backend import magic_links
from backend.auth import EmailError


class PropertyAccessTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database_path = Path(self.temp_dir.name) / "magic_links.sqlite3"
        self.database_patch = patch.object(
            magic_links, "MAGIC_LINKS_DB", self.database_path
        )
        self.user = {
            "username": "buyer",
            "name": "Test Buyer",
            "email": "buyer@example.test",
            "role": "user",
        }
        self.owner = {
            "username": "owner",
            "name": "Test Owner",
            "email": "owner@example.test",
            "role": "owner",
        }
        self.users_patch = patch.object(
            magic_links,
            "get_user",
            side_effect=lambda username: {
                "buyer": self.user,
                "owner": self.owner,
            }.get(username),
        )
        self.properties_patch = patch.object(
            magic_links,
            "property_lookup",
            return_value={
                "PROP-001": {
                    "ID": "PROP-001",
                    "Title": "Test Property",
                    "Owner": "owner",
                },
                "PROP-002": {
                    "ID": "PROP-002",
                    "Title": "Other Property",
                    "Owner": "other-owner",
                },
            },
        )
        self.email_patch = patch.object(magic_links, "send_email")
        self.database_patch.start()
        self.users_patch.start()
        self.properties_patch.start()
        self.send_email = self.email_patch.start()

    def tearDown(self):
        self.email_patch.stop()
        self.properties_patch.stop()
        self.users_patch.stop()
        self.database_patch.stop()
        self.temp_dir.cleanup()

    def _create_request(self):
        magic_links.create_property_access_request("buyer", "PROP-001")
        return magic_links.list_property_access_requests("owner")[0]

    def _activation_token(self, email_call=-1):
        body = self.send_email.call_args_list[email_call].args[2]
        link = re.search(r"https?://\S+", body).group()
        return parse_qs(urlsplit(link).query)["access_token"][0]

    def test_owner_approval_requires_user_link_and_login_before_access(self):
        request = self._create_request()
        self.assertEqual(self.send_email.call_args.args[0], self.owner["email"])
        self.assertFalse(magic_links.has_property_access("buyer", "PROP-001"))

        magic_links.approve_property_access_request(
            request["request_id"], "owner", "https://app.example.test/"
        )
        self.assertEqual(self.send_email.call_args.args[0], self.user["email"])
        self.assertIn("same account", self.send_email.call_args.args[2])
        self.assertIn("username and password", self.send_email.call_args.args[2])
        self.assertIn(
            "will not need a verification code",
            self.send_email.call_args.args[2],
        )

        token = self._activation_token()
        self.assertEqual(
            magic_links.get_property_access_status("buyer", "PROP-001"),
            "awaiting_activation",
        )
        self.assertFalse(magic_links.has_property_access("buyer", "PROP-001"))
        self.assertEqual(
            magic_links.get_access_activation(token)["username"], "buyer"
        )

        with self.assertRaisesRegex(magic_links.MagicLinkError, "Sign in"):
            magic_links.activate_property_access(token, "owner")
        self.assertFalse(magic_links.has_property_access("buyer", "PROP-001"))

        self.assertEqual(
            magic_links.activate_property_access(token, "buyer"), "PROP-001"
        )
        self.assertTrue(magic_links.has_property_access("buyer", "PROP-001"))
        self.assertIsNone(magic_links.get_access_activation(token))
        with self.assertRaisesRegex(magic_links.MagicLinkError, "already used"):
            magic_links.activate_property_access(token, "buyer")

    def test_resending_activation_link_invalidates_previous_link(self):
        request = self._create_request()
        magic_links.approve_property_access_request(
            request["request_id"], "owner", "https://app.example.test/"
        )
        first_token = self._activation_token()

        magic_links.resend_property_access_activation_link(
            request["request_id"], "owner", "https://app.example.test/"
        )
        second_token = self._activation_token()

        self.assertNotEqual(first_token, second_token)
        self.assertIsNone(magic_links.get_access_activation(first_token))
        self.assertIsNotNone(magic_links.get_access_activation(second_token))
        self.assertFalse(magic_links.has_property_access("buyer", "PROP-001"))

    def test_owner_can_revoke_approval_before_user_activates(self):
        request = self._create_request()
        magic_links.approve_property_access_request(
            request["request_id"], "owner", "https://app.example.test/"
        )
        token = self._activation_token()

        magic_links.review_property_access_request(
            request["request_id"], "owner", "revoked"
        )

        self.assertIsNone(magic_links.get_access_activation(token))
        self.assertFalse(magic_links.has_property_access("buyer", "PROP-001"))

    def test_local_app_url_can_send_activation_link_for_local_testing(self):
        request = self._create_request()

        magic_links.approve_property_access_request(
            request["request_id"], "owner", "http://localhost:8501"
        )
        self.assertEqual(
            magic_links.get_property_access_status("buyer", "PROP-001"),
            "awaiting_activation",
        )
        self.assertEqual(self.send_email.call_args.args[0], self.user["email"])
        activation_link = self.send_email.call_args.args[2]
        link = re.search(r"https?://\S+", activation_link).group()
        self.assertEqual(urlsplit(link).netloc, "localhost:8501")

    def test_activation_email_failure_leaves_approval_resendable(self):
        request = self._create_request()
        self.send_email.side_effect = EmailError("mail server unavailable")

        with self.assertRaisesRegex(magic_links.MagicLinkError, "approval was saved"):
            magic_links.approve_property_access_request(
                request["request_id"], "owner", "https://app.example.test/"
            )

        self.assertEqual(
            magic_links.get_property_access_status("buyer", "PROP-001"),
            "awaiting_activation",
        )
        self.assertFalse(magic_links.has_property_access("buyer", "PROP-001"))

        self.send_email.side_effect = None
        magic_links.resend_property_access_activation_link(
            request["request_id"], "owner", "https://app.example.test/"
        )
        self.assertIsNotNone(magic_links.get_access_activation(self._activation_token()))

    def test_declined_request_can_be_submitted_again(self):
        request = self._create_request()
        magic_links.review_property_access_request(
            request["request_id"], "owner", "declined"
        )

        self.assertEqual(
            magic_links.create_property_access_request("buyer", "PROP-001"),
            "pending",
        )
        self.assertEqual(
            magic_links.get_property_access_status("buyer", "PROP-001"),
            "pending",
        )

    def test_only_user_accounts_can_request_access(self):
        with self.assertRaises(magic_links.MagicLinkError):
            magic_links.create_property_access_request("owner", "PROP-001")

    def test_request_for_missing_property_is_rejected(self):
        with self.assertRaises(magic_links.MagicLinkError):
            magic_links.create_property_access_request("buyer", "MISSING")

    def test_sold_property_rejects_new_access_requests(self):
        sold_property = {
            "ID": "PROP-001",
            "Title": "Test Property",
            "Owner": "owner",
            "Status": "Sold",
        }
        with patch.object(
            magic_links, "property_lookup", return_value={"PROP-001": sold_property}
        ):
            with self.assertRaisesRegex(magic_links.MagicLinkError, "sold"):
                magic_links.create_property_access_request("buyer", "PROP-001")

        self.assertEqual(self.send_email.call_count, 0)

    def test_sold_property_blocks_existing_active_image_access(self):
        request = self._create_request()
        magic_links.approve_property_access_request(
            request["request_id"], "owner", "https://app.example.test/"
        )
        token = self._activation_token()
        magic_links.activate_property_access(token, "buyer")
        self.assertTrue(magic_links.has_property_access("buyer", "PROP-001"))

        sold_property = {
            "ID": "PROP-001",
            "Title": "Test Property",
            "Owner": "owner",
            "Status": "Sold",
        }
        with patch.object(
            magic_links, "property_lookup", return_value={"PROP-001": sold_property}
        ):
            self.assertFalse(magic_links.has_property_access("buyer", "PROP-001"))

    def test_sold_property_cannot_be_activated_from_an_existing_link(self):
        request = self._create_request()
        magic_links.approve_property_access_request(
            request["request_id"], "owner", "https://app.example.test/"
        )
        token = self._activation_token()
        sold_property = {
            "ID": "PROP-001",
            "Title": "Test Property",
            "Owner": "owner",
            "Status": "Sold",
        }

        with patch.object(
            magic_links, "property_lookup", return_value={"PROP-001": sold_property}
        ):
            with self.assertRaisesRegex(magic_links.MagicLinkError, "sold"):
                magic_links.activate_property_access(token, "buyer")
            self.assertFalse(magic_links.has_property_access("buyer", "PROP-001"))

    def test_owner_notification_email_failure_keeps_request_pending(self):
        self.send_email.side_effect = EmailError("mail server unavailable")

        with self.assertRaisesRegex(magic_links.MagicLinkError, "request was saved"):
            magic_links.create_property_access_request("buyer", "PROP-001")

        self.assertEqual(
            magic_links.get_property_access_status("buyer", "PROP-001"),
            "pending",
        )

    def test_existing_approved_rows_require_activation_after_migration(self):
        request = self._create_request()
        with closing(sqlite3.connect(self.database_path)) as connection, connection:
            connection.execute(
                "UPDATE property_access_requests SET status = 'approved' WHERE request_id = ?",
                (request["request_id"],),
            )

        self.assertEqual(
            magic_links.get_property_access_status("buyer", "PROP-001"),
            "awaiting_activation",
        )
        self.assertFalse(magic_links.has_property_access("buyer", "PROP-001"))


if __name__ == "__main__":
    unittest.main()
