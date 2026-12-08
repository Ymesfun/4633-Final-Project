from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import mysql.connector
from flask import Blueprint, request, jsonify
from db import get_db
from routes.challenges_api import get_current_user, challenge_status
scores_bp = Blueprint("scores", __name__, url_prefix="/api/v1/scores")
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from routes.challenges_api import get_current_user, challenge_status

# ---------------------------------------------------------------------------
# Submit a score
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


# ---------------------------------------------------------------------------
# score correction + history
# ---------------------------------------------------------------------------

@scores_bp.put("/<int:challenge_id>/<int:score_id>")
def correct_score(challenge_id, score_id):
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
        if user["role"] != "organizer" or challenge["organizer_id"] != user["user_id"]:
            return jsonify({"error": "Only the challenge's organizer can correct scores"}), 403

        body = request.get_json(silent=True) or {}
        reason = (body.get("reason") or "").strip()
        if not reason or len(reason) > 255:
            return jsonify({"error": "reason is required (max 255 characters)"}), 400

        new_score, err = parse_score(body.get("new_score"), challenge["min_score"], challenge["max_score"])
        if err:
            return jsonify({"error": err}), 400

        # lcok the row so two corrections cant overwrite each other
        cursor.execute(
            "SELECT score_id, score_value FROM scores WHERE score_id = %s AND challenge_id = %s FOR UPDATE",
            (score_id, challenge_id),
        )
        existing = cursor.fetchone()
        if not existing:
            conn.rollback()
            return jsonify({"error": "Score not found"}), 404

        old_score = existing["score_value"]
        if Decimal(str(old_score)) == new_score:
            conn.rollback()
            return jsonify({"error": "New score is the same as the current score"}), 400

        # Score update + audit row succeed or fail together
        cursor.execute(
            "UPDATE scores SET score_value = %s WHERE score_id = %s",
            (new_score, score_id),
        )
        cursor.execute(
            """INSERT INTO score_audit_log
               (score_id, changed_by_user_id, action_type, old_score, new_score, reason)
               VALUES (%s, %s, 'CORRECTION', %s, %s, %s)""",
            (score_id, user["user_id"], old_score, new_score, reason),
        )
        conn.commit()

        return jsonify({
            "score_id": score_id,
            "old_score": float(old_score),
            "new_score": float(new_score),
            "message": "Score corrected",
        }), 200

    except mysql.connector.Error:
        if conn:
            conn.rollback()
        return jsonify({"error": "Database error occurred"}), 500
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()


@scores_bp.get("/history/<int:score_id>")
def score_history(score_id):
    # Full change history for one score.
    conn = cursor = None
    try:
        conn = get_db()
        cursor = conn.cursor(dictionary=True)

        user = get_current_user(cursor)
        if not user:
            return jsonify({"error": "Authentication required"}), 401

        cursor.execute(
            """SELECT s.challenge_id, s.user_id, c.organizer_id
               FROM scores s
               JOIN challenges c ON s.challenge_id = c.challenge_id
               WHERE s.score_id = %s""",
            (score_id,),
        )
        info = cursor.fetchone()
        if not info:
            return jsonify({"error": "Score not found"}), 404
        if user["user_id"] not in (info["user_id"], info["organizer_id"]):
            return jsonify({"error": "Not allowed to view this score's history"}), 403

        cursor.execute(
            """SELECT a.audit_id, a.action_type, a.old_score, a.new_score, a.reason,
                      a.changed_at, u.name AS changed_by
               FROM score_audit_log a
               JOIN users u ON a.changed_by_user_id = u.user_id
               WHERE a.score_id = %s
               ORDER BY a.changed_at ASC, a.audit_id ASC""",
            (score_id,),
        )
        history = [
            {
                "audit_id": r["audit_id"],
                "action": r["action_type"],
                "old_score": None if r["old_score"] is None else float(r["old_score"]),
                "new_score": float(r["new_score"]),
                "reason": r["reason"],
                "changed_by": r["changed_by"],
                "changed_at": r["changed_at"].isoformat(),
            }
            for r in cursor.fetchall()
        ]
        return jsonify({"score_id": score_id, "history": history}), 200

    except mysql.connector.Error:
        return jsonify({"error": "Database error occurred"}), 500
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()


# testing
@scores_bp.get("/leaderboard/<int:challenge_id>")
def get_leaderboard(challenge_id):
    conn = cursor = None
    try:
        conn = get_db()
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT s.score_id, s.user_id, u.name, s.score_value, s.submitted_at, s.updated_at
            FROM scores s
            JOIN users u ON s.user_id = u.user_id
            WHERE s.challenge_id = %s
            ORDER BY s.score_value DESC, s.submitted_at ASC, u.name ASC
            """,
            (challenge_id,),
        )
        leaderboard = [
            {
                "rank": idx,
                "score_id": r["score_id"],
                "user_id": r["user_id"],
                "name": r["name"],
                "score": float(r["score_value"]),
                "submitted_at": r["submitted_at"].isoformat(),
                "was_corrected": r["updated_at"] is not None,
            }
            for idx, r in enumerate(cursor.fetchall(), start=1)
        ]
        return jsonify({"challenge_id": challenge_id, "leaderboard": leaderboard}), 200
    except mysql.connector.Error:
        return jsonify({"error": "Database error occurred"}), 500
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()
