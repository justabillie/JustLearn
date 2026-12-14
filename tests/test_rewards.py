import unittest
import sqlite3
import test_learning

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
        self.assertEqual(self.student.get("/learn/shop").status_code,200)
        self.post(self.student,"/learn/shop/beret/buy")
        self.post(self.student,"/learn/shop/beret/buy")
        self.post(self.student,"/learn/shop/rotate7/buy")
        self.post(self.student,"/learn/shop/rotate7/buy")
        self.assertEqual(self.student.get("/learn/avatar/2").status_code,200)
        self.assertEqual(self.post(self.student,"/learn/shop/crown/equip").status_code,403)
        with sqlite3.connect(self.path) as c:
            self.assertEqual(c.execute("SELECT SUM(amount) FROM learning_xp").fetchone()[0],1000)
            self.assertEqual(c.execute("SELECT SUM(amount) FROM xp_spending").fetchone()[0],470)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM reward_inventory").fetchone()[0],1)
        self.assertEqual(self.student.get("/learn/notifications").status_code,200)
