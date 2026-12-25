"""Automatic quality control (cloud/autoqc.py): the gate that replaces the owner's look when approval is "auto"."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(REPO / "cloud"), str(REPO / "bot"), str(REPO / "music")]
import autoqc as Q  # noqa: E402
import factory  # noqa: E402
import publisher as P  # noqa: E402

REC = {"content_id": "VCI-1", "creator": "lu_k", "url": "https://kick.com/lu_k/clips/1", "title": "crazy jump"}
PICTURE_OK = {"edge_text": (True, "0"), "bars": (True, "0")}
COPY = {"youtube": {"description": "Un saut.\n\nClip : lu_k (Kick) – https://kick.com/lu_k/clips/1"},
        "tiktok": {"caption": "GTA 6 🎥 lu_k (Kick) #gta6"}}


def tone(path, src, seconds=12):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", src, "-t", str(seconds), "-ac", "1", str(path)], check=True)


class Gate(unittest.TestCase):
    def test_credit_needs_creator_and_link(self):
        self.assertEqual(Q.credit(COPY, REC), {"youtube": [], "tiktok": []})
        bad = Q.credit({"youtube": {"description": "Un saut."}, "tiktok": {"caption": "GTA 6"}}, REC)
        self.assertEqual(bad, {"youtube": ["lu_k", "clip link"], "tiktok": ["lu_k"]})

    def test_rockstar_footage_is_not_real_gameplay(self):
        self.assertIsNone(Q.official(REC, {}))
        self.assertIn("trailer", Q.official({**REC, "title": "GTA 6 Trailer 3 breakdown"}, {}).lower())
        self.assertIn("creator", Q.official({**REC, "creator": "RockstarGames"}, {}))
        self.assertIn("officiel", Q.official({**REC, "title": "Extrait officiel"}, {}))
        self.assertIsNotNone(Q.official(REC, {"not_gta6": True}))

    def test_cut_text_needs_two_frames(self):
        self.assertTrue(Q.edge_verdict([(9.0, "left", "Jason: Ouah")])[0])
        self.assertFalse(Q.edge_verdict([(8.5, "left", "Jason: Ouah"), (9.0, "left", "Jason: Ouah")])[0])
        self.assertTrue(Q.edge_verdict([])[0])
        # a boat's name drifting across the screen is part of the scene, not a caption
        self.assertTrue(Q.edge_verdict([(7.0, "left", "Lady Leonida", 941, 190), (7.5, "left", "Lady Leonida", 780, 260)])[0])
        self.assertFalse(Q.edge_verdict([(8.0, "left", "Jason: Ouah", 1699, 86), (8.5, "left", "Jason: Ouah", 1698, 90)])[0])

    def test_letterbox_over_the_impact_fails(self):
        self.assertTrue(Q.bars_verdict(([(0.0, 0.0), (0.25, 0.11), (0.5, 0.0)], 4))[0])  # a flash of bars
        self.assertFalse(Q.bars_verdict(([(t / 4, 0.11) for t in range(4)], 4))[0])      # one second of letterbox
        with tempfile.TemporaryDirectory() as d:
            clip = Path(d) / "lb.mp4"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=gray:s=1080x1920:d=2",
                            "-vf", "drawbox=x=0:y=0:w=iw:h=110:color=black:t=fill,drawbox=x=0:y=1810:w=iw:h=110:color=black:t=fill",
                            str(clip)], check=True)
            rows, fps = Q.bars(clip)
            self.assertAlmostEqual(max(x for _, x in rows), 220 / 1920, delta=0.01)
            self.assertFalse(Q.bars_verdict((rows, fps))[0])

    def test_a_song_is_caught_and_game_noise_is_not(self):
        with tempfile.TemporaryDirectory() as d:
            song, noise = Path(d) / "song.wav", Path(d) / "noise.wav"
            # a chord on a steady 120 BPM kick: what a radio song looks like to the detector
            tone(song, "aevalsrc='0.3*sin(2*PI*220*t)+0.2*sin(2*PI*277*t)+0.2*sin(2*PI*330*t)"
                       "+0.9*sin(2*PI*55*t)*exp(-20*mod(t,0.5))':s=22050")
            tone(noise, "anoisesrc=c=brown:a=0.5:r=22050")  # engine and wind
            self.assertGreaterEqual(Q.song_share(song, 0, 12)[0], Q.SONG_SHARE)
            self.assertLess(Q.song_share(noise, 0, 12)[0], Q.SONG_SHARE)

    def test_tiktok_risk_blocks_tiktok_only(self):
        meta = {"id": "v1", "duration_s": 10, "duplicates": [], "copy": COPY, "exports": {}}
        risky = {"risk": {k: k == "weapons" for k in __import__("safety").FLAGS}}
        with mock.patch.object(Q, "queued_sources", return_value={}):
            yt, _ = Q.run("x.mp4", meta, REC, risky, "youtube", (0.0, []), edge=PICTURE_OK)
            tt, _ = Q.run("x.mp4", meta, REC, risky, "tiktok", (0.0, []), edge=PICTURE_OK)
        self.assertNotIn("tiktok_safety", yt)
        self.assertEqual(tt["tiktok_safety"]["result"], "fail")
        self.assertTrue(all(c["result"] == "pass" for c in yt.values()), yt)

    def test_reuse_and_radio_flag_fail(self):
        meta = {"id": "v2", "duration_s": 10, "duplicates": [], "copy": COPY, "exports": {}}
        with mock.patch.object(Q, "queued_sources", return_value={"VCI-1": "vci-old"}):
            res, _ = Q.run("x.mp4", meta, REC, {"radio": True}, "youtube", (0.0, []), edge=PICTURE_OK)
        self.assertEqual(res["reuse"]["result"], "fail")
        self.assertEqual(res["radio_song"]["result"], "fail")


class AutoApproval(unittest.TestCase):
    def meta(self, tiktok_qc="pass"):
        fail = {"tiktok_safety": {"result": "fail", "detail": "HIGH_RISK: arme visible"}} if tiktok_qc == "blocked" else {}
        return {"exports": {"youtube": {"qc": "pass", "checks": {}}, "tiktok": {"qc": tiktok_qc, "checks": fail}}}

    def test_statuses(self):
        self.assertEqual(factory.statuses(self.meta(), auto=True),
                         {"youtube": "pending", "tiktok": "pending", "instagram": "pending"})
        self.assertEqual(factory.statuses(self.meta(), auto=False),
                         {p: "awaiting approval" for p in ("youtube", "tiktok", "instagram")})
        st = factory.statuses(self.meta("blocked"), auto=True)
        self.assertEqual(st["youtube"], "pending")
        self.assertTrue(st["tiktok"].startswith("skipped: blocked by automatic QC (HIGH_RISK"))
        self.assertEqual(P.kind(st["tiktok"]), "closed")  # never planned or posted

    def test_switch_is_read_from_the_config(self):
        real = P.cfg()
        with mock.patch.object(P, "cfg", lambda: {**real, "approval": "auto"}):
            self.assertTrue(factory.auto_approval())
        with mock.patch.object(P, "cfg", lambda: {**real, "approval": "manual"}):
            self.assertFalse(factory.auto_approval())


if __name__ == "__main__":
    unittest.main()
