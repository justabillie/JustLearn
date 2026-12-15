import unittest
import sqlite3
import test_learning

class PracticeTests(unittest.TestCase):
    setUp=test_learning.LearningTests.setUp
    tearDown=test_learning.LearningTests.tearDown
    post=test_learning.LearningTests.post
    code=test_learning.LearningTests.code
    invite=test_learning.LearningTests.invite
    activate=test_learning.LearningTests.activate
    create_content=test_learning.LearningTests.create_content
    publish=test_learning.LearningTests.publish

    def test_study_revision_and_xp_idempotent(self):
        self.activate(self.student,self.invite())
        self.create_content();self.publish()
        self.post(self.owner,"/learn/courses/1/enroll",student_id=2)
        r=self.post(self.student,"/learn/decks/1/practice",filter="all")
        self.assertEqual(r.status_code,302)
        self.assertIn("学校",self.student.get(r.location).get_data(as_text=True))
        self.post(self.student,"/learn/practice/1/answer",item_id=1,known=1)
        self.post(self.student,"/learn/practice/1/answer",item_id=1,known=1)
        self.assertIn(b"Session complete",self.student.get("/learn/practice/1").data)
        self.assertEqual(self.post(self.student,"/learn/review/N5/start").status_code,302)
        self.post(self.student,"/learn/practice/2/answer",item_id=2,known=0)
        self.post(self.student,"/learn/practice/2/answer",item_id=2,known=0)
        self.post(self.student,"/learn/review/N5/start")
        self.assertIn(b"22 XP",self.student.get("/learn/leaderboard").data)
        self.assertIn(b"1 day streak",self.student.get("/learn/review").data)
        self.assertIn(b"Words",self.owner.get("/learn/activity/2").data)
        self.assertEqual(self.student.get("/learn/activity/2").status_code,403)
        with sqlite3.connect(self.path) as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM practice_sessions").fetchone()[0],2)
            self.assertEqual(c.execute("SELECT known FROM card_progress").fetchone()[0],0)

    def test_individual_settings_and_revoked_enrollment(self):
        self.activate(self.student,self.invite())
        self.create_content();self.publish()
        self.post(self.owner,"/learn/courses/1/enroll",student_id=2)
        self.post(self.student,"/learn/review/N5/settings",target=12,reminder="1",reminder_time="09:00")
        self.assertEqual(self.post(self.student,"/learn/review/N4/settings",target=20,reminder_time="09:00").status_code,403)
        self.post(self.student,"/learn/decks/1/practice",filter="all")
        self.post(self.owner,"/learn/courses/1/enroll",student_id=2,action="remove")
        self.assertEqual(self.student.get("/learn/practice/1").status_code,403)

    def test_card_navigation_is_read_only_and_out_of_order_rating(self):
        self.activate(self.student,self.invite())
        self.create_content();self.publish()
        self.post(self.owner,"/learn/courses/1/enroll",student_id=2)
        with sqlite3.connect(self.path) as c:
            c.execute("INSERT INTO cards(id,deck_id,front,back) VALUES(2,1,'山','mountain')")
            c.execute("INSERT INTO cards(id,deck_id,front,back) VALUES(3,1,'川','river')")
        self.post(self.student,"/learn/decks/1/practice",filter="all")
        self.assertIn(b"Next card",self.student.get("/learn/practice/1").data)
        self.assertIn("山",self.student.get("/learn/practice/1?item=2").get_data(as_text=True))
        with sqlite3.connect(self.path) as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM learning_xp").fetchone()[0],0)
        self.post(self.student,"/learn/practice/1/answer",item_id=2,known=1)
        self.assertIn(b"Saved",self.student.get("/learn/practice/1?item=2").data)
        self.post(self.student,"/learn/practice/1/answer",item_id=2,known=0)
        self.post(self.student,"/learn/practice/1/shuffle")
        with sqlite3.connect(self.path) as c:
            self.assertEqual(c.execute("SELECT answer FROM practice_items WHERE id=2").fetchone()[0],1)
            self.assertEqual(c.execute("SELECT COUNT(DISTINCT position) FROM practice_items").fetchone()[0],3)
            self.assertEqual(c.execute("SELECT SUM(amount) FROM learning_xp").fetchone()[0],2)
        self.post(self.student,"/learn/practice/1/answer",item_id=3,known=0)
        self.post(self.student,"/learn/practice/1/answer",item_id=1,known=1)
        self.assertIn(b"Session complete",self.student.get("/learn/practice/1").data)
        self.assertIn(b"Saved",self.student.get("/learn/practice/1?item=1").data)
        self.assertIn(b"Rank",self.student.get("/").data)
