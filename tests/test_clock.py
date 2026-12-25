import datetime as dt
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "cloud"))
import clock  # noqa: E402

T = lambda h, m=0: dt.datetime(2026, 12, 26, h, m, tzinfo=dt.timezone.utc)
run = lambda t, status="completed": {"status": status, "createdAt": t.isoformat().replace("+00:00", "Z")}


class Clock(unittest.TestCase):
    def test_hourly_only_when_late(self):
        self.assertEqual(clock.due(T(12), [run(T(11, 30))], [], T(5, 30)), [])
        self.assertEqual(clock.due(T(12), [run(T(9))], [], T(5, 30)), [("ops.yml", {})])
        self.assertEqual(clock.due(T(12), [run(T(9), "in_progress")], [], T(5, 30)), [])

    def test_daily_once(self):
        self.assertEqual(clock.due(T(7), [run(T(6, 50))], [run(T(3))], T(5, 30) - dt.timedelta(days=1))[0], ("ops.yml", {"job": "daily"}))
        self.assertEqual(clock.due(T(7), [run(T(6, 50))], [run(T(3))], T(6)), [])

    def test_narrated_chain(self):
        ops = [run(T(20, 50))]
        self.assertEqual(clock.due(T(21), ops, [run(T(3))], T(6))[0][1]["job"], "queue")
        self.assertEqual(clock.due(T(21), ops, [run(T(20, 45))], T(6)), [])
        self.assertEqual(clock.due(T(3), [run(T(2, 50))], [], None)[0][1], {"job": "make", "dry": "false"})


if __name__ == "__main__":
    unittest.main()
