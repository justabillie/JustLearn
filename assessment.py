from question_types import author as author_question, snapshot as question_snapshot, read_answer, correct as answer_correct, display_answer
"""Teacher-authored assessments and assignments, server-side scoring."""
import io
import json
import random
from n5_reader import display_items, BookUnavailable
import time
from datetime import datetime
from flask import abort, flash, g, redirect, render_template, request, send_file, url_for
from practice import ZONE, timestamp

SCHEMA = """
CREATE TABLE IF NOT EXISTS exams (
 id INTEGER PRIMARY KEY, course_id INTEGER NOT NULL REFERENCES courses(id),
 title TEXT NOT NULL, opens INTEGER NOT NULL, closes INTEGER,
 minutes INTEGER NOT NULL CHECK(minutes BETWEEN 1 AND 180),
 max_attempts INTEGER NOT NULL CHECK(max_attempts BETWEEN 1 AND 50),
 pass_mark INTEGER NOT NULL CHECK(pass_mark BETWEEN 0 AND 100),
 required INTEGER NOT NULL DEFAULT 1, retake INTEGER NOT NULL DEFAULT 1,
 published INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS questions (
 id INTEGER PRIMARY KEY, exam_id INTEGER NOT NULL REFERENCES exams(id),
 prompt TEXT NOT NULL, image BLOB, options TEXT NOT NULL, correct INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS attempts (
 id INTEGER PRIMARY KEY, exam_id INTEGER NOT NULL REFERENCES exams(id),
 student_id INTEGER NOT NULL REFERENCES users(id), number INTEGER NOT NULL,
 started INTEGER NOT NULL, deadline INTEGER NOT NULL, submitted INTEGER,
 snapshot TEXT NOT NULL, answers TEXT NOT NULL DEFAULT '{}',
 correct_count INTEGER, total INTEGER, passed INTEGER, threshold INTEGER NOT NULL,
 UNIQUE(exam_id,student_id,number)
);
CREATE UNIQUE INDEX IF NOT EXISTS one_open_attempt ON attempts(exam_id,student_id) WHERE submitted IS NULL;
CREATE TABLE IF NOT EXISTS exam_distribution (
 exam_id INTEGER PRIMARY KEY REFERENCES exams(id) ON DELETE CASCADE,
 restricted INTEGER NOT NULL DEFAULT 1 CHECK(restricted IN (0,1)),
 workbook TEXT UNIQUE
);
CREATE TABLE IF NOT EXISTS exam_recipients (
 exam_id INTEGER NOT NULL REFERENCES exam_distribution(exam_id) ON DELETE CASCADE,
 student_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
 PRIMARY KEY(exam_id,student_id)
);
CREATE TABLE IF NOT EXISTS exam_reviews (
 attempt_id INTEGER PRIMARY KEY REFERENCES attempts(id) ON DELETE CASCADE,
 score INTEGER NOT NULL CHECK(score>=0),
 feedback TEXT NOT NULL,
 reviewer_id INTEGER NOT NULL,
 released INTEGER
);
CREATE TABLE IF NOT EXISTS assignments (
 id INTEGER PRIMARY KEY, course_id INTEGER NOT NULL REFERENCES courses(id),
 title TEXT NOT NULL, instructions TEXT NOT NULL, image BLOB,
 due INTEGER, published INTEGER NOT NULL DEFAULT 0, required INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS individual_assignments (
 assignment_id INTEGER PRIMARY KEY REFERENCES assignments(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS assignment_recipients (
 assignment_id INTEGER NOT NULL REFERENCES individual_assignments(assignment_id) ON DELETE CASCADE,
 student_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
 PRIMARY KEY(assignment_id,student_id)
);
CREATE TABLE IF NOT EXISTS submissions (
 id INTEGER PRIMARY KEY, assignment_id INTEGER NOT NULL REFERENCES assignments(id),
 student_id INTEGER NOT NULL REFERENCES users(id), text TEXT NOT NULL, image BLOB,
 submitted INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','accepted','returned')),
 feedback TEXT NOT NULL DEFAULT '', reviewed INTEGER
);
CREATE TABLE IF NOT EXISTS exam_policy (
 exam_id INTEGER PRIMARY KEY REFERENCES exams(id),
 draw_count INTEGER NOT NULL DEFAULT 0 CHECK(draw_count BETWEEN 0 AND 500),
 manual INTEGER NOT NULL DEFAULT 0 CHECK(manual IN (0,1)),
 practice INTEGER NOT NULL DEFAULT 0 CHECK(practice IN (0,1))
);
CREATE TABLE IF NOT EXISTS attempt_feedback (
 attempt_id INTEGER PRIMARY KEY REFERENCES attempts(id) ON DELETE CASCADE,
 feedback TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS exam_categories (
 exam_id INTEGER PRIMARY KEY REFERENCES exams(id), lesson_id INTEGER NOT NULL REFERENCES lessons(id)
);
CREATE TABLE IF NOT EXISTS assignment_categories (
 assignment_id INTEGER PRIMARY KEY REFERENCES assignments(id), lesson_id INTEGER NOT NULL REFERENCES lessons(id)
);
CREATE TABLE IF NOT EXISTS course_progression (
 course_id INTEGER PRIMARY KEY REFERENCES courses(id),
 next_id INTEGER NOT NULL REFERENCES courses(id), CHECK(course_id<>next_id)
);
"""
RNG=random.SystemRandom()
def now(): return int(time.time())

def exam_audience_sql(eid,student):
    return f"""(NOT EXISTS(SELECT 1 FROM exam_distribution ed WHERE ed.exam_id={eid} AND ed.restricted=1)
         OR EXISTS(SELECT 1 FROM exam_recipients er WHERE er.exam_id={eid} AND er.student_id={student}))"""

def score_xp(score,total):
    return (200*score+total)//(2*total) if total else 0

def assignment_audience_sql(assignment_id,student_id):
    # An explicit marker keeps an empty recipient list private after account deletion.
    return f"""(NOT EXISTS(SELECT 1 FROM individual_assignments ia WHERE ia.assignment_id={assignment_id})
        OR EXISTS(SELECT 1 FROM assignment_recipients ar
          WHERE ar.assignment_id={assignment_id} AND ar.student_id={student_id}))"""

