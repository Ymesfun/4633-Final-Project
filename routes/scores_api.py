from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from flask import Blueprint, request, jsonify
import mysql.connector
from db import get_db
# Reuse the temporary auth stub; swap to the real auth helper when auth_api.py is done.
from routes.challenges_api import get_current_user, challenge_status

scores_bp = Blueprint('scores', __name__, url_prefix='/api/v1/scores')

# ---------------------------------------------------------------------------
# Policy (the "define how ties, invalid scores, corrections, late submissions
# are handled" requirement) -- keep this in sync with the report:
#   * Ties:        equal scores share a rank (1, 2, 2, 4). The earlier submission
#                  is listed first within a tie.
#   * Invalid:     non-numeric, NaN/Infinity, or outside the challenge's
#                  [min_score, max_score] -> 400.
#   * Late:        submissions after end_datetime (or before start) -> rejected.
#   * One score:   each member has ONE score per challenge. Participants cannot
#                  overwrite it; only the organizer can correct it, with a
#                  required reason. Every submit/correction is audit logged.
# ---------------------------------------------------------------------------


def parse_score(raw, min_score, max_score):
    """Returns (Decimal, error_message). Rounds to 2 decimals."""
    if isinstance(raw, bool) or raw is None:
        return None, "score must be a number"
    try:
        value = Decimal(str(raw))
    except (InvalidOperation, ValueError):
        return None, "score must be a number"
    if not value.is_finite():
        return None, "score must be a finite number"
    value = value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if value < Decimal(str(min_score)) or value > Decimal(str(max_score)):
        return None, f"score must be between {float(min_score)} and {float(max_score)}"
    return value, None


def close(cursor, conn):
    if cursor:
        cursor.close()
    if conn:
        conn.close()


# ---------------------------------------------------------------------------
# Leaderboard (moved here from auth_api.py)
# ---------------------------------------------------------------------------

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
        rows = cursor.fetchall()

        # Ranks are computed here instead of stored (avoids mass rewrites on every change).
        leaderboard = []
        prev_score, prev_rank = None, 0
        for idx, row in enumerate(rows, start=1):
            score = float(row["score_value"])
            rank = prev_rank if score == prev_score else idx  # competition ranking: 1, 2, 2, 4
            prev_score, prev_rank = score, rank
            leaderboard.append({
                "rank": rank,
                "score_id": row["score_id"],
                "user_id": row["user_id"],
                "name": row["name"],
                "score": score,
                "submitted_at": row["submitted_at"].isoformat(),
                "updated_at": row["updated_at"].isoformat() if row["updated_at"] else None,
                "was_corrected": row["updated_at"] is not None,
            })

        return jsonify({"challenge_id": challenge_id, "leaderboard": leaderboard}), 200

    except mysql.connector.Error:
        return jsonify({"error": "Database error occurred"}), 500
    finally:
        close(cursor, conn)


# ---------------------------------------------------------------------------
# Participant: submit a score
# ---------------------------------------------------------------------------

@scores_bp.post("")
def submit_score():
    """Body: {"challenge_id": 1, "score": 850.5}"""
    conn = cursor = None
    try:
        conn = get_db()
        cursor = conn.cursor(dictionary=True)

        user = get_current_user(cursor)
        if not user:
            return jsonify({"error": "Authentication required"}), 401

        data = request.get_json(silent=True) or {}
        challenge_id = data.get("challenge_id")
        if not isinstance(challenge_id, int) or isinstance(challenge_id, bool):
            return jsonify({"error": "challenge_id must be an integer"}), 400

        cursor.execute("SELECT * FROM challenges WHERE challenge_id = %s", (challenge_id,))
        challenge = cursor.fetchone()
        if not challenge:
            return jsonify({"error": "Challenge not found"}), 404

        status = challenge_status(challenge["start_datetime"], challenge["end_datetime"])
        if status == "upcoming":
            return jsonify({"error": "Challenge has not started yet"}), 409
        if status == "ended":
            return jsonify({"error": "Challenge has ended; late submissions are not accepted"}), 409

        cursor.execute(
            "SELECT 1 FROM challenge_members WHERE challenge_id = %s AND user_id = %s",
            (challenge_id, user["user_id"]),
        )
        if not cursor.fetchone():
            return jsonify({"error": "Join the challenge before submitting a score"}), 403

        score, err = parse_score(data.get("score"), challenge["min_score"], challenge["max_score"])
        if err:
            return jsonify({"error": err}), 400

        try:
            # Needs UNIQUE (challenge_id, user_id) on scores (see ALTER TABLE note) so that
            # two simultaneous submissions can't both succeed.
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
            conn.commit()  # score + audit row are saved together or not at all
        except mysql.connector.IntegrityError:
            conn.rollback()
            return jsonify({"error": "You already submitted a score for this challenge"}), 409

        return jsonify({"score_id": score_id, "score": float(score), "message": "Score submitted"}), 201

    except mysql.connector.Error:
        if conn:
            conn.rollback()
        return jsonify({"error": "Database error occurred"}), 500
    finally:
        close(cursor, conn)


