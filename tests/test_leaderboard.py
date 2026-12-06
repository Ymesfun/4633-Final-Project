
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

    def test_leaderboard_api_returns_success(self):
        response = self.client.get(
            "/api/v1/scores/leaderboard/1"
        )

        self.assertEqual(response.status_code, 200)

    def test_leaderboard_contains_participants(self):
        response = self.client.get(
            "/api/v1/scores/leaderboard/1"
        )

        data = response.get_json()

        self.assertIn("leaderboard", data)
        self.assertEqual(len(data["leaderboard"]), 4)

    def test_leaderboard_scores_are_numeric(self):
        response = self.client.get(
            "/api/v1/scores/leaderboard/1"
        )

        data = response.get_json()

        for participant in data["leaderboard"]:
            self.assertIsInstance(
                participant["score"],
                (int, float)
            )

    def test_invalid_challenge_id(self):
        response = self.client.get(
            "/api/v1/scores/leaderboard/invalid"
        )

        self.assertEqual(response.status_code, 404)


if __name__ == "__main__":
    unittest.main()
