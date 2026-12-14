import sqlite3,unittest
from unittest.mock import patch
from test_rewards import RewardTests
class CompanionTests(unittest.TestCase):
    setUp=RewardTests.setUp
    tearDown=RewardTests.tearDown
    post=RewardTests.post
    code=RewardTests.code
    invite=RewardTests.invite
    activate=RewardTests.activate
    def test_pet_food_and_profile(self):
        with patch('rewards.choose_starter',return_value='pet_kitten'):
            self.activate(self.student,self.invite())
        with sqlite3.connect(self.path) as c:
            c.execute("INSERT INTO learning_xp(student_id,level,source,source_id,amount,earned_at) VALUES(2,'N5','fixture','1',2000,0)")
        for item in ("pet_kitten","pet_biscuit","pet_biscuit","star_fruit","pet_ribbon"):
            self.assertEqual(self.post(self.student,"/learn/shop/"+item+"/buy").status_code,302)
        self.assertEqual(self.student.get("/learn/inventory").status_code,200)
        self.assertEqual(self.student.get("/learn/pets").status_code,200)
        for item in ("pet_biscuit","pet_biscuit","star_fruit"):
            self.assertEqual(self.post(self.student,"/learn/pets/feed/"+item).status_code,302)
        self.assertEqual(self.post(self.student,"/learn/pets/feed/pet_biscuit").status_code,409)
        self.assertEqual(self.post(self.owner,"/learn/pets/feed/star_fruit").status_code,403)
        self.assertIn(b"pet_kitten",self.owner.get("/people/2").data)
        with sqlite3.connect(self.path) as c:
            self.assertEqual(c.execute("SELECT affection FROM pet_progress").fetchone()[0],22)
            self.assertEqual(c.execute("SELECT SUM(quantity) FROM pet_food").fetchone()[0],0)
            self.assertEqual(c.execute("SELECT SUM(amount) FROM xp_spending").fetchone()[0],205)
            self.assertEqual(c.execute("SELECT SUM(amount) FROM learning_xp").fetchone()[0],2000)
        self.assertEqual(self.post(self.owner,"/people/2/delete",confirm="1").status_code,302)
        with sqlite3.connect(self.path) as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM pet_progress").fetchone()[0],0)
            self.assertEqual(c.execute("PRAGMA foreign_key_check").fetchall(),[])

    def test_multiple_pets_independent_food_gear_and_visibility(self):
        with patch('rewards.choose_starter',return_value='pet_kitten'):
            self.activate(self.student,self.invite())
        with sqlite3.connect(self.path) as c:
            c.execute("INSERT INTO learning_xp(student_id,level,source,source_id,amount,earned_at) VALUES(2,'N5','fixture','1',3000,0)")
        for item in ("pet_kitten","pet_dragon","pet_ribbon","pet_biscuit","star_fruit"):
            self.assertEqual(self.post(self.student,"/learn/shop/"+item+"/buy").status_code,302)
        self.assertEqual(self.student.get("/learn/pets").status_code,200)
        self.assertEqual(self.post(self.student,"/learn/pets/feed/pet_biscuit",pet_id="pet_kitten").status_code,302)
        self.assertEqual(self.post(self.student,"/learn/pets/feed/star_fruit",pet_id="pet_dragon").status_code,302)
        self.assertEqual(self.post(self.student,"/learn/pets/pet_dragon/gear",gear="pet_ribbon").status_code,302)
        self.assertEqual(self.post(self.student,"/learn/pets/pet_kitten/gear",gear="pet_ribbon").status_code,302)
        with sqlite3.connect(self.path) as c:
            self.assertEqual(c.execute("SELECT item_id,affection FROM pet_progress ORDER BY item_id").fetchall(),[("pet_dragon",12),("pet_kitten",5)])
            self.assertEqual(c.execute("SELECT item_id,shown,gear_id FROM pet_display ORDER BY item_id").fetchall(),[("pet_dragon",1,None),("pet_kitten",1,"pet_ribbon")])
        self.assertEqual(self.post(self.student,"/learn/shop/pet_kitten/equip",action="remove").status_code,302)
        self.assertIn(b"pet_dragon",self.owner.get("/people/2").data)
        with sqlite3.connect(self.path) as c:
            self.assertEqual(c.execute("SELECT shown FROM pet_display WHERE item_id='pet_kitten'").fetchone()[0],0)
        self.assertEqual(self.post(self.student,"/learn/shop/pet_kitten/equip",action="equip").status_code,302)
        self.assertEqual(self.post(self.student,"/learn/pets/feed/pet_biscuit",pet_id="pet_bunny").status_code,403)
        with sqlite3.connect(self.path) as c:
            self.assertEqual(c.execute("SELECT SUM(shown) FROM pet_display").fetchone()[0],2)
            self.assertEqual(c.execute("SELECT SUM(affection) FROM pet_progress").fetchone()[0],17)

    def test_migration_keeps_ownership_and_visibility(self):
        from rewards import seed
        with patch('rewards.choose_starter',return_value='pet_kitten'):
            self.activate(self.student,self.invite())
        with sqlite3.connect(self.path) as c:
            for pet in ("pet_kitten","pet_dragon"):
                c.execute("INSERT OR IGNORE INTO reward_inventory VALUES(2,?,0)",(pet,))
                c.execute("INSERT INTO pet_progress VALUES(2,?,20) ON CONFLICT(student_id,item_id) DO UPDATE SET affection=20",(pet,))
            c.execute("INSERT INTO reward_inventory VALUES(2,'pet_ribbon',0)")
            c.execute("INSERT INTO avatar_equipped VALUES(2,'Pet','pet_kitten')")
            c.execute("INSERT INTO avatar_equipped VALUES(2,'PetGear','pet_ribbon')")
            seed(c)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM pet_display WHERE shown=1").fetchone()[0],2)
            self.assertEqual(c.execute("SELECT gear_id FROM pet_display WHERE item_id='pet_kitten'").fetchone()[0],"pet_ribbon")
            c.execute("UPDATE pet_display SET shown=0 WHERE item_id='pet_dragon'")
            seed(c)
            self.assertEqual(c.execute("SELECT shown FROM pet_display WHERE item_id='pet_dragon'").fetchone()[0],0)
            self.assertEqual(c.execute("SELECT SUM(affection) FROM pet_progress").fetchone()[0],40)
