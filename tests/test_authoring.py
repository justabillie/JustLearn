import sqlite3
import unittest
import test_learning
from werkzeug.datastructures import MultiDict

class AuthoringTests(unittest.TestCase):
    setUp=test_learning.LearningTests.setUp
    tearDown=test_learning.LearningTests.tearDown
    post=test_learning.LearningTests.post
    code=test_learning.LearningTests.code
    invite=test_learning.LearningTests.invite
    activate=test_learning.LearningTests.activate
    create_content=test_learning.LearningTests.create_content
    publish=test_learning.LearningTests.publish

    def test_lesson_and_test_builder(self):
        self.create_content()
        for path in ("/learn/courses/new","/learn/courses/1/settings","/learn/courses/1/lessons/new",
                     "/learn/lessons/1/settings","/learn/courses/1/enrollment"):
            self.assertEqual(self.owner.get(path).status_code,200,path)
        r=self.post(self.owner,"/learn/courses/1/lessons",title="Quiz lesson",kind="tests",direct="1")
        self.assertIn("/tests/new",r.location)
        self.assertEqual(self.owner.get(r.location).status_code,200)
        r=self.post(self.owner,"/learn/courses/1/exams",title="Quiz",opens="2026-01-01T09:00",
                    minutes="15",max_attempts="2",pass_mark="70",lid="26",builder="1")
        self.assertIn("/questions/new",r.location)
        self.assertEqual(self.owner.get(r.location).status_code,200)
        with self.owner.session_transaction() as session: csrf=session["csrf"]
        form=MultiDict([("csrf",csrf),("builder","1"),("kind","mcq"),("prompt","Pick one"),
                        ("choice","Alpha"),("choice","Beta"),("correct_choice","1")])
        self.assertEqual(self.owner.post("/learn/exams/1/questions",data=form).status_code,302)
        self.assertEqual(self.post(self.owner,"/learn/exams/1/publish").status_code,302)
        with sqlite3.connect(self.path) as con:
            self.assertEqual(con.execute("SELECT correct FROM questions").fetchone()[0],1)
            self.assertEqual(con.execute("SELECT published FROM exams").fetchone()[0],1)

    def test_assignment_and_flashcards(self):
        self.create_content()
        r=self.post(self.owner,"/learn/courses/1/lessons",title="Homework",kind="assignments",direct="1")
        self.assertIn("/assignments/new",r.location)
        self.assertEqual(self.owner.get(r.location).status_code,200)
        r=self.post(self.owner,"/learn/courses/1/assignments",title="Write",instructions="Write a sentence",
                    lid="26",builder="1",audience="all")
        self.assertIn("/assignments/1",r.location)
        self.assertEqual(self.owner.get("/learn/assignments/1/settings").status_code,200)
        r=self.post(self.owner,"/learn/courses/1/lessons",title="Words",kind="flashcards",direct="1",revision="1")
        self.assertEqual(r.status_code,302)
        self.assertEqual(self.owner.get(r.location).status_code,200)
        self.assertEqual(self.owner.get("/learn/decks/2/cards/new").status_code,200)

    def test_lecture_and_account_sections(self):
        self.create_content()
        r=self.post(self.owner,"/learn/courses/1/lessons",title="Reading",kind="lecture",direct="1")
        self.assertIn("/lectures/1",r.location)
        self.assertEqual(self.owner.get(r.location).status_code,200)
        self.assertEqual(self.owner.get("/learn/lectures/1/blocks/new?kind=mcq").status_code,200)
        self.assertIn(b"Add notes or question",self.owner.get("/learn/lectures/1").data)
        self.assertIn(b"Delete category",self.owner.get("/learn/lessons/26").data)
        for path in ("/account","/account/settings/password","/account/settings/appearance"):
            self.assertEqual(self.owner.get(path).status_code,200,path)
        self.assertEqual(self.owner.get("/account/settings/username").status_code,403)
