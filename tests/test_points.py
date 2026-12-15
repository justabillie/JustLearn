from datetime import date,timedelta
import unittest
from points import calculate
class PointTests(unittest.TestCase):
    def test_one_penalty_per_gap_and_floor(self):
        d=date(2026,1,1)
        days=[d,d+timedelta(days=4)]
        earned={d:6,d+timedelta(days=4):15}
        self.assertEqual(calculate(days,earned,d,d+timedelta(days=3))["points"],0)
        self.assertEqual(calculate(days,earned,d,d+timedelta(days=4))["points"],15)
        self.assertEqual(calculate(days,earned,d,d+timedelta(days=7))["points"],5)
    def test_no_retroactive_penalties(self):
        d=date(2026,1,1)
        self.assertEqual(calculate([d],{d:20},d+timedelta(days=5),d+timedelta(days=10))["points"],20)
