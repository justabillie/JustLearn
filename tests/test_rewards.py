import unittest
import sqlite3
import test_learning

class RewardTests(unittest.TestCase):
    setUp=test_learning.LearningTests.setUp
    tearDown=test_learning.LearningTests.tearDown
    post=test_learning.LearningTests.post
    code=test_learning.LearningTests.code
    invite=test_learning.LearningTests.invite
    activate=test_learning.LearningTests.activate
    def test_wallet_and_timed_pass(self):
        self.activate(self.student,self.invite())
        with sqlite3.connect(self.path) as c:
            c.execute("INSERT INTO learning_xp(student_id,level,source,source_id,amount,earned_at) VALUES(2,'N5','fixture','1',1000,0)")
        self.assertEqual(self.student.get("/learn/shop").status_code,200)
        self.post(self.student,"/learn/shop/beret/buy")
        self.post(self.student,"/learn/shop/beret/buy")
        self.post(self.student,"/learn/shop/rotate7/buy")
        self.post(self.student,"/learn/shop/rotate7/buy")
        self.assertEqual(self.student.get("/learn/avatar/2").status_code,200)
        self.assertEqual(self.post(self.student,"/learn/shop/crown/equip").status_code,403)
        with sqlite3.connect(self.path) as c:
            self.assertEqual(c.execute("SELECT SUM(amount) FROM learning_xp").fetchone()[0],1000)
            self.assertEqual(c.execute("SELECT SUM(amount) FROM xp_spending").fetchone()[0],470)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM reward_inventory").fetchone()[0],1)
        self.assertEqual(self.student.get("/learn/notifications").status_code,200)

    def test_free_appearance_persists_and_cannot_charge(self):
        self.activate(self.student,self.invite())
        self.assertEqual(self.student.get("/learn/avatar/customize").status_code,200)
        values=dict(gender="feminine",skin="deep",hair="long",hair_color="silver",height=112,body=91)
        self.assertEqual(self.post(self.student,"/learn/avatar/customize",**values).status_code,302)
        self.assertEqual(self.post(self.student,"/learn/avatar/customize",**{**values,"height":999}).status_code,400)
        with sqlite3.connect(self.path) as c:
            self.assertEqual(c.execute("SELECT gender,skin,hair,hair_color,height,body FROM avatar_appearance").fetchone(),("feminine","deep","long","silver",112,91))
            self.assertEqual(c.execute("SELECT COUNT(*) FROM xp_spending").fetchone()[0],0)
        self.assertIn(b"deep",self.student.get("/learn/avatar/2").data)
        self.assertIn(b"long",self.student.get("/learn/shop").data)
        self.assertIn(b"silver",self.student.get("/").data)
        self.assertEqual(self.owner.get("/learn/avatar/customize").status_code,403)

    def test_theme_cookie_precedes_css(self):
        self.student.set_cookie("jl_theme","light")
        response=self.student.get("/login").get_data(as_text=True)
        self.assertIn('data-theme="light"',response)
        self.assertLess(response.index("theme.js"),response.index("style.css"))

    def test_extended_free_appearance(self):
        self.activate(self.student,self.invite())
        values=dict(gender="neutral",skin="tan",hair="bob",hair_color="brown",height=103,body=96,eye_color="amber",eye_shape="almond",face="oval",basic_outfit="mint")
        self.assertEqual(self.post(self.student,"/learn/avatar/customize",**values).status_code,302)
        self.assertEqual(self.post(self.student,"/learn/avatar/customize",**{**values,"eye_color":"invalid"}).status_code,400)
        with sqlite3.connect(self.path) as c:
            self.assertEqual(c.execute("SELECT eye_color,eye_shape,face,basic_outfit FROM avatar_details").fetchone(),("amber","almond","oval","mint"))
            self.assertEqual(c.execute("SELECT COUNT(*) FROM xp_spending").fetchone()[0],0)
        self.assertIn(b"almond",self.student.get("/learn/shop").data)
        self.assertIn(b"mint",self.owner.get("/people/2").data)
