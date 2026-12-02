"""User profile endpoints: read profile, update profile, and upload photo."""
import os
import time
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from psycopg import Connection

from config import settings
from config.db import get_conn
from middleware.auth import get_current_user
from models import users
from schemas import ProfileUpdateRequest

router = APIRouter(prefix="/api/users", tags=["users"])

# Directory where uploaded profile photos are stored
UPLOAD_DIR = Path(os.environ.get("UPLOAD_DIR") or Path(__file__).resolve().parent.parent.parent / "uploads")
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)


@router.get("/me", dependencies=[Depends(get_current_user)])
def get_me(user=Depends(get_current_user), conn: Connection = Depends(get_conn)):
    """Fetch current user profile."""
    u = users.find_user_by_id(conn, user["id"])
    if u is None:
        raise HTTPException(status_code=404, detail="User not found.")
    return {"user": users.user_public(u)}


@router.patch("/me", dependencies=[Depends(get_current_user)])
def update_profile(
    body: ProfileUpdateRequest,
    user=Depends(get_current_user),
    conn: Connection = Depends(get_conn),
):
    """Update profile name and/or phone."""
    u = users.update_user_profile(conn, user["id"], name=body.name, phone=body.phone)
    if u is None:
        raise HTTPException(status_code=404, detail="User not found.")
    return {"user": users.user_public(u)}


# First bytes of each allowed image type (the browser's content-type can be faked).
_IMAGE_SIGNATURES = {
    b"\xff\xd8\xff": ".jpg",
    b"\x89PNG\r\n\x1a\n": ".png",
    b"GIF87a": ".gif",
    b"GIF89a": ".gif",
}


def _detect_image_ext(head: bytes) -> str | None:
    for signature, ext in _IMAGE_SIGNATURES.items():
        if head.startswith(signature):
            return ext
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return ".webp"
    return None


@router.post("/me/photo", dependencies=[Depends(get_current_user)])
async def upload_photo(
    file: UploadFile = File(...),
    user=Depends(get_current_user),
    conn: Connection = Depends(get_conn),
):
    """Upload a profile photo (JPEG, PNG, WebP or GIF, max MAX_UPLOAD_MB)."""
    content = await file.read(settings.MAX_UPLOAD_BYTES + 1)
    if len(content) > settings.MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"Photo is too large. Maximum size is {settings.MAX_UPLOAD_BYTES // (1024 * 1024)} MB.",
        )
    ext = _detect_image_ext(content[:16])
    if not content or ext is None:
        raise HTTPException(status_code=400, detail="Only image files (JPEG, PNG, WebP, GIF) are allowed.")

    current = users.find_user_by_id(conn, user["id"])
    if current is None:
        raise HTTPException(status_code=404, detail="User not found.")

    filename = f"user_{user['id']}_{int(time.time())}{ext}"
    (UPLOAD_DIR / filename).write_bytes(content)

    photo_url = f"/uploads/{filename}"
    u = users.update_user_photo(conn, user["id"], photo_url)

    # Remove the previous photo so old files don't pile up on disk.
    old_url = current.photo_url or ""
    if old_url.startswith("/uploads/") and old_url != photo_url:
        old_path = UPLOAD_DIR / Path(old_url).name
        if old_path.is_file():
            old_path.unlink(missing_ok=True)

    return {"photoUrl": photo_url, "user": users.user_public(u)}
