import unittest
from unittest.mock import patch, MagicMock
import mysql.connector
from flask import Flask
from werkzeug.security import generate_password_hash

from routes.auth_api import auth_bp


def make_client():
    app = Flask(__name__)
    app.secret_key = "test-secret"
    app.register_blueprint(auth_bp)
    return app.test_client()


def fake_db(fetchone_result=None, lastrowid=1):
    conn, cur = MagicMock(), MagicMock()
    conn.cursor.return_value = cur
    cur.fetchone.return_value = fetchone_result
    cur.lastrowid = lastrowid
    return conn, cur


class AuthApiTests(unittest.TestCase):
    @patch("routes.auth_api.get_db")
    def test_register_success_sets_session(self, get_db):
        conn, cur = fake_db(lastrowid=42)
        get_db.return_value = conn
        client = make_client()

        res = client.post("/api/v1/auth/register", json={
            "name": "Alex",
            "email": "Alex@Campus.edu",
            "password": "password123",
            "role": "organizer",
        })
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.get_json()["user_id"], 42)
        conn.commit.assert_called_once()

        with client.session_transaction() as sess:
            self.assertEqual(sess["user_id"], 42)

    def test_register_rejects_short_password_and_bad_role(self):
        client = make_client()
        res1 = client.post("/api/v1/auth/register", json={
            "name": "Alex", "email": "a@b.com", "password": "123"
        })
        self.assertEqual(res1.status_code, 400)

        res2 = client.post("/api/v1/auth/register", json={
            "name": "Alex", "email": "a@b.com", "password": "password123", "role": "admin"
        })
        self.assertEqual(res2.status_code, 400)

    @patch("routes.auth_api.get_db")
    def test_register_duplicate_email_returns_409(self, get_db):
        conn, cur = fake_db()
        cur.execute.side_effect = mysql.connector.IntegrityError("Duplicate entry")
        get_db.return_value = conn

        res = make_client().post("/api/v1/auth/register", json={
            "name": "Alex", "email": "a@b.com", "password": "password123"
        })
        self.assertEqual(res.status_code, 409)
        conn.rollback.assert_called_once()

    @patch("routes.auth_api.get_db")
    def test_login_valid_and_invalid_credentials(self, get_db):
        user_row = {
            "user_id": 5,
            "name": "Pat",
            "email": "pat@campus.edu",
            "password_hash": generate_password_hash("secret123"),
            "role": "participant",
        }
        get_db.return_value, _ = fake_db(fetchone_result=user_row)
        client = make_client()

        bad = client.post("/api/v1/auth/login", json={"email": "pat@campus.edu", "password": "wrong"})
        self.assertEqual(bad.status_code, 401)

        good = client.post("/api/v1/auth/login", json={"email": "pat@campus.edu", "password": "secret123"})
        self.assertEqual(good.status_code, 200)
        self.assertEqual(good.get_json()["role"], "participant")

    @patch("routes.auth_api.get_db")
    def test_me_and_logout_lifecycle(self, get_db):
        user_row = {"user_id": 5, "name": "Pat", "email": "pat@campus.edu", "role": "participant"}
        get_db.return_value, _ = fake_db(fetchone_result=user_row)
        client = make_client()

        # Before login
        res = client.get("/api/v1/auth/me")
        self.assertFalse(res.get_json()["authenticated"])

        # Simulate logged-in session
        with client.session_transaction() as sess:
            sess["user_id"] = 5

        res = client.get("/api/v1/auth/me")
        self.assertTrue(res.get_json()["authenticated"])
        self.assertEqual(res.get_json()["user"]["user_id"], 5)

        # Logout clears session
        client.post("/api/v1/auth/logout")
        res = client.get("/api/v1/auth/me")
        self.assertFalse(res.get_json()["authenticated"])


if __name__ == "__main__":
    unittest.main()