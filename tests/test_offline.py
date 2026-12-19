import sqlite3
import time
import unittest
import test_learning

class OfflineTests(unittest.TestCase):
    setUp=test_learning.LearningTests.setUp
    tearDown=test_learning.LearningTests.tearDown
    post=test_learning.LearningTests.post
    code=test_learning.LearningTests.code
    invite=test_learning.LearningTests.invite
    activate=test_learning.LearningTests.activate
    create_content=test_learning.LearningTests.create_content
    publish=test_learning.LearningTests.publish

    def test_pack_sync_and_revocation(self):
        self.activate(self.student,self.invite())
        self.create_content();self.publish()
        self.assertEqual(self.student.get("/learn/offline-pack").json["cards"],[])
        self.post(self.owner,"/learn/courses/1/enroll",student_id=2)
        pack=self.student.get("/learn/offline-pack").json
        self.assertEqual(pack["cards"][0]["front"],"学校")
        event={"key":"review-1","card_id":pack["cards"][0]["id"],"known":1,"time":int(time.time())}
        payload={"scope":pack["scope"],"events":[event]}
        self.assertEqual(self.student.post("/learn/offline-sync",json=payload).status_code,400)
        def sync():
            return self.student.post("/learn/offline-sync",json=payload,headers={"X-CSRF-Token":pack["csrf"]})
        self.assertEqual(sync().json["accepted"],["review-1"])
        self.assertEqual(sync().json["accepted"],["review-1"])
        with sqlite3.connect(self.path) as con:
            self.assertEqual(con.execute("SELECT COUNT(*) FROM learning_xp").fetchone()[0],1)
            self.assertEqual(con.execute("SELECT COUNT(*) FROM studied_decks").fetchone()[0],1)
            self.assertEqual(con.execute("SELECT COUNT(*) FROM study_days").fetchone()[0],1)
        self.post(self.owner,"/learn/courses/1/enroll",student_id=2,action="remove")
        self.assertEqual(sync().json["rejected"],["review-1"])
        self.assertEqual(self.student.get("/learn/offline-pack").json["cards"],[])
