"""Admin endpoints for rider verification (Phase 9).

Protected by the ADMIN_API_KEY environment variable, sent as the
`X-Admin-Key` header. If ADMIN_API_KEY is empty the endpoints are disabled.
"""
import hmac
from typing import Literal

from fastapi import APIRouter, Depends, Header, HTTPException
from psycopg import Connection

from config import settings
from config.db import get_conn
from models import users
from utils.ids import require_uuid

router = APIRouter(prefix="/api/admin", tags=["admin"])


def require_admin(x_admin_key: str | None = Header(default=None)) -> None:
    if not settings.ADMIN_API_KEY:
        raise HTTPException(status_code=404, detail="Not found")
    if not x_admin_key or not hmac.compare_digest(x_admin_key, settings.ADMIN_API_KEY):
        raise HTTPException(status_code=401, detail="Invalid admin key")


ADMIN = [Depends(require_admin)]


def _rider_summary(row) -> dict:
    r = users._row_to_dict(row)
    return {
        "userId": str(r["id"]),
        "name": r["name"],
        "phone": r["phone"],
        "email": r["email"],
        "motorcycleNumber": r["motorcycle_number"],
        "motorcycleModel": r["motorcycle_model"],
        "verificationStatus": r["verification_status"],
        "verifiedAt": r["verified_at"],
        "registeredAt": r["created_at"],
    }


@router.get("/riders", dependencies=ADMIN)
def list_riders(
    status: Literal["pending", "verified", "rejected"] | None = None,
    conn: Connection = Depends(get_conn),
):
    """Riders by verification status (default: all)."""
    return {"riders": [_rider_summary(r) for r in users.list_riders_by_verification(conn, status)]}


@router.post("/riders/{user_id}/verify", dependencies=ADMIN)
def verify_rider(user_id: str, conn: Connection = Depends(get_conn)):
    return _decide(conn, user_id, "verified")


@router.post("/riders/{user_id}/reject", dependencies=ADMIN)
def reject_rider(user_id: str, conn: Connection = Depends(get_conn)):
    return _decide(conn, user_id, "rejected")


def _decide(conn: Connection, user_id: str, status: str) -> dict:
    rider = users.set_rider_verification(conn, require_uuid(user_id, "Rider"), status)
    if rider is None:
        raise HTTPException(status_code=404, detail="Rider not found.")
    return {"userId": user_id, "verificationStatus": rider.verification_status}
