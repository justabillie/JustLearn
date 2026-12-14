import unittest
import sqlite3
import test_learning
from rewards import pet_growth

class RewardTests(unittest.TestCase):
    setUp=test_learning.LearningTests.setUp
    tearDown=test_learning.LearningTests.tearDown
    post=test_learning.LearningTests.post
    code=test_learning.LearningTests.code
    invite=test_learning.LearningTests.invite
    activate=test_learning.LearningTests.activate

    def test_wallet_and_timed_pass(self):
        self.activate(self.student,self.invite())
        with sqlite3.connect(self.path) as c:
            c.execute("INSERT INTO learning_xp(student_id,level,source,source_id,amount,earned_at) VALUES(2,'N5','fixture','1',1000,0)")
            c.execute("INSERT INTO xp_spending(student_id,item_id,amount,spent) VALUES(2,'beret',120,0)")
        self.assertEqual(self.student.get("/learn/shop").status_code,200)
        self.assertEqual(self.post(self.student,"/learn/shop/beret/buy").status_code,404)
        self.post(self.student,"/learn/shop/pet_kitten/buy")
        self.post(self.student,"/learn/shop/pet_kitten/buy")
        self.post(self.student,"/learn/shop/rotate7/buy")
        self.post(self.student,"/learn/shop/rotate7/buy")
        self.assertEqual(self.student.get("/learn/avatar/2").status_code,200)
        self.assertEqual(self.post(self.student,"/learn/shop/crown/equip").status_code,403)
        with sqlite3.connect(self.path) as c:
            from rewards import spent_xp
            self.assertEqual(spent_xp(c,2),700)
            self.assertEqual(c.execute("SELECT SUM(amount) FROM learning_xp").fetchone()[0],1000)
            self.assertEqual(c.execute("SELECT SUM(amount) FROM xp_spending").fetchone()[0],820)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM reward_inventory").fetchone()[0],1)
        self.assertEqual(self.student.get("/learn/notifications").status_code,200)

    def test_starter_free_once_and_legacy_appearance_retired(self):
        self.activate(self.student,self.invite())
        self.assertEqual(self.student.get("/learn/avatar/customize").status_code,302)
        self.assertEqual(self.post(self.student,"/learn/pets/adopt/pet_dragon").status_code,404)
        self.assertEqual(self.post(self.student,"/learn/pets/adopt/pet_kitten").status_code,302)
        self.assertEqual(self.post(self.student,"/learn/pets/adopt/pet_corgi").status_code,302)
        self.assertEqual(self.post(self.owner,"/learn/pets/adopt/pet_bunny").status_code,403)
        with sqlite3.connect(self.path) as c:
            self.assertEqual(c.execute("SELECT item_id FROM reward_inventory").fetchall(),[("pet_kitten",)])
            self.assertEqual(c.execute("SELECT COUNT(*) FROM xp_spending").fetchone()[0],0)
        self.assertIn(b"Baby",self.student.get("/learn/pets").data)
        self.assertIn(b"pet_kitten",self.student.get("/learn/avatar/2").data)
        self.assertNotIn(b'Appearance</span>',self.student.get("/learn/avatar/2").data)

    def test_theme_cookie_precedes_css(self):
        self.student.set_cookie("jl_theme","light")
        response=self.student.get("/login").get_data(as_text=True)
        self.assertIn('data-theme="light"',response)
        self.assertLess(response.index("theme.js"),response.index("style.css"))

    def test_growth_uses_elapsed_age_and_bounded_care(self):
        birth=100000
        for days,stage in [(0,0),(3,1),(10,2),(21,3),(45,4),(100,4)]:
            self.assertEqual(pet_growth(birth,0,birth+days*86400)["growth"],stage)
        self.assertEqual(pet_growth(birth,100000,birth)["growth"],1)
        self.assertEqual(pet_growth(birth,0,birth+10*86400)["age_days"],10)
        self.assertEqual(pet_growth(birth,0,birth-1)["age_days"],0)
