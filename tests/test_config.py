import tempfile
import unittest
from pathlib import Path

from backend.config import BASE_DIR, _initialize_json_file, _resolve_data_dir


class DataDirectoryTests(unittest.TestCase):
    def test_azure_app_service_uses_persistent_home_directory(self):
        with tempfile.TemporaryDirectory() as home:
            data_dir = _resolve_data_dir({
                "WEBSITE_SITE_NAME": "room-tour",
                "HOME": home,
            })

        self.assertEqual(data_dir, Path(home) / "data")

    def test_configured_data_directory_takes_precedence(self):
        data_dir = _resolve_data_dir({
            "DATA_DIR": "~/persistent-data",
            "WEBSITE_SITE_NAME": "room-tour",
            "HOME": "/home",
        })

        self.assertEqual(data_dir, Path("~/persistent-data").expanduser())

    def test_local_default_remains_in_project_data_directory(self):
        self.assertEqual(_resolve_data_dir({}), BASE_DIR / "data")

    def test_json_files_are_initialized_without_overwriting_existing_data(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            users_file = Path(temp_dir) / "users.json"
            properties_file = Path(temp_dir) / "properties.json"
            users_file.write_text('{"existing": true}')

            _initialize_json_file(users_file, "{}")
            _initialize_json_file(properties_file, "[]")

            self.assertEqual(users_file.read_text(), '{"existing": true}')
            self.assertEqual(properties_file.read_text(), "[]")


if __name__ == "__main__":
    unittest.main()
