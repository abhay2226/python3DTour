import argparse
import os
import smtplib
import tomllib
from pathlib import Path
from email.message import EmailMessage


def send_email(
    recipient: str,
    subject: str,
    body: str,
    *,
    smtp_host: str | None = None,
    smtp_port: int | None = None,
    smtp_username: str | None = None,
    smtp_password: str | None = None,
    from_addr: str | None = None,
) -> None:
    host = smtp_host or os.getenv("SMTP_HOST")
    port = smtp_port or int(os.getenv("SMTP_PORT", "587"))
    username = smtp_username or os.getenv("SMTP_USERNAME")
    password = smtp_password or os.getenv("SMTP_PASSWORD")
    sender = from_addr or os.getenv("SMTP_FROM", username)

    if not host or not username or not password or not sender:
        raise ValueError(
            "SMTP_HOST, SMTP_USERNAME, SMTP_PASSWORD, and SMTP_FROM are required "
            "(SMTP_FROM may default to SMTP_USERNAME)"
        )

    message = EmailMessage()
    message["From"] = sender
    message["To"] = recipient
    message["Subject"] = subject
    message.set_content(body)

    with smtplib.SMTP(host, port, timeout=15) as server:
        server.ehlo()
        server.starttls()
        server.ehlo()
        server.login(username, password)
        server.send_message(message)


def load_smtp_config() -> dict[str, str | int]:
    secrets_path = Path(__file__).resolve().parent.parent / ".streamlit" / "secrets.toml"
    if not secrets_path.exists():
        raise FileNotFoundError(f"SMTP secrets file not found: {secrets_path}")

    with secrets_path.open("rb") as secrets_file:
        secrets = tomllib.load(secrets_file)

    smtp = secrets.get("smtp")
    if not isinstance(smtp, dict):
        raise ValueError("The secrets file must contain an [smtp] section")

    return smtp


def main() -> None:
    parser = argparse.ArgumentParser(description="Send a simple email with SMTP.")
    parser.add_argument("recipient", nargs="?", default="example@example.com", help="Recipient email address")
    parser.add_argument("subject", nargs="?", default="SMTP template test", help="Email subject")
    parser.add_argument("body", nargs="?", default="This is a template test.", help="Email body")
    parser.add_argument("--dry-run", action="store_true", help="Load secrets without sending email")
    args = parser.parse_args()

    smtp_config = load_smtp_config()

    if args.dry_run:
        required = ("host", "port", "username", "password", "from_addr")
        missing = [key for key in required if not smtp_config.get(key)]
        if missing:
            raise ValueError("Missing SMTP settings: " + ", ".join(missing))
        print("SMTP configuration loaded successfully")
        print("Send skipped (--dry-run)")
        return

    send_email(
        args.recipient,
        args.subject,
        args.body,
        smtp_host=str(smtp_config["host"]),
        smtp_port=int(smtp_config["port"]),
        smtp_username=str(smtp_config["username"]),
        smtp_password=str(smtp_config["password"]),
        from_addr=str(smtp_config["from_addr"]),
    )
    print("Email sent successfully")


if __name__ == "__main__":
    main()
