import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

os.environ["VCI_FORMAT"] = "single"  # these tests check the countdown/single formats, not raw gameplay
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "cloud"))
import factory as F  # noqa: E402
import lang  # noqa: E402
import review as R  # noqa: E402
import safety as S  # noqa: E402

EN = {"VCI_LANG": "en"}
KEEP_EN = {"verdict": "keep", "action_en": "A car flips over on the highway.", "hooks_en": ["A", "B", "C"],
           "category": "RACING & VEHICLES", "strength": 7, "window": [1, 9]}


class English(unittest.TestCase):
    def test_the_shipped_content_language_is_french(self):  # owner, 8 Dec: back to French
        with mock.patch.dict(os.environ):
            os.environ.pop("VCI_LANG", None)
            self.assertEqual(lang.code(), "fr")

    def test_production_needs_hooks_in_the_content_language(self):
        rec = {"content_id": "c", "rights": "licensed", "state": "active", "authenticity": "verified_by_review"}
        french_only = {"verdict": "keep", "action_fr": "x", "hooks_fr": ["a", "b", "c"]}
        with mock.patch.dict(os.environ, EN):
            self.assertTrue(any("content language" in w for w in F.blockers(rec, french_only, set())))
            self.assertFalse(any("content language" in w for w in F.blockers(rec, KEEP_EN, set())))

    def test_templates_show_english_badge_and_call_to_action(self):
        with mock.patch.dict(os.environ, EN):
            self.assertEqual(F.template("chaos")["badge"], "LEONIDA ALERT")
            cfg = json.loads((Path(__file__).resolve().parent.parent / "config" / "templates.json").read_text(encoding="utf-8"))
            self.assertEqual(F.template("police-intel")["cta"], cfg["templates"]["police-intel"]["cta_en"])  # English copy, whatever its wording
            self.assertEqual(lang.s("number", n=3), "Number 3.")
        with mock.patch.dict(os.environ, {"VCI_LANG": "fr"}):
            self.assertEqual(F.template("chaos")["badge"], "ALERTE LEONIDA")

    def test_review_validates_the_english_fields(self):
        rec = {"state": "active", "duration": 30}
        with mock.patch.dict(os.environ, EN):
            self.assertIsNone(R.problems("c", KEEP_EN, rec))
            self.assertIn("hooks_en", R.problems("c", {**KEEP_EN, "hooks_en": ["A"]}, rec))
            self.assertIn("action_en", R.problems("c", {k: v for k, v in KEEP_EN.items() if k != "action_en"}, rec))

    def test_clips_kept_in_french_are_reviewed_again(self):
        old = {"verdict": "keep", "action_fr": "x", "hooks_fr": ["a", "b", "c"]}
        db = {"c": {"content_id": "c", "creator": "u", "status": "analysed", "media_url": "m", "state": "active",
                    "rights": next(iter(R.contentdb.PUBLISHABLE))}}
        with mock.patch.dict(os.environ, EN):
            self.assertEqual([r["content_id"] for r in R.candidates(db, {"c": old}, 5)], ["c"])
            self.assertEqual(R.candidates(db, {"c": KEEP_EN}, 5), [])

    def test_english_wording_is_screened_for_risk(self):
        for text, flag in (("Gunfire in a shootout", "gunfire"), ("a man with a knife", "weapons"),
                           ("a pedestrian is hit by a car", "violence_on_person"), ("the car catches fire", "explosion"),
                           ("police chase", "fight_or_crime"), ("blood on the road", "blood")):
            self.assertIn(flag, S.text_flags(text), text)
        self.assertEqual(S.text_flags("A truck jumps off a ramp on the highway"), set())


if __name__ == "__main__":
    unittest.main()
