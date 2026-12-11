import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend import storage


class PropertyStatusTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.properties_file = Path(self.temp_dir.name) / "properties.json"
        self.file_patch = patch.object(
            storage, "PROPERTIES_FILE", self.properties_file
        )
        self.file_patch.start()
        self.properties_file.write_text(
            json.dumps(
                [
                    {
                        "ID": "PROP-001",
                        "Title": "Test Property",
                        "Owner": "owner",
                        "Status": "Available",
                    }
                ]
            )
        )

    def tearDown(self):
        self.file_patch.stop()
        self.temp_dir.cleanup()

    def test_owner_can_update_status_without_changing_other_fields(self):
        storage.update_property_status("owner", "PROP-001", "Reserved")

        property_record = json.loads(self.properties_file.read_text())[0]
        self.assertEqual(property_record["Status"], "Reserved")
        self.assertEqual(property_record["Title"], "Test Property")
        self.assertEqual(property_record["Owner"], "owner")

    def test_status_update_rejects_invalid_status_or_non_owner(self):
        with self.assertRaisesRegex(ValueError, "Invalid property status"):
            storage.update_property_status("owner", "PROP-001", "Pending")

        with self.assertRaisesRegex(ValueError, "own properties"):
            storage.update_property_status("someone-else", "PROP-001", "Sold")

        self.assertEqual(
            json.loads(self.properties_file.read_text())[0]["Status"],
            "Available",
        )


if __name__ == "__main__":
    unittest.main()
