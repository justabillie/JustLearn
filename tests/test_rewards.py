import unittest
import sqlite3
from datetime import date,datetime
import test_learning
from points import ZONE
from rewards import badges_for

class RewardTests(unittest.TestCase):
    setUp=test_learning.LearningTests.setUp
    tearDown=test_learning.LearningTests.tearDown
    post=test_learning.LearningTests.post
    code=test_learning.LearningTests.code
    invite=test_learning.LearningTests.invite
    activate=test_learning.LearningTests.activate

    def test_retirement_preserves_existing_xp_and_inventory(self):
        self.activate(self.student,self.invite())
        with sqlite3.connect(self.path) as c:
            c.execute("INSERT INTO learning_xp(student_id,level,source,source_id,amount,earned_at) VALUES(2,'N5','fixture','1',1000,0)")
            c.execute("INSERT INTO reward_inventory VALUES(2,'pet_kitten',0)")
            c.execute("INSERT INTO xp_spending(student_id,item_id,amount,spent) VALUES(2,'pet_kitten',300,0)")
        for path in ("/learn/shop","/learn/pets","/learn/inventory","/learn/avatar/customize","/learn/avatar/2"):
            r=self.student.get(path)
            self.assertEqual(r.status_code,302)
            self.assertEqual(r.location,"/me")
        for path in ("/learn/shop/pet_kitten/buy","/learn/shop/pet_kitten/equip","/learn/pets/feed/pet_biscuit","/learn/pets/pet_kitten/gear","/learn/avatar/customize"):
            self.assertEqual(self.post(self.student,path).status_code,410)
        for path in ("/","/me","/learn/notifications"):
            data=self.student.get(path).data
            self.assertNotIn(b'chibi.js',data)
            self.assertNotIn(b'data-equipped',data)
        self.assertIn(b'<strong>1000</strong><small>XP</small>',self.student.get("/me").data)
        self.assertIn(b'1000',self.student.get("/").data)
        with sqlite3.connect(self.path) as c:
            self.assertEqual(c.execute("SELECT SUM(amount) FROM learning_xp").fetchone()[0],1000)
            self.assertEqual(c.execute("SELECT SUM(amount) FROM xp_spending").fetchone()[0],300)
            self.assertEqual(c.execute("SELECT item_id FROM reward_inventory").fetchall(),[("pet_kitten",)])

    def test_new_students_no_personal_companion(self):
        self.activate(self.student,self.invite())
        self.student.get("/")
        self.app.test_cli_runner().invoke(args=["init-db"])
        with sqlite3.connect(self.path) as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM reward_inventory").fetchone()[0],0)
        self.assertIn(b'study-mascot.svg',self.student.get("/").data)
        self.assertNotIn(b'data-equipped',self.owner.get("/people/2").data)

    def test_theme_cookie_precedes_css(self):
        self.student.set_cookie("jl_theme","light")
        response=self.student.get("/login").get_data(as_text=True)
        self.assertIn('data-theme="light"',response)
        self.assertLess(response.index("theme.js"),response.index("style.css"))

    def test_weekly_top_badge_appears_on_student_and_teacher_profiles(self):
        self.activate(self.student,self.invite())
        def stamp(day):
            return int(datetime.combine(day,datetime.min.time(),ZONE).timestamp())
        rows=[
            ("baseline",date(2026,11,23),10),
            ("previous",date(2026,11,30),10),
            ("current",date(2026,12,7),20),
        ]
        with sqlite3.connect(self.path) as con:
            for source,day,xp in rows:
                con.execute("INSERT INTO learning_xp(student_id,level,source,source_id,amount,earned_at) VALUES(2,'N5','weekly_test',?,?,?)",(source,xp,stamp(day)))
        with self.app.app_context():
            from app import db
            self.assertIn("Weekly Top 1 · 07 Dec 2026",badges_for(db(),2))
        self.assertIn(b"Weekly Top 1",self.student.get("/me").data)
        self.assertIn(b"Weekly Top 1",self.owner.get("/people/2").data)
