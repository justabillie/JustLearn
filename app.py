import os
import re
import secrets
import sqlite3
import time
from datetime import timedelta
from functools import wraps, lru_cache
from pathlib import Path
import hashlib
import hmac
from learning import SCHEMA as LEARNING_SCHEMA, register_learning
from practice import SCHEMA as PRACTICE_SCHEMA
from assessment import SCHEMA as ASSESSMENT_SCHEMA
from rewards import SCHEMA as REWARD_SCHEMA, seed as seed_rewards, badges_for
from notices import build_notices, build_teacher_notices
from points import SCHEMA as POINT_SCHEMA, initialize as init_points, state as point_state
from reminders import SCHEMA as REMINDER_SCHEMA
from lectures import SCHEMA as LECTURE_SCHEMA
from phone_push import SCHEMA as PUSH_SCHEMA, register_push
from curriculum import SCHEMA as CURRICULUM_SCHEMA, load_payload, import_curriculum, remove_test_lessons

import click
from flask import (Flask, abort, flash, g, redirect, render_template,
                   request, session, url_for)
from werkzeug.security import generate_password_hash, check_password_hash

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
 id INTEGER PRIMARY KEY, name TEXT NOT NULL,
 role TEXT NOT NULL CHECK(role IN ('teacher','student')),
 owner INTEGER NOT NULL DEFAULT 0 CHECK(owner IN (0,1)),
 created_by INTEGER REFERENCES users(id),
 username TEXT UNIQUE COLLATE NOCASE, password_hash TEXT,
 version INTEGER NOT NULL DEFAULT 1,
 created_at INTEGER NOT NULL,
 CHECK(owner=0 OR role='teacher'),
 CHECK((username IS NULL) = (password_hash IS NULL))
);
CREATE UNIQUE INDEX IF NOT EXISTS single_owner ON users(owner) WHERE owner=1;
CREATE TABLE IF NOT EXISTS invitations (
 user_id INTEGER PRIMARY KEY REFERENCES users(id),
 digest TEXT UNIQUE NOT NULL, expires_at INTEGER NOT NULL,
 used_at INTEGER
);
CREATE TABLE IF NOT EXISTS password_requests (
 user_id INTEGER PRIMARY KEY REFERENCES users(id),
 status TEXT NOT NULL CHECK(status IN ('pending','approved','used','denied')),
 requested_at INTEGER NOT NULL, approved_at INTEGER
);
CREATE TABLE IF NOT EXISTS password_reset_codes (
 user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
 digest TEXT UNIQUE NOT NULL, expires_at INTEGER NOT NULL, used_at INTEGER
);
CREATE TABLE IF NOT EXISTS audit (
 id INTEGER PRIMARY KEY, actor_id INTEGER REFERENCES users(id),
 target_id INTEGER REFERENCES users(id), action TEXT NOT NULL, at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS archived_students (
 user_id INTEGER PRIMARY KEY REFERENCES users(id), archived_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS person_submissions (
 actor_id INTEGER NOT NULL REFERENCES users(id), token TEXT NOT NULL,
 user_id INTEGER NOT NULL REFERENCES users(id), PRIMARY KEY(actor_id,token)
);
CREATE TABLE IF NOT EXISTS retired_user_ids (
 id INTEGER PRIMARY KEY
);
CREATE TABLE IF NOT EXISTS retired_person_tokens (
 actor_id INTEGER NOT NULL REFERENCES users(id), token TEXT NOT NULL,
 PRIMARY KEY(actor_id,token)
);
CREATE TABLE IF NOT EXISTS rate_limits (
 scope TEXT PRIMARY KEY, bucket INTEGER NOT NULL, count INTEGER NOT NULL
);
"""
ALL_SCHEMA = SCHEMA + LEARNING_SCHEMA + PRACTICE_SCHEMA + ASSESSMENT_SCHEMA + REWARD_SCHEMA + CURRICULUM_SCHEMA + POINT_SCHEMA + REMINDER_SCHEMA + LECTURE_SCHEMA + PUSH_SCHEMA

USERNAME = re.compile(r"[a-zA-Z0-9_.-]{3,32}\Z")

def now():
    return int(time.time())

def create_app(config=None):
    app = Flask(__name__, instance_relative_config=True)
    app.config.update(
        SECRET_KEY=os.getenv("JUSTLEARN_SECRET"),
        DATABASE=str(Path(app.instance_path) / "justlearn.sqlite3"),
        DATABASE_URL=os.getenv("DATABASE_URL"),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.getenv("JUSTLEARN_SECURE_COOKIE") == "1",
        PERMANENT_SESSION_LIFETIME=timedelta(days=365),
        SESSION_REFRESH_EACH_REQUEST=True,
        MAX_CONTENT_LENGTH=5 * 1024 * 1024,
    )
    if config:
        app.config.update(config)
    if not app.config["SECRET_KEY"] or len(app.config["SECRET_KEY"]) < 32:
        raise RuntimeError("Set JUSTLEARN_SECRET to a stable random value of at least 32 characters.")
    if os.getenv("VERCEL") and not app.config["DATABASE_URL"]:
        raise RuntimeError("Hosted JustLearn requires DATABASE_URL; SQLite is not a durable Vercel database.")
    if not app.config["DATABASE_URL"]:
        Path(app.config["DATABASE"]).parent.mkdir(parents=True, exist_ok=True)

    def db():
        if "db" not in g:
            if app.config["DATABASE_URL"]:
                from postgres_db import Postgres
                g.db=Postgres(app.config["DATABASE_URL"])
            else:
                g.db = sqlite3.connect(app.config["DATABASE"], timeout=10)
                g.db.row_factory = sqlite3.Row
                g.db.execute("PRAGMA foreign_keys=ON")
        return g.db

    @app.teardown_appcontext
    def close_db(_error):
        if "db" in g:
            g.db.close()

    def init_db():
        db().executescript(ALL_SCHEMA)
        seed_rewards(db())
        init_points(db())
        db().commit()

    def audit(action, target=None, actor=None):
        db().execute("INSERT INTO audit(actor_id,target_id,action,at) VALUES(?,?,?,?)",
                     (actor if actor is not None else (g.user["id"] if getattr(g,"user",None) else None),
                      target, action, now()))

    def valid_credentials(username, password):
        return bool(USERNAME.fullmatch(username)) and 8 <= len(password) <= 128

    def code_digest(code):
        return hmac.new(app.config["SECRET_KEY"].encode(), code.encode(), hashlib.sha256).hexdigest()

    def new_code(user_id):
        code = secrets.token_urlsafe(24)
        db().execute("""INSERT INTO invitations(user_id,digest,expires_at,used_at)
                      VALUES(?,?,?,NULL) ON CONFLICT(user_id) DO UPDATE SET
                      digest=excluded.digest,expires_at=excluded.expires_at,used_at=NULL""",
                     (user_id, code_digest(code), now()+86400))
        return code

    def rate_limit(action, subject):
        bucket = now() // 900
        scopes = [(action+":ip:"+str(request.remote_addr), 25),
                  (action+":subject:"+hashlib.sha256(subject.encode()).hexdigest(), 10)]
        con = db()
        con.execute("BEGIN IMMEDIATE")
        con.execute("DELETE FROM rate_limits WHERE bucket < ?",(bucket-4,))
        allowed = True
        for scope, maximum in scopes:
            con.execute("""INSERT INTO rate_limits VALUES(?,?,1)
                ON CONFLICT(scope) DO UPDATE SET count=CASE WHEN bucket=excluded.bucket
                THEN count+1 ELSE 1 END,bucket=excluded.bucket""",(scope,bucket))
            count = con.execute("SELECT count FROM rate_limits WHERE scope=?",(scope,)).fetchone()[0]
            allowed = allowed and count <= maximum
        con.commit()
        if not allowed:
            abort(429)

    @app.before_request
    def load_session():
        g.user = None
        if request.endpoint == "static":
            return
        if session.get("uid"):
            user = db().execute("SELECT * FROM users WHERE id=? AND NOT EXISTS(SELECT 1 FROM archived_students WHERE user_id=users.id)",(session["uid"],)).fetchone()
            if user and user["password_hash"] and user["version"] == session.get("version"):
                g.user = user
            else:
                session.clear()
        if request.method == "POST":
            expected = session.get("csrf","")
            supplied = request.form.get("csrf","") or request.headers.get("X-CSRF-Token","")
            if not expected or not hmac.compare_digest(expected.encode(),supplied.encode()):
                abort(400)
        if "csrf" not in session:
            session["csrf"] = secrets.token_urlsafe(32)
    @app.after_request
    def headers(response):
        if request.method=="POST":
            cached_unread_count.cache_clear()
            cached_teacher_unread_count.cache_clear()
        if request.endpoint != "static":
            response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = "default-src 'self'; style-src 'self'; script-src 'self'; img-src 'self' data: blob:; frame-src https://www.jlpt.jp/samples/ blob:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
        if app.config["SESSION_COOKIE_SECURE"]:
            response.headers["Strict-Transport-Security"] = "max-age=31536000"
        return response

    def login(user):
        session.clear()
        session.permanent = True
        session.update(uid=user["id"],version=user["version"],csrf=secrets.token_urlsafe(32))

    def require(role=None):
        def decorator(fn):
            @wraps(fn)
            def wrapped(*args, **kwargs):
                if not g.user:
                    return redirect(url_for("sign_in"))
                if role=="owner" and not g.user["owner"]:
                    abort(403)
                if role and role!="owner" and g.user["role"] != role:
                    abort(403)
                return fn(*args, **kwargs)
            return wrapped
        return decorator

    def manageable(user_id):
        target = db().execute("SELECT * FROM users WHERE id=?",(user_id,)).fetchone()
        if not g.user["owner"] or not target or target["owner"]:
            abort(403)
        return target

    def pending_password_requests():
        if not g.user["owner"]: return 0
        return db().execute("""SELECT COUNT(*) FROM password_requests p JOIN users u ON u.id=p.user_id
          WHERE p.status='pending' AND u.owner=0 AND (?=1 OR (u.created_by=? AND u.role='student'))
          AND NOT EXISTS(SELECT 1 FROM archived_students WHERE user_id=u.id)""",(g.user["owner"],g.user["id"])).fetchone()[0]

    def current_student_numbers(con):
        # Display-only roster positions. Internal user IDs remain stable and are
        # never reused, even after deletion; they are not student-facing numbers.
        current=con.execute("""SELECT id FROM users WHERE role='student'
            AND NOT EXISTS(SELECT 1 FROM archived_students WHERE user_id=users.id)
            ORDER BY id DESC""").fetchall()
        return {row["id"]:n for n,row in enumerate(current,1)}

    def dashboard(code=None, target_name=None):
        if not g.user["owner"]: abort(403)
        rows = db().execute("""SELECT u.id,u.name,u.role,u.username,i.expires_at,i.used_at,
                               EXISTS(SELECT 1 FROM profile_photos ph WHERE ph.user_id=u.id) AS has_photo,
                               p.status AS password_status,p.approved_at, EXISTS(SELECT 1 FROM archived_students WHERE user_id=u.id) AS archived
                               FROM users u LEFT JOIN invitations i ON i.user_id=u.id
                               LEFT JOIN password_requests p ON p.user_id=u.id
                               WHERE u.owner=0 AND (?=1 OR (u.created_by=? AND u.role='student'))
                               ORDER BY u.id DESC""",(g.user["owner"],g.user["id"])).fetchall()
        numbers=current_student_numbers(db())
        users=[]
        current_time=now()
        for row in rows:
            person=dict(row)
            person["student_number"]=numbers.get(person["id"])
            person["account_status"]=("archived" if person["archived"] else "active" if person["username"] else
                "expired" if person["expires_at"] is not None and person["expires_at"]<=current_time else "pending")
            users.append(person)
        return render_template("app.html", page="teacher", users=users, code=code,
                               target_name=target_name, now=now(), person_token=secrets.token_urlsafe(24))

    @app.get("/")
    def home():
        if not g.user:
            return redirect(url_for("sign_in"))
        if g.user["role"]=="teacher":
            return render_template("app.html",page="teacher_home",pending_password_count=pending_password_requests(),people_count=db().execute("SELECT COUNT(*) FROM users u WHERE u.role='student' AND NOT EXISTS(SELECT 1 FROM archived_students WHERE user_id=u.id)").fetchone()[0] if g.user["owner"] else 0)
        con=db();uid=g.user["id"]
        enrolled=con.execute("""SELECT DISTINCT c.level FROM courses c JOIN enrollments e ON e.course_id=c.id
            WHERE e.student_id=? AND c.published=1 ORDER BY c.level DESC""",(uid,)).fetchall()
        levels=[r["level"] for r in enrolled]
        level=request.args.get("level") if request.args.get("level") in levels else (levels[0] if levels else None)
        total=con.execute("SELECT COUNT(*) FROM decks d JOIN lessons l ON l.id=d.lesson_id JOIN courses c ON c.id=l.course_id JOIN enrollments e ON e.course_id=c.id WHERE e.student_id=? AND c.level=? AND c.published=1 AND d.published=1",(uid,level)).fetchone()[0]
        studied=con.execute("""SELECT COUNT(*) FROM studied_decks s JOIN decks d ON d.id=s.deck_id JOIN lessons l ON l.id=d.lesson_id JOIN courses c ON c.id=l.course_id
            JOIN enrollments e ON e.course_id=c.id AND e.student_id=s.student_id WHERE s.student_id=? AND c.level=? AND c.published=1 AND d.published=1""",(uid,level)).fetchone()[0]
        eligible=con.execute("""SELECT COUNT(*) FROM cards ca JOIN decks d ON d.id=ca.deck_id JOIN studied_decks s ON s.deck_id=d.id
          JOIN lessons l ON l.id=d.lesson_id JOIN courses c ON c.id=l.course_id JOIN enrollments e ON e.course_id=c.id AND e.student_id=s.student_id
          WHERE s.student_id=? AND c.level=? AND c.published=1 AND d.published=1 AND COALESCE((SELECT revision FROM category_rules WHERE lesson_id=l.id),1)=1""",(uid,level)).fetchone()[0]
        pref=con.execute("SELECT target FROM level_preferences WHERE student_id=? AND level=?",(uid,level)).fetchone()
        from practice import today,ZONE,rank_for
        from datetime import datetime,date
        rev=con.execute("SELECT * FROM practice_sessions WHERE student_id=? AND level=? AND day=? AND kind='revision'",(uid,level,today())).fetchone()
        target=min(pref["target"] if pref else 30,eligible)
        done=0
        if rev:
            target,done=con.execute("SELECT COUNT(*),COALESCE(SUM(answer IN (0,1)),0) FROM practice_items WHERE session_id=?",(rev["id"],)).fetchone()
        state=point_state(con,uid)
        earned=state["points"];streak=state["current"]
        from curriculum import unlocked_sql
        next_set=con.execute(f"""SELECT d.id,d.title,d.category,l.id lesson_id FROM decks d JOIN lessons l ON l.id=d.lesson_id
            JOIN courses c ON c.id=l.course_id JOIN enrollments e ON e.course_id=c.id
            LEFT JOIN deck_sequence seq ON seq.deck_id=d.id
            WHERE e.student_id=? AND c.level=? AND c.published=1 AND d.published=1
            AND NOT EXISTS(SELECT 1 FROM studied_decks sd WHERE sd.student_id=e.student_id AND sd.deck_id=d.id)
            AND {unlocked_sql("d.id","e.student_id")} ORDER BY l.position,COALESCE(seq.position,d.id),d.id LIMIT 1""",(uid,level)).fetchone()
        g.home_notices=build_notices(con,uid)
        return render_template("app.html",page="student",home_rank=rank_for(con,uid,level),next_set=next_set,notices=g.home_notices,home_levels=levels,home_level=level,home_total=total,home_studied=studied,home_target=target,home_done=done,home_review=rev,home_xp=earned,home_streak=streak,home_date=datetime.now(ZONE).strftime("%A, %d %B"))

    @app.get("/people")
    @require("owner")
    def people():
        return dashboard()

    @app.get("/people/<int:uid>")
    @require("owner")
    def person_profile(uid,code=None,reset_code=None):
        con=db()
        u=con.execute("""SELECT u.*,i.expires_at AS invite_expires,i.used_at AS invite_used,
          p.status AS password_status,p.approved_at AS password_approved,
          EXISTS(SELECT 1 FROM archived_students a WHERE a.user_id=u.id) AS archived,
          EXISTS(SELECT 1 FROM profile_photos ph WHERE ph.user_id=u.id) AS has_photo,
          (SELECT COUNT(*) FROM users x WHERE x.role='student' AND x.id>=u.id
            AND NOT EXISTS(SELECT 1 FROM archived_students a WHERE a.user_id=x.id)) AS student_number
          FROM users u LEFT JOIN invitations i ON i.user_id=u.id
          LEFT JOIN password_requests p ON p.user_id=u.id WHERE u.id=? AND u.owner=0""",(uid,)).fetchone()
        if not u: abort(403)
        archived=bool(u["archived"])
        password={"status":u["password_status"],"approved_at":u["password_approved"]} if u["password_status"] else None
        invitation={"expires_at":u["invite_expires"],"used_at":u["invite_used"]} if u["invite_expires"] is not None else None
        if u["role"]=="student":
            courses=con.execute("SELECT c.* FROM courses c JOIN enrollments e ON e.course_id=c.id WHERE e.student_id=? ORDER BY c.level DESC,c.id",(uid,)).fetchall()
            results=con.execute("""SELECT a.number,a.correct_count,a.total,a.passed,e.title FROM attempts a JOIN exams e ON e.id=a.exam_id WHERE a.student_id=? AND a.submitted IS NOT NULL ORDER BY a.started DESC LIMIT 20""",(uid,)).fetchall()
            tasks=con.execute("""SELECT s.status,s.feedback,a.title FROM submissions s JOIN assignments a ON a.id=s.assignment_id WHERE s.student_id=? ORDER BY s.submitted DESC LIMIT 20""",(uid,)).fetchall()
            stats=con.execute("SELECT COUNT(*) total,COALESCE(SUM(known),0) known FROM card_progress WHERE student_id=?",(uid,)).fetchone()
            xp=point_state(con,uid)["points"]
            pupils=[]
        else:
            courses=con.execute("SELECT * FROM courses WHERE teacher_id=? ORDER BY level DESC,id",(uid,)).fetchall()
            pupils=con.execute("""SELECT u.id,u.name,u.username,
                EXISTS(SELECT 1 FROM profile_photos p WHERE p.user_id=u.id
                    AND NOT EXISTS(SELECT 1 FROM archived_students a WHERE a.user_id=u.id)) AS has_photo
                FROM users u WHERE u.role='student' AND u.created_by=? ORDER BY u.name""",(uid,)).fetchall()
            results=[];tasks=[];stats=None;xp=0
        person_photo=bool(not archived and u["username"] and u["has_photo"])
        student_number=u["student_number"] if u["role"]=="student" and not archived else None
        defer_badges=(request.method=="GET" and request.headers.get("X-JustLearn-Navigation")=="1" and u["role"]=="student")
        return render_template("app.html",page="person_profile",deferred_badges=defer_badges,person=u,student_number=student_number,person_photo=person_photo,archived=archived,password_request=password,profile_badges=badges_for(con,uid) if u["role"]=="student" and not defer_badges else [],courses=courses,results=results,tasks=tasks,stats=stats,xp=xp,pupils=pupils,code=code,reset_code=reset_code,invitation=invitation,profile_now=now())

    @app.get("/people/<int:uid>/badges")
    @require("owner")
    def person_badges(uid):
        from flask import jsonify
        person=manageable(uid)
        return jsonify(badges=badges_for(db(),uid) if person["role"]=="student" else [])

    @app.get("/me")
    @require("student")
    def me():
        con=db();uid=g.user["id"]
        state=point_state(con,uid);xp=state["points"]
        from practice import rank_for
        standings=[dict(level="Overall",rank=rank_for(con,uid,None),**state)]
        return render_template("app.html",page="me",xp=xp,standings=standings,profile_badges=badges_for(con,uid))

    @app.post("/me/photo")
    @require()
    def change_photo():
        import io
        from PIL import Image,ImageOps
        con=db()
        allowed_returns={url_for("account")}
        if g.user["role"]=="student":
            allowed_returns.add(url_for("me"))
        return_to=request.form.get("return_to","")
        if return_to not in allowed_returns:
            return_to=url_for("me" if g.user["role"]=="student" else "account")
        if request.form.get("remove")=="1":
            con.execute("DELETE FROM profile_photos WHERE user_id=?",(g.user["id"],))
        else:
            upload=request.files.get("photo")
            try:
                if not upload: raise ValueError()
                data=upload.stream.read(2*1024*1024+1)
                if len(data)>2*1024*1024: raise ValueError()
                with Image.open(io.BytesIO(data)) as im:
                    if im.format not in ("PNG","JPEG","WEBP") or im.width*im.height>16_000_000: raise ValueError()
                    im=ImageOps.fit(ImageOps.exif_transpose(im).convert("RGB"),(320,320))
                    out=io.BytesIO();im.save(out,format="JPEG",quality=85)
                con.execute("INSERT INTO profile_photos VALUES(?,?) ON CONFLICT(user_id) DO UPDATE SET image=excluded.image",(g.user["id"],out.getvalue()))
            except (ValueError,OSError,Image.DecompressionBombError):
                flash("Choose a PNG, JPEG or WebP under 2 MB.")
                return redirect(return_to)
        con.commit()
        return redirect(return_to)

    @app.get("/profile-photo/<int:uid>")
    @require()
    def profile_photo(uid):
        from flask import send_file
        import io
        row=db().execute("""SELECT p.image FROM profile_photos p JOIN users u ON u.id=p.user_id
            WHERE u.id=? AND (u.role='student' OR u.role='teacher' OR u.id=? OR ?=1)
            AND u.username IS NOT NULL AND NOT EXISTS(SELECT 1 FROM archived_students WHERE user_id=u.id)""",(uid,g.user["id"],g.user["owner"])).fetchone()
        if not row: abort(404)
        response=send_file(io.BytesIO(row[0]),mimetype="image/jpeg")
        response.headers["Cache-Control"]="private, no-store"
        return response

    @lru_cache(maxsize=2048)
    def cached_unread_count(user_id, time_bucket):
        # Header counts may be briefly cached. Notification pages always read live data.
        return sum(n["unread"] for n in build_notices(db(),user_id))

    @lru_cache(maxsize=2048)
    def cached_teacher_unread_count(user_id,owner,time_bucket):
        return sum(n["unread"] for n in build_teacher_notices(db(),user_id,owner))

    @app.context_processor
    def navigation_context():
        user=getattr(g,"user",None)
        theme=request.cookies.get("jl_theme","light")
        if theme not in ("light","dark","system"): theme="light"
        # Card navigation swaps only the card content, not the global header.
        card_request=request.method=="GET" and request.headers.get("X-JustLearn-Card")=="1" and request.endpoint in ("learning.session_detail","learning.deck_detail")
        my_photo=bool(user and request.endpoint in ("me","account") and db().execute("SELECT 1 FROM profile_photos WHERE user_id=?",(user["id"],)).fetchone())
        if card_request or (request.method=="GET" and request.headers.get("X-JustLearn-Navigation")=="1"):
            return {"unread_count":0,"initial_theme":theme,"my_photo":my_photo}
        if user and user["role"]=="student":
            count=sum(n["unread"] for n in g.home_notices) if hasattr(g,"home_notices") else cached_unread_count(user["id"],now()//15)
            return {"unread_count":count,"initial_theme":theme,"my_photo":my_photo}
        return {"unread_count":cached_teacher_unread_count(user["id"],bool(user["owner"]),now()//15) if user and user["role"]=="teacher" else 0,"initial_theme":theme,"my_photo":my_photo}

    @app.get("/offline")
    def offline():
        return app.send_static_file("offline.html")

    @app.get("/service-worker.js")
    def service_worker():
        response=app.send_static_file("sw.js")
        response.headers["Service-Worker-Allowed"]="/"
        return response

    @app.route("/login",methods=["GET","POST"])
    def sign_in():
        if g.user:
            return redirect(url_for("home"))
        if request.method=="POST":
            username=request.form.get("username","").strip()
            password=request.form.get("password","")
            rate_limit("login",username.lower())
            user=db().execute("SELECT * FROM users WHERE username=? AND NOT EXISTS(SELECT 1 FROM archived_students WHERE user_id=users.id)",(username,)).fetchone()
            # Always perform a password hash verification for bounded input.
            if len(password)<=128 and check_password_hash(
                user["password_hash"] if user else dummy_hash,password):
                if user:
                    login(user)
                    audit("login",user["id"],user["id"])
                    db().commit()
                    return redirect(url_for("home"))
            flash("Incorrect username or password.")
        return render_template("app.html",page="login")

    dummy_hash = generate_password_hash(secrets.token_urlsafe(32))

    @app.route("/activate",methods=["GET","POST"])
    def activate():
        if g.user:
            return redirect(url_for("home"))
        if request.method=="POST":
            code=request.form.get("code","").strip()
            username=request.form.get("username","").strip()
            password=request.form.get("password","")
            rate_limit("activate",code)
            if not valid_credentials(username,password) or password!=request.form.get("confirm"):
                flash("Use a valid username and matching 8–128 character passwords.")
            else:
                digest=code_digest(code)
                hashed=generate_password_hash(password)
                con=db()
                activated_user=None
                try:
                    con.execute("BEGIN IMMEDIATE")
                    invite=con.execute("""SELECT i.user_id,i.used_at,i.expires_at,u.username,
                        EXISTS(SELECT 1 FROM archived_students WHERE user_id=u.id) AS archived
                        FROM invitations i JOIN users u ON u.id=i.user_id WHERE digest=?""",
                        (digest,)).fetchone()
                    if not invite:
                        con.rollback()
                        flash("Invalid activation code.")
                    elif invite["used_at"] is not None or invite["username"] is not None:
                        con.rollback()
                        flash("Activation code already used.")
                    elif invite["expires_at"]<=now():
                        con.rollback()
                        flash("Activation code expired. Ask your teacher for a new code.")
                    elif invite["archived"]:
                        con.rollback()
                        flash("Activation code is unavailable.")
                    else:
                        uid=invite["user_id"]
                        con.execute("UPDATE users SET username=?,password_hash=? WHERE id=?",
                                    (username,hashed,uid))
                        con.execute("UPDATE invitations SET used_at=? WHERE user_id=?",(now(),uid))
                        audit("activated",uid,uid)
                        # Read the complete user record before committing. If any
                        # activation step fails, the invitation remains reusable.
                        activated_user=con.execute("SELECT * FROM users WHERE id=?",(uid,)).fetchone()
                        if not activated_user:
                            raise RuntimeError("Activated account could not be reloaded")
                        con.commit()
                except sqlite3.IntegrityError:
                    con.rollback()
                    activated_user=None
                    flash("Username unavailable. Choose another.")
                except Exception:
                    con.rollback()
                    activated_user=None
                    app.logger.exception("JustLearn activation transaction failed")
                    flash("A temporary server error interrupted activation. Please try again. Ask your teacher to check your account status before generating a new code.")
                if activated_user:
                    login(activated_user)
                    return redirect(url_for("home"))
        return render_template("app.html",page="activate")

    @app.post("/account/username")
    @require("student")
    def change_username():
        username=request.form.get("username","").strip()
        current=request.form.get("current","")
        rate_limit("username_change",str(g.user["id"]))
        if not USERNAME.fullmatch(username) or len(current)>128 or not check_password_hash(g.user["password_hash"],current):
            flash("Enter a valid username and your current password.")
            return redirect(url_for("account"))
        con=db()
        try:
            con.execute("UPDATE users SET username=? WHERE id=?",(username,g.user["id"]))
            audit("username_changed",g.user["id"]);con.commit()
            flash("Username updated.")
        except sqlite3.IntegrityError:
            con.rollback();flash("Username already taken.")
        return redirect(url_for("account"))

    @app.post("/username-available")
    def username_available():
        from flask import jsonify
        username=request.form.get("username","").strip()
        # Only activated users or holders of a valid invitation can query availability.
        if not g.user:
            code=request.form.get("code","").strip()
            if not db().execute("""SELECT 1 FROM invitations i JOIN users u ON u.id=i.user_id
              WHERE i.digest=? AND i.used_at IS NULL AND i.expires_at>? AND u.username IS NULL
              AND NOT EXISTS(SELECT 1 FROM archived_students a WHERE a.user_id=u.id)""",(code_digest(code),now())).fetchone():
                return jsonify(status="need_code")
        if not USERNAME.fullmatch(username): return jsonify(status="invalid")
        rate_limit("username_check",username.lower())
        row=db().execute("SELECT id FROM users WHERE username=?",(username,)).fetchone()
        return jsonify(status="taken" if row and (not g.user or row["id"]!=g.user["id"]) else "available")

    def request_reset(con,uid):
        row=con.execute("SELECT * FROM password_requests WHERE user_id=?",(uid,)).fetchone()
        if row and (row["status"]=="pending" or (row["status"]=="approved" and row["approved_at"]>now()-86400)):
            return
        con.execute("""INSERT INTO password_requests VALUES(?,'pending',?,NULL)
          ON CONFLICT(user_id) DO UPDATE SET status='pending',requested_at=excluded.requested_at,approved_at=NULL""",(uid,now()))
        con.execute("DELETE FROM password_reset_codes WHERE user_id=?",(uid,))
        audit("password_requested",uid,uid)

    @app.route("/forgot-password",methods=["GET","POST"])
    def forgot_password():
        if request.method=="POST":
            username=request.form.get("username","").strip()
            rate_limit("forgot_password",username.lower())
            con=db();con.execute("BEGIN IMMEDIATE")
            target=con.execute("""SELECT id FROM users WHERE username=? AND owner=0 AND NOT EXISTS
              (SELECT 1 FROM archived_students WHERE user_id=users.id)""",(username,)).fetchone()
            if target: request_reset(con,target["id"])
            con.commit()
            flash("If this account can be recovered, your teacher has received a request. Ask them for your reset code.")
        return render_template("app.html",page="forgot_password")

    @app.route("/reset-password",methods=["GET","POST"])
    def reset_password():
        if request.method=="POST":
            code=request.form.get("code","").strip()
            password=request.form.get("password","")
            rate_limit("reset_password",code)
            if not 8<=len(password)<=128 or password!=request.form.get("confirm"):
                flash("Use matching passwords of 8–128 characters.")
            else:
                con=db();con.execute("BEGIN IMMEDIATE")
                target=con.execute("""SELECT r.user_id FROM password_reset_codes r JOIN users u ON u.id=r.user_id
                  JOIN password_requests p ON p.user_id=u.id WHERE r.digest=? AND r.used_at IS NULL AND r.expires_at>?
                  AND p.status='approved' AND u.owner=0 AND u.username IS NOT NULL AND NOT EXISTS
                  (SELECT 1 FROM archived_students WHERE user_id=u.id)""",(code_digest(code),now())).fetchone()
                if not target:
                    con.rollback();flash("Invalid, expired or used reset code.")
                else:
                    uid=target[0]
                    con.execute("UPDATE users SET password_hash=?,version=version+1 WHERE id=?",(generate_password_hash(password),uid))
                    con.execute("UPDATE password_reset_codes SET used_at=? WHERE user_id=?",(now(),uid))
                    con.execute("UPDATE password_requests SET status='used' WHERE user_id=?",(uid,))
                    audit("password_reset",uid,uid);con.commit()
                    login(con.execute("SELECT * FROM users WHERE id=?",(uid,)).fetchone())
                    flash("Password updated. Other sessions have been signed out.")
                    return redirect(url_for("home"))
        return render_template("app.html",page="reset_password")

    @app.post("/logout")
    @require()
    def logout():
        if session.get("push_id"):
            db().execute("DELETE FROM push_subscriptions WHERE id=? AND student_id=?",(session["push_id"],g.user["id"]))
            db().commit()
        session.clear()
        return redirect(url_for("sign_in"))

    @app.post("/people")
    @require("owner")
    def create_person():
        name=request.form.get("name","").strip()
        role=request.form.get("role","student")
        if not 1<=len(name)<=80 or role not in ("student","teacher"):
            abort(400)
        if role=="teacher" and not g.user["owner"]:
            abort(403)
        con=db()
        con.execute("BEGIN IMMEDIATE")
        token=request.form.get("person_token","")
        if not re.fullmatch(r"[A-Za-z0-9_-]{20,80}",token):
            con.rollback()
            abort(400)
        prior=con.execute("SELECT 1 FROM person_submissions WHERE actor_id=? AND token=? UNION ALL SELECT 1 FROM retired_person_tokens WHERE actor_id=? AND token=?",(g.user["id"],token,g.user["id"],token)).fetchone()
        if prior:
            con.rollback()
            flash("This account was already created. Use Generate new code if needed.")
            return redirect(url_for("people"))
        duplicate=con.execute("""SELECT id FROM users WHERE role=? AND lower(trim(name))=lower(?)
            AND (?=1 OR created_by=?) AND NOT EXISTS(SELECT 1 FROM archived_students WHERE user_id=users.id) LIMIT 1""",
            (role,name,g.user["owner"],g.user["id"])).fetchone()
        if duplicate and request.form.get("confirm_same_name")!="1":
            con.rollback()
            flash("A person with this display name already exists. Use the existing account, or explicitly confirm that this is a different person.")
            return redirect(url_for("people"))
        uid=con.execute("SELECT COALESCE(MAX(id),0)+1 FROM (SELECT id FROM users UNION ALL SELECT id FROM retired_user_ids)").fetchone()[0]
        con.execute("INSERT INTO users(id,name,role,created_by,created_at) VALUES(?,?,?,?,?)",
                    (uid,name,role,g.user["id"],now()))
        con.execute("INSERT INTO person_submissions VALUES(?,?,?)",(g.user["id"],token,uid))
        code=new_code(uid)
        audit("invited",uid)
        con.commit()
        return dashboard(code,name)

    @app.post("/people/<int:uid>/regenerate")
    @require("owner")
    def regenerate(uid):
        con=db()
        con.execute("BEGIN IMMEDIATE")
        target=manageable(uid)
        if target["username"] or con.execute("SELECT 1 FROM archived_students WHERE user_id=?",(uid,)).fetchone():
            con.rollback()
            abort(409)
        code=new_code(uid)
        audit("code_regenerated",uid)
        con.commit()
        return person_profile(uid,code=code)

    @app.post("/people/<int:uid>/archive/<action>")
    @require("owner")
    def archive_student(uid,action):
        con=db()
        con.execute("BEGIN IMMEDIATE")
        target=manageable(uid)
        if (target["role"]!="student" and not g.user["owner"]) or action not in ("archive","restore"):
            abort(403)
        if action=="archive":
            con.execute("INSERT OR IGNORE INTO archived_students VALUES(?,?)",(uid,now()))
            con.execute("UPDATE users SET version=version+1 WHERE id=?",(uid,))
            con.execute("DELETE FROM invitations WHERE user_id=?",(uid,))
            con.execute("UPDATE password_requests SET status='denied',approved_at=NULL WHERE user_id=?",(uid,))
        else:
            con.execute("DELETE FROM archived_students WHERE user_id=?",(uid,))
        audit(target["role"]+"_"+action,uid)
        con.commit()
        return redirect(url_for("people"))

    def purge_student(con,uid):
        # Preserve only non-identifying retired identifiers, preventing old cookies
        # or replayed creation forms from attaching to a newly created account.
        con.execute("INSERT INTO retired_user_ids VALUES(?)",(uid,))
        con.execute("INSERT OR IGNORE INTO retired_person_tokens SELECT actor_id,token FROM person_submissions WHERE user_id=? AND actor_id<>?",(uid,uid))
        con.execute("DELETE FROM retired_person_tokens WHERE actor_id=?",(uid,))
        con.execute("DELETE FROM practice_items WHERE session_id IN (SELECT id FROM practice_sessions WHERE student_id=?)",(uid,))
        con.execute("""DELETE FROM notice_reads WHERE notice_key IN
            (SELECT 'greet:' || id FROM greetings WHERE sender=? OR recipient=?)""",(uid,uid))
        con.execute("DELETE FROM greetings WHERE sender=? OR recipient=?",(uid,uid))
        # Explicit, dependency-ordered cleanup; shared teaching content is untouched.
        for table in ("practice_sessions","card_progress","studied_decks","level_preferences",
                      "attempts","submissions","learning_xp","xp_spending","avatar_equipped",
                      "reward_inventory","avatar_access","avatar_appearance","notice_reads","enrollments","pet_progress","pet_food","pet_display","avatar_details"):
            con.execute("DELETE FROM "+table+" WHERE student_id=?",(uid,))
        for table in ("invitations","password_requests","archived_students"):
            con.execute("DELETE FROM "+table+" WHERE user_id=?",(uid,))
        con.execute("DELETE FROM person_submissions WHERE user_id=? OR actor_id=?",(uid,uid))
        con.execute("DELETE FROM audit WHERE target_id=? OR actor_id=?",(uid,uid))
        con.execute("DELETE FROM users WHERE id=? AND role='student'",(uid,))

    @app.cli.command("remove-unused-duplicate")
    @click.argument("name")
    def remove_unused_duplicate(name):
        """Keep the one activated account; remove one unused pending duplicate."""
        con=db()
        con.execute("BEGIN IMMEDIATE")
        rows=con.execute("SELECT id,name,username,created_by FROM users WHERE role='student' AND lower(trim(name))=lower(trim(?)) ORDER BY id",(name,)).fetchall()
        active=[r for r in rows if r["username"]]
        pending=[r for r in rows if not r["username"]]
        if len(rows)!=2 or len(active)!=1 or len(pending)!=1 or active[0]["created_by"]!=pending[0]["created_by"]:
            con.rollback()
            raise click.ClickException("Expected exactly one activated and one pending account of the same name and teacher. No changes made. Inspect People manually.")
        keep,drop=active[0],pending[0]
        for table in ("practice_sessions","card_progress","studied_decks","attempts","submissions","learning_xp","xp_spending","reward_inventory","avatar_appearance"):
            if con.execute("SELECT 1 FROM "+table+" WHERE student_id=? LIMIT 1",(drop["id"],)).fetchone():
                con.rollback()
                raise click.ClickException("Pending account has records. No changes made.")
        click.echo("Keep ID #"+str(keep["id"])+" @"+keep["username"]+"; delete unused pending ID #"+str(drop["id"])+". Existing course enrollments will be retained.")
        if not click.confirm("Proceed?",default=False):
            con.rollback();return
        con.execute("INSERT OR IGNORE INTO enrollments(course_id,student_id) SELECT course_id,? FROM enrollments WHERE student_id=?",(keep["id"],drop["id"]))
        purge_student(con,drop["id"])
        con.commit()
        click.echo("Duplicate removed. Activated account preserved.")

    @app.route("/people/<int:uid>/delete",methods=["GET","POST"])
    @require("owner")
    def delete_student(uid):
        con=db()
        if request.method=="POST":
            con.execute("BEGIN IMMEDIATE")
        target=manageable(uid)
        if target["role"]!="student":
            abort(403)
        if request.method=="GET":
            student_number=current_student_numbers(con).get(uid) if target["role"]=="student" and not con.execute("SELECT 1 FROM archived_students WHERE user_id=?",(uid,)).fetchone() else None
            return render_template("app.html",page="delete_student",target=target,student_number=student_number)
        if request.form.get("confirm")!="1":
            abort(400)
        purge_student(con,uid)
        audit("student_deleted")
        con.commit()
        flash("Student account permanently deleted.")
        return redirect(url_for("people"))

    @app.get("/account",defaults={"section":None})
    @app.get("/account/settings/<section>")
    @require()
    def account(section):
        if section not in (None,"username","password","appearance"): abort(404)
        if section=="username" and g.user["role"]!="student": abort(403)
        row=db().execute("SELECT * FROM password_requests WHERE user_id=?",(g.user["id"],)).fetchone()
        allowed=bool(g.user["owner"])
        return render_template("app.html",page="account",pw_request=row,allowed=allowed,section=section)

    @app.post("/account/request")
    @require()
    def password_request():
        if g.user["owner"]:
            abort(400)
        con=db()
        con.execute("BEGIN IMMEDIATE")
        request_reset(con,g.user["id"])
        con.commit()
        return redirect(url_for("account"))

    @app.post("/people/<int:uid>/password/<decision>")
    @require("owner")
    def decide_password(uid,decision):
        if decision not in ("approve","deny"):
            abort(400)
        con=db()
        con.execute("BEGIN IMMEDIATE")
        target=manageable(uid)
        if not target["username"] or con.execute("SELECT 1 FROM archived_students WHERE user_id=?",(uid,)).fetchone(): abort(409)
        row=con.execute("SELECT status FROM password_requests WHERE user_id=?",(uid,)).fetchone()
        if not row or row["status"] not in ("pending","approved"): abort(409)
        code=None
        if decision=="approve":
            code=secrets.token_urlsafe(24)
            con.execute("""INSERT INTO password_reset_codes VALUES(?,?,?,NULL)
               ON CONFLICT(user_id) DO UPDATE SET digest=excluded.digest,expires_at=excluded.expires_at,used_at=NULL""",(uid,code_digest(code),now()+86400))
        else:
            con.execute("DELETE FROM password_reset_codes WHERE user_id=?",(uid,))
        con.execute("UPDATE password_requests SET status=?,approved_at=? WHERE user_id=?",("approved" if code else "denied",now() if code else None,uid))
        audit("password_"+decision,uid);con.commit()
        return person_profile(uid,reset_code=code)

    @app.post("/account/change")
    @require()
    def change_password():
        if not g.user["owner"]: abort(403)
        uid=g.user["id"]
        rate_limit("password",str(uid))
        current=request.form.get("current","")
        password=request.form.get("password","")
        if len(current)>128 or not 8<=len(password)<=128 or password!=request.form.get("confirm"):
            flash("Use a matching new password of 8–128 characters and enter your current password.")
            return redirect(url_for("account"))
        con=db()
        con.execute("BEGIN IMMEDIATE")
        user=con.execute("SELECT * FROM users WHERE id=?",(uid,)).fetchone()
        approval=con.execute("SELECT * FROM password_requests WHERE user_id=?",(uid,)).fetchone()
        if user["version"]!=session.get("version") or not (user["owner"] or (
           approval and approval["status"]=="approved" and approval["approved_at"]>now()-86400)):
            con.rollback()
            abort(403)
        if not check_password_hash(user["password_hash"],current):
            con.rollback()
            flash("Incorrect current password.")
            return redirect(url_for("account"))
        con.execute("UPDATE users SET password_hash=?,version=version+1 WHERE id=?",
                    (generate_password_hash(password),uid))
        if not user["owner"]:
            con.execute("UPDATE password_requests SET status='used' WHERE user_id=?",(uid,))
        audit("password_changed",uid)
        con.commit()
        login(con.execute("SELECT * FROM users WHERE id=?",(uid,)).fetchone())
        flash("Password changed. Other sessions are invalidated.")
        return redirect(url_for("account"))

    @app.cli.command("init-db")
    def init_command():
        init_db()
        click.echo("Database initialized.")

    from vocab_format import ruby_back, reformat_imported
    app.jinja_env.filters["vocab_ruby"]=ruby_back
    def kanji_line(value):
        # Format the introduced-kanji list, not compound words on the cards.
        compact=re.sub(r"[\s・·、,]+","",value)
        if re.fullmatch(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff々]+",compact):
            return "・".join(compact)
        return value
    app.jinja_env.filters["kanji_line"]=kanji_line

    @app.cli.command("format-n5-vocab")
    def format_n5_vocab():
        """Reverse the imported N5 vocabulary cards in place with a SQLite backup."""
        if app.config["DATABASE_URL"]: raise click.ClickException("Format vocabulary in the local SQLite database before migrating.")
        init_db()
        con=db()
        backup=Path(app.config["DATABASE"]).with_name("justlearn-before-vocab-"+secrets.token_hex(8)+".sqlite3")
        fd=os.open(backup,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        os.close(fd)
        with sqlite3.connect(str(backup)) as dest:
            con.backup(dest)
        con.execute("BEGIN IMMEDIATE")
        try:
            changed,unchanged=reformat_imported(con)
            con.commit()
        except (ValueError,sqlite3.Error) as e:
            con.rollback()
            raise click.ClickException(str(e))
        click.echo(f"N5 vocabulary: {changed} cards reformatted; {unchanged} already formatted or custom cards preserved.")
        click.echo("Database backup: "+str(backup))

    @app.cli.command("import-n5")
    @click.option("--file","source_file",type=click.Path(exists=True,dir_okay=False),required=True)
    @click.option("--course-id",type=int,default=None)
    @click.option("--remove-test-lessons","remove_test_lessons_flag",is_flag=True,help="Remove old top-level Lesson 1–25 categories after import; save a database backup first.")
    def import_n5(source_file,course_id,remove_test_lessons_flag=False):
        if app.config["DATABASE_URL"] and remove_test_lessons_flag:
            raise click.ClickException("Cleanup requires a local SQLite backup. Run before migration.")
        try: data=load_payload(source_file)
        except (ValueError,OSError,TypeError,KeyError) as e: raise click.ClickException(str(e))
        init_db()
        con=db()
        candidates=con.execute("SELECT id,title FROM courses WHERE level='N5' ORDER BY id").fetchall()
        if course_id is None:
            if len(candidates)>1:
                raise click.ClickException("Multiple N5 courses. Use --course-id: "+", ".join(f"{r['id']} ({r['title']})" for r in candidates))
            if not candidates:
                raise click.ClickException("No N5 course yet. Create one from the teacher dashboard first.")
            course_id=candidates[0]["id"]
        if remove_test_lessons_flag:
            # Consistent SQLite backup, not a raw copy of a potentially active database.
            backup=Path(app.config["DATABASE"]).with_name("justlearn-before-cleanup-"+secrets.token_hex(8)+".sqlite3")
            fd=os.open(backup,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
            os.close(fd)
            with sqlite3.connect(str(backup)) as dest:
                con.backup(dest)
            click.echo("Database backup: "+str(backup))
        con.execute("BEGIN IMMEDIATE")
        try:
            counts=import_curriculum(con,course_id,data)
            removed=remove_test_lessons(con,course_id) if remove_test_lessons_flag else None
            con.commit()
        except (ValueError,sqlite3.IntegrityError) as e:
            con.rollback();raise click.ClickException(str(e))
        click.echo(f"N5 import complete: course {course_id}; {counts['created_decks']} new decks, {counts['created_cards']} new cards, {counts['existing_decks']} existing decks preserved.")
        if removed is not None:
            click.echo(f"Removed {removed['lessons']} old test lessons, {removed['decks']} test decks, {removed['cards']} test cards. Detached {removed['assessment_links']} assessment category links; XP and accounts preserved.")

    @app.cli.command("create-owner")
    @click.option("--name",prompt=True,default="Teacher")
    @click.option("--username",prompt=True)
    @click.password_option()
    def create_owner(name,username,password):
        if not valid_credentials(username,password) or not 1<=len(name.strip())<=80:
            raise click.ClickException("Invalid name, username or password (minimum 8 characters).")
        init_db()
        con=db()
        try:
            con.execute("INSERT INTO users(name,role,owner,username,password_hash,created_at) VALUES(?,'teacher',1,?,?,?)",
                        (name.strip(),username,generate_password_hash(password),now()))
            con.commit()
        except sqlite3.IntegrityError:
            con.rollback()
            raise click.ClickException("Owner already exists or username unavailable.")
        click.echo("Owner account created.")

    register_push(app,db,require)
    register_learning(app, db, require)
    return app
