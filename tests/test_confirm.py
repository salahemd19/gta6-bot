import datetime as dt
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "cloud"))
import analytics as A  # noqa: E402
import buffer_post as B  # noqa: E402
import publisher as P  # noqa: E402
from test_cloud import NOW, Sandbox, item  # noqa: E402


class Confirmation(Sandbox):
    def test_posted_is_refused_without_a_public_link(self):
        P.save(P.MANIFEST, [item(1)])
        with self.assertRaises(SystemExit):
            P.mark("v1", "tiktok", "posted")
        self.assertEqual(self.get()["tiktok"], "pending")

    def test_buffer_sent_is_not_enough(self):
        self.keep(B, "gql", "is_public")
        B.gql = lambda q, v=None: {"post": {"id": "p", "status": "sent", "externalLink": None}}
        P.save(P.MANIFEST, [item(1, tiktok="scheduled 2026-11-28T06:00+00:00", tiktok_buffer_id="p", youtube="rejected")])
        B.verify(NOW)
        self.assertTrue(self.get()["tiktok"].startswith("scheduled"))
        B.is_public = lambda p, link: True
        B.gql = lambda q, v=None: {"post": {"id": "p", "status": "sent", "externalLink": "https://www.tiktok.com/@a/video/1"}}
        B.verify(NOW)
        self.assertTrue(self.get()["tiktok"].startswith("posted"))

    def test_youtube_refusal_and_late_videos_are_reported(self):
        self.keep(A, "youtube_get")
        A.youtube_get = lambda path, **kw: {"items": [{"id": "abcdefghijk", "status": {"privacyStatus": "public",
                                            "uploadStatus": "rejected", "rejectionReason": "claim"}}]}
        P.save(P.MANIFEST, [item(1, youtube="scheduled 2026-11-28T05:00+00:00", youtube_url="https://youtu.be/abcdefghijk"),
                            item(2, tiktok="scheduled 2026-11-28T01:00+00:00")])
        A.verify_youtube(NOW)
        self.assertIn("claim", self.get(1)["youtube"])
        self.assertIn(("v2", "tiktok"), P.unconfirmed(now=NOW))


if __name__ == "__main__":
    unittest.main()
