"""In-app reminders are computed from authoritative learning state."""
import time
from datetime import datetime
from flask import g, redirect, render_template, request, url_for
from practice import ZONE,today,timestamp

def build_notices(con,student):
    now=int(time.time());day=today();notices=[]
    def add(key,title,detail,route,priority):
        notices.append(dict(key=key,title=title,detail=detail,url=route,priority=priority))
    for e in con.execute("""SELECT e.*,c.level FROM exams e JOIN courses c ON c.id=e.course_id JOIN enrollments n ON n.course_id=c.id
      WHERE n.student_id=? AND c.published=1 AND e.published=1 AND NOT EXISTS(SELECT 1 FROM attempts a WHERE a.exam_id=e.id AND a.student_id=? AND a.passed=1)
      ORDER BY e.opens""",(student,student)):
        n=con.execute("SELECT COUNT(*) FROM attempts WHERE exam_id=? AND student_id=?",(e["id"],student)).fetchone()[0]
        active=con.execute("SELECT id FROM attempts WHERE exam_id=? AND student_id=? AND submitted IS NULL",(e["id"],student)).fetchone()
        pending=con.execute("SELECT 1 FROM attempts WHERE exam_id=? AND student_id=? AND submitted IS NOT NULL AND passed IS NULL",(e["id"],student)).fetchone()
        if pending:
            add("review:"+str(e["id"]),e["title"],"Awaiting teacher correction",url_for("learning.exam_detail",eid=e["id"]),1)
            continue
        if active or (n<e["max_attempts"] and (not e["closes"] or e["closes"]>now)):
            add("exam:"+str(e["id"])+":"+str(e["opens"]),e["title"],e["level"]+" · "+("Attempt in progress" if active else "Opens "+timestamp(e["opens"]) if e["opens"]>now else "Test available"),url_for("learning.exam_detail",eid=e["id"]),0)
    for a in con.execute("""SELECT a.*,c.level FROM assignments a JOIN courses c ON c.id=a.course_id JOIN enrollments e ON e.course_id=c.id
      WHERE e.student_id=? AND c.published=1 AND a.published=1 AND NOT EXISTS
      (SELECT 1 FROM submissions s WHERE s.student_id=? AND s.assignment_id=a.id AND s.status IN ('pending','accepted')) ORDER BY a.due""",(student,student)):
        add("assignment:"+str(a["id"])+":"+str(a["due"]),a["title"],a["level"]+" · "+("Due "+timestamp(a["due"]) if a["due"] else "Assignment pending"),url_for("learning.assignment_detail",aid=a["id"]),1)
    if con.execute("SELECT 1 FROM custom_reminder_mode WHERE student_id=?",(student,)).fetchone():
        from reminders import schedule_rows
        local=datetime.now(ZONE)
        for r in schedule_rows(con,student):
            if r["weekday"]==local.weekday() and r["time"]<=local.strftime("%H:%M"):
                add("schedule:"+str(r["id"])+":"+day,r["level"]+" · "+r["title"],"Study reminder · "+r["time"],url_for("learning.lesson_detail",lid=r["lesson_id"]),2)
    else:
        for s in con.execute("""SELECT DISTINCT c.level,l.id AS category_id,l.title AS category_title FROM studied_decks sd JOIN decks d ON d.id=sd.deck_id JOIN lessons l ON l.id=d.lesson_id
          JOIN courses c ON c.id=l.course_id JOIN enrollments e ON e.course_id=c.id AND e.student_id=sd.student_id
          WHERE sd.student_id=? AND d.published=1 AND c.published=1 AND COALESCE((SELECT revision FROM category_rules WHERE lesson_id=l.id),1)=1""",(student,)):
            level=s["level"]
            if con.execute("SELECT 1 FROM practice_sessions WHERE student_id=? AND level=? AND day=? AND kind='revision' AND completed_at IS NOT NULL",(student,level,day)).fetchone():continue
            pref=con.execute("SELECT * FROM level_preferences WHERE student_id=? AND level=?",(student,level)).fetchone()
            if pref and not pref["reminder"]:continue
            reminder_time=pref["reminder_time"] if pref else "08:00"
            add("revision:"+level+":"+str(s["category_id"])+":"+day,level+" · "+s["category_title"]+" revision","Due today · Reminder "+reminder_time,url_for("learning.review"),2)
    read={r[0] for r in con.execute("SELECT notice_key FROM notice_reads WHERE student_id=?",(student,))}
    for n in notices:n["unread"]=n["key"] not in read
    return sorted(notices,key=lambda n:n["priority"])

def register_notices(bp,db,require):
    @bp.get("/notifications")
    @require("student")
    def notifications():
        return render_template("app.html",page="notifications",notices=build_notices(db(),g.user["id"]))
    @bp.post("/notifications/read")
    @require("student")
    def read_notifications():
        con=db();student=g.user["id"]
        notices=build_notices(con,student);key=request.form.get("key","")
        matches=[n for n in notices if key=="all" or n["key"]==key]
        con.executemany("INSERT OR IGNORE INTO notice_reads VALUES(?,?,?)",[(student,n["key"],int(time.time())) for n in matches])
        con.commit()
        return redirect(matches[0]["url"] if key!="all" and matches else url_for("learning.notifications"))
