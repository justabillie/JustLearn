import copy
import json
import re
import sqlite3
import tempfile
import unittest
from pathlib import Path
from curriculum import INTRODUCED, validate_payload, import_curriculum, remove_test_lessons
import test_learning

def fixture():
    return {"format":"justlearn-n5-v1","tracks":{
        "kanji":[{"unit":n,"introduced":chars,"cards":[{"front":chars[0],"back":"reading\nmeaning"}]}
                 for n,chars in enumerate(INTRODUCED,1)],
        "vocabulary":[{"unit":n,"cards":[{"front":"word"+str(n),"back":"meaning"}]} for n in range(1,26)]}}

class CurriculumTests(unittest.TestCase):
    setUp=test_learning.LearningTests.setUp
    tearDown=test_learning.LearningTests.tearDown
    post=test_learning.LearningTests.post
    code=test_learning.LearningTests.code
    invite=test_learning.LearningTests.invite
    activate=test_learning.LearningTests.activate

    def test_validation_rejects_unknown_and_duplicate(self):
        data=fixture()
        validate_payload(data)
        bad=copy.deepcopy(data)
        bad["tracks"]["kanji"][0]["cards"][0]["front"]="日本"
        with self.assertRaises(ValueError): validate_payload(bad)
        bad=copy.deepcopy(data)
        bad["tracks"]["kanji"][1]["cards"][0]["front"]="山"
        with self.assertRaises(ValueError): validate_payload(bad)

    def import_fixture(self):
        self.post(self.owner,"/learn/courses",title="N5",level="N5")
        self.post(self.owner,"/learn/courses/1/edit",title="N5",published="1")
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"curriculum.json"
            path.write_text(json.dumps(fixture()),encoding="utf-8")
            runner=self.app.test_cli_runner()
            result=runner.invoke(args=["import-n5","--file",str(path)])
            self.assertEqual(result.exit_code,0,str(result.exception)+" "+result.output)
            self.assertIn("36 new decks",result.output)
            result=runner.invoke(args=["import-n5","--file",str(path)])
            self.assertEqual(result.exit_code,0,result.output)
            self.assertIn("36 existing decks preserved",result.output)
        with sqlite3.connect(self.path) as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM cards").fetchone()[0],36)
            self.assertEqual(c.execute("PRAGMA foreign_key_check").fetchall(),[])

    def test_independent_sequence_and_direct_access(self):
        self.activate(self.student,self.invite())
        self.import_fixture()
        self.post(self.owner,"/learn/courses/1/enroll",student_id=2)
        data=self.student.get("/learn/lessons/1").data
        self.assertIn(b"Locked",data)
        self.assertIn(b"path-step is-current",data)
        self.assertIn(b"path-step is-locked",data)
        self.assertIn(b"Daily review",self.student.get("/learn/?tab=review").data)
        self.assertEqual(self.student.get("/learn/decks/1",follow_redirects=True).status_code,200)
        self.assertEqual(self.student.get("/learn/decks/2").status_code,403)
        self.assertEqual(self.post(self.student,"/learn/decks/2/practice",filter="all").status_code,403)
        self.assertEqual(self.owner.get("/learn/decks/2").status_code,200)
        self.assertEqual(self.student.get("/learn/decks/12").status_code,302)
        self.assertEqual(self.student.get("/learn/decks/13").status_code,403)
        r=self.post(self.student,"/learn/decks/1/practice",filter="all")
        self.assertEqual(r.status_code,302)
        self.post(self.student,"/learn/practice/1/answer",item_id=1,known=0)
        complete=self.student.get("/learn/practice/1").data
        self.assertIn(b"Next unlocked unit",complete)
        self.assertIn(b'href="/learn/decks/2"',complete)
        self.assertEqual(self.student.get("/learn/decks/2",follow_redirects=True).status_code,200)
        self.assertEqual(self.student.get("/learn/decks/3").status_code,403)
        self.assertEqual(self.student.get("/learn/decks/13").status_code,403)
        self.assertIn(b'href="/learn/lessons/1" aria-label="Back to parent page"',self.student.get("/learn/decks/2",follow_redirects=True).data)

    def test_course_deletion_cascades_import_metadata(self):
        self.import_fixture()
        self.assertEqual(self.post(self.owner,"/learn/courses/1/delete",confirm="1").status_code,302)
        with sqlite3.connect(self.path) as c:
            for table in ("curriculum_tracks","deck_sequence","cards","decks","lessons"):
                self.assertEqual(c.execute("SELECT COUNT(*) FROM "+table).fetchone()[0],0)
            self.assertEqual(c.execute("PRAGMA foreign_key_check").fetchall(),[])

    def test_remove_test_lessons_after_import_preserves_tracks_and_xp(self):
        self.activate(self.student,self.invite())
        self.post(self.owner,"/learn/courses",title="N5",level="N5",lesson_count=25)
        self.post(self.owner,"/learn/courses/1/edit",title="N5",published="1")
        self.post(self.owner,"/learn/courses/1/enroll",student_id=2)
        self.post(self.owner,"/learn/lessons/1/decks",title="Testing",category="Custom")
        self.post(self.owner,"/learn/decks/1/cards",front="test",back="test")
        self.post(self.owner,"/learn/decks/1/edit",title="Testing",category="Custom",published="1")
        self.post(self.student,"/learn/decks/1/practice",filter="all")
        self.post(self.student,"/learn/practice/1/answer",item_id=1,known=1)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"curriculum.json"
            path.write_text(json.dumps(fixture()),encoding="utf-8")
            runner=self.app.test_cli_runner()
            result=runner.invoke(args=["import-n5","--file",str(path),"--remove-test-lessons"])
            self.assertEqual(result.exit_code,0,str(result.exception)+" "+result.output)
            self.assertIn("Removed 25 old test lessons",result.output)
            self.assertIn("Database backup:",result.output)
            result=runner.invoke(args=["import-n5","--file",str(path),"--remove-test-lessons"])
            self.assertEqual(result.exit_code,0,str(result.exception)+" "+result.output)
            self.assertIn("Removed 0 old test lessons",result.output)
        with sqlite3.connect(self.path) as c:
            self.assertEqual(c.execute("SELECT title FROM lessons ORDER BY position").fetchall(),[("Kanji",),("Vocabulary",)])
            self.assertEqual(c.execute("SELECT COUNT(*) FROM cards").fetchone()[0],36)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM deck_sequence").fetchone()[0],36)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM practice_sessions").fetchone()[0],0)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM retired_curriculum_cards").fetchone()[0],1)
            self.assertEqual(c.execute("SELECT SUM(amount) FROM learning_xp").fetchone()[0],2)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM enrollments").fetchone()[0],1)
            self.assertEqual(c.execute("PRAGMA foreign_key_check").fetchall(),[])

    def test_vocab_reformat_preserves_identity_and_progress(self):
        self.activate(self.student,self.invite())
        self.import_fixture()
        self.post(self.owner,"/learn/courses/1/enroll",student_id=2)
        with sqlite3.connect(self.path) as c:
            c.execute("UPDATE cards SET front=?,back=? WHERE deck_id=12",("食べます","tabemasu\nစားသည်"))
            c.execute("UPDATE cards SET front=?,back=? WHERE deck_id=13",("テレビ","terebi\nရုပ်မြင်သံကြား"))
            c.execute("UPDATE cards SET front=?,back=? WHERE deck_id=1",("山","yama\nတောင်"))
        self.post(self.student,"/learn/decks/12/practice",filter="all")
        with sqlite3.connect(self.path) as c:
            item=c.execute("SELECT id FROM practice_items").fetchone()[0]
            sid=c.execute("SELECT id FROM practice_sessions").fetchone()[0]
        self.post(self.student,f"/learn/practice/{sid}/answer",item_id=item,known=1)
        with sqlite3.connect(self.path) as c:
            before=c.execute("SELECT id,deck_id FROM cards ORDER BY id").fetchall()
            xp=c.execute("SELECT * FROM learning_xp").fetchall()
            progress=c.execute("SELECT * FROM card_progress").fetchall()
        runner=self.app.test_cli_runner()
        r=runner.invoke(args=["format-n5-vocab"])
        self.assertEqual(r.exit_code,0,str(r.exception)+" "+r.output)
        self.assertIn("2 cards reformatted",r.output)
        r=runner.invoke(args=["format-n5-vocab"])
        self.assertEqual(r.exit_code,0,r.output)
        self.assertIn("0 cards reformatted",r.output)
        with sqlite3.connect(self.path) as c:
            self.assertEqual(c.execute("SELECT id,deck_id FROM cards ORDER BY id").fetchall(),before)
            self.assertEqual(c.execute("SELECT * FROM learning_xp").fetchall(),xp)
            self.assertEqual(c.execute("SELECT * FROM card_progress").fetchall(),progress)
            self.assertEqual(c.execute("SELECT front,back FROM cards WHERE deck_id=1").fetchone(),("山","yama\nတောင်"))
            self.assertEqual(c.execute("SELECT front,back FROM cards WHERE deck_id=12").fetchone(),("စားသည်","食べます\nたべます"))
            self.assertEqual(c.execute("SELECT front,back FROM cards WHERE deck_id=13").fetchone(),("ရုပ်မြင်သံကြား","テレビ"))
        self.assertIn(b"<ruby>",self.owner.get("/learn/decks/12").data)
        self.assertIn(b"<ruby>",self.student.get(f"/learn/practice/{sid}?item={item}").data)
