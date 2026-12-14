import sqlite3,unittest
from test_rewards import RewardTests
class CompanionTests(unittest.TestCase):
    setUp=RewardTests.setUp
    tearDown=RewardTests.tearDown
    post=RewardTests.post
    code=RewardTests.code
    invite=RewardTests.invite
    activate=RewardTests.activate
    def test_pet_food_and_profile(self):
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
            self.assertEqual(c.execute("SELECT SUM(amount) FROM xp_spending").fetchone()[0],555)
            self.assertEqual(c.execute("SELECT SUM(amount) FROM learning_xp").fetchone()[0],2000)
        self.assertEqual(self.post(self.owner,"/people/2/delete",confirm="1").status_code,302)
        with sqlite3.connect(self.path) as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM pet_progress").fetchone()[0],0)
            self.assertEqual(c.execute("PRAGMA foreign_key_check").fetchall(),[])
