import unittest
import sqlite3
from unittest.mock import patch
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
        self.post(self.student,"/learn/shop/pet_puppy/buy")
        self.post(self.student,"/learn/shop/pet_puppy/buy")
        self.post(self.student,"/learn/shop/rotate7/buy")
        self.post(self.student,"/learn/shop/rotate7/buy")
        self.assertEqual(self.student.get("/learn/avatar/2").status_code,200)
        self.assertEqual(self.post(self.student,"/learn/shop/crown/equip").status_code,403)
        with sqlite3.connect(self.path) as c:
            from rewards import spent_xp
            self.assertEqual(spent_xp(c,2),730)
            self.assertEqual(c.execute("SELECT SUM(amount) FROM learning_xp").fetchone()[0],1000)
            self.assertEqual(c.execute("SELECT SUM(amount) FROM xp_spending").fetchone()[0],850)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM reward_inventory").fetchone()[0],2)
        self.assertEqual(self.student.get("/learn/notifications").status_code,200)

    def test_random_starter_on_activation_no_xp_and_idempotent(self):
        with patch("rewards.choose_starter",return_value="pet_corgi") as choose:
            self.activate(self.student,self.invite())
            choose.assert_called_once_with(("pet_kitten","pet_corgi","pet_bunny"))
        self.assertEqual(self.student.get("/learn/avatar/customize").status_code,302)
        for path in ("/","/learn/shop","/learn/pets","/learn/avatar/2"):
            self.assertIn(b"pet_corgi",self.student.get(path).data)
        with sqlite3.connect(self.path) as c:
            from rewards import seed
            seed(c);seed(c)
            self.assertEqual(c.execute("SELECT item_id FROM reward_inventory").fetchall(),[("pet_corgi",)])
            self.assertEqual(c.execute("SELECT COUNT(*) FROM xp_spending").fetchone()[0],0)
            self.assertEqual(c.execute("SELECT shown FROM pet_display").fetchone()[0],1)
        self.assertIn(b"Baby",self.student.get("/learn/pets").data)
        self.assertNotIn(b'Appearance</span>',self.student.get("/learn/avatar/2").data)

    def test_backfill_existing_student_without_pet(self):
        self.activate(self.student,self.invite())
        with sqlite3.connect(self.path) as c:
            for table in ("pet_progress","pet_display","reward_inventory"):
                c.execute("DELETE FROM "+table+" WHERE student_id=2")
        with patch("rewards.choose_starter",return_value="pet_bunny"):
            response=self.student.get("/learn/shop")
        self.assertIn(b"pet_bunny",response.data)
        with sqlite3.connect(self.path) as c:
            self.assertEqual(c.execute("SELECT item_id FROM reward_inventory").fetchall(),[("pet_bunny",)])
            self.assertEqual(c.execute("SELECT COUNT(*) FROM xp_spending").fetchone()[0],0)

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
