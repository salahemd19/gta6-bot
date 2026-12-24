import datetime as dt
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "cloud"))
import buffer_post as B  # noqa: E402

T = dt.datetime(2026, 12, 23, 12, 20, tzinfo=dt.timezone.utc)


class Resp:
    def __init__(self, body, headers):
        self.body, self.headers = body, headers

    def json(self):
        return self.body


class Limits(unittest.TestCase):
    def test_checks_hourly_then_daily_then_stops(self):
        asked = [h for h in range(1, 24 * 10) if B.ask_again(T, T + dt.timedelta(hours=h, minutes=5))]
        self.assertEqual(asked, [1, 2, 24, 48, 72, 96, 120, 144])

    def test_error_names_the_window_and_the_wait(self):
        r = Resp({"errors": [{"extensions": {"window": "24h"}}]}, {"Retry-After": "7200"})
        self.assertEqual(B.limit_detail(r), " (24h window, opens again in 2.0 h)")
        self.assertEqual(B.limit_detail(Resp({}, {})), " (unknown window)")


if __name__ == "__main__":
    unittest.main()
