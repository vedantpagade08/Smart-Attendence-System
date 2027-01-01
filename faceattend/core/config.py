import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[2]
MODELS_DIR = BASE_DIR / "models"
YUNET_MODEL = MODELS_DIR / "face_detection_yunet_2023mar.onnx"
SFACE_MODEL = MODELS_DIR / "face_recognition_sface_2021dec.onnx"

try:
    import config_secrets as _secrets
    ADMIN_EMAIL = getattr(_secrets, "ADMIN_EMAIL", "")
    ADMIN_PASSWORD_HASH = getattr(_secrets, "ADMIN_PASSWORD_HASH", "")
except ImportError:
    ADMIN_EMAIL = os.environ.get("FACE_ADMIN_EMAIL", "")
    ADMIN_PASSWORD_HASH = os.environ.get("FACE_ADMIN_PASSWORD_HASH", "")

# set at sign-in
CURRENT_EMAIL = ""
CURRENT_ROLE = ""

REGISTRATION_CAMERA_INDEX = int(os.environ.get("REG_CAMERA_INDEX", "0"))
ATTENDANCE_CAMERA_INDEX = int(os.environ.get("ATT_CAMERA_INDEX", "1"))
REGISTRATION_CAMERA_ID = "REG_CAM"
ATTENDANCE_CAMERA_ID = "WALL_CAM"

FRAME_WIDTH = 640
FRAME_HEIGHT = 480
TARGET_FPS = 15

MIN_FACE_SIZE = 80
MAX_FACE_SIZE_RATIO = 0.85
MIN_SHARPNESS = 60.0
MIN_BRIGHTNESS = 40
MAX_BRIGHTNESS = 220
MAX_YAW_RATIO = 0.55
DUPLICATE_COSINE_THRESHOLD = 0.92
COLLECTION_INTERVAL_MS = 400

POSE_TARGETS = {
    "front": 5,
    "left_angled": 3,
    "right_angled": 3,
    "left_side": 2,
    "right_side": 2,
}
TARGET_SAMPLES = sum(POSE_TARGETS.values())
POSE_SIGN = 1

RECOGNITION_THRESHOLD = 0.45
REVIEW_THRESHOLD = 0.38
ENROLL_DUPLICATE_THRESHOLD = 0.60

DOOR_LINE_X_RATIO = 0.50
INSIDE_IS_RIGHT = True
TRACK_MATCH_PX = 90
TRACK_MAX_MISSES = 12
TRACK_MIN_HITS = 4
EVENT_COOLDOWN_SECONDS = 4.0

TIMEZONE = "Asia/Kolkata"

MIN_PRESENCE_RATIO = 0.5   # share of a lecture needed to count as present
REQUIRED_PERCENT = 75.0    # below this a student is listed as a defaulter

SQL_SERVER = os.environ.get("SQL_SERVER", r".\SQLEXPRESS")
SQL_DATABASE = os.environ.get("SQL_DATABASE", "FaceCollectionTestDB")
SQL_DRIVER = os.environ.get("SQL_DRIVER", "{ODBC Driver 18 for SQL Server}")
SQL_TRUSTED = os.environ.get("SQL_TRUSTED", "yes").lower() in ("1", "true", "yes")
SQL_USER = os.environ.get("SQL_USER", "")
SQL_PASSWORD = os.environ.get("SQL_PASSWORD", "")

ALERT_MIN_HELD = 3        # no email until a subject has had this many lectures
ALERT_COOLDOWN_DAYS = 7   # at most one email per student in this period

try:
    import email_secrets as _mail
except ImportError:
    _mail = None
SMTP_HOST = getattr(_mail, "SMTP_HOST", os.environ.get("SMTP_HOST", ""))
SMTP_PORT = int(getattr(_mail, "SMTP_PORT", os.environ.get("SMTP_PORT", "587")))
SMTP_USER = getattr(_mail, "SMTP_USER", os.environ.get("SMTP_USER", ""))
SMTP_PASSWORD = getattr(_mail, "SMTP_PASSWORD", os.environ.get("SMTP_PASSWORD", ""))

# Empty = SQL Server's default backup folder. Best set to another drive.
BACKUP_DIR = os.environ.get("BACKUP_DIR", "")


def get_connection_string() -> str:
    if SQL_TRUSTED:
        return (
            f"DRIVER={SQL_DRIVER};"
            f"SERVER={SQL_SERVER};"
            f"DATABASE={SQL_DATABASE};"
            f"Trusted_Connection=yes;"
            f"TrustServerCertificate=yes;"
        )
    return (
        f"DRIVER={SQL_DRIVER};"
        f"SERVER={SQL_SERVER};"
        f"DATABASE={SQL_DATABASE};"
        f"UID={SQL_USER};"
        f"PWD={SQL_PASSWORD};"
        f"TrustServerCertificate=yes;"
    )