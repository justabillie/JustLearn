import re
import secrets
import sqlite3
import tempfile
import unittest
from pathlib import Path
from app import create_app, now

class AuthTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=str(Path(self.tmp.name)/"test.sqlite3")
        self.app=create_app({"TESTING":True,"SECRET_KEY":"x"*64,"DATABASE":self.path})
        runner=self.app.test_cli_runner()
        self.assertEqual(runner.invoke(args=["init-db"]).exit_code,0)
        res=runner.invoke(args=["create-owner","--name","Owner","--username","owner","--password","owner123"])
        self.assertEqual(res.exit_code,0,res.output)
        self.owner=self.app.test_client()
        self.student=self.app.test_client()
        self.post(self.owner,"/login",username="owner",password="owner123")

    def tearDown(self):
        self.tmp.cleanup()

    def post(self,client,path,**data):
        with client.session_transaction() as s:
            csrf=s.get("csrf")
        if not csrf:
            client.get("/login")
            with client.session_transaction() as s: csrf=s["csrf"]
        if path=='/people': data.setdefault('person_token',secrets.token_urlsafe(24))
        return client.post(path,data={**data,"csrf":csrf})

    def code(self,response):
        return re.search(r'<output id="activation-code">([^<]+)</output>',response.get_data(as_text=True)).group(1)

    def invite(self,role="student"):
        response=self.post(self.owner,"/people",name="Test Student",role=role)
        self.assertEqual(response.status_code,200)
        return self.code(response)

    def activate(self,client,code,username="learner"):
        return self.post(client,"/activate",code=code,username=username,password="study123",confirm="study123")

    def test_invite_login_and_reuse(self):
        code=self.invite()
        self.assertEqual(self.activate(self.student,code).status_code,302)
        second=self.app.test_client()
        self.assertIn(b"already used",self.activate(second,code,"another").data)
        self.assertEqual(self.post(second,"/login",username="learner",password="study123").status_code,302)
        self.assertIn(b"page-student signed-in role-student",second.get("/").data)
        self.assertEqual(self.post(self.student,"/people",name="Invalid",role="teacher").status_code,403)

    def test_regenerate_and_expiry(self):
        code=self.invite()
        new=self.code(self.post(self.owner,"/people/2/regenerate"))
        self.assertNotEqual(code,new)
        self.assertIn(b"Invalid, expired",self.activate(self.student,code).data)
        with sqlite3.connect(self.path) as con:
            con.execute("UPDATE invitations SET expires_at=? WHERE user_id=2",(now()-1,))
        self.assertIn(b"Invalid, expired",self.activate(self.student,new).data)
        fresh=self.code(self.post(self.owner,"/people/2/regenerate"))
        self.assertEqual(self.activate(self.student,fresh).status_code,302)
        self.assertEqual(self.post(self.owner,"/people/2/regenerate").status_code,409)

    def test_activation_controls_visible_and_scoped(self):
        self.invite()
        self.assertIn(b"Generate new code",self.owner.get("/people/2").data)
        self.assertIn(b"Generate code",self.owner.get("/people").data)
        response=self.post(self.owner,"/people/2/regenerate")
        self.assertIn(b'page-person_profile',response.data)
        self.assertIn(b'Back to parent page',response.data)
        code=self.code(response)
        self.activate(self.student,code)
        data=self.owner.get("/people/2").data
        self.assertNotIn(b"Account activation",data)
        self.assertNotIn(b"Activation code</h2>",data)
        self.assertNotIn(b"Generate new code</button>",data)
        self.assertEqual(self.post(self.owner,"/people/2/regenerate").status_code,409)

    def test_password_approval_and_other_session(self):
        self.activate(self.student,self.invite())
        other=self.app.test_client()
        self.post(other,"/login",username="learner",password="study123")
        fields=dict(current="study123",password="change12",confirm="change12")
        self.assertEqual(self.post(self.student,"/account/change",**fields).status_code,403)
        guest=self.app.test_client()
        self.post(guest,"/forgot-password",username="learner")
        self.assertIn(b"Generate reset code",self.owner.get("/people/2").data)
        code=self.code(self.post(self.owner,"/people/2/password/approve"))
        self.assertEqual(self.post(guest,"/reset-password",code=code,password="change12",confirm="change12").status_code,302)
        self.assertIn("/login",other.get("/").location)
        self.assertIn(b"Invalid, expired",self.post(other,"/reset-password",code=code,password="change13",confirm="change13").data)
        self.assertEqual(self.post(guest,"/account/change",**fields).status_code,403)

    def test_csrf_and_role_scope(self):
        self.assertEqual(self.owner.post("/people",data={"name":"No","role":"student"}).status_code,400)
        self.invite()
        teacher=self.app.test_client()
        self.activate(teacher,self.invite("teacher"),"teacher2")
        self.assertEqual(self.post(teacher,"/people/2/regenerate").status_code,403)
        self.assertEqual(self.post(teacher,"/people",name="No",role="teacher").status_code,403)
        self.assertEqual(self.post(teacher,"/people",name="Own learner",role="student").status_code,403)
        # Even students created by this teacher under the old policy are now owner-managed.
        with sqlite3.connect(self.path) as con:
            con.execute("UPDATE users SET created_by=3 WHERE id=2")
        for path in ("/people","/people/2","/people/2/delete","/learn/activity/2","/learn/avatar/2"):
            self.assertEqual(teacher.get(path).status_code,403,path)
        for path in ("/people/2/regenerate","/people/2/archive/archive","/people/2/archive/restore","/people/2/delete","/people/2/password/approve","/people/2/password/deny"):
            self.assertEqual(self.post(teacher,path,confirm="1").status_code,403,path)
        self.assertNotIn(b'href="/people"',teacher.get("/").data)
        self.assertEqual(self.post(teacher,"/learn/courses",title="Teacher course",level="N5").status_code,302)
        data=teacher.get("/learn/courses/1").data
        self.assertNotIn(b"<summary>Enrollment</summary>",data)
        self.assertEqual(self.post(teacher,"/learn/courses/1/enroll",student_id=2).status_code,403)
        self.assertEqual(self.post(self.owner,"/learn/courses/1/enroll",student_id=2).status_code,302)
        self.assertEqual(self.owner.get("/people/2").status_code,200)

    def test_seven_character_password_rejected(self):
        code=self.invite()
        short=self.post(self.student,"/activate",code=code,username="learner",password="study12",confirm="study12")
        self.assertEqual(short.status_code,200)
        self.assertIn("8–128",short.get_data(as_text=True))
        self.assertEqual(self.activate(self.student,code).status_code,302)
        self.post(self.student,"/account/request")
        reset=self.code(self.post(self.owner,"/people/2/password/approve"))
        response=self.post(self.student,"/reset-password",code=reset,password="change1",confirm="change1")
        self.assertEqual(response.status_code,200)
        self.assertIn(b"8",response.data)
        other=self.app.test_client()
        self.assertEqual(self.post(other,"/login",username="learner",password="study123").status_code,302)

    def test_duplicate_creation_and_archive(self):
        token=secrets.token_urlsafe(24)
        fields=dict(name="Same Name",role="student",person_token=token)
        code=self.code(self.post(self.owner,"/people",**fields))
        self.assertEqual(self.post(self.owner,"/people",**fields).status_code,302)
        self.assertEqual(self.post(self.owner,"/people",name="same name",role="student").status_code,302)
        with sqlite3.connect(self.path) as con:
            self.assertEqual(con.execute("SELECT COUNT(*) FROM users").fetchone()[0],2)
        self.assertEqual(self.activate(self.student,code).status_code,302)
        self.assertEqual(self.post(self.owner,"/people/2/archive/archive").status_code,302)
        self.assertIn("/login",self.student.get("/").location)
        self.assertEqual(self.post(self.owner,"/people/2/archive/restore").status_code,302)
        self.assertEqual(self.post(self.student,"/login",username="learner",password="study123").status_code,302)

    def test_username_conflict_does_not_consume_code(self):
        code=self.invite()
        self.assertIn(b"Username unavailable",self.activate(self.student,code,"owner").data)
        self.assertEqual(self.activate(self.student,code).status_code,302)

    def test_student_numbers_ignore_retired_global_user_ids(self):
        # Owner is ID 1; create a student at ID 2, retire ID 3, then create ID 4.
        first=self.invite()
        self.assertEqual(self.activate(self.student,first).status_code,302)
        temporary=self.post(self.owner,"/people",name="Temporary Student",role="student")
        self.assertEqual(temporary.status_code,200)
        self.assertEqual(self.post(self.owner,"/people/3/delete",confirm="1").status_code,302)
        pending=self.post(self.owner,"/people",name="New Student",role="student")
        self.assertEqual(pending.status_code,200)
        listing=self.owner.get("/people").get_data(as_text=True)
        self.assertIn("Student #1",listing)
        self.assertIn("Student #2",listing)
        self.assertNotIn("Student #3",listing)
        self.assertNotIn("· #4",listing)
        self.assertNotIn("· #2",listing)
        self.assertIn("Student #1",self.owner.get("/people/4").get_data(as_text=True))
        self.assertIn("Student #2",self.owner.get("/people/2").get_data(as_text=True))

    def test_profile_photo_upload_and_preview_policy(self):
        import io
        from PIL import Image
        self.activate(self.student,self.invite())
        policy=self.student.get("/me").headers["Content-Security-Policy"]
        self.assertIn("blob:",next(x for x in policy.split(";") if x.strip().startswith("img-src")))
        self.assertNotIn("blob:",next(x for x in policy.split(";") if x.strip().startswith("script-src")))
        data=io.BytesIO()
        Image.new("RGB",(480,320),(36,120,190)).save(data,format="PNG")
        data.seek(0)
        self.assertIn(b'id="choose-profile-photo"',self.student.get("/account").data)
        response=self.post(self.student,"/me/photo",photo=(data,"profile.png"),return_to="/account")
        self.assertEqual(response.status_code,302)
        self.assertEqual(response.location,"/account")
        r=self.student.get("/profile-photo/2")
        self.assertEqual(r.status_code,200)
        self.assertEqual(r.mimetype,"image/jpeg")
        self.assertIn("no-store",r.headers["Cache-Control"])
        with Image.open(io.BytesIO(r.data)) as im:
            self.assertEqual(im.size,(320,320))
        self.post(self.student,"/me/photo",photo=(io.BytesIO(b"invalid"),"bad.png"),return_to="/account")
        self.assertEqual(self.student.get("/profile-photo/2").data,r.data)
        # Teachers use the same crop/upload endpoint and editor on Account.
        teacher_page=self.owner.get("/account").data
        self.assertIn(b'id="choose-profile-photo"',teacher_page)
        teacher_image=io.BytesIO()
        Image.new("RGB",(320,320),(90,140,190)).save(teacher_image,format="PNG")
        teacher_image.seek(0)
        saved=self.post(self.owner,"/me/photo",photo=(teacher_image,"teacher.png"),return_to="/account")
        self.assertEqual(saved.status_code,302)
        self.assertEqual(saved.location,"/account")
        self.assertEqual(self.owner.get("/profile-photo/1").status_code,200)
        self.assertIn(b'uploaded-avatar',self.owner.get("/account").data)


    def test_profile_photo_upload_and_preview_policy(self):
        import io
        from PIL import Image
        self.activate(self.student,self.invite())
        policy=self.student.get("/me").headers["Content-Security-Policy"]
        self.assertIn("blob:",next(x for x in policy.split(";") if x.strip().startswith("img-src")))
        self.assertNotIn("blob:",next(x for x in policy.split(";") if x.strip().startswith("script-src")))
        data=io.BytesIO()
        Image.new("RGB",(480,320),(36,120,190)).save(data,format="PNG")
        data.seek(0)
        response=self.post(self.student,"/me/photo",photo=(data,"profile.png"))
        self.assertEqual(response.status_code,302)
        r=self.student.get("/profile-photo/2")
        self.assertEqual(r.status_code,200)
        self.assertEqual(r.mimetype,"image/jpeg")
        self.assertIn("no-store",r.headers["Cache-Control"])
        with Image.open(io.BytesIO(r.data)) as im:
            self.assertEqual(im.size,(320,320))
        self.post(self.student,"/me/photo",photo=(io.BytesIO(b"invalid"),"bad.png"))
        self.assertEqual(self.student.get("/profile-photo/2").data,r.data)
