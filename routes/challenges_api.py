from datetime import datetime
from flask import Blueprint, request, jsonify
import mysql.connector
from db import get_db
from routes.auth_api import get_current_user
challenges_bp = Blueprint('challenges', __name__, url_prefix='/api/v1/challenges')


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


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


# ---------------------------------------------------------------------------
# Organizer endpoints
# ---------------------------------------------------------------------------

@challenges_bp.post("")
def create_challenge():
    conn = cursor = None
    try:
        conn = get_db()
        cursor = conn.cursor(dictionary=True)

        user = get_current_user(cursor)
        if not user:
            return jsonify({"error": "Authentication required"}), 401
        if user["role"] != "organizer":
            return jsonify({"error": "Only organizers can create challenges"}), 403

        data, err = validate_challenge(request.get_json(silent=True) or {})
        if err:
            return jsonify({"error": err}), 400
        if data["end_datetime"] <= data["start_datetime"]:
            return jsonify({"error": "end_datetime must be after start_datetime"}), 400
        if data["min_score"] > data["max_score"]:
            return jsonify({"error": "min_score cannot be greater than max_score"}), 400

        cursor.execute(
            """INSERT INTO challenges
               (title, description, organizer_id, start_datetime, end_datetime, min_score, max_score)
               VALUES (%s, %s, %s, %s, %s, %s, %s)""",
            (data["title"], data.get("description"), user["user_id"],
             data["start_datetime"], data["end_datetime"],
             data["min_score"], data["max_score"]),
        )
        conn.commit()
        return jsonify({"challenge_id": cursor.lastrowid, "message": "Challenge created"}), 201

    except mysql.connector.Error:
        if conn:
            conn.rollback()
        return jsonify({"error": "Database error occurred"}), 500
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()


@challenges_bp.put("/<int:challenge_id>")
def update_challenge(challenge_id):
    conn = cursor = None
    try:
        conn = get_db()
        cursor = conn.cursor(dictionary=True)

        user = get_current_user(cursor)
        if not user:
            return jsonify({"error": "Authentication required"}), 401

        cursor.execute("SELECT * FROM challenges WHERE challenge_id = %s", (challenge_id,))
        existing = cursor.fetchone()
        if not existing:
            return jsonify({"error": "Challenge not found"}), 404
        if existing["organizer_id"] != user["user_id"]:
            return jsonify({"error": "Only the challenge's organizer can edit it"}), 403

        data, err = validate_challenge(request.get_json(silent=True) or {}, partial=True)
        if err:
            return jsonify({"error": err}), 400
        if not data:
            return jsonify({"error": "No valid fields supplied"}), 400

        merged = {**existing, **data}
        if merged["end_datetime"] <= merged["start_datetime"]:
            return jsonify({"error": "end_datetime must be after start_datetime"}), 400
        if merged["min_score"] > merged["max_score"]:
            return jsonify({"error": "min_score cannot be greater than max_score"}), 400

        # Changing the valid score range after scores exist could invalidate them.
        if "min_score" in data or "max_score" in data:
            cursor.execute("SELECT COUNT(*) AS n FROM scores WHERE challenge_id = %s", (challenge_id,))
            if cursor.fetchone()["n"] > 0:
                return jsonify({"error": "Cannot change score range once scores have been submitted"}), 409

        set_clause = ", ".join(f"{col} = %s" for col in data)
        cursor.execute(
            f"UPDATE challenges SET {set_clause} WHERE challenge_id = %s",
            (*data.values(), challenge_id),
        )
        conn.commit()
        return jsonify({"message": "Challenge updated"}), 200

    except mysql.connector.Error:
        if conn:
            conn.rollback()
        return jsonify({"error": "Database error occurred"}), 500
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()


@challenges_bp.get("/<int:challenge_id>/members")
def list_members(challenge_id):
    conn = cursor = None
    try:
        conn = get_db()
        cursor = conn.cursor(dictionary=True)

        user = get_current_user(cursor)
        if not user:
            return jsonify({"error": "Authentication required"}), 401

        cursor.execute("SELECT organizer_id FROM challenges WHERE challenge_id = %s", (challenge_id,))
        ch = cursor.fetchone()
        if not ch:
            return jsonify({"error": "Challenge not found"}), 404
        if ch["organizer_id"] != user["user_id"]:
            return jsonify({"error": "Only the challenge's organizer can view members"}), 403

        cursor.execute(
            """SELECT u.user_id, u.name, u.email, m.joined_at
               FROM challenge_members m
               JOIN users u ON m.user_id = u.user_id
               WHERE m.challenge_id = %s
               ORDER BY m.joined_at ASC""",
            (challenge_id,),
        )
        members = [
            {"user_id": r["user_id"], "name": r["name"], "email": r["email"],
             "joined_at": r["joined_at"].isoformat()}
            for r in cursor.fetchall()
        ]
        return jsonify({"challenge_id": challenge_id, "members": members}), 200

    except mysql.connector.Error:
        return jsonify({"error": "Database error occurred"}), 500
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()


