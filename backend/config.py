import os
import re
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("DATA_DIR", BASE_DIR / "data")).expanduser()
DATA_DIR.mkdir(parents=True, exist_ok=True)
UPLOAD_ROOT = DATA_DIR / "uploads"
UPLOAD_ROOT.mkdir(parents=True, exist_ok=True)

USERS_FILE = DATA_DIR / "users.json"
PROPERTIES_FILE = DATA_DIR / "properties.json"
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