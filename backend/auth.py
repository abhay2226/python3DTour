import smtplib
import ssl
import re
import secrets
import hmac
import hashlib
import json
import os
import sqlite3
import time
from contextlib import closing
from email.message import EmailMessage

import streamlit as st

from backend.config import (
    AUTH_SESSIONS_DB,
    USERS_FILE,
    ROLE_OWNER,
    ROLE_USER,
    PBKDF2_ITERATIONS,
    USERNAME_PATTERN,
    EMAIL_PATTERN,
    MIN_PASSWORD_LENGTH,
    OTP_TTL_SECONDS,
    OTP_MAX_ATTEMPTS,
    RESEND_COOLDOWN,
)


class EmailError(Exception):
    pass


def _rx(pattern):
    return re.compile(pattern) if isinstance(pattern, str) else pattern


_USERNAME_RX = _rx(USERNAME_PATTERN)
_EMAIL_RX = _rx(EMAIL_PATTERN)


def normalize_role(role):
    r = str(role or "").strip().lower()
    if r == str(ROLE_OWNER).lower() or r.startswith(("owner", "property owner")):
        return ROLE_OWNER
    if r == str(ROLE_USER).lower() or r.startswith(("user", "buyer")):
        return ROLE_USER
    return None


def _pbkdf2(password, salt_hex):
    return hashlib.pbkdf2_hmac(
        "sha256", password.encode(), bytes.fromhex(salt_hex), PBKDF2_ITERATIONS
    ).hex()


def _new_credentials(password):
    salt = secrets.token_hex(16)
    return salt, _pbkdf2(password, salt)


def _read_users():
    USERS_FILE.parent.mkdir(parents=True, exist_ok=True)
    if not USERS_FILE.exists():
        USERS_FILE.write_text("{}")
        return {}
    try:
        data = json.loads(USERS_FILE.read_text() or "{}")
        return data if isinstance(data, dict) else {}
    except json.JSONDecodeError:
        return {}


def _write_users(users):
    tmp = USERS_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(users, indent=2))
    os.replace(tmp, USERS_FILE)


def get_user(username):
    return _read_users().get((username or "").strip().lower())


