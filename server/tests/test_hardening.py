"""Tests for verification, ratings, request expiry and input hardening."""
# ruff: noqa: F811  (pytest fixtures are imported by name)
import io
import uuid

from tests.test_new_endpoints import client, customer_user, db_conn, rider_user  # noqa: F401  (fixtures)
from utils import ratelimit

ADMIN = {"X-Admin-Key": "test-admin-key"}


def auth(user):
    return {"Authorization": f"Bearer {user['token']}"}


def _register(client, role, **extra):
    email = f"{role}_{uuid.uuid4().hex[:8]}@example.com"
    body = {"name": "Test", "phone": "+2348000000000", "email": email, "password": "password123", "role": role, **extra}
    res = client.post("/api/auth/register", json=body)
    assert res.status_code == 201, res.text
    return res.json()


def _create_ride(client, customer, lat=9.0765, lng=7.3986):
    res = client.post("/api/rides", json={"latitude": lat, "longitude": lng}, headers=auth(customer))
    assert res.status_code == 201, res.text
    return res.json()["ride"]["id"]


# ---- verification ---------------------------------------------------------

def test_new_rider_is_pending_and_cannot_go_online(client):
    data = _register(client, "rider", motorcycleNumber="BNA-1", motorcycleModel="Bajaj")
    headers = {"Authorization": f"Bearer {data['token']}"}
    profile = client.get("/api/riders/profile", headers=headers).json()["rider"]
    assert profile["verification_status"] == "pending"

    res = client.patch("/api/riders/status", json={"availabilityStatus": "online"}, headers=headers)
    assert res.status_code == 403
    assert "verification" in res.json()["detail"]


def test_admin_verifies_rider_then_rider_can_go_online(client):
    data = _register(client, "rider")
    rider_id = data["user"]["id"]
    headers = {"Authorization": f"Bearer {data['token']}"}

    pending = client.get("/api/admin/riders?status=pending", headers=ADMIN).json()["riders"]
    assert any(r["userId"] == rider_id for r in pending)

    assert client.post(f"/api/admin/riders/{rider_id}/verify", headers=ADMIN).status_code == 200
    res = client.patch("/api/riders/status", json={"availabilityStatus": "online"}, headers=headers)
    assert res.status_code == 200
    assert res.json()["rider"]["availability_status"] == "online"


def test_admin_requires_key(client):
    assert client.get("/api/admin/riders").status_code == 401
    assert client.get("/api/admin/riders", headers={"X-Admin-Key": "wrong"}).status_code == 401


def test_rider_cannot_set_busy_manually(client, rider_user):
    res = client.patch("/api/riders/status", json={"availabilityStatus": "busy"}, headers=auth(rider_user))
    assert res.status_code == 422


# ---- ride lifecycle -------------------------------------------------------

def test_full_ride_then_rating_updates_rider_average(client, customer_user, rider_user):
    ride_id = _create_ride(client, customer_user)
    assert client.post(f"/api/rides/{ride_id}/accept", json={}, headers=auth(rider_user)).status_code == 200

    # Can't change status mid-ride, and can't complete before starting.
    assert client.patch("/api/riders/status", json={"availabilityStatus": "offline"}, headers=auth(rider_user)).status_code == 409
    assert client.post(f"/api/rides/{ride_id}/complete", headers=auth(rider_user)).status_code == 409

    assert client.post(f"/api/rides/{ride_id}/start", headers=auth(rider_user)).status_code == 200
    assert client.post(f"/api/rides/{ride_id}/complete", headers=auth(rider_user)).status_code == 200

    res = client.post(f"/api/rides/{ride_id}/rate", json={"rating": 4, "comment": "Safe ride"}, headers=auth(customer_user))
    assert res.status_code == 200
    assert res.json()["ride"]["rideRating"] == 4

    again = client.post(f"/api/rides/{ride_id}/rate", json={"rating": 5}, headers=auth(customer_user))
    assert again.status_code == 409

    profile = client.get("/api/riders/profile", headers=auth(rider_user)).json()["rider"]
    assert profile["rating_count"] == 1
    assert profile["rating"] == 4


def test_rating_validation(client, customer_user):
    ride_id = str(uuid.uuid4())
    assert client.post(f"/api/rides/{ride_id}/rate", json={"rating": 6}, headers=auth(customer_user)).status_code == 422


def test_stale_pending_request_expires_and_unblocks_customer(client, db_conn, customer_user):
    ride_id = _create_ride(client, customer_user)
    db_conn.execute("UPDATE ride_requests SET requested_at = now() - interval '10 minutes' WHERE id = %s", (ride_id,))

    assert client.get("/api/rides/active", headers=auth(customer_user)).json()["ride"] is None
    _create_ride(client, customer_user)  # no 409: the stale request no longer blocks


def test_rider_without_gps_sees_no_requests(client, db_conn, rider_user):
    db_conn.execute(
        "UPDATE riders SET current_latitude = NULL, current_longitude = NULL WHERE user_id = %s", (rider_user["id"],)
    )
    res = client.get("/api/rides/nearby-requests", headers=auth(rider_user))
    assert res.json() == {"requests": []}


def test_tracking_has_no_invented_rider_position(client, db_conn, customer_user, rider_user):
    ride_id = _create_ride(client, customer_user)
    client.post(f"/api/rides/{ride_id}/accept", json={}, headers=auth(rider_user))
    db_conn.execute(
        "UPDATE riders SET current_latitude = NULL, current_longitude = NULL WHERE user_id = %s", (rider_user["id"],)
    )
    data = client.get(f"/api/rides/{ride_id}/tracking", headers=auth(customer_user)).json()
    assert data["riderPosition"] is None
    assert data["etaMinutes"] is None


# ---- input hardening ------------------------------------------------------

def test_malformed_ride_id_returns_404_not_500(client, customer_user):
    res = client.get("/api/rides/not-a-uuid/tracking", headers=auth(customer_user))
    assert res.status_code == 404


def test_history_limit_is_capped(client, customer_user):
    data = client.get("/api/rides/history?page=0&limit=100000", headers=auth(customer_user)).json()
    assert data["limit"] == 50 and data["page"] == 1


def test_photo_upload_rejects_non_images_and_large_files(client, customer_user):
    fake = {"file": ("x.png", io.BytesIO(b"<script>alert(1)</script>"), "image/png")}
    assert client.post("/api/users/me/photo", files=fake, headers=auth(customer_user)).status_code == 400

    big = b"\x89PNG\r\n\x1a\n" + b"0" * (6 * 1024 * 1024)
    res = client.post("/api/users/me/photo", files={"file": ("big.png", io.BytesIO(big), "image/png")}, headers=auth(customer_user))
    assert res.status_code == 413


def test_login_is_rate_limited(client, monkeypatch):
    from config import settings

    ratelimit.reset()
    monkeypatch.setattr(settings, "AUTH_RATE_LIMIT_PER_MINUTE", 3)
    body = {"email": "nobody@example.com", "password": "wrongpassword"}
    codes = [client.post("/api/auth/login", json=body).status_code for _ in range(4)]
    assert codes[:3] == [401, 401, 401]
    assert codes[3] == 429
    ratelimit.reset()


def test_health_reports_database(client):
    assert client.get("/api/health").json() == {"status": "ok", "database": "ok"}
