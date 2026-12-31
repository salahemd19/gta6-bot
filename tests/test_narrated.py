import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "cloud"))
import buffer_post as B  # noqa: E402
import narrated as N  # noqa: E402
import publisher as P  # noqa: E402

FLAGS = {k: False for k in N.safety.FLAGS}
BY = {"VCI-a": {"content_id": "VCI-a", "duration": 40, "rights": "credited_third_party", "used_in": [], "creator": "x"}}


def script():
    line = lambda t, **k: {"text": t, "basis": "frames", "shots": [{"clip": "VCI-a", "start": 2, "focus_x": .5}], **k}
    v = {"series": "SECRET", "title_fr": "GTA 6 : la cabane sous le pont", "topic": "cabane", "claim": "VISIBLE ON SCREEN",
            "category": "MAP & SECRET DISCOVERIES", "facts": [], "risk": {"VCI-a": dict(FLAGS)},
            "lines": [line("Il y a une cabane cachée sous ce pont dans GTA 6, et presque personne ne la voit.") for _ in range(5)]}
    v["lines"][0]["stamp"] = {"text": "OÙ EST-ELLE ?", "color": "white"}
    return v


class Script(unittest.TestCase):
    def bad(self, change, word):
        v = script()
        change(v)
        self.assertIn(word, " ".join(N.problems(v, BY, set())))

    def test_line_one_needs_a_stamp(self):
        self.bad(lambda v: v["lines"][0].pop("stamp", None), "line 1: stamp")

    def test_a_good_script_passes(self):
        self.assertEqual(N.problems(script(), BY, set()), [])

    def test_a_researched_fact_needs_two_sites(self):
        def one(v):
            v["claim"], v["lines"][1]["basis"] = "COMMUNITY DISCOVERY", 0
            v["facts"] = [{"fact": "f", "urls": ["https://a.com/1", "https://www.a.com/2"]}]
        self.bad(one, "2 different sites")
        v = script()
        one(v)
        v["facts"][0]["urls"][1] = "https://b.com/2"
        self.assertEqual(N.problems(v, BY, set()), [])
        v["claim"] = "VISIBLE ON SCREEN"
        self.assertIn("COMMUNITY DISCOVERY", " ".join(N.problems(v, BY, set())))

    def test_refusals(self):
        self.bad(lambda v: v["lines"][0].pop("basis"), "basis")
        self.bad(lambda v: v["lines"][0].update(text="Il gagne 500 dollars dans cette maison."), "digit")
        self.bad(lambda v: v["lines"][0]["shots"][0].update(clip="VCI-z"), "unknown clip")
        self.bad(lambda v: v["lines"][0]["shots"][0].update(start=39.9), "start must be inside")
        self.bad(lambda v: v["risk"].clear(), "risk needs every flag")
        self.bad(lambda v: v["risk"]["VCI-a"].update(sexual=True), "sexual")
        self.bad(lambda v: v.update(title_fr="GTA 6 : un truc de dingue"), "title_fr")
        self.bad(lambda v: v["lines"][2].update(stamp={"text": "X", "color": "pink"}), "stamp")
        self.assertIn("already used", " ".join(N.problems(script(), BY, {"VCI-a"})))
        for junk in (None, [], {"lines": [1, 2, 3, 4, 5]}, {"lines": "x", "facts": 3}):
            self.assertTrue(N.problems(junk, BY, set()))

    def test_subtitle_text_cannot_carry_commands(self):
        self.assertNotRegex(N.ass_safe("{\\pos(0,0)}a\nb"), r"[{}\\\n]")

    def test_shots_stay_inside_the_clip_and_repeats_are_counted(self):
        busy = []
        self.assertAlmostEqual(N.place([{"clip": "a", "start": 9, "focus_x": .5}], 4, {"a": 10}, busy)[0][1], 5.9)
        N.place([{"clip": "a", "start": 9, "focus_x": .5}], 4, {"a": 10}, busy)
        self.assertAlmostEqual(N.repeated(busy), .5)


class Instagram(unittest.TestCase):
    ITEM = {"id": "1", "instagram": "pending", "slot_instagram": "2026-12-29T12:00+00:00", "video_url": "https://v/yt.mp4",
            "video_url_tiktok": "https://v/tt.mp4", "tiktok_caption": "c", "music": {"youtube": {"mode": "mixed into file"}}}

    def test_a_reel_is_the_youtube_file_with_its_music(self):
        self.assertEqual(P.package(self.ITEM, "instagram")["video_url"], "https://v/yt.mp4")
        self.assertTrue(B.baked(self.ITEM, "instagram"))
        data = B.post_input(self.ITEM, "instagram", "I")
        self.assertEqual(data["metadata"], {"instagram": {"type": "reel", "shouldShareToFeed": True}})
        self.assertEqual((data["schedulingType"], data["text"]), ("automatic", "c"))

    def test_no_slot_before_the_channel_is_connected(self):
        self.assertTrue(P.reachable("tiktok"))
        real, P.load = P.load, lambda f, d: {"found": {"youtube": "Y"}}
        try:
            self.assertFalse(P.reachable("instagram"))
        finally:
            P.load = real

    def test_older_videos_are_never_sent_to_instagram(self):
        old = copy.deepcopy(self.ITEM)
        old.pop("instagram")
        self.assertEqual(P.kind(old.get("instagram")), "closed")


if __name__ == "__main__":
    unittest.main()
