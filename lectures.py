"""Mixed teaching lectures: ordered notes and interactive questions."""
import json,unicodedata,time
from datetime import datetime
from zoneinfo import ZoneInfo
from flask import abort,flash,g,redirect,render_template,request,url_for
ZONE=ZoneInfo("Asia/Yangon")
SCHEMA="""
CREATE TABLE IF NOT EXISTS lectures(
 id INTEGER PRIMARY KEY AUTOINCREMENT, lesson_id INTEGER NOT NULL REFERENCES lessons(id) ON DELETE CASCADE,
 title TEXT NOT NULL,published INTEGER NOT NULL DEFAULT 0 CHECK(published IN (0,1)));
CREATE TABLE IF NOT EXISTS lecture_blocks(
 id INTEGER PRIMARY KEY AUTOINCREMENT,lecture_id INTEGER NOT NULL REFERENCES lectures(id) ON DELETE CASCADE,
 position INTEGER NOT NULL,kind TEXT NOT NULL,body TEXT NOT NULL,options TEXT NOT NULL DEFAULT '[]',answer TEXT NOT NULL DEFAULT 'null');
CREATE TABLE IF NOT EXISTS lecture_completions(
 lecture_id INTEGER NOT NULL REFERENCES lectures(id) ON DELETE CASCADE,student_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
 day TEXT NOT NULL,completed_at INTEGER NOT NULL,PRIMARY KEY(lecture_id,student_id,day));
CREATE TRIGGER IF NOT EXISTS day_on_lecture AFTER INSERT ON lecture_completions
BEGIN INSERT OR IGNORE INTO study_days VALUES(NEW.student_id,NEW.day); END;
"""
KINDS=("note","mcq","true_false","multiple","fill","short")
def normalize(s):return unicodedata.normalize("NFKC",s).strip().casefold()
def list_lectures(con,lid,teacher,uid):
    return con.execute("""SELECT a.*,EXISTS(SELECT 1 FROM lecture_completions p WHERE p.lecture_id=a.id AND p.student_id=?) done
      FROM lectures a WHERE a.lesson_id=? AND (?=1 OR a.published=1) ORDER BY id""",(uid,lid,int(teacher))).fetchall()
