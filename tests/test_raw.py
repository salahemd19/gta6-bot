import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "cloud"))
import raw  # noqa: E402


EN = mock.patch.dict(os.environ, {"VCI_LANG": "en"})
FR = mock.patch.dict(os.environ, {"VCI_LANG": "fr"})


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

    @EN
    def test_title_claims_only_what_the_source_has(self):
        self.assertEqual(raw.title_for({"title_en": "Jason Holds Up a Local."}, 1080, 59.94),
                         "GTA 6 Gameplay – Jason Holds Up a Local [60FPS]")
        self.assertEqual(raw.title_for({"title_en": "Swamp Drive"}, 2160, 60), "GTA 6 Gameplay – Swamp Drive [4K • 60FPS]")
        self.assertEqual(raw.title_for({}, 720, 30), "Grand Theft Auto VI (GTA 6) Gameplay")

    def test_speaker_name_in_game_yellow(self):
        self.assertTrue(raw.styled("Jason: Get out of here.").startswith("{\\c&H55D7F5&}Jason:"))
        self.assertEqual(raw.styled("No speaker here"), "No speaker here")

    @EN
    def test_overlays_and_streamer_voice_are_allowed(self):
        self.assertTrue(raw.blockers({"verdict": "keep"}))  # not yet reviewed for the raw fields
        self.assertEqual(raw.blockers({"verdict": "keep", "clean": False, "voice": "streamer", "title_en": "A", "strength": 8}), [])
        self.assertEqual(raw.blockers({"verdict": "keep", "voice": "game", "title_en": "A", "strength": 9}), [])
        self.assertTrue(raw.blockers({"verdict": "keep", "voice": "game", "title_en": "A", "strength": 7}))  # only the strongest (8+)

    @EN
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

    @FR
    def test_french_title_and_fields(self):
        self.assertEqual(raw.title_for({"title_fr": "Lucia tombe d'un pont", "title_en": "X"}, 1080, 60),
                         "GTA 6 Gameplay FR – Lucia tombe d'un pont [60FPS]")
        self.assertEqual(raw.title_for({"title_en": "Only English"}, 1080, 30), "GTA 6 Gameplay FR")
        self.assertTrue(raw.blockers({"verdict": "keep", "voice": "game", "title_en": "A", "strength": 8}))  # no French title
        self.assertEqual(raw.blockers({"verdict": "keep", "voice": "game", "title_fr": "A", "strength": 8}), [])
        with mock.patch.object(raw, "active", return_value=True):
            self.assertIn("title_fr", raw.check_fields({"voice": "game", "title_en": "A"}))
            self.assertIn("impact_s", raw.check_fields({"voice": "game", "title_fr": "A", "impact_s": "late"}))
            self.assertIn("captions", raw.check_fields({"voice": "game", "title_fr": "A", "captions": "yes"}))
            self.assertIsNone(raw.check_fields({"voice": "streamer", "title_fr": "A", "impact_s": 12.5, "captions": True}))
            self.assertTrue(raw.needs_check({"verdict": "keep", "voice": "game", "title_en": "A"}))  # English-only keep

    def test_impact_only_inside_the_cut(self):
        self.assertEqual(raw.impact_at({"impact_s": 36}, 29, 41.5), 7.0)
        self.assertIsNone(raw.impact_at({"impact_s": 50}, 29, 41.5))
        self.assertIsNone(raw.impact_at({}, 29, 41.5))

    def test_hook_and_speech_subtitles(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "s.ass"
            n = raw.ass(f, [(2.0, 4.0, "Jason: Go.")], hook="QUI GAGNE ?", speech=[(1.0, 2.5, "non"), (5.0, 6.0, "oh là là")])
            text = f.read_text(encoding="utf-8")
        self.assertEqual(n, 3)  # the speech cue under the game line is dropped
        self.assertIn("Hook,,0,0,0,,{\\fad(80,250)\\fscx130\\fscy130\\t(0,160,\\fscx100\\fscy100)}QUI GAGNE ?", text)
        self.assertIn("oh là là", text)
        self.assertNotIn(",non", text)

    def test_ocr_noise_is_not_dialogue(self):
        for junk in (">", "I", "> |", "ll", "OK"):
            self.assertFalse(raw.is_dialogue(junk), junk)
        self.assertTrue(raw.is_dialogue("Lucia: Get in the car."))
        self.assertTrue(raw.is_dialogue("Hey, what's up?"))


if __name__ == "__main__":
    unittest.main()


class CreativeEdits(unittest.TestCase):
    def test_short_hook(self):
        self.assertEqual(raw.short_hook(["CE PONT FAIT QUOI ?", "x" * 40]), "CE PONT FAIT QUOI ?")
        self.assertEqual(raw.short_hook(["UNE PHRASE BEAUCOUP TROP LONGUE POUR L'ECRAN", "TROP COURT ?"]), "TROP COURT ?")
        self.assertIsNone(raw.short_hook([]))

    def test_speed_ramp_needs_room_and_shifts_later_moments(self):
        self.assertIsNone(raw.ramp(None, 12))
        self.assertIsNone(raw.ramp(0.3, 12))   # too close to the start
        self.assertIsNone(raw.ramp(11.5, 12))  # too close to the end
        r = raw.ramp(5.0, 12)
        self.assertEqual(r, (4.85, 5.45, 0.5))
        self.assertEqual(raw.out_time(2.0, r), 2.0)
        self.assertAlmostEqual(raw.out_time(5.45, r), 4.85 + 1.2)
        self.assertAlmostEqual(raw.out_time(12, r), 12.6)  # the cut gets 0.6 s longer
        self.assertEqual(raw.out_time(7, None), 7)
