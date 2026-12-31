"""Phase 2: scoped course and generic flashcard authoring."""
import io
from curriculum import is_unlocked, unlocked_sql
from flask import Blueprint, abort, flash, g, redirect, render_template, request, send_file, url_for
from PIL import Image, ImageOps, UnidentifiedImageError

SCHEMA = """
CREATE TABLE IF NOT EXISTS courses (
 id INTEGER PRIMARY KEY, teacher_id INTEGER NOT NULL REFERENCES users(id),
 level TEXT NOT NULL CHECK(level IN ('N5','N4','N3','N2')),
 title TEXT NOT NULL, published INTEGER NOT NULL DEFAULT 0 CHECK(published IN (0,1))
);
CREATE TABLE IF NOT EXISTS lessons (
 id INTEGER PRIMARY KEY, course_id INTEGER NOT NULL REFERENCES courses(id),
 position INTEGER NOT NULL CHECK(position>0), title TEXT NOT NULL,
 UNIQUE(course_id,position)
);
CREATE TABLE IF NOT EXISTS enrollments (
 course_id INTEGER REFERENCES courses(id), student_id INTEGER REFERENCES users(id),
 PRIMARY KEY(course_id,student_id)
);
CREATE TABLE IF NOT EXISTS category_rules (
 lesson_id INTEGER PRIMARY KEY REFERENCES lessons(id),
 kind TEXT NOT NULL CHECK(kind IN ('flashcards','tests','assignments')),
 revision INTEGER NOT NULL CHECK(revision IN (0,1))
);
CREATE TABLE IF NOT EXISTS decks (
 id INTEGER PRIMARY KEY, lesson_id INTEGER NOT NULL REFERENCES lessons(id),
 title TEXT NOT NULL, category TEXT NOT NULL,
 published INTEGER NOT NULL DEFAULT 0 CHECK(published IN (0,1))
);
CREATE TABLE IF NOT EXISTS cards (
 id INTEGER PRIMARY KEY, deck_id INTEGER NOT NULL REFERENCES decks(id),
 front TEXT NOT NULL DEFAULT '', back TEXT NOT NULL DEFAULT '',
 front_image BLOB, back_image BLOB,
 CHECK(length(front)>0 OR front_image IS NOT NULL),
 CHECK(length(back)>0 OR back_image IS NOT NULL)
);
"""
Image.MAX_IMAGE_PIXELS = 16_000_000

