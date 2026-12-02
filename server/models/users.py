"""User and rider database access."""
import uuid

from psycopg.rows import Row


def _row_to_dict(row: Row) -> dict:
    return dict(row._asdict()) if hasattr(row, "_asdict") else dict(row)


def user_public(row) -> dict:
    """User fields safe to return to the client (never the password hash)."""
    u = _row_to_dict(row)
    return {
        "id": str(u["id"]),
        "name": u["name"],
        "phone": u["phone"],
        "email": u["email"],
        "role": u["role"],
        "photoUrl": u.get("photo_url"),
        "createdAt": u["created_at"],
    }


def update_user_profile(conn, user_id: str, *, name: str | None = None, phone: str | None = None):
    fields = []
    params = []
    if name is not None:
        fields.append("name = %s")
        params.append(name)
    if phone is not None:
        fields.append("phone = %s")
        params.append(phone)
    if not fields:
        return find_user_by_id(conn, user_id)
    fields.append("updated_at = now()")
    params.append(user_id)
    query = f"UPDATE users SET {', '.join(fields)} WHERE id = %s RETURNING *"
    return conn.execute(query, tuple(params)).fetchone()


def update_user_photo(conn, user_id: str, photo_url: str):
    return conn.execute(
        "UPDATE users SET photo_url = %s, updated_at = now() WHERE id = %s RETURNING *",
        (photo_url, user_id),
    ).fetchone()


def find_user_by_email(conn, email: str):
    return conn.execute(
        "SELECT * FROM users WHERE email = %s", (email,)
    ).fetchone()


def insert_user(conn, *, name: str, phone: str, email: str, password_hash: str, role: str):
    return conn.execute(
        """INSERT INTO users (name, phone, email, password_hash, role)
           VALUES (%s, %s, %s, %s, %s)
           RETURNING *""",
        (name, phone, email, password_hash, role),
    ).fetchone()


def insert_rider_profile(
    conn,
    user_id: str,
    motorcycle_number: str | None,
    motorcycle_model: str | None,
    *,
    verified: bool = False,
):
    conn.execute(
        """INSERT INTO riders (user_id, motorcycle_number, motorcycle_model, verification_status, verified_at)
           VALUES (%s, %s, %s, %s, CASE WHEN %s THEN now() END)""",
        (user_id, motorcycle_number, motorcycle_model, "verified" if verified else "pending", verified),
    )


def set_rider_verification(conn, user_id: str, status: str):
    """Admin decision on a rider. Rejected riders are forced offline."""
    return conn.execute(
        """UPDATE riders
           SET verification_status = %(status)s,
               verified_at = CASE WHEN %(status)s = 'verified' THEN now() ELSE NULL END,
               availability_status = CASE WHEN %(status)s = 'verified' THEN availability_status ELSE 'offline' END,
               updated_at = now()
           WHERE user_id = %(id)s
           RETURNING *""",
        {"status": status, "id": user_id},
    ).fetchone()


def list_riders_by_verification(conn, status: str | None = None):
    query = """SELECT u.id, u.name, u.phone, u.email, u.created_at,
                      r.motorcycle_number, r.motorcycle_model, r.verification_status, r.verified_at
               FROM riders r JOIN users u ON u.id = r.user_id"""
    params: tuple = ()
    if status:
        query += " WHERE r.verification_status = %s"
        params = (status,)
    query += " ORDER BY u.created_at DESC LIMIT 200"
    return conn.execute(query, params).fetchall()


def rate_rider(conn, rider_id: str, rating: int):
    """Fold one new rating into the rider's running average."""
    return conn.execute(
        """UPDATE riders
           SET rating = ROUND(((COALESCE(rating, 0) * rating_count + %(r)s)::numeric / (rating_count + 1)), 2),
               rating_count = rating_count + 1,
               updated_at = now()
           WHERE user_id = %(id)s
           RETURNING *""",
        {"r": rating, "id": rider_id},
    ).fetchone()


def find_user_by_id(conn, user_id: str):
    try:
        uuid.UUID(str(user_id))
    except ValueError:
        return None
    return conn.execute("SELECT * FROM users WHERE id = %s", (user_id,)).fetchone()


def find_rider_by_user_id(conn, user_id: str):
    return conn.execute("SELECT * FROM riders WHERE user_id = %s", (user_id,)).fetchone()


def update_rider_status(conn, user_id: str, availability_status: str):
    return conn.execute(
        """UPDATE riders
           SET availability_status = %s, updated_at = now()
           WHERE user_id = %s
           RETURNING *""",
        (availability_status, user_id),
    ).fetchone()


def mark_rider_busy(conn, user_id: str):
    """Atomically claim a rider for a ride; fails if they aren't online."""
    return conn.execute(
        """UPDATE riders
           SET availability_status = 'busy', updated_at = now()
           WHERE user_id = %s AND availability_status = 'online'
           RETURNING *""",
        (user_id,),
    ).fetchone()


def update_rider_location(conn, user_id: str, latitude: float, longitude: float):
    return conn.execute(
        """UPDATE riders
           SET current_latitude = %s, current_longitude = %s,
               location_updated_at = now(), updated_at = now()
           WHERE user_id = %s
           RETURNING *""",
        (latitude, longitude, user_id),
    ).fetchone()


def upsert_customer_location(conn, user_id: str, latitude: float, longitude: float):
    return conn.execute(
        """INSERT INTO customer_locations (user_id, latitude, longitude)
           VALUES (%s, %s, %s)
           ON CONFLICT (user_id)
           DO UPDATE SET latitude = EXCLUDED.latitude,
                         longitude = EXCLUDED.longitude,
                         updated_at = now()
           RETURNING *""",
        (user_id, latitude, longitude),
    ).fetchone()


# MVP matching radius from the README ("Search radius: 3 km").
NEARBY_RADIUS_KM = 3.0


def find_nearby_riders(conn, latitude: float, longitude: float, radius_km: float = NEARBY_RADIUS_KM):
    """Riders who are online and within radius_km of the given point.

    Haversine distance in SQL (no extensions needed). location_updated_at must
    be recent enough that we trust the rider is actually still there.
    """
    return conn.execute(
        """WITH candidates AS (
             SELECT r.user_id, r.motorcycle_number, r.motorcycle_model,
                    r.rating, r.rating_count,
                    r.current_latitude, r.current_longitude,
                    r.location_updated_at,
                    u.name, u.phone,
                    6371.0 * 2 * asin(sqrt(
                      power(sin(radians(r.current_latitude - %(lat)s) / 2), 2) +
                      cos(radians(%(lat)s)) * cos(radians(r.current_latitude)) *
                      power(sin(radians(r.current_longitude - %(lon)s) / 2), 2)
                    )) AS distance_km
             FROM riders r
             JOIN users u ON u.id = r.user_id
             WHERE r.availability_status = 'online'
               AND r.current_latitude IS NOT NULL
               AND r.current_longitude IS NOT NULL
               AND r.verification_status = 'verified'
               AND r.location_updated_at > now() - interval '15 minutes'
           )
           SELECT * FROM candidates
           WHERE distance_km <= %(radius_km)s
           ORDER BY distance_km ASC
           LIMIT 25""",
        {"lat": latitude, "lon": longitude, "radius_km": radius_km},
    ).fetchall()
