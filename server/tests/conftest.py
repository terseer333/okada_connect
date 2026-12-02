"""Test environment: isolated upload dir and a long JWT secret, set before the app is imported."""
import os
import tempfile

os.environ.setdefault("JWT_SECRET", "test-secret-" + "x" * 40)
os.environ.setdefault("UPLOAD_DIR", tempfile.mkdtemp(prefix="okada-uploads-"))
os.environ.setdefault("AUTO_VERIFY_RIDERS", "false")
os.environ.setdefault("ADMIN_API_KEY", "test-admin-key")
os.environ.setdefault("AUTH_RATE_LIMIT_PER_MINUTE", "1000")
