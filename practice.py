"""Durable practice, daily review, progress, and provisional XP rewards."""
import random
from curriculum import unlocked_sql, next_deck
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from flask import abort, flash, g, redirect, render_template, request, url_for, jsonify, session

SCHEMA = """
CREATE TABLE IF NOT EXISTS level_preferences (
 student_id INTEGER NOT NULL REFERENCES users(id), level TEXT NOT NULL,
 target INTEGER NOT NULL DEFAULT 30 CHECK(target BETWEEN 1 AND 500),
 reminder INTEGER NOT NULL DEFAULT 1, reminder_time TEXT NOT NULL DEFAULT '08:00',
 PRIMARY KEY(student_id,level)
);
CREATE TABLE IF NOT EXISTS card_progress (
 student_id INTEGER NOT NULL REFERENCES users(id), card_id INTEGER NOT NULL,
 known INTEGER NOT NULL CHECK(known IN (0,1)), reviewed_at INTEGER NOT NULL,
 PRIMARY KEY(student_id,card_id)
);
CREATE TABLE IF NOT EXISTS studied_decks (
 student_id INTEGER NOT NULL REFERENCES users(id), deck_id INTEGER NOT NULL REFERENCES decks(id),
 studied_at INTEGER NOT NULL, PRIMARY KEY(student_id,deck_id)
);
CREATE TABLE IF NOT EXISTS practice_sessions (
 id INTEGER PRIMARY KEY, student_id INTEGER NOT NULL REFERENCES users(id),
 level TEXT NOT NULL, deck_id INTEGER REFERENCES decks(id), kind TEXT NOT NULL CHECK(kind IN ('study','revision')),
 day TEXT, filter TEXT NOT NULL DEFAULT 'all', started_at INTEGER NOT NULL,
 completed_at INTEGER
);
CREATE UNIQUE INDEX IF NOT EXISTS daily_review_unique ON practice_sessions(student_id,level,day) WHERE kind='revision';
CREATE UNIQUE INDEX IF NOT EXISTS active_study_unique ON practice_sessions(student_id,deck_id,filter) WHERE kind='study' AND completed_at IS NULL;
CREATE TABLE IF NOT EXISTS practice_items (
 id INTEGER PRIMARY KEY, session_id INTEGER NOT NULL REFERENCES practice_sessions(id),
 card_id INTEGER NOT NULL, deck_id INTEGER NOT NULL, position INTEGER NOT NULL,
 answer INTEGER CHECK(answer IN (0,1,2)), answered_at INTEGER,
 UNIQUE(session_id,card_id)
);
CREATE TABLE IF NOT EXISTS learning_xp (
 id INTEGER PRIMARY KEY, student_id INTEGER NOT NULL REFERENCES users(id),
 level TEXT NOT NULL, source TEXT NOT NULL, source_id TEXT NOT NULL,
 amount INTEGER NOT NULL CHECK(amount>0), earned_at INTEGER NOT NULL,
 UNIQUE(student_id,source,source_id)
);
"""
ZONE=ZoneInfo("Asia/Yangon")
RNG=random.SystemRandom()
def now(): return int(time.time())
def today(): return datetime.now(ZONE).date().isoformat()
def timestamp(value):
    return datetime.fromtimestamp(value,ZONE).strftime("%d %b %Y, %H:%M") if value else "—"

from points import state as point_state, rankings, rank
def streak_stats(con,student,level):
    return point_state(con,student)
def rank_for(con,student,level):
    return rank(con,student)

