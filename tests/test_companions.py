"""Legacy companion records survive retirement; no new grants or mutations."""
import sqlite3
import unittest
import test_learning
from rewards import seed

class CompanionTests(unittest.TestCase):
    setUp=test_learning.LearningTests.setUp
    tearDown=test_learning.LearningTests.tearDown
    post=test_learning.LearningTests.post
    code=test_learning.LearningTests.code
    invite=test_learning.LearningTests.invite
    activate=test_learning.LearningTests.activate

    def test_migration_preserves_legacy_records(self):
        self.activate(self.student,self.invite())
        with sqlite3.connect(self.path) as c:
            c.execute("INSERT INTO reward_inventory VALUES(2,'pet_kitten',0)")
            c.execute("INSERT INTO pet_progress VALUES(2,'pet_kitten',20)")
            seed(c)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM pet_display").fetchone()[0],1)
            c.execute("UPDATE pet_display SET shown=0")
            seed(c)
            self.assertEqual(c.execute("SELECT shown FROM pet_display").fetchone()[0],0)
            self.assertEqual(c.execute("SELECT affection FROM pet_progress").fetchone()[0],20)
        self.assertEqual(self.post(self.student,"/learn/pets/feed/pet_biscuit").status_code,410)
        self.assertEqual(self.post(self.owner,"/learn/pets/feed/pet_biscuit").status_code,403)
        self.assertEqual(self.post(self.owner,"/people/2/delete",confirm="1").status_code,302)
        with sqlite3.connect(self.path) as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM pet_progress").fetchone()[0],0)
            self.assertEqual(c.execute("PRAGMA foreign_key_check").fetchall(),[])
