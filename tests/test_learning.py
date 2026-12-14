import io
from PIL import Image
import test_auth

# Reuse only the fixture helpers, not the inherited auth tests.
class LearningTests(__import__("unittest").TestCase):
    setUp=test_auth.AuthTests.setUp
    tearDown=test_auth.AuthTests.tearDown
    post=test_auth.AuthTests.post
    code=test_auth.AuthTests.code
    invite=test_auth.AuthTests.invite
    activate=test_auth.AuthTests.activate

    def create_content(self):
        self.assertEqual(self.post(self.owner,"/learn/courses",title="Minna no Nihongo",level="N5",lesson_count=25).status_code,302)
        self.assertIn(b"Categories",self.owner.get("/learn/courses/1").data)
        self.assertIn(b"Lesson 25",self.owner.get("/learn/courses/1").data)
        self.assertEqual(self.post(self.owner,"/learn/lessons/1/decks",title="Words",category="Custom").status_code,302)
        self.assertEqual(self.post(self.owner,"/learn/decks/1/cards",front="学校",back="School").status_code,302)

    def publish(self):
        self.post(self.owner,"/learn/courses/1/edit",title="Minna no Nihongo",published="1")
        self.post(self.owner,"/learn/decks/1/edit",title="Words",category="Custom",published="1")

    def test_publish_enroll_scope(self):
        self.activate(self.student,self.invite())
        self.create_content()
        self.assertEqual(self.student.get("/learn/decks/1").status_code,403)
        self.publish()
        self.assertEqual(self.student.get("/learn/decks/1").status_code,403)
        self.post(self.owner,"/learn/courses/1/enroll",student_id=2)
        self.assertIn(b"School",self.student.get("/learn/decks/1",follow_redirects=True).data)
        self.assertEqual(self.post(self.student,"/learn/decks/1/cards",front="x",back="y").status_code,403)
        self.post(self.owner,"/learn/courses/1/enroll",student_id=2,action="remove")
        self.assertEqual(self.student.get("/learn/decks/1").status_code,403)

    def test_images_edit_and_delete(self):
        self.activate(self.student,self.invite())
        self.create_content()
        buf=io.BytesIO()
        Image.new("RGB",(20,20),"blue").save(buf,"PNG");buf.seek(0)
        self.assertEqual(self.post(self.owner,"/learn/decks/1/cards",front="",back="Blue",front_image=(buf,"test.png")).status_code,302)
        self.assertEqual(self.owner.get("/learn/cards/2/image/front").mimetype,"image/png")
        self.assertEqual(self.student.get("/learn/cards/2/image/front").status_code,403)
        self.publish();self.post(self.owner,"/learn/courses/1/enroll",student_id=2)
        self.assertEqual(self.student.get("/learn/cards/2/image/front").status_code,200)
        self.post(self.owner,"/learn/cards/2/edit",front="New",back="Answer",remove_front="1")
        self.assertEqual(self.owner.get("/learn/cards/2/image/front").status_code,404)
        self.post(self.owner,"/learn/cards/2/delete")
        self.post(self.owner,"/learn/cards/1/delete")
        self.assertEqual(self.student.get("/learn/decks/1").status_code,403)

    def test_other_teacher_cannot_edit(self):
        self.create_content()
        teacher=self.app.test_client()
        self.activate(teacher,self.invite("teacher"),"teacher2")
        self.assertEqual(teacher.get("/learn/courses/1").status_code,403)
        self.assertEqual(self.post(teacher,"/learn/cards/1/delete").status_code,403)

    def test_bad_image_and_empty_card(self):
        self.create_content()
        self.post(self.owner,"/learn/decks/1/cards",front="",back="Answer")
        self.post(self.owner,"/learn/decks/1/cards",front="Text",back="Answer",front_image=(io.BytesIO(b"not image"),"fake.png"))
        self.assertIn(b"1 cards",self.owner.get("/learn/decks/1").data)
