import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from backend import analytics


class PropertyAnalyticsTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database_path = Path(self.temp_dir.name) / "analytics.sqlite3"
        self.analytics_db_patcher = patch.object(
            analytics, "ANALYTICS_DB", self.database_path
        )
        self.analytics_db_patcher.start()
        self.properties = {
            "PROP-001": {
                "ID": "PROP-001",
                "Title": "Owner listing",
                "Status": "Available",
                "Owner": "owner",
            },
            "PROP-002": {
                "ID": "PROP-002",
                "Title": "Another owner listing",
                "Status": "Sold",
                "Owner": "owner",
            },
            "PROP-003": {
                "ID": "PROP-003",
                "Title": "Other owner's listing",
                "Status": "Available",
                "Owner": "other_owner",
            },
        }
        self.properties_patcher = patch.object(
            analytics, "property_lookup", return_value=self.properties
        )
        self.properties_patcher.start()
        self.user_patcher = patch.object(
            analytics,
            "get_user",
            return_value={"role": "user"},
        )
        self.user_patcher.start()
        self.requests_patcher = patch.object(
            analytics,
            "list_property_access_requests",
            return_value=[
                {
                    "username": "alice",
                    "prop_id": "PROP-001",
                    "created_at": 1_700_000_100,
                },
                {
                    "username": "alice",
                    "prop_id": "PROP-002",
                    "created_at": 1_699_999_900,
                },
            ],
        )
        self.requests_patcher.start()

    def tearDown(self):
        self.requests_patcher.stop()
        self.user_patcher.stop()
        self.properties_patcher.stop()
        self.analytics_db_patcher.stop()
        self.temp_dir.cleanup()

    def test_owner_analytics_aggregates_views_and_following_requests(self):
        with patch.object(
            analytics.time,
            "time",
            side_effect=[
                1_700_000_000,
                1_700_000_010,
                1_700_086_400,
                1_700_000_020,
            ],
        ):
            analytics.record_property_view("alice", "PROP-001")
            analytics.record_property_view("bob", "PROP-001")
            analytics.record_property_view("alice", "PROP-002")
            analytics.record_property_view("alice", "PROP-003")

        result = analytics.get_owner_analytics("owner")

        self.assertEqual(result["total_properties"], 2)
        self.assertEqual(result["total_detail_opens"], 3)
        self.assertEqual(result["properties_viewed"], 2)
        self.assertEqual(result["unique_viewers"], 2)
        self.assertEqual(result["requests_after_view"], 1)
        self.assertAlmostEqual(result["view_to_request_rate"], 100 / 3)
        self.assertEqual(len(result["daily"]), 2)
        self.assertEqual(
            {item["property_id"] for item in result["by_property"]},
            {"PROP-001", "PROP-002"},
        )
        self.assertEqual(
            {
                item["status"]: item["detail_opens"]
                for item in result["views_by_status"]
            },
            {"Available": 2, "Reserved": 0, "Sold": 1},
        )
        self.assertEqual(
            {
                item["status"]: item["properties"]
                for item in result["properties_by_status"]
            },
            {"Available": 1, "Reserved": 0, "Sold": 1},
        )

    def test_view_recording_rejects_non_user_and_missing_property(self):
        with patch.object(
            analytics, "get_user", return_value={"role": "owner"}
        ):
            with self.assertRaises(analytics.AnalyticsError):
                analytics.record_property_view("owner", "PROP-001")

        with self.assertRaises(analytics.AnalyticsError):
            analytics.record_property_view("alice", "MISSING")


if __name__ == "__main__":
    unittest.main()
