import sqlite3
import time
from collections import defaultdict
from contextlib import closing
from datetime import datetime

from backend.auth import get_user
from backend.config import ANALYTICS_DB, PROPERTY_STATUSES, ROLE_USER
from backend.magic_links import list_property_access_requests
from backend.storage import property_lookup


class AnalyticsError(ValueError):
    pass


def _connect() -> sqlite3.Connection:
    ANALYTICS_DB.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(ANALYTICS_DB, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS property_view_events (
            event_id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL,
            prop_id TEXT NOT NULL,
            viewed_at REAL NOT NULL
        )
        """
    )
    connection.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_property_view_events_property_time
        ON property_view_events (prop_id, viewed_at)
        """
    )
    connection.commit()
    return connection


def record_property_view(username: str, prop_id: str) -> None:
    user = get_user(username)
    if user is None or user.get("role") != ROLE_USER:
        raise AnalyticsError("Only signed-in user accounts can record property views.")

    if prop_id not in property_lookup():
        raise AnalyticsError("This property is no longer available.")

    with closing(_connect()) as connection, connection:
        connection.execute(
            """
            INSERT INTO property_view_events (username, prop_id, viewed_at)
            VALUES (?, ?, ?)
            """,
            (username, prop_id, time.time()),
        )


def get_owner_analytics(owner_username: str) -> dict[str, object]:
    properties = {
        prop_id: property_record
        for prop_id, property_record in property_lookup().items()
        if property_record.get("Owner") == owner_username
    }

    events = []
    if properties:
        placeholders = ",".join("?" for _ in properties)
        with closing(_connect()) as connection:
            events = connection.execute(
                f"""
                SELECT username, prop_id, viewed_at
                FROM property_view_events
                WHERE prop_id IN ({placeholders})
                ORDER BY viewed_at
                """,
                tuple(properties),
            ).fetchall()

    daily_events = defaultdict(list)
    property_events = defaultdict(list)
    first_view_by_user_property = {}
    for event in events:
        prop_id = event["prop_id"]
        username = event["username"]
        viewed_at = float(event["viewed_at"])
        view_date = datetime.fromtimestamp(viewed_at).date().isoformat()
        daily_events[view_date].append((username, prop_id))
        property_events[prop_id].append(username)
        pair = (username, prop_id)
        first_view_by_user_property[pair] = min(
            viewed_at, first_view_by_user_property.get(pair, viewed_at)
        )

    requests = list_property_access_requests(owner_username)
    requests_after_view = defaultdict(int)
    converted_pairs = set()
    for request in requests:
        pair = (request["username"], request["prop_id"])
        first_view = first_view_by_user_property.get(pair)
        if first_view is not None and float(request["created_at"]) >= first_view:
            converted_pairs.add(pair)
            requests_after_view[request["prop_id"]] += 1

    viewed_pairs = len(first_view_by_user_property)
    daily = [
        {
            "date": view_date,
            "detail_opens": len(day_events),
            "unique_properties": len({prop_id for _, prop_id in day_events}),
            "unique_viewers": len({username for username, _ in day_events}),
        }
        for view_date, day_events in sorted(daily_events.items())
    ]

    views_by_status = {status: 0 for status in PROPERTY_STATUSES}
    properties_by_status = {status: 0 for status in PROPERTY_STATUSES}
    for property_record in properties.values():
        status = str(property_record.get("Status", "Unknown"))
        properties_by_status[status] = properties_by_status.get(status, 0) + 1

    for prop_id, viewers in property_events.items():
        status = str(properties[prop_id].get("Status", "Unknown"))
        views_by_status[status] = views_by_status.get(status, 0) + len(viewers)

    by_property = []
    for prop_id, property_record in properties.items():
        viewers = property_events.get(prop_id, [])
        by_property.append(
            {
                "property_id": prop_id,
                "title": property_record.get("Title", prop_id),
                "status": property_record.get("Status", "Unknown"),
                "detail_opens": len(viewers),
                "unique_viewers": len(set(viewers)),
                "requests_after_view": requests_after_view[prop_id],
                "price_lakhs": property_record.get("Price (Lakhs)"),
            }
        )
    by_property.sort(
        key=lambda item: (-item["detail_opens"], item["property_id"])
    )

    return {
        "total_properties": len(properties),
        "total_detail_opens": len(events),
        "properties_viewed": len(property_events),
        "unique_viewers": len({event["username"] for event in events}),
        "viewer_property_pairs": viewed_pairs,
        "requests_after_view": len(converted_pairs),
        "view_to_request_rate": (
            len(converted_pairs) / viewed_pairs * 100 if viewed_pairs else 0.0
        ),
        "daily": daily,
        "properties_by_status": [
            {"status": status, "properties": count}
            for status, count in properties_by_status.items()
        ],
        "views_by_status": [
            {"status": status, "detail_opens": count}
            for status, count in views_by_status.items()
        ],
        "by_property": by_property,
    }
