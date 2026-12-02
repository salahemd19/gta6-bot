import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("TELEGRAM_CHAT_ID", "1")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "cloud"))
import buffer_post as B  # noqa: E402
import publisher as P  # noqa: E402
import telegram_bot as T  # noqa: E402


def row(**kw):
    return {"id": "v1", "issue": 7, "title": "T", "rights": "licensed", "youtube": "scheduled 2026-12-03T11:45+00:00",
            "tiktok": "scheduled 2026-12-03T11:45+00:00", "video_url": "https://x/v.mp4", "sources": [{"content_id": "c"}],
            "music": {p: {"mode": "mixed into file"} for p in ("youtube", "tiktok")}, **kw}


class Kit(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.old = (P.MANIFEST, P.CALENDAR, P.HISTORY, P.ERRORS)
        d = Path(self.dir.name)
        P.MANIFEST, P.CALENDAR, P.HISTORY, P.ERRORS = (d / n for n in ("m.json", "c.json", "h.jsonl", "e.jsonl"))
        P.save(P.MANIFEST, [row(youtube_phone="2026-12-03T11:45:00Z")])

    def tearDown(self):
        P.MANIFEST, P.CALENDAR, P.HISTORY, P.ERRORS = self.old
        self.dir.cleanup()

    def test_only_the_owner_can_record_a_post_without_a_public_link(self):
        with self.assertRaises(SystemExit):
            P.mark("v1", "youtube", "posted")
        P.mark("v1", "youtube", "posted", by_owner=True)
        item = P.load(P.MANIFEST, [])[0]
        self.assertTrue(item["youtube"].startswith("posted"))
        self.assertIn("youtube_owner_confirmed", item)

    def test_the_published_button_confirms_the_right_platform(self):
        self.assertIn("recorded as published on Youtube", T.confirm_published(7, "y"))
        item = P.load(P.MANIFEST, [])[0]
        self.assertTrue(item["youtube"].startswith("posted"))
        self.assertTrue(item["tiktok"].startswith("scheduled"))
        self.assertIn("already", T.confirm_published(7, "y"))
        self.assertEqual(T.confirm_published(7, "x"), "Unknown video.")

    def test_a_kit_is_sent_once_per_reminded_post(self):
        calls = []

        def fake_call(method, **kw):
            calls.append((method, kw.get("reply_markup")))
            return {"message_id": 42}

        with mock.patch.object(T, "call", fake_call), mock.patch.object(T, "fetch", lambda url, folder: _video(folder)):
            self.assertEqual(T.send_kits(), ["7 youtube"])
            self.assertEqual(T.send_kits(), [])
        self.assertIn("pub:7:y", calls[0][1])
        self.assertEqual(P.load(P.MANIFEST, [])[0]["youtube_kit"], 42)


def _video(folder):
    p = Path(folder) / "video.mp4"
    p.write_bytes(b"x")
    return p


if __name__ == "__main__":
    unittest.main()
