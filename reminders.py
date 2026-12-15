"""Student-controlled weekly reminders for any enrolled category."""
from datetime import datetime
from zoneinfo import ZoneInfo
from flask import abort,g,redirect,request,url_for
ZONE=ZoneInfo("Asia/Yangon")
SCHEMA="""
CREATE TABLE IF NOT EXISTS custom_reminder_mode(student_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE);
CREATE TABLE IF NOT EXISTS category_reminders(
 id INTEGER PRIMARY KEY AUTOINCREMENT,student_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
 lesson_id INTEGER NOT NULL REFERENCES lessons(id) ON DELETE CASCADE,
 weekday INTEGER NOT NULL CHECK(weekday BETWEEN 0 AND 6), time TEXT NOT NULL,
 UNIQUE(student_id,lesson_id,weekday,time));
"""
DAYS=("Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday")
def categories(con,uid):
    return con.execute("""SELECT l.id,l.title,c.level,c.title course_title FROM lessons l JOIN courses c ON c.id=l.course_id
      JOIN enrollments e ON e.course_id=c.id WHERE e.student_id=? AND c.published=1 ORDER BY c.level DESC,l.position""",(uid,)).fetchall()
def schedule_rows(con,uid):
    return con.execute("""SELECT r.*,l.title,c.level FROM category_reminders r JOIN lessons l ON l.id=r.lesson_id
      JOIN courses c ON c.id=l.course_id JOIN enrollments e ON e.course_id=c.id AND e.student_id=r.student_id
      WHERE r.student_id=? AND c.published=1 ORDER BY r.weekday,r.time,r.id""",(uid,)).fetchall()
def register_schedule(bp,db,require):
    @bp.post("/reminders")
    @require("student")
    def save_reminder():
        uid=g.user["id"];con=db()
        if request.form.get("mode")=="default":
            con.execute("DELETE FROM category_reminders WHERE student_id=?",(uid,))
            con.execute("DELETE FROM custom_reminder_mode WHERE student_id=?",(uid,))
        elif request.form.get("mode")=="off":
            con.execute("DELETE FROM category_reminders WHERE student_id=?",(uid,))
            con.execute("INSERT OR IGNORE INTO custom_reminder_mode VALUES(?)",(uid,))
        else:
            lid=request.form.get("lesson_id",type=int);t=request.form.get("time","")
            weekdays=request.form.getlist("weekday",type=int)
            if lid not in {r["id"] for r in categories(con,uid)}:abort(403)
            try:
                if datetime.strptime(t,"%H:%M").strftime("%H:%M")!=t: raise ValueError()
            except ValueError:abort(400)
            if not weekdays or any(x not in range(7) for x in weekdays):abort(400)
            con.execute("INSERT OR IGNORE INTO custom_reminder_mode VALUES(?)",(uid,))
            con.executemany("INSERT OR IGNORE INTO category_reminders(student_id,lesson_id,weekday,time) VALUES(?,?,?,?)",[(uid,lid,d,t) for d in set(weekdays)])
        con.commit();return redirect(url_for("learning.index",tab="review"))
    @bp.post("/reminders/<int:rid>/delete")
    @require("student")
    def delete_reminder(rid):
        db().execute("DELETE FROM category_reminders WHERE id=? AND student_id=?",(rid,g.user["id"]))
        db().commit();return redirect(url_for("learning.index",tab="review"))
