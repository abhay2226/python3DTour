import hashlib
import ipaddress
import os
import secrets
import sqlite3
import time
from contextlib import closing
from urllib.parse import urlencode, urlsplit, urlunsplit

import streamlit as st

from backend.auth import EmailError, get_user, send_email
from backend.config import MAGIC_LINKS_DB
from backend.storage import property_lookup


class MagicLinkError(ValueError):
    pass


def _property_is_sold(property_record: dict[str, object] | None) -> bool:
    return bool(
        property_record
        and str(property_record.get("Status", "")).strip().casefold() == "sold"
    )


def _connect() -> sqlite3.Connection:
    MAGIC_LINKS_DB.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(MAGIC_LINKS_DB, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS property_access_requests (
            request_id TEXT PRIMARY KEY,
            username TEXT NOT NULL,
            prop_id TEXT NOT NULL,
            created_at REAL NOT NULL,
            status TEXT NOT NULL,
            reviewed_by TEXT,
            reviewed_at REAL,
            UNIQUE (username, prop_id)
        )
        """
    )
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS property_access_activation_tokens (
            token_hash TEXT PRIMARY KEY,
            request_id TEXT NOT NULL,
            created_at REAL NOT NULL,
            status TEXT NOT NULL,
            used_at REAL
        )
        """
    )
    connection.execute(
        """
        UPDATE property_access_requests
        SET status = 'awaiting_activation'
        WHERE status = 'approved'
        """
    )
    connection.commit()
    return connection


def get_public_app_url() -> str | None:
    environment_url = os.environ.get("APP_PUBLIC_URL")
    if environment_url:
        return environment_url.strip() or None

    try:
        configured_url = st.secrets["app"]["public_url"]
    except Exception:
        return None
    return str(configured_url).strip() if configured_url else None


def _build_activation_link(app_url: str | None, token: str) -> str:
    if not app_url:
        raise MagicLinkError(
            "The public app URL is not configured. Set app.public_url to a reachable HTTP(S) address."
        )

    parsed_url = urlsplit(app_url)
    if parsed_url.scheme not in {"http", "https"} or not parsed_url.netloc:
        raise MagicLinkError("The app URL must use HTTP or HTTPS.")

    hostname = parsed_url.hostname
    if not hostname:
        raise MagicLinkError("The app URL must have a valid public host.")
    normalized_hostname = hostname.rstrip(".").lower()
    try:
        address = ipaddress.ip_address(normalized_hostname)
    except ValueError:
        address = None
    if address is not None and address.is_unspecified:
        raise MagicLinkError(
            "The app URL cannot use an unspecified address such as 0.0.0.0."
        )

    return urlunsplit(
        (
            parsed_url.scheme,
            parsed_url.netloc,
            parsed_url.path,
            urlencode({"access_token": token}),
            "",
        )
    )


def create_property_access_request(username: str, prop_id: str) -> str:
    user = get_user(username)
    if user is None or user["role"] != "user":
        raise MagicLinkError("Only signed-in user accounts can request property access.")

    property_record = property_lookup().get(prop_id)
    if property_record is None:
        raise MagicLinkError("This property is no longer available.")
    if _property_is_sold(property_record):
        raise MagicLinkError("This property has been sold; access cannot be requested.")
    owner = get_user(property_record.get("Owner"))
    if owner is None or not owner.get("email"):
        raise MagicLinkError(
            "The property owner account does not have an email address for notifications."
        )

    now = time.time()
    request_id = secrets.token_urlsafe(12)
    with closing(_connect()) as connection, connection:
        connection.execute("BEGIN IMMEDIATE")
        existing = connection.execute(
            """
            SELECT request_id, status
            FROM property_access_requests
            WHERE username = ? AND prop_id = ?
            """,
            (username, prop_id),
        ).fetchone()
        if existing and existing["status"] in {
            "pending",
            "awaiting_activation",
            "active",
        }:
            if existing["status"] != "pending":
                return existing["status"]
            request_id = existing["request_id"]
        elif existing:
            connection.execute(
                """
                UPDATE property_access_requests
                SET status = 'pending', created_at = ?, reviewed_by = NULL,
                    reviewed_at = NULL
                WHERE request_id = ?
                """,
                (now, existing["request_id"]),
            )
        else:
            connection.execute(
                """
                INSERT INTO property_access_requests
                    (request_id, username, prop_id, created_at, status)
                VALUES (?, ?, ?, ?, 'pending')
                """,
                (request_id, username, prop_id, now),
            )

    try:
        send_email(
            owner["email"],
            f"Property access request: {prop_id}",
            f"{user['name']} (@{username}, {user['email']}) requested access to "
            f"{property_record.get('Title', prop_id)} ({prop_id}).\n\n"
            "To approve or decline this request, sign in to 3D Room Tour and "
            "open Owner Dashboard > Property Access Requests.",
        )
    except EmailError as exc:
        raise MagicLinkError(
            "The access request was saved, but the owner notification email "
            f"could not be sent: {exc}"
        ) from exc

    return "pending"


