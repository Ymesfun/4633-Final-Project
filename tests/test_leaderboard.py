
import unittest

from app import create_app


class LeaderboardTests(unittest.TestCase):

    def setUp(self):
        self.app = create_app()
        self.app.config["TESTING"] = True
        self.client = self.app.test_client()

    def test_leaderboard_page_loads(self):
        response = self.client.get("/leaderboard")

        self.assertEqual(response.status_code, 200)
        self.assertIn(
            b"Campus Challenge Leaderboard",
            response.data
        )

    def test_leaderboard_javascript_is_available(self):
        response = self.client.get(
            "/static/js/leaderboard.js"
        )
        self.assertEqual(response.status_code, 200)

    def test_ranking_javascript_is_available(self):
        response = self.client.get(
            "/static/js/ranking.js"
        )
        self.assertEqual(response.status_code, 200)

    def test_leaderboard_css_is_available(self):
        response = self.client.get(
            "/static/css/leaderboard.css"
        )
        self.assertEqual(response.status_code, 200)


if __name__ == "__main__":
    unittest.main()
