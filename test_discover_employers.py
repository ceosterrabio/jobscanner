import json
import unittest
from unittest.mock import patch

from discover_employers import company_key, regional_biotech_names, sector, verify
from filters import possible_commute


class EmployerDiscoveryTests(unittest.TestCase):
    def test_directory_matches_without_sector_words(self):
        regional = {company_key('Kailera Therapeutics, Inc.')}
        self.assertEqual(sector('Kailera Therapeutics', regional), 'bio')
        self.assertEqual(sector('GenScript', {company_key('GenScript')}), 'bio')
        self.assertIsNone(sector('GuidePoint Security', regional))
        self.assertIsNone(sector('Financial Times', regional))
        self.assertNotEqual(company_key('Example Therapeutics'), company_key('Example'))

    def test_finance_roster_handles_names_without_industry_words(self):
        names = {company_key("Man Group"), company_key("Aksia")}
        self.assertEqual(sector("Man Group", set(), names), "finance")
        self.assertEqual(sector("Aksia LLC", set(), names), "finance")
        self.assertIsNone(sector("Unrelated Software", set(), names))
        record = {"board_slug": "mangroup"}
        data = {"jobs": [{"company_name": "Man Group", "location": {"name": "New York"}}]}
        with patch("discover_employers.download", return_value=json.dumps(data).encode()):
            self.assertEqual(verify(record, set(), names), ("mangroup", "Man Group", False))
        data["jobs"][0]["location"]["name"] = "London, UK"
        with patch("discover_employers.download", return_value=json.dumps(data).encode()):
            self.assertIsNone(verify(record, set(), names))

    def test_suburban_locations_are_candidates(self):
        for location in ['Mansfield, MA', 'Watertown, MA', 'Waltham, MA',
                         'Manchester, NH', 'Piscataway, NJ', 'Princeton, NJ',
                         'Worcester, MA', 'Providence, RI']:
            self.assertTrue(possible_commute(location), location)
        self.assertFalse(possible_commute('San Diego, CA'))

    def test_directory_and_live_employer_must_both_match(self):
        names = {company_key('GenScript')}
        record = {'board_slug': 'genscript'}
        data = {'jobs': [{'company_name': 'GenScript', 'location': {'name': 'Piscataway, NJ'}}]}
        with patch('discover_employers.download', return_value=json.dumps(data).encode()):
            self.assertEqual(verify(record, names), ('genscript', 'GenScript', True))
        data['jobs'][0]['company_name'] = 'Unrelated Software'
        with patch('discover_employers.download', return_value=json.dumps(data).encode()):
            self.assertIsNone(verify(record, names))

    def test_regional_directory_filters_location(self):
        page = b'''<td class="company"><a>GenScript, Inc.</a></td>
<td class="location">NJ - Piscataway</td>
<td class="company">Far Company</td><td class="location">CA - San Diego</td>'''
        with patch('discover_employers.download', return_value=page):
            self.assertEqual(regional_biotech_names(), {company_key('GenScript')})
