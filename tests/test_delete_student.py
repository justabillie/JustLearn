import sqlite3
import unittest
import test_auth

class DeleteStudentTests(unittest.TestCase):
    setUp=test_auth.AuthTests.setUp
    tearDown=test_auth.AuthTests.tearDown
    post=test_auth.AuthTests.post
    code=test_auth.AuthTests.code
    invite=test_auth.AuthTests.invite
    activate=test_auth.AuthTests.activate

    def test_delete_full_account_and_never_reuse_id(self):
        import secrets
        token=secrets.token_urlsafe(24)
        fields=dict(name="Test Student",role="student",person_token=token)
        code=self.code(self.post(self.owner,"/people",**fields))
        self.activate(self.student,code)
        old=self.app.test_client()
        self.post(old,"/login",username="learner",password="study123")
        with sqlite3.connect(self.path) as c:
            c.execute("INSERT INTO courses VALUES(1,1,'N5','Course',1)")
            c.execute("INSERT INTO lessons VALUES(1,1,1,'Lesson')")
            c.execute("INSERT INTO decks VALUES(1,1,'Words','Vocabulary',1)")
            c.execute("INSERT INTO cards(id,deck_id,front,back) VALUES(1,1,'a','b')")
            c.execute("INSERT INTO enrollments VALUES(1,2)")
            c.execute("INSERT INTO level_preferences(student_id,level) VALUES(2,'N5')")
            c.execute("INSERT INTO card_progress VALUES(2,1,1,0)")
            c.execute("INSERT INTO studied_decks VALUES(2,1,0)")
            c.execute("INSERT INTO practice_sessions(id,student_id,level,deck_id,kind,started_at) VALUES(1,2,'N5',1,'study',0)")
            c.execute("INSERT INTO practice_items(id,session_id,card_id,deck_id,position) VALUES(1,1,1,1,0)")
            c.execute("INSERT INTO exams(id,course_id,title,opens,minutes,max_attempts,pass_mark) VALUES(1,1,'Test',0,10,1,70)")
            c.execute("INSERT INTO attempts(id,exam_id,student_id,number,started,deadline,snapshot,threshold) VALUES(1,1,2,1,0,1,'[]',70)")
            c.execute("INSERT INTO assignments(id,course_id,title,instructions) VALUES(1,1,'Write','Write')")
            c.execute("INSERT INTO submissions(id,assignment_id,student_id,text,submitted) VALUES(1,1,2,'answer',0)")
            c.execute("INSERT INTO learning_xp(student_id,level,source,source_id,amount,earned_at) VALUES(2,'N5','test','1',500,0)")
            c.execute("INSERT INTO reward_inventory VALUES(2,'beret',0)")
            c.execute("INSERT INTO avatar_equipped VALUES(2,'Headwear','beret')")
            c.execute("INSERT INTO xp_spending(student_id,item_id,amount,spent) VALUES(2,'beret',120,0)")
            c.execute("INSERT INTO avatar_access VALUES(2,100)")
            c.execute("INSERT INTO avatar_appearance VALUES(2,'neutral','fair','side','navy',100,100)")
            c.execute("INSERT INTO notice_reads VALUES(2,'revision:N5',0)")
        self.assertEqual(self.owner.get("/people/2/delete").status_code,200)
        self.assertEqual(self.post(self.owner,"/people/2/delete").status_code,400)
        self.assertEqual(self.post(self.student,"/people/2/delete",confirm="1").status_code,403)
        self.assertEqual(self.post(self.owner,"/people/2/delete",confirm="1").status_code,302)
        with sqlite3.connect(self.path) as c:
            for table in ("enrollments","level_preferences","card_progress","studied_decks","practice_sessions","practice_items","attempts","submissions","learning_xp","reward_inventory","avatar_equipped","xp_spending","avatar_access","avatar_appearance","notice_reads","invitations","password_requests","person_submissions"):
                self.assertEqual(c.execute("SELECT COUNT(*) FROM "+table).fetchone()[0],0,table)
            for table in ("courses","lessons","decks","cards","exams","assignments"):
                self.assertEqual(c.execute("SELECT COUNT(*) FROM "+table).fetchone()[0],1,table)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM users").fetchone()[0],1)
            self.assertEqual(c.execute("PRAGMA foreign_key_check").fetchall(),[])
        self.assertIn("/login",self.student.get("/").location)
        self.assertEqual(self.post(self.owner,"/people",**fields).status_code,302)
        newcode=self.invite()
        fresh=self.app.test_client()
        self.activate(fresh,newcode)
        with sqlite3.connect(self.path) as c:
            self.assertEqual(c.execute("SELECT id FROM users WHERE username='learner'").fetchone()[0],3)
        self.assertIn("/login",old.get("/").location)

    def test_archived_and_teacher_permissions(self):
        self.invite()
        teacher=self.app.test_client()
        self.activate(teacher,self.invite("teacher"),"teacher2")
        self.assertEqual(self.post(teacher,"/people/2/delete",confirm="1").status_code,403)
        self.assertEqual(self.post(self.owner,"/people/3/delete",confirm="1").status_code,403)
        self.assertEqual(self.post(self.owner,"/people/1/delete",confirm="1").status_code,403)
        self.post(self.owner,"/people/2/archive/archive")
        self.assertEqual(self.post(self.owner,"/people/2/delete",confirm="1").status_code,302)
        with sqlite3.connect(self.path) as c:
            self.assertEqual(c.execute("SELECT id FROM users ORDER BY id").fetchall(),[(1,),(3,)])
            self.assertEqual(c.execute("PRAGMA foreign_key_check").fetchall(),[])

    def test_remove_unused_duplicate(self):
        self.activate(self.student,self.invite())
        self.post(self.owner,"/people",name="Test Student",role="student",confirm_same_name="1")
        runner=self.app.test_cli_runner()
        result=runner.invoke(args=["remove-unused-duplicate","Test Student"],input="y\n")
        self.assertEqual(result.exit_code,0,result.output)
        with sqlite3.connect(self.path) as c:
            self.assertEqual(c.execute("SELECT id,username FROM users WHERE role='student'").fetchall(),[(2,"learner")])
