import json
import unittest
from unittest.mock import patch

from filters import possible_commute
from pharma_feeds import biospace, employer_jobs


class ExpansionTests(unittest.TestCase):
    def test_geographic_prescreen(self):
        self.assertTrue(possible_commute("Portsmouth, NH"))
        self.assertTrue(possible_commute("East Taunton, MA"))
        self.assertTrue(possible_commute("Waltham, Massachusetts"))
        self.assertFalse(possible_commute("Albany, NY"))
        self.assertFalse(possible_commute("Remote US"))

    def test_employer_pagination(self):
        post = {"id":"123", "name":"Scientist", "releasedDate":"2026-11-28T10:00:00Z",
                "location":{"fullLocation":"Cambridge, MA"}}
        pages = [json.dumps({"totalFound":2, "content":[post]}).encode(),
                 json.dumps({"totalFound":2, "content":[dict(post, id="456")]}).encode()]
        with patch("pharma_feeds.read", side_effect=pages) as read:
            jobs = employer_jobs("AbbVie")
        self.assertIn("offset=1", read.call_args_list[1].args[0])
        self.assertIn("country=us", read.call_args_list[0].args[0])
        self.assertEqual([j["id"] for j in jobs], ["123","456"])
        self.assertEqual(jobs[0]["first_published"], post["releasedDate"])
        self.assertTrue(jobs[0]["absolute_url"].endswith("/AbbVie/123"))

    def test_old_rss_entry_skips_detail(self):
        rss = b"<rss><channel><item><pubDate>Sat, 01 Jan 2000 00:00:00 GMT</pubDate></item></channel></rss>"
        with patch("pharma_feeds.read", return_value=rss) as read:
            self.assertEqual(biospace(), ([], []))
        read.assert_called_once()
