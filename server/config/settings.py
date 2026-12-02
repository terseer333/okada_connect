"""Environment-driven settings, validated once at startup."""
import os

DEV_JWT_SECRET = "dev-secret-change-me"


def _bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


ENV = os.environ.get("ENV", "development").strip().lower()
IS_PRODUCTION = ENV == "production"

# Comma-separated list of frontend origins allowed to call the API.
ALLOWED_ORIGINS = [
    o.strip().rstrip("/")
    for o in os.environ.get("ALLOWED_ORIGINS", "http://localhost:5173").split(",")
    if o.strip()
]

# New riders start as 'pending'. Set true for demos so riders can go online at once.
AUTO_VERIFY_RIDERS = _bool("AUTO_VERIFY_RIDERS", default=not IS_PRODUCTION)

# Required for the /api/admin endpoints (rider verification). Empty = admin API disabled.
ADMIN_API_KEY = os.environ.get("ADMIN_API_KEY", "").strip()

MAX_UPLOAD_BYTES = int(float(os.environ.get("MAX_UPLOAD_MB", "5")) * 1024 * 1024)

# Login/register attempts allowed per IP per minute.
AUTH_RATE_LIMIT_PER_MINUTE = int(os.environ.get("AUTH_RATE_LIMIT_PER_MINUTE", "10"))


def validate() -> None:
    """Refuse to boot in production with unsafe defaults."""
    secret = os.environ.get("JWT_SECRET", "")
    if IS_PRODUCTION:
        if not secret or secret == DEV_JWT_SECRET or len(secret) < 32:
            raise RuntimeError("JWT_SECRET must be set to a random string of at least 32 characters in production.")
        if not os.environ.get("DATABASE_URL"):
            raise RuntimeError("DATABASE_URL must be set in production.")
