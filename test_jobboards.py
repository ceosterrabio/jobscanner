import unittest
from datetime import datetime, timezone
from unittest.mock import patch

import jobboards
import scanner


class BoardTests(unittest.TestCase):
    def test_employer_priority_cross_scan_and_board_only(self):
        config = {"boards":{"firm":"Acme Inc."}, "biotech_boards":["firm"], "job_boards":["Handshake","Indeed"], "title_contains":[]}
        now = datetime.now(timezone.utc).isoformat()
        def posting(key, source, title="Research Associate"):
            return jobboards.row(key, title, "Acme", "Boston, MA", f"https://{source}.example/{key}", now, True)
        site = posting(1, "site")
        a = posting(2, "hs")
        b = posting(3, "indeed")
        state = {"seen":{"firm":[]}}
        def run(web, hs, ind):
            with patch.object(scanner, "fetch", return_value=web), patch.object(jobboards, "search", side_effect=lambda source: ({"Handshake":hs,"Indeed":ind}[source], [])), patch.dict("os.environ", {}, clear=True):
                self.assertFalse(scanner.scan(config, state))
            return list(state["digests"].values())[-1]["jobs"]
        self.assertEqual(len(run([], [a], [b])), 1)
        self.assertEqual(run([site], [a], [b]), [])
        self.assertEqual(list(state["current"]["firm"]), ["1"])
        self.assertFalse(state["current"]["Handshake"])
        # Today's board copy of an old monitored employer posting is excluded.
        site["first_published"] = "2020-01-01T00:00:00Z"
        state["identities"] = []
        self.assertFalse(run([site], [a], [b]))