# ---------------------------------------------------------------------------
# Organizer: correct a score
# ---------------------------------------------------------------------------

@scores_bp.put("/<int:score_id>/correct")
def correct_score(score_id):
    """Body: {"new_score": 900, "reason": "Typo in original entry"}"""
    conn = cursor = None
    try:
        conn = get_db()
        cursor = conn.cursor(dictionary=True)

        user = get_current_user(cursor)
        if not user:
            return jsonify({"error": "Authentication required"}), 401

        data = request.get_json(silent=True) or {}
        reason = (data.get("reason") or "").strip()
        if not reason or len(reason) > 255:
            return jsonify({"error": "reason is required (max 255 characters)"}), 400

        # Lock the row so two organizers can't correct the same score at the same moment.
        cursor.execute(
            """SELECT s.score_id, s.score_value, c.organizer_id, c.min_score, c.max_score
               FROM scores s
               JOIN challenges c ON s.challenge_id = c.challenge_id
               WHERE s.score_id = %s
               FOR UPDATE""",
            (score_id,),
        )
        row = cursor.fetchone()
        if not row:
            conn.rollback()
            return jsonify({"error": "Score not found"}), 404
        if row["organizer_id"] != user["user_id"]:
            conn.rollback()
            return jsonify({"error": "Only the challenge's organizer can correct scores"}), 403

        new_score, err = parse_score(data.get("new_score"), row["min_score"], row["max_score"])
        if err:
            conn.rollback()
            return jsonify({"error": err}), 400

        old_score = row["score_value"]
        if new_score == old_score:
            conn.rollback()
            return jsonify({"error": "new_score is the same as the current score"}), 400

        cursor.execute("UPDATE scores SET score_value = %s WHERE score_id = %s", (new_score, score_id))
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
        close(cursor, conn)


# ---------------------------------------------------------------------------
# Organizer: audit history
# ---------------------------------------------------------------------------

@scores_bp.get("/audit/<int:challenge_id>")
def get_audit_log(challenge_id):
    """Full submit/correction history for a challenge (newest first). Optional ?score_id= filter."""
    conn = cursor = None
    try:
        conn = get_db()
        cursor = conn.cursor(dictionary=True)

        user = get_current_user(cursor)
        if not user:
            return jsonify({"error": "Authentication required"}), 401

        cursor.execute("SELECT organizer_id FROM challenges WHERE challenge_id = %s", (challenge_id,))
        challenge = cursor.fetchone()
        if not challenge:
            return jsonify({"error": "Challenge not found"}), 404
        if challenge["organizer_id"] != user["user_id"]:
            return jsonify({"error": "Only the challenge's organizer can view the audit log"}), 403

        query = """
            SELECT a.audit_id, a.score_id, a.action_type, a.old_score, a.new_score, a.reason,
                   a.changed_at, a.changed_by_user_id, p.name AS participant_name, cb.name AS changed_by_name
            FROM score_audit_log a
            JOIN scores s ON a.score_id = s.score_id
            JOIN users p ON s.user_id = p.user_id
            JOIN users cb ON a.changed_by_user_id = cb.user_id
            WHERE s.challenge_id = %s
        """
        params = [challenge_id]
        score_id = request.args.get("score_id", type=int)
        if score_id:
            query += " AND a.score_id = %s"
            params.append(score_id)
        query += " ORDER BY a.changed_at DESC, a.audit_id DESC"

        cursor.execute(query, params)
        history = [{
            "audit_id": r["audit_id"],
            "score_id": r["score_id"],
            "participant": r["participant_name"],
            "action": r["action_type"],
            "old_score": float(r["old_score"]) if r["old_score"] is not None else None,
            "new_score": float(r["new_score"]),
            "reason": r["reason"],
            "changed_by": r["changed_by_name"],
            "changed_at": r["changed_at"].isoformat(),
        } for r in cursor.fetchall()]

        return jsonify({"challenge_id": challenge_id, "history": history}), 200

    except mysql.connector.Error:
        return jsonify({"error": "Database error occurred"}), 500
    finally:
        close(cursor, conn)