def register_learning(app, db, require):
    bp = Blueprint("learning", __name__, url_prefix="/learn")
    def page(view, **kw):
        return render_template("app.html", page="learning", view=view, **kw)

    def course(cid, write=False):
        row=db().execute("SELECT * FROM courses WHERE id=?",(cid,)).fetchone()
        if not row: abort(404)
        if g.user["role"]=="teacher":
            if not (g.user["owner"] or row["teacher_id"]==g.user["id"]): abort(403)
        elif write or not row["published"] or not db().execute(
            "SELECT 1 FROM enrollments WHERE course_id=? AND student_id=?",(cid,g.user["id"])).fetchone():
            abort(403)
        return row

    def lesson(lid, write=False):
        row=db().execute("SELECT * FROM lessons WHERE id=?",(lid,)).fetchone()
        if not row: abort(404)
        return row,course(row["course_id"],write)

    def deck(did, write=False):
        row=db().execute("SELECT * FROM decks WHERE id=?",(did,)).fetchone()
        if not row: abort(404)
        l,c=lesson(row["lesson_id"],write)
        if g.user["role"]=="student" and (not row["published"] or not is_unlocked(db(),did,g.user["id"])): abort(403)
        return row,l,c

    def card(card_id, write=False):
        row=db().execute("SELECT * FROM cards WHERE id=?",(card_id,)).fetchone()
        if not row: abort(404)
        d,l,c=deck(row["deck_id"],write)
        return row,d,l,c

    def value(name, limit, required=True):
        v=request.form.get(name,"").strip()
        if len(v)>limit or (required and not v): raise ValueError("Please enter valid "+name+".")
        return v

    def lesson_has_history(con, lid):
        return bool(con.execute("""SELECT 1 FROM practice_sessions s
            JOIN decks d ON d.id=s.deck_id WHERE d.lesson_id=?
            UNION ALL SELECT 1 FROM practice_items i
            JOIN decks d ON d.id=i.deck_id WHERE d.lesson_id=?
            UNION ALL SELECT 1 FROM card_progress p
            JOIN cards c ON c.id=p.card_id JOIN decks d ON d.id=c.deck_id WHERE d.lesson_id=?
            UNION ALL SELECT 1 FROM studied_decks s
            JOIN decks d ON d.id=s.deck_id WHERE d.lesson_id=?
            UNION ALL SELECT 1 FROM attempts a
            JOIN exam_categories ec ON ec.exam_id=a.exam_id WHERE ec.lesson_id=?
            UNION ALL SELECT 1 FROM submissions s
            JOIN assignment_categories ac ON ac.assignment_id=s.assignment_id WHERE ac.lesson_id=?
            UNION ALL SELECT 1 FROM lecture_completions p
            JOIN lectures a ON a.id=p.lecture_id WHERE a.lesson_id=? LIMIT 1""",(lid,)*7).fetchone())

    def image(side, old=None):
        upload=request.files.get(side+"_image")
        if upload and upload.filename:
            data=upload.stream.read(2*1024*1024+1)
            if len(data)>2*1024*1024: raise ValueError("Each image must be at most 2 MB.")
            try:
                with Image.open(io.BytesIO(data)) as im:
                    if im.format not in ("PNG","JPEG","WEBP") or im.width*im.height>16_000_000:
                        raise ValueError("Use a PNG, JPEG or WebP image under 16 megapixels.")
                    im=ImageOps.exif_transpose(im)
                    im.thumbnail((1280,1280))
                    out=io.BytesIO()
                    im.convert("RGBA").save(out,format="PNG",optimize=True)
                    if out.tell()>3*1024*1024: raise ValueError("Image is too large after processing.")
                    return out.getvalue()
            except (UnidentifiedImageError,OSError,Image.DecompressionBombError):
                raise ValueError("Invalid or unsupported image.")
        return None if request.form.get("remove_"+side)=="1" else old

    @bp.get("/")
    @require()
    def index():
        if g.user["role"]=="student" and request.args.get("tab")=="review":
            return review_view()
        if g.user["role"]=="teacher":
            rows=db().execute("SELECT * FROM courses WHERE ?=1 OR teacher_id=? ORDER BY level DESC,id",
                (g.user["owner"],g.user["id"])).fetchall()
        else:
            rows=db().execute("""SELECT c.*,u.name AS teacher_name,
                EXISTS(SELECT 1 FROM profile_photos p WHERE p.user_id=u.id) AS teacher_has_photo
                FROM courses c JOIN enrollments e ON e.course_id=c.id
                JOIN users u ON u.id=c.teacher_id
                WHERE e.student_id=? AND c.published=1 ORDER BY c.level DESC,c.id""",(g.user["id"],)).fetchall()
        if g.user["role"]=="student":
            con=db();student=g.user["id"]
            counts={r["course_id"]:dict(total=r["total"],done=r["done"]) for r in con.execute("""SELECT l.course_id,COUNT(d.id) total,COUNT(sd.deck_id) done
                FROM lessons l JOIN enrollments e ON e.course_id=l.course_id AND e.student_id=?
                JOIN decks d ON d.lesson_id=l.id AND d.published=1
                LEFT JOIN studied_decks sd ON sd.deck_id=d.id AND sd.student_id=?
                GROUP BY l.course_id""",(student,student)).fetchall()}
            rows=[dict(c,**counts.get(c["id"],dict(total=0,done=0))) for c in rows]
        return page("index",courses=rows)

    @bp.post("/courses")
    @require("teacher")
    def create_course():
        try:
            title=value("title",120)
            level=value("level",2)
            if level not in ("N5","N4","N3","N2"): raise ValueError("Invalid level.")
            count=int(request.form.get("lesson_count","0"))
            if not 0<=count<=100: raise ValueError("Choose 0–100 categories.")
        except ValueError as e:
            flash(str(e)); return redirect(url_for("learning.index"))
        con=db()
        cid=con.execute("INSERT INTO courses(teacher_id,level,title) VALUES(?,?,?)",(g.user["id"],level,title)).lastrowid
        con.executemany("INSERT INTO lessons(course_id,position,title) VALUES(?,?,?)",
                        [(cid,n,"Lesson "+str(n)) for n in range(1,count+1)])
        con.commit()
        return redirect(url_for("learning.course_detail",cid=cid))

    @bp.get("/courses/<int:cid>")
    @require()
    def course_detail(cid):
        c=course(cid)
        instructor=db().execute("""SELECT u.id,u.name,u.username,
            EXISTS(SELECT 1 FROM profile_photos p WHERE p.user_id=u.id) AS has_photo
            FROM users u WHERE u.id=?""",(c["teacher_id"],)).fetchone()
        lessons=db().execute("""SELECT l.*,CASE WHEN COALESCE(r.kind,'flashcards')='flashcards'
          AND EXISTS(SELECT 1 FROM lectures a WHERE a.lesson_id=l.id)
          AND NOT EXISTS(SELECT 1 FROM decks d WHERE d.lesson_id=l.id) THEN 'lecture'
          ELSE COALESCE(r.kind,'flashcards') END AS kind,COALESCE(r.revision,1) AS revision FROM lessons l LEFT JOIN category_rules r ON r.lesson_id=l.id WHERE l.course_id=? ORDER BY l.position""",(cid,)).fetchall()
        students=[]
        if g.user["role"]=="student":
            counts={r["lesson_id"]:dict(total=r["total"],done=r["done"]) for r in db().execute("""SELECT d.lesson_id,COUNT(d.id) total,COUNT(sd.deck_id) done
                 FROM decks d JOIN lessons l ON l.id=d.lesson_id
                 LEFT JOIN studied_decks sd ON sd.deck_id=d.id AND sd.student_id=?
                 WHERE l.course_id=? AND d.published=1 GROUP BY d.lesson_id""",(g.user["id"],cid)).fetchall()}
            from assessment import assignment_audience_sql, exam_audience_sql
            visible={r[0] for r in db().execute(f"""SELECT d.lesson_id FROM decks d JOIN lessons l ON l.id=d.lesson_id
              WHERE l.course_id=? AND d.published=1
              UNION SELECT x.lesson_id FROM exam_categories x JOIN exams e ON e.id=x.exam_id JOIN lessons l ON l.id=x.lesson_id
              WHERE l.course_id=? AND e.published=1 AND {exam_audience_sql('e.id','?')}
              UNION SELECT x.lesson_id FROM assignment_categories x JOIN assignments a ON a.id=x.assignment_id JOIN lessons l ON l.id=x.lesson_id
              WHERE l.course_id=? AND a.published=1 AND {assignment_audience_sql("a.id","?")}
              UNION SELECT a.lesson_id FROM lectures a JOIN lessons l ON l.id=a.lesson_id WHERE l.course_id=? AND a.published=1""",
              (cid,cid,g.user["id"],cid,g.user["id"],cid)).fetchall()}
            lessons=[dict(l,**counts.get(l["id"],dict(total=0,done=0))) for l in lessons if l["id"] in visible]
        return page("course",course=c,instructor=instructor,lessons=lessons,students=students)

    @bp.post("/courses/<int:cid>/edit")
    @require("teacher")
    def edit_course(cid):
        course(cid,True)
        try: title=value("title",120)
        except ValueError as e:
            flash(str(e)); return redirect(url_for("learning.course_detail",cid=cid))
        db().execute("UPDATE courses SET title=?,published=? WHERE id=?",
            (title,int(request.form.get("published")=="1"),cid))
        db().commit()
        return redirect(url_for("learning.course_detail",cid=cid))

    @bp.route("/courses/<int:cid>/delete",methods=["GET","POST"])
    @require("teacher")
    def delete_course(cid):
        con=db()
        if request.method=="POST": con.execute("BEGIN IMMEDIATE")
        c=course(cid,True)
        # A course with learner history must stay available for historical records.
        historical=bool(con.execute("""SELECT 1 FROM practice_sessions s JOIN decks d ON d.id=s.deck_id JOIN lessons l ON l.id=d.lesson_id WHERE l.course_id=?
          UNION ALL SELECT 1 FROM practice_items i JOIN decks d ON d.id=i.deck_id JOIN lessons l ON l.id=d.lesson_id WHERE l.course_id=?
          UNION ALL SELECT 1 FROM card_progress p JOIN cards a ON a.id=p.card_id JOIN decks d ON d.id=a.deck_id JOIN lessons l ON l.id=d.lesson_id WHERE l.course_id=?
          UNION ALL SELECT 1 FROM studied_decks s JOIN decks d ON d.id=s.deck_id JOIN lessons l ON l.id=d.lesson_id WHERE l.course_id=?
          UNION ALL SELECT 1 FROM attempts a JOIN exams e ON e.id=a.exam_id WHERE e.course_id=?
          UNION ALL SELECT 1 FROM submissions s JOIN assignments a ON a.id=s.assignment_id WHERE a.course_id=? LIMIT 1""",(cid,)*6).fetchone())
        historical=historical or bool(con.execute("SELECT 1 FROM lecture_completions p JOIN lectures a ON a.id=p.lecture_id JOIN lessons l ON l.id=a.lesson_id WHERE l.course_id=?",(cid,)).fetchone())
        if request.method=="GET": return page("delete_course",course=c,historical=historical)
        if request.form.get("confirm")!="1": abort(400)
        if historical:
            con.rollback();flash("This course has student records. Unpublish it to retain history.");return redirect(url_for("learning.course_detail",cid=cid))
        for table in ("questions","exam_policy","exam_categories"):
            key="exam_id"
            con.execute("DELETE FROM "+table+" WHERE "+key+" IN (SELECT id FROM exams WHERE course_id=?)",(cid,))
        con.execute("DELETE FROM assignment_categories WHERE assignment_id IN (SELECT id FROM assignments WHERE course_id=?)",(cid,))
        con.execute("DELETE FROM course_progression WHERE course_id=? OR next_id=?",(cid,cid))
        for table in ("exams","assignments","enrollments"):
            con.execute("DELETE FROM "+table+" WHERE course_id=?",(cid,))
        con.execute("DELETE FROM cards WHERE deck_id IN (SELECT d.id FROM decks d JOIN lessons l ON l.id=d.lesson_id WHERE l.course_id=?)",(cid,))
        con.execute("DELETE FROM decks WHERE lesson_id IN (SELECT id FROM lessons WHERE course_id=?)",(cid,))
        con.execute("DELETE FROM category_rules WHERE lesson_id IN (SELECT id FROM lessons WHERE course_id=?)",(cid,))
        con.execute("DELETE FROM lessons WHERE course_id=?",(cid,))
        con.execute("DELETE FROM courses WHERE id=?",(cid,))
        con.commit();flash("Course deleted.")
        return redirect(url_for("learning.index"))

    @bp.post("/courses/<int:cid>/enroll")
    @require("owner")
    def enroll(cid):
        course(cid,True)
        uid=request.form.get("student_id",type=int)
        u=db().execute("SELECT * FROM users WHERE id=? AND role='student' AND NOT EXISTS(SELECT 1 FROM archived_students WHERE user_id=users.id)",(uid,)).fetchone()
        if not u or not (g.user["owner"] or u["created_by"]==g.user["id"]): abort(403)
        if request.form.get("action")=="remove":
            db().execute("DELETE FROM enrollments WHERE course_id=? AND student_id=?",(cid,uid))
        else:
            db().execute("INSERT OR IGNORE INTO enrollments VALUES(?,?)",(cid,uid))
        db().commit()
        if request.form.get("return_enrollment")=="1": return redirect(url_for("learning.course_enrollment",cid=cid))
        return redirect(url_for("learning.course_detail",cid=cid))

    def author(view,back,**kw):
        return render_template("app.html",page="authoring",view=view,author_back=back,**kw)

    @bp.get("/courses/new")
    @require("teacher")
    def new_course():
        return author("new_course",url_for("learning.index"))

    @bp.get("/courses/<int:cid>/settings")
    @require("teacher")
    def course_settings(cid):
        c=course(cid,True)
        return author("course_settings",url_for("learning.course_detail",cid=cid),course=c)

    @bp.get("/courses/<int:cid>/enrollment")
    @require("owner")
    def course_enrollment(cid):
        c=course(cid,True)
        students=db().execute("""SELECT u.id,u.name,u.username,
          EXISTS(SELECT 1 FROM profile_photos p WHERE p.user_id=u.id) AS has_photo,
          EXISTS(SELECT 1 FROM enrollments WHERE student_id=u.id AND course_id=?) AS enrolled
          FROM users u WHERE u.role='student' AND NOT EXISTS(SELECT 1 FROM archived_students WHERE user_id=u.id)
          ORDER BY u.name,u.id""",(cid,)).fetchall()
        return author("enrollment",url_for("learning.course_detail",cid=cid),course=c,students=students)

    @bp.get("/courses/<int:cid>/lessons/new")
    @bp.get("/courses/<int:cid>/categories/new")
    @require("teacher")
    def new_category(cid):
        c=course(cid,True)
        return author("new_category",url_for("learning.course_detail",cid=cid),course=c)

    @bp.get("/lessons/<int:lid>/settings")
    @require("teacher")
    def lesson_settings(lid):
        l,c=lesson(lid,True)
        r=db().execute("SELECT * FROM category_rules WHERE lesson_id=?",(lid,)).fetchone()
        return author("category_settings",url_for("learning.lesson_detail",lid=lid),lesson=l,revision=r["revision"] if r else 1,kind=("lecture" if db().execute("SELECT 1 FROM lectures WHERE lesson_id=?",(lid,)).fetchone()
                      and not db().execute("SELECT 1 FROM decks WHERE lesson_id=?",(lid,)).fetchone() else r["kind"] if r else "flashcards"))

    @bp.get("/categories/<int:lid>/items/new")
    @require("teacher")
    def new_category_item(lid):
        l,c=lesson(lid,True)
        r=db().execute("SELECT kind FROM category_rules WHERE lesson_id=?",(lid,)).fetchone()
        if r and r["kind"]!="flashcards": abort(400)
        return author("new_flashcard_lesson",url_for("learning.lesson_detail",lid=lid),lesson=l,course=c)

    @bp.get("/decks/<int:did>/settings")
    @require("teacher")
    def deck_settings(did):
        d,l,c=deck(did,True)
        return author("deck_settings",url_for("learning.deck_detail",did=did),deck=d)

    @bp.get("/decks/<int:did>/cards/new")
    @require("teacher")
    def new_card(did):
        d,l,c=deck(did,True)
        return page("new_card",deck=d)

    @bp.post("/courses/<int:cid>/lessons")
    @require("teacher")
    def add_lesson(cid):
        course(cid,True)
        try: title=value("title",120)
        except ValueError as e:
            flash(str(e)); return redirect(url_for("learning.course_detail",cid=cid))
        con=db(); con.execute("BEGIN IMMEDIATE")
        n=con.execute("SELECT COALESCE(MAX(position),0)+1 FROM lessons WHERE course_id=?",(cid,)).fetchone()[0]
        kind=request.form.get("kind","flashcards")
        if kind not in ("flashcards","tests","assignments","lecture"): abort(400)
        if request.form.get("category_only")=="1" and kind=="lecture": abort(400)
        stored_kind="flashcards" if kind=="lecture" else kind
        lid=con.execute("INSERT INTO lessons(course_id,position,title) VALUES(?,?,?)",(cid,n,title)).lastrowid
        con.execute("INSERT INTO category_rules VALUES(?,?,?)",(lid,stored_kind,int(kind=="flashcards" and request.form.get("revision","0" if request.form.get("direct")=="1" or request.form.get("category_only")=="1" else "1")=="1")))
        if request.form.get("category_only")=="1":
            con.commit()
            return redirect(url_for("learning.lesson_detail",lid=lid))
        if kind=="lecture":
            aid=con.execute("INSERT INTO lectures(lesson_id,title) VALUES(?,?)",(lid,title)).lastrowid
        if request.form.get("direct")=="1" and kind=="flashcards":
            con.execute("INSERT INTO decks(lesson_id,title,category) VALUES(?,?,?)",(lid,title,"Mixed"))
        con.commit()
        if request.form.get("direct")=="1":
            if kind=="lecture": return redirect(url_for("learning.lecture",aid=aid))
            if kind=="tests": return redirect(url_for("learning.new_test",cid=cid,lid=lid))
            if kind=="assignments": return redirect(url_for("learning.new_assignment",cid=cid,lid=lid))
            return redirect(url_for("learning.lesson_detail",lid=lid))
        return redirect(url_for("learning.course_detail",cid=cid))

    @bp.post("/courses/<int:cid>/remove-empty-legacy")
    @require("teacher")
    def remove_empty_legacy(cid):
        course(cid,True)
        con=db();con.execute("BEGIN IMMEDIATE")
        result=con.execute("""DELETE FROM lessons WHERE course_id=? AND title='Lesson ' || position
            AND NOT EXISTS(SELECT 1 FROM category_rules r WHERE r.lesson_id=lessons.id)
            AND NOT EXISTS(SELECT 1 FROM decks d WHERE d.lesson_id=lessons.id)
            AND NOT EXISTS(SELECT 1 FROM exam_categories e WHERE e.lesson_id=lessons.id)
            AND NOT EXISTS(SELECT 1 FROM assignment_categories a WHERE a.lesson_id=lessons.id)""",(cid,))
        con.commit();flash(str(result.rowcount)+" unused old lesson slots removed.")
        return redirect(url_for("learning.course_detail",cid=cid))

    @bp.post("/lessons/<int:lid>/move")
    @require("teacher")
    def move_category(lid):
        l,c=lesson(lid,True)
        con=db();con.execute("BEGIN IMMEDIATE")
        direction=request.form.get("direction")
        if direction not in ("up","down"): abort(400)
        rows=con.execute("SELECT id,position FROM lessons WHERE course_id=? ORDER BY position",(c["id"],)).fetchall()
        idx=next(i for i,r in enumerate(rows) if r["id"]==lid)
        j=idx+(-1 if direction=="up" else 1)
        if 0<=j<len(rows):
            other=rows[j];tmp=max(r["position"] for r in rows)+1
            con.execute("UPDATE lessons SET position=? WHERE id=?",(tmp,lid))
            con.execute("UPDATE lessons SET position=? WHERE id=?",(l["position"],other["id"]))
            con.execute("UPDATE lessons SET position=? WHERE id=?",(other["position"],lid))
        con.commit()
        return redirect(url_for("learning.course_detail",cid=c["id"]))

    @bp.get("/lessons/<int:lid>")
    @require()
    def lesson_detail(lid):
        l,c=lesson(lid)
        teacher=g.user["role"]=="teacher"
        student=g.user["id"]
        rows=db().execute(f"""SELECT d.*,s.position AS sequence,
            (SELECT COUNT(*) FROM cards WHERE deck_id=d.id) AS card_count,
            CASE WHEN ?=1 THEN 0 WHEN {unlocked_sql("d.id","?")} THEN 0 ELSE 1 END AS locked,
            CASE WHEN ?=1 THEN 0 WHEN EXISTS(SELECT 1 FROM studied_decks sd WHERE sd.deck_id=d.id AND sd.student_id=?) THEN 1 ELSE 0 END AS complete
            FROM decks d LEFT JOIN deck_sequence s ON s.deck_id=d.id
            WHERE d.lesson_id=? AND (?=1 OR d.published=1) ORDER BY COALESCE(s.position,2147483647),d.id""",
            (int(teacher),student,int(teacher),student,lid,int(teacher))).fetchall()
        rule=db().execute("SELECT * FROM category_rules WHERE lesson_id=?",(lid,)).fetchone()
        kind=rule["kind"] if rule else "flashcards"
        if kind=="flashcards" and not rows and db().execute("SELECT 1 FROM lectures WHERE lesson_id=?",(lid,)).fetchone(): kind="lecture"
        decks=[dict(r,locked=bool(r["locked"]),complete=bool(r["complete"])) for r in rows]
        if not teacher:
            reviewed=dict(db().execute("""SELECT ca.deck_id,COUNT(*) FROM cards ca JOIN card_progress cp ON cp.card_id=ca.id
                 JOIN decks d ON d.id=ca.deck_id WHERE d.lesson_id=? AND cp.student_id=? GROUP BY ca.deck_id""",(lid,g.user["id"])).fetchall())
            current=next((d["id"] for d in decks if not d["locked"] and not d["complete"]),None)
            for d in decks:
                d["reviewed"]=reviewed.get(d["id"],0)
                d["current"]=d["id"]==current
        from lectures import list_lectures
        from assessment import assignment_audience_sql, exam_audience_sql
        tests=[];assignments=[]
        if kind=="tests":
            tests=db().execute(f"""SELECT e.* FROM exams e JOIN exam_categories x ON x.exam_id=e.id
              WHERE x.lesson_id=? AND (?=1 OR (e.published=1 AND {exam_audience_sql('e.id','?')})) ORDER BY e.opens,e.id""",(lid,int(teacher),student)).fetchall()
        if kind=="assignments":
            assignments=db().execute(f"""SELECT a.* FROM assignments a JOIN assignment_categories x ON x.assignment_id=a.id
              WHERE x.lesson_id=? AND (?=1 OR (a.published=1 AND {assignment_audience_sql("a.id","?")}))
              ORDER BY a.due,a.id""",(lid,int(teacher),g.user["id"])).fetchall()
        return page("lesson",lesson=l,course=c,decks=decks,lectures=list_lectures(db(),lid,teacher,g.user["id"]),
                    category_kind=kind,revision=rule["revision"] if rule else 1,tests=tests,assignments=assignments)

    @bp.post("/lessons/<int:lid>/edit")
    @require("teacher")
    def edit_lesson(lid):
        lesson(lid,True)
        try: title=value("title",120)
        except ValueError as e:
            flash(str(e)); return redirect(url_for("learning.lesson_detail",lid=lid))
        con=db()
        con.execute("UPDATE lessons SET title=? WHERE id=?",(title,lid))
        old=con.execute("SELECT kind FROM category_rules WHERE lesson_id=?",(lid,)).fetchone()
        kind=old["kind"] if old else "flashcards"
        if "revision" in request.form or "revision_present" in request.form:
            con.execute("INSERT INTO category_rules VALUES(?,?,?) ON CONFLICT(lesson_id) DO UPDATE SET revision=excluded.revision",(lid,kind,int(kind=="flashcards" and request.form.get("revision")=="1")))
        con.commit()
        return redirect(url_for("learning.lesson_detail",lid=lid))

    @bp.post("/lessons/<int:lid>/delete")
    @require("teacher")
    def delete_lesson(lid):
        con=db();con.execute("BEGIN IMMEDIATE")
        l,c=lesson(lid,True)
        if lesson_has_history(con,lid):
            con.rollback()
            flash("This category has learner activity and cannot be deleted. Unpublish the course to preserve its records.")
            return redirect(url_for("learning.course_detail",cid=c["id"]))

        exam_ids=[r[0] for r in con.execute("SELECT exam_id FROM exam_categories WHERE lesson_id=?",(lid,)).fetchall()]
        assignment_ids=[r[0] for r in con.execute("SELECT assignment_id FROM assignment_categories WHERE lesson_id=?",(lid,)).fetchall()]
        for eid in exam_ids:
            con.execute("DELETE FROM questions WHERE exam_id=?",(eid,))
            con.execute("DELETE FROM exam_policy WHERE exam_id=?",(eid,))
            con.execute("DELETE FROM attempt_feedback WHERE attempt_id IN (SELECT id FROM attempts WHERE exam_id=?)",(eid,))
            con.execute("DELETE FROM attempts WHERE exam_id=?",(eid,))
            con.execute("DELETE FROM exam_categories WHERE exam_id=?",(eid,))
            con.execute("DELETE FROM exams WHERE id=?",(eid,))
        for aid in assignment_ids:
            con.execute("DELETE FROM submissions WHERE assignment_id=?",(aid,))
            con.execute("DELETE FROM assignment_categories WHERE assignment_id=?",(aid,))
            con.execute("DELETE FROM assignments WHERE id=?",(aid,))
        con.execute("DELETE FROM lecture_completions WHERE lecture_id IN (SELECT id FROM lectures WHERE lesson_id=?)",(lid,))
        con.execute("DELETE FROM lecture_blocks WHERE lecture_id IN (SELECT id FROM lectures WHERE lesson_id=?)",(lid,))
        con.execute("DELETE FROM lectures WHERE lesson_id=?",(lid,))
        con.execute("DELETE FROM practice_items WHERE deck_id IN (SELECT id FROM decks WHERE lesson_id=?)",(lid,))
        con.execute("DELETE FROM practice_sessions WHERE deck_id IN (SELECT id FROM decks WHERE lesson_id=?)",(lid,))
        con.execute("DELETE FROM studied_decks WHERE deck_id IN (SELECT id FROM decks WHERE lesson_id=?)",(lid,))
        con.execute("DELETE FROM card_progress WHERE card_id IN (SELECT c.id FROM cards c JOIN decks d ON d.id=c.deck_id WHERE d.lesson_id=?)",(lid,))
        con.execute("DELETE FROM cards WHERE deck_id IN (SELECT id FROM decks WHERE lesson_id=?)",(lid,))
        con.execute("DELETE FROM deck_sequence WHERE lesson_id=?",(lid,))
        con.execute("DELETE FROM decks WHERE lesson_id=?",(lid,))
        con.execute("DELETE FROM curriculum_tracks WHERE lesson_id=?",(lid,))
        con.execute("DELETE FROM category_rules WHERE lesson_id=?",(lid,))
        con.execute("DELETE FROM lessons WHERE id=?",(lid,))
        con.commit();flash("Category deleted.")
        return redirect(url_for("learning.course_detail",cid=c["id"]))

    @bp.post("/lessons/<int:lid>/decks")
    @require("teacher")
    def add_deck(lid):
        lesson(lid,True)
        rule=db().execute("SELECT kind FROM category_rules WHERE lesson_id=?",(lid,)).fetchone()
        if rule and rule["kind"]!="flashcards": abort(400)
        try: title=value("title",120); category=value("category",60)
        except ValueError as e:
            flash(str(e)); return redirect(url_for("learning.lesson_detail",lid=lid))
        did=db().execute("INSERT INTO decks(lesson_id,title,category) VALUES(?,?,?)",(lid,title,category)).lastrowid
        db().commit()
        return redirect(url_for("learning.deck_detail",did=did))

    @bp.get("/decks/<int:did>")
    @require()
    def deck_detail(did):
        d,l,c=deck(did)
        if g.user["role"]=="student":
            return redirect(url_for("learning.start_study",did=did))
        rows=db().execute("""SELECT id,front,back,front_image IS NOT NULL AS has_front,
                         back_image IS NOT NULL AS has_back,
                         EXISTS(SELECT 1 FROM deck_sequence s JOIN curriculum_tracks t ON t.lesson_id=s.lesson_id WHERE s.deck_id=cards.deck_id AND t.track='vocabulary') AS vocab_card FROM cards WHERE deck_id=? ORDER BY id""",(did,)).fetchall()
        rows=list(rows)
        if request.args.get("shuffle")=="1":
            import random
            random.SystemRandom().shuffle(rows)
        selected=request.args.get("card",type=int)
        idx=next((i for i,r in enumerate(rows) if r["id"]==selected),0)
        # Stable normal order; shuffle picks a random card without modifying content.
        if request.args.get("shuffle")=="1" and rows:
            return redirect(url_for("learning.deck_detail",did=did,card=rows[0]["id"]))
        return page("deck",deck=d,lesson=l,course=c,cards=rows,current_card=rows[idx] if rows else None,card_index=idx,previous_card=rows[idx-1] if idx>0 else None,next_card=rows[idx+1] if idx+1<len(rows) else None)

    @bp.post("/decks/<int:did>/edit")
    @require("teacher")
    def edit_deck(did):
        d,l,c=deck(did,True)
        try: title=value("title",120); category=value("category",60)
        except ValueError as e:
            flash(str(e)); return redirect(url_for("learning.deck_detail",did=did))
        published=int(request.form.get("published")=="1")
        if published and not db().execute("SELECT 1 FROM cards WHERE deck_id=? LIMIT 1",(did,)).fetchone():
            flash("Add at least one card before publishing.")
        else:
            db().execute("UPDATE decks SET title=?,category=?,published=? WHERE id=?",(title,category,published,did)); db().commit()
        if request.form.get("return_lesson")=="1": return redirect(url_for("learning.lesson_detail",lid=l["id"]))
        return redirect(url_for("learning.deck_detail",did=did))

    @bp.post("/decks/<int:did>/delete")
    @require("teacher")
    def delete_deck(did):
        d,l,c=deck(did,True);con=db();con.execute("BEGIN IMMEDIATE")
        history=con.execute("""SELECT 1 FROM practice_sessions WHERE deck_id=?
          UNION ALL SELECT 1 FROM practice_items WHERE deck_id=?
          UNION ALL SELECT 1 FROM studied_decks WHERE deck_id=?
          UNION ALL SELECT 1 FROM card_progress p JOIN cards ca ON ca.id=p.card_id WHERE ca.deck_id=? LIMIT 1""",(did,)*4).fetchone()
        if history:
            con.rollback();flash("This lesson has learner activity. Unpublish it to preserve records.")
            return redirect(url_for("learning.deck_detail",did=did))
        con.execute("DELETE FROM deck_sequence WHERE deck_id=?",(did,))
        con.execute("DELETE FROM cards WHERE deck_id=?",(did,))
        con.execute("DELETE FROM decks WHERE id=?",(did,))
        con.commit();flash("Lesson deleted.")
        return redirect(url_for("learning.lesson_detail",lid=l["id"]))

    def save_card(did, old=None):
        try:
            front=value("front",4000,False); back=value("back",4000,False)
            fi=image("front",old["front_image"] if old else None)
            bi=image("back",old["back_image"] if old else None)
            if not (front or fi) or not (back or bi): raise ValueError("Each side requires text or an image.")
        except ValueError as e:
            flash(str(e))
            return redirect(url_for("learning.edit_card",card_id=old["id"]) if old else url_for("learning.deck_detail",did=did))
        if old:
            db().execute("UPDATE cards SET front=?,back=?,front_image=?,back_image=? WHERE id=?",(front,back,fi,bi,old["id"]))
        else:
            con=db()
            con.execute("BEGIN IMMEDIATE")
            next_id=con.execute("SELECT COALESCE(MAX(id),0)+1 FROM (SELECT id FROM cards UNION ALL SELECT card_id AS id FROM practice_items UNION ALL SELECT card_id AS id FROM card_progress UNION ALL SELECT id FROM retired_curriculum_cards)").fetchone()[0]
            con.execute("INSERT INTO cards(id,deck_id,front,back,front_image,back_image) VALUES(?,?,?,?,?,?)",(next_id,did,front,back,fi,bi))
        db().commit()
        return redirect(url_for("learning.deck_detail",did=did))

    @bp.post("/decks/<int:did>/cards")
    @require("teacher")
    def add_card(did):
        deck(did,True)
        return save_card(did)

    @bp.route("/cards/<int:card_id>/edit",methods=["GET","POST"])
    @require("teacher")
    def edit_card(card_id):
        old,d,l,c=card(card_id,True)
        if request.method=="POST": return save_card(d["id"],old)
        return page("edit_card",card=old,deck=d)

    @bp.post("/cards/<int:card_id>/delete")
    @require("teacher")
    def delete_card(card_id):
        old,d,l,c=card(card_id,True)
        con=db(); con.execute("BEGIN IMMEDIATE")
        con.execute("DELETE FROM cards WHERE id=?",(card_id,))
        if not con.execute("SELECT 1 FROM cards WHERE deck_id=? LIMIT 1",(d["id"],)).fetchone():
            con.execute("UPDATE decks SET published=0 WHERE id=?",(d["id"],))
        con.commit()
        return redirect(url_for("learning.deck_detail",did=d["id"]))

    @bp.get("/cards/<int:card_id>/image/<side>")
    @require()
    def card_image(card_id,side):
        if side not in ("front","back"): abort(404)
        old,d,l,c=card(card_id)
        data=old[side+"_image"]
        if not data: abort(404)
        return send_file(io.BytesIO(data),mimetype="image/png",max_age=0)

    from practice import register_practice
    review_view=register_practice(bp,db,require,deck)
    from assessment import register_assessment
    register_assessment(bp,db,require,course,value,image)
    from rewards import register_rewards
    from notices import register_notices
    register_rewards(bp,db,require)
    register_notices(bp,db,require)
    from reminders import register_schedule
    from lectures import register_lectures
    register_schedule(bp,db,require)
    register_lectures(bp,db,require,lesson)
    app.register_blueprint(bp)
