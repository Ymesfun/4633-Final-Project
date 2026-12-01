from flask import Blueprint, request, jsonify
from datetime import datetime
from db import get_db
import mysql.connector

scores_bp = Blueprint('scores', __name__, url_prefix='/api/v1/scores')

@scores_bp.get("/leaderboard/<int:challenge_id>")
def get_leaderboard(challenge_id):
    conn = None
    cursor = None
    try:
        conn = get_db()
        cursor = conn.cursor(dictionary=True)

        query = """
            SELECT s.score_id, s.user_id, u.name, s.score_value, s.submitted_at, s.updated_at
            FROM scores s
            JOIN users u ON s.user_id = u.user_id
            WHERE s.challenge_id = %s
            ORDER BY s.score_value DESC, s.submitted_at ASC, u.name ASC
        """
        cursor.execute(query, (challenge_id,))
        rows = cursor.fetchall()

        # Assign ranks dynamically in the API (Insane overhead if we reshuffle the table constantly in sql, ton of writes!)
        leaderboard = []
        for idx, row in enumerate(rows, start=1):
            leaderboard.append({
                "rank": idx,
                "score_id": row["score_id"],
                "user_id": row["user_id"],
                "name": row["name"],
                "score": float(row["score_value"]),
                "submitted_at": row["submitted_at"].isoformat(),
                "was_corrected": row["updated_at"] is not None
            })

        return jsonify({"challenge_id": challenge_id, "leaderboard": leaderboard}), 200

    except mysql.connector.Error:
        return jsonify({"error": "Database error occurred"}), 500
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()