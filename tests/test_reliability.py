import datetime as dt
import os
import sys
import unittest
from pathlib import Path

os.environ['VCI_LANG'] = 'fr'  # these tests use French review text
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "cloud"))
import buffer_post as B  # noqa: E402
import monitor as M  # noqa: E402
import publisher as P  # noqa: E402
import safety as S  # noqa: E402
import states as ST  # noqa: E402
from test_cloud import MIXED, NOW, Sandbox, item  # noqa: E402

CALM = {k: False for k in S.FLAGS}


def review(text, risk=None):
    return {"verdict": "keep", "action_fr": text, "hooks_fr": [], **({"risk": risk} if risk is not None else {})}


class Safety(Sandbox):
    def use(self, revs):
        self.keep(S, "reviews")
        S.reviews = lambda: revs

    def test_levels(self):
        self.assertEqual(S.clip(review("Fusillade dans une rue."))[0], S.HIGH)
        self.assertEqual(S.clip(review("Une piétonne est percutée par un SUV.", CALM))[0], S.HIGH)
        self.assertEqual(S.clip(review("Une explosion près d'une voiture.", CALM))[0], S.REVIEW)
        self.assertEqual(S.clip(review("Une voiture saute un pont.", CALM))[0], S.SAFE)
        self.assertEqual(S.clip(review("Une voiture saute un pont."))[0], S.REVIEW)  # nobody judged the pictures
        self.assertEqual(S.clip(review("Une voiture saute.", {**CALM, "blood": True}))[0], S.HIGH)
        self.assertEqual(S.clip(review("Le moteur tire sur la gauche.", CALM))[0], S.HIGH)  # errs on the safe side

    def test_high_risk_blocks_tiktok_only_until_the_owner_overrides(self):
        self.use({"c1": review("Fusillade dans une rue.")})
        P.save(P.MANIFEST, [item(1, issue=1)])
        cal = P.plan(now=NOW)
        planned = lambda c, p: [r["id"] for d in c["platforms"][p]["days"] for r in d["slots"] if r["id"]]
        self.assertEqual(planned(cal, "tiktok"), [])
        self.assertIn("v1", planned(cal, "youtube"))
        self.assertFalse(B.eligible(self.get(), "tiktok", [], NOW))
        S.override(1, "ok")
        self.assertIn("v1", planned(P.plan(now=NOW), "tiktok"))

    def test_restricted_is_never_sent_again(self):
        self.use({})
        P.save(P.MANIFEST, [item(1, issue=1)])
        S.mark_restricted(1, "banner")
        with self.assertRaises(SystemExit):
            S.override(1, "please")
        self.assertTrue(S.blockers(self.get(), "tiktok"))
        self.assertEqual(ST.state(self.get(), "tiktok")[0], ST.RECOMMENDATION_RESTRICTED)


class States(unittest.TestCase):
    def test_nothing_is_confirmed_without_a_public_link(self):
        base = {"id": "x"}
        at = "2026-11-28T08:00+00:00"
        cases = (({"tiktok": "awaiting approval"}, ST.READY_FOR_REVIEW), ({"tiktok": "pending"}, ST.APPROVED),
                 ({"tiktok": "pending", "tiktok_uploading": at}, ST.UPLOADING), ({"tiktok": f"scheduled {at}"}, ST.PROCESSING),
                 ({"tiktok": f"posted {at}"}, ST.PROCESSING), ({"tiktok": "failed: x"}, ST.PUBLICATION_FAILED),
                 ({"tiktok": f"posted {at}", "tiktok_url": "https://t/1"}, ST.ANALYTICS_PENDING))
        for extra, expected in cases:
            self.assertEqual(ST.state({**base, **extra}, "tiktok", now=NOW)[0], expected, extra)
        live = {**base, "tiktok": f"posted {at}", "tiktok_url": "https://t/1"}
        row = {"item": "x", "platform": "tiktok", "checkpoint": "24h", "classification": "PUBLIC_ZERO_VIEWS", "views": 0}
        self.assertEqual(ST.state(live, "tiktok", [row])[0], ST.ZERO_VIEWS_UNEXPLAINED)
        self.assertEqual(ST.state(live, "tiktok", [row, {**row, "checkpoint": "7d"}])[0], ST.COMPLETED)