def get_property_access_status(username: str, prop_id: str) -> str | None:
    with closing(_connect()) as connection:
        request = connection.execute(
            """
            SELECT status
            FROM property_access_requests
            WHERE username = ? AND prop_id = ?
            """,
            (username, prop_id),
        ).fetchone()
    return request["status"] if request else None


def has_property_access(username: str, prop_id: str) -> bool:
    property_record = property_lookup().get(prop_id)
    if property_record is None or _property_is_sold(property_record):
        return False
    return get_property_access_status(username, prop_id) == "active"


def list_property_access_requests(owner_username: str) -> list[dict[str, object]]:
    properties = property_lookup()
    with closing(_connect()) as connection:
        requests = connection.execute(
            """
            SELECT request_id, username, prop_id, created_at, status,
                   reviewed_by, reviewed_at
            FROM property_access_requests
            ORDER BY created_at DESC
            """
        ).fetchall()

    results = []
    for request in requests:
        property_record = properties.get(request["prop_id"])
        if not property_record or property_record.get("Owner") != owner_username:
            continue
        user = get_user(request["username"]) or {}
        results.append(
            {
                **dict(request),
                "name": user.get("name", request["username"]),
                "email": user.get("email", ""),
                "property_title": property_record.get("Title", request["prop_id"]),
            }
        )
    return results


def _issue_activation_link(
    request_id: str,
    owner_username: str,
    app_url: str | None,
    expected_status: str,
) -> str:
    token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()

    with closing(_connect()) as connection, connection:
        connection.execute("BEGIN IMMEDIATE")
        request = connection.execute(
            """
            SELECT username, prop_id, status
            FROM property_access_requests
            WHERE request_id = ?
            """,
            (request_id,),
        ).fetchone()
        if request is None:
            raise MagicLinkError("This access request no longer exists.")

        property_record = property_lookup().get(request["prop_id"])
        if not property_record or property_record.get("Owner") != owner_username:
            raise MagicLinkError("You can only manage requests for your own properties.")
        if _property_is_sold(property_record):
            raise MagicLinkError("This property has been sold; access cannot be activated.")
        if request["status"] != expected_status:
            raise MagicLinkError("This access request has already changed.")

        user = get_user(request["username"])
        if user is None or not user.get("email"):
            raise MagicLinkError("The requesting user does not have an email address.")
        link = _build_activation_link(app_url, token)

        connection.execute(
            """
            UPDATE property_access_activation_tokens
            SET status = 'revoked'
            WHERE request_id = ? AND status = 'issued'
            """,
            (request_id,),
        )
        connection.execute(
            """
            INSERT INTO property_access_activation_tokens
                (token_hash, request_id, created_at, status)
            VALUES (?, ?, ?, 'issued')
            """,
            (token_hash, request_id, time.time()),
        )
        if expected_status == "pending":
            connection.execute(
                """
                UPDATE property_access_requests
                SET status = 'awaiting_activation', reviewed_by = ?, reviewed_at = ?
                WHERE request_id = ? AND status = 'pending'
                """,
                (owner_username, time.time(), request_id),
            )

    try:
        send_email(
            user["email"],
            f"Access approved: {property_record.get('Title', request['prop_id'])}",
            f"The owner approved your request to view "
            f"{property_record.get('Title', request['prop_id'])} "
            f"({request['prop_id']}).\n\n"
            "Open this link, then sign in using the same account that requested "
            "access with your username and password. You will not need a "
            f"verification code for this activation:\n\n{link}",
        )
    except EmailError as exc:
        with closing(_connect()) as connection, connection:
            connection.execute(
                """
                UPDATE property_access_activation_tokens
                SET status = 'email_failed'
                WHERE token_hash = ?
                """,
                (token_hash,),
            )
        raise MagicLinkError(
            "The approval was saved, but the activation email could not be sent: "
            f"{exc}"
        ) from exc

    return user["email"]


