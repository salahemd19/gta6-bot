import datetime as dt
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "cloud"))
import publisher as P  # noqa: E402
import youtube_post as Y  # noqa: E402

NOW = dt.datetime(2026, 12, 26, 12, 0, tzinfo=dt.timezone.utc)
ITEM = {"id": "x", "title": "T", "youtube": "pending", "slot_youtube": "2026-12-26T16:30+00:00", "youtube_description": "D", "video_url": "u"}
ENV = {k: "x" for k in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN")}


class Direct(unittest.TestCase):
    def go(self, items, mine):
        conf = {**P.cfg(), "youtube_direct": True, "youtube_channel_id": "OURS"}
        real = P.load
        load = lambda f, d: items if f == P.MANIFEST else ({} if "overrides" in str(f) else real(f, d))
        with mock.patch.dict("os.environ", ENV), mock.patch.object(P, "cfg", lambda: conf), mock.patch.object(P, "load", load), \
                mock.patch.object(P, "save"), mock.patch.object(P, "mark") as mark, mock.patch.object(Y.B, "verify_by_hand"), \
                mock.patch.object(Y.B, "eligible", lambda i, p, d, n: P.kind(i[p]) == "ready"), mock.patch.object(Y.B, "is_public", return_value=False), \
                mock.patch.object(Y.yt, "access_token", return_value="t"), mock.patch.object(Y, "channel", return_value=mine), \
                mock.patch.object(Y, "send", return_value="VID") as send:
            try:
                return Y.run(NOW), send, mark
            except RuntimeError as e:
                return e, send, mark

    def test_uploads_and_records(self):
        out, send, mark = self.go([dict(ITEM)], [("OURS", "VICECITY INTEL")])
        self.assertIn("VID", out)
        self.assertEqual(mark.call_args.kwargs["url"], "https://www.youtube.com/shorts/VID")

    def test_never_on_another_channel(self):
        out, send, _ = self.go([dict(ITEM)], [("PERSONAL", "someone")])
        self.assertIsInstance(out, RuntimeError)
        send.assert_not_called()

    def test_stops_when_an_upload_stayed_private(self):
        stuck = {"id": "old", "youtube": "scheduled 2026-12-26T10:00+00:00", "youtube_api_id": "v", "youtube_url": "https://y"}
        out, send, _ = self.go([stuck, dict(ITEM)], [("OURS", "V")])
        self.assertIn("not public", str(out))
        send.assert_not_called()

    def test_goes_public_at_the_slot(self):
        b = Y.body(ITEM, P.when(ITEM["slot_youtube"]))
        self.assertEqual((b["status"]["privacyStatus"], b["status"]["publishAt"]), ("private", "2026-12-26T16:30:00Z"))


if __name__ == "__main__":
    unittest.main()
