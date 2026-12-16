import os
import re
import secrets
import sqlite3
import tempfile
import unittest
from pathlib import Path
from datetime import date,datetime,timedelta
from app import create_app
from postgres_db import translate,Row,Postgres
from points import weekly_top_badges,ZONE
from migrate_postgres import migrate

class TranslationTests(unittest.TestCase):
    def test_row_contract(self):
        r=Row((1,"A"),("id","name"))
        self.assertEqual(dict(r),{"id":1,"name":"A"})
        self.assertEqual(dict([r]),{1:"A"})
        self.assertEqual(r[0],r["id"])
    def test_translation(self):
        s,has_id=translate("INSERT OR IGNORE INTO learning_xp VALUES(?,?,?,?,?,?,?)",True)
        self.assertTrue(has_id)
        self.assertIn("ON CONFLICT DO NOTHING RETURNING id",s)
        self.assertIn("::integer",translate("SELECT SUM(answer=1) FROM practice_items")[0])
        update,_=translate("UPDATE users SET username=?,password_hash=? WHERE id=?")
        self.assertIn("SET username=?",update)
        self.assertNotIn("SET lower(username)",update)
        lookup,_=translate("SELECT id FROM users WHERE username=?")
        self.assertIn("WHERE lower(username)=lower(?)",lookup)

@unittest.skipUnless(os.getenv("TEST_POSTGRES_URL"),"Requires disposable CI Postgres")
class PostgresSmoke(unittest.TestCase):
    def test_migration_and_app(self):
        url=os.environ["TEST_POSTGRES_URL"]
        with tempfile.TemporaryDirectory() as tmp:
            file=Path(tmp)/"source.sqlite3"
            base={"TESTING":True,"SECRET_KEY":"test-"*15,"DATABASE":str(file),"DATABASE_URL":None,"SESSION_COOKIE_SECURE":False}
            local=create_app(base)
            runner=local.test_cli_runner()
            self.assertEqual(runner.invoke(args=["create-owner","--name","Owner","--username","owner","--password","owner123"]).exit_code,0)
            from werkzeug.security import generate_password_hash
            import time
            with sqlite3.connect(file) as c:
                c.execute("INSERT INTO users(id,name,role,created_by,username,password_hash,created_at) VALUES(2,'Learner','student',1,'learner',?,?)",(generate_password_hash("study123"),int(time.time())))
                c.execute("INSERT INTO courses(id,teacher_id,level,title,published) VALUES(1,1,'N5','Japanese',1)")
                c.execute("INSERT INTO lessons(id,course_id,position,title) VALUES(1,1,1,'Vocabulary')")
                c.execute("INSERT INTO decks(id,lesson_id,title,category,published) VALUES(1,1,'Words','Vocabulary',1)")
                c.execute("INSERT INTO cards(id,deck_id,front,back) VALUES(1,1,'School','学校')")
                c.execute("INSERT INTO enrollments VALUES(1,2)")
            counts=migrate(file,url)
            self.assertEqual(counts["users"],2)
            self.assertEqual(counts["cards"],1)
            with self.assertRaises(ValueError):migrate(file,url)
            hosted=create_app(dict(base,DATABASE_URL=url))
            def login(username,password):
                client=hosted.test_client()
                client.get("/login")
                with client.session_transaction() as s:csrf=s["csrf"]
                self.assertEqual(client.post("/login",data=dict(username=username,password=password,csrf=csrf)).status_code,302)
                return client
            student=login("LEARNER","study123")
            for path in ("/","/me","/learn/","/learn/?tab=review","/learn/courses/1","/learn/lessons/1","/learn/leaderboard","/learn/notifications","/learn/assessments"):
                self.assertEqual(student.get(path).status_code,200,path)
            r=student.get("/learn/decks/1",follow_redirects=True)
            self.assertEqual(r.status_code,200)
            self.assertIn(b"School",r.data)
            owner=login("owner","owner123")
            for path in ("/people","/people/2","/learn/activity/2","/learn/decks/1"):
                self.assertEqual(owner.get(path).status_code,200,path)
            def post(client,path,**data):
                with client.session_transaction() as session:
                    csrf=session["csrf"]
                return client.post(path,data={**data,"csrf":csrf})
            invited=post(owner,"/people",name="New Hosted Learner",role="student",person_token=secrets.token_urlsafe(24))
            self.assertEqual(invited.status_code,200,invited.get_data(as_text=True))
            match=re.search(r'<output id="activation-code">([^<]+)</output>',invited.get_data(as_text=True))
            self.assertIsNotNone(match,"Hosted invitation should render an activation code")
            code=match.group(1)
            new_student=hosted.test_client()
            new_student.get("/activate")
            activated=post(new_student,"/activate",code=code,username="newlearner",password="newstudy123",confirm="newstudy123")
            self.assertEqual(activated.status_code,302,activated.get_data(as_text=True))
            self.assertEqual(new_student.get("/").status_code,200,"Activated student should reach the home page")
            scores=Postgres(url)
            def stamp(day):
                return int(datetime.combine(day,datetime.min.time(),ZONE).timestamp())
            baseline=date(2026,11,23)
            previous=date(2026,11,30)
            current=date(2026,12,7)
            for source_id,day,xp in (("base",baseline,10),("previous",previous,10),("current",current,20)):
                scores.execute("INSERT INTO learning_xp(student_id,level,source,source_id,amount,earned_at) VALUES(2,'N5','weekly_test',?,?,?)",(source_id,xp,stamp(day)))
            scores.commit()
            badges=weekly_top_badges(scores,2,date(2026,12,16))
            self.assertEqual(badges[-1],"Weekly Top 1 · 07 Dec 2026")
            scores.close()
