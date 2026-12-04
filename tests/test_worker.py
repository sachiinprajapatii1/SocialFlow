import os
import unittest
from datetime import datetime
from unittest import mock
from zoneinfo import ZoneInfo

os.environ.update({
    "POST_TIMES": "09:00,19:00", "VIDEOS_PER_SLOT": "2", "VALIDATE": "false", "DRY_RUN": "false",
    "YT_ENABLED": "true", "IG_ENABLED": "true", "R2_BUCKET": "b", "R2_ACCOUNT_ID": "a",
    "R2_ACCESS_KEY_ID": "kkkkkkkk", "R2_SECRET_ACCESS_KEY": "ssssssss",
    "R2_PUBLIC_URL": "https://x.r2.dev", "SUPABASE_URL": "https://s.supabase.co",
    "SUPABASE_SERVICE_KEY": "svc-key-123", "YT_CLIENT_ID": "1", "YT_CLIENT_SECRET": "2222222",
    "YT_REFRESH_TOKEN": "3333333", "IG_USER_ID": "4", "IG_ACCESS_TOKEN": "tok-secret-5",
    "YT_TITLE": "{name} #Shorts", "YT_HASHTAGS": "#shorts,viral,Viral", "IG_HASHTAGS": "reels",
})
from worker import config, main, util, validate  # noqa: E402

IST = ZoneInfo("Asia/Kolkata")


def at(h, m):
    return datetime(2026, 12, 4, h, m, tzinfo=IST)


class Unit(unittest.TestCase):
    def test_due_slots_window(self):
        self.assertEqual(main.due_slots(["09:00"], at(9, 5)), ["2026-12-04 09:00"])
        self.assertEqual(main.due_slots(["09:00"], at(9, 28)), ["2026-12-04 09:00"])
        self.assertEqual(main.due_slots(["09:00"], at(9, 30)), [])
        self.assertEqual(main.due_slots(["09:00"], at(8, 59)), [])

    def test_bad_time(self):
        with self.assertRaises(ValueError):
            util.parse_hhmm("25:00")

    def test_next_slots(self):
        n = main.next_slots(["09:00", "19:00"], at(10, 0))
        self.assertEqual([d.strftime("%d %H:%M") for d in n], ["04 19:00", "05 09:00"])

    def test_hashtags(self):
        self.assertEqual(util.pick_hashtags(["#a", "b", "B", "c d"]), "#a #b #cd")
        self.assertEqual(util.pick_hashtags(["a", "b", "c"], max_n=2), "#a #b")

    def test_render_missing_placeholder(self):
        self.assertEqual(util.render("{name} {zzz}", {"name": "x"}), "x {zzz}")

    def test_name(self):
        self.assertEqual(main.derive_name("videos/001_morning_tips.mp4"), "morning tips")
        self.assertEqual(main.derive_name("videos/101dalmatians.mp4"), "101dalmatians")

    def test_text_and_sidecar(self):
        v = {"key": "videos/001_morning_tips.mp4"}
        t = main.build_text("youtube", v, at(9, 0), {})
        self.assertEqual(t["title"], "morning tips #Shorts")
        self.assertIn("#shorts #viral", t["description"])
        t = main.build_text("youtube", v, at(9, 0), {"name": "Custom", "youtube": {"title": "T {name}"}})
        self.assertEqual(t["title"], "T Custom")
        c = main.build_text("instagram", v, at(9, 0), {"instagram": {"hashtags": ["x", "y"]}})
        self.assertIn("#x #y", c["caption"])

    def test_validate(self):
        ok = {"streams": [{"width": 1080, "height": 1920}], "format": {"duration": "30"}}
        self.assertTrue(validate.evaluate(ok, 180)[0])
        land = {"streams": [{"width": 1920, "height": 1080}], "format": {"duration": "30"}}
        self.assertFalse(validate.evaluate(land, 180)[0])
        rot = {"streams": [{"width": 1920, "height": 1080, "tags": {"rotate": "90"}}], "format": {"duration": "30"}}
        self.assertTrue(validate.evaluate(rot, 180)[0])
        self.assertFalse(validate.evaluate(ok, 20)[0])

    def test_redact(self):
        self.assertNotIn("tok-secret-5", util.redact("err tok-secret-5 x"))
        self.assertNotIn("abc", util.redact("https://g.com?access_token=abc&x=1"))

    def test_problems(self):
        self.assertEqual(main.problems(), [])
        with mock.patch.dict(os.environ, {"YT_REFRESH_TOKEN": ""}):
            self.assertTrue(any("YT_REFRESH_TOKEN" in p for p in main.problems()))


