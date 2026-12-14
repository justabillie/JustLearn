import unittest
import sqlite3
import json
from datetime import datetime,timedelta
from practice import ZONE
import test_learning

class AssessmentTests(unittest.TestCase):
    setUp=test_learning.LearningTests.setUp
    tearDown=test_learning.LearningTests.tearDown
    post=test_learning.LearningTests.post
    code=test_learning.LearningTests.code
    invite=test_learning.LearningTests.invite
    activate=test_learning.LearningTests.activate
    create_content=test_learning.LearningTests.create_content
    publish=test_learning.LearningTests.publish

    def setup_course(self):
        self.activate(self.student,self.invite())
        self.create_content();self.publish()
        self.post(self.owner,"/learn/courses/1/enroll",student_id=2)

    def test_attempt_snapshot_scoring_and_limit(self):
        self.setup_course()
        fields=dict(title="Quiz",opens=(datetime.now(ZONE)-timedelta(minutes=2)).strftime("%Y-%m-%dT%H:%M"),minutes=15,max_attempts=1,pass_mark=70,required="1",retake="1")
        self.assertEqual(self.post(self.owner,"/learn/courses/1/exams",**fields).status_code,302)
        self.post(self.owner,"/learn/exams/1/questions",prompt="Read 学",options="がく\nひと\nねこ",correct=1)
        self.post(self.owner,"/learn/exams/1/edit",**fields,published="1")
        self.assertEqual(self.post(self.student,"/learn/exams/1/start").status_code,302)
        self.post(self.student,"/learn/exams/1/start")
        with sqlite3.connect(self.path) as c:
            snapshot=json.loads(c.execute("SELECT snapshot FROM attempts WHERE id=1").fetchone()[0])
            self.assertEqual(c.execute("SELECT COUNT(*) FROM attempts").fetchone()[0],1)
        self.assertEqual(self.student.get("/learn/attempts/1").status_code,200)
        self.post(self.student,"/learn/attempts/1",index=0,selected=snapshot[0]["correct"],action="submit")
        self.assertIn(b"Passed",self.student.get("/learn/attempts/1").data)
        self.post(self.student,"/learn/exams/1/start")
        with sqlite3.connect(self.path) as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM attempts").fetchone()[0],1)
            self.assertEqual(c.execute("SELECT SUM(amount) FROM learning_xp").fetchone()[0],50)

    def test_assignment_review(self):
        self.setup_course()
        self.post(self.owner,"/learn/courses/1/assignments",title="Write",instructions="Write a sentence",published="1",required="1")
        self.post(self.student,"/learn/assignments/1/submit",answer="こんにちは")
        self.post(self.student,"/learn/assignments/1/submit",answer="Duplicate")
        self.assertEqual(self.student.get("/learn/assignments/1").status_code,200)
        self.post(self.owner,"/learn/submissions/1/review",status="accepted",feedback="Good")
        self.post(self.owner,"/learn/submissions/1/review",status="accepted",feedback="Again")
        with sqlite3.connect(self.path) as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM submissions").fetchone()[0],1)
            self.assertEqual(c.execute("SELECT SUM(amount) FROM learning_xp").fetchone()[0],30)