def approve_property_access_request(
    request_id: str, owner_username: str, app_url: str | None
) -> str:
    return _issue_activation_link(request_id, owner_username, app_url, "pending")


def resend_property_access_activation_link(
    request_id: str, owner_username: str, app_url: str | None
) -> str:
    return _issue_activation_link(
        request_id, owner_username, app_url, "awaiting_activation"
    )


def review_property_access_request(
    request_id: str, owner_username: str, decision: str
) -> None:
    if decision not in {"declined", "revoked"}:
        raise MagicLinkError("The requested access decision is invalid.")

    with closing(_connect()) as connection, connection:
        connection.execute("BEGIN IMMEDIATE")
        request = connection.execute(
            """
            SELECT prop_id, status
            FROM property_access_requests
            WHERE request_id = ?
            """,
            (request_id,),
        ).fetchone()
        if request is None:
            raise MagicLinkError("This access request no longer exists.")

        property_record = property_lookup().get(request["prop_id"])
        if not property_record or property_record.get("Owner") != owner_username:
            raise MagicLinkError("You can only manage requests for your own properties.")

        allowed_statuses = {
            "declined": {"pending"},
            "revoked": {"awaiting_activation", "active"},
        }
        if request["status"] not in allowed_statuses[decision]:
            raise MagicLinkError("This access request has already been reviewed.")

        connection.execute(
            """
            UPDATE property_access_requests
            SET status = ?, reviewed_by = ?, reviewed_at = ?
            WHERE request_id = ?
            """,
            (decision, owner_username, time.time(), request_id),
        )
        connection.execute(
            """
            UPDATE property_access_activation_tokens
            SET status = 'revoked'
            WHERE request_id = ? AND status = 'issued'
            """,
            (request_id,),
        )


def get_access_activation(token: str) -> dict[str, str] | None:
    if not token or len(token) > 256:
        return None

    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    with closing(_connect()) as connection:
        activation = connection.execute(
            """
            SELECT requests.request_id, requests.username, requests.prop_id
            FROM property_access_activation_tokens AS tokens
            JOIN property_access_requests AS requests
                ON requests.request_id = tokens.request_id
            WHERE tokens.token_hash = ? AND tokens.status = 'issued'
                AND requests.status = 'awaiting_activation'
            """,
            (token_hash,),
        ).fetchone()
    if activation is None:
        return None

    property_record = property_lookup().get(activation["prop_id"])
    if property_record is None or _property_is_sold(property_record):
        return None
    return {
        "request_id": activation["request_id"],
        "username": activation["username"],
        "prop_id": activation["prop_id"],
        "property_title": property_record.get("Title", activation["prop_id"]),
    }


def activate_property_access(token: str, username: str) -> str:
    if not token or len(token) > 256:
        raise MagicLinkError("This activation link is invalid.")

    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    now = time.time()
    with closing(_connect()) as connection, connection:
        connection.execute("BEGIN IMMEDIATE")
        activation = connection.execute(
            """
            SELECT request_id
            FROM property_access_activation_tokens
            WHERE token_hash = ? AND status = 'issued'
            """,
            (token_hash,),
        ).fetchone()
        if activation is None:
            raise MagicLinkError("This activation link is invalid or already used.")

        request = connection.execute(
            """
            SELECT username, prop_id, status
            FROM property_access_requests
            WHERE request_id = ?
            """,
            (activation["request_id"],),
        ).fetchone()
        if (
            request is None
            or request["status"] != "awaiting_activation"
            or request["username"] != username
        ):
            raise MagicLinkError(
                "Sign in with the account that requested this property access."
            )

        property_record = property_lookup().get(request["prop_id"])
        if property_record is None or _property_is_sold(property_record):
            raise MagicLinkError(
                "This property has been sold; image access is unavailable."
            )

        connection.execute(
            """
            UPDATE property_access_requests
            SET status = 'active'
            WHERE request_id = ?
            """,
            (activation["request_id"],),
        )
        connection.execute(
            """
            UPDATE property_access_activation_tokens
            SET status = 'used', used_at = ?
            WHERE token_hash = ?
            """,
            (now, token_hash),
        )
        connection.execute(
            """
            UPDATE property_access_activation_tokens
            SET status = 'revoked'
            WHERE request_id = ? AND status = 'issued'
            """,
            (activation["request_id"],),
        )

    return request["prop_id"]
