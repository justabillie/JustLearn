from datetime import date,datetime,timedelta
import sqlite3
import unittest
from points import calculate,weekly_top_badges,ZONE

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

    def test_weekly_badges_require_top_three_positive_xp_and_week_over_week_growth(self):
        con=sqlite3.connect(":memory:")
        con.row_factory=sqlite3.Row
        con.executescript("""
            CREATE TABLE users(id INTEGER PRIMARY KEY,role TEXT,username TEXT);
            CREATE TABLE archived_students(user_id INTEGER PRIMARY KEY);
            CREATE TABLE learning_xp(student_id INTEGER,amount INTEGER,earned_at INTEGER);
        """)
        con.executemany("INSERT INTO users VALUES(?,'student',?)",[(i,"student"+str(i)) for i in range(1,7)])
        def stamp(day):
            return int(datetime.combine(day,datetime.min.time(),ZONE).timestamp())
        baseline=date(2026,11,23)
        previous=date(2026,11,30)
        current=date(2026,12,7)
        # Two stable weeks establish a baseline; the following week tests growth.
        prior=[(1,100,baseline+timedelta(days=1)),(2,80,baseline+timedelta(days=1)),(3,50,baseline+timedelta(days=1))]
        old=[(1,100,previous+timedelta(days=1)),(2,80,previous+timedelta(days=1)),(3,50,previous+timedelta(days=1))]
        # Current completed week: #1 unchanged, #3 improves, #2 declines.
        # #4 improves but is outside the top three; #5 earns zero.
        new=[(1,100,current+timedelta(days=1)),(2,60,current+timedelta(days=1)),
             (3,70,current+timedelta(days=1)),(4,40,current+timedelta(days=1))]
        # Current, unfinished week must not be awarded early.
        unfinished=[(6,500,date(2026,12,15))]
        for student,xp,day in prior+old+new+unfinished:
            con.execute("INSERT INTO learning_xp VALUES(?,?,?)",(student,xp,stamp(day)))
        asof=date(2026,12,16)
        self.assertEqual(weekly_top_badges(con,3,asof),["Weekly Top 3 · 23 Nov 2026","Weekly Top 2 · 07 Dec 2026"])
        self.assertEqual(weekly_top_badges(con,1,asof),["Weekly Top 1 · 23 Nov 2026"])
        self.assertEqual(weekly_top_badges(con,2,asof),["Weekly Top 2 · 23 Nov 2026"])
        self.assertEqual(weekly_top_badges(con,4,asof),[])
        self.assertEqual(weekly_top_badges(con,5,asof),[])
        self.assertEqual(weekly_top_badges(con,6,asof),[])
        con.close()
