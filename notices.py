"""In-app reminders are computed from authoritative learning state."""
import time
from datetime import datetime
from flask import g, redirect, render_template, request, url_for
from practice import ZONE,today,timestamp
from assessment import assignment_audience_sql, exam_audience_sql

def build_notices(con,student):
    now=int(time.time());day=today();notices=[]
    def add(key,title,detail,route,priority):
        notices.append(dict(key=key,title=title,detail=detail,url=route,priority=priority))
    for grade in con.execute("""SELECT a.id,a.correct_count,a.total,e.title FROM exam_reviews r
      JOIN attempts a ON a.id=r.attempt_id JOIN exams e ON e.id=a.exam_id
      WHERE a.student_id=? AND r.released IS NOT NULL AND a.passed IS NOT NULL ORDER BY r.released DESC LIMIT 30""",(student,)):
        add("result:"+str(grade["id"]),grade["title"],f"Result published · {grade['correct_count']}/{grade['total']}",
            url_for("learning.take_exam",tid=grade["id"]),1)
    for e in con.execute(f"""SELECT e.*,c.level,
      (SELECT COUNT(*) FROM attempts a WHERE a.exam_id=e.id AND a.student_id=n.student_id) AS attempt_count,
      EXISTS(SELECT 1 FROM attempts a WHERE a.exam_id=e.id AND a.student_id=n.student_id AND a.submitted IS NULL) AS active_attempt,
      EXISTS(SELECT 1 FROM attempts a WHERE a.exam_id=e.id AND a.student_id=n.student_id AND a.submitted IS NOT NULL AND a.passed IS NULL) AS pending_attempt
      FROM exams e JOIN courses c ON c.id=e.course_id JOIN enrollments n ON n.course_id=c.id
      WHERE n.student_id=? AND c.published=1 AND e.published=1 AND {exam_audience_sql('e.id','n.student_id')} AND NOT EXISTS(SELECT 1 FROM attempts a WHERE a.exam_id=e.id AND a.student_id=? AND a.passed=1)
      ORDER BY e.opens""",(student,student)):
        n=e["attempt_count"];active=e["active_attempt"];pending=e["pending_attempt"]
        if pending:
            add("review:"+str(e["id"]),e["title"],"Awaiting teacher correction",url_for("learning.exam_detail",eid=e["id"]),1)
            continue
        if active or (n<e["max_attempts"] and (not e["closes"] or e["closes"]>now)):
            add("exam:"+str(e["id"])+":"+str(e["opens"]),e["title"],e["level"]+" · "+("Attempt in progress" if active else "Opens "+timestamp(e["opens"]) if e["opens"]>now else "Test available"),url_for("learning.exam_detail",eid=e["id"]),0)
    for a in con.execute(f"""SELECT a.*,c.level FROM assignments a JOIN courses c ON c.id=a.course_id JOIN enrollments e ON e.course_id=c.id
      WHERE e.student_id=? AND c.published=1 AND a.published=1 AND {assignment_audience_sql('a.id','?')} AND NOT EXISTS
      (SELECT 1 FROM submissions s WHERE s.student_id=? AND s.assignment_id=a.id AND s.status IN ('pending','accepted')) ORDER BY a.due""",(student,student,student)):
        add("assignment:"+str(a["id"])+":"+str(a["due"]),a["title"],a["level"]+" · "+("Due "+timestamp(a["due"]) if a["due"] else "Assignment pending"),url_for("learning.assignment_detail",aid=a["id"]),1)
    from reminders import schedule_rows,learned_categories,due_after_study
    local=datetime.now(ZONE);learned=learned_categories(con,student)
    if con.execute("SELECT 1 FROM custom_reminder_mode WHERE student_id=?",(student,)).fetchone():
        for r in schedule_rows(con,student):
            if r["weekday"]==local.weekday() and r["time"]<=local.strftime("%H:%M") and due_after_study(learned,r["lesson_id"],day):
                add("schedule:"+str(r["id"])+":"+day,r["level"]+" · "+r["title"],"Study reminder · "+r["time"],url_for("learning.lesson_detail",lid=r["lesson_id"]),2)
    else:
        for s in con.execute("""SELECT c.level,l.id category_id,l.title category_title,COALESCE(p.reminder,1) AS reminder,COALESCE(p.reminder_time,'08:00') AS reminder_time
          FROM lessons l JOIN courses c ON c.id=l.course_id
          JOIN enrollments e ON e.course_id=c.id LEFT JOIN level_preferences p ON p.student_id=e.student_id AND p.level=c.level
          WHERE e.student_id=? AND c.published=1
          AND COALESCE((SELECT revision FROM category_rules WHERE lesson_id=l.id),1)=1""",(student,)):
            level=s["level"]
            if not due_after_study(learned,s["category_id"],day):continue
            if not s["reminder"]:continue
            reminder_time=s["reminder_time"]
            if local.strftime("%H:%M")<reminder_time:continue
            add("revision:"+level+":"+str(s["category_id"])+":"+day,level+" · "+s["category_title"]+" revision","Due today",url_for("learning.lesson_detail",lid=s["category_id"]),2)
    read={r[0] for r in con.execute("SELECT notice_key FROM notice_reads WHERE student_id=?",(student,))}
    for n in notices:n["unread"]=n["key"] not in read
    return sorted(notices,key=lambda n:n["priority"])

