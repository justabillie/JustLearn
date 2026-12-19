import unittest
import test_learning


class AssignmentAudienceTests(unittest.TestCase):
    setUp=test_learning.LearningTests.setUp
    tearDown=test_learning.LearningTests.tearDown
    post=test_learning.LearningTests.post
    code=test_learning.LearningTests.code
    invite=test_learning.LearningTests.invite
    activate=test_learning.LearningTests.activate

    def setUpCourse(self):
        self.activate(self.student,self.invite())
        other=self.app.test_client()
        code=self.code(self.post(self.owner,"/people",name="Other Student",role="student"))
        self.activate(other,code,"other")
        self.post(self.owner,"/learn/courses",title="Course",level="N5")
        self.post(self.owner,"/learn/courses/1/edit",title="Course",published="1")
        for sid in (2,3):
            self.post(self.owner,"/learn/courses/1/enroll",student_id=sid)
        return other

    def test_selected_students_only_and_audience_edit(self):
        other=self.setUpCourse()
        self.post(self.owner,"/learn/courses/1/assignments",title="Private task",instructions="Write",
                  published="1",required="1",audience="selected",student_ids=[2])
        self.assertEqual(self.student.get("/learn/assignments/1").status_code,200)
        self.assertEqual(other.get("/learn/assignments/1").status_code,403)
        self.assertEqual(self.post(other,"/learn/assignments/1/submit",answer="No").status_code,403)
        self.assertNotIn(b"Private task",other.get("/learn/assessments?tab=tasks").data)
        self.assertIn(b"Private task",self.student.get("/learn/assessments?tab=tasks").data)
        self.post(self.student,"/learn/assignments/1/submit",answer="Answer")
        self.post(self.owner,"/learn/assignments/1/audience",audience="selected",student_ids=[3])
        self.assertEqual(other.get("/learn/assignments/1").status_code,403)
        self.post(self.owner,"/learn/assignments/1/audience",audience="selected",student_ids=[2,3])
        self.assertEqual(other.get("/learn/assignments/1").status_code,200)

    def test_reject_unenrolled_recipient_and_keep_default_course_wide(self):
        other=self.setUpCourse()
        self.post(self.owner,"/learn/courses/1/assignments",title="Invalid",instructions="Write",
                  published="1",audience="selected",student_ids=[999])
        self.post(self.owner,"/learn/courses/1/assignments",title="Everyone",instructions="Write",published="1")
        self.assertEqual(other.get("/learn/assignments/1").status_code,200)

    def test_responsible_teacher_can_assign_and_other_teacher_cannot(self):
        self.setUpCourse()
        teacher=self.app.test_client()
        self.activate(teacher,self.invite("teacher"),"teacherone")
        second=self.app.test_client()
        code=self.code(self.post(self.owner,"/people",name="Second Teacher",role="teacher"))
        self.activate(second,code,"teachertwo")
        self.post(teacher,"/learn/courses",title="Teacher course",level="N4")
        self.post(teacher,"/learn/courses/2/edit",title="Teacher course",published="1")
        self.post(self.owner,"/learn/courses/2/enroll",student_id=2)
        self.post(teacher,"/learn/courses/2/assignments",title="Teacher task",instructions="Write",
                  published="1",audience="selected",student_ids=[2])
        self.assertEqual(self.student.get("/learn/assignments/1").status_code,200)
        self.assertEqual(self.post(second,"/learn/assignments/1/audience",audience="all").status_code,403)