class StateLog(Sandbox):
    def test_going_backwards_is_flagged(self):
        self.keep(ST, "LOG")
        ST.LOG = P.MANIFEST.parent / "states.jsonl"
        live = item(1, youtube="posted 2026-11-28T08:00+00:00", youtube_url="https://y/1", tiktok="rejected")
        self.assertEqual(ST.record([live], now=NOW), [])
        self.assertEqual(len(ST.record([{**live, "youtube": "pending"}], now=NOW)), 1)


class Monitoring(Sandbox):
    def setUp(self):
        super().setUp()
        self.keep(M, "RESULTS", "CASES", "youtube_facts")
        self.keep(M.analytics, "METRICS")
        self.keep(M.buffer_post, "is_public")
        d = P.MANIFEST.parent
        M.RESULTS, M.CASES, M.analytics.METRICS = d / "mon.jsonl", d / "cases.jsonl", d / "met.jsonl"
        M.buffer_post.is_public = lambda p, u: True

    def posted(self, **facts):
        M.youtube_facts = lambda url: {"visible": True, "upload": "processed", "privacy": "public", **facts}
        return item(1, youtube="posted 2026-11-27T09:00+00:00", youtube_url="https://youtu.be/abcdefghijk",
                    tiktok="posted 2026-11-27T09:00+00:00", tiktok_url="https://t/1")

    def test_the_seven_situations_stay_apart(self):
        kinds = lambda **f: M.classify(self.posted(**f), "youtube", 100)[0]
        self.assertEqual(kinds(views=0), "PUBLIC_ZERO_VIEWS")
        self.assertEqual(kinds(views=3), "PUBLIC_LOW_VIEWS")
        self.assertEqual(kinds(views=500), "PUBLIC_OK")
        self.assertEqual(kinds(views=None), "STATS_UNAVAILABLE")
        self.assertEqual(kinds(upload="uploaded", views=0), "PROCESSING")
        self.assertEqual(kinds(visible=False, views=0), "NOT_PUBLISHED")
        self.assertEqual(M.classify(self.posted(), "tiktok")[0], "STATS_UNAVAILABLE")  # never read as zero
        M.youtube_facts = lambda url: (_ for _ in ()).throw(RuntimeError("quota"))
        self.assertEqual(M.classify(item(1, youtube="posted 2026-11-27T09:00+00:00", youtube_url="https://youtu.be/abcdefghijk"),
                                    "youtube")[0], "STATS_ERROR")

    def test_zero_at_24h_opens_one_case_and_changes_nothing(self):
        P.save(P.MANIFEST, [self.posted(views=0)])
        before = P.MANIFEST.read_text(encoding="utf-8")
        first = M.run(NOW)
        self.assertEqual(len(P.lines(M.CASES)), 1)
        self.assertTrue(first["alerts"])
        M.run(NOW)
        self.assertEqual(len(P.lines(M.CASES)), 1)
        self.assertEqual(P.MANIFEST.read_text(encoding="utf-8"), before)
        missed = [r for r in P.lines(M.RESULTS) if r.get("note")]
        self.assertTrue(missed and all(r["views"] is None for r in missed))


class Calendar(Sandbox):
    def test_youtube_daily_limit_holds_even_for_old_slots(self):
        self.keep(B, "gql", "channels")
        B.channels = lambda: {"youtube": "Y"}
        sent = []

        def gql(q, v=None):
            sent.append(v)
            return {"createPost": {"__typename": "PostActionSuccess", "post": {"id": str(len(sent))}}}
        B.gql = gql
        P.cfg = (lambda real: lambda: {**real, "daily_limit": {"youtube": 2}})(P.cfg())
        P.save(P.MANIFEST, [item(n, slot_youtube=f"2026-11-28T{11 + n}:00+00:00", tiktok="rejected") for n in range(1, 5)])
        done, failed, full = B.schedule({"youtube": "Y"}, NOW)
        self.assertEqual((len(done), failed, full), (2, [], ["youtube"]))

    def test_an_upload_without_answer_is_not_repeated(self):
        self.assertFalse(B.eligible(item(1, youtube_uploading="2026-11-28T08:00+00:00"), "youtube", [], NOW))


if __name__ == "__main__":
    unittest.main()
