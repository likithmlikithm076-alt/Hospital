import os
from datetime import timedelta
from decimal import Decimal
from urllib.parse import quote_plus

from dotenv import load_dotenv

basedir = os.path.abspath(os.path.dirname(__file__))
load_dotenv(os.path.join(basedir, ".env"), override=False)


def _build_mysql_uri() -> str:
    explicit_url = (os.environ.get("DATABASE_URL") or "").strip()
    if explicit_url:
        # Render / Heroku may supply postgres:// or mysql:// which SQLAlchemy 2.x needs normalized.
        if explicit_url.startswith("postgres://"):
            return explicit_url.replace("postgres://", "postgresql://", 1)
        if explicit_url.startswith("mysql://"):
            return explicit_url.replace("mysql://", "mysql+pymysql://", 1)
        return explicit_url

    user = os.environ.get("MYSQL_USER", "root")
    password = quote_plus(os.environ.get("MYSQL_PASSWORD", ""))
    host = os.environ.get("MYSQL_HOST", "127.0.0.1")
    port = os.environ.get("MYSQL_PORT", "3306")
    db_name = os.environ.get("MYSQL_DATABASE", "hospital_mgmt")

    if password:
        auth = f"{user}:{password}"
    else:
        auth = user

    return f"mysql+pymysql://{auth}@{host}:{port}/{db_name}?charset=utf8mb4"


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY") or "dev-only-change-this-secret-key-in-production"
    SQLALCHEMY_DATABASE_URI = _build_mysql_uri()
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {
        "pool_pre_ping": True,
        "pool_recycle": 280,
    }

    # Security & CSRF
    WTF_CSRF_ENABLED = True
    WTF_CSRF_TIME_LIMIT = int(os.environ.get("WTF_CSRF_TIME_LIMIT", 3600))
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.environ.get("SESSION_COOKIE_SECURE", "false").lower() == "true"
    REMEMBER_COOKIE_HTTPONLY = True
    REMEMBER_COOKIE_SAMESITE = "Lax"
    REMEMBER_COOKIE_SECURE = SESSION_COOKIE_SECURE
    PERMANENT_SESSION_LIFETIME = timedelta(hours=8)

    # Pagination
    ITEMS_PER_PAGE = 10

    # File Uploads
    UPLOAD_FOLDER = os.environ.get("UPLOAD_FOLDER") or os.path.join(basedir, "uploads")
    MAX_CONTENT_LENGTH = 5 * 1024 * 1024  # 5 MB max upload
    ALLOWED_REPORT_EXTENSIONS = {"pdf", "png", "jpg", "jpeg"}
    ALLOWED_IMAGE_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}

    # Password Reset Token Expiry (seconds)
    RESET_TOKEN_MAX_AGE = int(os.environ.get("RESET_TOKEN_MAX_AGE", 1800))

    # Hospital Branding
    HOSPITAL_NAME = os.environ.get("HOSPITAL_NAME", "CarePulse Multispecialty Hospital")
    HOSPITAL_TAGLINE = os.environ.get("HOSPITAL_TAGLINE", "Compassionate Care, Modern Medicine")
    HOSPITAL_ADDRESS = os.environ.get(
        "HOSPITAL_ADDRESS", "42 Health Avenue, Indiranagar, Bengaluru 560038"
    )
    HOSPITAL_PHONE = os.environ.get("HOSPITAL_PHONE", "+91 80 4123 4567")
    HOSPITAL_EMAIL = os.environ.get("HOSPITAL_EMAIL", "care@carepulse.example.com")
    HOSPITAL_CURRENCY = os.environ.get("HOSPITAL_CURRENCY", "₹")
    DEFAULT_TAX_RATE = Decimal(os.environ.get("DEFAULT_TAX_RATE", "5.00"))


class DevelopmentConfig(Config):
    DEBUG = True


class TestingConfig(Config):
    TESTING = True
    DEBUG = False
    SQLALCHEMY_DATABASE_URI = os.environ.get("TEST_DATABASE_URL", "sqlite:///:memory:")
    SQLALCHEMY_ENGINE_OPTIONS = {}
    WTF_CSRF_ENABLED = True
    SESSION_COOKIE_SECURE = False


class ProductionConfig(Config):
    DEBUG = False
    SESSION_COOKIE_SECURE = os.environ.get("SESSION_COOKIE_SECURE", "true").lower() == "true"


config_map = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
    "default": DevelopmentConfig,
}
