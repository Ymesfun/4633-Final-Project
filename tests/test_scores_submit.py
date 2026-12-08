import unittest
from datetime import datetime, timedelta
from decimal import Decimal
from unittest.mock import patch, MagicMock

from flask import Flask
from routes.scores_api import scores_bp


def make_client():
    app = Flask(__name__)
    app.register_blueprint(scores_bp)
    return app.test_client()

# sets event time to starts hour before ends in an hour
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
HEADERS = {"X-User-Id": "5"}


class SubmitScoreTests(unittest.TestCase):
    @patch("routes.scores_api.get_db")
    def test_requires_auth(self, get_db):
        get_db.return_value, _ = fake_db([])
        res = make_client().post("/api/v1/scores/1", json={"score": 10})
        self.assertEqual(res.status_code, 401)

    @patch("routes.scores_api.get_db")
    def test_non_member_rejected(self, get_db):
        get_db.return_value, _ = fake_db([PARTICIPANT, challenge_row(), None])
        res = make_client().post("/api/v1/scores/1", json={"score": 10}, headers=HEADERS)
        self.assertEqual(res.status_code, 403)

    @patch("routes.scores_api.get_db")
    def test_ended_challenge_rejected(self, get_db):
        past = datetime.now() - timedelta(hours=1)
        row = challenge_row(start_datetime=past - timedelta(hours=1), end_datetime=past)
        get_db.return_value, _ = fake_db([PARTICIPANT, row])
        res = make_client().post("/api/v1/scores/1", json={"score": 10}, headers=HEADERS)
        self.assertEqual(res.status_code, 409)

    @patch("routes.scores_api.get_db")
    def test_out_of_range_rejected(self, get_db):
        get_db.return_value, _ = fake_db([PARTICIPANT, challenge_row(), {"x": 1}])
        res = make_client().post("/api/v1/scores/1", json={"score": 5000}, headers=HEADERS)
        self.assertEqual(res.status_code, 400)

    @patch("routes.scores_api.get_db")
    def test_valid_submit_writes_score_and_audit_in_one_commit(self, get_db):
        conn, cur = fake_db([PARTICIPANT, challenge_row(), {"x": 1}])
        get_db.return_value = conn
        res = make_client().post("/api/v1/scores/1", json={"score": 850}, headers=HEADERS)
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.get_json()["score_id"], 7)
        self.assertEqual(cur.execute.call_count, 5)  # user, challenge, member, score, audit
        conn.commit.assert_called_once()


if __name__ == "__main__":
    unittest.main()