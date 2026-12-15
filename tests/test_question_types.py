import unittest,random
from werkzeug.datastructures import MultiDict
from question_types import author,snapshot,read_answer,correct
import json
class QuestionTypeTests(unittest.TestCase):
    def test_matching_and_multi(self):
        for kind,options,key in [("multiple","A\nB\nC","1,3"),("matching","one | 1\ntwo | 2","")]:
            opts,idx=author(MultiDict(dict(kind=kind,options=options,key=key)))
            q=snapshot(dict(id=1,prompt="Test",image=None,options=json.dumps(opts),correct=idx),random.Random(2),False)
            form=MultiDict([("selected",str(v)) for v in q["correct"]]) if kind=="multiple" else MultiDict([("match_"+str(i),str(v)) for i,v in enumerate(q["correct"])])
            self.assertTrue(correct(q,read_answer(q,form)))
    def test_text_and_manual(self):
        opts,i=author(MultiDict(dict(kind="short",key="学校\nがっこう")))
        q=snapshot(dict(id=1,prompt="School",image=None,options=json.dumps(opts),correct=i),random.Random(2),False)
        self.assertTrue(correct(q," 学校 "))
        self.assertFalse(correct(q,"先生"))