def assignment_visible(con,aid,student):
    return bool(con.execute(f"SELECT 1 FROM assignments a WHERE a.id=? AND {assignment_audience_sql('a.id','?')}",
                            (aid,student)).fetchone())
def parse_date(name,required=False):
    value=request.form.get(name,"")
    if not value:
        if required: raise ValueError("Choose a date and time.")
        return None
    return int(datetime.strptime(value,"%Y-%m-%dT%H:%M").replace(tzinfo=ZONE).timestamp())

def local_date(t):
    return datetime.fromtimestamp(t,ZONE).strftime("%Y-%m-%dT%H:%M") if t else ""

def register_assessment(bp,db,require,course,value,image):
    def uid(): return g.user["id"]
    def assessment_parent(kind,item_id,cid):
        table,key=("exam_categories","exam_id") if kind=="exam" else ("assignment_categories","assignment_id")
        row=db().execute("SELECT lesson_id FROM "+table+" WHERE "+key+"=?",(item_id,)).fetchone()
        return url_for("learning.assessments",cid=cid,lid=row[0]) if row else url_for("learning.assessments",cid=cid)
    def page(view,**kw): return render_template("app.html",page="assessment",view=view,fmt=timestamp,local_date=local_date,now=now(),**kw)
    def exam(eid,write=False):
        e=db().execute("SELECT e.*,ed.workbook,COALESCE(ed.restricted,0) restricted,COALESCE(p.draw_count,0) draw_count,COALESCE(p.manual,0) manual,COALESCE(p.practice,1) practice FROM exams e LEFT JOIN exam_distribution ed ON ed.exam_id=e.id LEFT JOIN exam_policy p ON p.exam_id=e.id WHERE e.id=?",(eid,)).fetchone()
        if not e: abort(404)
        c=course(e["course_id"],write)
        if g.user["role"]=="student":
            if not e["published"]: abort(403)
            if e["restricted"] and not db().execute("SELECT 1 FROM exam_recipients WHERE exam_id=? AND student_id=?",(eid,uid())).fetchone(): abort(403)
        return e,c
    def assignment(aid,write=False):
        a=db().execute("SELECT * FROM assignments WHERE id=?",(aid,)).fetchone()
        if not a: abort(404)
        c=course(a["course_id"],write)
        if g.user["role"]=="student" and (not a["published"] or not assignment_visible(db(),aid,uid())): abort(403)
        return a,c
    def course_students(cid):
        return db().execute("""SELECT u.id,u.name,u.username,EXISTS(SELECT 1 FROM profile_photos ph WHERE ph.user_id=u.id) AS has_photo FROM users u
            JOIN enrollments e ON e.student_id=u.id WHERE e.course_id=? AND u.role='student'
            AND NOT EXISTS(SELECT 1 FROM archived_students x WHERE x.user_id=u.id)
            ORDER BY u.name,u.id""",(cid,)).fetchall()
    def audience_selection(cid):
        mode=request.form.get("audience","all")
        if mode not in ("all","selected"): raise ValueError("Choose a valid audience.")
        if mode=="all": return mode,set()
        try: selected={int(s) for s in request.form.getlist("student_ids")}
        except ValueError: raise ValueError("Choose valid students.")
        if not selected or not selected.issubset({s["id"] for s in course_students(cid)}):
            raise ValueError("Select at least one student enrolled in this course.")
        return mode,selected
    def save_audience(con,aid,mode,selected):
        con.execute("DELETE FROM individual_assignments WHERE assignment_id=?",(aid,))
        if mode=="selected":
            con.execute("INSERT INTO individual_assignments(assignment_id) VALUES(?)",(aid,))
            con.executemany("INSERT INTO assignment_recipients(assignment_id,student_id) VALUES(?,?)",
                            [(aid,sid) for sid in selected])
    def category_id(cid,kind):
        lid=request.form.get("lid",type=int)
        if lid and not db().execute("SELECT 1 FROM lessons l JOIN category_rules r ON r.lesson_id=l.id WHERE l.id=? AND l.course_id=? AND r.kind=?",(lid,cid,kind)).fetchone(): abort(400)
        return lid
    def policy_fields():
        count=int(request.form.get("draw_count","0"))
        if not 0<=count<=500: raise ValueError("Question count must be 0–500.")
        return count,int(request.form.get("manual")=="1"),int(request.form.get("practice")=="1")
    def attempt(tid):
        t=db().execute("SELECT * FROM attempts WHERE id=? AND student_id=?",(tid,uid())).fetchone()
        if not t: abort(404)
        exam(t["exam_id"])
        return t
    def award(student,level,source,source_id,amount):
        db().execute("INSERT OR IGNORE INTO learning_xp(student_id,level,source,source_id,amount,earned_at) VALUES(?,?,?,?,?,?)",(student,level,source,str(source_id),amount,now()))
    def unlock(student,cid):
        con=db()
        link=con.execute("SELECT next_id FROM course_progression WHERE course_id=?",(cid,)).fetchone()
        if not link: return False
        dest=con.execute("SELECT * FROM courses WHERE id=? AND published=1",(link["next_id"],)).fetchone()
        if not dest: return False
        # Require at least one required published assessment; all published learning sets must have been studied.
        if not con.execute(f"""SELECT 1 FROM exams e WHERE e.course_id=? AND e.required=1 AND e.published=1
          AND {exam_audience_sql('e.id','?')}
          UNION ALL SELECT 1 FROM assignments a WHERE a.course_id=? AND a.required=1 AND a.published=1
          AND {assignment_audience_sql('a.id','?')}""",(cid,student,cid,student)).fetchone(): return False
        if con.execute("""SELECT 1 FROM decks d JOIN lessons l ON l.id=d.lesson_id WHERE l.course_id=? AND d.published=1
          AND NOT EXISTS(SELECT 1 FROM studied_decks s WHERE s.student_id=? AND s.deck_id=d.id)""",(cid,student)).fetchone(): return False
        if con.execute(f"""SELECT 1 FROM exams e WHERE e.course_id=? AND e.required=1 AND e.published=1
          AND {exam_audience_sql('e.id','?')} AND NOT EXISTS
          (SELECT 1 FROM attempts a WHERE a.student_id=? AND a.exam_id=e.id AND a.passed=1)""",(cid,student,student)).fetchone(): return False
        if con.execute(f"""SELECT 1 FROM assignments a WHERE a.course_id=? AND a.required=1 AND a.published=1
          AND {assignment_audience_sql('a.id','?')} AND NOT EXISTS
          (SELECT 1 FROM submissions s WHERE s.student_id=? AND s.assignment_id=a.id AND s.status='accepted')""",(cid,student,student)).fetchone(): return False
        con.execute("INSERT OR IGNORE INTO enrollments(course_id,student_id) VALUES(?,?)",(dest["id"],student))
        return True
    def finish(t):
        if t["submitted"]: return
        items=json.loads(t["snapshot"]);answers=json.loads(t["answers"])
        correct=sum(answer_correct(q,answers.get(str(i))) for i,q in enumerate(items))
        total=len(items);passed=int(total>0 and correct*100>=t["threshold"]*total)
        con=db()
        con.execute("UPDATE attempts SET submitted=?,correct_count=?,total=?,passed=? WHERE id=? AND submitted IS NULL",(now(),correct,total,passed,t["id"]))
        e=con.execute("SELECT e.*,c.level FROM exams e JOIN courses c ON c.id=e.course_id WHERE e.id=?",(t["exam_id"],)).fetchone()
        if any(q.get("manual") for q in items):
            con.execute("UPDATE attempts SET passed=NULL WHERE id=?",(t["id"],))
            return
        if passed:
            award(t["student_id"],e["level"],"exam_pass",e["id"],50)
            unlock(t["student_id"],e["course_id"])
    def expire_student():
        con=db()
        con.execute("BEGIN IMMEDIATE")
        for t in con.execute("SELECT * FROM attempts WHERE student_id=? AND submitted IS NULL AND deadline<=?",(uid(),now())).fetchall():
            finish(t)
        # Re-evaluate configured progression after final set completion.
        for r in con.execute("SELECT course_id FROM enrollments WHERE student_id=?",(uid(),)).fetchall(): unlock(uid(),r["course_id"])
        con.commit()

    @bp.get("/assessments")
    @require()
    def assessments():
        teacher=g.user["role"]=="teacher"
        if not teacher: expire_student()
        if teacher:
            courses=db().execute("SELECT * FROM courses WHERE ?=1 OR teacher_id=? ORDER BY level DESC,id",(g.user["owner"],uid())).fetchall()
        else:
            courses=db().execute("SELECT c.* FROM courses c JOIN enrollments e ON e.course_id=c.id WHERE e.student_id=? AND c.published=1 ORDER BY c.level DESC,c.id",(uid(),)).fetchall()
        cid=request.args.get("cid",type=int);lid=request.args.get("lid",type=int);category=None
        if cid: course(cid)
        if lid:
            category=db().execute("SELECT l.*,r.kind FROM lessons l JOIN category_rules r ON r.lesson_id=l.id WHERE l.id=? AND l.course_id=?",(lid,cid)).fetchone()
            if not category or category["kind"] not in ("tests","assignments"): abort(404)
        groups=[];students_by_course={}
        for c in courses:
            if cid and c["id"]!=cid: continue
            exams=db().execute(f"""SELECT e.* FROM exams e WHERE e.course_id=? AND
                (?=1 OR (e.published=1 AND {exam_audience_sql('e.id','?')})) ORDER BY e.opens,e.id""",(c["id"],int(teacher),uid())).fetchall()
            if teacher:
                tasks=db().execute("""SELECT a.*,EXISTS(SELECT 1 FROM individual_assignments i
                    WHERE i.assignment_id=a.id) AS individual FROM assignments a WHERE a.course_id=? ORDER BY a.due,a.id""",(c["id"],)).fetchall()
                students_by_course[c["id"]]=course_students(c["id"])
            else:
                tasks=db().execute(f"""SELECT a.* FROM assignments a WHERE a.course_id=? AND a.published=1
                    AND {assignment_audience_sql('a.id','?')} ORDER BY a.due,a.id""",(c["id"],uid())).fetchall()
            if category:
                exams=[e for e in exams if category["kind"]=="tests" and db().execute("SELECT 1 FROM exam_categories WHERE exam_id=? AND lesson_id=?",(e["id"],lid)).fetchone()]
                tasks=[t for t in tasks if category["kind"]=="assignments" and db().execute("SELECT 1 FROM assignment_categories WHERE assignment_id=? AND lesson_id=?",(t["id"],lid)).fetchone()]
            groups.append((c,exams,tasks))
        return page("index",groups=groups,teacher=teacher,category=category,parent_course_id=cid,parent_lesson_id=lid,students_by_course=students_by_course)

    def exam_fields():
        title=value("title",120);opens=parse_date("opens",True);closes=parse_date("closes")
        minutes=int(request.form.get("minutes","15"));limit=int(request.form.get("max_attempts","1"));mark=int(request.form.get("pass_mark","70"))
        if not 1<=minutes<=180 or not 1<=limit<=50 or not 0<=mark<=100 or (closes and closes<=opens): raise ValueError("Check exam settings and dates.")
        return (title,opens,closes,minutes,limit,mark,int(request.form.get("required")=="1"),int(request.form.get("retake")=="1"))

    def author(view,back,**kw):
        return render_template("app.html",page="authoring",view=view,author_back=back,
                               local_date=local_date,now=now(),**kw)

    def author_lesson(cid,kind):
        lid=request.args.get("lid",type=int)
        if lid and not db().execute("SELECT 1 FROM lessons l JOIN category_rules r ON r.lesson_id=l.id WHERE l.id=? AND l.course_id=? AND r.kind=?",(lid,cid,kind)).fetchone():
            abort(404)
        return lid

    @bp.get("/courses/<int:cid>/tests/new")
    @require("teacher")
    def new_test(cid):
        c=course(cid,True);lid=author_lesson(cid,"tests")
        return author("new_test",url_for("learning.lesson_detail",lid=lid) if lid else url_for("learning.assessments",cid=cid),course=c,lid=lid)

    @bp.get("/exams/<int:eid>/settings")
    @require("teacher")
    def test_settings(eid):
        e,c=exam(eid,True)
        return author("test_settings",url_for("learning.exam_detail",eid=eid),exam=e,course=c)

    @bp.get("/exams/<int:eid>/questions/new")
    @require("teacher")
    def new_question(eid):
        e,c=exam(eid,True)
        kind=request.args.get("kind","mcq")
        if kind not in ("mcq","true_false","multiple","matching","fill","short","essay"): abort(400)
        locked=bool(db().execute("SELECT 1 FROM attempts WHERE exam_id=?",(eid,)).fetchone())
        return author("new_question",url_for("learning.exam_detail",eid=eid),exam=e,kind=kind,locked=locked)

    @bp.get("/courses/<int:cid>/assignments/new")
    @require("teacher")
    def new_assignment(cid):
        c=course(cid,True);lid=author_lesson(cid,"assignments")
        return author("new_assignment",url_for("learning.lesson_detail",lid=lid) if lid else url_for("learning.assessments",cid=cid),
                      course=c,lid=lid,students=course_students(cid))

    @bp.route("/assignments/<int:aid>/settings",methods=["GET","POST"])
    @require("teacher")
    def assignment_settings(aid):
        a,c=assignment(aid,True)
        if request.method=="POST":
            try:
                title=value("title",120);instructions=value("instructions",8000,False)
                pic=image("prompt",a["image"]);due=parse_date("due")
                if not (instructions or pic): raise ValueError("Add instructions or an image.")
            except ValueError as ex:
                flash(str(ex));return redirect(url_for("learning.assignment_settings",aid=aid))
            con=db();con.execute("BEGIN IMMEDIATE")
            if con.execute("SELECT 1 FROM submissions WHERE assignment_id=?",(aid,)).fetchone():
                con.rollback();flash("Assignment settings are locked after a submission.");return redirect(url_for("learning.assignment_detail",aid=aid))
            con.execute("UPDATE assignments SET title=?,instructions=?,image=?,due=?,required=?,published=? WHERE id=?",
                        (title,instructions,pic,due,int(request.form.get("required")=="1"),int(request.form.get("published")=="1"),aid))
            con.commit();return redirect(url_for("learning.assignment_detail",aid=aid))
        return author("assignment_settings",url_for("learning.assignment_detail",aid=aid),assignment=a,course=c)

    @bp.post("/courses/<int:cid>/exams")
    @require("teacher")
    def create_exam(cid):
        course(cid,True)
        try: fields=exam_fields();policy=policy_fields()
        except ValueError as e:
            flash(str(e))
            if request.form.get("builder")=="1": return redirect(url_for("learning.new_test",cid=cid,lid=request.form.get("lid",type=int)))
            return redirect(url_for("learning.assessments"))
        eid=db().execute("INSERT INTO exams(course_id,title,opens,closes,minutes,max_attempts,pass_mark,required,retake) VALUES(?,?,?,?,?,?,?,?,?)",(cid,*fields)).lastrowid
        db().execute("INSERT INTO exam_policy VALUES(?,?,?,?)",(eid,*policy))
        lid=category_id(cid,"tests")
        if lid: db().execute("INSERT INTO exam_categories VALUES(?,?)",(eid,lid))
        db().commit()
        if request.form.get("builder")=="1": return redirect(url_for("learning.new_question",eid=eid))
        return redirect(url_for("learning.exam_detail",eid=eid))

    def close_expired(eid):
        con=db()
        for row in con.execute("SELECT * FROM attempts WHERE exam_id=? AND submitted IS NULL AND deadline<=?",(eid,now())).fetchall():
            finish(row)

    @bp.post("/exams/<int:eid>/access")
    @require("teacher")
    def exam_access(eid):
        con=db();con.execute("BEGIN IMMEDIATE")
        e,c=exam(eid,True)
        close_expired(eid)
        if con.execute("SELECT 1 FROM attempts WHERE exam_id=? AND submitted IS NULL",(eid,)).fetchone():
            con.commit();flash("Wait for active attempts to finish before changing access.")
            return redirect(url_for("learning.exam_detail",eid=eid))
        action=request.form.get("access")
        if action=="close":
            con.execute("UPDATE exams SET published=0 WHERE id=?",(eid,))
            con.commit();flash("Test closed. Released results are still available.")
            return redirect(url_for("learning.exam_detail",eid=eid))
        if action not in ("open","schedule","draft") or "audience" not in request.form: abort(400)
        try:
            mode,selected=audience_selection(c["id"])
            start=now() if action=="open" else parse_date("opens",action=="schedule") or now()
            if action=="schedule" and start<=now(): raise ValueError("Choose a future time or use Open now.")
            end=parse_date("closes")
            if end and end<=max(start,now()): raise ValueError("Choose a closing time after opening, or clear it.")
            minutes=int(request.form.get("minutes","0"))
            limit=int(request.form.get("max_attempts","0"))
            if not (1<=minutes<=180 and 1<=limit<=50): raise ValueError("Use 1–180 minutes and 1–50 attempts.")
            size=con.execute("SELECT COUNT(*) FROM questions WHERE exam_id=?",(eid,)).fetchone()[0]
            if action!="draft" and (size<max(e["draw_count"],1) or (e["workbook"] and size!=30)):
                raise ValueError("Check the question count before opening.")
        except ValueError as error:
            con.commit();flash(str(error));return redirect(url_for("learning.exam_detail",eid=eid))
        con.execute("""INSERT INTO exam_distribution(exam_id,restricted) VALUES(?,?)
            ON CONFLICT(exam_id) DO UPDATE SET restricted=excluded.restricted""",(eid,int(mode=="selected")))
        con.execute("DELETE FROM exam_recipients WHERE exam_id=?",(eid,))
        if selected:
            con.executemany("INSERT INTO exam_recipients VALUES(?,?)",[(eid,s) for s in selected])
        con.execute("UPDATE exams SET opens=?,closes=?,minutes=?,max_attempts=?,published=? WHERE id=?",
                    (start,end,minutes,limit,int(action!="draft"),eid))
        con.commit();flash("Draft saved." if action=="draft" else "Test scheduled." if start>now() else "Test opened.")
        return redirect(url_for("learning.exam_detail",eid=eid))

    @bp.get("/exams/<int:eid>/preview")
    @require("teacher")
    def preview_exam(eid):
        e,c=exam(eid,True)
        items=[question_snapshot(q,RNG,e["manual"]) for q in db().execute("SELECT * FROM questions WHERE exam_id=? ORDER BY id",(eid,))]
        if e["workbook"]:
            try: visuals=display_items(items)
            except BookUnavailable: visuals=None
            return page("preview",exam=e,items=items,visuals=visuals,answers={},preview=True)
        return page("preview",exam=e,items=items,answers={},display_answer=display_answer,preview=True)

    @bp.get("/exams/<int:eid>")
    @require()
    def exam_detail(eid):
        e,c=exam(eid)
        if g.user["role"]=="teacher":
            if db().execute("SELECT 1 FROM attempts WHERE exam_id=? AND submitted IS NULL AND deadline<=?",(eid,now())).fetchone():
                db().execute("BEGIN IMMEDIATE");close_expired(eid);db().commit()
            selected={r[0] for r in db().execute("SELECT student_id FROM exam_recipients WHERE exam_id=?",(eid,))}
            questions=db().execute("SELECT id,prompt,options,correct,image IS NOT NULL AS has_image FROM questions WHERE exam_id=? ORDER BY id",(eid,)).fetchall()
            rows=db().execute("""SELECT a.*,u.name,
                EXISTS(SELECT 1 FROM profile_photos p WHERE p.user_id=u.id
                    AND NOT EXISTS(SELECT 1 FROM archived_students x WHERE x.user_id=u.id)) AS has_photo
                FROM attempts a JOIN users u ON u.id=a.student_id WHERE a.exam_id=? ORDER BY a.started DESC""",(eid,)).fetchall()
            return page("exam_teacher",exam=e,course=c,selected=selected,students=course_students(c["id"]),questions=questions,rows=rows,decode=json.loads,assessment_parent=assessment_parent("exam",e["id"],c["id"]))
        expire_student()
        rows=db().execute("SELECT * FROM attempts WHERE exam_id=? AND student_id=? ORDER BY number DESC",(eid,uid())).fetchall()
        active=next((r for r in rows if not r["submitted"]),None)
        allowed=e["opens"]<=now() and (e["closes"] is None or now()<e["closes"]) and len(rows)<e["max_attempts"] and not any(r["submitted"] and r["passed"] is None for r in rows) and (e["practice"] or not any(r["passed"]==1 for r in rows))
        return page("exam_student",exam=e,course=c,rows=rows,active=active,allowed=allowed,assessment_parent=assessment_parent("exam",e["id"],c["id"]))

    @bp.post("/exams/<int:eid>/edit")
    @require("teacher")
    def edit_exam(eid):
        e,c=exam(eid,True)
        try: fields=exam_fields();policy=policy_fields()
        except ValueError as ex: flash(str(ex));return redirect(url_for("learning.exam_detail",eid=eid))
        con=db();con.execute("BEGIN IMMEDIATE")
        published=int(request.form.get("published")=="1")
        if e["workbook"]:
            policy=(0,1,policy[2])
            published=e["published"]
        if published and con.execute("SELECT COUNT(*) FROM questions WHERE exam_id=?",(eid,)).fetchone()[0]<max(1,policy[0]):
            con.rollback();flash("Add enough questions for the configured test size before publishing.");return redirect(url_for("learning.exam_detail",eid=eid))
        if con.execute("SELECT 1 FROM attempts WHERE exam_id=? AND submitted IS NULL",(eid,)).fetchone():
            con.rollback();flash("Wait until active attempts are submitted or expired.");return redirect(url_for("learning.exam_detail",eid=eid))
        con.execute("UPDATE exams SET title=?,opens=?,closes=?,minutes=?,max_attempts=?,pass_mark=?,required=?,retake=?,published=? WHERE id=?",(*fields,published,eid))
        con.execute("INSERT INTO exam_policy VALUES(?,?,?,?) ON CONFLICT(exam_id) DO UPDATE SET draw_count=excluded.draw_count,manual=excluded.manual,practice=excluded.practice",(eid,*policy))
        con.commit();return redirect(url_for("learning.exam_detail",eid=eid))

    @bp.post("/exams/<int:eid>/publish")
    @require("teacher")
    def publish_test(eid):
        e,c=exam(eid,True)
        if e["workbook"]: return redirect(url_for("learning.exam_detail",eid=eid))
        con=db();con.execute("BEGIN IMMEDIATE")
        if con.execute("SELECT 1 FROM attempts WHERE exam_id=? AND submitted IS NULL",(eid,)).fetchone():
            con.rollback();flash("Wait until active attempts are submitted or expired.")
        elif not e["published"] and con.execute("SELECT COUNT(*) FROM questions WHERE exam_id=?",(eid,)).fetchone()[0]<max(1,e["draw_count"]):
            con.rollback();flash("Add enough questions before publishing.")
        else:
            con.execute("UPDATE exams SET published=? WHERE id=?",(int(not e["published"]),eid));con.commit()
        return redirect(url_for("learning.exam_detail",eid=eid))

    @bp.post("/exams/<int:eid>/questions")
    @require("teacher")
    def add_question(eid):
        e,c=exam(eid,True)
        if e["workbook"]: abort(409)
        try:
            prompt=value("prompt",6000,False);pic=image("question")
            if not (prompt or pic):raise ValueError("Enter question text or an image.")
            options,correct=author_question(request.form)
        except ValueError as ex:
            flash(str(ex))
            if request.form.get("builder")=="1": return redirect(url_for("learning.new_question",eid=eid,kind=request.form.get("kind","mcq")))
            return redirect(url_for("learning.exam_detail",eid=eid))
        con=db();con.execute("BEGIN IMMEDIATE")
        if con.execute("SELECT 1 FROM attempts WHERE exam_id=?",(eid,)).fetchone():
            con.rollback();flash("Question bank is locked after the first attempt. Create a new test for changes.");return redirect(url_for("learning.exam_detail",eid=eid))
        con.execute("INSERT INTO questions(exam_id,prompt,image,options,correct) VALUES(?,?,?,?,?)",(eid,prompt,pic,json.dumps(options,ensure_ascii=False),correct))
        con.commit()
        if request.form.get("builder")=="1": return redirect(url_for("learning.exam_detail",eid=eid))
        return redirect(url_for("learning.exam_detail",eid=eid))

    @bp.post("/questions/<int:qid>/delete")
    @require("teacher")
    def delete_question(qid):
        q=db().execute("SELECT * FROM questions WHERE id=?",(qid,)).fetchone()
        if not q: abort(404)
        if exam(q["exam_id"],True)[0]["workbook"]: abort(409)
        con=db();con.execute("BEGIN IMMEDIATE")
        if con.execute("SELECT 1 FROM attempts WHERE exam_id=?",(q["exam_id"],)).fetchone():
            con.rollback();flash("Questions cannot be deleted after attempts begin.")
        else:
            con.execute("DELETE FROM questions WHERE id=?",(qid,))
            if not con.execute("SELECT 1 FROM questions WHERE exam_id=?",(q["exam_id"],)).fetchone():
                con.execute("UPDATE exams SET published=0 WHERE id=?",(q["exam_id"],))
            con.commit()
        return redirect(url_for("learning.exam_detail",eid=q["exam_id"]))

    @bp.get("/questions/<int:qid>/image")
    @require()
    def question_image(qid):
        q=db().execute("SELECT * FROM questions WHERE id=?",(qid,)).fetchone()
        if not q or not q["image"]: abort(404)
        exam(q["exam_id"])
        if g.user["role"]=="student":
            rows=db().execute("SELECT snapshot FROM attempts WHERE exam_id=? AND student_id=?",(q["exam_id"],uid())).fetchall()
            if not any(any(i["qid"]==qid for i in json.loads(r["snapshot"])) for r in rows): abort(403)
        return send_file(io.BytesIO(q["image"]),mimetype="image/png",max_age=0)

    @bp.post("/exams/<int:eid>/start")
    @require("student")
    def start_exam(eid):
        # Fetch before taking the database writer lock or starting the timer.
        e,_=exam(eid)
        if e["workbook"] and e["opens"]<=now() and (not e["closes"] or e["closes"]>now()):
            refs=[json.loads(q["options"]) for q in db().execute("SELECT options FROM questions WHERE exam_id=? ORDER BY id",(eid,))]
            try: display_items(refs)
            except BookUnavailable:
                flash("Questions could not load. Please try again. No new attempt was used.")
                return redirect(url_for("learning.exam_detail",eid=eid))
        con=db();con.execute("BEGIN IMMEDIATE")
        e,c=exam(eid)
        active=con.execute("SELECT * FROM attempts WHERE exam_id=? AND student_id=? AND submitted IS NULL",(eid,uid())).fetchone()
        if active and active["deadline"]>now():
            con.commit();return redirect(url_for("learning.take_exam",tid=active["id"]))
        if active: finish(active)
        n=con.execute("SELECT COUNT(*) FROM attempts WHERE exam_id=? AND student_id=?",(eid,uid())).fetchone()[0]
        blocked=con.execute("SELECT 1 FROM attempts WHERE exam_id=? AND student_id=? AND submitted IS NOT NULL AND (passed IS NULL OR (passed=1 AND ?=0))",(eid,uid(),e["practice"])).fetchone()
        if blocked or e["opens"]>now() or (e["closes"] and e["closes"]<=now()) or n>=e["max_attempts"]:
            con.commit();flash("Test is not available or attempt limit reached.");return redirect(url_for("learning.exam_detail",eid=eid))
        rows=con.execute("SELECT * FROM questions WHERE exam_id=? ORDER BY id",(eid,)).fetchall()
        if not rows or e["draw_count"]>len(rows): con.rollback();abort(409)
        if e["draw_count"]: rows=RNG.sample(rows,e["draw_count"])
        items=[]
        for q in rows:
            items.append(question_snapshot(q,RNG,e["manual"] or e["workbook"]))
        if not e["workbook"]: RNG.shuffle(items)
        start=now();deadline=min(start+60*e["minutes"],e["closes"] or start+60*e["minutes"])
        tid=con.execute("INSERT INTO attempts(exam_id,student_id,number,started,deadline,snapshot,threshold) VALUES(?,?,?,?,?,?,?)",(eid,uid(),n+1,start,deadline,json.dumps(items,ensure_ascii=False),e["pass_mark"])).lastrowid
        con.commit();return redirect(url_for("learning.take_exam",tid=tid))

    def result_page(t,e):
        feedback=db().execute("SELECT feedback FROM attempt_feedback WHERE attempt_id=?",(t["id"],)).fetchone() if t["passed"] is not None else None
        xp=score_xp(t["correct_count"],t["total"]) if t["passed"] is not None and e["workbook"] else None
        return page("result",exam=e,attempt=t,feedback=feedback,xp_award=xp)

    @bp.route("/attempts/<int:tid>",methods=["GET","POST"])
    @require("student")
    def take_exam(tid):
        con=db()
        # A learner retains access to their own released grade after the test closes.
        done=con.execute("""SELECT a.*,e.title,d.workbook FROM attempts a JOIN exams e ON e.id=a.exam_id
            LEFT JOIN exam_distribution d ON d.exam_id=e.id WHERE a.id=? AND a.student_id=? AND a.submitted IS NOT NULL""",(tid,uid())).fetchone()
        if done: return result_page(done,dict(id=done["exam_id"],title=done["title"],workbook=done["workbook"]))
        con.execute("BEGIN IMMEDIATE");t=attempt(tid);e,c=exam(t["exam_id"])
        items=json.loads(t["snapshot"])
        if not t["submitted"] and now()>=t["deadline"]: finish(t)
        elif not t["submitted"] and request.method=="POST":
            answers=json.loads(t["answers"])
            if e["workbook"]:
                for i,q in enumerate(items):
                    choice=request.form.get("answer_"+str(i),type=int)
                    if choice is not None and 0<=choice<len(q["options"]): answers[str(i)]=choice
                con.execute("UPDATE attempts SET answers=? WHERE id=?",(json.dumps(answers),tid))
            index=None if e["workbook"] else request.form.get("index",type=int)
            if index is not None and 0<=index<len(items):
                selected=read_answer(items[index],request.form)
                if selected is not None: answers[str(index)]=selected
                else: answers.pop(str(index),None)
                con.execute("UPDATE attempts SET answers=? WHERE id=?",(json.dumps(answers,ensure_ascii=False),tid))
            t=attempt(tid)
            if request.form.get("action")=="submit": finish(t)
        t=attempt(tid);con.commit()
        if t["submitted"]: return result_page(t,e)
        if e["workbook"]:
            if request.form.get("action")=="autosave": return "",204
            public=[{k:q[k] for k in ("prompt","source","options")} for q in items]
            try: visuals=display_items(public)
            except BookUnavailable: visuals=None
            return page("workbook",exam=e,attempt=t,items=public,visuals=visuals,answers=json.loads(t["answers"]),preview=False)
        if request.method=="POST":
            nxt=request.form.get("next",type=int)
            return redirect(url_for("learning.take_exam",tid=tid,q=max(0,min(len(items)-1,nxt if nxt is not None else 0))))
        index=max(0,min(len(items)-1,request.args.get("q",0,type=int)))
        # Never send the correct option index or answer key to the learner.
        item={k:v for k,v in items[index].items() if k not in ("correct","manual")}
        return page("take",exam=e,attempt=t,item=item,index=index,count=len(items),answers=json.loads(t["answers"]))

    @bp.route("/attempts/<int:tid>/review",methods=["GET","POST"])
    @require("teacher")
    def review_attempt(tid):
        con=db()
        t=con.execute("SELECT a.*,u.name FROM attempts a JOIN users u ON u.id=a.student_id WHERE a.id=?",(tid,)).fetchone()
        if not t: abort(404)
        e,c=exam(t["exam_id"],True)
        if not t["submitted"]: abort(409)
        items=json.loads(t["snapshot"]);answers=json.loads(t["answers"])
        if request.method=="POST":
            con.execute("BEGIN IMMEDIATE")
            score=request.form.get("score",type=int)
            if score is None or not 0<=score<=len(items): abort(400)
            try: feedback=value("feedback",4000,False)
            except ValueError: abort(400)
            if request.form.get("action")=="save":
                current=con.execute("SELECT passed FROM attempts WHERE id=?",(tid,)).fetchone()
                if current["passed"] is not None: abort(409)
                con.execute("""INSERT INTO exam_reviews VALUES(?,?,?,?,NULL)
                    ON CONFLICT(attempt_id) DO UPDATE SET score=excluded.score,feedback=excluded.feedback,reviewer_id=excluded.reviewer_id""",
                    (tid,score,feedback,uid()))
                con.commit();flash("Review saved privately.")
                return redirect(url_for("learning.review_attempt",tid=tid))
            if e["workbook"] and request.form.get("action")!="release": abort(400)
            passed=int(bool(items) and score*100>=t["threshold"]*len(items))
            changed=con.execute("UPDATE attempts SET correct_count=?,passed=? WHERE id=? AND passed IS NULL",(score,passed,tid))
            if changed.rowcount:
                con.execute("INSERT INTO attempt_feedback VALUES(?,?)",(tid,feedback))
                con.execute("""INSERT INTO exam_reviews VALUES(?,?,?,?,?)
                    ON CONFLICT(attempt_id) DO UPDATE SET score=excluded.score,feedback=excluded.feedback,
                    reviewer_id=excluded.reviewer_id,released=excluded.released""",(tid,score,feedback,uid(),now()))
                if e["workbook"]:
                    xp=score_xp(score,len(items))
                    if xp: award(t["student_id"],c["level"],"exam_score",tid,xp)
                elif passed: award(t["student_id"],c["level"],"exam_pass",e["id"],50)
                if passed: unlock(t["student_id"],c["id"])
                flash("Result published.")
            con.commit()
            return redirect(url_for("learning.exam_detail",eid=e["id"]))
        auto=sum(answer_correct(q,answers.get(str(i))) for i,q in enumerate(items))
        review=con.execute("SELECT * FROM exam_reviews WHERE attempt_id=?",(tid,)).fetchone()
        visuals=None
        if e["workbook"]:
            try: visuals=display_items(items)
            except BookUnavailable: pass
        return page("review_attempt",exam=e,attempt=t,items=items,answers=answers,visuals=visuals,display_answer=display_answer,
                    auto=auto,review=review,score_xp=score_xp)

    @bp.post("/courses/<int:cid>/assignments")
    @require("teacher")
    def create_assignment(cid):
        course(cid,True)
        try:
            title=value("title",120);instructions=value("instructions",8000,False);pic=image("prompt");due=parse_date("due")
            if not (instructions or pic): raise ValueError("Add instructions or an image.")
            mode,selected=audience_selection(cid)
        except ValueError as ex:
            flash(str(ex))
            if request.form.get("builder")=="1": return redirect(url_for("learning.new_assignment",cid=cid,lid=request.form.get("lid",type=int)))
            return redirect(url_for("learning.assessments",cid=cid))
        lid=category_id(cid,"assignments")
        aid=db().execute("INSERT INTO assignments(course_id,title,instructions,image,due,required,published) VALUES(?,?,?,?,?,?,?)",(cid,title,instructions,pic,due,int(request.form.get("required")=="1"),int(request.form.get("published")=="1"))).lastrowid
        if lid: db().execute("INSERT INTO assignment_categories VALUES(?,?)",(aid,lid))
        save_audience(db(),aid,mode,selected)
        db().commit();return redirect(url_for("learning.assignment_detail",aid=aid))

    @bp.get("/assignments/<int:aid>")
    @require()
    def assignment_detail(aid):
        a,c=assignment(aid)
        students=[];selected=set();individual=False
        if g.user["role"]=="teacher":
            rows=db().execute("""SELECT s.*,u.name,
                EXISTS(SELECT 1 FROM profile_photos p WHERE p.user_id=u.id
                    AND NOT EXISTS(SELECT 1 FROM archived_students x WHERE x.user_id=u.id)) AS has_photo
                FROM submissions s JOIN users u ON u.id=s.student_id WHERE assignment_id=? ORDER BY submitted DESC""",(aid,)).fetchall()
            students=course_students(c["id"])
            individual=bool(db().execute("SELECT 1 FROM individual_assignments WHERE assignment_id=?",(aid,)).fetchone())
            selected={r[0] for r in db().execute("SELECT student_id FROM assignment_recipients WHERE assignment_id=?",(aid,)).fetchall()}
        else:
            rows=db().execute("SELECT * FROM submissions WHERE assignment_id=? AND student_id=? ORDER BY submitted DESC",(aid,uid())).fetchall()
        return page("assignment",assignment=a,course=c,rows=rows,teacher=g.user["role"]=="teacher",students=students,
                    selected=selected,individual=individual,assessment_parent=assessment_parent("assignment",a["id"],c["id"]))

    @bp.post("/assignments/<int:aid>/audience")
    @require("teacher")
    def edit_assignment_audience(aid):
        con=db();con.execute("BEGIN IMMEDIATE")
        a,c=assignment(aid,True)
        try:
            mode,selected=audience_selection(c["id"])
            submitted={r[0] for r in con.execute("SELECT DISTINCT student_id FROM submissions WHERE assignment_id=?",(aid,)).fetchall()}
            if mode=="selected" and not submitted.issubset(selected):
                raise ValueError("Keep students who already submitted in the audience.")
        except ValueError as ex:
            con.rollback();flash(str(ex));return redirect(url_for("learning.assignment_detail",aid=aid))
        save_audience(con,aid,mode,selected)
        con.commit();flash("Assignment audience updated.")
        return redirect(url_for("learning.assignment_detail",aid=aid))

    @bp.post("/assignments/<int:aid>/publish")
    @require("teacher")
    def publish_assignment(aid):
        a,c=assignment(aid,True)
        db().execute("UPDATE assignments SET published=? WHERE id=?",(int(request.form.get("published")=="1"),aid));db().commit()
        return redirect(url_for("learning.assignment_detail",aid=aid))

    @bp.get("/assignments/<int:aid>/image")
    @require()
    def assignment_image(aid):
        a,c=assignment(aid)
        if not a["image"]: abort(404)
        return send_file(io.BytesIO(a["image"]),mimetype="image/png",max_age=0)

    @bp.post("/assignments/<int:aid>/submit")
    @require("student")
    def submit_assignment(aid):
        a,c=assignment(aid)
        if a["due"] and now()>a["due"]: flash("Submission deadline has passed.");return redirect(url_for("learning.assignment_detail",aid=aid))
        try:
            text=value("answer",8000,False);pic=image("answer")
            if not (text or pic): raise ValueError("Enter an answer or upload an image.")
        except ValueError as ex: flash(str(ex));return redirect(url_for("learning.assignment_detail",aid=aid))
        con=db();con.execute("BEGIN IMMEDIATE")
        if con.execute("SELECT 1 FROM submissions WHERE assignment_id=? AND student_id=? AND status IN ('pending','accepted')",(aid,uid())).fetchone():
            con.rollback();flash("You already have a pending or accepted submission.")
        else:
            con.execute("INSERT INTO submissions(assignment_id,student_id,text,image,submitted) VALUES(?,?,?,?,?)",(aid,uid(),text,pic,now()));con.commit()
        return redirect(url_for("learning.assignment_detail",aid=aid))

    @bp.get("/submissions/<int:sid>/image")
    @require()
    def submission_image(sid):
        s=db().execute("SELECT * FROM submissions WHERE id=?",(sid,)).fetchone()
        if not s or not s["image"]: abort(404)
        assignment(s["assignment_id"])
        if g.user["role"]=="student" and s["student_id"]!=uid(): abort(403)
        return send_file(io.BytesIO(s["image"]),mimetype="image/png",max_age=0)

    @bp.post("/submissions/<int:sid>/review")
    @require("teacher")
    def review_submission(sid):
        s=db().execute("SELECT * FROM submissions WHERE id=?",(sid,)).fetchone()
        if not s: abort(404)
        a,c=assignment(s["assignment_id"],True)
        status=request.form.get("status")
        if status not in ("accepted","returned"): abort(400)
        try: feedback=value("feedback",4000,False)
        except ValueError: abort(400)
        con=db();con.execute("BEGIN IMMEDIATE")
        updated=con.execute("UPDATE submissions SET status=?,feedback=?,reviewed=? WHERE id=? AND status='pending'",(status,feedback,now(),sid))
        if updated.rowcount and status=="accepted":
            award(s["student_id"],c["level"],"assignment_accept",a["id"],30)
            unlock(s["student_id"],c["id"])
        con.commit();return redirect(url_for("learning.assignment_detail",aid=a["id"]))

    @bp.get("/courses/<int:cid>/progression")
    @require("teacher")
    def progression_settings(cid):
        c=course(cid,True)
        levels=["N5","N4","N3","N2"];index=levels.index(c["level"])
        targets=db().execute("SELECT * FROM courses WHERE teacher_id=? AND level=? ORDER BY title",
            (c["teacher_id"],levels[index+1])).fetchall() if index+1<len(levels) else []
        row=db().execute("SELECT next_id FROM course_progression WHERE course_id=?",(cid,)).fetchone()
        return author("progression",url_for("learning.course_detail",cid=cid),course=c,targets=targets,next_id=row[0] if row else 0)

    @bp.post("/courses/<int:cid>/progression")
    @require("teacher")
    def progression(cid):
        c=course(cid,True);dest=request.form.get("next_id",type=int)
        if not dest:
            db().execute("DELETE FROM course_progression WHERE course_id=?",(cid,))
        else:
            target=course(dest,True)
            levels=["N5","N4","N3","N2"]
            if levels.index(target["level"])!=levels.index(c["level"])+1 or target["teacher_id"]!=c["teacher_id"]: abort(400)
            db().execute("INSERT INTO course_progression VALUES(?,?) ON CONFLICT(course_id) DO UPDATE SET next_id=excluded.next_id",(cid,dest))
        db().commit()
        if request.form.get("return_course")=="1": return redirect(url_for("learning.course_detail",cid=cid))
        return redirect(url_for("learning.assessments"))