def register_practice(bp,db,require,deck):
    def page(view,**kw):
        return render_template("app.html",page="practice",view=view,**kw)
    def uid(): return g.user["id"]
    def levels():
        return [r[0] for r in db().execute("""SELECT DISTINCT c.level FROM courses c JOIN enrollments e ON e.course_id=c.id
          WHERE e.student_id=? AND c.published=1 ORDER BY c.level DESC""",(uid(),))]
    def check_level(level):
        if level not in levels(): abort(403)
    def settings(level):
        return db().execute("SELECT * FROM level_preferences WHERE student_id=? AND level=?",(uid(),level)).fetchone() or {"target":30,"reminder":1,"reminder_time":"08:00"}
    def visible_cards(level, studied=False, did=None):
        return db().execute(f"""SELECT ca.id,ca.deck_id,cp.known,cp.reviewed_at
            FROM cards ca JOIN decks d ON d.id=ca.deck_id JOIN lessons l ON l.id=d.lesson_id
            JOIN courses c ON c.id=l.course_id JOIN enrollments e ON e.course_id=c.id
            LEFT JOIN card_progress cp ON cp.card_id=ca.id AND cp.student_id=e.student_id
            WHERE e.student_id=? AND c.level=? AND c.published=1 AND d.published=1
            AND {unlocked_sql("d.id","e.student_id")} AND (? IS NULL OR d.id=?) AND (?=0 OR (COALESCE((SELECT revision FROM category_rules WHERE lesson_id=l.id),1)=1 AND EXISTS(SELECT 1 FROM studied_decks sd WHERE sd.student_id=e.student_id AND sd.deck_id=d.id)))""",
            (uid(),level,did,did,int(studied))).fetchall()
    def owned_session(sid):
        s=db().execute("SELECT * FROM practice_sessions WHERE id=? AND student_id=?",(sid,uid())).fetchone()
        if not s: abort(404)
        check_level(s["level"])
        if s["deck_id"]: deck(s["deck_id"])
        return s
    def session_items(s, pending=True):
        return db().execute(f"""SELECT pi.*,ca.front,ca.back,ca.front_image IS NOT NULL AS has_front,
             ca.back_image IS NOT NULL AS has_back,d.title AS deck_title,
             EXISTS(SELECT 1 FROM curriculum_tracks t JOIN deck_sequence seq ON seq.lesson_id=t.lesson_id WHERE seq.deck_id=d.id AND t.track='vocabulary') AS vocab_card
             FROM practice_items pi JOIN cards ca ON ca.id=pi.card_id AND ca.deck_id=pi.deck_id
             JOIN decks d ON d.id=ca.deck_id JOIN lessons l ON l.id=d.lesson_id JOIN courses c ON c.id=l.course_id
             JOIN enrollments e ON e.course_id=c.id AND e.student_id=?
             WHERE pi.session_id=? AND pi.answer IS NOT 2 AND (pi.answer IS NULL OR {int(not pending)}=1) AND c.published=1 AND d.published=1 AND {unlocked_sql("d.id","e.student_id")} AND (NOT EXISTS(SELECT 1 FROM practice_sessions s WHERE s.id=pi.session_id AND s.kind='revision') OR COALESCE((SELECT revision FROM category_rules WHERE lesson_id=l.id),1)=1)
             ORDER BY pi.position,pi.id""",(uid(),s["id"])).fetchall()
    def active_items(s):
        return session_items(s)
    def award(level,source,source_id,amount):
        db().execute("INSERT OR IGNORE INTO learning_xp(student_id,level,source,source_id,amount,earned_at) VALUES(?,?,?,?,?,?)",(uid(),level,source,str(source_id),amount,now()))
    def finish_if_ready(s):
        if s["completed_at"] or active_items(s): return
        con=db()
        con.execute("UPDATE practice_items SET answer=2,answered_at=? WHERE session_id=? AND answer IS NULL",(now(),s["id"]))
        answered=con.execute("SELECT COUNT(*) FROM practice_items WHERE session_id=? AND answer IN (0,1)",(s["id"],)).fetchone()[0]
        total=con.execute("SELECT COUNT(*) FROM practice_items WHERE session_id=?",(s["id"],)).fetchone()[0]
        con.execute("UPDATE practice_sessions SET completed_at=? WHERE id=? AND completed_at IS NULL",(now(),s["id"]))
        if s["kind"]=="study" and answered and not con.execute("""SELECT 1 FROM cards ca WHERE ca.deck_id=? AND NOT EXISTS
          (SELECT 1 FROM card_progress cp WHERE cp.student_id=? AND cp.card_id=ca.id)""",(s["deck_id"],uid())).fetchone():
            con.execute("INSERT OR IGNORE INTO studied_decks VALUES(?,?,?)",(uid(),s["deck_id"],now()))
        if s["kind"]=="revision" and s["day"]==today() and answered==total and total>0:
            award(s["level"],"daily_revision",s["level"]+":"+s["day"],20)
    def create_session(level,did,kind,filter,day,rows):
        con=db()
        sid=con.execute("INSERT INTO practice_sessions(student_id,level,deck_id,kind,filter,day,started_at) VALUES(?,?,?,?,?,?,?)",(uid(),level,did,kind,filter,day,now())).lastrowid
        con.executemany("INSERT INTO practice_items(session_id,card_id,deck_id,position) VALUES(?,?,?,?)",[(sid,r["id"],r["deck_id"],i) for i,r in enumerate(rows)])
        return sid

    @bp.get("/offline-pack")
    @require("student")
    def offline_pack():
        rows=db().execute(f"""SELECT ca.id,ca.front,ca.back,ca.front_image IS NOT NULL AS has_front,
          ca.back_image IS NOT NULL AS has_back,d.id AS deck_id,d.title AS deck_title,
          l.title AS lesson_title,c.title AS course_title,cp.known
          FROM cards ca JOIN decks d ON d.id=ca.deck_id JOIN lessons l ON l.id=d.lesson_id
          JOIN courses c ON c.id=l.course_id JOIN enrollments e ON e.course_id=c.id
          LEFT JOIN card_progress cp ON cp.card_id=ca.id AND cp.student_id=e.student_id
          WHERE e.student_id=? AND c.published=1 AND d.published=1
          AND {unlocked_sql("d.id","e.student_id")} ORDER BY c.id,l.id,d.id,ca.id""",(uid(),)).fetchall()
        cards=[]
        for r in rows:
            item=dict(r)
            for side in ("front","back"):
                item[side+"_url"]=url_for("learning.card_image",card_id=r["id"],side=side) if item.pop("has_"+side) else None
            cards.append(item)
        return jsonify(scope=str(uid())+":"+str(session["version"]),csrf=session["csrf"],cards=cards)

    @bp.post("/offline-sync")
    @require("student")
    def offline_sync():
        data=request.get_json(silent=True)
        if not isinstance(data,dict) or data.get("scope")!=str(uid())+":"+str(session["version"]):
            abort(403)
        events=data.get("events")
        if not isinstance(events,list) or len(events)>100: abort(400)
        con=db();con.execute("BEGIN IMMEDIATE")
        accepted=[];rejected=[]
        for event in events:
            if not isinstance(event,dict): abort(400)
            key=event.get("key");cid=event.get("card_id");known=event.get("known");ts=event.get("time")
            if not isinstance(key,str) or len(key)>100 or type(cid) is not int or type(known) is not int or known not in (0,1) or type(ts) is not int:
                abort(400)
            row=con.execute(f"""SELECT d.id AS deck_id,c.level FROM cards ca JOIN decks d ON d.id=ca.deck_id
              JOIN lessons l ON l.id=d.lesson_id JOIN courses c ON c.id=l.course_id
              JOIN enrollments e ON e.course_id=c.id WHERE ca.id=? AND e.student_id=?
              AND c.published=1 AND d.published=1 AND {unlocked_sql("d.id","e.student_id")}""",(cid,uid())).fetchone()
            if not row:
                rejected.append(key);continue
            ts=max(1,min(ts,now()))
            con.execute("""INSERT INTO card_progress VALUES(?,?,?,?) ON CONFLICT(student_id,card_id)
              DO UPDATE SET known=excluded.known,reviewed_at=excluded.reviewed_at
              WHERE excluded.reviewed_at>card_progress.reviewed_at""",(uid(),cid,known,ts))
            con.execute("INSERT OR IGNORE INTO study_days VALUES(?,?)",(uid(),datetime.fromtimestamp(ts,ZONE).date().isoformat()))
            award(row["level"],"first_card",cid,2)
            if not con.execute("""SELECT 1 FROM cards ca WHERE ca.deck_id=? AND NOT EXISTS
              (SELECT 1 FROM card_progress cp WHERE cp.student_id=? AND cp.card_id=ca.id)""",(row["deck_id"],uid())).fetchone():
                con.execute("INSERT OR IGNORE INTO studied_decks VALUES(?,?,?)",(uid(),row["deck_id"],now()))
            accepted.append(key)
        con.commit()
        return jsonify(accepted=accepted,rejected=rejected)

    @bp.get("/review")
    @require("student")
    def review():
        summaries=[]
        for level in levels():
            pref=settings(level)
            eligible=visible_cards(level,True)
            s=db().execute("SELECT * FROM practice_sessions WHERE student_id=? AND level=? AND kind='revision' AND day=?",(uid(),level,today())).fetchone()
            count=min(pref["target"],len(eligible))
            if s:
                count=db().execute("SELECT COUNT(*) FROM practice_items WHERE session_id=?",(s["id"],)).fetchone()[0]
            done=db().execute("SELECT COUNT(*) FROM practice_items WHERE session_id=? AND answer IN (0,1)",(s["id"],)).fetchone()[0] if s else 0
            summaries.append(dict(level=level,pref=pref,count=count,done=done,session=s,streak=streak(uid(),level)))
        from reminders import categories,schedule_rows,DAYS
        from phone_push import public_key
        con=db()
        return page("review",summaries=summaries,day=today(),push_public=public_key(),reminder_categories=categories(con,uid()),reminders=schedule_rows(con,uid()),weekdays=DAYS,custom_mode=bool(con.execute("SELECT 1 FROM custom_reminder_mode WHERE student_id=?",(uid(),)).fetchone()))

    @bp.post("/review/<level>/settings")
    @require("student")
    def review_settings(level):
        check_level(level)
        target=request.form.get("target",type=int)
        reminder_time=request.form.get("reminder_time","")
        try: datetime.strptime(reminder_time,"%H:%M")
        except ValueError: abort(400)
        if target is None or not 1<=target<=500: abort(400)
        db().execute("""INSERT INTO level_preferences VALUES(?,?,?,?,?) ON CONFLICT(student_id,level)
          DO UPDATE SET target=excluded.target,reminder=excluded.reminder,reminder_time=excluded.reminder_time""",
          (uid(),level,target,int(request.form.get("reminder")=="1"),reminder_time))
        db().commit()
        return redirect(url_for("learning.index",tab="review"))

    @bp.post("/review/<level>/start")
    @require("student")
    def start_review(level):
        check_level(level);con=db();con.execute("BEGIN IMMEDIATE")
        s=con.execute("SELECT id FROM practice_sessions WHERE student_id=? AND level=? AND kind='revision' AND day=?",(uid(),level,today())).fetchone()
        if s:
            con.commit();return redirect(url_for("learning.session_detail",sid=s["id"]))
        eligible=visible_cards(level,True)
        if not eligible:
            con.rollback();flash("Study a complete flashcard set first.");return redirect(url_for("learning.review"))
        # Rotate across decks. Least recently reviewed first; random tie ordering.
        groups={}
        for row in eligible: groups.setdefault(row["deck_id"],[]).append(row)
        for group in groups.values():
            RNG.shuffle(group);group.sort(key=lambda r:r["reviewed_at"] or 0)
        keys=list(groups);RNG.shuffle(keys)
        keys.sort(key=lambda k:groups[k][0]["reviewed_at"] or 0)
        selected=[]
        while keys and len(selected)<settings(level)["target"]:
            for k in keys[:]:
                if len(selected)>=settings(level)["target"]: break
                selected.append(groups[k].pop(0))
                if not groups[k]: keys.remove(k)
        RNG.shuffle(selected)
        sid=create_session(level,None,"revision","all",today(),selected)
        con.commit();return redirect(url_for("learning.session_detail",sid=sid))

    @bp.route("/decks/<int:did>/practice",methods=["GET","POST"])
    @require("student")
    def start_study(did):
        d,l,c=deck(did)
        filter=request.form.get("filter","all") if request.method=="POST" else "all"
        if filter not in ("all","known","unknown","new"): abort(400)
        con=db();con.execute("BEGIN IMMEDIATE")
        s=con.execute("SELECT id FROM practice_sessions WHERE student_id=? AND deck_id=? AND kind='study' AND filter=? AND completed_at IS NULL",(uid(),did,filter)).fetchone()
        if s:
            con.commit();return redirect(url_for("learning.session_detail",sid=s["id"]))
        rows=visible_cards(c["level"],False,did)
        rows=[r for r in rows if filter=="all" or (filter=="known" and r["known"]==1) or (filter=="unknown" and r["known"]==0) or (filter=="new" and r["known"] is None)]
        if not rows:
            con.rollback();flash("No cards match this filter.")
            previous=request.form.get("return_session",type=int)
            if previous and con.execute("SELECT 1 FROM practice_sessions WHERE id=? AND student_id=? AND deck_id=?",(previous,uid(),did)).fetchone():
                return redirect(url_for("learning.session_detail",sid=previous))
            return redirect(url_for("learning.lesson_detail",lid=l["id"]))
        if request.form.get("shuffle")=="1": RNG.shuffle(rows)
        sid=create_session(c["level"],did,"study",filter,None,rows)
        con.commit();return redirect(url_for("learning.session_detail",sid=sid))

    @bp.get("/practice/<int:sid>")
    @require("student")
    def session_detail(sid):
        con=db();s=owned_session(sid)
        items=session_items(s,False)
        # Browsing an active card needs no global writer lock. Recheck under
        # the lock only when the session actually needs finalization.
        if not s["completed_at"] and not any(i["answer"] is None for i in items):
            con.execute("BEGIN IMMEDIATE")
            s=owned_session(sid);finish_if_ready(s)
            s=owned_session(sid);items=session_items(s,False)
        requested=request.args.get("item",type=int)
        current=next((i for i in items if i["id"]==requested),None) if requested else None
        if current is None:
            current=next((i for i in items if i["answer"] is None),None)
        idx=next((n for n,i in enumerate(items) if current and i["id"]==current["id"]),-1)
        previous=items[idx-1]["id"] if idx>0 else None
        following=items[idx+1]["id"] if 0<=idx<len(items)-1 else None
        stats=con.execute("SELECT COUNT(*) total,COALESCE(SUM(answer IN (0,1)),0) done,COALESCE(SUM(answer=1),0) known FROM practice_items WHERE session_id=?",(sid,)).fetchone()
        study_deck,study_lesson=(None,None)
        if s["deck_id"]:
            study_deck,study_lesson,_=deck(s["deck_id"])
        con.commit()
        return page("session",practice=s,item=current,previous=previous,following=following,card_number=idx+1,browse_count=len(items),first_item=items[0]["id"] if items else None,stats=stats,study_deck=study_deck,study_lesson=study_lesson,next_unit=next_deck(con,s["deck_id"],uid()) if s["completed_at"] and s["deck_id"] else None)

    @bp.post("/practice/<int:sid>/answer")
    @require("student")
    def answer(sid):
        con=db();con.execute("BEGIN IMMEDIATE");s=owned_session(sid)
        items=active_items(s) if not s["completed_at"] else []
        item_id=request.form.get("item_id",type=int);known=request.form.get("known",type=int)
        if known not in (0,1): abort(400)
        item=next((i for i in items if i["id"]==item_id),None)
        if item:
            ts=now()
            con.execute("UPDATE practice_items SET answer=?,answered_at=? WHERE id=? AND answer IS NULL",(known,ts,item_id))
            con.execute("""INSERT INTO card_progress VALUES(?,?,?,?) ON CONFLICT(student_id,card_id)
              DO UPDATE SET known=excluded.known,reviewed_at=excluded.reviewed_at""",(uid(),item["card_id"],known,ts))
            award(s["level"],"first_card",item["card_id"],2)
        finish_if_ready(s)
        pending=active_items(s)
        following=next((i for i in pending if item and i["position"]>item["position"]),None)
        if following is None and pending: following=pending[0]
        con.commit()
        return redirect(url_for("learning.session_detail",sid=sid,item=following["id"]) if following else url_for("learning.session_detail",sid=sid))

    @bp.post("/practice/<int:sid>/shuffle")
    @require("student")
    def shuffle(sid):
        con=db();con.execute("BEGIN IMMEDIATE");s=owned_session(sid)
        rows=list(active_items(s));positions=sorted(r["position"] for r in rows);RNG.shuffle(rows)
        con.executemany("UPDATE practice_items SET position=? WHERE id=?",[(pos,r["id"]) for pos,r in zip(positions,rows)])
        con.commit();return redirect(url_for("learning.session_detail",sid=sid))

    def streak(student,level):
        return streak_stats(db(),student,level)

    @bp.get("/leaderboard")
    @require("student")
    def leaderboard():
        rows=rankings(db())
        own=next((r for r in rows if r["id"]==uid()),None)
        return page("leaderboard",rows=rows[:10]+([own] if own and own["rank"]>10 else []),ranking_count=len(rows),own=own,total=own["points"] if own else 0,streak=own)

    @bp.get("/activity/<int:student_id>")
    @require("owner")
    def activity(student_id):
        student=db().execute("SELECT * FROM users WHERE id=? AND role='student' AND (?=1 OR created_by=?)",(student_id,g.user["owner"],uid())).fetchone()
        if not student: abort(403)
        rows=db().execute("""SELECT s.*,d.title AS deck_title,COUNT(i.id) AS total,
          COALESCE(SUM(i.answer IN (0,1)),0) AS answered,COALESCE(SUM(i.answer=1),0) AS known
          FROM practice_sessions s LEFT JOIN decks d ON d.id=s.deck_id LEFT JOIN practice_items i ON i.session_id=s.id
          WHERE s.student_id=? GROUP BY s.id ORDER BY s.started_at DESC LIMIT 200""",(student_id,)).fetchall()
        breakdown=db().execute("""SELECT s.id,d.title,COUNT(i.id) AS total,COALESCE(SUM(i.answer IN (0,1)),0) AS answered
           FROM practice_sessions s JOIN practice_items i ON i.session_id=s.id JOIN decks d ON d.id=i.deck_id
           WHERE s.student_id=? GROUP BY s.id,d.id""",(student_id,)).fetchall()
        return page("activity",student=student,rows=rows,breakdown=breakdown,timestamp=timestamp)

    return review
