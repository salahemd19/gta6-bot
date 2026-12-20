import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "cloud"))
import contentdb as c  # noqa: E402


class ContentDB(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        c.ROOT = Path(self.tmp.name)
        self.db = {}
        self.r, _ = c.add(self.db, {"source": "kick", "id": "a1", "creator": "demo", "url": "https://kick.com/demo/clips/a1"})

    def tearDown(self):
        self.tmp.cleanup()

    def test_duplicates_refused(self):
        _, made = c.add(self.db, {"source": "kick", "id": "a1", "creator": "demo", "url": "x"})
        self.assertFalse(made)
        _, made = c.add(self.db, {"source": "kick", "id": "b2", "creator": "z", "url": "https://www.kick.com/demo/clips/a1?x=1"})
        self.assertFalse(made)
        self.assertEqual(len(self.db), 1)

    def test_no_stage_jump_and_gates(self):
        with self.assertRaises(c.DBError):
            c.advance(self.r, "PUBLISHED", "t")
        c.advance(self.r, "AUTHENTICITY_REVIEW", "t")
        c.advance(self.r, "ANALYSED", "t")
        with self.assertRaises(c.DBError):  # no score yet
            c.advance(self.r, "SCORED", "t")

    def walk(self, rights, auth="verified_by_review"):
        self.r.update(scores={"total": 7}, rights=rights, authenticity=auth, stage="PRODUCED")
        c.advance(self.r, "APPROVED_FOR_PUBLICATION", "t")

    def test_unverified_rights_never_reach_publication_queue(self):
        for rights in ("unverified", "unresolved", "refused"):
            with self.assertRaises(c.DBError):
                self.walk(rights)
        self.assertEqual(c.publication_queue(self.db), [])

    def test_unverified_authenticity_blocked(self):
        with self.assertRaises(c.DBError):
            self.walk("owned", "category_only")

    def test_publishable_record_enters_queue(self):
        self.walk("owned")
        self.assertEqual(len(c.publication_queue(self.db)), 1)

    def test_history_and_search(self):
        c.set_fields(self.r, "t", "n", editorial_notes="hello")
        log = (c.ROOT / "db" / "history.jsonl").read_text(encoding="utf-8").splitlines()
        self.assertEqual(json.loads(log[-1])["changes"]["editorial_notes"], ["", "hello"])
        self.assertEqual(len(c.search(self.db, creator="dem", platform="kick")), 1)
        self.assertEqual(c.search(self.db, min_score=1), [])

    def test_sync_is_repeatable_and_valid(self):
        self.r.update(metrics={"motion": 1}, scores={"total": 5}, rights="credited_third_party", status="analysed")
        c.sync(self.db)
        self.assertEqual(self.r["stage"], "RIGHTS_RECORDED")
        self.assertEqual(c.sync(self.db), 0)
        self.assertEqual(c.validate(self.db), [])

    def expired(self, key, **f):
        r, _ = c.add(self.db, {"source": "kick", "id": key, "creator": "demo", "url": f"https://kick.com/demo/clips/{key}",
                               "created_at": "2026-11-01T00:00:00Z", "rights": "credited_third_party", **f})
        return r

    def test_expired_clips_are_archived_without_loss(self):
        old = self.expired("old")
        self.expired("used", used_in=["v1"])
        reviewed = self.expired("seen")
        c.write_json(c.path("db", "reviews.json"), {reviewed["content_id"]: {"verdict": "keep"}})
        c.sync(self.db)
        before = json.loads(json.dumps(self.db))
        self.assertEqual(c.archive(self.db), 1)
        self.assertEqual(set(self.db), {"a1", "used", "seen"})
        self.assertEqual({**c.load_archive(), **self.db}, before)
        self.assertTrue(c.path("db", "clips_archive_2026-11.jsonl").exists())
        self.assertEqual(c.archived_ids(), {"old"})
        self.db["old"] = {**old, "seen_at": "later", "views": 9}  # a job that started earlier put it back: no second line, no loss
        self.assertEqual(c.archive(self.db), 1)
        self.assertEqual(len(c.path("db", "clips_archive_2026-11.jsonl").read_text(encoding="utf-8").splitlines()), 1)

    def test_archived_clip_is_not_rediscovered_and_can_come_back(self):
        import engine
        import sources
        self.expired("old")
        c.sync(self.db)
        c.archive(self.db)
        self.assertEqual(engine.record_kick_clip(self.db, {"id": "old", "channel": {"slug": "demo"}}), 0)
        self.assertEqual(sources._record(self.db, "old", "twitch", "d", "t", "u", "", 1, 9, None, "owned"), 0)
        self.assertNotIn("old", self.db)
        c.unarchive(self.db, c.content_id("kick", "old"))
        c.sync(self.db)
        self.assertEqual((c.archive(self.db), self.db["old"]["state"]), (0, "active"))

    def test_old_auto_rejected_clips_are_archived_but_human_decisions_stay(self):
        self.expired("auto", status="rejected_auto", dhash="0101")
        self.expired("human", status="rejected_review")
        self.expired("fresh", status="rejected_auto", created_at=c.now())
        c.sync(self.db)
        self.assertEqual(c.archive(self.db), 1)
        self.assertEqual(set(self.db), {"a1", "human", "fresh"})
        self.assertEqual(c.load_archive()["auto"]["dhash"], "0101")
        c.unarchive(self.db, "auto")
        c.sync(self.db)
        self.assertEqual((c.archive(self.db), self.db["auto"]["state"]), (0, "active"))

    def test_archive_starts_a_new_file_when_full(self):
        limit, c.ARCHIVE_MAX = c.ARCHIVE_MAX, 10
        self.addCleanup(setattr, c, "ARCHIVE_MAX", limit)
        for k in ("o1", "o2"):
            self.expired(k)
            c.sync(self.db)
            c.archive(self.db)
        self.assertEqual([f.name for f in c.archive_files()], ["clips_archive_2026-11.jsonl", "clips_archive_2026-11_2.jsonl"])
        self.assertEqual(c.archived_ids(), {"o1", "o2"})

    def test_backup_restore_and_damaged_file(self):
        c.save(self.db)
        z = c.backup()
        out = c.ROOT / "restored"
        c.restore(z, out)
        self.assertEqual(json.loads((out / "db" / "clips.json").read_text(encoding="utf-8")), self.db)
        (c.ROOT / "db" / "clips.json").write_text("{broken", encoding="utf-8")
        with self.assertRaises(c.DBError):
            c.load()


if __name__ == "__main__":
    unittest.main()
