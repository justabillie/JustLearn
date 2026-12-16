"""One score: earned XP minus one bounded penalty per broken activity streak."""
from datetime import date,datetime,timedelta
from zoneinfo import ZoneInfo
ZONE=ZoneInfo("Asia/Yangon")
PENALTY=10
SCHEMA="""
CREATE TABLE IF NOT EXISTS point_policy(id INTEGER PRIMARY KEY CHECK(id=1), starts TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS study_days(
 student_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
 day TEXT NOT NULL, PRIMARY KEY(student_id,day));
CREATE TABLE IF NOT EXISTS profile_photos(
 user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE, image BLOB NOT NULL);
CREATE TRIGGER IF NOT EXISTS day_on_rating AFTER UPDATE OF answer ON practice_items
WHEN NEW.answer IN (0,1) AND OLD.answer IS NULL
BEGIN INSERT OR IGNORE INTO study_days SELECT student_id,date(NEW.answered_at,'unixepoch','+6 hours','+30 minutes') FROM practice_sessions WHERE id=NEW.session_id; END;
CREATE TRIGGER IF NOT EXISTS day_on_exam AFTER UPDATE OF submitted ON attempts
WHEN NEW.submitted IS NOT NULL AND OLD.submitted IS NULL
BEGIN INSERT OR IGNORE INTO study_days VALUES(NEW.student_id,date(NEW.submitted,'unixepoch','+6 hours','+30 minutes')); END;
CREATE TRIGGER IF NOT EXISTS day_on_assignment AFTER INSERT ON submissions
BEGIN INSERT OR IGNORE INTO study_days VALUES(NEW.student_id,date(NEW.submitted,'unixepoch','+6 hours','+30 minutes')); END;
"""
def today():
    return datetime.now(ZONE).date()
def initialize(con):
    con.execute("INSERT OR IGNORE INTO point_policy VALUES(1,?)",(today().isoformat(),))
    con.execute("""INSERT OR IGNORE INTO study_days SELECT s.student_id,date(i.answered_at,'unixepoch','+6 hours','+30 minutes') FROM practice_items i JOIN practice_sessions s ON s.id=i.session_id WHERE i.answer IN (0,1) AND i.answered_at IS NOT NULL""")
    con.execute("""INSERT OR IGNORE INTO study_days SELECT student_id,date(submitted,'unixepoch','+6 hours','+30 minutes') FROM attempts WHERE submitted IS NOT NULL""")
    con.execute("""INSERT OR IGNORE INTO study_days SELECT student_id,date(submitted,'unixepoch','+6 hours','+30 minutes') FROM submissions""")
def calculate(days,earned,starts,asof):
    days=sorted(set(d for d in days if d<=asof))
    breaks=[]
    for n,d in enumerate(days):
        missed=d+timedelta(days=1)
        nxt=days[n+1] if n+1<len(days) else asof
        if missed<nxt and missed>=starts: breaks.append(missed)
    score=0
    for d in sorted(set(earned)|set(breaks)):
        if d>asof: continue
        score+=earned.get(d,0)
        if d in breaks: score=max(0,score-PENALTY)
    best=run=0;prev=None
    for d in days:
        run=run+1 if prev and d-prev==timedelta(days=1) else 1
        best=max(best,run);prev=d
    return dict(points=score,current=run if prev and (asof-prev).days<=1 else 0,best=best,days=len(days))
def state(con,student,asof=None):
    asof=asof or today()
    starts=date.fromisoformat(con.execute("SELECT starts FROM point_policy WHERE id=1").fetchone()[0])
    days=[date.fromisoformat(r[0]) for r in con.execute("SELECT day FROM study_days WHERE student_id=?",(student,))]
    earned={date.fromisoformat(r[0]):r[1] for r in con.execute("""SELECT date(earned_at,'unixepoch','+6 hours','+30 minutes'),SUM(amount) FROM learning_xp WHERE student_id=? GROUP BY 1""",(student,))}
    return calculate(days,earned,starts,asof)
def rankings(con):
    rows=[]
    users=con.execute("""SELECT u.id,u.username,EXISTS(SELECT 1 FROM profile_photos p WHERE p.user_id=u.id) has_photo FROM users u WHERE u.role='student' AND u.username IS NOT NULL AND NOT EXISTS(SELECT 1 FROM archived_students a WHERE a.user_id=u.id)""").fetchall()
    if not users:return rows
    ids={u["id"] for u in users}
    starts=date.fromisoformat(con.execute("SELECT starts FROM point_policy WHERE id=1").fetchone()[0])
    days={i:[] for i in ids};earned={i:{} for i in ids}
    for r in con.execute("SELECT student_id,day FROM study_days"):
        if r[0] in ids:days[r[0]].append(date.fromisoformat(r[1]))
    for r in con.execute("""SELECT student_id,date(earned_at,'unixepoch','+6 hours','+30 minutes'),SUM(amount) FROM learning_xp GROUP BY 1,2"""):
        if r[0] in ids:earned[r[0]][date.fromisoformat(r[1])]=r[2]
    asof=today()
    for r in users:
        rows.append(dict(r,**calculate(days[r["id"]],earned[r["id"]],starts,asof)))
    rows.sort(key=lambda r:(-r["points"],r["id"]))
    for n,r in enumerate(rows,1): r["rank"]=n
    return rows
def rank(con,student):
    return next((r["rank"] for r in rankings(con) if r["id"]==student),None)

def weekly_top_badges(con,student,asof=None,limit=12):
    """Return completed-week Top 3 badges only when weekly XP improved.

    Weeks run Monday-Sunday in Myanmar time. The top three are selected from
    active, activated students by XP earned during that calendar week; ties
    use the same stable student-ID ordering as the all-time leaderboard.
    A selected student receives a badge only if their XP is positive and
    strictly greater than their XP in the immediately preceding week.
    """
    asof=asof or today()
    current_week=asof-timedelta(days=asof.weekday())
    active={r[0] for r in con.execute("""SELECT u.id FROM users u
        WHERE u.role='student' AND u.username IS NOT NULL
        AND NOT EXISTS(SELECT 1 FROM archived_students a WHERE a.user_id=u.id)""")}
    if student not in active:
        return []
    daily=con.execute("""SELECT student_id,date(earned_at,'unixepoch','+6 hours','+30 minutes'),SUM(amount)
        FROM learning_xp GROUP BY 1,2""").fetchall()
    weekly={}
    for row in daily:
        uid=row[0]
        if uid not in active:
            continue
        day=date.fromisoformat(row[1])
        week=day-timedelta(days=day.weekday())
        if week>=current_week:
            continue
        totals=weekly.setdefault(week,{})
        totals[uid]=totals.get(uid,0)+row[2]
    badges=[]
    for week in sorted(weekly):
        totals=weekly[week]
        previous=weekly.get(week-timedelta(days=7),{})
        top=sorted(totals.items(),key=lambda item:(-item[1],item[0]))[:3]
        for place,(uid,xp) in enumerate(top,1):
            if uid==student and xp>0 and xp>previous.get(uid,0):
                badges.append("Weekly Top "+str(place)+" · "+week.strftime("%d %b %Y"))
    return badges[-limit:]
