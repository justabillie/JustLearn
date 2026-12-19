import sqlite3
import unittest
import test_learning

class CategoryHierarchyTests(unittest.TestCase):
    setUp=test_learning.LearningTests.setUp
    tearDown=test_learning.LearningTests.tearDown
    post=test_learning.LearningTests.post
    code=test_learning.LearningTests.code
    invite=test_learning.LearningTests.invite
    activate=test_learning.LearningTests.activate
    create_content=test_learning.LearningTests.create_content
    publish=test_learning.LearningTests.publish

    def test_categories_contain_items_and_student_visibility(self):
        self.activate(self.student,self.invite())
        self.create_content();self.publish()
        self.post(self.owner,"/learn/courses/1/enroll",student_id=2)
        r=self.post(self.owner,"/learn/courses/1/lessons",title="Kanji",kind="flashcards",category_only="1")
        self.assertEqual(r.status_code,302)
        with sqlite3.connect(self.path) as con:
            self.assertEqual(con.execute("SELECT COUNT(*) FROM decks WHERE lesson_id=26").fetchone()[0],0)
        self.assertNotIn(b"Kanji",self.student.get("/learn/courses/1").data)
        self.assertIn(b"Create lesson",self.owner.get("/learn/lessons/26").data)
        self.post(self.owner,"/learn/lessons/26/decks",title="Lesson 1",category="Kanji")
        self.assertIn(b"Lesson 1",self.owner.get("/learn/lessons/26").data)
        self.post(self.owner,"/learn/decks/2/cards",front="山",back="Mountain")
        self.post(self.owner,"/learn/decks/2/edit",title="Lesson 1",category="Kanji",published="1")
        self.assertIn(b"Kanji",self.student.get("/learn/courses/1").data)
        self.assertIn(b"Lesson 1",self.student.get("/learn/lessons/26").data)
        self.assertEqual(self.post(self.student,"/learn/decks/2/delete").status_code,403)
        self.post(self.owner,"/learn/decks/2/delete")
        self.assertNotIn(b"Lesson 1",self.owner.get("/learn/lessons/26").data)

    def test_tests_and_assignments_are_listed_in_their_categories(self):
        self.activate(self.student,self.invite())
        self.create_content();self.publish()
        self.post(self.owner,"/learn/courses/1/enroll",student_id=2)
        self.post(self.owner,"/learn/courses/1/lessons",title="Tests",kind="tests",category_only="1")
        self.post(self.owner,"/learn/courses/1/lessons",title="Assignments",kind="assignments",category_only="1")
        self.post(self.owner,"/learn/courses/1/exams",title="Quiz",opens="2026-01-01T09:00",lid="26")
        self.post(self.owner,"/learn/courses/1/assignments",title="Homework",instructions="Write",lid="27",audience="all",published="1")
        self.assertIn(b"Quiz",self.owner.get("/learn/lessons/26").data)
        self.assertNotIn(b"Quiz",self.student.get("/learn/lessons/26").data)
        self.assertIn(b"Homework",self.student.get("/learn/lessons/27").data)
