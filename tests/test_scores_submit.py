import unittest
from datetime import datetime, timedelta
from decimal import Decimal
from unittest.mock import patch, MagicMock
import mysql.connector

from flask import Flask
from routes.scores_api import scores_bp


def make_client(user_id=None):
    app = Flask(__name__)
    app.secret_key = "test-secret"
    app.register_blueprint(scores_bp)
    client = app.test_client()
    if user_id is not None:
        with client.session_transaction() as sess:
            sess["user_id"] = user_id
    return client


def challenge_row(**overrides):
    now = datetime.now()
    row = {
        "challenge_id": 1,
        "start_datetime": now - timedelta(hours=1),
        "end_datetime": now + timedelta(hours=1),
        "min_score": Decimal("0"),
        "max_score": Decimal("1000"),
    }
    row.update(overrides)
    return row


def fake_db(fetchone_results):
    conn, cur = MagicMock(), MagicMock()
    conn.cursor.return_value = cur
    cur.fetchone.side_effect = fetchone_results
    cur.lastrowid = 7
    return conn, cur


PARTICIPANT = {"user_id": 5, "role": "participant"}


class SubmitScoreTests(unittest.TestCase):
    @patch("routes.scores_api.get_db")
    def test_requires_auth(self, get_db):
        get_db.return_value, _ = fake_db([])
        res = make_client().post("/api/v1/scores/1", json={"score": 10})
        self.assertEqual(res.status_code, 401)

    @patch("routes.scores_api.get_db")
    def test_non_member_rejected(self, get_db):
        get_db.return_value, _ = fake_db([PARTICIPANT, challenge_row(), None])
        res = make_client(user_id=5).post("/api/v1/scores/1", json={"score": 10})
        self.assertEqual(res.status_code, 403)

    @patch("routes.scores_api.get_db")
    def test_ended_challenge_rejected(self, get_db):
        past = datetime.now() - timedelta(hours=1)
        row = challenge_row(start_datetime=past - timedelta(hours=1), end_datetime=past)
        get_db.return_value, _ = fake_db([PARTICIPANT, row])
        res = make_client(user_id=5).post("/api/v1/scores/1", json={"score": 10})
        self.assertEqual(res.status_code, 409)

    @patch("routes.scores_api.get_db")
    def test_upcoming_challenge_rejected(self, get_db):
        future = datetime.now() + timedelta(hours=1)
        row = challenge_row(start_datetime=future, end_datetime=future + timedelta(hours=1))
        get_db.return_value, _ = fake_db([PARTICIPANT, row])
        res = make_client(user_id=5).post("/api/v1/scores/1", json={"score": 10})
        self.assertEqual(res.status_code, 409)

    @patch("routes.scores_api.get_db")
    def test_out_of_range_rejected(self, get_db):
        get_db.return_value, _ = fake_db([PARTICIPANT, challenge_row(), {"1": 1}])
        res = make_client(user_id=5).post("/api/v1/scores/1", json={"score": 5000})
        self.assertEqual(res.status_code, 400)

    @patch("routes.scores_api.get_db")
    def test_duplicate_submission_rejected(self, get_db):
        conn, cur = fake_db([PARTICIPANT, challenge_row(), {"1": 1}])
        cur.execute.side_effect = [None, None, None, mysql.connector.IntegrityError("Duplicate")]
        get_db.return_value = conn
        res = make_client(user_id=5).post("/api/v1/scores/1", json={"score": 850})
        self.assertEqual(res.status_code, 409)
        conn.rollback.assert_called_once()

    @patch("routes.scores_api.get_db")
    def test_valid_submit_writes_score_and_audit_in_one_commit(self, get_db):
        conn, cur = fake_db([PARTICIPANT, challenge_row(), {"1": 1}])
        get_db.return_value = conn
        res = make_client(user_id=5).post("/api/v1/scores/1", json={"score": 850})
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.get_json()["score_id"], 7)
        self.assertEqual(cur.execute.call_count, 5)  # user, challenge, member, score, audit
        conn.commit.assert_called_once()


class LeaderboardApiTests(unittest.TestCase):
    @patch("routes.scores_api.get_db")
    def test_get_leaderboard_returns_ranked_entries(self, get_db):
        conn, cur = fake_db([])
        cur.fetchall.return_value = [
            {
                "score_id": 2,
                "user_id": 8,
                "name": "Bao",
                "score_value": Decimal("950.00"),
                "submitted_at": datetime(2026, 12, 8, 9, 0),
                "updated_at": None,
            },
            {
                "score_id": 1,
                "user_id": 5,
                "name": "Pat",
                "score_value": Decimal("850.00"),
                "submitted_at": datetime(2026, 12, 8, 9, 5),
                "updated_at": datetime(2026, 12, 8, 9, 10),
            },
        ]
        get_db.return_value = conn

        res = make_client().get("/api/v1/scores/leaderboard/1")
        self.assertEqual(res.status_code, 200)
        board = res.get_json()["leaderboard"]
        self.assertEqual(len(board), 2)
        self.assertEqual((board[0]["rank"], board[0]["name"], board[0]["was_corrected"]), (1, "Bao", False))
        self.assertEqual((board[1]["rank"], board[1]["name"], board[1]["was_corrected"]), (2, "Pat", True))


if __name__ == "__main__":
    unittest.main()