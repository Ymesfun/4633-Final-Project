from datetime import datetime
from flask import Blueprint, request, jsonify
import mysql.connector
from db import get_db

challenges_bp = Blueprint('challenges', __name__, url_prefix='/api/v1/challenges')


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def get_current_user(cursor):
    """
    TEMPORARY auth stub: reads the user id from an 'X-User-Id' header.
    Swap this body for whatever auth_api.py ends up exposing (JWT/session).
    Returns the user row (user_id, role) or None.
    """
    user_id = request.headers.get("X-User-Id")
    if not user_id or not user_id.isdigit():
        return None
    cursor.execute("SELECT user_id, role FROM users WHERE user_id = %s", (int(user_id),))
    return cursor.fetchone()


def parse_dt(value):
    """Parse an ISO-8601 string ('2026-12-10T09:00:00' or with a space). Returns None if invalid."""
    try:
        return datetime.fromisoformat(str(value).replace("Z", ""))
    except (ValueError, TypeError):
        return None


def challenge_status(start, end):
    now = datetime.now()
    if now < start:
        return "upcoming"
    if now > end:
        return "ended"
    return "active"


def serialize(row):
    return {
        "challenge_id": row["challenge_id"],
        "title": row["title"],
        "description": row["description"],
        "organizer_id": row["organizer_id"],
        "start_datetime": row["start_datetime"].isoformat(),
        "end_datetime": row["end_datetime"].isoformat(),
        "min_score": float(row["min_score"]),
        "max_score": float(row["max_score"]),
        "status": challenge_status(row["start_datetime"], row["end_datetime"]),
    }


def validate_challenge(data, partial=False):
    """Returns (cleaned_dict, error_message). With partial=True only supplied fields are checked."""
    cleaned = {}

    if "title" in data or not partial:
        title = (data.get("title") or "").strip()
        if not title or len(title) > 150:
            return None, "title is required (max 150 characters)"
        cleaned["title"] = title

    if "description" in data:
        cleaned["description"] = data.get("description")

    for field in ("start_datetime", "end_datetime"):
        if field in data or not partial:
            dt = parse_dt(data.get(field))
            if dt is None:
                return None, f"{field} is required and must be ISO format (YYYY-MM-DDTHH:MM:SS)"
            cleaned[field] = dt

    for field, default in (("min_score", 0), ("max_score", 1000)):
        if field in data or not partial:
            try:
                cleaned[field] = float(data.get(field, default))
            except (TypeError, ValueError):
                return None, f"{field} must be a number"

    return cleaned, None