def register_lectures(bp,db,require,lesson):
    def get(aid,write=False):
        a=db().execute("SELECT * FROM lectures WHERE id=?",(aid,)).fetchone()
        if not a:abort(404)
        l,c=lesson(a["lesson_id"],write)
        if g.user["role"]=="student" and not a["published"]:abort(403)
        return a,l,c
    def editable(aid):
        if db().execute("SELECT 1 FROM lecture_completions WHERE lecture_id=?",(aid,)).fetchone():abort(409)
    @bp.post("/lessons/<int:lid>/lectures")
    @require("teacher")
    def create_lecture(lid):
        lesson(lid,True)
        title=request.form.get("title","").strip()
        if not 1<=len(title)<=120:abort(400)
        aid=db().execute("INSERT INTO lectures(lesson_id,title) VALUES(?,?)",(lid,title)).lastrowid
        db().commit();return redirect(url_for("learning.lecture",aid=aid))
    @bp.post("/lectures/<int:aid>/publish")
    @require("teacher")
    def publish_lecture(aid):
        get(aid,True)
        published=int(request.form.get("published")=="1")
        if published and not db().execute("SELECT 1 FROM lecture_blocks WHERE lecture_id=?",(aid,)).fetchone():abort(400)
        db().execute("UPDATE lectures SET published=? WHERE id=?",(published,aid));db().commit()
        return redirect(url_for("learning.lecture",aid=aid))
    @bp.get("/lectures/<int:aid>/blocks/new")
    @require("teacher")
    def new_block(aid):
        a,l,c=get(aid,True)
        kind=request.args.get("kind","note")
        if kind not in KINDS: abort(400)
        return render_template("app.html",page="authoring",view="new_block",
            author_back=url_for("learning.lecture",aid=aid),lecture=a,kind=kind)

    @bp.post("/lectures/<int:aid>/blocks")
    @require("teacher")
    def add_block(aid):
        get(aid,True)
        con=db();con.execute("BEGIN IMMEDIATE");editable(aid)
        kind=request.form.get("kind");body=request.form.get("body","").strip()
        if kind not in KINDS or not 1<=len(body)<=12000:abort(400)
        opts=[];answer=None
        if kind in ("mcq","multiple","true_false"):
            opts=["True","False"] if kind=="true_false" else [x.strip() for x in request.form.get("options","").splitlines() if x.strip()]
            if not 2<=len(opts)<=8 or len(set(opts))!=len(opts) or any(len(x)>500 for x in opts):abort(400)
            try:ans=sorted(set(int(x.strip())-1 for x in request.form.get("answer","").split(",")))
            except ValueError:abort(400)
            if not ans or min(ans)<0 or max(ans)>=len(opts) or (kind!="multiple" and len(ans)!=1):abort(400)
            answer=ans if kind=="multiple" else ans[0]
        elif kind in ("fill","short"):
            answer=[normalize(x) for x in request.form.get("answer","").splitlines() if x.strip()]
            if not answer or any(len(x)>500 for x in answer):abort(400)
        pos=con.execute("SELECT COALESCE(MAX(position),0)+1 FROM lecture_blocks WHERE lecture_id=?",(aid,)).fetchone()[0]
        con.execute("INSERT INTO lecture_blocks(lecture_id,position,kind,body,options,answer) VALUES(?,?,?,?,?,?)",(aid,pos,kind,body,json.dumps(opts,ensure_ascii=False),json.dumps(answer,ensure_ascii=False)))
        con.commit();return redirect(url_for("learning.lecture",aid=aid))
    @bp.post("/lectures/<int:aid>/blocks/<int:bid>/delete")
    @require("teacher")
    def delete_block(aid,bid):
        get(aid,True);con=db();con.execute("BEGIN IMMEDIATE");editable(aid)
        con.execute("DELETE FROM lecture_blocks WHERE id=? AND lecture_id=?",(bid,aid))
        if not con.execute("SELECT 1 FROM lecture_blocks WHERE lecture_id=?",(aid,)).fetchone():con.execute("UPDATE lectures SET published=0 WHERE id=?",(aid,))
        con.commit();return redirect(url_for("learning.lecture",aid=aid))
    @bp.route("/lectures/<int:aid>",methods=["GET","POST"])
    @require()
    def lecture(aid):
        a,l,c=get(aid);con=db();teacher=g.user["role"]=="teacher";uid=g.user["id"]
        if request.method=="POST":
            if teacher:abort(403)
            con.execute("BEGIN IMMEDIATE")
        rows=con.execute("SELECT * FROM lecture_blocks WHERE lecture_id=? ORDER BY position,id",(aid,)).fetchall()
        blocks=[dict(r,options=json.loads(r["options"]),key=json.loads(r["answer"])) for r in rows]
        feedback={};saved={}
        if request.method=="POST":
            if not blocks:abort(409)
            for b in blocks:
                field="b"+str(b["id"]);kind=b["kind"]
                if kind=="note":continue
                if kind=="multiple":
                    raw=request.form.getlist(field,type=int);ok=sorted(set(raw))==b["key"];saved[b["id"]]=raw
                elif kind in ("mcq","true_false"):
                    raw=request.form.get(field,type=int);ok=raw==b["key"];saved[b["id"]]=raw
                else:
                    raw=request.form.get(field,"")[:500];ok=normalize(raw) in b["key"];saved[b["id"]]=raw
                feedback[b["id"]]=ok
            if all(feedback.values()):
                ts=int(time.time());day=datetime.now(ZONE).date().isoformat()
                con.execute("INSERT OR IGNORE INTO lecture_completions VALUES(?,?,?,?)",(aid,uid,day,ts))
                con.execute("INSERT OR IGNORE INTO learning_xp(student_id,level,source,source_id,amount,earned_at) VALUES(?,?,?,?,?,?)",(uid,c["level"],"lecture",str(aid),10,ts))
                con.commit();flash("Lecture complete!");return redirect(url_for("learning.lecture",aid=aid))
            con.rollback();flash("Review the marked questions and try again.")
        done=bool(con.execute("SELECT 1 FROM lecture_completions WHERE lecture_id=? AND student_id=?",(aid,uid)).fetchone())
        if not teacher:
            for b in blocks:b.pop("key",None)
        return render_template("app.html",page="lecture",lecture=a,lesson=l,course=c,blocks=blocks,teacher=teacher,feedback=feedback,saved=saved,done=done)
