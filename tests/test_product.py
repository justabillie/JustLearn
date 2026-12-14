import unittest,sqlite3
import test_auth
class ProductTests(unittest.TestCase):
    setUp=test_auth.AuthTests.setUp
    tearDown=test_auth.AuthTests.tearDown
    post=test_auth.AuthTests.post
    code=test_auth.AuthTests.code
    invite=test_auth.AuthTests.invite
    activate=test_auth.AuthTests.activate

    def test_directory_profiles_and_owner_teacher_control(self):
        self.activate(self.student,self.invite())
        teacher=self.app.test_client()
        self.activate(teacher,self.invite("teacher"),"teacher2")
        page=self.owner.get("/people").data
        self.assertIn(b'directory-row',page)
        self.assertIn(b'data-person-role="teacher"',page)
        self.assertIn(b'directory-avatar',page)
        self.assertNotIn(b'View chibi',page)
        self.assertIn(b'Learning activity',self.owner.get("/people/2").data)
        self.assertEqual(teacher.get("/people/2").status_code,403)
        self.assertEqual(self.student.get("/people/2").status_code,403)
        self.assertEqual(self.owner.get("/people/3").status_code,200)
        self.assertEqual(self.post(self.owner,"/people/3/archive/archive").status_code,302)
        self.assertIn("/login",teacher.get("/").location)
        self.assertEqual(self.post(self.owner,"/people/3/archive/restore").status_code,302)

    def test_course_delete_preserves_shared_and_history(self):
        self.activate(self.student,self.invite())
        self.post(self.owner,"/learn/courses",title="Delete",level="N5",lesson_count=1)
        self.post(self.owner,"/learn/courses",title="Keep",level="N4",lesson_count=1)
        self.assertEqual(self.owner.get("/learn/courses/1/delete").status_code,200)
        self.assertEqual(self.post(self.student,"/learn/courses/1/delete",confirm="1").status_code,403)
        self.assertEqual(self.post(self.owner,"/learn/courses/1/delete").status_code,400)
        self.assertEqual(self.post(self.owner,"/learn/courses/1/delete",confirm="1").status_code,302)
        with sqlite3.connect(self.path) as con:
            self.assertEqual(con.execute("SELECT title FROM courses").fetchall(),[("Keep",)])
            self.assertEqual(con.execute("PRAGMA foreign_key_check").fetchall(),[])
            con.execute("INSERT INTO decks(id,lesson_id,title,category,published) VALUES(1,2,'Words','Vocabulary',1)")
            con.execute("INSERT INTO studied_decks VALUES(2,1,0)")
        self.assertEqual(self.post(self.owner,"/learn/courses/2/delete",confirm="1").status_code,302)
        with sqlite3.connect(self.path) as con:
            self.assertEqual(con.execute("SELECT title FROM courses").fetchall(),[("Keep",)])
