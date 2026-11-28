import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import scanner


class ScannerTests(unittest.TestCase):
    def test_freshness(self):
        now = scanner.datetime.fromisoformat("2026-11-28T07:00:00+00:00")
        for stamp in ("2026-11-28T00:00:00-05:00", "2026-11-28T07:00:00Z"):
            self.assertTrue(scanner.fresh(stamp, now))
        for stamp in (None, "2026-11-28", "2026-11-28T06:00:00", "2026-11-28T04:59:59Z", "2026-11-28T07:00:01Z"):
            self.assertFalse(scanner.fresh(stamp, now))

    def test_locations(self):
        for location in ("Brooklyn, NY", "New York, NY", "London; Cambridge, MA", "Boston"):
            self.assertTrue(scanner.region(location))
        for location in ("Albany, New York", "Cambridge, UK", "Boston, Lincolnshire", "Remote US"):
            self.assertFalse(scanner.region(location))

    def test_suburban_boundaries(self):
        for town in ("Jersey City, NJ", "Hoboken, NJ", "Providence, RI", "Worcester, MA", "Nashua, NH"):
            self.assertTrue(scanner.region(town), town)
        for town in ("Stamford, CT", "Trenton, NJ", "Springfield, MA", "Portsmouth, NH", "New York State", "Remote, New York"):
            self.assertFalse(scanner.region(town), town)

    def test_role_tracks(self):
        for title, content, bio, expected in [
            ("Senior Research Associate", "", True, "Biotech"),
            ("QC Analyst II", "", True, "Biotech"),
            ("Biotech Equity Research Analyst", "1-2 years of relevant experience", False, "Entry-level finance"),
            ("Investment Banking Analyst", "3+ years of experience", False, None),
            ("Senior Financial Analyst", "", True, None),
            ("Investment Banking Associate", "", False, None),
            ("Software Engineer", "", False, None),
        ]:
            self.assertEqual(scanner.track({"title": title, "content": content}, bio), expected)

    def test_baseline_then_one_alert_and_failure_recovery(self):
        config = {"boards": {"firm": "Firm"}, "title_contains": ["analyst"], "biotech_boards": []}
        state = {"seen": {}, "pending": []}

        def row(key, title="Junior Credit Analyst"):
            return {"first_published": scanner.datetime.now(scanner.timezone.utc).isoformat(), "id": key, "title": f"{title} {key}", "absolute_url": f"https://example.com/jobs/{key}", "location": {"name": "Boston, MA"}}

        responses = [[row(1)], OSError("offline"), [row(1), row(2), row(3, "Counsel")], [row(2)]]
        with patch.dict("os.environ", {}, clear=True), patch.object(scanner, "fetch", side_effect=responses):
            self.assertFalse(scanner.scan(config, state))
            self.assertEqual(state["pending"], [])
            self.assertTrue(scanner.scan(config, state))
            self.assertFalse(scanner.scan(config, state))
            self.assertFalse(scanner.scan(config, state))
        self.assertEqual([len(d["jobs"]) for d in state["digests"].values()], [0, 0, 1, 0])
        self.assertEqual(state["seen"]["firm"], ["1", "2"])

    def test_recover_after_issue_created(self):
        digest = {"checked": "2026-11-28T08:00:00+00:00", "jobs": [], "boards": 30, "missed": []}
        state = {"digests": {"123": digest}}
        with tempfile.TemporaryDirectory() as tmp, patch.object(scanner, "STATE", Path(tmp) / "state.json"), patch.dict("os.environ", {"GITHUB_REPOSITORY":"user/repo"}, clear=True), patch("subprocess.check_output", return_value="<!-- scan-report-123 -->"), patch("subprocess.run") as create:
            scanner.publish(state)
            create.assert_not_called()
            self.assertFalse(state["digests"])
        self.assertIn("No new verified matches", scanner.digest_message("123", digest)[1])



if __name__ == "__main__":
    unittest.main()
