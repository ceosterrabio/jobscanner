import unittest
from unittest.mock import patch
from lonza import jobs
from scanner import fresh

class LonzaTests(unittest.TestCase):
    def test_pagination_dedup_and_no_invented_time(self):
        old={'title':'QC Analyst', 'externalPath':'/job/Portsmouth/Analyst_1', 'locationsText':'US - Portsmouth, NH', 'postedOn':'Posted 30+ Days Ago'}
        today=dict(old, externalPath='/job/Portsmouth/Analyst_2', postedOn='Posted Today')
        replies=[{'total':2,'jobPostings':[old]}, {'total':0,'jobPostings':[today]},
                 {'jobPostingInfo':{'title':'QC Analyst','startDate':'2026-11-28','location':'US - Portsmouth, NH'}},
                 {'total':1,'jobPostings':[old]}, {'total':0,'jobPostings':[]}]
        with patch('lonza.read',side_effect=replies) as read:
            rows=jobs()
        self.assertEqual(len(rows),2)
        self.assertEqual(read.call_args_list[1].args[1]['offset'],1)
        self.assertIsNone(rows[0]['first_published'])
        self.assertEqual(rows[1]['first_published'],'2026-11-28')
        self.assertFalse(fresh(rows[1]['first_published']))

    def test_incomplete_page_fails(self):
        with patch('lonza.read',return_value={'total':1,'jobPostings':[]}):
            with self.assertRaises(ValueError): jobs()
