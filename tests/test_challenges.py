import unittest
from datetime import datetime, timedelta
from decimal import Decimal

from routes.challenges_api import validate_challenge, parse_dt, challenge_status
from routes.scores_api import parse_score


def valid_payload(**overrides):
    data = {
        "title": "Spring Trivia",
        "description": "Campus-wide trivia",
        "start_datetime": "2026-12-10T09:00:00",
        "end_datetime": "2026-12-11T09:00:00",
        "min_score": 0,
        "max_score": 500,
    }
    data.update(overrides)
    return data


class ChallengeValidationTests(unittest.TestCase):

    def test_valid_challenge_passes(self):
        cleaned, err = validate_challenge(valid_payload())
        self.assertIsNone(err)
        self.assertEqual(cleaned["title"], "Spring Trivia")
        self.assertEqual(cleaned["max_score"], 500.0)

    def test_score_range_defaults(self):
        payload = valid_payload()
        del payload["min_score"], payload["max_score"]
        cleaned, err = validate_challenge(payload)
        self.assertIsNone(err)
        self.assertEqual((cleaned["min_score"], cleaned["max_score"]), (0.0, 1000.0))

    def test_missing_title_rejected(self):
        _, err = validate_challenge(valid_payload(title=""))
        self.assertIsNotNone(err)

    def test_title_too_long_rejected(self):
        _, err = validate_challenge(valid_payload(title="x" * 151))
        self.assertIsNotNone(err)

    def test_bad_date_rejected(self):
        _, err = validate_challenge(valid_payload(start_datetime="not a date"))
        self.assertIsNotNone(err)

    def test_non_numeric_score_range_rejected(self):
        _, err = validate_challenge(valid_payload(min_score="abc"))
        self.assertIsNotNone(err)

    def test_partial_update_only_checks_supplied_fields(self):
        cleaned, err = validate_challenge({"description": "New text"}, partial=True)
        self.assertIsNone(err)
        self.assertEqual(cleaned, {"description": "New text"})


class DateAndStatusTests(unittest.TestCase):

    def test_parse_dt_valid(self):
        self.assertEqual(parse_dt("2026-12-10T09:00:00"), datetime(2026, 12, 10, 9, 0))

    def test_parse_dt_accepts_trailing_z(self):
        self.assertIsNotNone(parse_dt("2026-12-10T09:00:00Z"))

    def test_parse_dt_invalid_returns_none(self):
        self.assertIsNone(parse_dt("tomorrow"))
        self.assertIsNone(parse_dt(None))

    def test_status_upcoming_active_ended(self):
        now = datetime.now()
        hour = timedelta(hours=1)
        self.assertEqual(challenge_status(now + hour, now + 2 * hour), "upcoming")
        self.assertEqual(challenge_status(now - hour, now + hour), "active")
        self.assertEqual(challenge_status(now - 2 * hour, now - hour), "ended")


class ScoreValidationTests(unittest.TestCase):

    def test_valid_score(self):
        score, err = parse_score(850, 0, 1000)
        self.assertIsNone(err)
        self.assertEqual(score, Decimal("850.00"))

    def test_numeric_string_accepted(self):
        score, err = parse_score("12.5", 0, 1000)
        self.assertIsNone(err)
        self.assertEqual(score, Decimal("12.50"))

    def test_rounds_to_two_decimals(self):
        score, _ = parse_score("850.555", 0, 1000)
        self.assertEqual(score, Decimal("850.56"))

    def test_boundaries_are_inclusive(self):
        self.assertIsNone(parse_score(0, 0, 1000)[1])
        self.assertIsNone(parse_score(1000, 0, 1000)[1])

    def test_below_min_rejected(self):
        self.assertIsNotNone(parse_score(-1, 0, 1000)[1])

    def test_above_max_rejected(self):
        self.assertIsNotNone(parse_score(1000.01, 0, 1000)[1])

    def test_non_numeric_rejected(self):
        self.assertIsNotNone(parse_score("abc", 0, 1000)[1])

    def test_nan_and_infinity_rejected(self):
        self.assertIsNotNone(parse_score(float("nan"), 0, 1000)[1])
        self.assertIsNotNone(parse_score(float("inf"), 0, 1000)[1])

    def test_bool_and_none_rejected(self):
        self.assertIsNotNone(parse_score(True, 0, 1000)[1])
        self.assertIsNotNone(parse_score(None, 0, 1000)[1])


if __name__ == "__main__":
    unittest.main()
