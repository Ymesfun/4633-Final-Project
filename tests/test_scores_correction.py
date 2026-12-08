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


def challenge_row(**overrides):
    now = datetime.now()
    row = {
        "challenge_id": 1,
        "organizer_id": 1,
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
    return conn, cur


ORGANIZER = {"user_id": 1, "role": "organizer"}
PARTICIPANT = {"user_id": 5, "role": "participant"}
SCORE_ROW = {"score_id": 7, "score_value": Decimal("850.00")}
ORG_HEADERS = {"X-User-Id": "1"}
PART_HEADERS = {"X-User-Id": "5"}
GOOD_BODY = {"new_score": 580, "reason": "typo"}


class CorrectScoreTests(unittest.TestCase):
    @patch("routes.scores_api.get_db")
    def test_requires_auth(self, get_db):
        get_db.return_value, _ = fake_db([])
        res = make_client().put("/api/v1/scores/1/7", json=GOOD_BODY)
        self.assertEqual(res.status_code, 401)

    @patch("routes.scores_api.get_db")
    def test_participant_cannot_correct(self, get_db):
        get_db.return_value, _ = fake_db([PARTICIPANT, challenge_row()])
        res = make_client().put("/api/v1/scores/1/7", json=GOOD_BODY, headers=PART_HEADERS)
        self.assertEqual(res.status_code, 403)

    @patch("routes.scores_api.get_db")
    def test_other_organizer_cannot_correct(self, get_db):
        get_db.return_value, _ = fake_db([ORGANIZER, challenge_row(organizer_id=99)])
        res = make_client().put("/api/v1/scores/1/7", json=GOOD_BODY, headers=ORG_HEADERS)
        self.assertEqual(res.status_code, 403)

    @patch("routes.scores_api.get_db")
    def test_reason_required(self, get_db):
        get_db.return_value, _ = fake_db([ORGANIZER, challenge_row()])
        res = make_client().put("/api/v1/scores/1/7", json={"new_score": 580}, headers=ORG_HEADERS)
        self.assertEqual(res.status_code, 400)

    @patch("routes.scores_api.get_db")
    def test_score_not_found(self, get_db):
        get_db.return_value, _ = fake_db([ORGANIZER, challenge_row(), None])
        res = make_client().put("/api/v1/scores/1/7", json=GOOD_BODY, headers=ORG_HEADERS)
        self.assertEqual(res.status_code, 404)

    @patch("routes.scores_api.get_db")
    def test_same_score_rejected(self, get_db):
        get_db.return_value, _ = fake_db([ORGANIZER, challenge_row(), SCORE_ROW])
        res = make_client().put("/api/v1/scores/1/7", json={"new_score": 850, "reason": "x"}, headers=ORG_HEADERS)
        self.assertEqual(res.status_code, 400)

    @patch("routes.scores_api.get_db")
    def test_valid_correction_updates_score_and_logs_it(self, get_db):
        conn, cur = fake_db([ORGANIZER, challenge_row(), SCORE_ROW])
        get_db.return_value = conn
        res = make_client().put("/api/v1/scores/1/7", json=GOOD_BODY, headers=ORG_HEADERS)
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertEqual((data["old_score"], data["new_score"]), (850.0, 580.0))
        self.assertEqual(cur.execute.call_count, 5)  # user, challenge, lock score, update, audit
        conn.commit.assert_called_once()


class ScoreHistoryTests(unittest.TestCase):
    @patch("routes.scores_api.get_db")
    def test_owner_can_view_history(self, get_db):
        info = {"challenge_id": 1, "user_id": 5, "organizer_id": 1}
        conn, cur = fake_db([PARTICIPANT, info])
        cur.fetchall.return_value = [{
            "audit_id": 1, "action_type": "SUBMIT", "old_score": None,
            "new_score": Decimal("850.00"), "reason": None,
            "changed_at": datetime(2026, 12, 8, 9, 0), "changed_by": "Pat",
        }]
        get_db.return_value = conn
        res = make_client().get("/api/v1/scores/history/7", headers=PART_HEADERS)
        self.assertEqual(res.status_code, 200)
        history = res.get_json()["history"]
        self.assertEqual(len(history), 1)
        self.assertIsNone(history[0]["old_score"])
        self.assertEqual(history[0]["action"], "SUBMIT")

    @patch("routes.scores_api.get_db")
    def test_stranger_cannot_view_history(self, get_db):
        info = {"challenge_id": 1, "user_id": 5, "organizer_id": 1}
        get_db.return_value, _ = fake_db([{"user_id": 9, "role": "participant"}, info])
        res = make_client().get("/api/v1/scores/history/7", headers={"X-User-Id": "9"})
        self.assertEqual(res.status_code, 403)

    @patch("routes.scores_api.get_db")
    def test_unknown_score(self, get_db):
        get_db.return_value, _ = fake_db([PARTICIPANT, None])
        res = make_client().get("/api/v1/scores/history/7", headers=PART_HEADERS)
        self.assertEqual(res.status_code, 404)


if __name__ == "__main__":
    unittest.main()