import unittest
from unittest.mock import MagicMock, patch

from backend import auth


class EmailAttachmentTests(unittest.TestCase):
    def test_sends_pdf_as_an_attachment(self):
        smtp = MagicMock()
        smtp.__enter__.return_value = smtp
        smtp.send_message.return_value = {}
        smtp_config = {
            "host": "smtp.example.test",
            "port": 587,
            "username": "sender@example.test",
            "password": "test-password",
            "from_addr": "sender@example.test",
        }

        with patch.object(auth.st, "secrets", {"smtp": smtp_config}), patch.object(
            auth.smtplib, "SMTP", return_value=smtp
        ):
            auth.send_email(
                "recipient@example.test",
                "Property brochure",
                "Attached is your brochure.",
                attachment=("PROP-001_brochure.pdf", b"%PDF-test"),
            )

        message = smtp.send_message.call_args.args[0]
        attachments = list(message.iter_attachments())
        self.assertEqual(len(attachments), 1)
        self.assertEqual(attachments[0].get_filename(), "PROP-001_brochure.pdf")
        self.assertEqual(attachments[0].get_content_type(), "application/pdf")
        self.assertEqual(attachments[0].get_payload(decode=True), b"%PDF-test")

    def test_reports_recipient_refusal_from_smtp_server(self):
        smtp = MagicMock()
        smtp.__enter__.return_value = smtp
        smtp.send_message.return_value = {
            "recipient@example.test": (550, b"mailbox unavailable")
        }
        smtp_config = {
            "host": "smtp.example.test",
            "port": 587,
            "username": "sender@example.test",
            "password": "test-password",
            "from_addr": "sender@example.test",
        }

        with patch.object(auth.st, "secrets", {"smtp": smtp_config}), patch.object(
            auth.smtplib, "SMTP", return_value=smtp
        ):
            with self.assertRaisesRegex(auth.EmailError, "refused"):
                auth.send_email(
                    "recipient@example.test",
                    "Verification code",
                    "Your code is 123456.",
                )


if __name__ == "__main__":
    unittest.main()
