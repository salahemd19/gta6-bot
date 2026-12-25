import datetime as dt
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "cloud"))
import publisher as P  # noqa: E402
import social_stats as S  # noqa: E402

NOW = dt.datetime(2026, 12, 25, 12, 0, tzinfo=dt.timezone.utc)


def row(key, hours_ago, views, platform="tiktok", read=NOW, **kw):
    return {"platform": platform, "key": key, "title": f"Titre {key}", "at": read.isoformat(), "views": views, "source": "t",
            "published_at": (NOW - dt.timedelta(hours=hours_ago)).isoformat(), **kw}


class LowViews(unittest.TestCase):
    def test_only_public_videos_old_enough(self):
        out = S.low_view_alerts([row("a", 16, 0), row("b", 2, 0), row("c", 16, 700), row("d", 90, 0)], NOW)
        self.assertEqual(len(out), 1)
        self.assertTrue(out[0].startswith("1 tiktok") and "Titre a" in out[0])

    def test_latest_reading_wins(self):
        early = row("a", 16, 0, read=NOW - dt.timedelta(hours=5))
        self.assertEqual(S.low_view_alerts([early, row("a", 16, 300)], NOW), [])

    def test_a_reading_without_a_date_does_not_hide_the_video(self):
        blind = {k: v for k, v in row("a", 16, 0, "youtube").items() if k != "published_at"}
        self.assertEqual(len(S.low_view_alerts([row("a", 16, 0, "youtube"), blind], NOW)), 1)

    def test_instagram_waits_for_buffer(self):
        self.assertEqual(S.low_view_alerts([row("a", 16, 0, "instagram")], NOW), [])


class Confirm(unittest.TestCase):
    def go(self, items, rows):
        with mock.patch.object(P, "load", return_value=items), mock.patch.object(P, "mark") as mark:
            return S.confirm(rows, NOW, rows[0]["platform"]), mark

    def test_by_link_or_title(self):
        items = [{"id": "x", "title": "T", "tiktok": "scheduled 2026-12-25T09:00+00:00", "tiktok_url": "https://t/video/a"},
                 {"id": "y", "title": "Titre b", "tiktok": "scheduled 2026-12-25T09:00+00:00"}]
        done, mark = self.go(items, [row("a", 3, 5), row("b", 3, 5)])
        self.assertEqual(done, ["x", "y"])
        self.assertTrue(mark.call_args.kwargs["url"].endswith("/video/b"))

    def test_reel(self):
        items = [{"id": "x", "title": "Titre r", "instagram": "scheduled 2026-12-25T09:00+00:00"}]
        done, mark = self.go(items, [row("r", 3, 5, "instagram", url="https://i/reel/r/")])
        self.assertEqual((done, mark.call_args.kwargs["url"]), (["x"], "https://i/reel/r/"))

    def test_not_listed_or_not_due(self):
        items = [{"id": "x", "title": "T", "tiktok": "scheduled 2026-12-25T09:00+00:00", "tiktok_url": "https://t/video/zz"},
                 {"id": "y", "title": "Titre b", "tiktok": "scheduled 2026-12-25T15:00+00:00"}]
        self.assertEqual(self.go(items, [row("b", 3, 5)])[0], [])


class Collect(unittest.TestCase):
    def test_no_source_is_an_error(self):
        with mock.patch.object(S, "tiktok_rows", side_effect=RuntimeError("blocked")), mock.patch.dict("os.environ", {"BUFFER_API_KEY": ""}), \
                mock.patch.object(P, "load", return_value={}):
            with self.assertRaises(RuntimeError):
                S.collect(NOW)


if __name__ == "__main__":
    unittest.main()
