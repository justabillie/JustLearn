import unittest,sqlite3,json
from datetime import datetime,timedelta
from practice import ZONE
import test_auth

class FlexibleTests(unittest.TestCase):
    setUp=test_auth.AuthTests.setUp
    tearDown=test_auth.AuthTests.tearDown
    post=test_auth.AuthTests.post
    code=test_auth.AuthTests.code
    invite=test_auth.AuthTests.invite
    activate=test_auth.AuthTests.activate

    def test_categories_and_random_manual_test(self):
        self.activate(self.student,self.invite())
        self.post(self.owner,"/learn/courses",title="Japanese",level="N5")
        with sqlite3.connect(self.path) as con:
            self.assertEqual(con.execute("SELECT COUNT(*) FROM lessons").fetchone()[0],0)
        self.post(self.owner,"/learn/courses/1/lessons",title="Vocabulary",kind="flashcards",revision="0")
        self.post(self.owner,"/learn/courses/1/lessons",title="Quizzes",kind="tests")
        self.assertEqual(self.owner.get("/learn/courses/1").status_code,200)
        self.assertEqual(self.owner.get("/learn/lessons/1").status_code,200)
        self.assertEqual(self.owner.get("/learn/assessments?cid=1&lid=2").status_code,200)
        self.post(self.owner,"/learn/courses/1/edit",title="Japanese",published="1")
        self.post(self.owner,"/learn/courses/1/enroll",student_id=2)
        fields=dict(title="Quiz",lid=2,opens=(datetime.now(ZONE)-timedelta(minutes=2)).strftime("%Y-%m-%dT%H:%M"),minutes=10,max_attempts=2,pass_mark=50,draw_count=2,manual="1")
        self.post(self.owner,"/learn/courses/1/exams",**fields)
        for i in range(4):
            self.post(self.owner,"/learn/exams/1/questions",prompt="Question "+str(i),options="A\nB\nC",correct=1)
        self.post(self.owner,"/learn/exams/1/edit",**fields,published="1")
        self.post(self.student,"/learn/exams/1/start")
        with sqlite3.connect(self.path) as con:
            items=json.loads(con.execute("SELECT snapshot FROM attempts").fetchone()[0])
            self.assertEqual(len({q["qid"] for q in items}),2)
        self.post(self.student,"/learn/attempts/1",index=0,selected=items[0]["correct"],action="submit")
        self.assertIn(b"Awaiting teacher correction",self.student.get("/learn/attempts/1").data)
        self.assertEqual(self.owner.get("/learn/attempts/1/review").status_code,200)
        self.post(self.owner,"/learn/attempts/1/review",score=2,feedback="Good")
        self.assertIn(b"Passed",self.student.get("/learn/attempts/1").data)
        self.post(self.student,"/learn/exams/1/start")
        with sqlite3.connect(self.path) as con:
            self.assertEqual(con.execute("SELECT COUNT(*) FROM attempts").fetchone()[0],1)
    def test_teacher_avatar_scope(self):
        self.activate(self.student,self.invite())
        self.assertEqual(self.owner.get("/learn/avatar/2").status_code,302)
        self.assertEqual(self.owner.get("/learn/reward-admin").status_code,302)
        self.assertEqual(self.student.get("/learn/reward-admin").status_code,403)

    def test_revision_disabled_category_excluded(self):
        self.activate(self.student,self.invite())
        self.post(self.owner,"/learn/courses",title="Japanese",level="N5")
        self.post(self.owner,"/learn/courses/1/lessons",title="Vocabulary",kind="flashcards",revision="1")
        self.post(self.owner,"/learn/courses/1/lessons",title="Notes",kind="flashcards",revision="0")
        self.post(self.owner,"/learn/courses/1/edit",title="Japanese",published="1")
        self.post(self.owner,"/learn/courses/1/enroll",student_id=2)
        for i in (1,2):
            self.post(self.owner,f"/learn/lessons/{i}/decks",title="Set",category="Custom")
            self.post(self.owner,f"/learn/decks/{i}/cards",front="a",back="b")
            self.post(self.owner,f"/learn/decks/{i}/edit",title="Set",category="Custom",published="1")
            self.post(self.student,f"/learn/decks/{i}/practice",filter="all")
            self.post(self.student,f"/learn/practice/{i}/answer",item_id=i,known=1)
        self.assertNotIn(b"Vocabulary revision",self.student.get("/learn/notifications").data)
        # Study reminders start on the next local date, not on the study day.
        with sqlite3.connect(self.path) as con:
            con.execute("UPDATE studied_decks SET studied_at=studied_at-86400")
            con.execute("UPDATE card_progress SET reviewed_at=reviewed_at-86400")
        self.post(self.student,"/learn/review/N5/settings",target=30,reminder="1",reminder_time="00:00")
        self.assertIn(b"Vocabulary revision",self.student.get("/learn/notifications").data)
        self.assertNotIn(b"Notes revision",self.student.get("/learn/notifications").data)
        self.post(self.student,"/learn/review/N5/start")
        with sqlite3.connect(self.path) as con:
            self.assertEqual(con.execute("SELECT deck_id FROM practice_items WHERE session_id=3").fetchall(),[(1,)])
