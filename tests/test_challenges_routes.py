import unittest
from datetime import datetime, timedelta
from decimal import Decimal
from unittest.mock import patch, MagicMock
import mysql.connector

from flask import Flask
from routes.challenges_api import challenges_bp


def make_client(user_id=None):
    app = Flask(__name__)
    app.secret_key = "test-secret"
    app.register_blueprint(challenges_bp)
    client = app.test_client()
    if user_id is not None:
        with client.session_transaction() as sess:
            sess["user_id"] = user_id
    return client


def challenge_row(**overrides):
    now = datetime.now()
    row = {
        "challenge_id": 1,
        "title": "Spring Trivia",
        "description": "Campus trivia",
        "organizer_id": 1,
        "start_datetime": now - timedelta(hours=1),
        "end_datetime": now + timedelta(hours=1),
        "min_score": Decimal("0"),
        "max_score": Decimal("1000"),
    }
    row.update(overrides)
    return row


def fake_db(fetchone_results, lastrowid=10):
    conn, cur = MagicMock(), MagicMock()
    conn.cursor.return_value = cur
    cur.fetchone.side_effect = fetchone_results
    cur.lastrowid = lastrowid
    return conn, cur


ORGANIZER = {"user_id": 1, "role": "organizer"}
PARTICIPANT = {"user_id": 5, "role": "participant"}
VALID_CREATE = {
    "title": "Coding Sprint",
    "description": "Solve 5 problems",
    "start_datetime": "2026-12-10T09:00:00",
    "end_datetime": "2026-12-11T09:00:00",
    "min_score": 0,
    "max_score": 500,
}


class ChallengeCrudTests(unittest.TestCase):
    @patch("routes.challenges_api.get_db")
    def test_create_requires_auth_and_organizer_role(self, get_db):
        get_db.return_value, _ = fake_db([])
        res1 = make_client().post("/api/v1/challenges", json=VALID_CREATE)
        self.assertEqual(res1.status_code, 401)

        get_db.return_value, _ = fake_db([PARTICIPANT])
        res2 = make_client(user_id=5).post("/api/v1/challenges", json=VALID_CREATE)
        self.assertEqual(res2.status_code, 403)

    @patch("routes.challenges_api.get_db")
    def test_create_valid_challenge(self, get_db):
        conn, _ = fake_db([ORGANIZER], lastrowid=10)
        get_db.return_value = conn
        res = make_client(user_id=1).post("/api/v1/challenges", json=VALID_CREATE)
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.get_json()["challenge_id"], 10)
        conn.commit.assert_called_once()

    @patch("routes.challenges_api.get_db")
    def test_create_rejects_invalid_dates(self, get_db):
        get_db.return_value, _ = fake_db([ORGANIZER])
        bad = {**VALID_CREATE, "end_datetime": "2026-12-09T09:00:00"}
        res = make_client(user_id=1).post("/api/v1/challenges", json=bad)
        self.assertEqual(res.status_code, 400)

    @patch("routes.challenges_api.get_db")
    def test_update_challenge_checks_ownership_and_existing_scores(self, get_db):
        # Wrong organizer -> 403
        get_db.return_value, _ = fake_db([ORGANIZER, challenge_row(organizer_id=99)])
        res1 = make_client(user_id=1).put("/api/v1/challenges/1", json={"title": "Updated"})
        self.assertEqual(res1.status_code, 403)

        # Changing score range when scores already exist -> 409
        get_db.return_value, _ = fake_db([ORGANIZER, challenge_row(), {"n": 3}])
        res2 = make_client(user_id=1).put("/api/v1/challenges/1", json={"max_score": 2000})
        self.assertEqual(res2.status_code, 409)

        # Valid partial update -> 200
        conn, _ = fake_db([ORGANIZER, challenge_row()])
        get_db.return_value = conn
        res3 = make_client(user_id=1).put("/api/v1/challenges/1", json={"title": "New Title"})
        self.assertEqual(res3.status_code, 200)
        conn.commit.assert_called_once()

    @patch("routes.challenges_api.get_db")
    def test_delete_challenge(self, get_db):
        get_db.return_value, _ = fake_db([ORGANIZER, None])
        self.assertEqual(make_client(user_id=1).delete("/api/v1/challenges/1").status_code, 404)

        get_db.return_value, _ = fake_db([ORGANIZER, {"organizer_id": 99}])
        self.assertEqual(make_client(user_id=1).delete("/api/v1/challenges/1").status_code, 403)

        conn, _ = fake_db([ORGANIZER, {"organizer_id": 1}])
        get_db.return_value = conn
        res = make_client(user_id=1).delete("/api/v1/challenges/1")
        self.assertEqual(res.status_code, 200)
        conn.commit.assert_called_once()