def build_teacher_notices(con,teacher,owner=False):
    notices=[]
    def add(key,title,detail,route,priority):
        notices.append(dict(key=key,title=title,detail=detail,url=route,priority=priority))
    if owner:
        for p in con.execute("""SELECT u.id,u.name,p.requested_at FROM password_requests p
          JOIN users u ON u.id=p.user_id WHERE p.status='pending' AND u.owner=0
          AND NOT EXISTS(SELECT 1 FROM archived_students a WHERE a.user_id=u.id)
          ORDER BY p.requested_at DESC"""):
            add("password-request:"+str(p["id"])+":"+str(p["requested_at"]),
                "Password reset requested",p["name"]+" · "+timestamp(p["requested_at"]),
                url_for("person_profile",uid=p["id"]),0)
    for s in con.execute("""SELECT s.id,s.assignment_id,s.submitted,u.name,a.title,c.title AS course_title
      FROM submissions s JOIN assignments a ON a.id=s.assignment_id
      JOIN courses c ON c.id=a.course_id JOIN users u ON u.id=s.student_id
      WHERE s.status='pending' AND (?=1 OR c.teacher_id=?)
      ORDER BY s.submitted DESC""",(int(owner),teacher)):
        add("submission-review:"+str(s["id"]),s["title"],
            s["name"]+" · Submission to review · "+s["course_title"],
            url_for("learning.assignment_detail",aid=s["assignment_id"]),1)
    for a in con.execute("""SELECT t.id,t.exam_id,u.name,e.title,c.title AS course_title
      FROM attempts t JOIN exams e ON e.id=t.exam_id JOIN courses c ON c.id=e.course_id
      JOIN users u ON u.id=t.student_id WHERE t.submitted IS NOT NULL AND t.passed IS NULL
      AND (?=1 OR c.teacher_id=?) ORDER BY t.submitted DESC""",(int(owner),teacher)):
        add("attempt-review:"+str(a["id"]),a["title"],a["name"]+" · Test to review · "+a["course_title"],
            url_for("learning.review_attempt",tid=a["id"]),1)
    read={r[0] for r in con.execute("SELECT notice_key FROM notice_reads WHERE student_id=?",(teacher,))}
    for n in notices:n["unread"]=n["key"] not in read
    return notices

def notices_for(con,user):
    return build_notices(con,user["id"]) if user["role"]=="student" else build_teacher_notices(con,user["id"],bool(user["owner"]))

def register_notices(bp,db,require):
    @bp.get("/notifications")
    @require()
    def notifications():
        return render_template("app.html",page="notifications",notices=notices_for(db(),g.user))
    @bp.post("/notifications/read")
    @require()
    def read_notifications():
        con=db();student=g.user["id"]
        notices=notices_for(con,g.user);key=request.form.get("key","")
        matches=[n for n in notices if key=="all" or n["key"]==key]
        con.executemany("INSERT OR IGNORE INTO notice_reads VALUES(?,?,?)",[(student,n["key"],int(time.time())) for n in matches])
        con.commit()
        return redirect(matches[0]["url"] if key!="all" and matches else url_for("learning.notifications"))
