import os
import re
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def _resolve_data_dir(environ):
    configured_dir = environ.get("DATA_DIR")
    if configured_dir:
        return Path(configured_dir).expanduser()
    if environ.get("WEBSITE_SITE_NAME"):
        return Path(environ.get("HOME") or "/home").expanduser() / "data"
    return BASE_DIR / "data"


def _initialize_json_file(path, initial_content):
    try:
        with path.open("x", encoding="utf-8") as json_file:
            json_file.write(initial_content)
    except FileExistsError:
        pass


DATA_DIR = _resolve_data_dir(os.environ)
DATA_DIR.mkdir(parents=True, exist_ok=True)
UPLOAD_ROOT = DATA_DIR / "uploads"
UPLOAD_ROOT.mkdir(parents=True, exist_ok=True)

USERS_FILE = DATA_DIR / "users.json"
PROPERTIES_FILE = DATA_DIR / "properties.json"
DATA_TEMPLATES_DIR = BASE_DIR / "data_templates"
_initialize_json_file(
    USERS_FILE,
    (DATA_TEMPLATES_DIR / "users.json").read_text(encoding="utf-8"),
)
_initialize_json_file(
    PROPERTIES_FILE,
    (DATA_TEMPLATES_DIR / "properties.json").read_text(encoding="utf-8"),
)
MAGIC_LINKS_DB = DATA_DIR / "magic_links.sqlite3"
AUTH_SESSIONS_DB = DATA_DIR / "auth_sessions.sqlite3"
ANALYTICS_DB = DATA_DIR / "analytics.sqlite3"

ROLE_OWNER = "owner"
ROLE_USER = "user"

PBKDF2_ITERATIONS = 200_000
USERNAME_PATTERN = re.compile(r"^[a-z0-9_]{3,30}$")
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MIN_PASSWORD_LENGTH = 8

OTP_TTL_SECONDS = 300
OTP_MAX_ATTEMPTS = 5
RESEND_COOLDOWN = 30

PROPERTY_COLUMNS = ["ID", "Title", "Location", "Area (Sq.Ft)", "Price (Lakhs)", "Status", "Owner"]
PROPERTY_STATUSES = ("Available", "Reserved", "Sold")
PAGE_SIZE = 10