class ChallengeReadAndMembershipTests(unittest.TestCase):
    @patch("routes.challenges_api.get_db")
    def test_list_challenges_filters_by_status(self, get_db):
        past = datetime.now() - timedelta(hours=2)
        conn, cur = fake_db([])
        cur.fetchall.return_value = [
            challenge_row(challenge_id=1, title="Active"),
            challenge_row(challenge_id=2, title="Ended", start_datetime=past - timedelta(hours=1), end_datetime=past),
        ]
        get_db.return_value = conn

        res = make_client().get("/api/v1/challenges?status=active")
        self.assertEqual(res.status_code, 200)
        items = res.get_json()["challenges"]
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["title"], "Active")

    @patch("routes.challenges_api.get_db")
    def test_get_challenge_returns_member_count(self, get_db):
        get_db.return_value, _ = fake_db([challenge_row(), {"n": 4}])
        res = make_client().get("/api/v1/challenges/1")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.get_json()["member_count"], 4)

    @patch("routes.challenges_api.get_db")
    def test_list_members_organizer_only(self, get_db):
        get_db.return_value, _ = fake_db([ORGANIZER, {"organizer_id": 99}])
        self.assertEqual(make_client(user_id=1).get("/api/v1/challenges/1/members").status_code, 403)

        conn, cur = fake_db([ORGANIZER, {"organizer_id": 1}])
        cur.fetchall.return_value = [
            {"user_id": 5, "name": "Pat", "email": "pat@campus.edu", "joined_at": datetime(2026, 12, 8, 9, 0)}
        ]
        get_db.return_value = conn
        res = make_client(user_id=1).get("/api/v1/challenges/1/members")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(len(res.get_json()["members"]), 1)

    @patch("routes.challenges_api.get_db")
    def test_join_and_leave_challenge(self, get_db):
        # Ended challenge cannot be joined -> 409
        past = datetime.now() - timedelta(hours=2)
        ended = challenge_row(start_datetime=past - timedelta(hours=1), end_datetime=past)
        get_db.return_value, _ = fake_db([PARTICIPANT, ended])
        self.assertEqual(make_client(user_id=5).post("/api/v1/challenges/1/join").status_code, 409)

        # Duplicate join -> 409
        conn, cur = fake_db([PARTICIPANT, challenge_row()])
        cur.execute.side_effect = [None, None, mysql.connector.IntegrityError("Duplicate")]
        get_db.return_value = conn
        self.assertEqual(make_client(user_id=5).post("/api/v1/challenges/1/join").status_code, 409)
        conn.rollback.assert_called_once()

        # Valid join -> 201
        conn, _ = fake_db([PARTICIPANT, challenge_row()])
        get_db.return_value = conn
        self.assertEqual(make_client(user_id=5).post("/api/v1/challenges/1/join").status_code, 201)
        conn.commit.assert_called_once()

        # Leave when not a member -> 404
        conn, cur = fake_db([PARTICIPANT])
        cur.rowcount = 0
        get_db.return_value = conn
        self.assertEqual(make_client(user_id=5).delete("/api/v1/challenges/1/leave").status_code, 404)

        # Valid leave -> 200
        conn, cur = fake_db([PARTICIPANT])
        cur.rowcount = 1
        get_db.return_value = conn
        self.assertEqual(make_client(user_id=5).delete("/api/v1/challenges/1/leave").status_code, 200)
        conn.commit.assert_called_once()


if __name__ == "__main__":
    unittest.main()