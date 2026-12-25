"""Long-Form Studio: isolation from the Short-Form Studio, gates, scoring, script rules, analytics separation, skills."""
import csv
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from longform import analytics as A  # noqa: E402
from longform import common as C  # noqa: E402
from longform import publish as P  # noqa: E402
from longform import render as R  # noqa: E402
from longform import research as RS  # noqa: E402
from longform import scoring  # noqa: E402
from longform import script as S  # noqa: E402
from longform import skills  # noqa: E402

HAVE_SKILLS = (skills.SKILLS_DIR / "yt-script" / "hookscore.py").exists()
HAVE_FFMPEG = shutil.which("ffmpeg") is not None


class Sandbox(unittest.TestCase):
    """Every test writes into a temporary db/longform and manifest, never the real ones."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.patches = [mock.patch.object(C, "DB", self.tmp / "db"), mock.patch.object(C, "PROJECTS", self.tmp / "db" / "projects"),
                        mock.patch.object(C, "MANIFEST", self.tmp / "manifest.json"),
                        mock.patch.object(A, "METRICS", self.tmp / "db" / "metrics.jsonl"),
                        mock.patch.object(skills, "LOG", self.tmp / "db" / "skill_runs.jsonl"),
                        mock.patch.object(scoring, "IDEAS", self.tmp / "db" / "ideas.json")]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)


def mini_script(**over):
    s = {"id": "t1", "working_title": "t", "pillar": "B", "format": "experiment", "target_duration": "short", "spoilers": "none",
         "thesis": "x", "protocol": "p", "chosen_hook": "A", "hooks": [{"id": "A", "text": "h", "score": 1, "band": "WEAK", "formula": "f"}],
         "claims": [{"id": "C1", "text": "c", "label": "UNVERIFIED", "sources": ["s"], "protocol": "p", "result": None}],
         "beats": [{"id": i, "chapter": f"ch{i // 2}", "kind": "body", "est_s": 60, "music": "tension-low", "on_screen": "x",
                    "text": "T", "claims": ["C1"], "narration": "We test it here."} for i in range(1, 8)]}
    s.update(over)
    return s


class Isolation(Sandbox):
    def test_refuses_to_write_short_form_files(self):
        for f in ("queue/manifest.json", "config/publishing.json", "db/metrics.jsonl", "cloud/states.py"):
            with self.assertRaises(PermissionError):
                C.save(ROOT / f, {})
            with self.assertRaises(PermissionError):
                C.append(ROOT / f, {})

    def test_long_form_queue_is_its_own_file(self):
        C.upsert({"id": "x", "title": "t"})
        self.assertTrue(C.MANIFEST.exists())
        self.assertNotEqual(C.MANIFEST.resolve(), (ROOT / "queue" / "manifest.json").resolve())

    def test_status_machine_refuses_skipping_the_approval(self):
        C.upsert({"id": "x", "title": "t"})
        for st in ("RESEARCHED", "SCORED", "SCRIPTED", "PACKAGED", "EDITING", "RENDERED", "QC_PASSED"):
            C.move("x", st)
        with self.assertRaises(ValueError):
            C.move("x", "PUBLISHED")
        with self.assertRaises(ValueError):
            C.move("x", "SCHEDULED")


class Scoring(Sandbox):
    def idea(self, **over):
        r = {c: {"value": 8, "why": ""} for c in scoring.CRITERIA}
        i = {"id": "i", "title_working": "w", "pillar": "B", "format": "experiment", "topic_words": [], "ratings": r}
        i.update(over)
        return i

    def test_hard_reject_wins_over_a_high_score(self):
        out = scoring.score(self.idea(flags=["pre_launch_speculation"]))
        self.assertGreater(out["score"], 75)
        self.assertEqual(out["verdict"], "REJECT")

    def test_research_saturation_overrides_the_hand_rating(self):
        land = {"saturation": [{"topic": "police / wanted system", "level": "SATURATED", "evidence": "e"}]}
        with mock.patch.object(RS, "latest", return_value=land):
            out = scoring.score(self.idea(saturation_topic="police / wanted system"))
        self.assertEqual(out["ratings"]["saturation_inverse"]["value"], 1.5)
        self.assertEqual(out["saturation"], "SATURATED")

    def test_one_shared_word_is_not_a_saturation_match(self):
        land = {"saturation": [{"topic": "NPC lives / following NPCs", "level": "SATURATED", "evidence": "e"}]}
        with mock.patch.object(RS, "latest", return_value=land):
            self.assertIsNone(RS.saturation(["weather", "npc"]))


class ScriptRules(unittest.TestCase):
    def test_tested_label_needs_a_filmed_result(self):
        s = mini_script()
        s["claims"][0]["label"] = "TESTED"
        self.assertTrue(any("without a filmed result" in p for p in S.validate(s)["problems"]))

    def test_open_result_blocks_approval_but_is_not_an_error(self):
        s = mini_script()
        s["beats"][0]["narration"] = "Ten swims. [RESULT C1: fill]"
        r = S.validate(s)
        self.assertTrue(r["ok"])
        self.assertFalse(r["ready_for_approval"])

    def test_banned_words_and_unlabelled_claims_are_reported(self):
        s = mini_script()
        s["beats"][0]["narration"] = "This is insane."
        s["claims"][0]["label"] = "PROBABLY"
        probs = " ".join(S.validate(s)["problems"])
        self.assertIn("insane", probs)
        self.assertIn("PROBABLY", probs)

    def test_padding_is_refused(self):
        s = mini_script()
        for b in s["beats"]:
            b["est_s"] = 300
        self.assertTrue(any("never pad" in p for p in S.validate(s)["problems"]))

    def test_unfilled_results_are_spoken_as_pending_only_in_animatics(self):
        s = mini_script()
        s["beats"][0]["narration"] = "Ten swims. [RESULT C1: x]"
        self.assertNotIn("RESULT", S.narration_text(s)[0]["text"])
        self.assertIn("not been filmed", S.narration_text(s, fill_results=True)[0]["text"])


class Publishing(Sandbox):
    def test_chapter_rules(self):
        self.assertEqual(P.chapters_ok([{"start_s": 0, "title": "a"}, {"start_s": 30, "title": "b"}, {"start_s": 60, "title": "c"}]), [])
        self.assertTrue(P.chapters_ok([{"start_s": 5, "title": "a"}]))
        self.assertTrue(P.chapters_ok([{"start_s": 0, "title": "a"}, {"start_s": 5, "title": "b"}, {"start_s": 60, "title": "c"}]))

    def test_query_test(self):
        q = P.query_test("We Tested 7 Claims About GTA 6's Animals", "alligators and the black panther", ["gta 6 animals", "gta 6 bigfoot"])
        self.assertTrue(q[0]["covered"])
        self.assertEqual(q[1]["missing"], ["bigfoot"])

    def test_upload_refuses_without_approval_and_owner_flag(self):
        C.upsert({"id": "x", "title": "t", "status": "QC_PASSED"})
        with mock.patch("requests.post") as post:
            out = P.upload("x", "none.mp4")
        self.assertFalse(out["uploaded"])
        self.assertEqual(len(out["blockers"]), 4)
        post.assert_not_called()


class AnalyticsSeparation(Sandbox):
    def test_studio_export_keeps_long_form_and_skips_shorts(self):
        f = self.tmp / "export.csv"
        with open(f, "w", encoding="utf-8-sig", newline="") as h:
            w = csv.writer(h)
            w.writerow(["Contenu", "Titre de la vidéo", "Durée", "Vues", "Pourcentage moyen de vidéo regardé (%)", "Taux de clics sur la miniature (%)"])
            w.writerow(["Total", "", "", "100", "", ""])
            w.writerow(["short1", "a short", "31", "900", "55,0", "2,1"])
            w.writerow(["long1", "a long video", "612", "4000", "41.5", "5.2"])
        out = A.import_studio(f)
        self.assertEqual((out["long_form_kept"], out["shorts_skipped"]), (1, 1))
        rows = C.lines(A.METRICS)
        self.assertEqual(rows[0]["key"], "long1")
        self.assertEqual(rows[0]["avg_pct"], 41.5)

    def test_small_groups_are_not_compared(self):
        C.upsert({"id": "p", "title": "t", "pillar": "B", "format": "experiment", "youtube_id": "v1"})
        C.append(A.METRICS, {"at": "x", "source": "studio_csv", "key": "v1", "project": "p", "views": 10, "duration_s": 600})
        g = A.compare()["groups"]["pillar"]["B"]
        self.assertIn("not enough", g["verdict"])


@unittest.skipUnless(HAVE_SKILLS, "yt-* skills not installed on this machine")
class Skills(Sandbox):
    def test_hookscore_and_title_lint_run_and_are_logged(self):
        h = skills.hookscore(["Before you spend another night hunting in GTA 6, watch this.", "A hook."], project="t")
        self.assertEqual(len(h), 2)
        self.assertGreaterEqual(h[0]["verdict"], h[1]["verdict"])
        t = skills.titles(["We Tested 7 Claims About GTA 6's Animals"], "GATOR TEST", project="t")
        self.assertEqual(t[0]["score"], 100)
        self.assertEqual({r["status"] for r in skills.runs("t")}, {"executed"})

    def test_retention_skill_reads_a_studio_style_curve(self):
        f = self.tmp / "retention.csv"   # synthetic curve: an integration check, not an analysis
        with open(f, "w", newline="") as h:
            w = csv.writer(h)
            w.writerow(["Video position (%)", "Absolute audience retention (%)"])
            for i in range(0, 101, 5):
                w.writerow([i, 100 - i * 0.5 - (25 if i >= 5 else 0) - (10 if i >= 50 else 0)])
        out = skills.retention(str(f), duration=600, project="t")
        self.assertIsNotNone(out)
        self.assertEqual(skills.runs("t")[-1]["status"], "executed")

    def test_all_eleven_skills_are_mapped_to_stages(self):
        self.assertEqual(len(skills.REGISTRY), 11)
        mapped = {k for v in skills.stage_plan().values() for k in v}
        self.assertEqual(mapped, set(skills.REGISTRY))


@unittest.skipUnless(HAVE_FFMPEG, "ffmpeg not installed")
class RenderPieces(Sandbox):
    def test_footage_is_mapped_to_its_beat_and_cards_render(self):
        fd = C.folder("t1") / "footage"
        fd.mkdir(parents=True)
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=1280x720:rate=30", "-t", "1",
                        str(fd / "beat_2_a.mp4")], check=True)
        self.assertEqual(len(R.footage_for("t1", 2)), 1)
        self.assertEqual(R.footage_for("t1", 3), [])
        png = self.tmp / "c.png"
        R.card({"chapter": "c", "text": "CLAIM 1 / UNVERIFIED -> [VERDICT]", "on_screen": "x"}, 1, 3, png)
        from PIL import Image
        self.assertEqual(Image.open(png).size, (1920, 1080))

    def test_graphic_beats_are_finished_cards_and_atmosphere_is_credited_as_such(self):
        from longform import footage as FT
        s = mini_script()
        s["beats"][0]["graphic"] = True
        s["beats"][1]["library"] = [{"id": "a"}, {"id": "b", "atmosphere": True}, {"id": "weak"}]
        C.save(S.path("t1"), s)
        self.assertTrue(R.is_graphic("t1", 1))
        self.assertFalse(R.is_graphic("t1", 2))
        clip = {"status": "kept", "attribution": "Rockstar Games", "review": {"window": [1, 3]}}
        lib = {"clips": {"a": clip, "b": clip, "weak": {**clip, "status": "kept_weak"}}}
        with mock.patch.object(FT, "load", return_value=lib), mock.patch.object(FT, "media_for", return_value="m.mp4"), \
                mock.patch.object(FT, "crop_px", return_value=None):
            used = R.footage_for("t1", 2)
        self.assertEqual([u["id"] for u in used], ["a", "b"])  # kept_weak never renders
        self.assertEqual(used[0]["credit"], "Rockstar Games")
        self.assertIn("atmosphere, not the claim", used[1]["credit"])

    def test_still_is_credited_and_counts_as_the_beats_visual(self):
        from PIL import Image
        src = self.tmp / "f.png"
        Image.new("RGB", (3840, 2160), (40, 90, 40)).save(src)
        s = mini_script()
        s["beats"][2]["still"] = "st/s03.jpg"
        C.save(S.path("t1"), s)
        (C.folder("t1") / "st").mkdir()
        R.still(src, C.folder("t1") / "st" / "s03.jpg", "Rockstar Games", "TRAILER 1 - 0:20", circles=[(100, 100, 300, 200)],
                crop=(0, 0, 1920, 1080), rows=[("IGUANA", "IN FOOTAGE", "cyan")])
        im = Image.open(C.folder("t1") / "st" / "s03.jpg")
        self.assertEqual(im.size, (1920, 1080))
        px = im.getpixel((45, 92))  # inside the credit box, below its text
        self.assertGreater(abs(px[1] - 90), 40)  # the credit box is drawn over the frame
        self.assertTrue(R.has_still("t1", 3))
        self.assertFalse(R.has_still("t1", 4))

    def test_captions_take_the_script_words_and_whisper_timings(self):
        from longform import narrate as N
        timed = [(0.0, 0.4, "Rock"), (0.4, 0.8, "stur"), (0.8, 1.0, "showed"), (1.0, 1.2, "a"), (1.2, 1.8, "recon,"),
                 (2.0, 2.2, "not"), (2.2, 2.6, "a"), (2.6, 3.0, "panther.")]
        out = N.align("Rockstar showed a raccoon, not a panther.", timed)
        self.assertEqual([w for _, _, w in out], ["Rockstar", "showed", "a", "raccoon,", "not", "a", "panther."])
        self.assertEqual(out[1][:2], (0.8, 1.0))  # matched word keeps whisper's timing
        self.assertTrue(0.0 <= out[0][0] < out[0][1] <= 0.8)  # unmatched word sits between its neighbours
        self.assertIsNone(N.align("Completely different words from the recording here.", timed))

    def test_voice_engines_fall_back_in_order_and_drafts_are_retried(self):
        from longform import narrate as N
        s = mini_script()
        s["beats"] = s["beats"][:3]
        s["language"] = "en"  # the English engine chain
        C.save(S.path("t1"), s)
        calls = []

        def make(name, ok_beats):
            def eng(jobs, out_dir, lang="en"):
                calls.append((name, len(jobs)))
                done = set()
                for _, w in jobs:
                    if any(f"b{n:02d}_raw" in str(w) for n in ok_beats):
                        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=d=0.5", "-ac", "1", str(w)], check=True)
                        done.add(str(w))
                return done
            return eng
        fakes = {"chatterbox": make("chatterbox", [1]), "kokoro": make("kokoro", [2]), "piper": make("piper", [3]),
                 "sapi": make("sapi", [])}
        with mock.patch.dict(N.ENGINES, fakes):
            rows = N.voice_beats("t1")
            self.assertEqual([r["source"] for r in rows], ["chatterbox", "kokoro", "piper (draft voice)"])
            self.assertEqual(calls[:3], [("chatterbox", 3), ("kokoro", 2), ("piper", 1)])
            calls.clear()
            N.voice_beats("t1")  # the first-choice voice is reused; every fallback beat is tried again: one video, one voice
            self.assertEqual(calls[0], ("chatterbox", 2))

    def test_english_only_engines_never_read_another_language(self):
        from longform import narrate as N
        jobs = [("Bonjour.", self.tmp / "b01_raw.wav")]
        self.assertEqual(N._kokoro(jobs, self.tmp, "fr"), set())
        self.assertEqual(N.ENGINES["piper"](jobs, self.tmp, "fr"), set())
        self.assertEqual(N.ENGINES["sapi"](jobs, self.tmp, "fr"), set())
        s = mini_script()
        s["language"] = "fr"
        C.save(S.path("t1"), s)
        self.assertEqual(C.language("t1"), "fr")

    def test_azure_ssml_escapes_text_and_applies_spoken_forms(self):
        from longform import narrate as N
        x = N.azure_ssml("GTA 6 & la Floride <vraie>", "fr-FR-HenriNeural", "fr", say={"GTA 6": "GTA six"})
        self.assertIn('xml:lang="fr-FR"', x)
        self.assertIn('name="fr-FR-HenriNeural"', x)
        self.assertIn("GTA six &amp; la Floride &lt;vraie&gt;", x)

    def test_spoken_forms_change_the_voice_text_only(self):
        from longform import narrate as N
        self.assertEqual(N.spoken("GTA 6 et la Floride", {"GTA 6": "GTA six"}), "GTA six et la Floride")
        self.assertEqual(N.spoken("GTA 6", None), "GTA 6")

    def test_pocket_without_its_environment_voices_nothing(self):
        from longform import narrate as N
        with mock.patch.object(N, "POCKET_PY", self.tmp / "missing.exe"):
            self.assertEqual(N._pocket([("Bonjour.", self.tmp / "b01_raw.wav")], self.tmp, "fr"), set())

    def test_voxcpm_without_its_environment_voices_nothing(self):
        from longform import narrate as N
        with mock.patch.object(N, "VOXCPM_PY", self.tmp / "missing.exe"):
            self.assertEqual(N._voxcpm([("Bonjour.", self.tmp / "b01_raw.wav")], self.tmp, "fr"), set())

    def test_a_take_with_stray_or_missing_words_scores_lower(self):
        from longform import narrate as N
        text = "Numéro sept : la voiture était fermée, sur GTA 6."
        good = N.take_score(text, "Numero 7, la voiture etait fermée sur GTA VI", 3.5)
        self.assertGreater(good, 0.97)  # digits, accents and the game's spelling are not mistakes
        self.assertLess(N.take_score(text, "Dima l'îme numéro 7, la voiture était fermée sur GTA 6", 3.5), good)
        self.assertLess(N.take_score(text, "Numéro 7, la voiture", 3.5), 0.8)
        self.assertLess(N.take_score(text, "Numéro 7, la voiture était fermée sur GTA 6", 30), good)  # a ramble

    def test_finish_limits_peaks_before_the_resample(self):
        a = R.finish_audio({"loudness_i": -14, "loudness_tp": -1.5})
        self.assertLess(a.index("loudnorm"), a.index("alimiter=limit=0.6683"))
        self.assertLess(a.index("alimiter"), a.index("aresample=48000"))

    def test_azure_without_a_key_voices_nothing(self):
        from longform import narrate as N
        with mock.patch.object(N, "_azure_credentials", return_value=(None, None)):
            self.assertEqual(N._azure([("Bonjour.", self.tmp / "b01_raw.wav")], self.tmp, "fr"), set())

    def test_segment_cache_key_changes_with_any_input(self):
        img = self.tmp / "s.jpg"
        img.write_bytes(b"a")
        b = {"id": 1, "chapter": "c", "narration": "x"}
        k = R.seg_key(b, "10.000", [], "18", 1, 3, False, img)
        self.assertEqual(k, R.seg_key(dict(b), "10.000", [], "18", 1, 3, False, img))  # same inputs -> reuse
        self.assertNotEqual(k, R.seg_key({**b, "narration": "y"}, "10.000", [], "18", 1, 3, False, img))
        self.assertNotEqual(k, R.seg_key(b, "10.500", [], "18", 1, 3, False, img))
        self.assertNotEqual(k, R.seg_key(b, "10.000", [], "18", 1, 3, True, img))
        img.write_bytes(b"a longer, changed still")
        self.assertNotEqual(k, R.seg_key(b, "10.000", [], "18", 1, 3, False, img))

    def test_description_never_claims_our_own_capture_without_it(self):
        s = mini_script()
        meta = {"description_lead": ["a", "b"], "hashtags": ["#x"], "timestamps": ["Trailer 1: 0:19"]}
        d = P.description(meta, S.chapters_estimate(s), s)
        self.assertNotIn("captured by VICECITY INTEL", d)
        self.assertIn("No footage in this video was captured by us", d)
        self.assertIn("Trailer 1: 0:19", d)
        self.assertIn("Method", d)
        fd = C.folder("t1") / "footage"
        fd.mkdir(parents=True)
        (fd / "beat_1_a.mp4").write_bytes(b"x")
        s["claims"][0].update(label="TESTED", result="filmed")
        d = P.description(meta, S.chapters_estimate(s), s)
        self.assertIn("captured by VICECITY INTEL", d)
        self.assertIn("Test protocol", d)


class Collect(Sandbox):
    """Weekly API research, against a fake YouTube Data API: levels, carry-over, quota, nothing written outside db."""

    def test_levels_carry_over_and_competitor_listing(self):
        from longform import collect as CL
        RS_dir = self.tmp / "db" / "research"
        RS_dir.mkdir(parents=True)
        C.save(RS_dir / "landscape_20261201.json", {"at": "2026-12-01", "facts": [{"claim": "f", "status": "CONFIRMED", "sources": ["s"]}],
                                                     "saturation": [{"topic": "old topic", "level": "OPEN", "evidence": "e"}]})

        class Resp:
            def __init__(self, j):
                self.status_code, self._j = 200, j

            def json(self):
                return self._j

        def vid(i, views, ch="c1"):
            return {"id": f"v{i}", "snippet": {"channelTitle": ch.upper(), "channelId": "UC" + ch, "title": f"t{i}", "publishedAt": "2026-12-01T00:00:00Z"},
                    "statistics": {"viewCount": str(views)}, "contentDetails": {"duration": "PT10M"}}

        class Fake:
            def get(self, url, params, timeout):
                if url.endswith("search"):
                    return Resp({"items": [{"id": {"videoId": f"v{i}"}} for i in range(5)]})
                if url.endswith("playlistItems"):
                    return Resp({"items": [{"contentDetails": {"videoId": f"v{i}"}} for i in range(5)]})
                return Resp({"items": [vid(i, 150000 if i < 4 else 50) for i in range(5)]})

        cfg = {"window_days": 14, "big_views": 100000, "saturated_at": 4, "crowded_at": 2, "channels": 3, "max_units": 400,
               "topics": [{"topic": "a", "query": "qa"}, {"topic": "b", "query": "qb"}, {"topic": "c", "query": "qc"}, {"topic": "d", "query": "qd"}]}
        with mock.patch.object(RS, "RESEARCH", RS_dir), mock.patch.object(CL, "_cfg", return_value=cfg):
            import datetime as dt
            out = CL.collect(key="k", session=Fake(), today=dt.date(2026, 12, 7))
            land = RS.latest()
        self.assertEqual(out["levels"]["a"], "SATURATED")
        self.assertLessEqual(out["quota_units"], 400)
        self.assertEqual(out["topics"], 3)  # the fourth search would pass the unit cap
        self.assertEqual(land["facts"][0]["claim"], "f")
        self.assertTrue(any(s["topic"] == "old topic" and s.get("carried_over_from") == "2026-12-01" for s in land["saturation"]))
        self.assertTrue((RS_dir / "competitors_20261207_api.json").exists())

    def test_rate_limit_retries_then_keeps_partial_results(self):
        from longform import collect as CL
        RS_dir = self.tmp / "db" / "research"
        RS_dir.mkdir(parents=True)
        calls = {"search": 0}

        class Resp:
            def __init__(self, code, j):
                self.status_code, self._j = code, j

            def json(self):
                return self._j

        class Fake:
            def get(self, url, params, timeout, headers=None):
                if url.endswith("search"):
                    calls["search"] += 1
                    if calls["search"] > 1:
                        return Resp(429, {"error": {"errors": [{"reason": "rateLimitExceeded"}]}})
                    return Resp(200, {"items": [{"id": {"videoId": "v1"}}]})
                return Resp(200, {"items": []})

        cfg = {"window_days": 14, "big_views": 100000, "saturated_at": 4, "crowded_at": 2, "channels": 0, "max_units": 1000,
               "topics": [{"topic": "a", "query": "qa"}, {"topic": "b", "query": "qb"}]}
        with mock.patch.object(RS, "RESEARCH", RS_dir), mock.patch.object(CL, "_cfg", return_value=cfg), mock.patch("time.sleep") as sl:
            out = CL.collect(key="k", session=Fake())
        self.assertTrue(out["collected"])
        self.assertIn("429", out["stopped_early"])
        self.assertEqual(calls["search"], 4)  # first topic, then 1 try + 2 retries on the second
        self.assertEqual(sl.call_count, 2)

    def test_no_key_means_no_call(self):
        from longform import collect as CL
        with mock.patch.dict("os.environ", {"YT_API_KEY": "", "YT_REFRESH_TOKEN": ""}):
            self.assertFalse(CL.collect(session=object())["collected"])


@unittest.skipUnless(HAVE_FFMPEG, "ffmpeg not installed")
class FootageGates(Sandbox):
    """Measured gates reject bad footage; reviews need evidence; only strong keeps are usable."""

    def clip(self, name, vf, size="1920x1080", rate=30, secs=10):
        out = self.tmp / name
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", (f"{vf}:size={size}:rate={rate}" if "=" in vf else f"{vf}=size={size}:rate={rate}"), "-f", "lavfi", "-i",
                        "sine=frequency=440", "-t", str(secs), "-b:v", "8M", "-shortest", str(out)], check=True)
        return out

    def test_good_clip_passes_and_bad_ones_say_why(self):
        from longform import footage as FT
        good = FT.measure(self.clip("good.mp4", "mandelbrot"))
        self.assertTrue(good["pass"], good["reasons"])
        low = FT.measure(self.clip("low.mp4", "testsrc2", size="640x360"))
        self.assertIn("resolution", " ".join(low["reasons"]))
        vertical = FT.measure(self.clip("vert.mp4", "testsrc2", size="1080x1920"))
        self.assertFalse(vertical["pass"])
        still = FT.measure(self.clip("still.mp4", "color=c=gray:d=10"))
        self.assertTrue(any("frozen" in r or "static" in r for r in still["reasons"]))

    def test_review_rules_and_usable_threshold(self):
        from longform import footage as FT
        with mock.patch.object(FT, "LIBRARY", self.tmp / "library.json"):
            C.save(FT.LIBRARY, {"clips": {c: {"status": "awaiting_review", "metrics": {"seconds": 12}, "attribution": "a on Kick",
                                              "url": "u", "media": "m", "title": "t", "creator": "a", "sheet": "s"} for c in ("a", "b", "c", "d")}})
            good = {"verdict": "keep", "shows": "a red supercar drifts through a wet city intersection at night",
                    "tags": ["supercar", "drift", "night"], "window": [1, 9], "strength": 8}
            out = FT.apply({"a": good, "b": {**good, "tags": ["made-up"]}, "c": {**good, "strength": 5},
                            "d": {**good, "shows": "car"}}, by="test")
            self.assertEqual(out["recorded"], 2)
            self.assertIn("unknown tags", out["refused"]["b"])
            self.assertIn("literal description", out["refused"]["d"])
            self.assertEqual([x["id"] for x in FT.supply(["drift"])], ["a"])  # c is kept_weak, never used
            self.assertEqual(FT.load()["clips"]["c"]["status"], "kept_weak")


class FootageLogic(unittest.TestCase):
    def test_crop_avoids_the_camera_and_keeps_16_9(self):
        from longform import footage as FT
        for box in [(0, 0, 480, 400), (1440, 450, 480, 380), (0, 700, 500, 380)]:
            x, y, w, h = FT.best_crop(1920, 1080, box)
            self.assertAlmostEqual(w / h, 16 / 9, delta=0.02)
            bx, by, bw, bh = box
            overlap = not (x >= bx + bw or x + w <= bx or y >= by + bh or y + h <= by)
            self.assertFalse(overlap, (box, (x, y, w, h)))
            self.assertGreater(w, 1300)

    def test_segments_cut_on_scene_changes_within_bounds(self):
        from longform import footage as FT
        segs = FT.segments([3, 7, 11, 19, 24, 60], 70)
        self.assertEqual(segs[0], (0.0, 11))
        self.assertTrue(all(b - a <= 16 for a, b in segs))
        self.assertEqual(segs[-1][1], 70)

    def test_creator_track_record(self):
        from longform import footage as FT
        self.assertEqual(FT.creator_bonus({"judged": 5, "usable": 0, "weak": 0}), -3.0)
        self.assertEqual(FT.creator_bonus({"judged": 3, "usable": 3, "weak": 0}), 3.0)
        self.assertEqual(FT.creator_bonus(None), 0.0)



class GameplayRule(unittest.TestCase):
    """Owner rule (10 Dec 2026): real GTA 6 gameplay only, no trailer footage, no clip reused across videos."""

    def test_trailer_footage_and_reuse_fail_qc(self):
        from longform import footage as FT
        from longform import render as R
        beats = {"beats": [{"id": 1, "library": [{"id": "rockstar_x"}]}, {"id": 2, "library": [{"id": "kick_y"}]}]}
        lib = {"clips": {"rockstar_x": {"source": "rockstar", "status": "kept"},
                         "kick_y": {"source": "kick", "status": "kept"}}}
        rule = {"gameplay_only": True, "trailer_sources": ["rockstar"], "no_reuse_across_projects": True}
        with mock.patch.object(R.S, "load", return_value=beats), mock.patch.object(FT, "load", return_value=lib), \
                mock.patch.object(FT, "cfg", return_value=rule), mock.patch.object(R, "is_graphic", return_value=False), \
                mock.patch.object(R, "footage_for", side_effect=lambda pid, b: ["clip.mp4"] if b == 2 else []), \
                mock.patch.object(R, "used_elsewhere", return_value={"kick_y": ["lf001"]}):
            problems = R.footage_policy("lfX")
        self.assertIn("beat 1: Rockstar trailer footage ['rockstar_x']", problems)
        self.assertIn("beat 1: no real gameplay clip", problems)
        self.assertIn("clip kick_y already used in lf001", problems)
        self.assertEqual(len(problems), 3)


class PlatformSoundRule(unittest.TestCase):
    """Owner rule: a platform library sound at <= 15% before any video goes public."""

    def test_sound_is_required_and_capped(self):
        import tempfile
        from longform import publish as P
        tmp = Path(tempfile.mkdtemp())
        with mock.patch.object(C, "folder", return_value=tmp):
            self.assertFalse(P.sound_ok("lfX"))
            self.assertFalse(P.record_sound("lfX", "Track", 40)["recorded"])  # cap 25%
            self.assertFalse(P.sound_ok("lfX"))
            self.assertTrue(P.record_sound("lfX", "Track", 12)["recorded"])
            self.assertTrue(P.sound_ok("lfX"))

class ExcerptPeaks(unittest.TestCase):
    """YouTube excerpts are cut around the most-replayed peaks, spaced apart, never past the video."""

    def test_peaks_are_spaced_and_above_floor(self):
        from longform import footage as FT
        hm = [{"start_time": t, "end_time": t + 4, "value": v} for t, v in
              [(100, 1.0), (104, 0.97), (300, 0.8), (500, 0.3), (20, 0.6)]]
        self.assertEqual(FT.heat_peaks(hm), [102.0, 302.0])
        self.assertEqual(FT.heat_peaks(hm, k=5), [102.0, 302.0, 22.0])
        self.assertEqual(FT.heat_peaks(None), [])

    def test_window_is_clamped(self):
        from longform import footage as FT
        self.assertEqual(FT.excerpt_window(3, 600), (0.0, 23.0))
        self.assertEqual(FT.excerpt_window(595, 600), (587.0, 600))


class Montage(unittest.TestCase):
    """longform/montage.py: gameplay montage with the game's own sound."""
    CLIPS = {"a": {"status": "kept", "metrics": {"seconds": 28.0}}, "bad": {"status": "rejected", "metrics": {"seconds": 28.0}}}

    def script(self, *cuts, **kw):
        return {"beats": [{"id": 1, "voice_at": 1.0, "library": [{"id": c["id"]} for c in cuts], "cuts": list(cuts), **kw}],
                "dialogue": {"a": [[2.0, 4.0, "ligne"]]}}

    def test_refuses_repeats_rejects_uncredited_and_overlong_voice(self):
        from longform import montage as MT
        ok = self.script({"id": "a", "in": 0, "out": 5})
        self.assertEqual(MT.problems(ok, [{"seconds": 4.0}], self.CLIPS), [])
        self.assertIn("narration ends", MT.problems(ok, [{"seconds": 4.5}], self.CLIPS)[0])
        twice = self.script({"id": "a", "in": 0, "out": 5}, {"id": "a", "in": 4, "out": 6})
        self.assertIn("twice", MT.problems(twice, clips=self.CLIPS)[0])
        self.assertIn("not a kept", MT.problems(self.script({"id": "bad", "in": 0, "out": 5}), clips=self.CLIPS)[0])
        self.assertIn("uncredited", MT.problems(self.script({"id": "a", "in": 0, "out": 5}, library=[]), clips=self.CLIPS)[0])

    def test_slow_replay_and_crop(self):
        from longform import montage as MT
        first, again = {"id": "a", "in": 0, "out": 5}, {"id": "a", "in": 3, "out": 5, "slow": 2}
        self.assertIn("twice", MT.problems(self.script(first, again), clips=self.CLIPS)[0])
        replay = {**again, "replay": True}
        self.assertEqual(MT.problems(self.script(first, replay), clips=self.CLIPS), [])
        self.assertEqual(MT.cut_frames(replay), MT.frames(4))
        e = {"metrics": {"facecam": {"crop": [10, 20, 1280, 720]}}}
        self.assertIn("crop=1280:720:10:20,", MT.picture(first, e))
        self.assertIn("crop=1266:712:332:300,", MT.picture({**first, "crop": [332, 300, 1266, 712]}, e))
        self.assertNotIn("crop=", MT.picture(first, {"metrics": {}}))

    def test_dialogue_follows_the_cut_and_yields_to_the_narration(self):
        from longform import montage as MT
        s = self.script({"id": "a", "in": 1, "out": 6})
        self.assertEqual(MT.dialogue_cues(s, []), [(1.0, 3.0, "ligne")])
        self.assertEqual(MT.dialogue_cues(s, [(2.5, 5.0)]), [])

    def test_spread_keeps_every_word_of_the_script(self):
        from longform import montage as MT
        text = "Une plongée, sans un coup de feu. Et puis une épave, tout en bas du récif, loin de la côte."
        cues = MT.spread(text, 6.0)
        self.assertEqual(" ".join(c for _, _, c in cues), text)
        self.assertAlmostEqual(cues[-1][1], 6.0)

    def test_capclip_speed_ramp_keeps_the_cut_its_length_and_its_footage(self):
        import numpy as np
        from longform import capclip_project as CP
        r = CP.ramp([[0.8, 1.0], [1.7, 0.45], [9.0, 1.7], [13.7, None]], 13.7)
        self.assertAlmostEqual(float(CP.source_at(r, 13.7, np.array([13.7]))[0]), 13.68, places=2)
        self.assertGreater(CP.output_at(r, 13.7, 1.7), 2.5)  # slow motion: the crash ends later than in the footage
        with self.assertRaises(ValueError):
            CP.ramp([[5.0, 0.4], [10.0, None]], 10.0)

    def test_capclip_zoom_never_shows_the_edge_of_the_picture(self):
        from longform import capclip_project as CP
        kf = CP.camera({"push": [1.0, 1.1, 0.5, 0.5], "punch": [[2, 1.2, 1.0, 0.0]], "hold": [[4, 7, 1.9, 0.0, 1.0]]}, None, 10.0)
        for s, x, y in zip(kf["scale"], kf["x"], kf["y"]):
            self.assertLessEqual(max(abs(x["v"]), abs(y["v"])), (s["v"] - 1) * 50 + 0.01)

    def test_capclip_captions_keep_every_word(self):
        from longform import capclip_project as CP
        cues = [(0.0, 2.0, "Et chaque caisse vidée fait monter la"), (2.0, 2.3, "somme,"), (2.3, 3.0, "en haut à droite."), (4.0, 5.0, "Numéro huit :")]
        out = CP.regroup(cues)
        self.assertEqual(" ".join(x for _, _, x in out).replace("\u00a0", " "), " ".join(x for _, _, x in cues))
        self.assertNotIn(out[0][2].split()[-1], CP.WEAK_END)


if __name__ == "__main__":
    unittest.main()