def _connect_auth_sessions():
    AUTH_SESSIONS_DB.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(AUTH_SESSIONS_DB, timeout=10)
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS auth_sessions (
            token_hash TEXT PRIMARY KEY,
            username TEXT NOT NULL,
            created_at REAL NOT NULL,
            revoked_at REAL
        )
        """
    )
    connection.commit()
    return connection


def create_auth_session(username):
    normalized_username = (username or "").strip().lower()
    if get_user(normalized_username) is None:
        raise ValueError("Cannot create a login session for an unknown account.")

    token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    with closing(_connect_auth_sessions()) as connection, connection:
        connection.execute(
            """
            INSERT INTO auth_sessions (token_hash, username, created_at)
            VALUES (?, ?, ?)
            """,
            (token_hash, normalized_username, time.time()),
        )
    return token


def load_auth_session(token):
    if not token or len(token) > 256:
        return None

    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    with closing(_connect_auth_sessions()) as connection:
        session = connection.execute(
            """
            SELECT username
            FROM auth_sessions
            WHERE token_hash = ? AND revoked_at IS NULL
            """,
            (token_hash,),
        ).fetchone()
    if session is None:
        return None

    username = session[0]
    record = get_user(username)
    if record is None:
        revoke_auth_session(token)
        return None
    return {
        "username": username,
        "name": record["name"],
        "email": record["email"],
        "role": record["role"],
    }


def revoke_auth_session(token):
    if not token or len(token) > 256:
        return

    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    with closing(_connect_auth_sessions()) as connection, connection:
        connection.execute(
            """
            UPDATE auth_sessions
            SET revoked_at = ?
            WHERE token_hash = ? AND revoked_at IS NULL
            """,
            (time.time(), token_hash),
        )


def check_password(record, password):
    salt = record["salt"] if record else "00" * 16
    expected = record["hash"] if record else "00" * 32
    matches = hmac.compare_digest(_pbkdf2(password or "", salt), expected)
    return bool(record) and matches


def register_user(username, name, email, password, role):
    username = (username or "").strip().lower()
    name = (name or "").strip()
    email = (email or "").strip().lower()
    role = normalize_role(role)

    if role is None:
        return False, "Invalid account type."
    if not name:
        return False, "Please enter your name."
    if not _USERNAME_RX.match(username):
        return False, "Username must be 3-30 characters: lowercase letters, numbers or underscore."
    if not _EMAIL_RX.match(email):
        return False, "Please enter a valid email address."
    if len(password or "") < MIN_PASSWORD_LENGTH:
        return False, f"Password must be at least {MIN_PASSWORD_LENGTH} characters."

    users = _read_users()
    if username in users:
        return False, "That username is already taken."
    if any(u.get("email") == email for u in users.values()):
        return False, "An account with that email already exists."

    salt, pw_hash = _new_credentials(password)
    users[username] = {
        "name": name,
        "email": email,
        "role": role,
        "salt": salt,
        "hash": pw_hash,
    }
    _write_users(users)
    return True, "Account created. You can now sign in."


def send_email(to_addr, subject, body, attachment=None):
    try:
        secrets_config = st.secrets["smtp"]
    except Exception:
        secrets_config = {}

    cfg = {
        "host": os.environ.get("SMTP_HOST") or secrets_config.get("host"),
        "port": os.environ.get("SMTP_PORT") or secrets_config.get("port", 587),
        "username": os.environ.get("SMTP_USERNAME") or secrets_config.get("username"),
        "password": os.environ.get("SMTP_PASSWORD") or secrets_config.get("password"),
        "from_addr": os.environ.get("SMTP_FROM_ADDR")
        or secrets_config.get("from_addr"),
    }
    missing_settings = [
        setting
        for setting in ("host", "username", "password", "from_addr")
        if not cfg[setting]
    ]
    if missing_settings:
        raise EmailError(
            "Email is not configured. Set SMTP_HOST, SMTP_USERNAME, "
            "SMTP_PASSWORD, and SMTP_FROM_ADDR as environment variables, "
            "or configure them in .streamlit/secrets.toml."
        )

    try:
        port = int(cfg.get("port", 587))
        msg = EmailMessage()
        msg["From"] = cfg["from_addr"]
        msg["To"] = to_addr
        msg["Subject"] = subject
        msg.set_content(body)
        if attachment is not None:
            filename, content = attachment
            msg.add_attachment(
                content,
                maintype="application",
                subtype="pdf",
                filename=filename,
            )

        context = ssl.create_default_context()
        if port == 465:
            with smtplib.SMTP_SSL(cfg["host"], port, context=context, timeout=15) as server:
                server.login(cfg["username"], cfg["password"])
                _send_message(server, msg)
        else:
            with smtplib.SMTP(cfg["host"], port, timeout=15) as server:
                server.starttls(context=context)
                server.login(cfg["username"], cfg["password"])
                _send_message(server, msg)
    except KeyError as exc:
        raise EmailError(f"The [smtp] section is missing the setting {exc}.")
    except smtplib.SMTPAuthenticationError:
        raise EmailError(
            "The email server rejected the username or password. "
            "For Gmail, use a 16-character App Password, not your normal password."
        )
    except (smtplib.SMTPException, OSError, ValueError) as exc:
        raise EmailError(f"Could not send the email: {exc}")


def _send_message(server: smtplib.SMTP, message: EmailMessage) -> None:
    refused = server.send_message(message)
    if refused:
        recipients = ", ".join(sorted(refused))
        raise EmailError(f"The SMTP server refused delivery to: {recipients}.")


def _hash_otp(otp, salt):
    return hashlib.sha256((salt + otp).encode()).hexdigest()


def mask_email(email):
    name, _, domain = email.partition("@")
    return f"{name[:2]}{'*' * max(len(name) - 2, 1)}@{domain}"


def clear_otp():
    st.session_state.pop("otp_state", None)


def can_resend():
    state = st.session_state.get("otp_state")
    if not state:
        return 0
    wait = RESEND_COOLDOWN - (time.time() - state["last_sent"])
    return int(wait) + 1 if wait > 0 else 0


def issue_otp(username, email):
    otp = f"{secrets.randbelow(1_000_000):06d}"
    salt = secrets.token_hex(8)

    send_email(
        email,
        "Your 3D Room Tour verification code",
        f"Your verification code is: {otp}\n\n"
        f"It expires in {OTP_TTL_SECONDS // 60} minutes. "
        "If you did not try to sign in, ignore this email and change your password.",
    )

    st.session_state.otp_state = {
        "username": username,
        "hash": _hash_otp(otp, salt),
        "salt": salt,
        "expires": time.time() + OTP_TTL_SECONDS,
        "attempts": 0,
        "last_sent": time.time(),
    }


def verify_otp(username, code):
    state = st.session_state.get("otp_state")
    if not state or state["username"] != username:
        return False, "No active code. Please sign in again.", True

    if time.time() > state["expires"]:
        clear_otp()
        return False, "The code expired. Please sign in again.", True

    state["attempts"] += 1

    if hmac.compare_digest(state["hash"], _hash_otp((code or "").strip(), state["salt"])):
        clear_otp()
        return True, "", False

    remaining = OTP_MAX_ATTEMPTS - state["attempts"]
    if remaining <= 0:
        clear_otp()
        return False, "Too many incorrect attempts. Please sign in again.", True
    return False, f"Incorrect code. {remaining} attempt(s) left.", False


def current_auth():
    return st.session_state.get("auth")
