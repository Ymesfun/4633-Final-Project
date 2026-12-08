from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import mysql.connector
from flask import Blueprint, request, jsonify
from db import get_db
from routes.challenges_api import get_current_user, challenge_status
scores_bp = Blueprint("scores", __name__, url_prefix="/api/v1/scores")
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from routes.challenges_api import get_current_user, challenge_status

# ---------------------------------------------------------------------------
# B3: Submit a score
# ---------------------------------------------------------------------------

TWO_PLACES = Decimal("0.01")


def parse_score(value, min_score, max_score):
    """Returns (Decimal, None) on success or (None, error_message).
    """
    if value is None or isinstance(value, bool):
        return None, "score is required and must be a number"
    try:
        score = Decimal(str(value))
        if not score.is_finite():
            return None, "score must be a finite number"
        score = score.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError):
        return None, "score must be a number"

    low = Decimal(str(min_score)).quantize(TWO_PLACES)
    high = Decimal(str(max_score)).quantize(TWO_PLACES)
    if score < low or score > high:
        return None, f"score must be between {low} and {high}"
    return score, None

@scores_bp.post("/<int:challenge_id>")
def submit_score(challenge_id):
    conn = cursor = None
    try:
        conn = get_db()
        cursor = conn.cursor(dictionary=True)

        user = get_current_user(cursor)
        if not user:
            return jsonify({"error": "Authentication required"}), 401

        cursor.execute("SELECT * FROM challenges WHERE challenge_id = %s", (challenge_id,))
        challenge = cursor.fetchone()
        if not challenge:
            return jsonify({"error": "Challenge not found"}), 404

        status = challenge_status(challenge["start_datetime"], challenge["end_datetime"])
        if status == "upcoming":
            return jsonify({"error": "This challenge has not started yet"}), 409
        if status == "ended":
            # reject late submission
            return jsonify({"error": "This challenge has ended"}), 409

        cursor.execute(
            "SELECT 1 FROM challenge_members WHERE challenge_id = %s AND user_id = %s",
            (challenge_id, user["user_id"]),
        )
        if not cursor.fetchone():
            return jsonify({"error": "Join the challenge before submitting a score"}), 403

        body = request.get_json(silent=True) or {}
        score, err = parse_score(body.get("score"), challenge["min_score"], challenge["max_score"])
        if err:
            return jsonify({"error": err}), 400

        try:
            # Score row + audit row succeed or fail together
            cursor.execute(
                "INSERT INTO scores (challenge_id, user_id, score_value) VALUES (%s, %s, %s)",
                (challenge_id, user["user_id"], score),
            )
            score_id = cursor.lastrowid
            cursor.execute(
                """INSERT INTO score_audit_log
                   (score_id, changed_by_user_id, action_type, old_score, new_score, reason)
                   VALUES (%s, %s, 'SUBMIT', NULL, %s, NULL)""",
                (score_id, user["user_id"], score),
            )
            conn.commit()
        except mysql.connector.IntegrityError:
            #catches doubleclicks or repeats
            conn.rollback()
            return jsonify({"error": "You have already submitted a score for this challenge"}), 409

        return jsonify({"score_id": score_id, "score": float(score), "message": "Score submitted"}), 201

    except mysql.connector.Error:
        if conn:
            conn.rollback()
        return jsonify({"error": "Database error occurred"}), 500
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()