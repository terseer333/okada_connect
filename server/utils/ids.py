"""Path-parameter helpers."""
import uuid

from fastapi import HTTPException


def require_uuid(value: str, what: str = "Ride") -> str:
    """Reject malformed ids with a 404 instead of letting Postgres raise a 500."""
    try:
        return str(uuid.UUID(str(value)))
    except (ValueError, TypeError):
        raise HTTPException(status_code=404, detail=f"{what} not found.") from None