class Flow(unittest.TestCase):
    def setUp(self):
        self.rows, self.calls = {}, []
        self.videos = [{"key": f"videos/00{i}_clip_{i}.mp4", "etag": f"e{i}", "size": 1} for i in (1, 2, 3)]
        self.fail_yt = []
        P = mock.patch.object
        self.ps = [
            P(main.storage, "list_videos", side_effect=lambda: self.videos),
            P(main.storage, "read_json", return_value={}),
            P(main.storage, "download", side_effect=lambda k: "/tmp/" + os.path.basename(k)),
            P(main.db, "reset_stale"), P(main.db, "blocked", side_effect=self.blocked),
            P(main.db, "count_slot", side_effect=self.count_slot),
            P(main.db, "claim", side_effect=self.claim), P(main.db, "finish", side_effect=self.finish),
            P(main, "_post_youtube", side_effect=self.yt), P(main, "_post_instagram", side_effect=self.ig),
        ]
        for p in self.ps:
            p.start()
        self.addCleanup(mock.patch.stopall)

    def yt(self, path, t):
        self.calls.append(("youtube", os.path.basename(path)))
        if self.fail_yt:
            raise RuntimeError(self.fail_yt.pop(0))
        return "https://yt/x"

    def ig(self, url, t):
        self.calls.append(("instagram", url.rsplit("/", 1)[-1]))
        return "https://ig/x"

    def blocked(self, p):
        r = [v for (pp, _), v in self.rows.items() if pp == p and (
            v["status"] in ("success", "processing") or (v["status"] == "failed" and v["attempts"] >= config.MAX_RETRIES))]
        return {v["key"] for v in r}, {v["etag"] for v in r}

    def count_slot(self, p, slot):
        return len([1 for (pp, _), v in self.rows.items()
                    if pp == p and v["slot"] == slot and v["status"] in ("success", "processing")])

    def claim(self, p, k, e, slot):
        r = self.rows.get((p, k))
        if r is None:
            self.rows[(p, k)] = dict(key=k, etag=e, slot=slot, status="processing", attempts=1)
        elif r["status"] == "failed" and r["attempts"] < config.MAX_RETRIES:
            r.update(status="processing", attempts=r["attempts"] + 1, slot=slot)
        else:
            return None
        return (p, k)

    def finish(self, uid, status, link=None, error=None, permanent=False, refund=False):
        r = self.rows[uid]
        r["status"] = status
        if permanent:
            r["attempts"] = config.MAX_RETRIES
        elif refund:
            r["attempts"] = max(r["attempts"] - 1, 0)

    def n(self, p):
        return len([c for c in self.calls if c[0] == p])

    def test_slot_posts_once(self):
        self.assertEqual(main.run(at(9, 5)), 0)
        self.assertEqual((self.n("youtube"), self.n("instagram")), (2, 2))
        main.run(at(9, 15))                       # same slot: dobara nahi
        self.assertEqual(self.n("youtube"), 2)
        main.run(at(12, 0))                       # koi slot nahi
        self.assertEqual(self.n("youtube"), 2)
        main.run(at(19, 5))                       # agla slot: sirf 1 video bachi
        self.assertEqual(self.n("youtube"), 3)

    def test_failure_then_retry_next_slot(self):
        self.fail_yt = ["boom"]
        self.assertEqual(main.run(at(9, 5)), 2)   # exit 2 = kuch fail hua
        self.assertEqual(self.rows[("youtube", self.videos[0]["key"])]["status"], "failed")
        self.assertEqual(self.n("youtube"), 3)    # v1 fail, v2+v3 ok
        main.run(at(19, 5))
        self.assertEqual(self.rows[("youtube", self.videos[0]["key"])]["status"], "success")

    def test_duplicate_file_hash(self):
        self.videos[1]["etag"] = self.videos[0]["etag"]
        main.run(at(9, 5))
        keys = [c[1] for c in self.calls if c[0] == "youtube"]
        self.assertEqual(keys, ["001_clip_1.mp4", "003_clip_3.mp4"])

    def test_quota_stops_and_refunds(self):
        self.fail_yt = ["quotaExceeded"]
        main.run(at(9, 5))
        self.assertEqual(self.n("youtube"), 1)
        self.assertEqual(self.rows[("youtube", self.videos[0]["key"])]["attempts"], 0)

    def test_force_now(self):
        with mock.patch.object(config, "FORCE_NOW", True):
            main.run(at(12, 0))
        self.assertEqual(self.n("youtube"), 2)

    def test_per_platform_times(self):
        with mock.patch.dict(config.IG, {"times": ["20:00"]}):
            main.run(at(9, 5))
        self.assertEqual((self.n("youtube"), self.n("instagram")), (2, 0))

    def test_invalid_video_is_permanent(self):
        with mock.patch.object(config, "VALIDATE", True), \
             mock.patch.object(main.validate, "check", side_effect=lambda s, m: (False, "landscape") if "001" in s else (True, "")):
            main.run(at(9, 5))
        r = self.rows[("youtube", self.videos[0]["key"])]
        self.assertEqual(r["attempts"], config.MAX_RETRIES)
        self.assertEqual(self.n("youtube"), 2)    # invalid ke baad bhi slot poora hua

    def test_dry_run_touches_nothing(self):
        with mock.patch.object(config, "DRY_RUN", True):
            main.run(at(9, 5))
        self.assertEqual(self.calls, [])
        self.assertEqual(self.rows, {})


if __name__ == "__main__":
    unittest.main()
