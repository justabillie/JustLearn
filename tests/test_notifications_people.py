import sqlite3
import unittest
import test_learning
from app import now

class NotificationsPeopleTests(unittest.TestCase):
    setUp=test_learning.LearningTests.setUp
    tearDown=test_learning.LearningTests.tearDown
    post=test_learning.LearningTests.post
    code=test_learning.LearningTests.code
    invite=test_learning.LearningTests.invite
    activate=test_learning.LearningTests.activate
    create_content=test_learning.LearningTests.create_content
    publish=test_learning.LearningTests.publish

    def test_expired_invitation_in_directory_and_filter(self):
        self.invite()
        with sqlite3.connect(self.path) as con:
            con.execute("UPDATE invitations SET expires_at=? WHERE user_id=2",(now()-1,))
        page=self.owner.get("/people").get_data(as_text=True)
        self.assertIn('data-status="expired"',page)
        self.assertIn('value="expired"',page)
        self.assertIn("Expired",page)
        self.assertIn(b"Expired",self.owner.get("/people/2").data)

    def test_teacher_notifications_and_read_all(self):
        self.activate(self.student,self.invite())
        self.create_content();self.publish()
        self.post(self.owner,"/learn/courses/1/enroll",student_id=2)
        with sqlite3.connect(self.path) as con:
            con.execute("INSERT INTO assignments(id,course_id,title,instructions,published) VALUES(1,1,'Homework','Write',1)")
            con.execute("INSERT INTO submissions(assignment_id,student_id,text,submitted) VALUES(1,2,'Answer',?)",(now(),))
        page=self.owner.get("/learn/notifications").get_data(as_text=True)
        self.assertIn("Homework",page)
        self.assertIn("Mark all as read",page)
        self.assertIn('href="/learn/notifications"',self.owner.get("/").get_data(as_text=True))
        self.post(self.owner,"/learn/notifications/read",key="all")
        page=self.owner.get("/learn/notifications").get_data(as_text=True)
        self.assertIn("0 unread",page)
        teacher=self.app.test_client()
        self.activate(teacher,self.invite("teacher"),"teacher2")
        self.assertNotIn(b"Homework",teacher.get("/learn/notifications").data)
        self.assertIn(b'Notifications',teacher.get("/").data)
        self.assertIn(b'Notifications',self.student.get("/").data)