# ---------------------------------------------------------------------------
# Public / participant endpoints
# ---------------------------------------------------------------------------

@challenges_bp.get("")
def list_challenges():
    """Optional query params: ?status=active|upcoming|ended  &organizer_id=<id>"""
    conn = cursor = None
    try:
        conn = get_db()
        cursor = conn.cursor(dictionary=True)

        query = "SELECT * FROM challenges"
        params = []
        organizer_id = request.args.get("organizer_id", type=int)
        if organizer_id:
            query += " WHERE organizer_id = %s"
            params.append(organizer_id)
        query += " ORDER BY start_datetime DESC"

        cursor.execute(query, params)
        challenges = [serialize(r) for r in cursor.fetchall()]

        status = request.args.get("status")
        if status in ("active", "upcoming", "ended"):
            challenges = [c for c in challenges if c["status"] == status]

        return jsonify({"challenges": challenges}), 200

    except mysql.connector.Error:
        return jsonify({"error": "Database error occurred"}), 500
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()


@challenges_bp.get("/<int:challenge_id>")
def get_challenge(challenge_id):
    conn = cursor = None
    try:
        conn = get_db()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT * FROM challenges WHERE challenge_id = %s", (challenge_id,))
        row = cursor.fetchone()
        if not row:
            return jsonify({"error": "Challenge not found"}), 404

        result = serialize(row)
        cursor.execute(
            "SELECT COUNT(*) AS n FROM challenge_members WHERE challenge_id = %s", (challenge_id,)
        )
        result["member_count"] = cursor.fetchone()["n"]
        return jsonify(result), 200

    except mysql.connector.Error:
        return jsonify({"error": "Database error occurred"}), 500
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()


@challenges_bp.post("/<int:challenge_id>/join")
def join_challenge(challenge_id):
    conn = cursor = None
    try:
        conn = get_db()
        cursor = conn.cursor(dictionary=True)

        user = get_current_user(cursor)
        if not user:
            return jsonify({"error": "Authentication required"}), 401

        cursor.execute("SELECT * FROM challenges WHERE challenge_id = %s", (challenge_id,))
        ch = cursor.fetchone()
        if not ch:
            return jsonify({"error": "Challenge not found"}), 404
        if challenge_status(ch["start_datetime"], ch["end_datetime"]) == "ended":
            return jsonify({"error": "This challenge has ended"}), 409

        try:
            # UNIQUE (challenge_id, user_id) makes this safe against double-clicks / simultaneous requests
            cursor.execute(
                "INSERT INTO challenge_members (challenge_id, user_id) VALUES (%s, %s)",
                (challenge_id, user["user_id"]),
            )
            conn.commit()
        except mysql.connector.IntegrityError:
            conn.rollback()
            return jsonify({"error": "Already a member of this challenge"}), 409

        return jsonify({"message": "Joined challenge"}), 201

    except mysql.connector.Error:
        if conn:
            conn.rollback()
        return jsonify({"error": "Database error occurred"}), 500
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()


@challenges_bp.delete("/<int:challenge_id>/leave")
def leave_challenge(challenge_id):
    conn = cursor = None
    try:
        conn = get_db()
        cursor = conn.cursor(dictionary=True)

        user = get_current_user(cursor)
        if not user:
            return jsonify({"error": "Authentication required"}), 401

        cursor.execute(
            "DELETE FROM challenge_members WHERE challenge_id = %s AND user_id = %s",
            (challenge_id, user["user_id"]),
        )
        conn.commit()
        if cursor.rowcount == 0:
            return jsonify({"error": "Not a member of this challenge"}), 404
        return jsonify({"message": "Left challenge"}), 200

    except mysql.connector.Error:
        if conn:
            conn.rollback()
        return jsonify({"error": "Database error occurred"}), 500
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()

@challenges_bp.delete("/<int:challenge_id>")
def delete_challenge(challenge_id):
    conn = cursor = None
    try:
        conn = get_db()
        cursor = conn.cursor(dictionary=True)

        user = get_current_user(cursor)
        if not user:
            return jsonify({"error": "Authentication required"}), 401

        cursor.execute("SELECT organizer_id FROM challenges WHERE challenge_id = %s", (challenge_id,))
        existing = cursor.fetchone()
        if not existing:
            return jsonify({"error": "Challenge not found"}), 404
        if existing["organizer_id"] != user["user_id"]:
            return jsonify({"error": "Only the challenge's organizer can delete it"}), 403

        cursor.execute("DELETE FROM challenges WHERE challenge_id = %s", (challenge_id,))
        conn.commit()
        return jsonify({"message": "Challenge deleted"}), 200

    except mysql.connector.Error:
        if conn:
            conn.rollback()
        return jsonify({"error": "Database error occurred"}), 500
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()