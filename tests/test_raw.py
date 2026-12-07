import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "cloud"))
import raw  # noqa: E402


class RawFormat(unittest.TestCase):
    def test_window_is_8_to_20_seconds(self):
        self.assertEqual(raw.window({"window": [2, 40]}, 60), (2.0, 22.0))
        self.assertEqual(raw.window({"window": [3, 6]}, 60), (3.0, 11.0))
        self.assertEqual(raw.window({"window": [27, 29]}, 30), (22.0, 30.0))  # short window at the end grows backwards

    def test_crop_stays_inside_the_frame(self):
        self.assertEqual(raw.crop_box(1920, 1080, 0.5), (608, 656))
        self.assertEqual(raw.crop_box(1920, 1080, 0.0), (608, 0))
        self.assertEqual(raw.crop_box(1920, 1080, 1.0), (608, 1312))

    def test_subtitle_intervals_merge_gaps_and_drop_flickers(self):
        mask = [True] * 10 + [False] * 2 + [True] * 5 + [False] * 10 + [True] * 3
        self.assertEqual(raw.intervals(mask), [(0.0, 1.7)])

    def test_title_claims_only_what_the_source_has(self):
        self.assertEqual(raw.title_for({"title_en": "Jason Holds Up a Local."}, 1080, 59.94),
                         "GTA 6 Gameplay – Jason Holds Up a Local [60FPS]")
        self.assertEqual(raw.title_for({"title_en": "Swamp Drive"}, 2160, 60), "GTA 6 Gameplay – Swamp Drive [4K • 60FPS]")
        self.assertEqual(raw.title_for({}, 720, 30), "Grand Theft Auto VI (GTA 6) Gameplay")

    def test_speaker_name_in_game_yellow(self):
        self.assertTrue(raw.styled("Jason: Get out of here.").startswith("{\\c&H55D7F5&}Jason:"))
        self.assertEqual(raw.styled("No speaker here"), "No speaker here")

    def test_overlays_and_streamer_voice_are_allowed(self):
        self.assertTrue(raw.blockers({"verdict": "keep"}))  # not yet reviewed for the raw fields
        self.assertEqual(raw.blockers({"verdict": "keep", "clean": False, "voice": "streamer", "title_en": "A", "strength": 7}), [])
        self.assertEqual(raw.blockers({"verdict": "keep", "voice": "game", "title_en": "A", "strength": 9}), [])
        self.assertTrue(raw.blockers({"verdict": "keep", "voice": "game", "title_en": "A", "strength": 6}))  # no real event

    def test_reviewer_fields_are_checked(self):
        with mock.patch.object(raw, "active", return_value=True):
            self.assertIn("voice", raw.check_fields({}))
            self.assertIn("title_en", raw.check_fields({"voice": "streamer"}))
            self.assertIn("focus_x", raw.check_fields({"voice": "game", "title_en": "A", "focus_x": 2}))
            self.assertIsNone(raw.check_fields({"title_en": "Jason Holds Up a Local", "focus_x": 0.4, "voice": "streamer"}))
            self.assertTrue(raw.needs_check({"verdict": "keep"}))
            self.assertFalse(raw.needs_check({"verdict": "keep", "voice": "game", "title_en": "A"}))
            self.assertTrue(raw.needs_check({"verdict": "reject", "reason": "not clean: facecam"}))
            self.assertTrue(raw.needs_check({"verdict": "reject", "reason": "streamer talk over the window"}))
            self.assertFalse(raw.needs_check({"verdict": "reject", "reason": "not GTA 6"}))

    def test_ocr_noise_is_not_dialogue(self):
        for junk in (">", "I", "> |", "ll", "OK"):
            self.assertFalse(raw.is_dialogue(junk), junk)
        self.assertTrue(raw.is_dialogue("Lucia: Get in the car."))
        self.assertTrue(raw.is_dialogue("Hey, what's up?"))


if __name__ == "__main__":
    unittest.main()
