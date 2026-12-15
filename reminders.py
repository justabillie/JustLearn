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

def learned_categories(con,uid):
    # All completed/answered learning types contribute a category-specific local date.
    return {r[0]:r[1] for r in con.execute("""SELECT lid,MAX(study_date) FROM (
      SELECT d.lesson_id lid,date(cp.reviewed_at,'unixepoch','+6 hours','+30 minutes') AS study_date
        FROM card_progress cp JOIN cards ca ON ca.id=cp.card_id JOIN decks d ON d.id=ca.deck_id WHERE cp.student_id=? AND d.published=1
      UNION ALL SELECT d.lesson_id,date(sd.studied_at,'unixepoch','+6 hours','+30 minutes')
        FROM studied_decks sd JOIN decks d ON d.id=sd.deck_id WHERE sd.student_id=? AND d.published=1
      UNION ALL SELECT a.lesson_id,p.day FROM lecture_completions p JOIN lectures a ON a.id=p.lecture_id WHERE p.student_id=? AND a.published=1
      UNION ALL SELECT x.lesson_id,date(t.submitted,'unixepoch','+6 hours','+30 minutes') FROM attempts t JOIN exam_categories x ON x.exam_id=t.exam_id JOIN exams e ON e.id=t.exam_id WHERE t.student_id=? AND t.submitted IS NOT NULL AND e.published=1
      UNION ALL SELECT x.lesson_id,date(s.submitted,'unixepoch','+6 hours','+30 minutes') FROM submissions s JOIN assignment_categories x ON x.assignment_id=s.assignment_id JOIN assignments a ON a.id=s.assignment_id WHERE s.student_id=? AND a.published=1
      ) AS learned WHERE study_date IS NOT NULL GROUP BY lid""",(uid,uid,uid,uid,uid))}
def due_after_study(learned,lid,day):
    return lid in learned and learned[lid]<day
