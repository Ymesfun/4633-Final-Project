
from flask import Blueprint, jsonify

scores_bp = Blueprint("scores", __name__, url_prefix="/api/v1/scores")


@scores_bp.get("/leaderboard/<int:challenge_id>")
def get_leaderboard(challenge_id):
    return jsonify({
        "challenge_id": challenge_id,
        "leaderboard": [
            {"user_id": 1, "name": "Alex", "score": 950, "was_corrected": False},
            {"user_id": 2, "name": "Bao", "score": 875, "was_corrected": False},
            {"user_id": 3, "name": "Casey", "score": 875, "was_corrected": False},
            {"user_id": 4, "name": "Dana", "score": 810, "was_corrected": True}
        ]
    }), 200
